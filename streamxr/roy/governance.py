"""Назначения, зависимости и обратная связь. История исполнений отдельно от графа плана."""
import json
import hashlib
import re

from . import assignment, experience, ontology
from .core import CoreError


class InvalidBinding(ValueError):
    """План нужно пересмотреть до следующего выполнения."""


def install(db):
    experience.install(db)
    db.execute("""CREATE TABLE IF NOT EXISTS roy_plans(
        goal INTEGER PRIMARY KEY, project TEXT NOT NULL, graph TEXT NOT NULL, revision TEXT NOT NULL)""")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_plan_pages(
        goal INTEGER NOT NULL, skipped INTEGER NOT NULL, graph TEXT NOT NULL, remaining TEXT NOT NULL,
        revision TEXT NOT NULL, PRIMARY KEY(goal, skipped))""")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_reviews(
        goal INTEGER NOT NULL, seq INTEGER NOT NULL, attempt INTEGER NOT NULL, job TEXT NOT NULL,
        reviewer TEXT NOT NULL, source TEXT NOT NULL, proof TEXT NOT NULL, verdict TEXT NOT NULL,
        PRIMARY KEY(goal,seq,attempt,job))""")
    db.execute("""CREATE TABLE IF NOT EXISTS roy_readbacks(
        operation_id TEXT PRIMARY KEY, binding TEXT NOT NULL, observation_id TEXT UNIQUE,
        observation TEXT, hash TEXT)""")


def _digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


MAX_STEPS = 64


class Schedule(list):
    remaining = ""
    head = ""


def _page_revision(db, row, prior, raw, remaining):
    # A page is bound to the exact preceding jobs and outputs, not just a count.
    # The preceding revision covers all earlier pages recursively.
    owner, project, body = db.execute("SELECT owner,project,body FROM goals WHERE id=?", (row["id"],)).fetchone()
    if (row["project"] != project or ("owner" in row.keys() and row["owner"] != owner)
            or ("body" in row.keys() and row["body"] != body)):
        raise InvalidBinding()
    results = [[s["seq"],s["attempts"],s["job"],s["answer"],s["evidence"]] for s in prior[-8:]]
    return _digest(json.dumps([row["id"],owner,project,body,len(prior),getattr(prior,"head",""),
                               results,raw,remaining],ensure_ascii=False,separators=(",",":")))


