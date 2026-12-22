"""Предпочтения команды — производное от проверенных результатов, без новых прав."""
from collections import defaultdict
from contextlib import nullcontext
import json
import time

from . import brain, experience, goal_profile, governance, lessons

# Проверяем только дополнительный совет в текстовом ответе. Любая работа
# с редактором, доработка, повтор цели или смена прав исключает эксперимент.
MIN_PER_ARM = 3
# Ограничиваем и срок действия, и объём перепроверки. Новые испытания
# проводятся на поступающих целях, дополнительные вызовы модели не нужны.
RECHECK_USES = 12
RECHECK_SECONDS = 30 * 24 * 60 * 60


def _digest(*parts):
    return governance._digest("\0".join(str(p) for p in parts))


def _sample(text):
    return _digest(" ".join(text.casefold().split()))


def _scope(owner, project):
    return _digest("owner-project", owner, lessons.scope(project))


def _profile(db, row):
    """Смена провайдера, модели, мощности или режима обработки разделяет выборки."""
    if not goal_profile.current(db, row):
        return None
    pin = goal_profile._saved(db, row["id"])
    if pin is None:
        # Старые локальные цели без закрепления не подтверждают выбранный профиль.
        state = brain.snapshot(db)
        if state["provider"] != "local" or state["revision"] != 0:
            return None
        group = db.execute("SELECT 1 FROM roy_group_goals WHERE goal=?", (row["id"],)).fetchone()
        return _digest("legacy", bool(group), brain.local_only(row["body"]))
    return _digest("pin", pin[2], *pin[4:], brain.local_only(row["body"]))


def _cycle(signature, base):
    return _digest("round", signature, *base)


def _revision(step, steps, profile):
    work = step["work_type"]
    single = _digest("first-pass-v2", profile, MIN_PER_ARM, work, step["role"], step["skill_id"], step["skill_hash"],
                     step["reviewer"], lessons.TRIAL_HINTS[work][1])
    if len(steps)<=1:
        return single
    # Compare like plans only. A change to an earlier skill or dependency
    # starts a new trial instead of borrowing the previous success count.
    signature=[(s["kind"],s["work_type"],s["role"],s["skill_id"],s["skill_hash"],
                s["reviewer"],s.get("depends_on",[])) for s in steps]
    return _digest("multi-final-v1",single,json.dumps(signature,separators=(",",":")))


def _text_plan(steps):
    return bool(steps) and all(s["kind"]=="answer" and s.get("work_type") and
                               s.get("skill_hash") and s.get("reviewer") for s in steps)


def _confirmed(db, row):
    """Вернуть только повторно проверенный полный результат."""
    try:
        steps = governance.schedule(db, row)
        if steps and all(s.get("work_type") and s["state"] == "pass" and
                         governance.verified(db, row, s) for s in steps):
            return steps
    except (governance.InvalidBinding, ValueError, TypeError, KeyError):
        return ()
    return ()


def _proof(db, owner, project, goal, version, revision, seq=None, base=()):
    row = db.execute("""SELECT id,owner,project,body FROM goals AS g
        WHERE owner=? AND project=? AND id=? AND state='done'
          AND EXISTS(SELECT 1 FROM goal_log WHERE goal=g.id AND event='final.pass')
          AND NOT EXISTS(SELECT 1 FROM goal_log WHERE goal=g.id AND event IN
              ('final.retry','final.blocked','review.retry','review.blocked'))""",
        (owner, project, goal)).fetchone()
    if not row or (profile := _profile(db, row)) is None:
        return None
    steps = _confirmed(db, row)
    if not _text_plan(steps) or any(t["attempts"]!=1 for t in steps):
        return None
    s = steps[-1]
    if (s["kind"] == "answer" and s["attempts"] == 1 and
            (seq is None or s["seq"] == seq) and s["work_type"] in lessons.TRIAL_HINTS and
            s["skill_hash"] == version):
        signature = _revision(s, steps, profile)
        if revision == (_cycle(signature, base) if base else signature):
            return _sample(row["body"]), _sample(s["answer"])
    return None


