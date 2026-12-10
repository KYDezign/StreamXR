"""Run a read-only project task through the installed MCP server and two same-name test projects."""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from check_core_chat_package import WebView, wait


def check(program, root, in_flight=False):
    ui = WebView(str(program), root)
    try:
        wait("sidebar", lambda: ui.js("!!document.querySelector('.ds-nav')"))
        bridge = root / "data/stream-core/mcp"
        bridge.mkdir(parents=True, exist_ok=True)
        projects = [{"id": key, "name": "Деталь", "path": (root / folder).as_posix()}
                    for key, folder in [(42, "one"), ("second", "two")]]
        for p in projects:
            Path(p["path"]).mkdir()
            ui.native("fs_root_add", path=p["path"], write=True)
            card = {"id":"B347", "title":"Контроль проекта " + str(p["id"]), "status":"todo", "deps":[]}
            ui.native("sx_project_write",projectRoot=p["path"],name="backlog.json",
                      content=json.dumps({"tasks":[card]},ensure_ascii=False),expectedContent=None)
        def setting(key, value):
            ui.js("localStorage.setItem(" + json.dumps(key) + "," + json.dumps(json.dumps(value)) + ")")
        setting("streamxr.projects", projects)
        setting("streamxr.selection", {"provider":"ollama","model":"qwen3.5:9b"})
        setting("streamxr.search", False)

        def select(key):
            setting("streamxr.currentProject", key)
            ui.call("Page.reload")
            def ready():
                file = bridge / "desktop.json"
                if not file.exists():
                    return False
                hb = json.loads(file.read_bytes())
                return hb.get("ready") and hb.get("interface", {}).get("projectId") == key
            wait("ready heartbeat for " + str(key), ready, 45)

        def submit(**args):
            req = {"jsonrpc":"2.0","id":1,"method":"tools/call",
                   "params":{"name":"sx_submit","arguments":{"request":"Покажи задачу B347",**args}}}
            proc = subprocess.run(["node",str(program.parent / "resources/mcp/streamxr_mcp_server.js")],
                                  env=dict(os.environ,STREAMXR_DATA_DIR=str(root / "data")),
                                  input=json.dumps(req) + "\n", encoding="utf8", capture_output=True, timeout=20, check=True)
            return json.loads(proc.stdout)

        select(42)
        ambiguous = submit(project="Деталь")
        assert "projectId" in json.dumps(ambiguous, ensure_ascii=False) and "несколько" in json.dumps(ambiguous, ensure_ascii=False)
        raw = submit(projectId="second")["result"]["content"][0]["text"]
        key = re.search(r"[0-9a-f]{32}", raw).group()
        inbox = bridge / "inbox" / (key + ".json")
        assert json.loads(inbox.read_bytes())["projectId"] == "second"
        first = json.loads((bridge / "desktop.json").read_bytes())["seen"]
        wait("next poll of first project", lambda: json.loads((bridge / "desktop.json").read_bytes())["seen"] > first + 1)
        assert inbox.exists() and not (bridge / "active" / inbox.name).exists()
        select("second")
        receipt_path = bridge / "results" / inbox.name
        receipt = wait("task receipt for second project", lambda: json.loads(receipt_path.read_bytes()) if receipt_path.exists() else None, 70)
        assert receipt["status"] == "answered" and "Контроль проекта second" in receipt["summary"], receipt
        assert receipt["projectId"] == "second"
        projects[1]["name"] = "Новое имя"
        setting("streamxr.projects", projects)
        select("second")
        wait("renamed project in its chat", lambda: ui.js("document.querySelector('.ds-chat-head strong')?.textContent === 'Новое имя'"))
        trace = ui.native("sx_execution_trace",project=projects[1]["name"],projectId="second",projectPath=projects[1]["path"])
        row = next(r for r in trace["runs"] if r["turn"] == receipt["turnId"])
        assert row["job"] == key and row["origin"]["channel"] == "mcp" and row["origin"]["reference"] == key
        chat = next(x for x in ui.native("sx_chat_sessions") if x["session"] == row["origin"]["session"])
        assert any(m["id"] == row["origin"]["message"] and m["role"] == "user" for m in chat["rows"])
        print(ui.native("app_version"), "same-name isolation, explicit target, project rename, journal origin and chat message verified")
        if in_flight:
            import uuid
            proof = "STREAM-" + uuid.uuid4().hex
            file = Path(projects[1]["path"]) / "readme.txt"
            file.write_text(proof, encoding="utf8")
            (Path(projects[0]["path"]) / file.name).write_text("OTHER-PROJECT", encoding="utf8")
            assert proof in ui.native("fs_call", tool="fs_read", arguments={"path":file.as_posix()})
            question = f"Прочитай локально без интернета файл «{file.as_posix()}» инструментом files.fs_read. Верни строку, записанную в файле."
            raw = submit(projectId="second", request=question)["result"]["content"][0]["text"]
            job = re.search(r"[0-9a-f]{32}", raw).group()
            def task_trace(project):
                return ui.native("sx_execution_trace",project=project["name"],projectId=str(project["id"]),projectPath=project["path"])["runs"]
            run = wait("started in source project", lambda: next((r for r in task_trace(projects[1]) if r.get("job")==job), None), 60)
            print("Active project, job and turn", run["projectId"], job, run["turn"], flush=True)
            receipt_path = bridge / "results" / (job + ".json")
            assert not receipt_path.exists(), "The job finished before the project switch"
            switched_at = ui.js('(()=>{const at=Date.now();[...document.querySelectorAll("nav.ds-nav button.item")].find(e=>e.textContent.trim()==="Деталь").click();return at})()')
            wait("other project open", lambda: ui.js("document.querySelector('.ds-chat-head strong')?.textContent === 'Деталь'"))
            assert not receipt_path.exists(), "The switch did not overlap execution"
            print("Other project visible while the receipt is pending", flush=True)
            receipt = wait("original project result", lambda: json.loads(receipt_path.read_bytes()) if receipt_path.exists() else None, 240)
            assert receipt["projectId"] == "second" and receipt["turnId"] == run["turn"] and receipt["status"] == "answered", receipt
            if proof not in receipt["summary"]:
                events = ui.native("journal_read", limit=500)
                print("Execution evidence", [(e.get("tool"), str(e.get("result",""))[:400]) for e in events
                      if e.get("taskId")==run["turn"] and e.get("type") in ("exec","work_call_finish")], flush=True)
            assert proof in receipt["summary"] and "OTHER-PROJECT" not in receipt["summary"], receipt
            events = ui.native("journal_read", limit=500)
            assert any(e.get("taskId")==run["turn"] and e.get("type")=="work_call_finish" and e.get("tool")=="fs_read"
                       and e.get("status")=="ok" and e.get("t",0)>=switched_at for e in events), "No confirmed read after switch"
            assert all(r["turn"] != run["turn"] for r in task_trace(projects[0]))
            sessions = ui.native("sx_chat_sessions")
            assert any(s["session"] == run["origin"]["session"] and any(m.get("role")=="assistant" and proof in m.get("content","") for m in s["rows"]) for s in sessions)
            assert not any(proof in str(s["rows"]) for s in sessions if s["session"] != run["origin"]["session"])
            print("In-flight switch verified", job, run["turn"], run["origin"]["session"], flush=True)
            for tool, target, reason in [
                ("fs_read", Path(projects[0]["path"]) / file.name, "вне папки исходного проекта"),
                ("fs_write", file, "В фоновом проекте"),
            ]:
                try:
                    ui.native("fs_call",tool=tool,arguments={"path":target.as_posix()},projectRoot=projects[1]["path"])
                except RuntimeError as error:
                    assert reason in str(error), error
                else:
                    raise AssertionError("Unexpected background access: " + tool)
            assert file.read_text(encoding="utf8") == proof
            missing = (Path(projects[0]["path"]) / "missing.txt").as_posix()
            raw = submit(projectId="42", request=f"Прочитай локально файл «{missing}» инструментом files.fs_read.")["result"]["content"][0]["text"]
            failed = bridge / "results" / (re.search(r"[0-9a-f]{32}", raw).group() + ".json")
            receipt = wait("missing file reported as blocked", lambda: json.loads(failed.read_bytes()) if failed.exists() else None, 90)
            assert receipt["status"] == "blocked" and "missing.txt" in receipt["summary"], receipt
            source_root = next(r["path"] for r in ui.native("fs_roots_get") if Path(r["path"]).samefile(file.parent))
            ui.native("fs_root_remove", path=source_root)
            try:
                ui.native("fs_call",tool="fs_read",arguments={"path":file.as_posix()},projectRoot=projects[1]["path"])
            except RuntimeError as error:
                assert "вне разрешённых папок" in str(error), error
            else:
                raise AssertionError("Background read survived removal of its file grant")
            print("Cross-project read, background write, missing-file verdict and revoked file grant verified", flush=True)
    finally:
        ui.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("--in-flight", action="store_true")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="streamxr-project-job-", ignore_cleanup_errors=True) as directory:
        check(args.program.resolve(strict=True), Path(directory), args.in_flight)
