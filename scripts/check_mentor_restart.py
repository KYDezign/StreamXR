"""Restart the installed desktop with a saved mentor reply and no active executor."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from check_core_chat_package import WebView, wait


def check(program, profile):
    reply = "Проверь число шагов в учебном плане."
    source = {"origin": {"channel": "chat", "session": "s", "message": "message"},
              "projectId": "practice", "policyRevision": "issued"}
    attempt = {"id": "attempt", "target": "Codex", "status": "candidate", "reply": reply}
    chain = {"id": "original", "status": "candidate", "source": source, "model": "local",
             "reason": "tool_format", "attempts": [attempt]}
    ui = WebView(str(program), profile)
    try:
        wait("main window", lambda: ui.js("!!document.querySelector('.ds-nav')"))
        # Seed the old profile when closing, before the next app starts.
        encoded = json.dumps(json.dumps({"mode": "auto", "cascade": chain}))
        ui.js("""document.querySelector('button[aria-label="Закрыть окно"]').addEventListener(
              'click', () => localStorage.setItem('streamxr.mentor',"""
              + encoded + "), {capture:true,once:true}); true")
    finally:
        ui.close()

    for launch in range(2):
        ui = WebView(str(program), profile)
        try:
            wait("main window", lambda: ui.js("!!document.querySelector('.ds-nav')"))
            state = wait("saved reply marked interrupted", lambda: ui.js(
                "(()=>{const c=JSON.parse(localStorage.getItem('streamxr.mentor'))?.cascade;"
                "return c?.status==='interrupted' && c;})()"))
            assert state["attempts"][-1]["reply"] == reply
            def decision():
                rows = [row for row in ui.native("sx_decisions", limit=100)
                        if row.get("kind") == "mentor_trial" and row.get("turnId") == chain["id"]]
                if rows:
                    assert len(rows) == 1
                    return rows[0]
            row = wait("single persisted interruption", decision)
            assert row["attemptId"] == attempt["id"] and row["origin"] == source["origin"]
            assert row["status"] == "interrupted" and "verified" not in row and not row.get("evidenceTurnId")
            print(ui.native("app_version"), "restart", launch + 1, row["status"], row["attemptId"], flush=True)
        finally:
            ui.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="streamxr-mentor-restart-", ignore_cleanup_errors=True) as directory:
        check(args.program.resolve(strict=True), Path(directory))
