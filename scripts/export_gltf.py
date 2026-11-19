# Экспорт текущего открытого .blend в GLB для превью в StreamXR.
import bpy, sys, os
out = sys.argv[-1]
try:
    bpy.ops.export_scene.gltf(filepath=out, export_format='GLB', use_selection=False, export_apply=True)
    print('OK: ' + out)
except Exception as e:
    print('ERROR: ' + str(e))
    sys.exit(1)