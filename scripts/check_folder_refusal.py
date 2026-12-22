"""Check that an operator's file refusal ends the read and a new request can receive a fresh decision."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4

from check_core_chat_package import WebView, wait


def check(program, root):
    project = root / "project"
    source = root / "source"
    project.mkdir()
    source.mkdir()
    file = source / "evidence.txt"
    marker = uuid4().hex
    file.write_text(marker, encoding="utf8")
    ui = WebView(str(program), root)
    try:
        wait("navigation", lambda: ui.js("!!document.querySelector('.ds-nav')"))
        ui.native("fs_root_add", path=str(project),write=False)
        settings = {"streamxr.projects":[{"id":"refusal","name":"Проверка доступа","path":project.as_posix()}],
                    "streamxr.currentProject":"refusal","streamxr.search":False,
                    "streamxr.selection":{"provider":"ollama","model":"qwen3.5:9b"}}
        for key, value in settings.items():
            ui.js("localStorage.setItem("+json.dumps(key)+","+json.dumps(json.dumps(value))+")")
        ui.call("Page.reload")
        wait("configured chat",lambda:ui.js("window.__sxMcpContext?.projectId==='refusal' && window.__sxMcpContext.configured"))
        def reply(label):
            selector = '[...document.querySelectorAll(".ask-card button")].find(b=>!b.disabled && b.textContent.trim()==='+json.dumps(label)+')'
            wait("folder question",lambda:ui.js("Boolean("+selector+")"),60)
            ui.js(selector+".click()")
        def checkpoint(status):
            events = ui.native("journal_read",limit=300)
            return next((e for e in reversed(events) if e.get("type")=="checkpoint" and e.get("status")==status),None)

        question = f'Прочитай файл «{file.as_posix()}» и верни контрольную строку.'
        ui.send(question,"Отправить")
        reply("Отказать")
        stopped = wait("blocked after a single refusal",lambda:checkpoint("blocked"),30)
        events = [e for e in ui.native("journal_read",limit=300) if e.get("taskId")==stopped["taskId"]]
        assert sum(e.get("type")=="checkpoint" and e.get("status")=="waiting" for e in events)==1
        assert "отказал" in stopped["summary"] and not any(e.get("tool")=="fs_read" for e in events)
        assert not any(Path(r["path"]).samefile(source) for r in ui.native("fs_roots_get"))
        wait("ready for a new request", lambda: ui.js("""!!document.querySelector('button.send[aria-label="Отправить"]')"""))
        ui.send(question+" Используй files.fs_read.","Отправить")
        reply("Только читать")
        done = wait("new request answered",lambda:checkpoint("answered"),240)
        assert done["taskId"] != stopped["taskId"] and marker in done["summary"], done
        grant = next(r for r in ui.native("fs_roots_get") if Path(r["path"]).samefile(source))
        assert grant["write"] is False
        print(ui.native("app_version"),"refusal",stopped["taskId"],"separate accepted read",done["taskId"],flush=True)
    finally:
        ui.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program",type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="streamxr-refusal-",ignore_cleanup_errors=True) as folder:
        check(args.program.resolve(strict=True), Path(folder))
