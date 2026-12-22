"""Read-only projection of an active, owner-bound desktop submission."""
from hashlib import sha256
import hmac
import json
import re
import sqlite3
import time

from . import brain, core, dispatch, goal_profile, goals, governance, semantics


def _require(condition):
    if not condition:
        raise ValueError()


def _authenticate(query, row):
    # tools/streamxr_mcp_server.js fingerprints the compact UTF-8 JSON array.
    # Neither the key nor its digest belongs in the desktop response.
    _require(row["project"] == query["projectId"])
    owner = core._binding(row["project"], query["id"], row["idempotency_key"])
    values = [owner["id"], owner["projectId"], owner["keyHash"], query["request"]]
    raw = json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode()
    _require(hmac.compare_digest(query["submissionHash"], sha256(raw).hexdigest()))
    return owner["keyHash"]


def _single(db, query, row):
    _require(row["owner"] > 0 and goals.allowed(db, row))
    _require((row["state"] == "sending" and row["job"] is None) or
             (row["state"] == "pending" and row["job"] == query["id"]))
    _authenticate(query, row)
    _require(type(row["receipt_until"]) is int and row["receipt_until"] > time.time())
    return {"operation": None, "state": {"provider": "local"}}


def _goal(db, query, op):
    n, seq = op["goal"], op["seq"]
    _require(op["remote"] == 1 and op["phase"] in ("publishing", "pending")
             and op["attempt"] == 1 and op["goal_epoch"] == dispatch.epoch(db, n))
    key_hash = _authenticate(query, op)
    goal = db.execute("SELECT * FROM goals WHERE id=?", (n,)).fetchone()
    _require(goal and goal["state"] == "active" and goal["phase"] == "steps"
             and goal["project"] == op["project"] and goals.allowed(db, goal))
    # Unpinned legacy goals may resume in the runner. They cannot export a step here.
    _require(db.execute("SELECT 1 FROM roy_goal_profiles WHERE goal=?", (n,)).fetchone()
             and goal_profile.current(db, goal))
    _require(dispatch.latest(db, n, seq)["operation_id"] == query["id"])
    records = governance.schedule(db, goal)
    step = governance.choose(records)
    publishing = op["phase"] == "publishing"
    expected_job = None if publishing else query["id"]
    _require(step and step["seq"] == seq and step["attempts"] == op["attempt"]
             and step["state"] == ("sending" if publishing else "pending")
             and step["job"] == op["job"] == expected_job and step["kind"] == "action")
    root = db.execute("SELECT revision FROM roy_plans WHERE goal=?", (n,)).fetchone()
    _require(root and step.get("page_revision", root[0]) == op["plan_revision"]
             and sha256(step["task"].encode()).hexdigest() == op["payload_hash"])
    passed = {s["seq"] for s in records if s["state"] == "pass"}
    _require(passed.issuperset(step["depends_on"])
             and all(governance.verified(db, goal, s) for s in records if s["seq"] in passed))
    governance.require_profiles(step)
    skill, _, tools = semantics.binding(step["role"], step["skill_id"], step["reviewer"], step["work_type"])
    _require(skill["sha256"] == step["skill_hash"])
    operation = dict(id=query["id"], projectId=op["project"], workType=step["work_type"],
                     executor=semantics._agent_id(step["role"]), reviewer=semantics._agent_id(step["reviewer"]),
                     skill=step["skill_id"], tools=list(tools), criterion=step["criterion"], task=step["task"])
    from . import project_stream
    chosen = project_stream.binding(db,n)
    state = chosen or brain.snapshot(db)
    _require(state["provider"] != "unavailable")
    # The transport wrapper appended by Core.submit always says "local".
    # Apply privacy to the original owner instruction and the authorized step.
    if (db.execute("SELECT 1 FROM roy_group_goals WHERE goal=?", (n,)).fetchone()
            or any(brain.local_only(text) for text in (goal["body"], step["task"], step["criterion"]))):
        state = dict(provider="local", model="auto", effort="auto", revision=state["revision"])
    elif chosen and state["provider"] != "local":
        state = dict(state, projectScope=n)
    from .bot import SECRET
    result = {"operation": operation, "state": state}
    raw = json.dumps(result, ensure_ascii=False)
    _require(not SECRET.search(raw) and all(secret not in raw for secret in
             (op["idempotency_key"], key_hash, query["submissionHash"])))
    _require(type(op["lease_until"]) is int and op["lease_until"] > time.time())
    return result


def _read(db, query):
    _require(type(query) is dict and set(query) == {"id", "projectId", "submissionHash", "request"}
             and all(type(value) is str and value.strip() for value in query.values())
             and re.fullmatch("[a-f0-9]{32}", query["id"])
             and re.fullmatch("[a-f0-9]{64}", query["submissionHash"])
             and len(query["request"].encode("utf-16-le")) <= 24000)
    op = db.execute("SELECT * FROM roy_operations WHERE operation_id=?", (query["id"],)).fetchone()
    singles = []
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='work'").fetchone():
        singles = db.execute("""SELECT owner,project,state,job,idempotency_key,receipt_until
                               FROM work WHERE operation_id=? LIMIT 2""", (query["id"],)).fetchall()
    _require(len(singles) + int(op is not None) == 1)
    return _goal(db, query, op) if op is not None else _single(db, query, singles[0])


def status(db, query):
    """Observe one SQLite snapshot. No profile creation, remote lookup or queue mutation."""
    factory = db.row_factory
    own = not db.in_transaction
    try:
        db.row_factory = sqlite3.Row
        if own:
            db.execute("BEGIN")
        return _read(db, query)
    except (ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError,
            OverflowError, OSError, core.CoreError, sqlite3.Error):
        raise ValueError() from None
    finally:
        db.row_factory = factory
        if own and db.in_transaction:
            db.rollback()
