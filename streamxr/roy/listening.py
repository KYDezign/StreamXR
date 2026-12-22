"""Чтение разрешённых бесед. Срок разрешения на ответ отделён от памяти темы."""
from collections import deque
from dataclasses import dataclass,field
import json
import re
import secrets
import threading
import time

from . import rooms

IDLE=600
FRESH=90
_LIMIT=64
_TURNS=12
_BACKGROUND=4
_lock=threading.RLock()
_live={}
_STOP=re.compile(r"(?i)(?:рой|roy)[,\s.!:—-]+(?:отбой|не слушай|закончи беседу|выйди из беседы)[.!\s]*")
_FORBIDDEN=re.compile(r"(?i)(?:^[/@]|https?://|tg://|[\w.+-]+@[\w.-]+|\+?\d[\d ()-]{9,}\d|"
                      r"\b(?:парол\w*|токен\w*|секрет\w*|б[еэ]клог\w*|api[_ -]?key|"
                      r"цель\s*[:—-]|(?:открой|покажи|измени|удали|запусти|сохрани|собери|останови|выполни)\b))")


@dataclass
class Session:
    owner:int
    starter:int|str
    until:int
    room:tuple|None=None
    topic:int=0
    anchor:int=0
    token:str=field(default_factory=lambda:secrets.token_hex(12))
    people:dict=field(default_factory=dict)
    messages:deque=field(default_factory=lambda:deque(maxlen=12))
    pending:deque=field(default_factory=lambda:deque(maxlen=20))
    said:deque=field(default_factory=lambda:deque(maxlen=_TURNS))
    def identity(self,actor):
        if self.room and type(actor) is int:
            from .room_history import _alias
            return _alias(self.room,self.topic,actor)
        return actor
    def who(self,actor):
        actor=self.identity(actor)
        if len(self.people)>=9999 and actor not in self.people:return ''
        return self.people.setdefault(actor,'u'+str(len(self.people)+1))
    def add(self,actor,body,mid,*,fallback=""):
        from .attention import _safe
        # Сохраняем факт обращения и ответа, даже когда сам текст нельзя
        # передавать модели внимания. Для фоновых сообщений замены нет.
        if not _safe(body[:440],440):
            if not fallback:return False
            body=fallback
        self.messages.append((mid,{'author':self.who(actor) if actor else 'roy','text':body[:440]}))
        return True


def _file(db):
    return db.execute('PRAGMA database_list').fetchone()[2] or str(id(db))


def topic(msg):
    raw=msg.get('message_thread_id')
    if raw is None:return None if msg.get('is_topic_message') else 0
    return raw if type(raw) is int and 0<raw<2**31 else None


def _prune(now):
    for k in list(_live):
        if _live[k].until<=now:del _live[k]


def _checkpoint(db,chat,s,now):
    """Только служебная привязка. Текст и очередь фоновых сообщений не копируем."""
    if not s.room:
        return
    db.execute("DELETE FROM roy_room_attention WHERE expires<=?",(now,))
    db.execute("""INSERT OR REPLACE INTO roy_room_attention
                  SELECT chat,nonce,?,?,?,?,?,? FROM roy_room_history
                  WHERE chat=? AND owner=? AND nonce=? AND salt=?""",
               (s.topic,s.token,s.starter,s.anchor,s.until,json.dumps(list(s.said)),
                chat,s.owner,s.room[1],s.room[3]))


