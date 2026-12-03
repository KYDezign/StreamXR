"""Read-only lesson cards built from the same transaction as the course counters."""
import json


def unpack(value):
    if not value:
        return {}
    try:
        obj = json.loads(value)
        return obj if isinstance(obj, dict) else {}
    except (ValueError, TypeError):
        return {}


def measured_frame(row, receipt_field, job_field):
    receipt = unpack(row.get(receipt_field))
    data = receipt.get("data") or {}
    artifact = row.get("artifact_revision") or row.get("revision") or 1
    artifact_id = row["id"] if artifact == 1 else row["id"] + "-r" + str(artifact)
    if (data.get("attempt_id") != artifact_id or receipt.get("status") != "answered" or not row.get(job_field)
            or receipt.get("id") != row[job_field] or receipt.get("action") != "figma_exam_observe"
            or not row.get("node_id") or data.get("file_key") != row["file_key"]
            or data.get("node_id") != row["node_id"]):
        return None
    fields = ("width","height","direction","layoutMode","padding","spacing","gridColumnCount","gridColumnGap","stage")
    frame = {k:data[k] for k in fields if k in data}
    frame["children"] = [{k:c[k] for k in ("name","x","y","width","height") if k in c}
                         for c in data.get("children",[]) if isinstance(c,dict)]
    return frame


def lesson_cards(conn, tables, notes):
    if "practice_attempts" not in tables:
        return []
    by_source = {note["source"]:note for note in notes}
    result = []
    attempts = conn.execute("SELECT * FROM practice_attempts ORDER BY (state='passed'),updated_at DESC LIMIT 24")
    fields = [c[0] for c in attempts.description]
    for values in attempts.fetchall():
        row = dict(zip(fields, values))
        note = by_source.get(row["source"], {})
        spec = unpack(row.get("spec"))
        correction = unpack(row.get("correction"))
        # The worker moves the first complete receipt here before issuing the resize request.
        row["first_observation_id"] = unpack(row.get("initial_receipt")).get("id")
        frames = [frame for frame in (measured_frame(row,"initial_receipt","first_observation_id"),
                                      measured_frame(row,"observe_receipt","observe_job")) if frame]
        review = None
        if "course_mentor_reviews" in tables:
            record = conn.execute("SELECT status,checks,feedback FROM course_mentor_reviews WHERE attempt_id=? AND revision=?",
                                  (row["id"],row.get("revision",1))).fetchone()
            if record:
                review = {"status":record[0],"checks":json.loads(record[1]),"feedback":record[2]}
        known = None
        if "course_verifications" in tables:
            known = bool(conn.execute("""SELECT 1 FROM course_verifications WHERE technique=? AND status='verified'
                AND attempt_id<>? AND substr(attempt_id,1,length(?)+2)<>? LIMIT 1""",
                (row["technique"],row["id"],row["id"],row["id"]+"-r")).fetchone())
            if not known and "course_experience" in tables:
                known = bool(conn.execute("SELECT 1 FROM course_experience WHERE technique=? AND first_source IS NULL LIMIT 1",
                                          (row["technique"],)).fetchone())
        steps = []
        if spec: steps.append("Локальная модель подготовила макет")
        if row.get("node_id") and unpack(row.get("apply_receipt")).get("status") == "answered":
            steps.append("Figma Bridge создал учебный фрейм")
        if unpack(row.get("resize_receipt")).get("status") == "answered": steps.append("Figma Bridge изменил ширину")
        if frames: steps.append("Figma вернула фактические размеры")
        if row.get("explanation"): steps.append("Ученик объяснил результат")
        if review and review["checks"]: steps.append("Codex проверил критерии")
        history = []
        if "course_mentor_reviews" in tables:
            for number, packet, feedback in conn.execute("""SELECT revision,packet,feedback FROM course_mentor_reviews
                    WHERE attempt_id=? AND revision<? ORDER BY revision DESC LIMIT 6""",
                    (row["id"],row.get("revision",1))):
                previous = unpack(packet)
                history.append({"revision":number,"explanation":previous.get("learnerExplanation",""),"feedback":feedback})
        result.append({"history":history,"id":row["id"],"source":row["source"],"title":note.get("skill") or note.get("title") or row["technique"],
            "task":correction.get("correctedExercise") or note.get("exercise"),"criterion":note.get("criterion"),
            "correction":correction.get("correction"),"model":row["model"],"state":row["state"],
            "statusText":row.get("diagnostic",""),"revision":row.get("revision",1),"spec":spec,
            "frames":frames,"nodeId":row.get("node_id"),"fileKey":row["file_key"],"verifiedNode":bool(frames),
            "known":known,"steps":steps,"explanation":row.get("explanation"),"feedback":row.get("feedback"),"review":review})
    return result
