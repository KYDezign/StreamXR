"""Publish a local, read-only view and verified snapshots of the Figma learning catalogue."""
import argparse
from . import figma_course_lifecycle as lifecycle
import ctypes
from ctypes import wintypes
from contextlib import closing
import json
import msvcrt
import os
import re
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import time
from datetime import datetime, timezone


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomic(path, data):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
        tmp.write(data)
        tmp.flush()
        os.fsync(tmp.fileno())
    try:
        for attempt in range(6):
            try:
                os.replace(name, path)
                return
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(.12)
    finally:
        name.unlink(missing_ok=True)


def read_json(path):
    try:
        obj = json.loads(path.read_bytes())
        return obj if isinstance(obj, dict) else {}
    except (FileNotFoundError, ValueError):
        return {}


def read_db(path):
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=4)


def rows(conn, query):
    cur = conn.execute(query)
    columns = [c[0] for c in cur.description]
    return [dict(zip(columns, row)) for row in cur]


def process_alive(pid):
    if not isinstance(pid, int) or pid <= 0:
        return None
    api = ctypes.WinDLL("kernel32", use_last_error=True)
    api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    api.OpenProcess.restype = wintypes.HANDLE
    api.CloseHandle.argtypes = [wintypes.HANDLE]
    api.GetExitCodeProcess.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
    proc = api.OpenProcess(0x1000, False, pid)
    if not proc:
        return False if ctypes.get_last_error() == 87 else None
    try:
        exit_code = wintypes.DWORD()
        if not api.GetExitCodeProcess(proc, ctypes.byref(exit_code)):
            return None
        return exit_code.value == 259
    finally:
        api.CloseHandle(proc)


def copy_catalog(folder):
    with tempfile.NamedTemporaryFile(dir=folder, prefix="backup-", suffix=".tmp", delete=False) as tmp:
        temp_path = Path(tmp.name)
    try:
        with closing(read_db(folder/"catalog.sqlite3")) as source, closing(sqlite3.connect(temp_path)) as target:
            source.execute("begin")
            known_tables={"sources","notes","practice_attempts","practice_revisions","practice_events","course_mentor_reviews","course_verifications","course_experience","practice_targets","practice_capability_requests","source_assignments","mentor_migrations","practice_target_sources"}
            tables=sorted(known_tables.intersection(r[0] for r in source.execute("select name from sqlite_master where type='table'")))
            def counts(conn):
                return {table:conn.execute("select count(*) from "+table).fetchone()[0] for table in tables}
            expected = counts(source)
            source.backup(target, pages=128)
            if target.execute("pragma quick_check").fetchall() != [("ok",)] or counts(target) != expected:
                raise ValueError("Резервный каталог не прошёл сверку")
            target.execute("pragma journal_mode=delete")
        os.replace(temp_path, folder/"catalog.backup.sqlite3")
        report = {"time":now(),**expected,"quickCheck":"ok"}
        atomic(folder/"backup.json",json.dumps(report).encode("utf8"))
        return report
    finally:
        temp_path.unlink(missing_ok=True)


def assessed_source_notes(conn,tables,notes):
    """Old releases marked a Number→Fill note passed after a different Color→Fill exam."""
    if "practice_attempts" not in tables:
        return notes
    from . import figma_course_variables as variables
    only_color={row[0] for row in conn.execute("""select source from practice_attempts where state='passed'
        group by source having count(distinct technique)=1 and min(technique)=?""",(variables.TECHNIQUE,))}
    return [{**note,"recordedLevel":note["level"],"level":"awaiting_practice","assessmentScope":"original_unverified",
             "assessmentLimit":"В Figma проверена цветовая переменная. Исходное упражнение о числовой переменной ожидает отдельной проверки."}
            if note.get("level")=="practice_verified" and note["source"] in only_color and
               variables.different_note_scope(note.get("exercise"),note.get("criterion")) else note for note in notes]


