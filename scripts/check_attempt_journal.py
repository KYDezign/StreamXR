"""Check native file reads and cold replay of controlled journal events in an isolated installation profile."""
from pathlib import Path
import argparse
from tempfile import TemporaryDirectory
from check_core_chat_package import WebView, wait

def launch(program, root, version):
    ui=WebView(str(program),root)
    try:
        wait('sidebar ready', lambda: ui.js("!!document.querySelector('.ds-nav')"))
        assert ui.native('app_version') == version
    except BaseException:
        ui.close()
        raise
    return ui

def check(program, version):
    with TemporaryDirectory(prefix='streamxr-step-',ignore_cleanup_errors=True) as directory:
        root=Path(directory)
        project=root/'project'
        project.mkdir()
        target=project/'expected.txt'
        old={'type':'exec','taskId':'turn','tool':'legacy','status':'ok'}
        scope={'project':'Sample','projectId':'p','planId':'approved','workTask':'B01','taskId':'turn'}
        ui=launch(program, root, version)
        try:
            ui.native('fs_root_add',path=str(project),write=False)
            def record(event):
                ui.native('journal_append',event=event)
            record(dict(scope,type='request',text='Read project file'))
            record(old)
            rejected=ui.native('ontology_check_plan',plan={'steps':[{'editor':'blender','tool':'ue_session'}]})
            assert not rejected['conforms']
            record(dict(scope,workTask='B02',type='preflight_reject',tool='ue_session',status='error'))
            for attempt in ('first','second'):
                if attempt=='second':
                    target.write_text('real retry evidence',encoding='utf8')
                record(dict(scope,type='work_call_start',callId=attempt,tool='fs_read',status='running'))
                try:
                    result=ui.native('fs_call',tool='fs_read',arguments={'path':str(target)})
                except RuntimeError as error:
                    assert attempt=='first', str(error)
                    status='error'
                else:
                    assert attempt=='second' and 'real retry evidence' in str(result),result
                    status='ok'
                record(dict(scope,type='work_call_finish',callId=attempt,tool='fs_read',status=status))
        finally:
            ui.close()
        ui=launch(program, root, version)
        try:
            steps=ui.native('sx_execution_trace',project='Sample',projectId='p')['runs'][0]['steps']
            assert [(s['type'],s['callId'],s['workTask'],s['status']) for s in steps]==[
                ('exec',None,None,'ok'),('preflight_reject',None,'B02','error'),
                ('work_call_finish','first','B01','error'),('work_call_finish','second','B01','ok')],steps
            assert [s['planId'] for s in steps]==[None,'approved','approved','approved']
            print(version, 'cold restart checks passed: legacy, rejection, failed and successful file reads',flush=True)
        finally:
            ui.close()


def check_preparation(program, version):
    import json
    from uuid import uuid4

    with TemporaryDirectory(prefix='prepared-chat-', dir=Path.cwd(), ignore_cleanup_errors=True) as directory:
        root = Path(directory)
        folder = root / "project"
        folder.mkdir()
        target = folder / "sample.txt"
        marker = "SX-" + uuid4().hex
        target.write_text(marker, encoding="utf8")
        project = {"id": "attempt-project", "name": "Проверка попыток", "path": folder.as_posix()}
        prompt = f'Прочитай файл "{target}" и сообщи точное содержимое.'
        step = {"id": "B01", "title": prompt, "note": "Проверка: верни строку из файла.", "status": "doing", "deps": [], "pri": "P1"}
        receipt = {"key": "acceptance-plan", "goal": prompt, "prompt": prompt, "detail": prompt, "tasks": [step], "ordered": True}
        backlog = {"tasks": [step], "approvedWork": [receipt], "execution": {"current": step["id"], "approvedKey": receipt["key"]}}
        ui = launch(program, root, version)
        try:
            ui.native("fs_root_add", path=str(folder), write=False)
            ui.native("sx_project_write", projectRoot=project["path"], name="backlog.json",
                      content=json.dumps(backlog, ensure_ascii=False), expectedContent=None)
            settings = {"streamxr.projects": [project], "streamxr.currentProject": project["id"],
                        "streamxr.selection": {"provider": "ollama", "model": "qwen3.5:9b"}, "streamxr.search": False}
            for key, value in settings.items():
                ui.js("localStorage.setItem(" + json.dumps(key) + "," + json.dumps(json.dumps(value)) + ")")
            ui.call("Page.reload")
            wait("configured project", lambda: ui.js("document.querySelector('.ds-chat-head strong')?.textContent==='Проверка попыток' && window.__sxMcpContext?.configured"))
            ui.send("Продолжи", "Отправить")

            def evidence():
                events = ui.native("journal_read", limit=250)
                finished = [e for e in events if e.get("type") == "work_call_finish" and e.get("status") == "ok"
                            and e.get("projectId") == project["id"] and e.get("planId") == receipt["key"] and e.get("workTask") == step["id"]]
                target_calls = {e.get("callId") for e in events if e.get("type") == "work_call_start"
                                and Path(e.get("target", {}).get("path", "")) == target}
                measured = next((e for e in finished if e.get("tool") == "fs_stat" and e["callId"] in target_calls), None)
                read = next((e for e in finished if e.get("tool") == "fs_read" and marker in str(e.get("result"))), None)
                if not (read and measured):
                    return None
                assert measured["taskId"] == read["taskId"] and measured["callId"] != read["callId"]
                calls = {measured["callId"], read["callId"]}
                started = {e.get("callId") for e in events if e.get("type") == "work_call_start"
                           and e.get("planId") == receipt["key"] and e.get("workTask") == step["id"]}
                assert calls <= started
                trace = ui.native("sx_execution_trace", project=project["name"], projectId=project["id"])
                rows = next(run["steps"] for run in trace["runs"] if run["turn"] == read["taskId"])
                assert calls <= {row["callId"] for row in rows if row["workTask"] == step["id"] and row["planId"] == receipt["key"]}
                return {"fs_stat": measured["callId"], "fs_read": read["callId"], "turn": read["taskId"]}

            print(wait("prepared stat and read with plan identity", evidence, 240), flush=True)
        finally:
            ui.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("version")
    parser.add_argument("--prepared-chat", action="store_true", help="Also exercise a continued plan step through the local model")
    args = parser.parse_args()
    check(args.program.resolve(strict=True), args.version)
    if args.prepared_chat:
        check_preparation(args.program.resolve(strict=True), args.version)