def _basis(db, row, version, revision, after=0):
    """Два разных исходных результата до начала сравнения, без повторов и доработок."""
    seen, proofs, ids = set(), set(), []
    for goal, in db.execute("""SELECT id FROM goals AS g
            WHERE owner=? AND project=? AND state='done' AND id<? AND id>?
            AND NOT EXISTS (SELECT 1 FROM roy_hint_trials WHERE goal=g.id)
            ORDER BY id DESC LIMIT 48""", (row["owner"], row["project"], row["id"], after)):
        pair = _proof(db, row["owner"], row["project"], goal, version, revision)
        if pair and pair[0] not in seen and pair[1] not in proofs:
            seen.add(pair[0])
            proofs.add(pair[1])
            ids.append(goal)
            if len(ids) == 2:
                return ids
    return None


def _withdrawal(db, owner, project, revision):
    # Возврат удалённой квитанции или перевод часов назад не возобновляет совет.
    marker = db.execute("""SELECT l.detail FROM goal_log l JOIN goals g ON g.id=l.goal
        WHERE g.owner=? AND g.project=? AND l.event='hint.withdrawn'
        AND l.detail IN (?,?,?,?) ORDER BY l.rowid LIMIT 1""",
        (owner, project, *(f"{s}.{revision}" for s in ("tie", "regression", "recheck", "stale")))).fetchone()
    return marker[0].split(".", 1)[0] if marker else None


def _scores(db, owner, project, scope, revision, version, base):
    """Пересчитать результат по исходным квитанциям. Без вердикта голоса нет."""
    counts = {"plain": [0, 0], "hint": [0, 0]}
    samples, proofs = set(), set()
    for goal in base:
        pair = _proof(db, owner, project, goal, version, revision, base=base)
        if not pair or pair[0] in samples or pair[1] in proofs:
            return counts, "stale", samples
        samples.add(pair[0])
        proofs.add(pair[1])
    state = "trial"
    # Ошибка и исправленный ответ остаются в goal_log и roy_reviews по goal/seq.
    # Поздний успех не стирает отказ. Причины, файлы и текст в опись не копируем.
    rows = db.execute("""SELECT t.goal,t.seq,t.arm,t.sample,g.state,
            EXISTS(SELECT 1 FROM roy_reviews r WHERE r.goal=t.goal AND r.seq=t.seq
                   AND r.verdict IN ('retry','blocked')) OR
            EXISTS(SELECT 1 FROM goal_log l WHERE l.goal=t.goal
                   AND l.event IN ('final.retry','final.blocked')) AS failed,
            a.stamp,a.detail,t.base1,t.base2,t.method,t.previous,t.work,t.version
        FROM roy_hint_trials t LEFT JOIN goals g ON t.goal=g.id AND g.owner=? AND g.project=?
        LEFT JOIN goal_log a ON a.goal=t.goal AND a.seq=t.seq AND a.event='hint.assigned'
        WHERE scope=? AND revision=? ORDER BY t.goal""",
        (owner, project, scope, revision))
    started, uses = None, 0
    for goal, seq, arm, sample, status, failed, stamp, receipt, b1, b2, method, previous, work, skill in rows:
        fingerprint = _digest(goal, seq, scope, method, work, revision, previous, version, sample, b1, b2, arm, stamp)
        if (not status or sample in samples or receipt != fingerprint or skill != version
                or tuple(base) != (b1, b2) or type(stamp) is not int):
            return counts, "stale", samples
        started = stamp if started is None else min(started, stamp)
        samples.add(sample)
        if failed:
            if arm != "apply":
                counts[arm][1] += 1
            if arm != "plain":
                state = "regression"
        elif status == "done":
            # Перепроверяем каждое применение до конца цикла. Последний успех
            # не скрывает отозванную квитанцию одной из более ранних целей.
            pair = _proof(db, owner, project, goal, version, revision, seq, base)
            if not pair or pair[0] != sample:
                return counts, "stale", samples
            if arm == "apply":
                uses += 1
            elif pair[1] not in proofs:
                proofs.add(pair[1])
                counts[arm][0] += 1
                counts[arm][1] += 1
    withdrawn = _withdrawal(db, owner, project, revision)
    if withdrawn and withdrawn != "tie":
        return counts, withdrawn, samples
    if state == "trial" and started is not None:
        age = time.time() - started
        if age < 0:
            return counts, "stale", samples
        if uses >= RECHECK_USES or age >= RECHECK_SECONDS:
            return counts, "recheck", samples
        if withdrawn:
            return counts, withdrawn, samples
    a, n = counts["hint"]
    b, m = counts["plain"]
    if state == "trial" and min(n, m) >= MIN_PER_ARM:
        state = "apply" if a * m > b * n else "tie"
    return counts, state, samples


