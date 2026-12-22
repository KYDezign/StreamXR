"""Store a verified technique once, preserving provenance and idempotency on retries."""
import hashlib
import json
import unicodedata


def _term(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("A non-empty technique or observation is required")
    return " ".join(unicodedata.normalize("NFKC", value).casefold().split())


def _fingerprint(technique, finding):
    required = ("operation", "condition", "outcome")
    if not isinstance(finding, dict) or set(finding) != set(required):
        raise ValueError("An observation needs an operation, condition and outcome")
    normalized = {key: _term(finding[key]) for key in required}
    body = json.dumps([_term(technique), normalized], ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(body.encode()).hexdigest()


def _schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS course_experience(
      fingerprint TEXT PRIMARY KEY, technique TEXT NOT NULL, finding TEXT NOT NULL,
      confirmations INTEGER NOT NULL DEFAULT 0, first_source TEXT, last_source TEXT,
      last_artifact TEXT, last_verified_at TEXT)""")
    db.execute("CREATE INDEX IF NOT EXISTS course_exp_technique ON course_experience(technique)")
    db.execute("""CREATE TABLE IF NOT EXISTS course_verifications(
      attempt_id TEXT PRIMARY KEY, technique TEXT NOT NULL, fingerprint TEXT,
      status TEXT NOT NULL, source TEXT NOT NULL, artifact TEXT, evidence TEXT)""")


def known_practice(db, technique, *, known_recipes=()):
    _schema(db)
    key = _term(technique)
    if key in {_term(value) for value in known_recipes}:
        return True
    return bool(db.execute("SELECT 1 FROM course_experience WHERE technique=? LIMIT 1", (key,)).fetchone())


def register_baseline(db, technique, finding):
    """Use only for an existing, independently verified procedure; never infer a pass for this course."""
    _schema(db)
    db.execute("INSERT OR IGNORE INTO course_experience(fingerprint,technique,finding) VALUES(?,?,?)",
               (_fingerprint(technique, finding), _term(technique), json.dumps(finding, ensure_ascii=False)))


def record_practice(db, *, technique, finding, verified, attempt_id, source, artifact, verdict):
    """Caller owns the SQLite transaction containing its exam receipt and this memory update."""
    _schema(db)
    key = _term(technique)
    if not all(isinstance(x, str) and x.strip() for x in (attempt_id, source)):
        raise ValueError("A stable attempt ID and a source are required")
    digest = _fingerprint(technique, finding)
    status = verdict["status"]
    if status not in {"verified", "contradicted", "conflicting", "unverified", "outdated", "source_only"}:
        raise ValueError("Invalid evidence verdict")
    passed = status == "verified"
    refs = verdict.get("evidenceRefs", [])
    if verified != passed or (passed and (not artifact or not refs)):
        raise ValueError("A passing check requires an independently read artifact and evidence")
    evidence = json.dumps(sorted(set(refs)), ensure_ascii=False)
    inserted = db.execute("""INSERT OR IGNORE INTO course_verifications
      (attempt_id,technique,fingerprint,status,source,artifact,evidence) VALUES(?,?,?,?,?,?,?)""",
      (attempt_id, key, digest, status, source, artifact, evidence)).rowcount
    if not inserted:
        prior = db.execute("""SELECT technique,fingerprint,status,source,artifact,evidence
          FROM course_verifications WHERE attempt_id=?""", (attempt_id,)).fetchone()
        if tuple(prior) != (key, digest, status, source, artifact, evidence):
            raise ValueError("A prior receipt for this attempt has different evidence")
        return "replayed"
    if not passed:
        return "failed"
    added = db.execute("""INSERT OR IGNORE INTO course_experience
      (fingerprint,technique,finding,first_source) VALUES(?,?,?,?)""",
      (digest, key, json.dumps(finding, ensure_ascii=False), source)).rowcount
    db.execute("""UPDATE course_experience SET confirmations=confirmations+1,
      last_source=?, last_artifact=?, last_verified_at=strftime('%Y-%m-%dT%H:%M:%fZ','now')
      WHERE fingerprint=?""", (source, artifact, digest))
    return "new" if added else "confirmed"