def _history(db,chat,s,before):
    """Только уже доставленные строки разрешённой темы. Ответы людей не становятся словами Роя."""
    if not s.room:
        return
    from . import room_history
    if 0 < before < 2**31:
        for line in room_history.thread_root(db,dict(chat=chat,topic=s.topic,mid=before,owner=s.owner)):
            if not line.get("peer"):
                s.add(None if line["author"]=="roy" else line["author"],line["text"],0)
    lines=db.execute("""SELECT l.mid,l.author,l.body,l.addressed_to,r.other_person
        FROM roy_room_lines l LEFT JOIN roy_room_refs r ON r.chat=l.chat AND r.nonce=l.nonce
        AND r.topic=l.topic AND r.mid=l.mid AND l.part=0
        WHERE l.chat=? AND l.nonce=? AND l.topic=? AND l.mid>=? AND l.mid<?
        AND l.author NOT LIKE 'bot:%'
        ORDER BY l.mid DESC,l.part DESC LIMIT 12""",(chat,s.room[1],s.topic,s.anchor,before)).fetchall()
    note=None
    if not s.topic:
        from . import review_exchange
        note=review_exchange.desktop_context(db,dict(owner=s.owner,chat=chat,topic=0,mid=before))
    for mid,author,body,addressed,other in reversed(lines):
        if author=="peer":
            body="Реплика рецензента. "+body
        if author!="roy" and (other or addressed not in ("","roy")):
            body="Реплика адресована другому участнику."
        s.add(None if author=="roy" else author,body,mid)
        if note and author=="roy" and addressed=="peer" and body==review_exchange._DOCUMENT:
            s.add("peer","Сверенный ответ рецензента. "+note,0)
            note=None


def _mute(chat,thread):
    return f"talk-muted:{chat}:{thread}"


def _muted(db,chat,thread):
    return db.execute("SELECT 1 FROM meta WHERE k=?",(_mute(chat,thread),)).fetchone() is not None


def _active(db,key,now,before=2**31):
    """Вызывается под _lock. Чтение при перезапуске не продлевает срок беседы."""
    from . import room_history
    _,chat,thread=key
    s=_live.get(key)
    if s and s.until<=now:
        del _live[key]
        s=None
    if s and not s.room:
        return s
    room=room_history._room(db,chat)
    if s and room and tuple(room)==s.room:
        return s
    if s:
        del _live[key]
    if not room or not room[3]:
        return None
    saved=db.execute("""SELECT token,starter,anchor,expires,said FROM roy_room_attention
                        WHERE chat=? AND nonce=? AND topic=? AND expires>? AND expires<=?""",
                     (chat,room[1],thread,now,now+IDLE)).fetchone()
    if not saved or len(_live)>=_LIMIT:
        return None
    token,starter,anchor,expires,said=saved
    try:
        turns=json.loads(said)
        if (not isinstance(turns,list) or len(turns)>_TURNS or any(
                not isinstance(t,list) or len(t)!=2 or type(t[0]) is not int or type(t[1]) is not bool
                for t in turns)):
            return None
    except (ValueError,TypeError,RecursionError):
        return None
    s=Session(room[0],starter,expires,room=tuple(room),topic=thread,anchor=anchor,token=token)
    s.said.extend(turns)
    _history(db,chat,s,before)
    _live[key]=s
    return s


def forget(db,chat,thread=None):
    f=_file(db)
    with _lock:
        for k in list(_live):
            if k[:2]==(f,chat) and (thread is None or k[2]==thread):del _live[k]
    if rooms._exists(db,"roy_room_attention"):
        db.execute("DELETE FROM roy_room_attention WHERE chat=? AND (? IS NULL OR topic=?)",(chat,thread,thread))
    if thread is None:
        db.execute("DELETE FROM meta WHERE k LIKE ?",(_mute(chat,"%"),))
    if thread is not None:
        db.execute("DELETE FROM dialogue WHERE chat=? AND topic=? AND auto_token<>'' AND state='queued'",(chat,thread))
        db.execute("DELETE FROM outbox WHERE owner=? AND topic=? AND auto_token<>''",(chat,thread))


