"""Roy: private owner console. StreamXR keeps execution authority and owns job state."""
from contextlib import contextmanager
import hashlib
import hmac
import json
from pathlib import Path
import re
import secrets
import sqlite3
import time
from uuid import uuid4
from . import goals, group, dialogue, dispatch, rooms, listening, brain, brain_menu, delivery_receipts
from .core import CoreError
from .transport import TransportError

ROLES = (
    ('unreal', 'Unreal Engine', r'unreal|\bue\d*\b|блюпринт|сцен[ауые]|уровень'),
    ('blender', 'Blender', r'blender|блендер|моделир|меш[аи]'),
    ('figma', 'Figma', r'figma|фигм'),
    ('ux-ui', 'Интерфейс', r'\bui\b|\bux\b|интерфейс|дизайн|виджет'),
    ('backlog', 'Бэклог', r'б[еэ]клог|приоритет'),
    ('architect', 'Архитектура', r'онтолог|архитектур|структур'),
    ('release', 'Выпуск', r'релиз|верси[юяи]|выпуск'),
    ('office', 'Документы', r'презентац|документ|таблиц'),
    ('mcp-connectors', 'Подключения', r'\bmcp\b|коннектор|мост[аы]?'),
    ('providers', 'Модели', r'ollama|провайдер|qwen'),
    ('reviewer', 'Ревью', r'ревью|аудит|провер[ья]|проанализир'),
    ('verifier', 'Приёмка', r'при[её]мк|тест'),
    ('builder', 'Сборка', r'сборк|собери|билд'),
    ('rust-tauri', 'Rust и Tauri', r'\brust\b|\btauri\b'),
    ('react-ui', 'React', r'\breact\b'),
    ('stream-model', 'Локальная модель', r'модел[ьи]'),
    ('coder', 'Разработка', r'ошибк|код|исправ|почин'),
)
MENU = [[('Новая цель', 'goal'), ('Мои цели', 'goals')],
        [('Состояние', 'status'), ('Проекты', 'projects')],
        [('Бэклог', 'backlog'), ('Поручения', 'tasks')],
        [('Роли', 'roles'), ('Как поставить задачу', 'help')], [('Модель Роя','brain'), ('Чаты Роя','chats')]]
STATES = {'planned':'Передано команде Роя','stopped':'Остановка запрошена','draft':'Ждёт подтверждения','sending':'Передаю','pending':'Жду ответ',
          'unknown':'Передача не подтверждена','answered':'Ответ получен','failed':'Ошибка',
          'cancelled':'Черновик снят','expired':'Истёк срок','waiting':'Долго нет ответа'}
SECRET = re.compile(r'(?i)(?:(?:bot)?\d{1,20}(?::|%3a)[A-Za-z0-9_-]{20,}|\b[a-f0-9]{64}\b|\b(?:sk-|ghp_|github_pat_)[a-z0-9_-]{18,}|\bbearer\s+\S+|(?:api[_-]?key|token|password|пароль|secret)\s*[:=]\s*\S+|-----BEGIN [^\n]*PRIVATE KEY-----[\s\S]*)')

def clean(text,limit=3400):
    text = SECRET.sub('[скрыто]', str(text or ''))
    text = re.sub(r'(?i)[a-z]:[\\/]users[\\/][^\\/\r\n]+', '%USERPROFILE%', text)
    text = ''.join(c for c in text if c in '\n\t' or ord(c)>=32).strip()
    return text if len(text)<=limit else text[:limit-20]+'\n… Подробнее в СТРИМе'

def suggest(text):
    return next(((key,label) for key,label,pattern in ROLES if re.search(pattern,text,re.I)), ('roy','Координатор'))

def selected_project(status, projects):
    # Сначала исключаем совпадение имён во всём списке, затем проверяем доступ.
    choices = [p for p in projects if p['name'] == status['project']]
    return choices[0] if len(choices) == 1 else None


def readiness(status):
    if status.get('textReady') and status['actions']:
        return 'Готов к текстовым целям. Для действий откройте чат проекта.'
    return 'Готов к работе' if status['ready'] and status['actions'] else 'Жду готовности'


