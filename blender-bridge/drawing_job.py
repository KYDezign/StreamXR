"""Одно поручение ядра в отдельной сцене Blender. Исполнение через каталог аддона."""
import os
import runpy
import sys
import time

import bpy

addon_path, scene_path, expected_tool = sys.argv[-3:]
addon = runpy.run_path(addon_path)
# Функции run_path сохраняют исходный словарь глобальных переменных.
relay = "http://127.0.0.1:" + os.environ["STREAMXR_JOB_PORT"]
addon["post"].__globals__["RELAY"] = relay
session = os.environ["STREAMXR_JOB_SESSION"]
commands = addon["get"]("/poll?session=" + session).get("commands", [])
if len(commands) != 1 or commands[0]["tool"] != expected_tool:
    raise RuntimeError("Очередь выделенной сессии не содержит ожидаемого шага.")
command = commands[0]
started = time.monotonic()
try:
    if expected_tool == "blender_create":
        bpy.ops.wm.read_factory_settings(use_empty=True)
        bpy.context.scene.unit_settings.system = "METRIC"
    data = addon["TOOLS"][expected_tool](command["arguments"])
    bpy.context.view_layer.update()
    if expected_tool == "blender_create":
        bpy.ops.wm.save_as_mainfile(filepath=scene_path)
    else:
        if len(bpy.context.scene.objects) != 1 or data["type"] != "MESH":
            raise ValueError("Ожидалась сцена с одним мешем.")
        data["mm"] = [v * 1000 * bpy.context.scene.unit_settings.scale_length for v in data["dimensions"]]
    result = {"ok": True, "data": data}
except Exception as error:
    result = {"ok": False, "error": str(error)}
answer = addon["post"]("/result", dict(result, tool=expected_tool, session=session, id=command["id"],
                                        ms=int((time.monotonic() - started) * 1000)))
if not answer.get("accepted"):
    raise RuntimeError("Ядро не подтвердило результат операции.")