def wake(roy,msg,text):
    chat=msg['chat']['id']
    thread=topic(msg)
    if thread is None or not rooms.conversation(roy.db,chat):return False
    roy.db.execute("DELETE FROM meta WHERE k=?",(_mute(chat,thread),))
    actor=msg['from']['id']
    key=(_file(roy.db),chat,thread)
    now=int(roy.now())
    from . import room_history
    with _lock:
        _prune(now)
        s=_active(roy.db,key,now,msg['message_id'])
        if not s or s.owner!=roy.owner or (not s.room and room_history.enabled(roy.db,chat)):
            room=room_history._room(roy.db,chat)
            if len(_live)>=_LIMIT:del _live[min(_live,key=lambda k:_live[k].until)]
            s=_live[key]=Session(roy.owner,actor,now+IDLE,topic=thread,anchor=msg['message_id'],
                                 room=tuple(room) if room and room[3] else None)
            _history(roy.db,chat,s,msg['message_id'])
        s.until=now+IDLE
        s.starter=s.identity(actor)
        _checkpoint(roy.db,chat,s,now)
        if not text:
            s.add(None,'Я на связи. Что разобрать?',msg['message_id'])
        else:
            body="" if _FORBIDDEN.search(text) else text
            s.add(actor,body,msg['message_id'],fallback="Обращение к Рою.")
        return True


def silence(roy,msg):
    text=(msg.get('text') or '').strip()
    if not _STOP.fullmatch(text) and text.casefold() not in (
            "/отбой","/отбой@"+roy.get("username").lstrip("@").casefold()):return False
    chat=msg['chat']['id']
    thread=topic(msg)
    if thread is None or not rooms.conversation(roy.db,chat):return False
    author=msg['from']
    if author.get('is_bot') is not False or type(author.get('id')) is not int:return True
    key=(_file(roy.db),chat,thread)
    with _lock:
        s=_active(roy.db,key,int(roy.now()),msg["message_id"])
        if author['id']!=roy.owner and (not s or s.identity(author['id'])!=s.starter):return True
        if _muted(roy.db,chat,thread):return True
    forget(roy.db,chat,thread)
    roy.put(_mute(chat,thread),"1")
    from .dialogue import send
    send(roy.db,chat,'До следующего обращения по имени.',thread=thread,mid=msg['message_id'])
    return True


def _earlier_answer(db,chat,s,mid,text):
    """Только явная отсылка к прежнему ответу позволяет выйти за предел последних строк."""
    from . import attention
    if not s.room or not attention.refers_to_answer(text):
        return None
    row=db.execute("""SELECT body FROM roy_room_lines
        WHERE chat=? AND nonce=? AND topic=? AND mid<? AND author='roy' AND edited=0
        ORDER BY mid DESC LIMIT 1""",(chat,s.room[1],s.topic,mid)).fetchone()
    if row and attention._safe(row[0][:440],440):
        return {"author":"roy","text":row[0][:440]}


def _resume(roy,msg,text,now,key):
    """После паузы старое разрешение на отправку истекло. Выбираем тему заново."""
    from . import attention,conversation,room_history
    _,chat,thread=key
    mid=msg["message_id"]
    direct=attention.named(text)
    if not direct and conversation.check_in(text):
        # Без действующей беседы «ты здесь?» может быть обращено любому участнику.
        return None
    room=room_history._room(roy.db,chat)
    s=Session(roy.owner,0,now+IDLE,topic=thread,room=tuple(room) if room and room[3] else None)
    _history(roy.db,chat,s,mid)
    # Не берём случайный вопрос из беседы людей. Ошибка проверяется локально.
    if not (direct or any(v["author"]=="roy" for _,v in s.messages)
            or _earlier_answer(roy.db,chat,s,mid,text) or attention.supported_correction(text)):
        return None
    if len(_live)>=_LIMIT:
        return None
    _live[key]=s
    return s


def _foreign(roy,key,mid,actor,now):
    """Пометка об адресате без цитирования чужого текста или имени."""
    with _lock:
        s=_live.get(key)
        if s and s.owner==roy.owner and now<s.until and all(mid>m for m,_ in s.messages):
            s.add(actor,"Реплика адресована другому участнику.",mid)