def guidance(db, row, step):
    """Выбрать совет до ответа. Не запускает повторные запросы к моделям или редакторам."""
    from . import goals
    work = step.get("work_type")
    if row["state"] != "active" or not goals.allowed(db, row):
        return ""
    if (step.get("kind") != "answer" or work not in lessons.TRIAL_HINTS or
            not step.get("skill_hash") or not step.get("reviewer")):
        return governance.advice(db, row["project"], step)
    if step["goal"] != row["id"] or step["attempts"] or step["state"] != "ready":
        return ""
    try:
        steps=governance.schedule(db,row)
        if (not _text_plan(steps) or steps[-1]["seq"]!=step["seq"] or
                any(steps[-1].get(k)!=step.get(k) for k in ("kind","work_type","role","skill_id","skill_hash","reviewer","state","attempts")) or
                any(t["attempts"]!=1 or t["state"]!="pass" or not governance.verified(db,row,t) for t in steps[:-1])):
            return ""
        page=db.execute("SELECT remaining FROM roy_plan_pages WHERE goal=? ORDER BY skipped DESC LIMIT 1",
                        (row["id"],)).fetchone()
        if page and page[0]:
            return ""
    except (governance.InvalidBinding,TypeError,KeyError,ValueError):
        return ""
    owner, project = row["owner"], row["project"]
    try:
        scope = _scope(owner, project)
    except ValueError:
        return ""
    method = _digest(work, step["role"], step["skill_id"])
    profile = _profile(db, row)
    if profile is None:
        return ""
    version, signature = step["skill_hash"], _revision(step, steps, profile)
    if len(steps)>1:
        method=_digest("multi",method,len(steps))
    sample = _sample(row["body"])
    # Даже если повтор не входит в исходную пару, это уже знакомая задача.
    prior = db.execute("""SELECT body FROM goals WHERE owner=? AND project=? AND id<?
                             AND state='done'""", (owner, project, row["id"]))
    if any(_sample(body) == sample for body, in prior):
        return ""
    hint = lessons.TRIAL_HINTS[work][1]
    # Явное назначение переживает перезапуск. Транзакция вызывающего не завершается.
    with nullcontext() if db.in_transaction else db:
        history = db.execute("""SELECT base1,base2,previous,revision,max(goal)
            FROM roy_hint_trials WHERE scope=? AND method=?
            GROUP BY revision ORDER BY max(goal) DESC""", (scope, method))
        previous, after, base = None, 0, None
        for b1, b2, parent, revision, last in history:
            previous = previous or revision
            if _cycle(signature, (b1, b2)) != revision:
                continue
            base = (b1, b2)
            counts, state, seen = _scores(db, owner, project, scope, revision, version, base)
            if state in ("trial", "apply"):
                previous = parent
                break
            # Снятие подсказки восстанавливает базовый режим. Запись об отмене
            # ссылается только на номер цели и версию без содержимого задания.
            if not _withdrawal(db, owner, project, revision):
                goals.log(db, row["id"], "hint.withdrawn", step["seq"], detail=f"{state}.{revision}")
            if state in ("tie", "regression"):
                return ""
            after, previous = last, revision
            break
        if after or base is None:
            base = _basis(db, row, version, signature, after)
            if not base:
                return ""
            revision = _cycle(signature, base)
            counts, state, seen = _scores(db, owner, project, scope, revision, version, base)
        if state not in ("trial", "apply"):
            return ""
        if state == "apply":
            arm = "apply"
        else:
            arm = "plain" if counts["plain"][1] <= counts["hint"][1] else "hint"
        if sample not in seen:
            assignment = (row["id"], step["seq"], scope, method, work, revision, previous,
                          version, sample, *base, arm)
            inserted = db.execute("""INSERT OR IGNORE INTO roy_hint_trials
                (goal,seq,scope,method,work,revision,previous,version,sample,base1,base2,arm)
                VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""", assignment)
            if inserted.rowcount:
                stamp = int(time.time())
                db.execute("""INSERT INTO goal_log(goal,stamp,seq,event,detail)
                    VALUES(?,?,?,'hint.assigned',?)""",
                    (row["id"], stamp, step["seq"], _digest(*assignment, stamp)))
        saved = db.execute("""SELECT arm FROM roy_hint_trials WHERE goal=? AND seq=? AND scope=?
            AND method=? AND revision=? AND sample=?""",
            (row["id"], step["seq"], scope, method, revision, sample)).fetchone()
        return hint if saved and saved[0] != "plain" else ""


