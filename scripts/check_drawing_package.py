"""Проверка чертежа блока 80 × 40 × 20 мм в отдельном чате собранного Tauri-приложения."""
import argparse
import base64
import json
import hashlib
import shutil
import tempfile
import time
from uuid import uuid4
from pathlib import Path

from check_core_chat_package import WebView, wait


def check(program, drawing, output, vision_model, blender_access=False, compare_runs=False, revoke=False, integrity=False):
    run = Path(tempfile.mkdtemp(prefix="drawing-", dir=output))
    project = run / "project"
    project.mkdir()
    started = time.monotonic()
    attempt = 1

    def record(step, value):
        event = {"attempt": attempt, "seconds": round(time.monotonic() - started, 3), "step": step, "value": value}
        with (run / "result.jsonl").open("a", encoding="utf8") as log:
            print(json.dumps(event, ensure_ascii=False), file=log)
        print(step, value, flush=True)

    if blender_access:
        policy = run / "data/stream-core/core/capabilities.json"
        policy.parent.mkdir(parents=True, exist_ok=True)
        template = Path(__file__).resolve().parents[1] / "core/capabilities.json"
        registry = json.loads(template.read_text(encoding="utf-8"))
        actor = next(row for row in registry["actors"] if row["id"] == "app-agent")
        for cap in ("blender.read", "blender.write.scoped"):
            if cap not in actor["grants"]:
                actor["grants"].append(cap)
        staged = policy.with_suffix(".tmp")
        staged.write_text(json.dumps(registry, ensure_ascii=False), encoding="utf-8")
        staged.replace(policy)
        record("isolated_blender_access", True)

    ui = WebView(str(program), run)
    try:
        wait("native bridge", lambda: ui.js("!!window.__TAURI_INTERNALS__?.invoke"))
        record("version", ui.native("app_version"))

        ui.native("fs_root_add", path=str(project), write=True)
        settings = {
            "streamxr.projects": [{"id": "drawing", "name": "Проверка чертежа", "path": str(project)}],
            "streamxr.currentProject": "drawing",
            "streamxr.search": False,
            "streamxr.autoUpdate": False,
        }
        if vision_model:
            settings["streamxr.routing"] = {"vision": vision_model}
        for key, value in settings.items():
            ui.js("localStorage.setItem(" + json.dumps(key) + "," + json.dumps(json.dumps(value)) + ")")
        ui.call("Page.reload")
        for attempt in range(1, 3 if compare_runs else 2):
            if attempt == 2:
                wait("return to project", lambda: click_label("Проверка чертежа"))
                ui.click(".ds-sessions summary")
                ui.click(".ds-sessions-menu button")
                wait("fresh project session", lambda: ui.js("!!document.querySelector('.composer textarea') && !document.querySelector('.drawing-result')"))
            previous_files = set(project.glob("*.blend"))
            selector = ".composer input[type=file]"
            wait("attachment input", lambda: ui.js("!!document.querySelector(" + json.dumps(selector) + ")"))
            root = ui.call("DOM.getDocument")["root"]["nodeId"]
            node = ui.call("DOM.querySelector", nodeId=root, selector=selector)["nodeId"]
            ui.call("DOM.setFileInputFiles", files=[str(drawing)], nodeId=node)
            wait("attachment", lambda: ui.js("document.querySelector('.chat-files')?.innerText.includes(" + json.dumps(drawing.name) + ")"))
            record("attachment", drawing.name)
            submitted_at = time.monotonic()
            ui.send("Создай в Blender прямоугольный блок по приложенному чертежу. Проверь размеры сохранённой детали.",
                    ui.js("document.querySelector('button.send').getAttribute('aria-label')"))
            button = ".drawing-result button"
            record("submitted", True)
            ui.click(button)

            def wait_card(text):
                previous = None
                def state():
                    nonlocal previous
                    error = ui.js("document.querySelector('.drawing-result [role=alert]')?.innerText")
                    if error:
                        raise RuntimeError(error)
                    card = ui.js("document.querySelector('.drawing-result')?.innerText") or ""
                    if card != previous:
                        previous = card
                        record("card_state", card[:250] if card else ui.js("document.querySelector('main')?.innerText.slice(-450)"))
                    return text in card
                try:
                    wait(text, state, 180)
                except RuntimeError:
                    record("visible_card", ui.js("document.querySelector('.drawing-result')?.innerText || document.querySelector('main')?.innerText.slice(-1400)"))
                    (run / "failure.png").write_bytes(base64.b64decode(ui.call("Page.captureScreenshot", format="png")["data"]))
                    raise

            wait_card("Подтвердить размеры")
            wait_card("80 × 40 × 20")
            record("read", [80, 40, 20])
            ui.click(button)
            wait_card("Открыть в Blender")
            record("submit_to_verified_seconds", round(time.monotonic() - submitted_at, 3))
            ui.click(".drawing-result summary")
            record("receipt", ui.js("document.querySelector('.drawing-result').innerText"))
            (run / ("card.png" if attempt == 1 else "card-repeat.png")).write_bytes(base64.b64decode(ui.call("Page.captureScreenshot", format="png")["data"]))
            scenes = list(set(project.glob("Block-*.blend")) - previous_files)
            if len(scenes) != 1:
                raise RuntimeError("Ожидалась одна сохранённая сцена")
            record("file", str(scenes[0]))
            ticket = scenes[0].stem.removeprefix("Block-")
            modified = scenes[0].stat().st_mtime_ns
            repeat = ui.native("drawing_build", project=str(project), ticket=ticket, mm=[80, 40, 20])
            if scenes[0].stat().st_mtime_ns != modified or set(project.glob("*.blend")) != previous_files.union(scenes):
                raise RuntimeError("Повтор изменил сохранённую сцену")
            record("repeat", repeat["actual"])
            try:
                ui.native("drawing_build", project=str(project), ticket=ticket, mm=[81, 40, 20])
            except RuntimeError as error:
                if "расходятся" not in str(error):
                    raise
            else:
                raise RuntimeError("Принят неверный размер")
            record("mismatch_rejected", True)
            ui.call("Page.reload")
            wait("project chat", lambda: ui.js("!!document.querySelector('.ds-chat-head strong')"))
            ui.js("""document.querySelector('button[aria-label="Открыть чат проекта"]')?.click()""")
            wait_card("Открыть в Blender")
            record("restored", True)
            if integrity:
                file = scenes[0]
                def digest(path):
                    with path.open("rb") as handle:
                        return hashlib.file_digest(handle, "sha256").hexdigest()
                original_hash = digest(file)
                def card_digest():
                    return ui.js("document.querySelector('.drawing-result details code')?.textContent")
                assert repeat["sha256"] == original_hash == card_digest()
                # A real replacement with identical dimensions must still invalidate the receipt.
                other = ui.native("drawing_build", project=str(project), ticket=str(uuid4()), mm=[80, 40, 20])
                replacement = Path(other["path"])
                replacement_hash = digest(replacement)
                assert replacement_hash != original_hash
                shutil.copyfile(replacement, file)
                ui.click(".drawing-result button")
                wait("changed file reported", lambda: ui.js("document.querySelector('.drawing-result [role=alert]')?.textContent.includes('изменился')"))
                assert card_digest() == original_hash
                held = file.with_suffix(".held")
                file.rename(held)
                try:
                    ui.click(".drawing-result button:last-child")
                    wait("missing scene reported", lambda: ui.js("document.querySelector('.drawing-result [role=alert]')?.textContent.includes('отсутствует')"))
                    assert not file.exists()
                finally:
                    held.rename(file)
                ui.click(".drawing-result button:last-child")
                wait("replacement accepted after real measurement", lambda: card_digest() == replacement_hash, 90)
                receipts = [r for r in ui.native("journal_read", limit=1000)
                            if r.get("type") == "practice_verified" and r.get("taskId") == ticket]
                assert {original_hash, replacement_hash} <= {r.get("sha256") for r in receipts}
                measured = next(r for r in receipts if r["eventId"] == repeat["observationId"])
                assert measured["callId"] == repeat["callId"] and measured["session"]
                assert measured["sha256"] == original_hash
                limits = ui.js("(()=>{const s=new Date();s.setHours(0,0,0,0);const e=new Date(s);e.setDate(e.getDate()+1);return {start:+s,end:+e}})()")
                day = ui.native("learning_dashboard_day", **limits)
                for receipt in receipts:
                    row = next(e for e in day if e["id"] == receipt["eventId"])
                    assert row["call"] == receipt["callId"] and row["session"] == receipt["session"]
                    assert row["scene"] == {"actualMm":receipt["actualMm"], "path":receipt["artifact"], "sha256":receipt["sha256"]}
                for image, model, reason in [
                    ("", vision_model or "qwen3-vl:8b", "размер изображения"),
                    ("!!!", vision_model or "qwen3-vl:8b", "400"),
                    (base64.b64encode(drawing.read_bytes()).decode(), "streamxr-absent-" + uuid4().hex + ":test", "404"),
                ]:
                    try:
                        ui.native("drawing_read", ticket=ticket, model=model, image=image)
                    except RuntimeError as error:
                        assert reason in str(error), str(error)
                    else:
                        raise AssertionError("Vision check unexpectedly succeeded")
                runs = ui.native("sx_execution_trace", project="Проверка чертежа", projectId="drawing")["runs"]
                steps = next(run["steps"] for run in runs if run["turn"] == ticket)
                for receipt in receipts:
                    matches = [s for s in steps if s["callId"] == receipt["callId"]]
                    assert len(matches) == 1 and matches[0]["observationId"] == receipt["eventId"]
                    assert matches[0]["scene"]["sha256"] == receipt["sha256"]
                prompt = "Прочти чертёж для Blender"
                interactive = ui.native("ontology_skill", text=prompt)["skill"]
                assert "editor_connect" in [s["id"] for s in interactive["steps"]]
                method = ui.native("ontology_skill", text=prompt, executionMode="background")["skill"]
                assert "editor_connect" not in [s["id"] for s in method["steps"]]
                declared = {s["id"]:s["tool"] for s in method["steps"]}
                assert len(declared) == len(method["steps"])
                calls = [s for s in steps if s.get("skill") == method["id"]]
                assert {s["methodStep"] for s in calls if s["status"] == "ok"} == set(declared)
                assert all(declared[s["methodStep"]] == s["tool"] and s["executionMode"] == method["executionMode"] for s in calls)
                assert any(s["methodStep"] == "read_image" and s["status"] == "ok" for s in calls)
                assert any(s["methodStep"] == "read_image" and s["status"] == "error" and s["callId"] for s in calls)
                assert any(s["methodStep"] == "read_image" and s["type"] == "preflight_reject" and not s["callId"] for s in calls)
                assert any(s["methodStep"] == "blender_create" and s["status"] == "ok" for s in calls)
                assert any(s["methodStep"] == "blender_object_info" and s["status"] == "error" and s["callId"] for s in calls)
                assert any(s["type"] == "preflight_reject" and not s["callId"] for s in calls)
                starts = {e["callId"] for e in ui.native("journal_read", limit=1000)
                          if e.get("type") == "work_call_start" and e.get("taskId") == ticket}
                assert all(s["callId"] in starts for s in calls if s["callId"])
                vision = [e for e in ui.native("journal_read", limit=1000)
                          if e.get("taskId") == ticket and e.get("type") == "work_call_finish" and e.get("methodStep") == "read_image"]
                for finished in vision:
                    entries = ui.native("model_trace_read", model=finished["model"], limit=100)["entries"]
                    assert any(e.get("callId") == finished["callId"] and e.get("verdict") == finished["status"]
                               and e.get("methodStep") == finished["methodStep"] and e.get("taskId") == ticket for e in entries)
                assert {e["status"] for e in vision} == {"ok", "error"}
                summary = ui.native("model_trace_read", model=vision_model or "qwen3-vl:8b", limit=100)
                outcomes = [entry.get("verdict") for entry in summary["entries"]]
                assessed = sum(outcomes.count(kind) for kind in ("ok", "error", "blocked"))
                habits = summary["habits"]
                assert habits["assessed"] == assessed and habits["errors"] == outcomes.count("error") >= 1
                assert 0 < habits["successRate"] == outcomes.count("ok") / assessed < 1
                record("vision_outcomes", {k:habits[k] for k in ("assessed", "ok", "errors", "successRate")})
                record("method_calls", [(s["methodStep"], s["type"], s["status"], s["callId"]) for s in calls])
                record("changed_scene_verified", {"original": original_hash, "replacement": replacement_hash})
            def click_label(label):
                return ui.js("(()=>{const button=[...document.querySelectorAll('button')].find(b=>b.textContent.trim()==="
                             + json.dumps(label) + ");if(!button)return false;button.click();return true})()")

            wait("core navigation", lambda: click_label("Ядро и обучение"))
            wait("actual saved-scene receipt", lambda: ui.js("document.querySelector('.ldash-latest strong')?.textContent.includes('80.00')"))
            replies = ui.js("Number(document.querySelectorAll('.ldash-day-metrics dd')[1].textContent)")
            if replies < 1:
                raise RuntimeError("Dashboard omitted the saved-scene reply")
            wait("receipt link", lambda: click_label("Открыть результат"))
            wait("artifact in journal", lambda: ui.js("document.querySelector('.ldash-event[open]')?.innerText.includes("
                 + json.dumps(scenes[0].name) + ")"))
            record("dashboard_receipt", {"file": scenes[0].name, "repliesToday": replies})
        if revoke:
            for revoke_actor in (True, False):
                audit = policy.parent / "gate-audit.jsonl"
                offset = audit.stat().st_size
                ticket = str(uuid4())
                args = dict(project=str(project), ticket=ticket, mm=[80, 40, 20])
                ui.js("window.revocationResult=null; window.__TAURI_INTERNALS__.invoke('drawing_build'," +
                      json.dumps(args) + ").then(x=>window.revocationResult={ok:true},e=>window.revocationResult={error:String(e)});true")
                def readback_started():
                    with audit.open("rb") as log:
                        log.seek(offset)
                        events = [json.loads(line) for line in log if line.endswith(b'\n')]
                    tools = [e.get("tool") for e in events if e.get("allowed")]
                    return "blender_create" in tools and "blender_object_info" in tools[tools.index("blender_create")+1:]
                wait("live readback authorization after creation", readback_started, 140)
                original = policy.read_bytes()
                try:
                    if revoke_actor:
                        changed = json.loads(original)
                        owner = next(a for a in changed["actors"] if a["id"] == "app-agent")
                        owner.setdefault("denied", []).append("blender.write.scoped")
                        staged.write_text(json.dumps(changed), encoding="utf8")
                        staged.replace(policy)
                    else:
                        ui.native("fs_root_set_write", path=str(project), write=False)
                    outcome = wait("refusal at publication", lambda: ui.js("window.revocationResult"), 90)
                    assert ("Ядро не разрешило" if revoke_actor else "только для чтения") in outcome.get("error",""), outcome
                    assert not (project / ("Block-" + ticket + ".blend")).exists()
                    assert not any(e.get("type") == "practice_verified" and e.get("taskId") == ticket
                                   for e in ui.native("journal_read", limit=1000))
                    record("revoked_during_readback", outcome)
                finally:
                    if revoke_actor:
                        staged.write_bytes(original)
                        staged.replace(policy)
                    else:
                        ui.native("fs_root_set_write", path=str(project), write=True)
                restored = ui.native("drawing_build", **args)
                assert all(abs(a-b) < 0.0001 for a,b in zip(restored["actual"], args["mm"], strict=True))
                record("resumed_after_grant", restored["actual"])
        print(run)
    except Exception as error:
        record("error", str(error))
        raise
    finally:
        ui.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("program", "drawing", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--vision-model")
    parser.add_argument("--blender-access", action="store_true", help="Grant the test actor scoped Blender access in the new disposable profile")
    parser.add_argument("--compare-runs", action="store_true", help="Repeat with a fresh chat in the same app, project and profile")
    parser.add_argument("--revoke-during-readback", action="store_true", help="Revoke the test actor's write grant during live Blender readback")
    parser.add_argument("--check-integrity", action="store_true", help="Replace the verified file and exercise recovery in the chat card")
    args = parser.parse_args()
    if args.revoke_during_readback and not args.blender_access:
        parser.error("--revoke-during-readback requires the isolated --blender-access profile")
    check(args.program.resolve(), args.drawing.resolve(), args.output.resolve(), args.vision_model, args.blender_access, args.compare_runs, args.revoke_during_readback, args.check_integrity)
