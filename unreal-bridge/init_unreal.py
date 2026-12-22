import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(os.environ.get("TEMP", HERE), "streamxr-unreal-plugin.log")

def note(text):
    try:
        with open(LOG, "a", encoding="utf-8") as handle:
            handle.write(text + "\n")
    except Exception:
        pass

try:
    open(LOG, "w", encoding="utf-8").close()
except Exception:
    pass

note("START " + HERE)
try:
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import unreal
    note("UNREAL OK")
    import streamxr_unreal as su
    note("MODULE OK tools=" + str(len(getattr(su, "TOOLS", {}))))
    note("TOKEN seen=" + str(bool(os.environ.get("STREAMXR_RELAY_TOKEN"))))
    su.connect()
    unreal.EditorPythonScripting.set_keep_python_script_alive(True)
    note("CONNECT OK session=" + str(getattr(su, "STATE", {}).get("session")))
except Exception:
    note("FAIL")
    note(traceback.format_exc())