def hear(roy,msg):
    """Только из проверенного сообщения группы. Здесь нет маршрута команд."""
    from .bot import SECRET,clean
    from . import attention,room_history
    chat=msg['chat']['id']
    actor=msg.get('from') or {}
    text=msg.get('text') or msg.get('caption')
    # Узкое исключение для запроса публичной ссылки в продолжающейся беседе.
    if isinstance(text,str):
        text=re.sub(r"(?i)^\s*(?:а\s+)?(?:покажи|пришли)\s+(?:мне\s+)?(?=(?:ссылк[уи]|источники)\b)","дай ",text)
    mid=msg.get('message_id')
    thread=topic(msg)
    if (type(mid) is not int or mid<=0 or type(actor.get('id')) is not int or actor['id']<=0
            or actor.get('is_bot') is not False or thread is None or not isinstance(text,str)
            or not text.strip() or len(text)>1400 or not rooms.conversation(roy.db,chat)
            or _muted(roy.db,chat,thread) or msg.get("has_protected_content")):return
    key=(_file(roy.db),chat,thread)
    now=int(roy.now())
    date=msg.get("date",now)
    if type(date) is not int or not 0<=now-date<=FRESH:return
    parent=msg.get('reply_to_message') or {}
    if isinstance(parent,dict) and thread and parent.get('message_id')==thread and 'forum_topic_created' in parent:
        parent={}
    row=dict(chat=chat,topic=thread,mid=mid,owner=roy.owner)
    recipient=room_history.recipient(roy.db,row)
    author=(parent.get("from") or {}) if isinstance(parent,dict) else {}
    own=isinstance(author,dict) and author.get("id")==actor["id"]
    entities=msg.get("entities") or msg.get("caption_entities") or []
    if not isinstance(entities,list) or any(isinstance(e,dict) and e.get("type") in
            ("blockquote","expandable_blockquote","pre","code") for e in entities):
        return
    if (msg.get("external_reply") or msg.get("quote") or '@' in text
            or (parent and not own) or (recipient and recipient!="roy" and not own)):
        if recipient or '@' in text or msg.get("external_reply") or msg.get("quote"):
            _foreign(roy,key,mid,actor["id"],now)
        return
    if SECRET.search(text) or _FORBIDDEN.search(text.strip()) or not attention._safe(text,1400):return
    from . import images
    fid=images.reference(msg)
    if parent:
        if (fid or not isinstance(parent,dict) or not isinstance(parent.get('from'),dict)
                or parent['from'].get('id')!=actor['id']):return
        fid=images.quoted(roy,msg,parent,thread)
        if not fid:return
    with _lock:
        _prune(now)
        s=_active(roy.db,key,now,mid)
        if not s:
            s=_resume(roy,msg,text,now,key)
        if not s or s.owner!=roy.owner or any(m==mid for m,_ in s.messages):return
        if s.messages and mid<=max(m for m,_ in s.messages):return
        if not s.who(actor['id']):return
        body=clean(text,1400)
        # Реплики завершения остаются в истории, не провоцируя новый круг.
        if re.fullmatch(r"(?i)(?:большое\s+)?(?:спасибо|благодарю|ясно|понятно|окей|ок|thanks)[\s!.,👍🙏]*",body):
            s.add(actor['id'],body,mid)
            return
        if not s.add(actor['id'],body,mid):return
        if not fid:
            fid,detail,paired=images.associate(roy,msg,text,True,False)
            if paired and detail!=text:
                body=clean(detail,1400)
        s.pending.append((date,mid,actor['id'],body,s.identity(actor['id'])==s.starter,fid))


def valid(db,chat,thread,token,now,mid=None):
    if not token:return True
    if not rooms.conversation(db,chat) or _muted(db,chat,thread):return False
    if mid:
        from . import room_history
        if room_history.has_human_reply(db,dict(chat=chat,topic=thread,mid=mid)):
            return False
    key=(_file(db),chat,thread)
    with _lock:
        s=_active(db,key,int(now))
        return bool(s and s.token==token and now<s.until)


