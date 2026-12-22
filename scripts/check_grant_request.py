"""D1-UX: отказ шлюза по праву → заявка владельцу → подтверждение в окне → повтор шага.

Изолированный ЗАВОДСКОЙ профиль (без выдачи прав на старте). Демонстрация выдачи идёт
только в этом одноразовом профиле после ручного подтверждения в системном окне Windows;
рабочий профиль не затрагивается. Снимки отказа и после выдачи — в каталоге прогона.
"""
import argparse
import base64
import json
import tempfile
import time
from pathlib import Path

from check_core_chat_package import WebView, wait


def check(program, drawing, output, vision_model):
    run = Path(tempfile.mkdtemp(prefix="grant-", dir=output))
    project = run / "project"
    project.mkdir()
    started = time.monotonic()

    def record(step, value):
        event = {"seconds": round(time.monotonic() - started, 3), "step": step, "value": value}
        with (run / "result.jsonl").open("a", encoding="utf8") as log:
            print(json.dumps(event, ensure_ascii=False), file=log)
        print(step, value, flush=True)

    def shot(name):
        (run / name).write_bytes(base64.b64decode(ui.call("Page.captureScreenshot", format="png")["data"]))

    def click_text(text):
        expr = ("(()=>{const b=[...document.querySelectorAll('.drawing-result button')]"
                ".find(x=>x.textContent.trim()===" + json.dumps(text) + ");"
                "if(!b||b.disabled)return false;b.click();return true})()")
        wait("button " + text, lambda: ui.js(expr))

    def card_has(text):
        return ui.js("(document.querySelector('.drawing-result')?.innerText||'').includes(" + json.dumps(text) + ")")

    def caps():
        path = run / "data/stream-core/core/capabilities.json"
        if not path.exists():
            return {"grants": []}
        data = json.loads(path.read_text(encoding="utf8"))
        return next(a for a in data["actors"] if a["id"] == "app-agent")

    def owner_result():
        path = run / "data/stream-core/core/gate-audit.jsonl"
        if not path.is_file():
            return None
        rows = [json.loads(line) for line in path.read_bytes().split(b"\n")[:-1] if line.strip()]
        events = [row for row in rows if row.get("capability") == "editor-access"
                  and row.get("source") == "window" and row.get("recipient") == "app-agent"]
        if not events or events[-1]["event"] != "result":
            return None
        result = events[-1]
        if result["allowed"] is not True:
            raise RuntimeError(result["reason"] or "Владелец не подтвердил выдачу прав")
        related = [row["event"] for row in events if row["requestId"] == result["requestId"]]
        if related != ["request", "approved", "result"]:
            raise AssertionError(related)
        return result

    ui = WebView(str(program), run)
    try:
        wait("native bridge", lambda: ui.js("!!window.__TAURI_INTERNALS__?.invoke"))
        record("version", ui.native("app_version"))
        ui.native("fs_root_add", path=str(project), write=True)
        settings = {
            "streamxr.projects": [{"id": "grant", "name": "Заявка права", "path": str(project)}],
            "streamxr.currentProject": "grant",
            "streamxr.search": False,
            "streamxr.autoUpdate": False,
        }
        if vision_model:
            settings["streamxr.routing"] = {"vision": vision_model}
        for key, value in settings.items():
            ui.js("localStorage.setItem(" + json.dumps(key) + "," + json.dumps(json.dumps(value)) + ")")
        ui.call("Page.reload")

        if "blender.read" in caps()["grants"]:
            raise AssertionError("Профиль уже содержит права редактора")
        record("factory_blender_read_granted", False)

        selector = ".composer input[type=file]"
        wait("attachment input", lambda: ui.js("!!document.querySelector(" + json.dumps(selector) + ")"))
        root = ui.call("DOM.getDocument")["root"]["nodeId"]
        node = ui.call("DOM.querySelector", nodeId=root, selector=selector)["nodeId"]
        ui.call("DOM.setFileInputFiles", files=[str(drawing)], nodeId=node)
        wait("attachment", lambda: ui.js("document.querySelector('.chat-files')?.innerText.includes(" + json.dumps(drawing.name) + ")"))
        ui.send("Создай в Blender прямоугольный блок по приложенному чертежу. Проверь размеры сохранённой детали.",
                ui.js("document.querySelector('button.send').getAttribute('aria-label')"))
        click_text("Прочитать размеры блока")
        wait("read card", lambda: card_has("Подтвердить размеры"), 180)
        wait("dimensions", lambda: card_has("80 × 40 × 20"), 60)
        record("read", [80, 40, 20])

        click_text("Подтвердить размеры и построить")
        wait("gate refusal", lambda: ui.js("document.querySelector('.drawing-result [role=alert]')?.innerText.includes('Ядро не разрешило')"), 120)
        wait("request button", lambda: card_has("Запросить право"), 30)
        record("refusal", ui.js("document.querySelector('.drawing-result [role=alert]').innerText"))
        record("grant_panel", ui.js("document.querySelector('.drawing-grant').innerText"))
        shot("refusal.png")

        click_text("Запросить право")
        record("owner_confirmation", "Ответьте на запрос прав в системном окне изолированного профиля.")
        record("owner_result", wait("native owner confirmation", owner_result, 180))
        if "blender.read" not in caps()["grants"]:
            raise AssertionError("В реестре отсутствует подтверждённое право")
        wait("step passed", lambda: card_has("Открыть в Blender"), 180)
        record("step_passed_after_owner_grant", True)
        record("isolated_blender_read_granted", "blender.read" in caps()["grants"])
        shot("after-grant.png")
        print(run)
    except Exception as error:
        record("error", str(error))
        try:
            shot("failure.png")
        except Exception as capture_error:
            record("screenshot_error", str(capture_error))
        raise
    finally:
        ui.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("program", "drawing", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--vision-model")
    args = parser.parse_args()
    check(args.program.resolve(), args.drawing.resolve(), args.output.resolve(), args.vision_model)