class Roy:
    def __init__(self, path, telegram, core, bot_id, clock=time.time, analyst=None):
        self.api,self.core,self.now=telegram,core,clock
        self.bot_id=str(int(bot_id))
        self.analyst=analyst
        file=Path(path)
        file.parent.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(file,timeout=4)
        self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA secure_delete=ON')
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS work(
          n INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER NOT NULL, project TEXT NOT NULL,
          title TEXT NOT NULL, state TEXT NOT NULL, role TEXT, body TEXT, nonce TEXT UNIQUE,
          started INTEGER NOT NULL, job TEXT UNIQUE, summary TEXT, due INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS events(t INTEGER, kind TEXT, ref INTEGER);
        CREATE TABLE IF NOT EXISTS outbox(id INTEGER PRIMARY KEY, owner INTEGER, body TEXT, buttons TEXT, due INTEGER DEFAULT 0);
        """)
        if self.get('bot') and self.get('bot')!=self.bot_id:
            self.db.close()
            raise ValueError('Хранилище принадлежит другому боту.')
        # Прежняя очередь не содержала ключей операции. Её записи не отправляем повторно.
        columns = {r[1] for r in self.db.execute("PRAGMA table_info(work)")}
        for name, kind in (("operation_id","TEXT"), ("idempotency_key","TEXT"), ("receipt_until","INTEGER"),
                           ("sent_at","INTEGER"), ("progress_seq","INTEGER DEFAULT 0"), ("warned","INTEGER DEFAULT 0")):
            if name not in columns:
                self.db.execute(f"ALTER TABLE work ADD COLUMN {name} {kind}")
        self.db.execute("CREATE UNIQUE INDEX IF NOT EXISTS work_operation ON work(operation_id)")
        goals.install(self.db)
        dialogue.install(self.db)
        with self.db:
            from . import peer_files
            peer_files.install(self.db)
            brain.install(self.db)
            brain_menu.install(self.db)
            rooms.install(self.db)
            delivery_receipts.install(self.db)
            from . import techniques
            techniques.install(self.db)
            self.put('bot', self.bot_id)
            self.db.execute("UPDATE work SET state='unknown',body=NULL WHERE state='sending'")

    def set_permissions(self,rights):
        if not isinstance(rights,dict) or not all(isinstance(k,str) and k and v in ('read','submit') for k,v in rights.items()):
            raise ValueError('Неверные разрешения.')
        if self.rights()==rights:return
        with self.db:
            self.put('rights',json.dumps(rights,sort_keys=True))
            self.db.execute('DELETE FROM outbox')
            self.db.execute("UPDATE work SET state='cancelled',body=NULL,nonce=NULL WHERE state='draft'")
            goals.guard_permissions(self.db)
            self.event('permissions.changed')

    def rights(self):
        return json.loads(self.get('rights') or '{}')

    def permits(self, actor, chat, project, capability):
        if type(actor) is not int or actor <= 0 or type(chat) is not int or not self.owner:
            return False
        bound = rooms.allowed(self.db,chat)
        if actor != self.owner:
            return (bound and rooms.public(self.db,chat) and
                    capability == 'chat' and project is None)
        if not bound and chat != self.owner:
            return False
        if project is None:
            return capability in ('owner', 'chat')
        mode = self.rights().get(project)
        return (capability == 'read' and mode in ('read', 'submit') or
                capability == 'submit' and mode == 'submit')

    @contextmanager
    def _sender(self, actor, chat, thread=0):
        self._reply_topic=thread
        self._incoming = (actor, chat)
        try:
            yield
        finally:
            self._incoming = None
            self._reply_topic=0

    def require_project(self,project,write=False):
        actor, chat = getattr(self, '_incoming', None) or (self.owner, self.owner)
        if not self.permits(actor, chat, project, 'submit' if write else 'read'):
            self.event('access.denied.project')
            raise CoreError('Нет разрешения для этого проекта. Права меняются на компьютере владельца.')

    def get(self,k):
        row=self.db.execute('SELECT v FROM meta WHERE k=?',(k,)).fetchone()
        return row[0] if row else ''

    def put(self,k,v):
        self.db.execute('INSERT OR REPLACE INTO meta VALUES (?,?)',(k,str(v)))

    @property
    def owner(self):return int(self.get('owner') or 0)
    @property
    def offset(self):
        if self.now()-int(self.get('lastUpdate') or 0)>=604800:return 0
        return int(self.get('offset') or 0)

    def event(self,kind,ref=0):
        self.db.execute('INSERT INTO events VALUES(?,?,?)',(int(self.now()),kind,ref))

    def pair(self):
        if self.owner:raise ValueError('Владелец уже привязан.')
        secret=secrets.token_urlsafe(24)
        with self.db:
            self.put('challenge',hashlib.sha256(secret.encode()).hexdigest())
            self.put('expires',int(self.now())+300)
        return secret

    def queue(self,text,buttons=None):
        self.db.execute('INSERT INTO outbox(owner,body,buttons) VALUES(?,?,?)',
                        (self.owner,clean(text,3700),json.dumps(buttons,ensure_ascii=False)))

    def group_notice(self, chat_id, text):
        if rooms.allowed(self.db,chat_id):
            dialogue.send(self.db,chat_id,clean(text,180),thread=getattr(self,'_reply_topic',0))

    def flush(self):
        with self.db:
            self.expire()
            times=getattr(self,"reaction_times",None)
            while times:
                self.event("dialogue.seen.seconds",times.popleft())
        # Отложенная доставка удерживает следующие части лишь в своей теме.
        now=int(self.now())
        for row in self.db.execute("""SELECT o.* FROM outbox o WHERE o.due<=?
                AND NOT EXISTS (SELECT 1 FROM outbox p WHERE p.owner=o.owner AND p.topic=o.topic
                                AND p.id<o.id AND p.due>?)
                ORDER BY o.id LIMIT 6""",(now,now)).fetchall():
            if not self.owner:
                break
            target = row['owner']
            from . import escalation
            if (not rooms.deliverable(self,row)
                    or not listening.valid(self.db,target,row["topic"],row["auto_token"],self.now(),row["reply_mid"])
                    or target < 0 and not escalation.deliverable(self, row)):
                with self.db:
                    escalation.finish_delivery(self,row)
                continue
            buttons=json.loads(row['buttons'])
            if buttons and buttons[0][0][1].startswith('go:'):
                nonce=buttons[0][0][1][3:]
                if not self.db.execute("SELECT n FROM work WHERE state='draft' AND nonce=?",(nonce,)).fetchone():
                    with self.db:escalation.finish_delivery(self,row)
                    continue
            options={}
            if row["topic"]:options["thread_id"]=row["topic"]
            if row["reply_mid"]:options["reply_to"]=row["reply_mid"]
            attempt = delivery_receipts.prepare(self.db, self.owner, row)
            if rooms._exists(self.db,"roy_direct_review"):
                with self.db:
                    self.db.execute("UPDATE roy_direct_review SET status='unknown' WHERE oid=? AND status='queued'",(row["id"],))
            try:sent_mid=self.api.send(target,row['body'],buttons=buttons,**options)
            except TransportError as exc:
                with self.db:
                    delivery_receipts.record(self.db, attempt, self.now(), error_code=exc.code)
                    if exc.code in (400,403):
                        self.event('delivery.failed',row['id'])
                        escalation.finish_delivery(self,row)
                        continue
                    if rooms.deliverable(self,row):
                        self.db.execute('UPDATE outbox SET due=? WHERE id=?',(int(self.now())+max(10,exc.retry_after),row['id']))
                raise
            with self.db:
                sent_mid = delivery_receipts.record(self.db, attempt, self.now(), sent_mid)
                escalation.finish_delivery(self,row,sent_mid)
                if type(sent_mid) is int and row["started_at"] is not None:
                    self.event("dialogue.first.seconds",max(0,int(self.now())-row["started_at"]))
                if target<0 and type(sent_mid) is int and delivery_receipts.current(self.db, attempt):
                    from . import room_history
                    room_history.sent(self.db,target,row["topic"],sent_mid,row["body"],reply_mid=row["reply_mid"])
            # A reaction is best effort. Never resubmit the answer when reactions are disabled.
            react = getattr(self.api,"answered",None)
            if (sent_mid and attempt.answer_mid and callable(react)
                    and delivery_receipts.current(self.db,attempt)):
                try:
                    react(target,attempt.parent)
                except (TransportError, OSError, ValueError):
                    pass

    def active(self, status=None):
        if status is None:
            status = self.core.status()
        if not status['ready'] or not status['actions']:
            raise CoreError('СТРИМ пока не готов к выполнению.')
        project = selected_project(status, self.core.projects())
        if project is None:
            raise CoreError('Не могу однозначно определить активный проект.')
        self.require_project(project['id'])
        return project

    def expire(self):
        self.db.execute("UPDATE work SET state='expired',body=NULL,nonce=NULL WHERE state='draft' AND started<=?",(int(self.now())-600,))

    def handle(self,update):
        if not isinstance(update,dict):return
        uid=update.get('update_id')
        if type(uid) is not int or uid<self.offset:return
        def mapping(x):return x if isinstance(x,dict) else {}
        cb=mapping(update.get('callback_query'))
        msg=mapping(cb.get('message') if cb else update.get('message'))
        actor=mapping((cb or msg).get('from'))
        user=actor.get('id')
        chat=mapping(msg.get('chat'))
        text=msg['text'].strip() if isinstance(msg.get('text'),str) else ''
        private=(type(user) is int and user>0 and actor.get('is_bot') is False and chat.get('type')=='private'
                 and chat.get('id')==user and group._direct(msg))
        send=None
        with self.db, self._sender(user, chat.get('id'), listening.topic(msg) or 0):
            self.put('offset',uid+1)
            self.put('lastUpdate',int(self.now()))
            self.expire()
            review=None
            if not cb:
                from . import room_history, review_exchange
                event=mapping(update['edited_message']) if 'edited_message' in update else msg
                if ('edited_message' in update) != ('edit_date' in event):return
                if mapping(event.get('chat')).get('type') in ('group','supergroup'):
                    if 'edited_message' not in update:
                        review=review_exchange.receive(self,event)
                        event=review_exchange.quoted(self,review or event)
                        if event is not msg:
                            update={**update,"message":event}
                    from . import direct_review
                    if direct_review.capture(self,event):
                        return
                    room_history.capture(self,event)
                if 'edited_message' in update:return
            if group.route(self,update,review=review is not None):return
            if not private:
                if not cb and chat.get("type") == "private" and actor.get("is_bot") is True:
                    dialogue.peer_private(self,msg)
                return
            if 'date' in msg and type(msg['date']) is not int:return
            if not self.owner:
                key=text.partition(' ')[2]
                if (cb or not text.startswith('/start ') or self.now()>=int(self.get('expires') or 0)
                    or not hmac.compare_digest(self.get('challenge'), hashlib.sha256(key.encode()).hexdigest())):return
                self.put('owner',user)
                self.put('challenge','')
                self.put('expires',0)
                self.event('owner.linked')
                self.queue('Я Рой. Этот личный чат связан со СТРИМом. Команда /goal запускает цель сразу. Я составлю план и проверю результат. Ход работы — /goals.',MENU)
                return
            if not self.permits(user, chat.get('id'), None, 'owner'):
                self.event('access.denied.private')
                return
            if not cb and msg.get('date') and self.now()-msg['date']>900:return
            try:
                if cb:
                    action=cb['data'] if isinstance(cb.get('data'),str) else ''
                    if action=='brain':
                        brain_menu.menu(self)
                        text=''
                    elif brain_menu.callback(self,action) or rooms.callback(self,action):text=''
                    elif action in ('status','projects','backlog','tasks','help','roles','goal','goals','chats'):
                        text='/'+action
                    elif re.fullmatch(r'(?:go|no):[a-zA-Z0-9_-]{16}',action):
                        what,nonce=action.split(':',1)
                        row=self.db.execute("SELECT * FROM work WHERE owner=? AND nonce=? AND state='draft'",(user,nonce)).fetchone()
                        if not row:self.queue('Эта кнопка уже не действует.',MENU)
                        elif what=='no':self.cancel(row['n'])
                        elif self.active()['id']!=row['project']:self.queue('Открыт другой проект. Вернитесь в исходный проект в СТРИМе.',MENU)
                        else:
                            self.require_project(row['project'],True)
                            if getattr(self.core,'supports_goal_plans',False) is True:
                                goal=goals._command(self,'/goal',row['body'],expected_project=row['project'])
                                if goal:
                                    self.db.execute('INSERT INTO roy_task_goals VALUES(?,?)',(row['n'],goal))
                                    self.db.execute("UPDATE work SET state='planned',nonce=NULL,body=NULL,summary=? WHERE n=?",
                                                    (f"Цель №{goal}",row['n']))
                                    self.event('confirmed',row['n'])
                            else:
                                send=row
                                self.db.execute("UPDATE work SET state='sending',nonce=NULL,body=NULL WHERE n=?", (row['n'],))
                                self.event('confirmed',row['n'])
                        text=''
                    elif re.fullmatch(r'(goals|pause|resume|stop):[1-9][0-9]{0,11}',action):
                        text='/'+action.replace(':',' ')
                    elif re.fullmatch(r'stopwork:[1-9][0-9]{0,11}',action):
                        text='/stop task '+action[9:]
                    elif re.fullmatch(r'result:\d{1,12}',action):text='/result '+action[7:]
                    else:text=''
                if text and not cb and not brain_menu.quoted(msg) and brain_menu.command(self,text):
                    return
                if (text or any(msg.get(k) for k in ("photo","document","voice","audio","video","video_note"))) and not cb and dialogue.accept(self, msg, owner=True, private=True):
                    return
                if text:self.route(text)
            except CoreError as e:self.queue('СТРИМ · '+clean(e,250),MENU)
        if isinstance(cb.get('id'),str) and cb['id']:
            try:self.api.answer(cb['id'])
            except TransportError:
                # Сбой индикатора Telegram не отменяет уже подтверждённое поручение.
                with self.db:
                    self.event('callback.ack_failed')
        if send:self.dispatch(send)

    def dispatch(self,row):
        n = row['n']
        prefix='Рекомендованная роль roy-'+row['role'] if row['role']!='roy' else 'Координатор Рой'
        request=f"{prefix}. Поручение владельца из Telegram. Соблюдай права проекта. Сообщи проверяемый результат или точную причину остановки.\n"+row['body']
        tracked = getattr(self.core, 'supports_operation_id', False) is True
        op = uuid4().hex if tracked else None
        key = secrets.token_hex(32) if tracked else None
        now = int(self.now())
        # Подтверждение кнопки могло занять время. Операцию резервируем на диске
        # перед первым вызовом. Восстановление умеет только искать её квитанцию.
        with self.db:
            claim = self.db.execute("""UPDATE work SET operation_id=?,idempotency_key=?,sent_at=?,receipt_until=?,due=?
                WHERE n=? AND state='sending' AND receipt_until IS NULL AND owner=? AND project=?""",
                (op,key,now,now+dispatch.LEASE_SECONDS,now+2,n,self.owner,row['project']))
            if not claim.rowcount:
                return
            if (self.rights().get(row['project']) != 'submit' or now-row['started'] >= 600):
                self.db.execute("UPDATE work SET state='cancelled',receipt_until=NULL WHERE n=?", (n,))
                self.queue(f'Поручение №{n} не отправлено. Проверьте права и срок подтверждения.',MENU)
                return
        try:
            if tracked:
                job = self.core.submit(row['project'], request, operation_id=op, idempotency_key=key)
            else:
                job = self.core.submit(row['project'], request)
        except (CoreError, OSError, ValueError):
            job = None
        with self.db:
            if (isinstance(job,str) and re.fullmatch('[a-f0-9]{32}',job) and (not tracked or job == op)):
                saved = self.db.execute(
                    "UPDATE work SET state='pending',job=? WHERE n=? AND state='sending' "
                    "AND NOT EXISTS (SELECT 1 FROM work WHERE n<>? AND (job=? OR operation_id=?))",
                    (job,n,n,job,job))
                if saved.rowcount:
                    self.event('accepted',n)
                    if row['owner']==self.owner and row['project'] in self.rights():
                        self.queue(f"№{n} · {row['title']}\nСТРИМ принял поручение. Пришлю ответ сюда.\nID {job}",
                                   [[('Проверить', f'result:{n}'), ('Остановить', f'stopwork:{n}')]])
                    return
            changed = self.db.execute("UPDATE work SET state='unknown' WHERE n=? AND state='sending'", (n,))
            if changed.rowcount:
                self.event('uncertain', n)
                if row['owner']==self.owner and row['project'] in self.rights():
                    advice = 'Сверяю квитанцию по номеру операции.' if tracked else 'Сверьте очередь СТРИМа.'
                    self.queue(f'№{n} · Передача не подтверждена. {advice} Автоповтора нет.', MENU)

    def planned_work(self,row,command):
        link=self.db.execute("""SELECT g.id FROM roy_task_goals t JOIN goals g ON t.goal=g.id
            WHERE t.n=? AND g.owner=? AND g.project=?""",(row['n'],self.owner,row['project'])).fetchone()
        if not link:
            self.queue('Связь с исходной целью не подтверждена.', MENU)
            return
        return goals.command(self,command,str(link[0]))

    def stop_work(self, n):
        row = self.db.execute("SELECT * FROM work WHERE n=? AND owner=?", (n,self.owner)).fetchone()
        if not row or row['project'] not in self.rights():
            self.queue('Нет доступного поручения с этим номером.', MENU)
            return
        if row['state']=='planned':
            return self.planned_work(row,'/stop')
        if row['state']=='draft':
            return self.cancel(n)
        if row['state'] not in ('sending','pending','waiting','unknown'):
            self.queue(f"Поручение №{n} · {STATES[row['state']]}", MENU)
            return
        before = row['state']=='sending' and row['receipt_until'] is None
        if (row['operation_id'] and row['idempotency_key'] and self.rights().get(row['project'])=='submit'
                and getattr(self.core,'supports_operation_id',False) is True
                and callable(getattr(self.core,'cancel_submission',None))):
            try:
                before = self.core.cancel_submission(row['project'],row['operation_id'],row['idempotency_key']) is True
            except (CoreError,OSError,ValueError):
                before = False
        note = ('Отменено до передачи исполнителю.' if before else
                'Отслеживание остановлено. Отмена в СТРИМе не подтверждена, операция могла завершиться. Сверьте журнал.')
        self.db.execute("UPDATE work SET state='stopped',summary=?,receipt_until=NULL WHERE n=?", (note,n))
        self.event('work.stopped' if before else 'work.stop_unconfirmed', n)
        self.queue(f'Поручение №{n} · {note}', MENU)

    def cancel(self,n):
        self.db.execute("UPDATE work SET state='cancelled',body=NULL,nonce=NULL WHERE n=? AND state='draft'",(n,))
        self.event('cancelled',n)
        self.queue(f'Черновик №{n} снят.',MENU)

    def route(self,text):
        actor, chat = getattr(self, '_incoming', None) or (self.owner, self.owner)
        if not self.permits(actor, chat, None, 'owner'):
            self.event('access.denied.command')
            return
        if rooms.command(self,text):return
        parts=text.split(maxsplit=1)
        command,arg=parts[0],parts[1] if len(parts)>1 else ''
        cmd=command.lower().split('@')[0]
        goal=re.match(r"^(?:цель|рой,?\s+цель|roy,?\s+цель)(?:\s*[:—-]\s*|\s+)(.+)$",text,re.I|re.S)
        if goal:
            return goals.command(self,'/goal',goal[1].strip())
        if cmd=='/stop' and re.fullmatch(r'task\s+[1-9][0-9]{0,11}',arg.strip(),re.I):
            return self.stop_work(int(arg.split()[1]))
        if cmd in goals.ROUTE:
            if not arg and '\n' in text:
                arg=text.split('\n',1)[1]
            return goals.command(self,cmd,arg.strip())
        if cmd=='/reviews':
            if actor==chat==self.owner:
                from . import same_chat
                self.queue(same_chat.reviews(self),MENU)
            return
        if cmd=='/skills':
            if actor==chat==self.owner:
                from . import techniques
                self.queue(techniques.menu(self.db,actor,arg.strip()),MENU)
            return
        if cmd in ('/start','/help') or text.lower() in ('привет','помощь','что умеешь?'):
            self.queue('Рой · СТРИМ\n«Рой, …» — обсудить вопрос.\n«Цель: …» или /goal … — сам составлю план, назначу роли и проверю результат. Начинаю сразу в активном проекте.\n/goals · ход работ\n/team · команда\n/chats · участие в группах\n/brain · локально или MCP, модель и мощность\n/models · текущий режим\n/lessons · усвоенные приёмы\n/skills · навыки поиска\n/reviews · сводки рецензента\n\nПриложите фото с вопросом или пришлите документ, голосовое или видео. В группе обратитесь по имени в подписи либо ответьте на вложение. Фото до 4 МиБ, остальные файлы до 18 МиБ, речь до 5 минут.\n\n/pause 1 · пауза\n/resume 1 · продолжить\n/stop 1 · прекратить новые шаги\n\nРазовое поручение обычным текстом требует подтверждения.\n\n/ask вопрос · запрос только на чтение\n/task поручение · работа по правилам проекта\n/result 7 · ответ по номеру\n/stop task 7 · остановить разовое поручение\n/cancel · снять черновик',MENU)
        elif cmd in ('/team','/models','/lessons'):
            from . import lessons, models, roster, practice
            if cmd == '/team':
                self.queue(roster.team(),MENU)
            elif cmd == '/models':
                state=brain.snapshot(self.db)
                self.queue(brain.label(state)+" · /brain"+("\n"+models.summary(brain.preferred(self.core)) if state["provider"]=="local" else "\nИнструменты и разрешения остаются в СТРИМе."),MENU)
            else:
                self.queue(lessons.summary()+'\n'+practice.report(self.db,self.rights()),MENU)
        elif cmd=='/roles':
            self.queue('Специализации СТРИМа\n'+' · '.join(r[1] for r in ROLES)+'\n\nПредлагаю роль по задаче. Инструменты и разрешения определяет ядро.',MENU)
        elif cmd=='/status' or text.lower() in ('статус','как дела?','что происходит?'):
            status = self.core.status()
            project = selected_project(status, self.core.projects())
            if project is None:
                if not status.get("project"):
                    self.queue("Рой на связи · "+brain.label(brain.snapshot(self.db))+
                               "\nЧат, поиск и разбор вложений доступны без проекта. "
                               "Для задач откройте нужный проект в СТРИМе. Список доступных проектов — /projects.",MENU)
                else:
                    self.queue('Не могу однозначно определить активный проект. Проверьте выбор в СТРИМе.', MENU)
                return
            if project['id'] not in self.rights():
                self.queue('СТРИМ доступен. Текущий проект закрыт для Роя.', MENU)
                return
            self.queue(f"СТРИМ {status['version']} · {readiness(status)}\n{project['name']}\n"
                       f"{status['provider']} · {status['model']}\n\nОчередь всего СТРИМа\n" + self.core.jobs(), MENU)
        elif cmd=='/projects':
            status = self.core.status()
            projects = self.core.projects()
            active = selected_project(status, projects)
            rights = self.rights()
            visible = [p for p in projects if p['id'] in rights]
            if not visible:
                self.queue('Нет доступных проектов. Права Роя настраиваются на компьютере владельца.', MENU)
                return
            lines = []
            for p in visible:
                marker = '●' if active and active['id'] == p['id'] else '·'
                mode = 'Чтение и поручения' if rights[p['id']] == 'submit' else 'Только чтение'
                lines.append(f"{marker} {p['name']} · {mode}")
            if active is None:
                note = 'Не могу однозначно определить активный проект.'
            elif active['id'] not in rights:
                note = 'Текущий проект закрыт для Роя.'
            else:
                note = 'Сейчас открыт проект с отметкой.'
            self.queue('Доступные проекты\n' + '\n'.join(lines) + '\n\n' + note + ' Переключить проект можно в СТРИМе.', MENU)
        elif cmd=='/backlog' or text.lower() in ('бэклог','что в работе?','что по бэклогу?'):
            p=self.active()
            self.queue(p['name']+' · Бэклог\n'+self.core.backlog(p['id']),MENU)
        elif cmd in ('/tasks','/result','/cancel'):
            number=arg.strip().strip('#№')
            if cmd=='/result' and not re.fullmatch(r'[0-9]{1,12}',number):
                self.queue('Укажите номер поручения, например /result 7.',MENU);return
            if cmd=='/result':
                row=self.db.execute('SELECT * FROM work WHERE owner=? AND n=?',(self.owner,int(number))).fetchone()
                if not row:self.queue('Такого поручения Роя нет.',MENU);return
                self.require_project(row['project'])
                if row['state']=='planned':
                    return self.planned_work(row,'/goals')
                if row['state'] in ('waiting','pending') or (row['state']=='unknown' and row['operation_id'] and row['receipt_until']):
                    self.db.execute('UPDATE work SET due=0 WHERE n=?',(row['n'],))
                self.queue(f"№{row['n']} · {row['title']}\n{STATES[row['state']]}\n{row['summary'] or row['job'] or ''}",MENU)
            elif cmd=='/cancel':
                row=self.db.execute("SELECT n FROM work WHERE owner=? AND state='draft' ORDER BY n DESC LIMIT 1",(self.owner,)).fetchone()
                if row:self.cancel(row['n'])
                else:self.queue('Открытых черновиков нет. Уже переданные поручения не остановлены.',MENU)
            else:
                rows=self.db.execute('SELECT * FROM work WHERE owner=? ORDER BY n DESC LIMIT 8',(self.owner,)).fetchall()
                rows=[r for r in rows if r['project'] in self.rights()]
                lines=[f"№{r['n']} · {r['title']} · {STATES[r['state']]}" for r in rows]
                self.queue('Последние поручения Роя\n'+('\n'.join(lines) or 'Пока нет поручений.'),[[('№'+str(r['n']),'result:'+str(r['n'])) for r in rows[i:i+4]] for i in range(0,len(rows),4)] or MENU)
        else:
            if text.startswith('/') and cmd not in ('/ask','/task'):self.queue('Выберите действие.',MENU);return
            body=arg.strip() if cmd in ('/ask','/task') else text
            if not body or len(body)>1800 or SECRET.search(body):
                self.queue('Пришлите задачу без ключей и паролей, до 1 800 знаков.',MENU);return
            state = self.core.status()
            p = self.active(state)
            if cmd=='/ask':
                if self.analyst and getattr(self.analyst,'__module__','') == 'streamxr.roy.analyst':
                    dialogue.enqueue_analysis(self,p,body)
                    return
                backlog = self.core.backlog(p['id'])
                current = self.core.status()
                if self.active(current)['id'] != p['id'] or current['project'] != state['project']:
                    raise CoreError('Проект изменился. Повторите вопрос для выбранного проекта.')
                if current['model'] != state['model'] or current['provider'] != state['provider']:
                    raise CoreError('Модель изменилась. Повторите вопрос.')
                overview = clean(
                    f"Активный проект · {p['name']} · {readiness(state)}\n"
                    f"Модель · {state['provider']} · {state['model']}\nБэклог\n{backlog}", 1800,
                )
                try:
                    if not self.analyst:raise ValueError()
                    reply=self.analyst(body,overview,state['model'])
                except ValueError:
                    self.queue('Привожу сводку без анализа модели.\n'+overview,MENU)
                else:self.queue(p['name']+' · Ответ по сводке\n'+clean(reply),MENU)
                return
            self.require_project(p['id'],True)
            semantic=getattr(self.core,'supports_goal_plans',False) is True
            role,label=('roy','Координатор') if semantic else suggest(body)
            team='Подберу команду и проверку по цели' if semantic else f'Предлагаю роль «{label}»'
            nonce=secrets.token_urlsafe(12)
            self.db.execute("UPDATE work SET state='cancelled',body=NULL,nonce=NULL WHERE state='draft' AND owner=?",(self.owner,))
            n=self.db.execute("INSERT INTO work(owner,project,title,state,role,body,nonce,started) VALUES(?,?,?,'draft',?,?,?,?)",(self.owner,p['id'],p['name'],role,body,nonce,int(self.now()))).lastrowid
            self.event('draft',n)
            self.queue(f"№{n} · {p['name']}\n{team}\n\n{body}\n\nПодтверждение действует 10 минут. Исполнение по правам СТРИМа.",[[('Передать в СТРИМ','go:'+nonce),('Отменить','no:'+nonce)]])

    def tick(self):
        now=int(self.now())
        with self.db:
            self.expire()
            self.db.execute('UPDATE work SET summary=NULL WHERE started<? AND summary IS NOT NULL',(now-7*86400,))
        if not self.owner:return
        rows = self.db.execute("""SELECT * FROM work WHERE owner=? AND due<=? AND
            (state IN ('pending','waiting') OR (state='unknown' AND operation_id IS NOT NULL AND receipt_until IS NOT NULL))
            ORDER BY due,n LIMIT 3""", (self.owner,now)).fetchall()
        for row in rows:
            self._poll_work(row)

    def _poll_work(self, row):
        n, op, project = row['n'], row['operation_id'], row['project']
        now = int(self.now())
        sent = row['sent_at'] if row['sent_at'] is not None else row['started']
        previous = row['progress_seq'] or 0
        # До миграции в старой очереди мог быть срок на десять минут без событий.
        limit = sent + (dispatch.MAX_SECONDS if previous else dispatch.LEASE_SECONDS)
        deadline = min(row['receipt_until'] or limit, limit)
        warn_at = sent + dispatch.WARN_SECONDS
        progress = 0
        result = {}
        if now < deadline:
            allowed = self.owner==row['owner'] and project in self.rights()
            delay = 10 if row['warned'] else 6
            next_poll = min(deadline,now+delay)
            if not row['warned'] and now < warn_at:
                next_poll = min(next_poll,warn_at)
            with self.db:
                claimed = self.db.execute("""UPDATE work SET due=? WHERE n=? AND owner=? AND state=?
                    AND operation_id IS ? AND job IS ? AND due=?""",
                    (next_poll,n,self.owner,row['state'],op,row['job'],row['due']))
            if not allowed or not claimed.rowcount:
                return
            try:
                if op:
                    if (row['job'] in (None,op) and row['idempotency_key']
                            and getattr(self.core,'supports_operation_id',False) is True):
                        result = self.core.result(op,idempotency_key=row['idempotency_key'],project_id=project)
                        # Принятое поручение может просто стоять в очереди. Нужна свежая запись
                        # редактора о той же операции, а не только отметка транспорта active.
                        if (isinstance(result,dict) and result.get('status')=='pending'
                                and result.get('state')=='accepted' and result.get('projectId')==project
                                and result.get('id',op)==op and self.now()<deadline):
                            progress = dispatch.editor_progress(op,project,sent,previous,int(self.now()))
                else:
                    result = self.core.result(row['job'])
            except (CoreError,OSError,ValueError):
                # Сбой чтения не подтверждает результат и не разрешает повторную отправку.
                result, progress = {}, 0
        now = int(self.now())
        with self.db:
            # Пока читали квитанцию, пользователь мог остановить работу или отозвать доступ.
            if not self.db.in_transaction:
                self.db.execute('BEGIN IMMEDIATE')
            current = self.db.execute("""SELECT 1 FROM work WHERE n=? AND owner=? AND project=? AND state=?
                AND operation_id IS ? AND job IS ? AND idempotency_key IS ? AND receipt_until IS ?""",
                (n,self.owner,project,row['state'],op,row['job'],row['idempotency_key'],row['receipt_until'])).fetchone()
            if not current:
                return
            if now >= deadline:
                self.db.execute("UPDATE work SET state='unknown',receipt_until=NULL WHERE n=?", (n,))
                self.event('receipt.expired',n)
                if project in self.rights():
                    self.queue(f'№{n} · Срок ожидания квитанции истёк. Результат не подтверждён. Сверьте журнал СТРИМа. Автоповтора нет.', MENU)
                return
            if project not in self.rights():
                return
            if (isinstance(result,dict) and result.get('projectId')==project
                    and result.get('id',op or row['job'])==(op or row['job'])
                    and result.get('status') in ('answered','failed','error','cancelled','blocked','interrupted')):
                summary=clean(result.get('summary')) if isinstance(result.get('summary'),str) else ''
                state='answered' if result['status']=='answered' and summary else 'failed'
                summary=summary or 'Нет подтверждённого ответа.'
                self.db.execute("UPDATE work SET state=?,job=COALESCE(job,operation_id),summary=?,receipt_until=NULL WHERE n=?",
                                (state,summary,n))
                self.event(state,n)
                self.queue(f"№{n} · {row['title']} · {STATES[state]}\n{summary}",MENU)
                return
            if type(progress) is int and previous < progress < 2**63:
                deadline = min(sent+dispatch.MAX_SECONDS,now+dispatch.LEASE_SECONDS)
                self.db.execute("""UPDATE work SET progress_seq=?,receipt_until=?
                                   WHERE n=? AND progress_seq<?""",(progress,deadline,n,progress))
            if now >= warn_at and not row['warned']:
                changed = self.db.execute("""UPDATE work SET warned=1,
                    state=CASE WHEN state='pending' THEN 'waiting' ELSE state END
                    WHERE n=? AND warned=0""",(n,))
                if changed.rowcount:
                    self.queue(f'№{n} · Ответа ещё нет. Продолжаю отслеживать без повторного запуска.',MENU)
