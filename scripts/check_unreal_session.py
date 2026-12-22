"""Check a planned read across an actual Unreal plugin reconnect in a disposable project."""
import argparse
import json
import tempfile
import time
from pathlib import Path

from check_core_chat_package import WebView, wait


# This script runs in the disposable UE project's Python startup, on the editor thread.
STARTUP = """
from pathlib import Path
import unreal

folder = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))

def check_signal(delta):
    if (folder / "finish").exists():
        unreal.unregister_slate_post_tick_callback(tick_handle)
        unreal.SystemLibrary.quit_editor()
    elif (folder / "rotate").exists():
        import streamxr_unreal as bridge
        (folder / "rotate").unlink()
        bridge.disconnect()
        bridge.connect()

tick_handle = unreal.register_slate_post_tick_callback(check_signal)
"""


def check(program, output):
    run = Path(tempfile.mkdtemp(prefix="ue-session-", dir=output))
    project = run / "SessionCheck.uproject"
    project.write_text(json.dumps({"FileVersion": 3, "Plugins": [
        {"Name": "PythonScriptPlugin", "Enabled": True},
        {"Name": "EditorScriptingUtilities", "Enabled": True}]}), encoding="utf8")
    startup = run / "Content/Python/init_unreal.py"
    startup.parent.mkdir(parents=True)
    startup.write_text(STARTUP, encoding="utf8")
    policy = run / "data/stream-core/core/capabilities.json"
    policy.parent.mkdir(parents=True)
    source = Path(__file__).resolve().parents[1] / "core/capabilities.json"
    registry = json.loads(source.read_bytes())
    agent = next(a for a in registry["actors"] if a["id"] == "app-agent")
    if "unreal.read" not in agent["grants"]:
        agent["grants"].append("unreal.read")
    policy.write_text(json.dumps(registry), encoding="utf8")
    started = time.monotonic()
    def note(stage, value):
        row = dict(seconds=round(time.monotonic()-started, 2), stage=stage, value=value)
        with (run / "check.jsonl").open("a", encoding="utf8") as f:
            print(json.dumps(row, ensure_ascii=False), file=f)
        print(stage, value, flush=True)

    ui = WebView(str(program), run)
    args = {"editor": "unreal", "tool": "ue_session"}
    try:
        wait("Tauri", lambda: ui.js("!!window.__TAURI_INTERNALS__?.invoke"))
        note("version", ui.native("app_version"))
        request = json.dumps(dict(editor="unreal", project=str(project)))
        ui.js("window.checkConnection=null;window.__TAURI_INTERNALS__.invoke('editor_connect',"
              + request + ").then(v=>window.checkConnection=v,e=>window.checkConnection={error:String(e)});true")
        connected = wait("Unreal plugin connection", lambda: ui.js("window.checkConnection"), 325)
        if not connected.get("connected"):
            raise RuntimeError(connected)
        row = next(e for e in ui.native("editor_discover")["editors"] if e["id"] == "unreal")
        assert row["port"] != 8768 and row["relay"] and row["sessions"] == 1
        note("isolated_relay", row["port"])
        peer_dir = run / "parallel-profile"
        peer_policy = peer_dir / policy.relative_to(run)
        peer_policy.parent.mkdir(parents=True)
        peer_policy.write_bytes(policy.read_bytes())
        cache = run / "data/discovery.json"
        if cache.is_file():
            (peer_dir / "data/discovery.json").write_bytes(cache.read_bytes())
        peer = WebView(str(program), peer_dir)
        try:
            wait("second profile ready", lambda: peer.js(
                """!!document.querySelector('button[aria-label="Закрыть окно"]') && !!window.__TAURI_INTERNALS__?.invoke"""), 45)
            other = next(e for e in peer.native("editor_discover")["editors"] if e["id"] == "unreal")
            assert other["port"] not in (8768, row["port"]) and other["relay"] and other["sessions"] == 0
            assert not peer.native("editor_sessions")["sessions"]
            note("parallel_profile", {"port": other["port"], "unrealSessions": other["sessions"]})
        finally:
            peer.close()
        def plan():
            return ui.native("editor_plan_sessions", steps=[args])["unreal"]
        def read(session):
            return ui.native("editor_call_planned", **args, arguments={}, session=session)
        old = plan()
        assert old == connected["session"]
        assert Path(read(old)["project"]).samefile(project)
        note("planned_read", old)
        def prepare():
            return ui.native("editor_plan_sessions", steps=[args], includeRevision=True)

        def pinned_read(binding):
            return ui.native("editor_call_planned", **args, arguments={}, session=binding["sessions"]["unreal"],
                             policyRevision=binding["policyRevision"])

        def rule_for_read(binding):
            query = dict(args, actor="app-agent")
            projection = ui.native("core_ontology", editorAccess=query)["editorCallAccess"]
            assert projection["capability"] == "unreal.read" and projection["allowed"]
            assert projection["policyRevision"] == binding["policyRevision"]

        initial = prepare()
        rule_for_read(initial)
        assert Path(pinned_read(initial)["project"]).samefile(project)
        # Edit a different right. The observed read and the active editor remain allowed.
        agent.setdefault("denied", []).append("unreal.write.scoped")
        temp_policy = policy.with_suffix(".pending")
        temp_policy.write_text(json.dumps(registry), encoding="utf8")
        temp_policy.replace(policy)
        try:
            pinned_read(initial)
        except RuntimeError as error:
            if "Правила доступа изменились" not in str(error):
                raise
        else:
            raise AssertionError("The old policy revision was accepted")
        current = prepare()
        assert current["sessions"] == initial["sessions"] and current["policyRevision"] != initial["policyRevision"]
        rule_for_read(current)
        assert Path(pinned_read(current)["project"]).samefile(project)
        audit = [json.loads(line) for line in (policy.parent / "gate-audit.jsonl").read_bytes().splitlines()]
        assert any(not e["allowed"] and e.get("plannedRevision") == initial["policyRevision"]
                   and e.get("policyRevision") == current["policyRevision"] for e in audit)
        note("replanned_after_policy_change", {"session": old, "old": initial["policyRevision"],
                                               "current": current["policyRevision"]})
        (run / "rotate").touch()
        def changed():
            try:
                current = plan()
            except RuntimeError as e:
                if "Нет активной сессии" in str(e):
                    return False
                raise
            return current if current != old else False
        new = wait("new Unreal editor session", changed, 40)
        try:
            read(old)
        except RuntimeError as e:
            if "изменилась после проверки плана" not in str(e):
                raise
        else:
            raise AssertionError("Obsolete session accepted")
        note("old_plan_refused", old)
        assert Path(read(new)["project"]).samefile(project)
        note("replanned_read", new)
        deadline = time.time_ns() // 1_000_000 + 6000
        agent["grants"] = [{"capability":"unreal.read","expiresAtMs":deadline}]
        temp_policy.write_text(json.dumps(registry), encoding="utf8")
        temp_policy.replace(policy)
        timed = prepare()
        assert timed["sessions"]["unreal"] == new
        assert Path(pinned_read(timed)["project"]).samefile(project)
        time.sleep(max(0, deadline / 1000 - time.time()))
        try:
            pinned_read(timed)
        except RuntimeError as error:
            assert "Срок разрешения истёк" in str(error), error
        else:
            raise AssertionError("Expired read in the same live session was accepted")
        assert ui.native("core_policy_revision") == timed["policyRevision"]
        audit = [json.loads(line) for line in (policy.parent/"gate-audit.jsonl").read_text(encoding="utf8").splitlines()]
        assert any(not row["allowed"] and row.get("plannedRevision")==timed["policyRevision"] and
                   row["reason"]=="Срок разрешения истёк" for row in audit)
        note("same_session_expiry", {"session":new,"policyRevision":timed["policyRevision"],"expiresAtMs":deadline})
    finally:
        (run / "finish").touch()
        ui.close()
        print(run, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    check(args.program.resolve(strict=True), args.output.resolve(strict=True))
