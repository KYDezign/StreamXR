import os
import sys
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(os.environ.get("TEMP", HERE), "streamxr-blender-plugin.log")


def note(text):
    try:
        with open(LOG, "a", encoding="utf-8") as handle:
            handle.write(str(text) + "\n")
    except Exception:
        pass


note("INIT START " + HERE)
try:
    import bpy
    import addon_utils
    names = [m.__name__ for m in addon_utils.modules() if "streamxr" in m.__name__]
    note("ADDONS " + str(names))
    if "streamxr_bridge" not in bpy.context.preferences.addons:
        bpy.ops.preferences.addon_enable(module="streamxr_bridge")
        note("ADDON ENABLED")
    try:
        bpy.context.preferences.view.show_splash = False
    except Exception as exc:
        note("SPLASH SET FAIL " + str(exc)[:120])
    mod = sys.modules.get("streamxr_bridge")
    if mod is not None:
        note("ADDON SESSION " + str(getattr(mod, "STATE", {}).get("session")))
        if not getattr(mod, "STATE", {}).get("session"):
            if not bpy.app.timers.is_registered(mod._autoconnect):
                bpy.app.timers.register(mod._autoconnect, first_interval=0.5)
            note("AUTOCONNECT ENSURED")
    note("INIT DONE — сессию ведёт только аддон")
except SystemExit:
    pass
except Exception:
    note("INIT FAIL")
    note(traceback.format_exc())