"""Чтение журнала СТРИМа. Процесс, таймер, heartbeat и взятый из очереди ID не доказывают прогресс."""
import json
import re
from pathlib import PureWindowsPath
from .core import CoreError


_NOISE = frozenset({
    "time","ms","elapsed","duration","timestamp","requestid","callid","ok","success",
    "tool","session","project","projectid","status","state","progress","percent","heartbeat","busy",
    "elapsedms","durationms","updatedat","lastseen","lastping","pending","running",
    "error","errors","queueposition","queued","message","log","traceid","requesttime",
})


def _outcome(value):
    """Keep actual editor data; a timestamp buried inside a status is not a new edit."""
    if isinstance(value,dict):
        return {k:result for k,v in value.items() if k.lower().replace("_","") not in _NOISE
                and (result:=_outcome(v)) is not None} or None
    if isinstance(value,list):
        return [r for v in value if (r:=_outcome(v)) is not None] or None
    if isinstance(value,str) and not value.strip():
        return None
    return value


def _timestamp(event):
    t = event.get("t")
    return t if type(t) is int and t > 0 else 0


def _events(job):
    from .executor import _profile
    with _profile("journal.jsonl").open("rb") as stream:
        end = stream.seek(0, 2)
        start = max(0,end-8_388_608)
        stream.seek(start)
        tail=stream.read(end-start).splitlines()
    lines=tail[1:] if start else tail
    marker=job.encode("ascii")
    rows=[json.loads(line) for line in lines if marker in line and b'"request"' in line]
    request,=(r for r in rows if r.get("type")=="request" and isinstance(r.get("origin"),dict)
              and r["origin"].get("reference")==job and r["origin"].get("channel")=="mcp")
    turn=request["taskId"]
    if not re.fullmatch(r"t[a-z0-9-]{1,80}",turn):
        return []
    marker=turn.encode("ascii")
    return [r for line in lines if marker in line and (r:=json.loads(line)).get("taskId")==turn]


def observed(events,job,project,since,previous,now):
    if not events or since>now or not project:
        return 0
    req=events[0]
    origin=req.get("origin")
    if (req.get("type")!="request" or not isinstance(req.get("taskId"),str) or not req["taskId"]
            or not isinstance(origin,dict) or origin.get('channel')!='mcp'
            or origin.get("reference")!=job or str(req.get("projectId"))!=project
            or req.get("localExecution") is not True or not since*1000<=_timestamp(req)<(now+1)*1000):
        return 0
    calls={}
    figma={}
    effects=set()
    last=0
    for event in events[1:]:
        if (event.get("type")=="request" or str(event.get("projectId",project))!=project
                or event.get("taskId")!=req["taskId"]):
            return 0
        ref=event.get("callId")
        if not isinstance(ref,str) or not re.fullmatch(r"[a-f0-9]{8}(?:-[a-f0-9]{4}){3}-[a-f0-9]{12}",ref):
            continue
        if event.get("type")=="work_call_start":
            if ref in calls:
                return 0
            calls[ref]=event
        # A bound Figma read records its session in the measured proof, not
        # in the preflight fields of a Blender/Unreal call. Require the whole
        # read-only start/finish/exec trail before renewing the lease.
        if event.get("type")=="exec" and ref in figma:
            from .editor_readback import figma_measure
            start,finish=figma.pop(ref)
            ts=_timestamp(finish)
            if not _timestamp(req)<=_timestamp(start)<=ts<=_timestamp(event)<(now+1)*1000:
                continue
            try:
                figma_measure(start,finish,event)
                data=finish["figmaProof"]
                if any(r.get("actor","app-agent")!="app-agent" or
                       any(k in r and r[k]!=data[k] for k in ("session","policyRevision"))
                       for r in (start,finish,event)):
                    continue
                proof=(start["tool"],data["fileKey"],data["target"],data["digest"])
            except (TypeError,KeyError,ValueError):
                continue
            if proof not in effects:
                effects.add(proof)
                if ts>previous and ts>=(now-30)*1000:
                    last=max(last,ts)
            continue
        if event.get("type")!="work_call_finish" or not (start:=calls.get(ref)):
            continue
        calls[ref]=None
        if start.get("connector")=="figma_bridge" and start.get("tool") in ("figma_tree","figma_token_snapshot"):
            figma[ref]=(start,event)
            continue
        ts=_timestamp(event)
        if (start.get("status")!="running" or event.get("status") not in ("acknowledged","ok","verified")
                or not _timestamp(req)<=_timestamp(start)<=ts<(now+1)*1000 or
                any(start.get(k)!=event.get(k) for k in ("actor","session","policyRevision","connector","tool","taskId"))
                or not start.get("session") or not start.get("policyRevision") or start.get("actor")!="app-agent"):
            continue
        target=start.get("target")
        if not isinstance(target,dict):
            continue
        tool=target.get("tool") if start.get("connector")=="editors" and start.get("tool")=="editor_call" else (
            start.get("tool") if start.get("connector")=="figma_bridge" else "")
        if not isinstance(tool,str) or not re.fullmatch(r"(?:ue|blender|figma)_[a-z0-9_]+",tool):
            continue
        raw=event.get("result")
        if not isinstance(raw,str) or not raw.strip():
            continue
        try:
            data=json.loads(raw)
        except ValueError:
            continue
        if (not isinstance(data,dict) or not data or data.get("error") or data.get("errors") or data.get("ok") is False
                or any(str(data.get(k,"")).lower() in ("pending","running","busy","queued","error","failed",
                                                       "cancelled","aborted","timeout") for k in ("status","state"))
                or data.get("success") is False or data.get("pending") or data.get("tool",tool)!=tool
                or data.get("session",start["session"])!=start["session"]
                or str(data.get("projectId",project))!=project):
            continue
        if tool.startswith("ue_") and data.get("project"):
            asset=PureWindowsPath(data["project"])
            if not asset.is_absolute() or ".." in asset.parts or PureWindowsPath(req.get("projectPath","")) not in (asset,asset.parent):
                continue
        if tool.endswith(("_session","_status","_heartbeat","_ping","_connect")):
            continue
        # Один и тот же результат той же команды не продлевает ожидание повторно.
        outcome=_outcome(data)
        if not outcome:
            continue
        proof=(tool,json.dumps(outcome,sort_keys=True))
        if proof in effects:
            continue
        effects.add(proof)
        if ts>previous and ts>=(now-30)*1000:
            last=max(last,ts)
    return last


def editor_progress(job,project_id,since,previous,now):
    if not isinstance(job,str) or not re.fullmatch("[a-f0-9]{32}",job):
        return 0
    try:
        return observed(_events(job),job,project_id,since,previous or 0,now)
    except (OSError,ValueError,TypeError,KeyError,AttributeError,RecursionError,CoreError):
        return 0
