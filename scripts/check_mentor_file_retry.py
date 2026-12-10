"""Exercise a real sharing violation and an approved-step retry with a local MCP test responder."""
import argparse
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import time
from uuid import uuid4

from check_core_chat_package import WebView, wait


def hold_file(path):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                   wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    kernel.CreateFileW.restype = wintypes.HANDLE
    handle = kernel.CreateFileW(str(path), 0x80000000, 0, None, 3, 128, None)
    if handle == ctypes.c_void_p(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    return lambda: kernel.CloseHandle(handle)


def check(program, root):
    folder = root / "project"
    folder.mkdir()
    marker = "SX-" + uuid4().hex
    sample = folder / "sample.txt"
    sample.write_text(marker, encoding="utf8")
    prompt = f"Прочитай файл «{sample.as_posix()}» через files.fs_read и верни контрольную строку."
    item = dict(id="B01", title=prompt, note="Сохранить прочитанную контрольную строку в подтверждении шага.",
                status="doing", deps=[], pri="P1")
    plan = dict(key="approved-read", prompt=prompt, goal=prompt, detail=prompt, ordered=True, tasks=[item])
    project = dict(id="practice", name="Проверка чтения", path=folder.as_posix())
    ui = WebView(str(program), root)
    release = hold_file(sample)
    def mcp(name, args):
        msg = {"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":name,"arguments":args}}
        proc = subprocess.run(["node",str(program.parent/"resources/mcp/streamxr_mcp_server.js")],
                              input=json.dumps(msg)+"\n",capture_output=True,text=True,encoding="utf8",check=True,
                              timeout=40,env=dict(os.environ,STREAMXR_DATA_DIR=str(root/"data")))
        return json.loads(proc.stdout)["result"]["content"][0]["text"]
    def action(name, args):
        job = re.search(r"[0-9a-f]{32}", mcp("sx_action", {"action":name,"arguments":args})).group()
        receipt = json.loads(mcp("sx_result", {"id":job,"wait_seconds":20}))
        assert receipt["status"] == "answered", receipt
        return receipt["data"]
    def cascade():
        return ui.js("JSON.parse(localStorage.getItem('streamxr.mentor')).cascade")
    try:
        wait("navigation", lambda: ui.js("!!document.querySelector('.ds-nav')"))
        ui.native("fs_root_add", path=str(folder),write=False)
        ui.native("sx_project_write", projectRoot=str(folder),name="backlog.json",expectedContent=None,
                  content=json.dumps(dict(tasks=[item],approvedWork=[plan],execution=dict(current="B01",approvedKey=plan["key"]))))
        settings = {"streamxr.projects":[project], "streamxr.currentProject":project["id"],"streamxr.search":False,
                    "streamxr.mentor":{"mode":"auto"}, "streamxr.selection":{"provider":"ollama","model":"qwen3.5:9b"}}
        for key,value in settings.items():
            ui.js("localStorage.setItem("+json.dumps(key)+","+json.dumps(json.dumps(value))+")")
        ui.call("Page.reload")
        wait("configured project",lambda:ui.js("window.__sxMcpContext?.configured && window.__sxMcpContext.projectId==='practice'"))
        start = time.monotonic()
        ui.send("Продолжи","Отправить")
        chain = wait("mentor request after file sharing violation",cascade,45)
        assert chain["stepId"] == "B01" and chain["planId"] == plan["key"] and chain["reason"] == "file_busy", chain
        events = ui.native("journal_read",limit=250)
        failed = [e for e in events if e.get("taskId")==chain["id"] and e.get("type")=="work_call_finish"
                  and e.get("tool")=="fs_read"]
        assert len(failed)==2 and all(e["status"]=="error" for e in failed)
        assert all("Проверь путь" not in str(e.get("result")) for e in failed)
        print("original",chain["id"],chain["stepId"],"two failed reads",round(time.monotonic()-start,1),"s",flush=True)
        wait("MCP recipient",lambda:any(a["target"]=="Qwen" and a["status"]=="waiting" for a in cascade()["attempts"]),30)
        ticket = action("mentor_request",{"client":"Qwen"})
        assert ticket and str(folder) not in ticket["question"] and folder.as_posix() not in ticket["question"]
        release()
        release = None
        reply = ("Тестовый процесс уже закрыл дескриптор, который запрещал совместное чтение. "
                 "В согласованном шаге B01 уже указан точный путь. Проверь этот же путь через files.fs_stat "
                 "и повтори files.fs_read с теми же правами. Для независимой проверки прочитай файл ещё раз "
                 "и сравни строки двух чтений. Сохрани совпавшую строку в квитанции B01. Если ошибка 32 повторится, оставь шаг открытым.")
        action("mentor_reply",dict(client="Qwen",model="local-test-responder",id=ticket["id"],reply=reply))
        print("local test response",ticket["id"],round(time.monotonic()-start,1),"s",flush=True)
        last = None
        def outcome():
            nonlocal last
            result = cascade()
            answer = next(a for a in result["attempts"] if a["id"] == ticket["id"])
            if answer["status"] == "not_useful":
                raise AssertionError(("Local reviewer rejected this trial", answer.get("review")))
            events = ui.native("journal_read",limit=200)
            recent = next((e for e in reversed(events) if e.get("type") in ("checkpoint","work_call_finish")), {})
            state = (result["status"],recent.get("taskId"),recent.get("tool"),recent.get("status"))
            if state != last:
                print("progress",state,flush=True)
                last = state
            return result if result["status"] in ("verified","interrupted","unresolved") else None
        final = wait("local executor verdict",outcome,300)
        assert final["status"] == "verified", final
        saved = json.loads(ui.native("sx_project_read",projectRoot=str(folder),name="backlog.json"))["tasks"][0]
        row = wait("persisted mentor decision",lambda:next((r for r in ui.native("sx_decisions",limit=100)
                   if r.get("attemptId")==ticket["id"] and r.get("verified")), None))
        verification = saved["verification"]
        assert row["turnId"] == chain["id"] and row["stepId"] == saved["id"] == "B01"
        assert row["evidenceTurnId"] == verification["turn"] != chain["id"] and verification["key"] == plan["key"]
        assert row["model"] == "local-test-responder" and row["executorModel"] == "qwen3.5:9b"
        assert saved["status"] == "done" and marker in saved["evidence"] == verification["evidence"]
        print(ui.native("app_version"),"verified",row["evidenceTurnId"],round(time.monotonic()-start,1),"s",flush=True)
    except Exception:
        for event in ui.native("journal_read",limit=150):
            if event.get("type") == "checkpoint":
                print("checkpoint",event.get("taskId"),event.get("status"),event.get("summary","")[:650],flush=True)
        raise
    finally:
        if release:
            release()
        ui.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program",type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="streamxr-file-retry-",ignore_cleanup_errors=True) as temp:
        check(args.program.resolve(strict=True), Path(temp))
