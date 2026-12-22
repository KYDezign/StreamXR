"""Persistent objectives. Only the receiver can enqueue and control them."""
import json
import re
import sqlite3
import time

from . import dispatch, escalation, governance, readback, brain, reconstruction, goal_profile
from .planning import goal_status, text_only
from .core import CoreError
from .executor import DispatchCancelled, Executor


def install(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS goals(
        id INTEGER PRIMARY KEY, owner INTEGER NOT NULL, project TEXT NOT NULL, title TEXT NOT NULL,
        body TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'active', phase TEXT NOT NULL DEFAULT 'plan',
        due INTEGER DEFAULT 0, note TEXT DEFAULT '', failures INTEGER DEFAULT 0, created INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS steps(
        goal INTEGER NOT NULL, seq INTEGER NOT NULL, role TEXT NOT NULL, task TEXT NOT NULL,
        criterion TEXT NOT NULL, kind TEXT NOT NULL, state TEXT DEFAULT 'ready',
        job TEXT UNIQUE, answer TEXT DEFAULT '', evidence TEXT DEFAULT '', reason TEXT DEFAULT '',
        attempts INTEGER DEFAULT 0, sent INTEGER, PRIMARY KEY(goal,seq));
    CREATE TABLE IF NOT EXISTS roy_task_goals(n INTEGER PRIMARY KEY,goal INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS goal_log(
        goal INTEGER, stamp INTEGER, seq INTEGER, event TEXT, job TEXT, detail TEXT);
    """)
    db.execute("CREATE TABLE IF NOT EXISTS roy_group_goals(goal INTEGER PRIMARY KEY)")
    escalation.install(db)
    governance.install(db)
    dispatch.install(db)
    goal_profile.install(db)


def allowed(db, row):
    settings = dict(db.execute("SELECT k,v FROM meta WHERE k IN ('owner','rights')"))
    return (settings.get('owner') == str(row['owner'])
            and json.loads(settings.get('rights', '{}')).get(row['project']) == 'submit')


def log(db, n, event, seq=0, job=None, detail=''):
    db.execute("INSERT INTO goal_log VALUES(?,?,?,?,?,?)", (n, int(time.time()), seq, event, job, detail))


LABELS = {'active':'В работе', 'paused':'На паузе', 'done':'Проверено',
          'blocked':'Нужна проверка', 'stopped':'Остановлена',
          'stopping':'Ожидает остановки', 'unconfirmed':'Остановка не подтверждена'}
PHASE = {'plan':'Планирую', 'steps':'Выполнение', 'check':'Проверяю итог'}
ROUTE = ('/goal','/goals','/pause','/resume','/stop')


def controls(n, state):
    if state not in ('active', 'paused', 'blocked'):
        return None
    buttons = [('Проверить', f'goals:{n}'), ('Остановить', f'stop:{n}')]
    buttons.insert(1, ('Пауза',f'pause:{n}') if state == 'active' else ('Продолжить',f'resume:{n}'))
    return [buttons]


def command(roy, cmd, arg):
    if cmd in ('/stop','/pause','/resume'):
        with dispatch.locked(roy.db):
            return _command(roy,cmd,arg)
    return _command(roy,cmd,arg)


def _command(roy, cmd, arg, *, expected_project=None):
    from .bot import SECRET, clean
    db = roy.db
    if cmd == '/goal':
        if not arg or len(arg) > 4400 or SECRET.search(arg):
            roy.queue('Напишите /goal и цель до 4 400 знаков без паролей. Начну сам и проверю каждый шаг. Например, /goal Проверь готовность проекта и открытые задачи.')
            return
        project = roy.active(goal_status(roy.core.status(), arg))
        if expected_project is not None and project['id'] != expected_project:
            raise CoreError('Сменился проект. Подтверждение не принято.')
        roy.require_project(project['id'], True)
        existing = db.execute("""SELECT id FROM goals WHERE owner=? AND project=? AND body=?
                              AND state IN ('active','paused','blocked','stopping','unconfirmed')""",
                              (roy.owner,project['id'],arg)).fetchone()
        if existing:
            roy.queue(f"Уже есть такая цель №{existing[0]}. См. /goals {existing[0]}.")
            return existing[0]
        n = db.execute('INSERT INTO goals(owner,project,title,body,created) VALUES(?,?,?,?,?)',
                       (roy.owner,project['id'],project['name'],arg,int(roy.now()))).lastrowid
        if (getattr(roy, "_incoming", None) or (roy.owner,roy.owner))[1] != roy.owner:
            db.execute("INSERT INTO roy_group_goals VALUES(?)",(n,))
        log(db, n, 'accepted')
        roy.queue(f"Цель №{n} · {project['name']}\nРазберу на шаги и проверю результат.\n{clean(arg,360)}",
                  controls(n,'active'))
        return n
    number = arg.strip().lstrip('#№')
    if number and not re.fullmatch(r'[1-9]\d{0,11}', number):
        roy.queue('Укажите номер цели. Например, /goals 1.')
        return
    visible = [r for r in db.execute("SELECT * FROM goals WHERE owner=? ORDER BY id DESC",(roy.owner,))
               if r['project'] in roy.rights() and (not number or str(r['id']) == number)]
    if not number and cmd != '/goals':
        visible = [r for r in visible if r['state'] in ('active','paused','blocked')]
    if not visible:
        roy.queue('Нет доступных целей. Новая цель — /goal и её описание.')
        return
    if len(visible)>1 and not number:
        roy.queue('Уточните номер цели\n'+'\n'.join(
            f"№{r['id']} · {LABELS[r['state']]} · {clean(r['body'],75)}" for r in visible[:8]),
            [[('Цель №'+str(r['id']),f"goals:{r['id']}")] for r in visible[:8]])
        return
    row = visible[0]
    n, state = row['id'], row['state']
    if cmd == '/goals':
        text = [f"Цель №{n} · {row['title']} · {LABELS[state]}", clean(row['body'],350)]
        if (getattr(roy,"_incoming",None) or (roy.owner,roy.owner))[:2] == (roy.owner,roy.owner):
            from . import scene_worker
            job = scene_worker.entry(db,n)
            if job:
                from . import project_progress
                progress = {}
                try:
                    project_progress._scene(row,job,(),progress)
                except (KeyError,ValueError,TypeError):
                    text.append("Журнал требует сверки с проектом.")
                else:
                    if progress["catalog"]:
                        text.append(f'По текущей методике {progress["studies"]} из {progress["catalog"]}'
                                    f' · на проверку {progress["review"]} · на доработку {progress["returned"]}')
                    if progress.get("lesson"):
                        lesson = progress["lesson"]
                        text.append(f'Навык v{lesson["version"]} · полных переносов {lesson["transferred"]}'
                                    f' · сравнений версий {lesson["compared"]}')
                        from . import scene_experience
                        stats = scene_experience.summary(json.loads(job["state_json"]))
                        if stats["recurring"] or stats["withdrawn"]:
                            text.append(f'Повторяющихся замечаний по категориям · {stats["recurring"]} '
                                        f'· снято рекомендаций при ухудшении · {stats["withdrawn"]}')
        steps=db.execute("SELECT * FROM steps WHERE goal=? ORDER BY seq",(n,)).fetchall()
        if len(steps)>8:
            passed=sum(s['state']=='pass' for s in steps)
            text.append(f"Проверено {passed} из {len(steps)} запланированных шагов. Последний этап")
            steps=steps[((len(steps)-1)//8)*8:]
        for step in steps:
            flag = {'pass':'✓','pending':'…','verifying':'◉','ready':'○','sending':'↑'}.get(step['state'],'!')
            text.append(f"{flag} {step['seq']} · {step['role']} · {clean(step['task'],125)}")
            if step['state'] in ('unknown','lost'):
                text.append(('Нет квитанции' if step['state']=='lost' else 'Исход неизвестен')+
                            (' · '+step['job'] if step['job'] else ''))
            if step['state']=='pass':
                text.append(clean(step['answer'],160))
        if row['note']:
            text.append(row['note'])
        elif state=='active':
            text.append(PHASE[row['phase']])
        roy.queue('\n'.join(text), controls(n,state))
        return
    if state in ('stopping','unconfirmed'):
        roy.queue('Выдача новых шагов остановлена. Ожидается сверка последней операции.')
        return
    if state in ('done','stopped'):
        roy.queue('Цель уже завершена. Для нового запуска задайте новую цель.')
        return
    if cmd == '/resume':
        roy.require_project(row['project'],True)
        if state=='active':
            roy.queue('Эта цель уже в работе.')
            return
        if not dispatch.reconcile(db,n,int(roy.now())):
            roy.queue('Передача не подтверждена. Повторять её нельзя. Проверьте очередь в СТРИМе.')
            return
        try:
            governance.reopen_missing_readback(db,row)
        except governance.InvalidBinding:
            roy.queue('Квитанция и сохранённый план расходятся. Повторное чтение отменено.')
            return
        # Возобновление не обнуляет израсходованные попытки.
    else:
        dispatch.fence(db,n,roy.core)
    dest = {'/stop':'stopped','/pause':'paused','/resume':'active'}[cmd]
    if dest=='stopped' and dispatch.outstanding(db,n):
        dest='stopping'
    db.execute("UPDATE goals SET state=?,due=0,failures=0,note='' WHERE id=?", (dest,n))
    log(db,n,dest)
    note = '' if dest=='active' else '\nНовых шагов не запущу. Принятое СТРИМом поручение может завершиться.'
    roy.queue(f'Цель №{n} · {LABELS[dest]}'+note, controls(n,dest))


def guard_permissions(db):
    for row in db.execute("SELECT * FROM goals WHERE state='active'").fetchall():
        if not allowed(db,row):
            dispatch.fence(db,row['id'])
            db.execute("UPDATE goals SET state='paused',note='Изменились права проекта' WHERE id=?",(row['id'],))
            log(db,row['id'],'permission.revoked')


class Runner:
    """One local execution lane. Network calls never hold SQLite write transactions."""
    def __init__(self,db,core,executor,planner,stop,clock=time.time):
        from .bot import ROLES,clean
        self.db,self.core,self.executor,self.planner=db,core,executor,planner
        self.stop,self.clock,self.clean=stop,clock,clean
        self.roles={key:label for key,label,_ in ROLES}
        self.roles.setdefault('roy','Рой')
        from uuid import uuid4
        self.instance=uuid4().hex
        self._last_goal=0

    def current(self,n):
        row=self.db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        return row if row and row['state']=='active' and allowed(self.db,row) else None

    def notify(self,n,text):
        r=self.db.execute("SELECT * FROM goals WHERE id=?",(n,)).fetchone()
        if r and allowed(self.db,r):
            self.db.execute("INSERT INTO outbox(owner,body,buttons) VALUES(?,?,?)",
                (r['owner'],self.clean(f"Цель №{n} · {r['title']}\n{text}",3600),json.dumps(controls(n,r['state']))))

    def defer(self,n,note,blocked=False,issue=None):
        with dispatch.locked(self.db):
            row=self.current(n)
            if not row:
                return
            asked=issue and escalation.request(self,n,issue)
            count=row['failures']+1
            due=int(self.clock())+max(60 if asked else 0,min(300,5 * 2**min(6,count-1)))
            if not blocked:
                limit=self.db.execute("""SELECT MIN(lease_until) FROM roy_operations
                       WHERE goal=? AND phase IN ('unknown','pending') AND job IS NOT NULL""",(n,)).fetchone()[0]
                if limit is not None:
                    due=min(due,limit)
            self.db.execute('UPDATE goals SET state=?,due=?,note=?,failures=? WHERE id=?',
                ('blocked' if blocked else 'active',due,note,count,n))
            if row['note']!=note or blocked:
                log(self.db,n,'blocked' if blocked else 'wait',detail=note)
                self.notify(n,note+('\nНужна проверка владельца.' if blocked else '\nПроверю снова автоматически.'))

    def advance(self,n,phase,delay=0):
        self.db.execute("UPDATE goals SET phase=?,due=?,failures=0,note='' WHERE id=?",
                        (phase,int(self.clock())+delay,n))

    def tick(self):
        row=self.db.execute("""SELECT * FROM goals WHERE state IN ('active','stopping') AND due<=?
                              ORDER BY state!='stopping',id<=?,id LIMIT 1""",
                            (int(self.clock()),self._last_goal)).fetchone()
        if not row or self.stop.is_set():
            return False
        n=row['id']
        self._last_goal=n
        if row['state']=='stopping':
            dispatch.drain(self,row)
            return True
        if not allowed(self.db,row):
            with dispatch.locked(self.db):
                guard_permissions(self.db)
            return True
        from . import scene_worker
        scene=scene_worker.entry(self.db,n)
        if scene is not None:
            scene_worker.advance(self,row,scene)
            return True
        private = not self.db.execute("SELECT 1 FROM roy_group_goals WHERE goal=?", (n,)).fetchone()
        try:
            with goal_profile.bound(self.db,row,private=private):
                return self._run_phase(row,n)
        except goal_profile.ProfileChanged as exc:
            self.defer(n,str(exc),True)
            return True

    def _run_phase(self,row,n):
        try:
            if row['phase']=='steps' and dispatch.expire(self,n):
                return True
            status=goal_status(self.core.status(row['project']), row['body'])
            if not status['ready'] or not status['actions']:
                raise CoreError('not ready')
            if self.stop.is_set() or not self.current(n):
                return False
            if brain.remote():
                status["model"]=brain.remote()["model"]
            if row['phase']=='plan':
                self.plan(row,status['model'])
            elif row['phase']=='check':
                self.finish(row,status['model'])
            else:
                self.step(row,status['model'])
        except brain.Unavailable as exc:
            self.defer(n,str(exc),True)
        except governance.InvalidBinding:
            self.defer(n,'Назначение не подтверждено. Проверьте доступность ролей, методику и связи плана.',True, 'dispatch')
        except CoreError:
            self.defer(n,'Жду готовности исходного проекта и локального СТРИМа.',issue='core')
        except ValueError:
            if brain.remote():
                self.defer(n,brain.label(brain.remote())+' не дал проверяемый ответ. Смените модель или повторите шаг через /resume.',True)
            else:
                self.defer(n,'Локальная модель пока не дала проверяемый ответ.',issue='model')
        return True

    def plan(self,row,model,completed=()):
        from .bot import SECRET
        n=row['id']
        epoch=dispatch.epoch(self.db,n)
        def live():
            current = self.current(n)
            return (not self.stop.is_set() and bool(current) and current['phase']==row['phase']
                    and all(current[k]==row[k] for k in ('owner','project','body'))
                    and dispatch.epoch(self.db,n)==epoch and goal_profile.current(self.db,row))
        if not live():
            return
        if completed:
            if len(completed)>=governance.MAX_STEPS:
                self.defer(n,'Лимит этапов исчерпан. Остались непроверенные результаты цели.',True)
                return
            if not all(s["state"]=="pass" and governance.verified(self.db,row,s) for s in completed):
                raise governance.InvalidBinding()
        if 'semantic_plan' in dir(self.planner) and hasattr(self.executor,'enabled_roles'):
            from . import planning, practice
            enabled=self.executor.enabled_roles()
            preferred=practice.preferences(self.db,row['project']) if self.planner is planning else {}
            options={'preferences':preferred} if preferred else {}
            if self.planner is planning and isinstance(self.executor,Executor):
                options['disabled_skills']=self.executor.disabled_skills()
            if completed:
                options.update(remaining=completed.remaining,completed=completed)
            elif self.planner is planning and reconstruction.applies(row['body']) and not text_only(row['body']):
                report = reconstruction.preflight(model, row['body'], live)
                if not live():
                    return
                if report is not None:
                    options['research_counts']={k:report[k] for k in ('found','read')}
                    with dispatch.locked(self.db):
                        if not live():
                            return
                        log(self.db,n,'research.pages',detail=json.dumps(options['research_counts']))
                        for page in report['pages']:
                            log(self.db,n,'research.reference',detail=json.dumps(page))
            steps=self.planner.semantic_plan(row['body'],model,enabled,**options)
        else:
            if completed:
                raise governance.InvalidBinding()
            steps=self.planner.plan(row['body'],model,self.roles)
        if not 1<=len(steps)<=8 or any(s['role'] not in self.roles for s in steps):
            raise ValueError()
        normalized=[dict(s,seq=i,kind='answer' if s.get('work_type') and text_only(row['body']) else self.executor.kind(s)) for i,s in enumerate(steps,1)]
        remaining=getattr(steps,'remaining','')
        if SECRET.search(remaining) or any(SECRET.search(s['task']+' '+s['criterion']) for s in steps):
            self.defer(n,'В плане обнаружены закрытые данные.',True)
            return
        with dispatch.locked(self.db):
            if not live():
                return
            if completed and self.db.execute("SELECT COUNT(*) FROM steps WHERE goal=?",(n,)).fetchone()[0]!=len(completed):
                return  # A concurrent worker already appended this page.
            lines=[]
            graph=governance.save(self.db,row,normalized,completed=completed,remaining=remaining)
            for local,s in enumerate(normalized,1):
                seq=len(completed)+local
                self.db.execute('INSERT INTO steps(goal,seq,role,task,criterion,kind) VALUES(?,?,?,?,?,?)',
                                (n,seq,s['role'],s['task'],s['criterion'],s['kind']))
                check,=governance.links(graph,local,'reviewedBy')
                checker=self.roles.get(check.removeprefix('roy-'),'Рой')
                skill,=governance.links(graph,local,'usesSkill')
                tools=[key.removeprefix('tool:') for key in governance.links(graph,local,'usesTool')]
                deps=[len(completed)+dep for dep in s.get("depends_on",[])]
                log(self.db,n,"team.assigned",seq,detail=json.dumps(dict(work=s.get("work_type"),
                    executor=s["role"],reviewer=check,skill=skill.removeprefix("skill:"),tools=tools,after=deps)))
                after=(" · после "+", ".join(map(str,deps))) if deps else ""
                lines.append(f"{seq}. {self.roles[s['role']]} → {checker}{after} · {s['task']}")
            self.advance(n,'steps')
            if not completed:
                log(self.db,n,'planned',detail='roy_plans')
            title=(f'Этап {len(completed)//8+1}. Проверено шагов — {len(completed)}.'
                   if completed else 'План работы')
            self.notify(n,title+'\n'+'\n'.join(lines)+('\nДалее — '+remaining if remaining else ''))

    def step(self,row,model):
        n=row['id']
        from . import peer_work
        records=governance.schedule(self.db,row)
        order=peer_work.lookup(self.db,n)
        if order:
            peer_work.check(self.db,row,order)
            if self.db.execute("SELECT 1 FROM roy_peer_reports WHERE goal=? AND coalesce(verdict,'')!='принят'",(n,)).fetchone():
                raise governance.InvalidBinding("Нет подтверждения рецензента")
        record=governance.choose(records)
        if not record:
            if records.remaining:
                self.plan(row,model,records)
                return
            with dispatch.locked(self.db):
                if self.current(n):
                    self.advance(n,'check')
            return
        step=dict(record)
        seq=step['seq']
        state=step['state']
        if state in ('ready','verifying'):
            governance.require_profiles(step)
        if order and seq==1 and step.get('work_type')=='architecture':
            if state=='ready':
                return peer_work.prepare(self,row,step,order)
            if state=='verifying':
                return peer_work.review_plan(self,row,step,order)
        if state=='ready':
            self.dispatch(row,step)
        elif state in ('pending','unknown'):
            op=dispatch.latest(self.db,n,seq)
            if op and (op['job']!=step['job'] or op['project']!=row['project']
                       or op['attempt']!=step['attempts'] or op['phase'] not in ('pending','unknown')):
                raise governance.InvalidBinding()
            if op and op['remote']:
                if step['job']!=op['operation_id']:
                    raise governance.InvalidBinding()
                receipt=self.executor.result(row['project'],step['job'],idempotency_key=op['idempotency_key'])
            else:
                receipt=self.executor.result(row['project'],step['job'])
            if dispatch.expire(self,n):
                return
            if receipt['status']=='pending':
                dispatch.wait_for_progress(self,row,step,op,receipt)
                return
            if receipt.get('projectId')!=row['project']:
                dispatch.terminal(self,step,'unknown','Квитанция относится к другому проекту.')
                return
            answer=self.clean(receipt.get('summary'),7900)
            facts=receipt.get('evidence') or []
            facts=self.clean('\n'.join(facts) if isinstance(facts,list) else facts,7900)
            if receipt['status']!='answered':
                dispatch.terminal(self,step,'unknown',answer[:350] or 'Исполнитель не подтвердил действие.')
                return
            with dispatch.locked(self.db):
                if not self.current(n):
                    return
                changed=self.db.execute("""UPDATE steps SET answer=?,evidence=?,state='verifying'
                                WHERE goal=? AND seq=? AND job=? AND state IN ('pending','unknown')""",
                                (answer,facts,n,seq,step['job']))
                if not changed.rowcount:
                    return
                dispatch.receipt_event(self.db,op,receipt,int(self.clock()))
                governance.bind_receipt(self.db,row,dict(step,answer=answer,evidence=facts))
                self.advance(n,'steps')
                log(self.db,n,'received',seq,step['job'])
        elif state=='verifying':
            from .planning import text_only
            epoch=dispatch.epoch(self.db,n)
            scope = row['body'] if text_only(row['body']) else step['task']
            observation = None
            evidence = step['evidence']
            independent = governance.requires_readback(step)
            if independent:
                op, _, _ = governance.bound_receipt(self.db,row,step)
                if evidence and step['answer']:
                    check = dict(step, idempotency_key=op['idempotency_key']) if op['remote'] else step
                    observation = readback.observe(self.core,row['project'],check)
                if self.stop.is_set() or not self.current(n):
                    return
                if governance.valid_observation(row,step,observation,op['ack_time'],int(self.clock())):
                    evidence += '\nПовторное чтение проверяющего · '+json.dumps(observation,sort_keys=True)
                else:
                    observation = None
            if independent and (not observation or len(evidence)>8000):
                result={'verdict':'blocked','reason':'Нет независимого подтверждения. Повторно действие не отправляю.'}
            else:
                result=self.planner.review(scope,step,step['answer'],evidence,model)
            verdict,reason=result['verdict'],self.clean(result['reason'],350)
            with dispatch.locked(self.db):
                current=self.current(n)
                if self.stop.is_set() or not current or dispatch.epoch(self.db,n)!=epoch:
                    return
                if not goal_profile.current(self.db,row):raise goal_profile.ProfileChanged()
                if (current['phase']!='steps' or current['project']!=row['project']
                        or current['body']!=row['body'] or current['owner']!=row['owner']
                        or governance.choose(governance.schedule(self.db,current)) != step):
                    raise governance.InvalidBinding()
                if verdict=='pass' and (not step['answer'] or (step['kind']=='action' and not step['evidence'])):
                    verdict='blocked'
                governance.observe(self.db,row,step,verdict,observation)
                log(self.db,n,'review.'+verdict,seq,step['job'],reason)
                if verdict=='pass' and step['answer'] and (step['kind']!='action' or step['evidence']):
                    self.db.execute("UPDATE steps SET state='pass',reason=? WHERE goal=? AND seq=?",(reason,n,seq))
                    self.advance(n,'steps')
                    if order:
                        peer_work.notify_review(self.db,row,step,order)
                elif verdict=='retry' and self._can_correct(row,step):
                    if step['attempts']>=dispatch.MAX_ATTEMPTS:
                        self.defer(n,f'Шаг {seq} не прошёл три попытки. Уточните условие и создайте новую цель.',True)
                        return
                    asked=escalation.request(self,n,'review',seq)
                    # Старые свидетельства остаются у исходной операции. Новая попытка
                    # должна получить свою квитанцию и пройти новую независимую проверку.
                    self.db.execute("""UPDATE steps SET state='ready',reason=?,job=NULL,evidence='',sent=NULL
                                     WHERE goal=? AND seq=?""",(reason,n,seq))
                    self.advance(n,'steps',max(60 if asked else 0,3**step['attempts']))
                    if step['attempts']==1:
                        self.notify(n,'Шаг '+str(seq)+' отправлен на доработку. '+reason)
                else:
                    self.defer(n,f'Шаг {seq} не подтверждён. '+reason,True,'receipt' if not step['evidence'] and step['kind']=='action' else 'review')
        else:
            self.defer(n,'Нет надёжной квитанции. Проверьте очередь перед повтором.',True,'dispatch')

    def _can_correct(self,row,step):
        """Повтор допустим только для локального расчёта или чтения, без выдачи в редактор."""
        if not self.executor.safe_retry(step):
            return False
        op=dispatch.latest(self.db,row['id'],step['seq'])
        if (not op or op['remote']!=0 or op['side_effect_class']!='read'
                or op['project']!=row['project'] or op['attempt']!=step['attempts']
                or op['job']!=step['job'] or op['phase']!='received' or op['receipt_status']!='answered'):
            return False
        if not governance.requires_readback(step):
            return True
        if step.get('work_type') not in ('project_status','backlog'):
            return False
        _, _, proof=governance.bound_receipt(self.db,row,step)
        return bool(proof[0] and proof[1] and proof[2])

    def dispatch(self,row,step):
        n,seq=row['id'],step['seq']
        if step['attempts']>=dispatch.MAX_ATTEMPTS:
            self.defer(n,f'Шаг {seq} не прошёл три попытки. Уточните условие и создайте новую цель.',True)
            return
        previous=[{'task':s['task'],'answer':s['answer']} for s in governance.schedule(self.db,row)
                  if s['state']=='pass' and ('depends_on' not in step or s['seq'] in step['depends_on'])
                  and governance.verified(self.db,row,s)]
        if len(previous)!=len(step.get('depends_on',previous)):
            raise governance.InvalidBinding()
        from . import practice, rework
        step['guidance']=practice.guidance(self.db,row,step)
        with dispatch.locked(self.db):
            if self.stop.is_set() or not self.current(n):
                return
            log(self.db,n,"team.inputs",seq,detail=json.dumps(dict(
                dependencies=len(previous),skill=step.get("skill_id",""),role=step["role"])))
            log(self.db,n,"team.lessons",seq,detail=json.dumps(dict(
                available=bool(step["guidance"]))))
        data={'verified':previous,'correction':step['reason'],'previous':step['answer'][:800]}
        tactic=rework.strategy(step,previous)
        if tactic:
            data['rework']=tactic
        context=json.dumps(data,ensure_ascii=False)
        if len(context)>7950:
            # Сокращаем выдержки, не обрывая JSON посередине строки.
            for length in (560,260,100):
                data['verified']=[r['answer'][:length] for r in previous]
                context=json.dumps(data,ensure_ascii=False)
                if len(context)<=7950:
                    break
            else:
                raise governance.InvalidBinding()
        op=dispatch.claim(self,row,step)
        if not op:
            return
        step.update(operation_id=op['operation_id'],idempotency_key=op['idempotency_key'])
        def can_submit():
            return dispatch.live_claim(self,op)
        can_submit.begin_publish=lambda:dispatch.publishing(self,op)
        try:
            job=self.executor.submit(row['project'],row['body'],step,context,can_submit=can_submit)
            if not isinstance(job,str) or not re.fullmatch('[a-f0-9]{32}',job):
                raise ValueError()
            dispatch.accepted(self,op,job)
        except brain.Unavailable:
            dispatch.interrupted(self,op,step,cancelled=True)
            raise
        except DispatchCancelled:
            dispatch.interrupted(self,op,step,cancelled=True)
        except Exception:
            dispatch.interrupted(self,op,step)

    def finish(self,row,model):
        n = row['id']
        epoch=dispatch.epoch(self.db,n)
        steps=governance.schedule(self.db,row)
        if not steps or steps.remaining or any(s['state']!='pass' or not governance.verified(self.db,row,s) for s in steps):
            self.defer(n,'Не все шаги проверены.',True)
            return
        answer='\n'.join(self.clean(s['answer'],7900//len(steps)) for s in steps)
        evidence='\n'.join(self.clean(s['evidence'],7900//len(steps)) for s in steps if s['evidence'])
        final={'task':'Проверь, что получены все результаты исходной цели.',
               'criterion':'Ответы в совокупности решают исходную цель целиком, включая ограничения.',
               'kind':'action' if any(s['kind']=='action' for s in steps) else 'answer'}
        if all(s.get('work_type')=='calculation' for s in steps):
            final['calculations_only']=True
        # The current editor readback certifies counts only. No model can self-attest a 1:1 match.
        if (reconstruction.exact(row['body']) and not text_only(row['body'])
                and (final['kind']=='action' or any(s.get('work_type')=='blender_model' for s in steps))):
            result={'verdict':'blocked','reason':'Точное сходство не подтверждено. Нужна независимая сверка '
                    'размеров и контуров сверху, с двух сторон и с торцов. Счётчик объектов этого не доказывает.'}
        else:
            result=self.planner.review(row['body'],final,answer,evidence,model)
        with dispatch.locked(self.db):
            current=self.current(n)
            if not current or self.stop.is_set() or dispatch.epoch(self.db,n)!=epoch:
                return
            if not goal_profile.current(self.db,row):raise goal_profile.ProfileChanged()
            if (current['phase']!='check' or current['project']!=row['project']
                    or current['body']!=row['body'] or current['owner']!=row['owner']
                    or governance.schedule(self.db,current)!=steps
                    or not all(governance.verified(self.db,current,s) for s in steps)):
                raise governance.InvalidBinding()
            log(self.db,n,'final.'+result['verdict'],detail=self.clean(result['reason'],350))
            if result['verdict']!='pass':
                note='Итог пока не подтверждён. '+self.clean(result['reason'],320)
                if result['verdict']=='retry':
                    # Счётчик в журнале сохраняется при переходах между фазами и перезапусках.
                    retries=self.db.execute("SELECT COUNT(*) FROM goal_log WHERE goal=? AND event='final.rework'",
                                            (n,)).fetchone()[0]
                    required={d for s in steps if s.get('work_type') for d in s.get('depends_on',())}
                    # Сначала уточняем текст. Повторять чтение, послужившее
                    # основанием уже принятого зависимого шага, нельзя.
                    target=next((s for kind in ('answer','action') for s in reversed(steps)
                                 if s['kind']==kind and s['seq'] not in required
                                 and (kind=='answer' or governance.requires_readback(s))
                                 and s['attempts']<dispatch.MAX_ATTEMPTS and self._can_correct(current,s)),None)
                    if target and retries<2:
                        seq=target['seq']
                        asked=escalation.request(self,n,'final',seq)
                        self.db.execute("""UPDATE steps SET state='ready',reason=?,job=NULL,evidence='',sent=NULL
                            WHERE goal=? AND seq=?""",(note,n,seq))
                        log(self.db,n,'final.rework',seq,target['job'],note)
                        self.advance(n,'steps',60 if asked else 3)
                        self.notify(n,f'Уточняю ответ шага {seq}. '+note)
                        return
                    note+=(' Достигнут предел доработок.' if target else ' Нет безопасного шага для доработки.')
                self.defer(n,note,True,'final')
                return
            self.db.execute("UPDATE goals SET state='done',note='Все шаги и итог проверены' WHERE id=?",(n,))
            self.notify(n,f"Проверено {len(steps)} из {len(steps)}. Итоговая проверка пройдена.\n"+answer)


def run(path,core,stop):
    from . import planning
    db=sqlite3.connect(path,timeout=10)
    db.row_factory=sqlite3.Row
    try:
        runner=Runner(db,core,Executor(core),planning,stop)
        while not stop.is_set():
            try:
                work=runner.tick()
            except Exception:
                db.rollback()
                with db:
                    db.execute("INSERT INTO events VALUES(?,?,?)",(int(time.time()),'goal.worker.error',0))
                stop.wait(10)
            else:
                stop.wait(.15 if work else 1)
    finally:
        db.close()
