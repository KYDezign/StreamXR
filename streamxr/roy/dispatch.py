"""Атомарная выдача шага и учёт квитанций. В транзакциях нет вызовов модели и HTTP."""
from contextlib import contextmanager
import secrets
from uuid import uuid4

import hashlib
import json
from .editor_progress import editor_progress

WARN_SECONDS = 30
LEASE_SECONDS = 120
MAX_SECONDS = 600
MAX_ATTEMPTS = 3


@contextmanager
def locked(db):
    # SELECT внутри обычного "with db" в Python не открывает транзакцию.
    if db.in_transaction:
        yield
        return
    with db:
        db.execute("BEGIN IMMEDIATE")
        yield


def install(db):
    db.execute("""CREATE TABLE IF NOT EXISTS roy_operations(
      serial INTEGER PRIMARY KEY, operation_id TEXT UNIQUE NOT NULL, idempotency_key TEXT UNIQUE NOT NULL,
      project TEXT NOT NULL, goal INTEGER NOT NULL, seq INTEGER NOT NULL, attempt INTEGER NOT NULL,
      phase TEXT NOT NULL, job TEXT UNIQUE, lease_until INTEGER NOT NULL, remote INTEGER DEFAULT 0,
      progress_seq INTEGER DEFAULT 0, warned INTEGER DEFAULT 0, lease_owner TEXT, goal_epoch INTEGER DEFAULT 0,
      plan_revision TEXT, payload_hash TEXT, side_effect_class TEXT, receipt_hash TEXT, receipt_status TEXT,
      ack_time INTEGER, max_attempts INTEGER DEFAULT 3, last_error TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS roy_by_step ON roy_operations(goal,seq,serial)")
    db.execute("CREATE TABLE IF NOT EXISTS roy_epochs(goal INTEGER PRIMARY KEY,epoch INTEGER NOT NULL)")
    with locked(db):
        # Авария между началом передачи и возвратом HTTP. Восстанавливаем только опрос.
        for n, seq in db.execute("SELECT goal,seq FROM steps WHERE state='sending'").fetchall():
            op = latest(db,n,seq)
            # A local read has no editor side effect. Keep its consumed attempt.
            if (op and op['phase']=='preparing' and op['remote']==0
                    and op['side_effect_class']=='read' and op['job'] is None
                    and op['attempt'] < MAX_ATTEMPTS
                    and db.execute("""UPDATE steps SET state='ready',sent=NULL WHERE goal=? AND seq=?
                                     AND attempts=? AND job IS NULL AND kind='answer'""",
                                   (n,seq,op['attempt'])).rowcount):
                phase(db,op,'interrupted')
                from .goals import log
                log(db,n,'dispatch.resume_read',seq)
                continue
            if op and op['phase']=='publishing' and op['remote']:
                job = op['operation_id']
                db.execute("UPDATE steps SET job=?,state='pending' WHERE goal=? AND seq=?",(job,n,seq))
                db.execute("UPDATE roy_operations SET job=?,phase='pending' WHERE operation_id=?",(job,job))
                continue
            db.execute("UPDATE steps SET state='unknown' WHERE goal=? AND seq=?",(n,seq))
            if op:
                phase(db,op,'unknown')
            db.execute("""UPDATE goals SET state='blocked', note='Исход передачи неизвестен. Повтор исключён.'
                          WHERE state IN ('active','paused') AND id=?""",(n,))


def latest(db,n,seq):
    cur = db.execute("SELECT * FROM roy_operations WHERE goal=? AND seq=? ORDER BY serial DESC LIMIT 1",(n,seq))
    row=cur.fetchone()
    return dict(zip((c[0] for c in cur.description),row)) if row else None


def phase(db,op,value):
    if op:
        db.execute("UPDATE roy_operations SET phase=? WHERE operation_id=?",(value,op['operation_id']))


def claim(runner,row,step):
    db,n,seq=runner.db,row['id'],step['seq']
    with locked(db):
        live=runner.current(n)
        from . import goal_profile
        if live and not goal_profile.current(db,live):raise goal_profile.ProfileChanged()
        if (runner.stop.is_set() or not live or live['phase']!='steps' or live['project']!=row['project']
                or live['owner']!=row['owner'] or live['body']!=row['body']):
            return None
        from . import governance
        # Под блокировкой заново сверяем тот же план и квитанции предшественников.
        records=governance.schedule(db,live)
        active=governance.choose(records)
        if not active or active['state']!='ready' or active['seq']!=seq:
            return None
        if any(active.get(k)!=step.get(k) for k in ('role','task','criterion','kind','attempts','reason',
                                                   'work_type','reviewer','depends_on','skill_hash','page_revision')):
            raise governance.InvalidBinding()
        if any(s['state']=='pass' and not governance.verified(db,live,s) for s in records):
            raise governance.InvalidBinding()
        if active['attempts']>=MAX_ATTEMPTS:
            raise governance.InvalidBinding("Исчерпан предел попыток.")
        safe=runner.executor.safe_retry(step)
        if active['attempts'] and not safe:
            raise governance.InvalidBinding("Доработка не может стать записью.")
        now=int(runner.clock())
        if not db.execute("""UPDATE steps SET state='sending',attempts=attempts+1,sent=?
                WHERE goal=? AND seq=? AND state='ready' AND job IS NULL""",(now,n,seq)).rowcount:
            raise governance.InvalidBinding()
        operation=uuid4().hex
        db.execute("""INSERT INTO roy_operations(operation_id,idempotency_key,project,goal,seq,attempt,phase,lease_until)
                  VALUES(?,?,?,?,?,?,'preparing',?)""",
                  (operation,secrets.token_hex(32),row['project'],n,seq,step['attempts']+1,now+LEASE_SECONDS))
        db.execute("""UPDATE roy_operations SET lease_owner=?,goal_epoch=COALESCE((SELECT epoch FROM roy_epochs WHERE goal=?),0),
                      plan_revision=COALESCE(?,(SELECT revision FROM roy_plans WHERE goal=?)),payload_hash=?,side_effect_class=?
                      WHERE operation_id=?""",(runner.instance,n,active.get("page_revision"),n,hashlib.sha256(step['task'].encode()).hexdigest(),
                                               'read' if safe else 'mutation',operation))
        from .goals import log
        log(db,n,'dispatch',seq,detail=step['role'])
        return latest(db,n,seq)


def live_claim(runner,op):
    from . import governance
    n,seq=op['goal'],op['seq']
    row=runner.current(n)
    from . import goal_profile
    if not (not runner.stop.is_set() and row and goal_profile.current(runner.db,row)
        and row['phase']=='steps' and row['project']==op['project']
        and runner.db.execute("""SELECT 1 FROM roy_operations o JOIN steps s USING(goal,seq)
               WHERE o.operation_id=? AND o.phase='preparing' AND o.attempt=s.attempts
               AND s.state='sending' AND o.lease_owner=? AND o.lease_until>?
               AND o.goal_epoch=COALESCE((SELECT epoch FROM roy_epochs WHERE goal=o.goal),0)
               AND o.plan_revision=? AND o.payload_hash=?""",
               (op['operation_id'],runner.instance,int(runner.clock()),op['plan_revision'],op['payload_hash'])).fetchone()):
        return False
    try:
        records=governance.schedule(runner.db,row)
        current=governance.choose(records)
        if not current or current['seq']!=seq or current['state']!='sending':
            return False
        root=runner.db.execute("SELECT revision FROM roy_plans WHERE goal=?",(n,)).fetchone()
        return bool(root and current.get("page_revision",root[0])==op["plan_revision"]
                    and hashlib.sha256(current['task'].encode()).hexdigest()==op["payload_hash"]
                    and all(s["state"]!="pass" or governance.verified(runner.db,row,s) for s in records))
    except governance.InvalidBinding:
        return False


def publishing(runner,op):
    with locked(runner.db):
        if op['attempt']>1 or not live_claim(runner,op):
            return False
        runner.db.execute("""UPDATE roy_operations SET phase='publishing',remote=1,lease_until=?
                          WHERE operation_id=?""",(int(runner.clock())+LEASE_SECONDS,op['operation_id']))
        return True


def epoch(db,n):
    """Версия управления целью. Пауза или отзыв прав отменяют начатую сверку."""
    row=db.execute("SELECT epoch FROM roy_epochs WHERE goal=?", (n,)).fetchone()
    return row[0] if row else 0


def fence(db,n,core=None):
    """Фиксируется раньше /stop. Сетевая передача могла начаться, ответа ещё нет."""
    db.execute("""INSERT INTO roy_epochs VALUES(?,1)
                  ON CONFLICT(goal) DO UPDATE SET epoch=epoch+1""",(n,))
    for seq, in db.execute("SELECT seq FROM steps WHERE goal=? AND state='sending'",(n,)).fetchall():
        op=latest(db,n,seq)
        if not op:
            continue
        if op['phase']=='preparing':
            phase(db,op,'cancelled')
        elif op['phase']=='publishing':
            if core is None:
                from .core import Core
                core=Core()
            if core.cancel_submission(op['project'],op['operation_id'],op['idempotency_key']) is True:
                phase(db,op,'cancelled')


def accepted(runner,op,job):
    from .goals import log
    db,n,seq=runner.db,op['goal'],op['seq']
    with locked(db):
        current=latest(db,n,seq)
        if not current or current['operation_id']!=op['operation_id'] or current['phase']=='cancelled':
            from .executor import DispatchCancelled
            raise DispatchCancelled()
        if current['remote'] and job!=op['operation_id']:
            raise ValueError()
        if db.execute("SELECT 1 FROM goal_log WHERE job=? LIMIT 1",(job,)).fetchone():
            raise ValueError()
        now=int(runner.clock())
        db.execute("UPDATE roy_operations SET phase='pending',job=?,lease_until=? WHERE operation_id=?",
                   (job,now+LEASE_SECONDS,op['operation_id']))
        if db.execute("""UPDATE steps SET state='pending',job=?,sent=? WHERE goal=? AND seq=?
                      AND state='sending' AND attempts=?""",(job,now,n,seq,op['attempt'])).rowcount!=1:
            raise ValueError()
        if runner.current(n):
            runner.advance(n,'steps')
        log(db,n,'accepted.step',seq,job)


def terminal(runner,step,state,note):
    from .goals import log
    db,n,seq=runner.db,step['goal'],step['seq']
    with locked(db):
        if not runner.current(n):
            return
        op=latest(db,n,seq)
        if not db.execute("""UPDATE steps SET state=? WHERE goal=? AND seq=? AND state=?
                          AND job IS ?""",(state,n,seq,step['state'],step['job'])).rowcount:
            return
        phase(db,op,state)
        if op:
            db.execute("UPDATE roy_operations SET last_error=? WHERE operation_id=?",(state,op['operation_id']))
        log(db,n,'receipt.'+state,seq,step['job'])
        runner.defer(n,note,True,'receipt')


def expire(runner,n):
    """Лимит ожидания действует и при недоступном редакторе или смене проекта."""
    for step in runner.db.execute("SELECT * FROM steps WHERE goal=? AND state IN ('pending','unknown')",(n,)).fetchall():
        op=latest(runner.db,n,step['seq'])
        until=op['lease_until'] if op else (step['sent'] or 0)+LEASE_SECONDS
        if int(runner.clock())>=until:
            terminal(runner,step,'lost','Истёк срок ожидания квитанции. Результат неизвестен. /resume проверит только этот же номер.')
            return True
    return False

def interrupted(runner,op,step,cancelled=False):
    """Только подтверждённая отмена может вернуть шаг до выдачи. Доставка с пропавшим
    ответом сверяется по заранее зарезервированному ID, без второй команды записи."""
    from .goals import log
    db,n,seq=runner.db,op['goal'],op['seq']
    with locked(db):
        current=latest(db,n,seq)
        if not current or current['operation_id']!=op['operation_id']:
            return
        if current['phase']=='cancelled' or (cancelled and not current['remote']):
            db.execute("""UPDATE steps SET state='ready',sent=NULL,attempts=attempts-1
                       WHERE goal=? AND seq=? AND state='sending'""",(n,seq))
            phase(db,op,'cancelled')
            log(db,n,'dispatch.cancelled',seq)
            return
        if current['remote']:
            job=op['operation_id']
            db.execute("UPDATE steps SET state='unknown',job=? WHERE goal=? AND seq=? AND state='sending'",
                       (job,n,seq))
            db.execute("UPDATE roy_operations SET phase='unknown',job=? WHERE operation_id=?",(job,job))
            log(db,n,'dispatch.unknown',seq,job)
            if runner.current(n):
                runner.advance(n,'steps',3)
                runner.notify(n,f'Передача шага {seq} не подтверждена. Проверяю {job} без повторной отправки.')
        elif runner.executor.safe_retry(step):
            db.execute("UPDATE steps SET state='ready' WHERE goal=? AND seq=? AND state='sending'",(n,seq))
            phase(db,op,'failed')
            runner.defer(n,'Модель или профиль агента недоступны. Повторю безопасный шаг.',issue='dispatch')
        else:
            db.execute("UPDATE steps SET state='unknown' WHERE goal=? AND seq=? AND state='sending'",(n,seq))
            phase(db,op,'unknown')
            runner.defer(n,'Не удалось подтвердить отправку. Сверьте очередь СТРИМа.',True,'dispatch')


def reconcile(db,n,now):
    row=db.execute("SELECT * FROM steps WHERE goal=? AND state IN ('lost','unknown','sending')",(n,)).fetchone()
    if not row:
        return True
    if row['state']=='sending' or not row['job']:
        return False
    op=latest(db,n,row['seq'])
    # Разрешён только запрос уже выданной квитанции. Старую операцию не переиздаём.
    if (not op or op['job']!=row['job'] or op['attempt']!=row['attempts']
            or op['phase'] not in ('unknown','lost') or (op['remote'] and op['operation_id']!=row['job'])):
        return False
    # Новое окно для чтения квитанции не продлевает права старой команды
    # на исполнение в редакторе, даже если его очередь пережила таймаут.
    if op['remote'] and op['goal_epoch']==epoch(db,n):
        db.execute("""INSERT INTO roy_epochs VALUES(?,1)
                      ON CONFLICT(goal) DO UPDATE SET epoch=epoch+1""",(n,))
    db.execute("UPDATE roy_operations SET phase='pending',lease_until=? WHERE operation_id=?",
               (now+15,op['operation_id']))
    db.execute("UPDATE steps SET state='pending' WHERE goal=? AND seq=?",(n,row['seq']))
    return True

def receipt_event(db,op,receipt,now):
    if op:
        digest=hashlib.sha256(json.dumps(receipt,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
        db.execute("""UPDATE roy_operations SET phase='received',receipt_hash=?,receipt_status=?,ack_time=?
                      WHERE operation_id=?""",(digest,receipt['status'],now,op['operation_id']))


def wait_for_progress(runner,row,step,op,receipt):
    now=int(runner.clock())
    db,n,seq=runner.db,row['id'],step['seq']
    since=step['sent']
    progress=0
    if op and op['remote'] and receipt.get('state')=='accepted' and receipt.get('projectId')==op['project']:
        progress=editor_progress(step['job'],op['project'],since,op['progress_seq'],now)
    with locked(db):
        if not runner.current(n) or expire(runner,n):
            return
        if op:
            op=latest(db,n,seq)
            if op['job']!=step['job'] or op['phase'] not in ('unknown','pending'):
                return
            if progress>op['progress_seq']:
                until=min(since+MAX_SECONDS,progress//1000+LEASE_SECONDS)
                db.execute("""UPDATE roy_operations SET progress_seq=?,lease_until=MAX(lease_until,?)
                              WHERE operation_id=?""",(progress,until,op['operation_id']))
                from .goals import log
                log(db,n,'editor.progress',seq,step['job'],str(progress))
                db.execute("UPDATE goals SET note='Получен новый результат редактора' WHERE id=?",(n,))
            elif now-since>=WARN_SECONDS and not op['warned'] and not op['progress_seq']:
                runner.notify(n,f'Шаг {seq} · 30 с без подтверждения результата. Продолжаю проверку.')
                db.execute("UPDATE roy_operations SET warned=1 WHERE operation_id=?",(op['operation_id'],))
                db.execute("UPDATE goals SET note='Ожидаю квитанцию' WHERE id=?",(n,))
        db.execute("UPDATE goals SET due=? WHERE id=?",(now+5,n))


def outstanding(db,n):
    return db.execute("""SELECT * FROM steps WHERE goal=? AND
           (state IN ('pending','unknown','lost') OR (state='sending' AND EXISTS
            (SELECT 1 FROM roy_operations o WHERE o.goal=steps.goal AND o.seq=steps.seq AND o.phase='publishing')))
           LIMIT 1""",(n,)).fetchone()


def drain(runner,row):
    """После /stop читаем только итог принятой операции. Ничего больше не запускается."""
    db,n,now=runner.db,row['id'],int(runner.clock())
    step=outstanding(db,n)
    op=latest(db,n,step['seq']) if step else None
    result=None
    if step and op and op['project']==row['project'] and op['lease_until']>now and step['job']:
        try:
            opts={'idempotency_key':op['idempotency_key']} if op['remote'] else {}
            receipt=runner.executor.result(row['project'],step['job'],**opts)
            if receipt.get('projectId')==row['project'] and receipt.get('status') in ('answered','cancelled','failed','error'):
                result=receipt
        except (ValueError,RuntimeError,OSError):
            result=None  # До истечения срока опрашиваем только исходную операцию.
    with locked(db):
        if not db.execute("SELECT 1 FROM goals WHERE id=? AND state='stopping'",(n,)).fetchone():
            return
        if result:
            receipt_event(db,op,result,now)
            db.execute("UPDATE steps SET state='settled' WHERE goal=? AND seq=?",(n,step['seq']))
        elif op and op['phase']!='cancelled' and op['lease_until']>now:
            db.execute("UPDATE goals SET due=? WHERE id=?",(now+5,n))
            return
        uncertain=step and not result and (not op or op['phase']!='cancelled')
        if uncertain:
            phase(db,op,'lost')
            db.execute("UPDATE steps SET state='lost' WHERE goal=? AND seq=?",(n,step['seq']))
        state='unconfirmed' if uncertain else 'stopped'
        msg=('Новые шаги запрещены. Нет квитанции уже выданной операции. Остановка не подтверждена.'
             if uncertain else 'Остановка подтверждена. Выданная операция завершилась, новых шагов не будет.')
        db.execute("UPDATE goals SET state=?,note=? WHERE id=?",(state,msg,n))
        from .goals import log
        log(db,n,state)
        runner.notify(n,msg)
