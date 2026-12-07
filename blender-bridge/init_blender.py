import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import bpy
import streamxr_blender as sb

sb.register()
info = sb.t_session({})
reply = sb.post("/hello", {"editor": "blender", "version": "0.1.0",
                            "project": info["file"], "tools": sorted(sb.TOOLS)})
sb.STATE["session"] = reply["session"]
if not bpy.app.timers.is_registered(sb.tick):
    bpy.app.timers.register(sb.tick, first_interval=0.5)