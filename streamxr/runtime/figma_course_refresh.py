"""Bounded background rechecks for public catalog indexes, transient HTTP errors and adapter changes."""
import re
from datetime import datetime, timezone

from .figma_course_intake import SEEDS

ROUTING_VERSION="text-reflow-v3"
HOUR=3600
DAY=24*HOUR
CANDIDATE=re.compile(r"auto[- ]layout|\bgrid\b|\bvariables?\b|text dimensions|text layers|card and container",re.I)
PERMANENT=re.compile(r"\b(?:HTTP\s*)?(?:404|410)\b|за пределы источников|exceeds 4 MB|Цитата модели|Модель не вернула|достаточно открытого учебного текста",re.I)


def initialize(db,now):
    db.execute("""create table if not exists course_source_checks(
        source text primary key, last_at real not null default 0,next_at real not null default 0,
        failures integer not null default 0,route_version text not null default '',diagnostic text not null default '')""")
    db.execute("""create table if not exists course_refresh_runs(id integer primary key,source text not null,reason text not null,at real not null)""")
    # Old releases have no fetch timestamps. Start their cooldown on migration instead of refetching the entire catalog.
    rows=db.execute("""select url,kind,state,diagnostic from sources s where
         (state='unavailable' or (state='read' and kind='index')) and not exists(select 1 from course_source_checks c where c.source=s.url)""")
    for url,kind,state,reason in rows:
        due=now+(index_interval(url) if state=='read' else retry_delay(reason,1))
        db.execute("insert into course_source_checks(source,next_at,failures,diagnostic) values(?,?,?,?)",
                   (url,due,int(state=="unavailable"),reason or ""))


def index_interval(url):
    return 6*HOUR if url.rstrip("/").endswith("/community") else DAY


def retry_delay(reason, failures):
    if PERMANENT.search(reason or ""):
        return float("inf")
    if re.search(r"\b(202|401|403|429)\b",reason or ""):
        return min(7*DAY,6*HOUR*2**min(max(0,failures-1),5))
    return min(7*DAY,HOUR*2**min(max(0,failures-1),8))


def version(db):
    present={r[0] for r in db.execute("select source from notes where source in (?,?,?)",tuple(SEEDS))}
    return ROUTING_VERSION+":"+"".join("1" if url in present else "0" for url in SEEDS)


def reserve(db,now):
    """Only one maintenance read at a time, at least 45 s apart and at most twelve in an hour."""
    recent,last=db.execute("select count(*),max(at) from course_refresh_runs where at>?",(now-HOUR,)).fetchone()
    if recent>=12 or last is not None and now-last<45:
        return None
    signature=version(db)
    rows=db.execute("""select s.url,s.kind,s.state,s.title,c.next_at,c.route_version from sources s
        left join course_source_checks c on c.source=s.url where
        (s.state='read' and s.kind!='index' and coalesce(c.route_version,'')<>? and coalesce(c.next_at,0)<=?)
        or (s.state in ('read','unavailable') and (s.kind='index' or s.state='unavailable') and c.next_at>0 and c.next_at<=?)
        order by case when s.kind='index' then 0 when s.state='unavailable' then 1 else 2 end,s.rowid""",
        (signature,now,now))
    for url,kind,state,title,due,old in rows:
        if state=="unavailable":reason="retry"
        elif kind=="index":reason="index"
        elif url not in SEEDS and CANDIDATE.search(title or ""):reason="route"
        else:continue
        # Consume the rate limit durably before contacting the public site.
        db.execute("insert into course_refresh_runs(source,reason,at) values(?,?,?)",(url,reason,now))
        db.execute("delete from course_refresh_runs where at<?",(now-2*DAY,))
        return url,kind,reason
    return None


def checked(db,url,kind,now,error=""):
    prior=db.execute("select failures from course_source_checks where source=?",(url,)).fetchone()
    failures=(prior[0] if prior else 0)+1 if error else 0
    due=now+retry_delay(error,failures) if error else now+index_interval(url) if kind=="index" else 0
    # A flaky independent reread does not erase the prior checked routing revision.
    generation="" if error else version(db)
    db.execute("""insert into course_source_checks values(?,?,?,?,?,?) on conflict(source) do update set
        last_at=excluded.last_at,next_at=excluded.next_at,failures=excluded.failures,
        route_version=case when excluded.failures>0 then course_source_checks.route_version else excluded.route_version end,
        diagnostic=excluded.diagnostic""",(url,now,due,failures,generation,error[:280]))


def idle_detail(db):
    scheduled=db.execute("select min(next_at) from course_source_checks where next_at>0 and next_at<1e12").fetchone()[0]
    if scheduled:
        return "Следующая плановая проверка каталога или временно недоступного источника: "+datetime.fromtimestamp(scheduled,timezone.utc).strftime("%d.%m %H:%M UTC")+"."
    return "Ожидаю новые источники или обновление доступных практических действий."

