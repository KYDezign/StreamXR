"""Run in Blender --background --factory-startup --disable-autoexec. No relay or real files."""
from pathlib import Path
import runpy
import sys
import time
from tempfile import TemporaryDirectory
import json

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from streamxr.roy import editor_readback, representations as view


def probe():
    if not bpy.app.background or bpy.data.filepath or not bpy.app.factory_startup:
        raise RuntimeError("Run as a fresh background process with factory settings")
    bridge=runpy.run_path(str(root/"blender-bridge"/"streamxr_blender.py"))
    scene=bpy.context.scene
    camera=scene.camera
    assert camera is not None
    now=int(time.time())
    source={"project":"fixture","owner":"qa","source":"catalog","assets":[]}
    session={"blender":"temporary"}
    # Edit only newly created geometry in an unsaved disposable scene.
    before=bridge["t_stats"]({})
    for key,kind,x,diameter in (("unit01","cube",-2,2),("unit02","cylinder",2,3)):
        geom=bridge["t_create"]({"kind":kind,"name":"fixture-"+key,"location":[x,0,0],
                                 "scale":[diameter/2]*3})
        obj=bpy.data.objects[geom["created"][0]["name"]]
        obj["sx_asset"]=key
        obj["sx_rep"]="mesh-"+key
        item={"id":key,"metric":"width","dimension":"length","unit":"m","value":diameter,
              "links":{"blender":obj["sx_rep"]},"parent":None if x<0 else "unit01"}
        source["assets"].append(item)
    rev=view.digest(source)
    for o in scene.objects:
        if o.get("sx_asset"):
            o["sx_rev"]=rev
    with TemporaryDirectory(prefix="sx-roy-") as directory:
        path=Path(directory)/"probe.blend"
        assert not path.exists()
        bpy.ops.wm.save_as_mainfile(filepath=str(path),check_existing=True)
        for t in ("session","stats"):
            tool="blender_"+t
            data=bridge["t_"+t]({})
            editor_readback.measure(directory,tool,{**data,"tool":tool,"write":False})
        assert data["meshes"]==before["meshes"]+2
        def snapshot():
            bpy.context.view_layer.update()
            rows=[]
            for obj in scene.objects:
                if not obj.get("sx_rep"):
                    continue
                props=bridge["t_object_info"]({"name":obj.name})
                rows.append(dict(id="read-"+obj["sx_rep"],project="fixture",asset=obj["sx_asset"],
                                 kind="blender",native=obj["sx_rep"],name=props["name"],session=session["blender"],
                                 time=int(time.time()),quality="verified",metric="width",unit="m",dimension="length",
                                 value=props["dimensions"][0],revision=obj["sx_rev"],source="catalog"))
            return view.compare(source,rows,project="fixture",owner="qa",revision=rev,sessions=session,
                                since=now,now=int(time.time()))
        assert snapshot()["assets"]==2
        changed=bridge["t_update"]({"name":"fixture-unit01","new_name":"renamed"})
        assert snapshot()["observations"]==2
        for location in ((8,-12,6),(-10,9,10)):
            camera.location=location
            camera.rotation_euler=(-Vector(location)).to_track_quat("-Z","Y").to_euler()
            bpy.context.view_layer.update()
            for obj in scene.objects:
                if obj.get("sx_asset"):
                    for co in obj.bound_box:
                        p=world_to_camera_view(scene,camera,obj.matrix_world @ Vector(co))
                        assert 0<p.x<1 and 0<p.y<1 and p.z>0
        bridge["t_update"]({"name":changed["name"],"scale":[2,1,1]})
        try:
            snapshot()
        except ValueError:
            rejected=True
        else:
            raise AssertionError("incorrect dimensions accepted")
        bridge["t_update"]({"name":changed["name"],"scale":[1,1,1]})
        report=snapshot()
        assert report["complete"] is False
        print("ROY_BLENDER_ACCEPTANCE",json.dumps({"version":bpy.app.version_string,"angles":2,
              "changedRejected":rejected,"restored":True,**report}))


if __name__=="__main__":
    probe()
