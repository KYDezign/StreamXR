"""Синтетические проверки шести ракурсов отдельной части."""

import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest

from streamxr.roy import scene_renderer, scene_views as views


class SceneViews(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve() / "Тест ракурсов"
        self.root.mkdir()
        self.part = {"id": "test", "label": "Образец", "items": [
            dict(kind="box", x=44, y=-30, z=2, w=6, d=3, h=4, yaw=30, material="blue"),
            dict(kind="sphere", x=39, y=-25, z=2, w=2, d=2, h=2, yaw=0, material="red"),
        ]}
        self.scene = self.root / "scene.json"
        self.scene.write_text(json.dumps({"parts": [self.part]}), encoding="utf-8")
        for name in ("notes.txt", "scene_renderer.py", "observed.json"):
            (self.root / name).write_bytes(b"synthetic data")

    def test_isolated_settings_and_input(self):
        renderer = views._renderer()
        self.assertEqual(list(scene_renderer.VIEWS), ["overview", "top"])
        self.assertEqual(set(renderer.VIEWS), {"overview", "top", "left", "right", "front", "back"})
        self.assertEqual(views._prepare(self.root, renderer), [self.part])
        multi = [self.part, dict(self.part, id="second")]
        self.scene.write_text(json.dumps({"parts": multi}), encoding="utf-8")
        with self.assertRaises(ValueError):
            views._prepare(self.root, renderer)

    def test_refuse_all_output_collisions(self):
        renderer = views._renderer()
        for name in views.OUTPUTS:
            with self.subTest(name=name), TemporaryDirectory(dir=self.root) as folder:
                root = Path(folder)
                (root/"scene.json").write_bytes(self.scene.read_bytes())
                existing = root/name
                existing.write_bytes(b"existing")
                with self.assertRaises(FileExistsError):
                    views._prepare(root, renderer)
                self.assertEqual(existing.read_bytes(), b"existing")

    @unittest.skipUnless(os.environ.get("ROY_TEST_BLENDER"), "Для рендера укажите ROY_TEST_BLENDER")
    def test_render_and_reopen(self):
        from PIL import Image, ImageStat

        before = {f.name: f.read_bytes() for f in self.root.iterdir()}

        def execute(*args):
            command = [os.environ["ROY_TEST_BLENDER"], "-b", "--factory-startup",
                       "--disable-autoexec", "--python-exit-code", "17", *args]
            result = subprocess.run(command, cwd=self.root, timeout=300, encoding="utf-8",
                                    errors="replace", stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
            self.assertEqual(result.returncode, 0, result.stdout[-2400:])

        execute("--python", views.__file__, "--", self.root)
        self.assertEqual({f.name for f in self.root.iterdir()}, set(before) | set(views.OUTPUTS))
        for name, content in before.items():
            self.assertEqual((self.root/name).read_bytes(), content)
        for name in views.OUTPUTS:
            if name.endswith(".png"):
                with self.subTest(name=name), Image.open(self.root/name) as image:
                    self.assertEqual(image.size, (1920, 1080))
                    self.assertGreater(max(ImageStat.Stat(image).stddev), 8)
        execute(self.root/"result.blend", "--python-expr", _CHECK)


_CHECK = """
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

scene = bpy.context.scene
expected = dict(left=(-1,0,0), right=(1,0,0), front=(0,-1,0), back=(0,1,0),
                top=(0,0,1), overview=(1.1,-1.65,1.24))
cameras = {o.name:o for o in scene.objects if o.type == 'CAMERA'}
assert set(cameras) == set(expected)
assert scene.camera == cameras['overview']
points = [o.matrix_world @ Vector(c) for o in scene.objects if 'roy_color' in o for c in o.bound_box]
assert points
for name, camera in cameras.items():
    assert camera.data.type == 'ORTHO'
    direction = camera.matrix_world.to_quaternion() @ Vector((0,0,1))
    assert direction.dot(Vector(expected[name]).normalized()) > .99999, name
    for point in points:
        x,y,z = world_to_camera_view(scene, camera, point)
        assert .01 < x < .99 and .01 < y < .99, (name, x, y)
        assert camera.data.clip_start < z < camera.data.clip_end
"""
