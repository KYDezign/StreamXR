"""Time-series of actual course attempts, mentor decisions and signed-off Figma operations."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
import json
import re

from .figma_course_intake import LESSONS

ACTOR = "course:figma"
ROLE = "Ученик Figma"
FIELDS = ("assigned","firstObserved","submitted","revisionRequested","approved","firstVerified",
          "reconfirmed","unclassifiedApproved","carriedIn","carriedOut")
TOOLS = {
    "figma_exam_apply":"Создание примера в Figma", "figma_exam_observe":"Чтение узлов Figma",
    "figma_exam_resize":"Изменение ширины фрейма", "figma_exam_update_variable":"Изменение переменной Figma",
}
RECEIPTS = {"applyReceipt":"apply_receipt","observeReceipt":"observe_receipt","initialReceipt":"initial_receipt",
            "resizeReceipt":"resize_receipt","updateReceipt":"resize_receipt"}


def moment(value):
    if value is None:
        return None
    try:
        if isinstance(value,(float,int)):
            return datetime.fromtimestamp(value,timezone.utc)
        val=datetime.fromisoformat(value.replace("Z","+00:00"))
        return val.astimezone(timezone.utc) if val.tzinfo else None
    except (OSError,OverflowError,TypeError,ValueError):
        return None


def obj(value):
    try:
        result=json.loads(value or "{}") if not isinstance(value,dict) else value
        return result if isinstance(result,dict) else {}
    except (ValueError,TypeError):
        return {}


def records(db,sql):
    cur=db.execute(sql)
    columns=[c[0] for c in cur.description]
    return (dict(zip(columns,row)) for row in cur)


def identity(row):
    assigned=row.get("agent_id")
    if not assigned:
        return ACTOR,ROLE
    return str(assigned),row.get("agent_title") or str(assigned)


def verified_tools(evidence,snapshot):
    node=evidence.get("nodeId")
    by_name=set()
    for claim,field in RECEIPTS.items():
        key=evidence.get(claim)
        if not key or not node:
            continue
        receipt=obj(snapshot.get(field)); data=receipt.get("data") or {}
        action=receipt.get("action")
        if (receipt.get("id")==key and receipt.get("status")=="answered" and action in TOOLS
                and data.get("node_id")==node and data.get("file_key")==snapshot.get("file_key")):
            by_name.add(action)
    return sorted(by_name)


def attempt_headers(db):
    columns={r[1] for r in db.execute("pragma table_info(practice_attempts)")}
    fields=[c for c in ("id","technique","revision","artifact_revision","file_key","agent_id","agent_title","updated_at") if c in columns]
    for field in sorted(set(RECEIPTS.values()) & columns):
        # A reply may include a whole Figma scene. Only retain the identity and operation.
        fields.append(f"""case when json_valid({field}) then json_object(
            'id',json_extract({field},'$.id'),'action',json_extract({field},'$.action'),
            'status',json_extract({field},'$.status'),'data',json_object(
            'node_id',json_extract({field},'$.data.node_id'),'file_key',json_extract({field},'$.data.file_key')))
            end as {field}""")
    return {row["id"]:row for row in records(db,"select "+",".join(fields)+" from practice_attempts")}


def review_headers(db):
    keys=("nodeId","artifact",*RECEIPTS)
    proof=",".join("'"+key+"',json_extract(packet,'$.evidence."+key+"')" for key in keys)
    return records(db,"""select attempt_id,revision,status,requested_at,completed_at,
        case when status='passed' and json_valid(packet) then json_extract(packet,'$.verdict.status') end as verdict,
        case when status='passed' and json_valid(packet) then json_extract(packet,'$.verdict.evidenceRefs[0]') end as ref,
        case when status='passed' and json_valid(packet) then json_object("""+proof+""") end as proof
        from course_mentor_reviews order by completed_at,attempt_id,revision""")


def timeline(db,tables,until):
    if "practice_attempts" not in tables:
        return [],{}
    attempts=attempt_headers(db)
    # A retry, an explanation-only revision or another poll is never a second assignment.
    seen={}
    assignments={}
    if "practice_events" in tables:
        for ident,started,assigned in db.execute("""select attempt_id,min(created_at),
                  min(case when state='assigned' then created_at end) from practice_events group by attempt_id"""):
            seen[ident]=moment(started)
            assignments[ident]=moment(assigned)
    fingerprints={}
    baselines=set()
    if "course_experience" in tables:
        baselines={r[0] for r in db.execute("select fingerprint from course_experience where first_source is null")}
    if "course_verifications" in tables:
        fingerprints={(r[0],r[1]):r[2] for r in db.execute("""select attempt_id,artifact,fingerprint
                      from course_verifications where status='verified' and fingerprint is not null""")}
    reviews=review_headers(db) if "course_mentor_reviews" in tables else []
    events=[]
    intervals={}
    for ident,row in attempts.items():
        actor,title=identity(row)
        intervals[ident]={"id":ident,"technique":row["technique"],"actor":actor,"actorTitle":title,
                          "opened":None,"closed":None,"missingAssignment":ident not in assignments or not assignments[ident]}
    def add(ident,kind,at,**details):
        if ident in intervals and at and at<=until:
            events.append({"id":ident,"kind":kind,"at":at,**details})
    for r in reviews:
        ident=r["attempt_id"]; revision=r["revision"]
        if ident not in intervals:
            continue
        requested=moment(r["requested_at"]); completed=moment(r["completed_at"])
        if requested and (not seen.get(ident) or requested<seen[ident]):
            seen[ident]=requested
        add(ident,"submitted",requested)
        if not completed or completed>until:
            continue
        if r["status"]=="revise":
            add(ident,"revisionRequested",completed)
        if r["status"]!="passed":
            continue
        row=attempts[ident]
        if r["verdict"]!="verified" or not r["ref"]:
            continue
        proof=obj(r["proof"])
        snap=row if revision==row.get("revision",1) else {}
        if not snap and "practice_revisions" in tables:
            historical=db.execute("select saved from practice_revisions where attempt_id=? and revision=?",(ident,revision)).fetchone()
            snap=obj(historical[0]) if historical else {}
        artifact_rev=snap.get("artifact_revision") or revision
        ref=ident if artifact_rev==1 else f"{ident}-r{artifact_rev}"
        fingerprint=fingerprints.get((ref,proof.get("artifact")))
        category="unclassifiedApproved" if not fingerprint else "reconfirmed" if fingerprint in baselines else "firstVerified"
        if fingerprint:
            baselines.add(fingerprint)
        tools=verified_tools(proof,snap)
        latest=None
        if "figma_exam_observe" in tools and re.fullmatch(r"\d+:\d+",str(proof.get("nodeId"))):
            latest={"attemptId":ident,"revision":revision,"nodeId":proof["nodeId"],"fileKey":snap.get("file_key"),
                    "verifiedAt":completed.isoformat(timespec="seconds")}
        add(ident,"approved",completed,tools=tools,classification=category,proof=latest)
        intervals[ident]["closed"]=completed
    for ident,row in attempts.items():
        assigned=assignments.get(ident)
        first=assigned or seen.get(ident) or moment(row.get("updated_at"))
        if first and first<=until:
            intervals[ident]["opened"]=first
            add(ident,"assigned" if assigned else "firstObserved",first)
    return events,intervals


def groups(events, intervals, by, days, first, last):
    buckets=defaultdict(dict)
    for ident,work in intervals.items():
        buckets[work[by]][ident]=work
    event_groups=defaultdict(list)
    for e in events:
        event_groups[intervals[e["id"]][by]].append(e)
    result=[]
    for key,part in buckets.items():
        item=aggregate(event_groups[key],part,first,last,days)
        title=LESSONS.get(key,(key,))[0] if by=="technique" else next(iter(part.values()))["actorTitle"]
        if not any(item["totals"].values()):
            continue
        result.append({"id":key,"title":title,**item.pop("totals"),**item})
    return sorted(result,key=lambda x:(-x["approved"],x["id"]))


def aggregate(events,intervals,first,last,with_days):
    num_days=(last-first).days+1
    totals=Counter()
    daily=defaultdict(Counter)
    opened=Counter()
    closed=Counter()
    for work in intervals.values():
        start=work["opened"]; end=work["closed"]
        if not start:
            continue
        opening=start.date(); closing=end.date() if end else None
        if opening<first and (not closing or closing>=first):
            totals["carriedIn"]+=1
        if first<=opening<=last:opened[opening]+=1
        if closing and first<=closing<=last:closed[closing]+=1
    totals["carriedOut"]=totals["carriedIn"]+sum(opened.values())-sum(closed.values())
    counts=Counter();first_uses={}
    proof=None
    for e in events:
        day=e["at"].date()
        if e["kind"]=="approved":
            for tool in e["tools"]:
                if tool not in first_uses or e["at"]<first_uses[tool]:
                    first_uses[tool]=e["at"]
        if not first<=day<=last:
            continue
        types=[e["kind"]]
        if e["kind"]=="approved":
            types.append(e["classification"])
            counts.update(e["tools"])
            if e["proof"] and (proof is None or e["proof"]["verifiedAt"]>proof["verifiedAt"]):
                proof=e["proof"]
        totals.update(types)
        if with_days:daily[day].update(types)
    item={"totals":{k:totals[k] for k in FIELDS},"tools":[{"id":k,"title":TOOLS[k],"count":v,"firstVerifiedAt":first_uses[k].isoformat(timespec="seconds")}
                        for k,v in sorted(counts.items(),key=lambda x:(-x[1],x[0]))],"latestProof":proof}
    if with_days:
        series=[];active=totals["carriedIn"]
        for offset in range(num_days):
            day=first+timedelta(days=offset);part=daily[day]
            if active:part["carriedIn"]=active
            active+=opened[day]-closed[day]
            if active:part["carriedOut"]=active
            series.append({"date":day.isoformat(),**part})
        item["daily"]=series
    return item


def projection(db,tables=None,*,at=None):
    until=at or datetime.now(timezone.utc)
    tables=tables if tables is not None else {r[0] for r in db.execute("select name from sqlite_master where type='table'")}
    events,intervals=timeline(db,tables,until)
    today=until.date()
    # Stable while the history and calendar day remain unchanged, avoiding needless JSON writes.
    as_of=max([datetime.combine(today,datetime.min.time(),timezone.utc)]+[e["at"] for e in events])
    result={"schemaVersion":1,"asOf":as_of.isoformat(timespec="seconds"),"timezone":"UTC","windows":{},
            "availability":{"hasPracticeLog":"practice_attempts" in tables,"hasMentorLog":"course_mentor_reviews" in tables,
                            "legacyStarts":sum(v["missingAssignment"] for v in intervals.values()),
                            "actorAttribution":"recorded_or_course_role","toolsCoverage":"approved_with_matching_receipt"}}
    for length in (7,30,90):
        first=today-timedelta(days=length-1)
        win=aggregate(events,intervals,first,today,True)
        win.update({"from":first.isoformat(),"to":today.isoformat(),"techniques":groups(events,intervals,"technique",False,first,today)})
        separate=len({v["actor"] for v in intervals.values()})>1
        win["actors"]=groups(events,intervals,"actor",separate,first,today)
        if separate:
            for actor in win["actors"]:
                part={key:value for key,value in intervals.items() if value["actor"]==actor["id"]}
                actor["techniques"]=groups([e for e in events if e["id"] in part],part,"technique",False,first,today)
        result["windows"][str(length)]=win
    return result



# The reporter runs every eight seconds. Retain one snapshot per active profile and calendar
# day, and rebuild only when an attempt, review or verification actually changes.
_cache=None


def cached_projection(db,tables):
    global _cache
    profile=next((r[2] for r in db.execute("pragma database_list") if r[1]=="main"),"")
    if not profile:
        return projection(db,tables)
    until=datetime.now(timezone.utc)
    metrics={
        "practice_events":"max(id)", "practice_attempts":"count(*),max(rowid)",
        "course_mentor_reviews":"count(*),max(requested_at),max(completed_at)",
        "course_verifications":"count(*),max(rowid)", "course_experience":"count(*),max(rowid)",
        "practice_revisions":"count(*),max(rowid)",
    }
    changes=tuple((name,*db.execute("select "+query+" from "+name).fetchone())
                  for name,query in metrics.items() if name in tables)
    key=(profile,until.date(),changes)
    if not _cache or _cache[0]!=key:
        _cache=(key,projection(db,tables,at=until))
    return _cache[1]
