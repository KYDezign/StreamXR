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
    data = receipt.get("data")
    if not isinstance(data, dict):
        return None
    artifact = row.get("artifact_revision") or row.get("revision") or 1
    artifact_id = row["id"] if artifact == 1 else row["id"] + "-r" + str(artifact)
    if (data.get("attempt_id") != artifact_id or receipt.get("status") != "answered" or not row.get(job_field)
            or receipt.get("id") != row[job_field] or receipt.get("action") != "figma_exam_observe"
            or not row.get("node_id") or data.get("file_key") != row["file_key"]
            or data.get("node_id") != row["node_id"]):
        return None
    fields = ("width","height","direction","layoutMode","padding","spacing","gridColumnCount","gridColumnGap","stage","kind","variableId","variableName","value")
    frame = {k:data[k] for k in fields if k in data}
    frame["children"] = [{k:c[k] for k in ("id","type","name","x","y","width","height","resolvedColor","aliasId","characters","lineHeight","textAutoResize","textTruncation","horizontalSizing") if k in c}
                         for c in data.get("children",[]) if isinstance(c,dict)]
    return frame


def planned_layers(spec, stage):
    # Use the exercise's own independent acceptance calculation for grids.
    if spec.get("kind") == "shared_variable":
        return []
    if spec.get("kind") == "grid_resize":
        from .figma_course_grid import metrics
        expected, _ = metrics(spec, {"children":[]}, stage)
        return [{key:expected[f"tile{i}.{key}"] for key in ("name","width","height")}
                for i in range(len(spec["tiles"]))]
    return [{key:c[key] for key in ("name","width","height")} for c in spec.get("children",[])]


def author_assignment(conn, tables, source):
    if "source_assignments" not in tables:
        return {"status":"pending"}
    result = conn.execute("""SELECT status,title,steps_json,locator,checked_at,detail
        FROM source_assignments WHERE source=?""", (source,)).fetchone()
    if not result:
        return {"status":"pending"}
    status,title,steps,locator,checked_at,detail = result
    return {"status":status,"title":title,"steps":json.loads(steps or "[]"),"locator":locator,
            "checkedAt":checked_at,"detail":detail}


def lesson_cards(conn, tables, notes, sources=()):
    if "practice_attempts" not in tables:
        return []
    by_source = {note["source"]:note for note in notes}
    source_titles = {item["url"]:item.get("title") for item in sources}
    references = (dict(conn.execute("SELECT source,reference_source FROM practice_targets"))
                  if "practice_targets" in tables else {})
    citations = ({url:(title,excerpt) for url,title,excerpt in
                  conn.execute("SELECT source,title,excerpt FROM practice_target_sources")}
                 if "practice_target_sources" in tables else {})
    result = []
    attempts = conn.execute("SELECT * FROM practice_attempts ORDER BY (state='passed'),updated_at DESC LIMIT 24")
    fields = [c[0] for c in attempts.description]
    for values in attempts.fetchall():
        row = dict(zip(fields, values))
        original = by_source.get(row["source"], {})
        note = original or by_source.get(references.get(row["source"]), {})
        cited_title, cited_text = citations.get(row["source"], (None,None))
        spec = unpack(row.get("spec"))
        correction = unpack(row.get("correction"))
        # The worker moves the first complete receipt here before issuing the resize request.
        row["first_observation_id"] = unpack(row.get("initial_receipt")).get("id")
        frames = [frame for frame in (measured_frame(row,"initial_receipt","first_observation_id"),
                                      measured_frame(row,"observe_receipt","observe_job")) if frame]
        for frame in frames:
            frame["plannedLayers"] = planned_layers(spec, frame.get("stage") or "initial")
        author = author_assignment(conn, tables, row["source"])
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
        if unpack(row.get("resize_receipt")).get("status") == "answered":
            steps.append("Figma Bridge изменил переменную" if spec.get("kind") == "shared_variable" else "Figma Bridge изменил ширину")
        if frames: steps.append("Figma вернула цвета и привязки" if spec.get("kind") == "shared_variable" else "Figma вернула фактические размеры")
        if row.get("explanation"): steps.append("Ученик объяснил результат")
        if review and review["checks"]: steps.append("Codex проверил критерии")
        history = []
        if "course_mentor_reviews" in tables:
            for number, packet, feedback in conn.execute("""SELECT revision,packet,feedback FROM course_mentor_reviews
                    WHERE attempt_id=? AND revision<? ORDER BY revision DESC LIMIT 6""",
                    (row["id"],row.get("revision",1))):
                previous = unpack(packet)
                history.append({"revision":number,"explanation":previous.get("learnerExplanation",""),"feedback":feedback})
        exercise = correction.get("correctedExercise") or note.get("exercise")
        criterion = note.get("criterion")
        original_exercise = None
        if row["technique"]=="figma.text.reflow":
            from . import figma_course_reflow as reflow
            exercise,criterion=reflow.EXERCISE,reflow.CRITERION
            note={**note,"skill":reflow.TITLE}
        if spec.get("kind") == "shared_variable":
            original_exercise = note.get("exercise")
            exercise = "Создать общую переменную цвета, привязать к заливкам слоёв и изменить её значение один раз."
            criterion = "После изменения у тех же слоёв сохраняется ID переменной, и Figma возвращает её новый цвет для каждого слоя."
        result.append({"originalExercise":original_exercise if original_exercise!=exercise else None,"history":history,"id":row["id"],"source":row["source"],"title":note.get("skill") or note.get("title") or row["technique"],
            "sourceTitle":cited_title or source_titles.get(row["source"]) or original.get("title"),"sourceQuote":cited_text or original.get("evidence"),"authorAssignment":author,
            "task":exercise,"criterion":criterion,
            "correction":correction.get("correction"),"model":row["model"],"state":row["state"],
            "statusText":row.get("diagnostic",""),"revision":row.get("revision",1),"spec":spec,
            "frames":frames,"nodeId":row.get("node_id"),"fileKey":row["file_key"],"verifiedNode":bool(frames),
            "known":known,"steps":steps,"explanation":row.get("explanation"),"feedback":row.get("feedback"),"review":review})
    return result