def save(db, row, steps, *, completed=(), remaining=""):
    if remaining or completed:
        if (len(completed)+len(steps)>MAX_STEPS or (remaining and len(steps)!=8)
                or not isinstance(remaining,str) or len(remaining)>480
                or not all(s.get("work_type") for s in steps)):
            raise InvalidBinding()
        if completed:
            current=schedule(db,row)
            if (not current.remaining or current.head!=completed.head or current!=completed
                    or not all(s["state"]=="pass" and verified(db,row,s) for s in current)):
                raise InvalidBinding("Предыдущий этап изменился.")
    graph = ontology.build_plan(row["project"], row["id"], steps)
    raw = json.dumps(graph, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    if not completed:
        db.execute("INSERT INTO roy_plans VALUES (?,?,?,?)", (row["id"],row["project"],raw,_digest(raw)))
    if remaining or completed:
        revision=_page_revision(db,row,completed,raw,remaining)
        db.execute("INSERT INTO roy_plan_pages VALUES(?,?,?,?,?)",
                   (row["id"],len(completed),raw,remaining,revision))
        from .goals import log
        log(db,row["id"],"planned.page",len(completed)+1,detail=revision)
    return graph


def restore(db, row):
    saved = db.execute("SELECT project,graph,revision FROM roy_plans WHERE goal=?", (row["id"],)).fetchone()
    if not saved:
        if db.execute("SELECT 1 FROM goal_log WHERE goal=? AND event='planned' AND detail='roy_plans'",
                      (row["id"],)).fetchone():
            raise InvalidBinding("Сохранённый граф плана отсутствует.")
        return None  # прежняя очередь до 0.55.4, без автоматического изменения назначений
    try:
        if saved[0] != row["project"] or _digest(saved[1]) != saved[2]:
            raise InvalidBinding()
        graph = json.loads(saved[1])
        ontology.validate_graph(graph, project_id=row["project"])
        if graph["goal"] != str(row["id"]):
            raise InvalidBinding()
        return graph
    except (KeyError, TypeError, ValueError, RecursionError) as exc:
        raise InvalidBinding("Граф плана требует повторной сверки.") from exc


def links(graph, seq, relation):
    return [b for a, edge, b in graph["edges"] if a == f"step:{seq}" and edge == relation]


def resolve(graph, step):
    if not graph:
        return dict(step)
    seq = step["seq"]
    try:
        nodes = graph["nodes"]
        item = nodes[f"step:{seq}"]
        role, = links(graph, seq, "assignedTo")
        reviewer, = links(graph, seq, "reviewedBy")
        criterion, = links(graph, seq, "hasCriterion")
        skill, = links(graph, seq, "usesSkill")
        if (role.removeprefix("roy-") != step["role"] or item["kind"] != step["kind"]
                or str(step["goal"]) != graph["goal"] or item["taskHash"] != _digest(step["task"])
                or nodes[criterion]["digest"] != _digest(step["criterion"])):
            raise InvalidBinding()
        return dict(step, work_type=item["work_type"], reviewer=reviewer.removeprefix("roy-"),
                    skill_id=nodes[skill]["key"], skill_hash=nodes[skill]["sha256"],
                    depends_on=[nodes[x]["seq"] for x in links(graph,seq,"dependsOn")])
    except (KeyError, TypeError, ValueError) as exc:
        raise InvalidBinding("Назначение или критерий изменились.") from exc


def schedule(db, row):
    graph = restore(db, row)
    saved = db.execute("SELECT * FROM steps WHERE goal=? ORDER BY seq", (row["id"],)).fetchall()
    pages = db.execute("""SELECT skipped,graph,remaining,revision FROM roy_plan_pages
                          WHERE goal=? ORDER BY skipped""",(row["id"],)).fetchall()
    receipts = db.execute("""SELECT seq,detail FROM goal_log WHERE goal=? AND event='planned.page'
                             ORDER BY seq""",(row["id"],)).fetchall()
    if len(pages)!=len(receipts) or len(saved)>MAX_STEPS:
        raise InvalidBinding("Неполная последовательность планов.")
    if not pages:
        if graph and len(saved) != sum(n["type"]=="Step" for n in graph["nodes"].values()):
            raise InvalidBinding("Неполный план.")
        return Schedule(resolve(graph,s) for s in saved)
    records = Schedule()
    for (offset,raw,remaining,revision),stamp in zip(pages,receipts):
        if (not graph or offset!=len(records) or tuple(stamp)!=(offset+1,revision)
                or (offset and not records.remaining)
                or revision!=_page_revision(db,row,records,raw,remaining)):
            raise InvalidBinding("Связь этапов нарушена.")
        try:
            page=json.loads(raw)
            if not offset:
                if page!=graph:
                    raise InvalidBinding()
            else:
                ontology.validate_graph(page,project_id=row["project"])
                if page["goal"]!=graph["goal"]:
                    raise InvalidBinding()
        except (ValueError,TypeError,KeyError,RecursionError) as exc:
            raise InvalidBinding("Граф этапа изменён.") from exc
        size=sum(n["type"]=="Step" for n in page["nodes"].values())
        if (remaining and size!=8) or len(saved)<offset+size:
            raise InvalidBinding()
        for i,s in enumerate(saved[offset:offset+size],1):
            if s["seq"]!=offset+i:
                raise InvalidBinding()
            item=resolve(page,dict(s,seq=i))
            # The whole preceding page is a mandatory checkpoint. Internal
            # dependencies remain the local DAG validated by the ontology.
            item["depends_on"]=list(range(max(1,offset-7),offset+1))+[offset+j for j in item["depends_on"]]
            records.append(dict(item,seq=s["seq"],page_revision=revision))
        records.head,records.remaining=revision,remaining
    if len(saved)!=len(records):
        raise InvalidBinding("Неполный план.")
    return records


def choose(records):
    passed = {s["seq"] for s in records if s["state"]=="pass"}
    awaiting = [s for s in records if s["state"] not in ("pass","ready")]
    if awaiting:
        return awaiting[0]  # одна активная операция, до получения квитанции повтор исключён
    for step in records:
        if step["state"]=="ready" and all(seq in passed for seq in step.get("depends_on",())):
            return step
    if len(passed)!=len(records):
        raise InvalidBinding("Есть незавершённые зависимости.")
    return None


def require_profiles(step):
    if not step.get("work_type"):
        return
    from .executor import _agent, _profile, _read
    try:
        if not assignment.valid_reviewer(step["work_type"],step["role"],step["reviewer"]):
            raise InvalidBinding()
        _agent("roy")
        _agent(step["role"])
        _agent(step["reviewer"])
        # У поставляемой методики может быть местное переопределение.
        # Неактивное правило нельзя вернуть в работу одним лишь выбором роли.
        if "skill_id" in step:
            try:
                local = json.loads(_read(_profile("stream-core","skills.json"),4_194_304))
            except FileNotFoundError:
                local = []
            if not isinstance(local,list) or any(not isinstance(item,dict) or
                    (item.get("id")==step["skill_id"] and item.get("enabled") is False) for item in local):
                raise InvalidBinding("Методика отключена или реестр повреждён.")
    except (CoreError, KeyError, OSError, ValueError, RecursionError) as exc:
        raise InvalidBinding("Профиль недоступен.") from exc


def advice(db, project, step):
    if "skill_id" not in step:
        return ""
    return experience.guidance(db,project,step["role"],step["skill_id"],step["skill_hash"])


def requires_readback(step):
    return step["kind"] == "action" and bool(step.get("work_type"))


def _binding(db, row, step):
    from . import dispatch, readback
    op = dispatch.latest(db, row["id"], step["seq"])
    plan = db.execute("SELECT revision FROM roy_plans WHERE goal=?", (row["id"],)).fetchone()
    if (not op or not plan or op["plan_revision"] != step.get("page_revision",plan[0]) or op["project"] != row["project"]
            or op["attempt"] != step["attempts"] or op["job"] != step["job"]
            or op["phase"] != "received" or op["receipt_status"] != "answered"
            or not op["receipt_hash"] or op["payload_hash"] != _digest(step["task"])
            or (op["remote"] and op["job"] != op["operation_id"])):
        raise InvalidBinding()
    binding = readback._hash([row["id"],row["project"],step["seq"],step["attempts"],step["job"],
                              step["reviewer"],op["operation_id"],op["receipt_hash"],plan[0],
                              step["answer"],step["evidence"]])
    return op, binding


def bind_receipt(db, row, step):
    """Фиксируется в транзакции получения квитанции, до повторного чтения."""
    if requires_readback(step):
        op, binding = _binding(db, row, step)
        db.execute("INSERT INTO roy_readbacks(operation_id,binding) VALUES (?,?)",
                   (op["operation_id"],binding))


def bound_receipt(db, row, step):
    op, binding = _binding(db,row,step)
    entry = db.execute("""SELECT observation_id,observation,hash FROM roy_readbacks
                       WHERE operation_id=? AND binding=?""", (op["operation_id"],binding)).fetchone()
    if not entry:
        raise InvalidBinding()
    return op, binding, entry


def reopen_missing_readback(db, row):
    """Повторить только чтение после /resume. Решение с наблюдением неизменно."""
    if row["phase"] != "steps" or not db.execute(
            "SELECT 1 FROM steps WHERE goal=? AND state='verifying'", (row["id"],)).fetchone():
        return
    step = choose(schedule(db, row))
    if not step or step["state"] != "verifying" or not requires_readback(step):
        return
    _, binding, saved = bound_receipt(db, row, step)
    if any(v is not None for v in saved) or not step["answer"] or not step["evidence"]:
        return
    # До первого подтверждённого наблюдения proof содержит хеш текста квитанции.
    # Отказы проверяющего, основанные на измерении, пересмотреть таким путём нельзя.
    key = (row["id"],step["seq"],step["attempts"],step["job"])
    prior = db.execute("""SELECT reviewer,source,proof,verdict FROM roy_reviews
                       WHERE goal=? AND seq=? AND attempt=? AND job=?""",key).fetchone()
    if not prior:
        return
    if tuple(prior) != (step["reviewer"],"receipt",_digest(step["evidence"]),"blocked"):
        raise InvalidBinding()
    from .goals import log
    detail = dict(zip(("reviewer","source","proof","verdict"),prior),
                  attempt=step["attempts"],binding=binding)
    log(db,row["id"],"review.reopen_read",step["seq"],step["job"],json.dumps(detail,sort_keys=True))
    db.execute("""DELETE FROM roy_reviews WHERE goal=? AND seq=? AND attempt=? AND job=?
               AND reviewer=? AND source=? AND proof=? AND verdict=?""",(*key,*prior))


_COUNT_LABELS={
    "actors": r"акторов|actors",
    "meshes": r"сеток|meshes",
    "variables": r"переменных|variables",
    "visible_nodes": r"слоёв в срезе|слоев в срезе|visible_nodes",
}


def _consistent_count(metric, value, answer):
    # Compare only explicit metric/value statements. For example, Blender
    # object count and mesh count are different even when both are reported.
    label=_COUNT_LABELS.get(metric)
    if not label:
        return True
    numbers=re.findall(r"(?im)(?:^|[·,;\n])\s*(?:"+label+
                       r")\s*[:=—-]?\s*(\d{1,15})\s*(?=$|[·,;.!?\n])",answer)
    return all(int(x)==value for x in numbers)


def valid_observation(row, step, record, since, now=None):
    from . import readback
    if not isinstance(record,dict) or set(record) != {
            "id","source","time","revision","quality","metric","value","unit","dimension","hash"}:
        return False
    work = step.get("work_type")
    if record["id"] == step["job"]:
        return False
    if work == "unreal_scene" and (record["source"] != "ue_session" or record["metric"] not in ("levels", "actors")):
        return False
    if work == "blender_model" and (record["source"] != "blender_session+blender_stats" or record["metric"] != "meshes"):
        return False
    if work == "figma_layout" and (record["source"] != "figma_session+figma_tree" or record["metric"] != "visible_nodes"):
        return False
    if work == "figma_tokens" and (record["source"] != "figma_session+figma_token_snapshot" or record["metric"] != "variables"):
        return False
    if work in ("project_status","backlog"):
        expected={"sx_desktop+list_tasks":"visible_tasks"}
        if work=="project_status":
            expected["sx_desktop"]="ready_projects"
        else:
            expected["list_tasks"]="visible_tasks"
        if (not isinstance(record["source"],str) or record["source"] not in expected
                or record["metric"]!=expected[record["source"]]
                or type(record["value"]) is not int
                or (record["metric"]=="ready_projects" and record["value"]!=1)
                or record["value"]>8):
            return False
    if (work and work not in ("project_status","backlog","unreal_scene","blender_model",
                              "figma_layout","figma_tokens")):
        return False
    if (not isinstance(record["metric"],str)
            or not _consistent_count(record["metric"],record["value"],step["answer"])):
        return False
    data = dict(record)
    digest = data.pop("hash")
    return (record["quality"] == "verified" and type(record["time"]) is int
            and type(since) is int and since <= record["time"] and (now is None or record["time"] <= now)
            and type(record["value"]) is int and record["value"] >= 0
            and record["unit"] == "1" and record["dimension"] == "count"
            and all(isinstance(record[k],str) and re.fullmatch(pattern,record[k])
                    for k,pattern in (("id","[a-f0-9]{32}"),("revision","[a-f0-9]{64}"),
                                      ("source","[a-z_+]{1,60}"),("metric","[a-z_]{1,40}")))
            and digest == readback._hash([data,row["project"],step["job"],step["answer"],step["evidence"]]))


def observe(db, row, step, verdict, observation=None):
    if "skill_id" not in step or not step.get("job"):
        return
    evidence = step["evidence"] if step["kind"]=="action" else step["answer"]
    source = "receipt" if step["kind"]=="action" else "answer"
    if step.get("page_revision") and source=="answer":
        _,evidence=_binding(db,row,step)
    if requires_readback(step):
        op, binding, prior = bound_receipt(db,row,step)
        if verdict == "pass" and not observation:
            raise InvalidBinding()
        if observation is not None:
            if not valid_observation(row,step,observation,op["ack_time"]):
                raise InvalidBinding()
            encoded = json.dumps(observation,sort_keys=True,separators=(",",":"))
            values = (observation["id"],encoded,observation["hash"])
            if prior[0] is None:
                saved = db.execute("""UPDATE OR IGNORE roy_readbacks SET observation_id=?,observation=?,hash=?
                                    WHERE operation_id=? AND observation_id IS NULL""",(*values,op["operation_id"]))
                if not saved.rowcount:
                    raise InvalidBinding()
            elif tuple(prior) != values:
                raise InvalidBinding()
            evidence = binding + encoded
    added = db.execute("INSERT OR IGNORE INTO roy_reviews VALUES(?,?,?,?,?,?,?,?)",
               (row["id"],step["seq"],step["attempts"],step["job"],step["reviewer"],source,_digest(evidence),verdict))
    if not added.rowcount:
        prior=db.execute("""SELECT reviewer,source,proof,verdict FROM roy_reviews
            WHERE goal=? AND seq=? AND attempt=? AND job=?""",
            (row["id"],step["seq"],step["attempts"],step["job"])).fetchone()
        if not prior or tuple(prior)!=(step["reviewer"],source,_digest(evidence),verdict):
            raise InvalidBinding("По этому результату уже сохранено другое решение.")
        return
    # Missing telemetry is a transport problem, not an assessment of the
    # agent's skill. Count only verdicts backed by independent observations.
    if verdict in ("pass","retry","blocked") and (not requires_readback(step) or observation is not None):
        experience.record(db,row["project"],step["role"],step["skill_id"],step["skill_hash"],
                          row["id"],step["seq"],verdict=="pass",step["kind"])


def verified(db,row,step):
    if not step.get("work_type"):
        return True
    evidence=step["evidence"] if step["kind"]=="action" else step["answer"]
    if step.get("page_revision") and step["kind"]=="answer":
        if not evidence:
            return False
        try:
            _,evidence=_binding(db,row,step)
        except InvalidBinding:
            return False
    if requires_readback(step):
        try:
            op, binding, saved = bound_receipt(db,row,step)
            if not evidence or not saved[0] or not saved[1]:
                return False
            record = json.loads(saved[1])
            if (saved[0] != record["id"] or saved[2] != record["hash"]
                    or not valid_observation(row,step,record,op["ack_time"])):
                return False
            evidence = binding + saved[1]
        except (ValueError,TypeError,KeyError,RecursionError):
            return False
    return bool(evidence and db.execute("""SELECT 1 FROM roy_reviews WHERE goal=? AND seq=? AND job=?
             AND attempt=? AND reviewer=? AND source=? AND proof=? AND verdict='pass'""",
             (row["id"],step["seq"],step["job"],step["attempts"],step["reviewer"],
              "receipt" if step["kind"]=="action" else "answer",_digest(evidence))).fetchone())
