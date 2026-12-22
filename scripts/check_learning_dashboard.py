"""Check dashboard navigation and native window lifecycle in an isolated StreamXR profile."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from check_core_chat_package import WebView, wait


def check(program, profile):
    ui = WebView(str(program), profile)
    try:
        def click_button(label):
            return ui.js(
                "(()=>{const b=[...document.querySelectorAll('button')]"
                ".find(x=>x.textContent.trim()===" + json.dumps(label) + ");"
                "if(!b)return false;b.click();return true})()"
            )

        wait("core navigation", lambda: click_button("Ядро и обучение"))
        wait("learning dashboard", lambda: ui.js("!!document.querySelector('.ldash-today h3')"))
        wait("separate window button", lambda: click_button("Отдельное окно ↗"))
        wait("separate dashboard window", lambda: "learning-dashboard" in
             ui.native("plugin:window|get_all_windows"))
    except BaseException:
        ui.connection.__exit__(None, None, None)
        ui.app.terminate()
        ui.app.wait(timeout=15)
        raise
    ui.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("program", type=Path)
    args = parser.parse_args()
    with TemporaryDirectory(prefix="streamxr-dashboard-", ignore_cleanup_errors=True) as folder:
        check(args.program.resolve(strict=True), Path(folder))
    print("Dashboard opened through core navigation. Both windows closed successfully.")