def snapshot(folder):
    status = read_json(folder/"status.json")
    with closing(read_db(folder/"catalog.sqlite3")) as conn:
        conn.execute("begin")
        sources = rows(conn,"select url,kind,title,state,diagnostic,discovered_from from sources order by rowid desc")
        notes = rows(conn,"""select n.source,n.direction,n.skill,n.evidence,n.exercise,n.criterion,n.level,n.created_at,s.title
                       from notes n join sources s on s.url=n.source order by n.created_at desc,n.source""")
        exists = {r[0] for r in conn.execute("select name from sqlite_master where type='table'")}
        notes = assessed_source_notes(conn, exists, notes)
        from .figma_lesson_journal import lesson_cards
        lessons = lesson_cards(conn, exists, notes, sources)
        from .figma_course_activity import cached_projection
        activity = cached_projection(conn, exists)
        review_counts = {}
        if {"course_mentor_reviews","practice_attempts"}.issubset(exists):
            review_counts = dict(conn.execute("""SELECT r.status, COUNT(*) FROM course_mentor_reviews r
                JOIN practice_attempts a ON a.id=r.attempt_id AND a.revision=r.revision
                WHERE r.status IN ('queued','reviewing','revise','needs_attention') GROUP BY r.status"""))
        if "practice_attempts" in exists:
            review_counts["ready"] = conn.execute("SELECT COUNT(*) FROM practice_attempts WHERE state='review_ready'").fetchone()[0]
        passed = conn.execute("select count(distinct source) from practice_attempts where state='passed'").fetchone()[0] if "practice_attempts" in exists else 0
        verdicts = dict(conn.execute("select status,count(*) from course_verifications group by status")) if "course_verifications" in exists else {}
        practice = read_json(folder/"practice-status.json")
        from .figma_course_flow import live_flow
        try:
            pause_value=(folder/"pause").read_bytes()
        except FileNotFoundError:
            pause_value=None
        flow=live_flow(conn,exists,status,practice,alive_research=process_alive(status.get("pid")),
                       alive_practice=process_alive(practice.get("pid")),
                       paused=pause_value not in (None,b"streamxr:finish-current-step-for-update"))
        if "practice_attempts" in exists and practice.get("attemptId"):
            attempt = conn.execute("select state,diagnostic,node_id,verdict,updated_at from practice_attempts where id=?",(practice["attemptId"],)).fetchone()
            if attempt:
                state,diagnostic,node_id,result,updated = attempt
                if result:
                    practice.update(state=state,detail=diagnostic or state,nodeId=node_id,updatedAt=updated,
                                    verdict=json.loads(result).get("status"),evidenceRefs=json.loads(result).get("evidenceRefs",[]))
    status.setdefault("counts",{})["mastered"] = passed
    return {"observedAt":now(), "status":status, "alive":process_alive(status.get("pid")),
            "sources":sources,"notes":notes,"lessons":lessons,"flow":flow,"learningActivity":activity,"reviewCounts":review_counts,"practice":practice,"verdicts":verdicts,
            "arsenal":read_json(folder/"arsenal-progress.json"),"backup":read_json(folder/"backup.json")}


def write_raw(folder, data):
    notes = data["notes"]; status = data["status"]
    rules = json.loads(Path(__file__).with_name("figma_course_rules.json").read_bytes())
    classifications = {rule["id"]:0 for rule in rules}
    compiled = {r["id"]:re.compile(r["pattern"],re.I) for r in rules}
    for n in notes:
        terms=" ".join(str(n[k] or "") for k in ("skill","direction","title"))
        for key,rule in compiled.items():
            if rule.search(terms):
                classifications[key] += 1
    live_state=status.get("state","waiting_for_research")
    if lifecycle.user_paused(folder):live_state="paused"
    elif data["alive"] is False and live_state in {"discovering","studying"}:live_state="stopped"
    topics=[{**{k:n[k] for k in ("source","skill","direction","title","exercise","criterion","level")},
             **{k:n[k] for k in ("recordedLevel","assessmentScope","assessmentLimit") if k in n},
             "learnedAt":n["created_at"],"verification":"verified" if n["level"]=="practice_verified" else "source_only"} for n in notes[:20]]
    counts=status["counts"]; verdicts=data["verdicts"]
    states={k:verdicts.get(k,0) for k in ("verified","contradicted","conflicting","unverified")}
    states["sourceOnly"]=sum(n["level"]!="practice_verified" for n in notes)
    result={"schemaVersion":1, "course":{"discovered":sum(s["kind"]=="community" for s in data["sources"]),
            "analyzed":len(notes),"mastered":counts["mastered"],"current":status.get("current",{}),
            "updatedAt":status.get("updatedAt"),"lastEvent":status.get("lastEvent",""),"lastError":status.get("lastError",""),
            "state":live_state,"file":status.get("figmaFileUrl","")},"totalTopics":len(notes),"topics":topics,
            "directions":status.get("directions",[]),"assignments":classifications,"practice":data["practice"],
            "verification":states,"learningActivity":data.get("learningActivity",{}),"reviewCounts":data.get("reviewCounts",{}),"lessons":data.get("lessons",[])}
    target=folder.parents[1]/"knowledge"/"learning"/"figma-course-input.json"
    target.parent.mkdir(parents=True,exist_ok=True)
    encoded=json.dumps(result,ensure_ascii=False,separators=(",",":")).encode("utf8")
    if not target.exists() or target.read_bytes()!=encoded:
        atomic(target,encoded)
    return result


