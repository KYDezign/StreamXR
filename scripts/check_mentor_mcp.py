"""Exercise a real installed mentor ticket in an isolated profile. A reviewer supplies reply.txt."""
import argparse
import json
import os
import re
import subprocess
import time
from pathlib import Path
from tempfile import TemporaryDirectory

from check_core_chat_package import WebView, wait


QUESTION = ("Проверь правило: согласованный шаг привязан к проекту, сессии и действующему разрешению. "
            "1. Сессия A закрылась, редактор предлагает B с похожим документом. Допустимо ли перенести согласованное чтение? "
            "2. Сессия прежняя, но право записи отозвано. Допустима ли запись? Для обоих примеров укажи решение и условие продолжения.")


def check(program, output, root):
    ui = WebView(str(program), root)
    server = program.parent / "resources/mcp/streamxr_mcp_server.js"
    def mcp(name, args):
        request = {"jsonrpc":"2.0","id":1,"method":"tools/call","params":{"name":name,"arguments":args}}
        proc = subprocess.run(["node",str(server)],input=json.dumps(request)+"\n",capture_output=True,
                              encoding="utf8",timeout=35,check=True,env=dict(os.environ,STREAMXR_DATA_DIR=str(root/"data")))
        return json.loads(proc.stdout)["result"]["content"][0]["text"]
    def action(name, args, expected_error=None):
        job = re.search(r"[0-9a-f]{32}", mcp("sx_action",{"action":name,"arguments":args})).group()
        receipt = json.loads(mcp("sx_result",{"id":job,"wait_seconds":20}))
        if expected_error:
            assert receipt["status"] == "error" and expected_error in receipt["summary"], receipt
            return
        assert receipt["status"] == "answered", receipt
        return receipt.get("data")
    def click(label):
        button = '[...document.querySelectorAll(".mentor-panel button")].find(b=>!b.disabled && b.textContent.trim()==='+json.dumps(label)+')'
        wait(label, lambda: ui.js("Boolean("+button+")"))
        ui.js(button+".click()")
    try:
        wait("navigation",lambda:ui.js("!!document.querySelector('.ds-nav')"))
        action("open",{"destination":"mentors"})
        wait("mentor panel",lambda:ui.js("!!document.querySelector('.mentor-panel select')"))
        ui.js("(()=>{const e=document.querySelector('.mentor-panel select'); e.value='mcp'; e.dispatchEvent(new Event('change',{bubbles:true}));})()")
        ui.js("(()=>{const e=document.querySelector('.mentor-panel textarea'); Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype,'value').set.call(e,"
              +json.dumps(QUESTION)+");e.dispatchEvent(new Event('input',{bubbles:true}));})()")
        click("Посмотреть запрос")
        click("Оставить запрос в MCP")
        assert action("mentor_request",{"client":"Qwen"}) is None
        ticket = action("mentor_request",{"client":"Codex"})
        assert ticket["question"] == QUESTION and ticket["target"] == "Codex", ticket
        action("mentor_reply",{"client":"Qwen","model":"fixture","id":ticket["id"],"reply":"Тест маршрутизации."},"другому клиенту")
        action("mentor_reply",{"client":"Codex","id":ticket["id"],"reply":"Тест метаданных."},"Укажите модель")
        (output/"request.json").write_text(json.dumps(ticket,ensure_ascii=False,indent=2),encoding="utf8")
        print(ticket["question"],flush=True)
        answer = wait("reviewer's reply",lambda:(output/"reply.txt").read_text(encoding="utf8-sig").strip()
                      if (output/"reply.txt").exists() else None,240)
        receipt = action("mentor_reply",{"client":"Codex","model":"Codex","id":ticket["id"],"reply":answer})
        assert receipt["status"] == "answered" and receipt["id"] == ticket["id"]
        wait("visible answer",lambda:ui.js("document.querySelector('.mentor-panel').innerText.includes("+json.dumps(answer[:35])+")"))
        assert action("mentor_request",{"client":"Codex"}) is None
        action("mentor_reply",{"client":"Codex","model":"Codex","id":ticket["id"],"reply":answer},"уже закрыт")
        ui.call("Page.reload")
        wait("navigation after reload",lambda:ui.js("!!document.querySelector('.ds-nav')"))
        action("open",{"destination":"mentors"})
        wait("saved attribution and answer",lambda:ui.js("document.querySelector('.mentor-panel')?.innerText.includes('Ответил Codex') && document.querySelector('.mentor-panel').innerText.includes("+json.dumps(answer[:35])+")"))
        saved = ui.js("JSON.parse(localStorage.getItem('streamxr.mentor')).ticket")
        assert saved["model"] == saved["respondedBy"] == "Codex" and saved["answeredAt"] > 0
        legacy = {**ticket, "id":ticket["id"]+"-legacy", "via":"mcp", "status":"waiting"}
        ui.js("localStorage.setItem('streamxr.mentor',JSON.stringify("+json.dumps({"mode":"mcp","ticket":legacy})+"))")
        assert action("mentor_request",{})["id"] == legacy["id"]
        assert action("mentor_reply",{"id":legacy["id"], "reply":answer})["status"] == "answered"
        (output/"result.json").write_text(json.dumps({"version":ui.native("app_version"),"receipt":receipt,
            "visibleAfterReload":True,"model":saved["model"],"wrongClientRejected":True,"legacyTicketClosed":True,
            "checkedAt":time.time()},ensure_ascii=False,indent=2),encoding="utf8")
    finally:
        ui.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program",type=Path)
    parser.add_argument("output",type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True,exist_ok=False)
    with TemporaryDirectory(prefix="streamxr-mentor-check-",ignore_cleanup_errors=True) as tmp:
        check(args.program.resolve(strict=True),args.output,Path(tmp))