def preferences(db, project):
    """На новой цели поощряем воспроизводимый метод в том же проекте.

    Повторная проверка графа, версии навыка и доказательства обязательна.
    Повтор одной задачи или одного ответа не добавляет голосов.
    """
    owner = db.execute("SELECT v FROM meta WHERE k='owner'").fetchone()
    if not owner or not owner[0] or not project:
        return {}
    goals = db.execute("""SELECT id,owner,project,body FROM goals AS g
        WHERE owner=? AND project=? AND state='done'
          AND EXISTS(SELECT 1 FROM goal_log WHERE goal=g.id AND event='final.pass')
        ORDER BY id DESC LIMIT 48""", (owner[0],project)).fetchall()
    scores = defaultdict(set)
    proofs = defaultdict(set)
    for goal in goals:
        if _profile(db, goal) is None:
            continue
        for step in _confirmed(db, goal):
            role, skill, revision = step["role"], step["skill_id"], step["skill_hash"]
            kind = step["kind"]
            method = experience.status(db,project,role,skill,revision).get(kind)
            if not method or method["state"]!="candidate":
                continue
            key = (step["work_type"], role)
            evidence = step["evidence"] if kind=="action" else step["answer"]
            proof = _sample(evidence)
            if proof in proofs[key]:
                continue
            proofs[key].add(proof)
            scores[key].add(_sample(goal["body"]))
    by_work = defaultdict(list)
    for (work, role), jobs in scores.items():
        if len(jobs)>=2:
            by_work[work].append((len(jobs), role))
    # При равенстве нет оснований переопределять выбор исполнителя.
    result = {}
    for work, ranking in by_work.items():
        ranking.sort(reverse=True)
        if len(ranking)==1 or ranking[0][0]>ranking[1][0]:
            result[work]=ranking[0][1]
    return result


_LABELS = {
    "trial": "пока мало данных",
    "recheck": "снята для повторного сравнения на новых целях",
    "tie": "отключена, улучшения нет",
    "regression": "отключена после отказа",
    "stale": "отключена, нужна повторная проверка",
    "apply": "применяется, проверка продолжается",
}


def report(db, rights):
    """Короткая приватная сводка. Открытые чаты её не получают."""
    settings = dict(db.execute("SELECT k,v FROM meta WHERE k IN ('owner','rights')"))
    owner = settings.get("owner")
    if not owner or not isinstance(rights, dict):
        return ""
    allowed = json.loads(settings.get("rights", "{}"))
    rows = []
    for project, access in rights.items():
        if access not in ("read", "submit") or allowed.get(project) not in ("read", "submit"):
            continue
        try:
            scope = _scope(owner, project)
        except ValueError:
            continue
        methods = db.execute("""SELECT t.work,t.revision,t.version,t.base1,t.base2,max(t.goal),t.previous
            FROM roy_hint_trials t JOIN goals g ON t.goal=g.id
            WHERE scope=? AND g.owner=? AND g.project=?
            GROUP BY t.method,t.revision ORDER BY max(t.goal) DESC LIMIT 6""",
            (scope, owner, project))
        for work, revision, version, base1, base2, last, previous in methods:
            if work not in lessons.TRIAL_HINTS:
                continue
            counts, state, _ = _scores(db, owner, project, scope, revision, version, (base1,base2))
            a, n = counts["hint"]
            b, m = counts["plain"]
            link = f"{previous[:8]} → " if previous else ""
            rows.append((last, f"№{last} · {lessons.TRIAL_HINTS[work][0]} · {link}{revision[:8]} · "
                         f"с подсказкой {a}/{n}, без {b}/{m} · {_LABELS[state]}"))
    if not rows:
        return "Сравнений пока нет. Сначала нужны две разные принятые цели одного типа."
    return ("Приёмка с первой попытки на новых целях. Указана последняя цель каждого сравнения.\n"
            + "\n".join(line for _, line in sorted(rows, reverse=True)[:6])
            + f"\nПовторная сверка через {RECHECK_USES} применений или {RECHECK_SECONDS // 86400} дней."
            + "\nПосле отказа подсказка снимается. Редакторы и повторные попытки исключены.")
