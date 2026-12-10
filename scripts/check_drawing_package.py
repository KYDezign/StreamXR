"""Проверка чертежа блока 80 × 40 × 20 мм в отдельном чате собранного Tauri-приложения."""
import argparse
import base64
import json
import tempfile
import time
from pathlib import Path

from check_core_chat_package import WebView, wait


def check(program, drawing, output, vision_model):
    run = Path(tempfile.mkdtemp(prefix="drawing-", dir=output))
    project = run / "project"
    project.mkdir()
    started = time.monotonic()

    def record(step, value):
        event = {"seconds": round(time.monotonic() - started, 3), "step": step, "value": value}
        with (run / "result.jsonl").open("a", encoding="utf8") as log:
            print(json.dumps(event, ensure_ascii=False), file=log)
        print(step, value, flush=True)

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
        selector = ".composer input[type=file]"
        wait("attachment input", lambda: ui.js("!!document.querySelector(" + json.dumps(selector) + ")"))
        root = ui.call("DOM.getDocument")["root"]["nodeId"]
        node = ui.call("DOM.querySelector", nodeId=root, selector=selector)["nodeId"]
        ui.call("DOM.setFileInputFiles", files=[str(drawing)], nodeId=node)
        wait("attachment", lambda: ui.js("document.querySelector('.chat-files')?.innerText.includes(" + json.dumps(drawing.name) + ")"))
        record("attachment", drawing.name)
        ui.send("Создай в Blender прямоугольный блок по приложенному чертежу. Проверь размеры сохранённой детали.",
                ui.js("document.querySelector('button.send').getAttribute('aria-label')"))
        button = ".drawing-result button"
        record("submitted", True)
        ui.click(button)

        def wait_card(text):
            def state():
                error = ui.js("document.querySelector('.drawing-result [role=alert]')?.innerText")
                if error:
                    raise RuntimeError(error)
                return text in (ui.js("document.querySelector('.drawing-result')?.innerText") or "")
            wait(text, state, 180)

        wait_card("Подтвердить размеры")
        wait_card("80 × 40 × 20")
        record("read", [80, 40, 20])
        ui.click(button)
        wait_card("Открыть в Blender")
        ui.click(".drawing-result summary")
        record("receipt", ui.js("document.querySelector('.drawing-result').innerText"))
        (run / "card.png").write_bytes(base64.b64decode(ui.call("Page.captureScreenshot", format="png")["data"]))
        scenes = list(project.glob("Block-*.blend"))
        if len(scenes) != 1:
            raise RuntimeError("Ожидалась одна сохранённая сцена")
        record("file", str(scenes[0]))
        ticket = scenes[0].stem.removeprefix("Block-")
        modified = scenes[0].stat().st_mtime_ns
        repeat = ui.native("drawing_build", project=str(project), ticket=ticket, mm=[80, 40, 20])
        if scenes[0].stat().st_mtime_ns != modified or len(list(project.glob("*.blend"))) != 1:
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
    args = parser.parse_args()
    check(args.program.resolve(), args.drawing.resolve(), args.output.resolve(), args.vision_model)
