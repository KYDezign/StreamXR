"""Подтверждение уже принятого обращения. Ошибка индикации не отменяет ответ."""
from contextlib import closing
import sqlite3
import time

from . import dialogue
from .transport import TransportError


class Indicator:
    def __init__(self,api,times=None):
        self.times=times
        self.api=api
        self.seen=set()
        self.until={}
        self.cooldown=0

    def poll(self,db,now):
        if now<self.cooldown:
            return
        rows=db.execute("""SELECT * FROM dialogue
            WHERE state='queued' AND peer=0 AND stamp>? AND stamp<=?
            ORDER BY stamp,mid LIMIT 12""",(int(now)-900,int(now))).fetchall()
        current=set()
        for row in rows:
            chat,mid=row['chat'],row['mid']
            if not row['publish'] or not dialogue._current(db,row):
                continue
            current.add((chat,mid))
            # Вопрос уже зафиксирован в очереди. Сетевой вызов вне транзакции.
            if (chat,mid) not in self.seen and now-row['stamp']<30:
                self.seen.add((chat,mid))
                if not self._attempt(self.api.seen,now,chat,mid,received=row["stamp"]):
                    return
            thread=row['topic'] if 'topic' in row.keys() else 0
            key=(chat,thread)
            if self.until.get(key,0)<=now:
                options={'thread_id':thread} if thread else {}
                if not self._attempt(self.api.typing,now,chat,**options):
                    return
                self.until[key]=now+3.5
        self.seen.intersection_update(current)
        self.until={chat:t for chat,t in self.until.items() if t>now}

    def _attempt(self,fn,now,*args,received=None,**kwargs):
        try:
            begin=time.monotonic()
            result=fn(*args,**kwargs)
            if self.times is not None and received is not None and result is not False:
                self.times.append(int(now+time.monotonic()-begin)-received)
        except TransportError as error:
            if error.code==429:
                self.cooldown=now+max(5,error.retry_after)
                return False
            # В группе могут быть запрещены реакции. Статус набора независим.
        return True


def run(path,api,stop,times=None):
    signal=Indicator(api,times)
    with closing(sqlite3.connect(path,timeout=1)) as db:
        db.row_factory=sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        while not stop.is_set():
            try:
                signal.poll(db,time.time())
            except (sqlite3.Error,OSError,ValueError):
                stop.wait(1)
            stop.wait(0.35)
