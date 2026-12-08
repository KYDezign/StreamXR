import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(os.environ.get("TEMP", HERE), "streamxr-blender-plugin.log")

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
    import bpy
    note("BLENDER " + bpy.app.version_string)
    import streamxr_blender as sb
    note("MODULE OK tools=" + str(len(getattr(sb, "TOOLS", {}))))
    note("TOKEN seen=" + str(bool(os.environ.get("STREAMXR_RELAY_TOKEN"))))
    sb.register()
    note("REGISTER OK")
    info = sb.t_session({})
    note("SESSION INFO " + str(info)[:200])
    reply = sb.post("/hello", {"editor": "blender", "version": "0.1.0",
                               "project": info.get("file", ""), "tools": sorted(sb.TOOLS)})
    note("HELLO REPLY " + str(reply)[:400])
    sb.STATE["session"] = reply["session"]
    if not bpy.app.timers.is_registered(sb.tick):
        bpy.app.timers.register(sb.tick, first_interval=0.5)
    note("TIMER OK session=" + str(reply["session"]))
except Exception:
    note("FAIL")
    note(traceback.format_exc())