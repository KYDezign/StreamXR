"""Проверка чертежа блока 80 × 40 × 20 мм в отдельном чате собранного Tauri-приложения."""
import argparse
import base64
import json
import tempfile
import time
from pathlib import Path

from check_core_chat_package import WebView, wait


def check(program, drawing, output, vision_model, blender_access=False, compare_runs=False):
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
    args = parser.parse_args()
    check(args.program.resolve(), args.drawing.resolve(), args.output.resolve(), args.vision_model, args.blender_access, args.compare_runs)
