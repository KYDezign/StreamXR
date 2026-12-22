"""Blender-side metrology, read only. Drawings and measured dimensions are different evidence."""
import json
from pathlib import Path
import sys

def main():
    import bpy
    from mathutils import Vector
    command,target=sys.argv[sys.argv.index('--')+1:]
    if command!="survey" or not bpy.app.background or "--disable-autoexec" not in sys.argv:
        raise ValueError("background survey required")
    root=Path(target).resolve(strict=True)
    objs=[]
    cameras=[]
    scene=bpy.context.scene
    bpy.context.view_layer.update()
    for obj in scene.objects:
        if obj.type=='CAMERA':
            cameras.append(obj.name)
            continue
        if obj.type!='MESH' or obj.hide_render:continue
        corners=[obj.matrix_world @ Vector(v) for v in obj.bound_box]
        size=[round(max(p[k] for p in corners)-min(p[k] for p in corners),3) for k in range(3)]
        objs.append(dict(name=obj.name,dimensions=size,faces=len(obj.data.polygons),
                         low=round(min(p.z for p in corners),3),high=round(max(p.z for p in corners),3),
                         material_count=len(obj.data.materials)))
    if not objs or not cameras:raise ValueError("empty")
    with (root/'survey.json').open('x',encoding='utf8') as f:
        json.dump(dict(blender=bpy.app.version_string,units=scene.unit_settings.system,
                       scale=scene.unit_settings.scale_length,objects=objs,cameras=cameras),f,ensure_ascii=False)

if __name__=="__main__":main()