def context(db,row,now):
    if row['chat']>=0 or not rooms.conversation(db,row['chat']):return []
    key=(_file(db),row['chat'],row['topic'])
    with _lock:
        s=_live.get(key)
        return [v for m,v in s.messages if m<row['mid']] if s and now<s.until else []


def answered(db,row,answer,now):
    key=(_file(db),row['chat'],row['topic'])
    with _lock:
        s=_live.get(key)
        if s and now<s.until and any(mid==row['mid'] for mid,_ in s.messages):
            s.add(None,answer,row['mid'],fallback="Рой ответил в этой беседе.")
            s.until=int(now)+IDLE
            _checkpoint(db,row["chat"],s,int(now))


def process(db,core,clock=time.time):
    from . import attention,brain,dialogue,dispatch,conversation
    f=_file(db)
    now=int(clock())
    with _lock:
        _prune(now)
        item=next(((key,s) for key,s in _live.items() if key[0]==f and s.pending),None)
        if not item:return False
        key,s=item
        _,chat,thread=key
        del _live[key]
        _live[key]=s
        stamp,mid,actor,text,starter,fid=s.pending.popleft()
        if now-stamp>FRESH or not any(m==mid for m,_ in s.messages):return True
        packet={'author':s.who(actor),'text':text,'starter':starter,'reply_to':'',
                'history':[v for m,v in s.messages if m<mid]}
        after_roy=bool(packet['history'] and packet['history'][-1]['author']=='roy')
        if not any(line["author"]=="roy" for line in packet["history"]):
            prior=_earlier_answer(db,chat,s,mid,text)
            if prior:packet["history"].insert(0,prior)
        recent=sum(t>now-60 for t,_ in s.said)
        if recent>=(_TURNS if after_roy else _BACKGROUND):return True
    if (not valid(db,chat,thread,s.token,now,mid)
            or db.execute("SELECT 1 FROM dialogue WHERE chat=? AND mid=?",(chat,mid)).fetchone()):return True
    from .core import CoreError
    try:
        # Прямая проверка связи в беседе не зависит от загруженности модели.
        if after_roy and conversation.check_in(text):
            choice='reply'
        else:
            with brain.turn(db,actor,private=False):
                choice=attention.decide(brain.preferred(core),packet)
    except (CoreError,ValueError,OSError):
        return True
    if choice not in ('reply','correct') or attention.other_target(text):return True
    correction=attention.supported_correction(text) if choice=='correct' else ''
    if choice=='correct' and (not correction or recent>=_BACKGROUND):return True
    with dispatch.locked(db):
        now=int(clock())
        if (now-stamp>FRESH or not valid(db,chat,thread,s.token,now,mid)
                or db.execute("SELECT v FROM meta WHERE k='owner'").fetchone()[0]!=str(s.owner)
                or db.execute('SELECT 1 FROM dialogue WHERE chat=? AND mid=?',(chat,mid)).fetchone()):return True
        with _lock:
            if correction and any(t>now-90 and c for t,c in s.said):return True
            if not s.starter:s.starter=s.identity(actor)
            s.said.append((now,bool(correction)))
            _checkpoint(db,chat,s,now)
        if correction:
            dialogue.send(db,chat,correction,thread=thread,mid=mid,token=s.token)
            with _lock:s.add(None,correction,mid)
        else:
            db.execute("""INSERT INTO dialogue(chat,mid,actor,owner,body,peer,state,stamp,publish,topic,auto_token,photo_id,quote_kind)
                        VALUES(?,?,?,?,?,0,'queued',?,1,?,?,?,?)""",(chat,mid,actor,s.owner,text,now,thread,s.token,fid,('attachment' if ':' in fid else 'image') if fid else ''))
        db.execute("INSERT INTO events VALUES(?,?,0)",(now,'conversation.'+choice))
    return True
