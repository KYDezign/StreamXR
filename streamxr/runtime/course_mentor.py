"""Persistent, revision-specific review of a local learner's work. The worker owns commits."""
import hashlib
import json
import time


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _table(db):
    db.execute("""CREATE TABLE IF NOT EXISTS course_mentor_reviews(
      attempt_id TEXT NOT NULL, revision INTEGER NOT NULL, packet TEXT NOT NULL, digest TEXT NOT NULL,
      status TEXT NOT NULL, feedback TEXT NOT NULL DEFAULT '', checks TEXT NOT NULL DEFAULT '[]',
      requested_at REAL NOT NULL, claimed_at REAL, completed_at REAL, PRIMARY KEY(attempt_id,revision))""")


def recover_unread_reviews(db):
    """Retry pre-0.11.2 handoffs once after the read capability was corrected."""
    _table(db)
    with db:
        db.execute("CREATE TABLE IF NOT EXISTS mentor_migrations (id TEXT PRIMARY KEY)")
        applied = db.execute("INSERT OR IGNORE INTO mentor_migrations VALUES (?)",
                             ("scoped_lesson_read_v2",)).rowcount
        if applied:
            db.execute("""UPDATE course_mentor_reviews SET status='queued',feedback='',claimed_at=NULL
                WHERE status='needs_attention' AND checks='[]' AND feedback=?""",
                ("Наставник не подтвердил чтение задания через MCP.",))


def get_review(db, attempt_id, revision):
    _table(db)
    row = db.execute("""SELECT status,feedback,checks FROM course_mentor_reviews
      WHERE attempt_id=? AND revision=?""", (attempt_id, revision)).fetchone()
    if not row:
        return None
    return {"status":row[0], "feedback":row[1], "checks":json.loads(row[2])}


def request_review(db, *, attempt_id, revision, packet):
    _table(db)
    if not isinstance(revision, int) or revision < 1 or not isinstance(attempt_id, str) or not attempt_id.strip():
        raise ValueError("Expected a versioned attempt")
    keys = ("lesson", "learnerExplanation", "acceptanceCriteria", "evidence", "verdict")
    public = {key:packet[key] for key in keys}
    for key in ("lesson","learnerExplanation"):
        if not isinstance(public[key],str) or not public[key].strip():
            raise ValueError("An actual assignment and learner explanation are required")
    criteria = public["acceptanceCriteria"]
    if not isinstance(criteria,list) or not 1 <= len(criteria) <= 24:
        raise ValueError("Expected a bounded acceptance rubric")
    for entry in criteria:
        if not all(isinstance(entry.get(k), str) and entry[k].strip() for k in ("id","description")):
            raise ValueError("A rubric item needs an ID and an observable criterion")
    if len({c["id"] for c in criteria}) != len(criteria):
        raise ValueError("Duplicate rubric ID")
    if not isinstance(public["evidence"],dict) or not public["evidence"] or not isinstance(public["verdict"],dict):
        raise ValueError("Missing local observation")
    body = _json(public)
    if len(body.encode()) > 48000:
        raise ValueError("Review packet exceeds 48 KB")
    digest = hashlib.sha256(body.encode()).hexdigest()
    db.execute("""INSERT OR IGNORE INTO course_mentor_reviews(attempt_id,revision,packet,digest,status,requested_at)
      VALUES(?,?,?,?,'queued',?)""", (attempt_id,revision,body,digest,time.time()))
    saved = db.execute("SELECT digest FROM course_mentor_reviews WHERE attempt_id=? AND revision=?", (attempt_id,revision)).fetchone()
    if saved[0] != digest:
        raise ValueError("The same revision has been reused for different work")
    return get_review(db,attempt_id,revision)


def complete_review(db, attempt_id, revision, reply):
    row = db.execute("SELECT packet,status FROM course_mentor_reviews WHERE attempt_id=? AND revision=?",
                     (attempt_id,revision)).fetchone()
    if not row or row[1] != "reviewing":
        raise ValueError("This review is not awaiting a response")
    packet = json.loads(row[0])
    ids = {item["id"] for item in packet["acceptanceCriteria"]}
    checks = reply["checks"]
    if not isinstance(checks,list) or len(checks)!=len(ids) or {c["id"] for c in checks}!=ids:
        raise ValueError("The mentor must evaluate every original acceptance criterion once")
    if any(type(c.get("passed")) is not bool or not isinstance(c.get("reason"),str) or not c["reason"].strip() for c in checks):
        raise ValueError("Each criterion requires a decision and explanation")
    passed = all(c["passed"] for c in checks)
    if passed and (packet["verdict"].get("status")!="verified" or not packet["verdict"].get("evidenceRefs")):
        raise ValueError("Practical approval requires an independently observed artifact")
    feedback = reply.get("feedback")
    if not isinstance(feedback,str) or not feedback.strip():
        raise ValueError("The learner needs the mentor's feedback")
    status = "passed" if passed else "revise"
    changed = db.execute("""UPDATE course_mentor_reviews SET status=?,feedback=?,checks=?,completed_at=?
      WHERE attempt_id=? AND revision=? AND status='reviewing'""",
      (status,feedback,_json(checks),time.time(),attempt_id,revision)).rowcount
    if changed != 1:
        raise ValueError("Review already settled")
    return get_review(db,attempt_id,revision)
