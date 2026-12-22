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
    import importlib.util
    # Use the bridge bundled with this release only for the current Blender process.
    mod = sys.modules.get("streamxr_bridge")
    if mod is None or "blender_save_copy" not in getattr(mod, "TOOLS", {}) or "streamxr_bridge" not in bpy.context.preferences.addons:
        bundled = os.path.join(HERE, "streamxr_blender.py")
        spec = importlib.util.spec_from_file_location("streamxr_session_bridge", bundled)
        current = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(current)
        enabled = "streamxr_bridge" in bpy.context.preferences.addons
        if enabled:
            addon_utils.disable("streamxr_bridge", default_set=False)
        try:
            sys.modules[spec.name] = current
            current.register()
            mod = current
        except Exception:
            sys.modules.pop(spec.name, None)
            if enabled:
                addon_utils.enable("streamxr_bridge", default_set=False)
            raise
        note("BUNDLED " + str(mod.bl_info.get("version")))
    try:
        bpy.context.preferences.view.show_splash = False
    except Exception as exc:
        note("SPLASH SET FAIL " + str(exc)[:120])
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