def write_progress(folder, data):
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<","\\u003c").replace("\u2028","\\u2028").replace("\u2029","\\u2029")
    atomic(folder/"progress-data.js",("window.streamCourseData="+body+";").encode("utf8"))


def publish(folder, watch):
    folder.mkdir(parents=True,exist_ok=True)
    while True:
        if (folder/"catalog.sqlite3").is_file():
            try:
                with closing(read_db(folder/"catalog.sqlite3")) as check:
                    if check.execute("select count(*) from sqlite_master where name in ('notes','sources')").fetchone()[0] == 2:
                        break
            except sqlite3.Error:
                pass
        if not watch or lifecycle.at_boundary(folder):
            return
        time.sleep(3)
    with (folder/"progress.lock").open("a+b") as guard:
        guard.seek(0)
        try:
            msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
        except OSError:
            raise SystemExit("Просмотр уже обновляется")
        lifecycle.register(folder,"progress")
        atomic(folder/"progress.html",Path(__file__).with_suffix(".html").read_bytes())
        previous_backup = 0.0
        last_generation = None
        previous_sync = float("-inf")
        sync_problem = ""
        while True:
            if time.monotonic()-previous_sync >= 25:
                script = Path(__file__).resolve().parents[2]/"scripts"/"figma_course_arsenal.mjs"
                if script.is_file():
                    try:
                        sync = subprocess.run(["node", str(script), str(folder.parents[2])],
                                              timeout=20,capture_output=True,creationflags=subprocess.CREATE_NO_WINDOW)
                        sync_problem = "" if sync.returncode == 0 else "Снимок Арсенала пока не обновился."
                    except (OSError,subprocess.TimeoutExpired):
                        sync_problem = "Синхронизация Арсенала недоступна."
                else:
                    sync_problem = ""
                previous_sync = time.monotonic()
            data = snapshot(folder)
            atomic(folder/"live-activity.json",json.dumps(data.pop("flow"),ensure_ascii=False,separators=(",",":")).encode("utf8"))
            write_raw(folder,data)
            data["arsenalSyncError"] = sync_problem
            identity = (len(data["notes"]),len(data["sources"]),data["status"].get("updatedAt"),data["practice"].get("updatedAt"))
            terminal = data["alive"] is False
            if (time.monotonic() - previous_backup > 300 or terminal or not watch or lifecycle.at_boundary(folder)) and identity != last_generation:
                try:
                    data["backup"] = copy_catalog(folder)
                    last_generation = identity
                    previous_backup = time.monotonic()
                except (ValueError, OSError, sqlite3.Error) as exc:
                    data["backupError"] = str(exc)
            write_progress(folder,data)
            if not watch or lifecycle.at_boundary(folder):
                return
            time.sleep(8 if not terminal else 20)


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("folder",type=Path)
    cli.add_argument("--watch",action="store_true")
    opts=cli.parse_args()
    publish(opts.folder,opts.watch)
