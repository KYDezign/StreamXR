"""Проверки геометрии и независимого чтения на синтетических данных."""

import json
import math
import os
from pathlib import Path
import struct
import subprocess
import tempfile
import unittest

from streamxr.roy import scene_renderer as renderer


KINDS = "box tower tank shed rack frame sphere road pipe column trees cooler stack barrel platform gantry".split()


def element(kind="box", **changes):
    row = dict(kind=kind, x=2, y=3, z=-1, w=6, d=4, h=5, yaw=90, material="blue")
    row.update(changes)
    return row


class MeshTests(unittest.TestCase):
    def test_bounds_and_topology(self):
        for kind in KINDS:
            with self.subTest(kind=kind):
                batches = renderer._batches([element(kind)])
                points = []
                for color, batch in batches.items():
                    self.assertIn(color, renderer.COLORS)
                    self.assertEqual(batch.items, [1]*len(batch.faces))
                    for face in batch.faces:
                        self.assertTrue(len(set(face)) == len(face) >= 3)
                        self.assertTrue(0 <= min(face) <= max(face) < len(batch.vertices))
                    points.extend(batch.vertices)
                # Для тел вращения прямоугольник заявки ограничивает диаметр.
                span = (1, 5) if kind in {"tower", "tank", "column", "cooler", "stack"} else (0, 6)
                for axis, (lo, hi) in zip(zip(*points), [(0, 4), span, (-1, 4)]):
                    self.assertAlmostEqual(min(axis), lo)
                    self.assertAlmostEqual(max(axis), hi)

    def test_markers_survive_batching(self):
        batches = renderer._batches([element(), element(x=9), element("road", x=17)])
        self.assertEqual(set(batches), {"blue", "light", "ochre", "dark", "steel", "concrete", "glass"})
        self.assertEqual(batches["blue"].items, [1]*6 + [2]*6 + [3]*6)
        self.assertEqual(set(batches["glass"].items), {1, 2})
        self.assertEqual(set(batches["ochre"].items), {3})

    def test_horizontal_sections_are_circular_after_yaw(self):
        for kind in ("pipe", "barrel"):
            for width, depth, height in ((30, 2, 4), (3, 28, 1.5), (1, 30, 5), (24, 6, 2)):
                for yaw in (0, 90, 37):
                    with self.subTest(kind=kind, w=width, d=depth, h=height, yaw=yaw):
                        row = element(kind, w=width, d=depth, h=height, yaw=yaw)
                        points = renderer._batches([row])["blue"].vertices
                        angle = math.radians(yaw + (90 if depth > width else 0))
                        c, s = math.cos(angle), math.sin(angle)
                        length, diameter = max(width, depth), min(width, depth, height)
                        axis_z = row["z"]+height-diameter/2
                        local = [((x-2)*c+(y-3)*s, (y-3)*c-(x-2)*s, z-axis_z)
                                 for x,y,z in points]
                        self.assertAlmostEqual(min(x for x,_,_ in local), -length/2)
                        self.assertAlmostEqual(max(x for x,_,_ in local), length/2)
                        for offset in range(0, len(local), 32):
                            ring = local[offset:offset+32]
                            radius = [math.hypot(y,z) for _,y,z in ring]
                            self.assertAlmostEqual(max(radius), min(radius))
                            self.assertLessEqual(max(radius), diameter/2)

    def test_vertical_sections_and_drum(self):
        for kind in ("barrel", "tank", "column", "tower"):
            with self.subTest(kind=kind):
                points = renderer._batches([element(kind, w=4, d=6, h=15, yaw=20)])["blue"].vertices
                for offset in range(0, len(points), 32):
                    ring = points[offset:offset+32]
                    radii = [math.hypot(x-2, y-3) for x,y,z in ring]
                    self.assertAlmostEqual(max(radii), min(radii))
                    self.assertAlmostEqual(min(z for _,_,z in ring), max(z for _,_,z in ring))
                    self.assertLessEqual(max(radii), 2.000001)

    def test_old_geometry_remains_readable(self):
        for kind, count in (("box", 6), ("barrel", 686), ("column", 522), ("shed", 83)):
            row = element(kind)
            old = renderer._batches([row], revision=1)
            self.assertEqual(sum(len(batch.faces) for batch in old.values()), count)
            self.assertNotEqual(old["blue"].vertices, renderer._batches([row])["blue"].vertices)
        with self.assertRaises(ValueError):
            renderer._batches([element()], revision=77)

    def test_facades_use_panels_but_small_blocks_stay_plain(self):
        for kind in ("box", "shed"):
            facade = renderer._batches([element(kind, w=44, d=24, h=10)])
            for color in ("steel", "dark", "concrete", "glass"):
                self.assertIn(color, facade)
            self.assertGreater(len(facade["glass"].faces), 100)
        small = renderer._batches([element(w=.3, d=.4, h=.5)])
        self.assertEqual(len(small["blue"].faces), 6)

    def test_long_spans_and_face_budget(self):
        for kind in KINDS:
            row = element(kind, w=180, h=140, yaw=0)
            batches = renderer._batches([row])
            faces = sum(len(mesh.faces) for mesh in batches.values())
            self.assertLessEqual(faces, 2000, kind)
            if kind in ("frame", "platform", "rack", "pipe", "gantry", "road"):
                base = renderer._batches([element(kind)])
                self.assertGreater(faces, sum(len(mesh.faces) for mesh in base.values()), kind)
            for batch in batches.values():
                for x, y, z in batch.vertices:
                    self.assertTrue(-88 <= x <= 92 and 1 <= y <= 5 and -1 <= z <= 139, kind)

    def test_bad_geometry(self):
        for change in (dict(kind="script"), dict(material="uri"), dict(w=0), dict(yaw=True),
                       dict(h=-1), dict(d=float("nan")), dict(z=float("inf"))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                renderer._batches([element(**change)])

    def test_bad_parts(self):
        part = dict(id="sample", label="Тест", items=[element()])
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)
            for parts in ([], [part, part], [dict(part, items=[])], [dict(part, id="../test")],
                          [dict(part, items=[element()]*1201)]):
                (path / "scene.json").write_text(json.dumps(dict(parts=parts)), encoding="utf-8")
                with self.assertRaises(ValueError):
                    renderer._parts(path)


@unittest.skipUnless(os.environ.get("ROY_TEST_BLENDER"), "Для рендера укажите ROY_TEST_BLENDER")
class BlenderTests(unittest.TestCase):
    def test_build_reopen_and_reject_mismatch(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root / "base.blend"
            original = root / "scene.json"
            report = root / "observed.json"
            cmd = [os.environ["ROY_TEST_BLENDER"], "-b", "--factory-startup", "--disable-autoexec",
                   "--python-exit-code", "17"]

            def execute(*args, expected=0):
                result = subprocess.run([*cmd, *args], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        timeout=240, encoding="utf-8", errors="replace")
                self.assertEqual(result.returncode, expected, result.stdout[-2400:])

            execute("--python-expr", "import bpy,sys; bpy.ops.mesh.primitive_cube_add(); "
                    "bpy.context.object.name='City_Test'; bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])",
                    "--", source)
            before = source.read_bytes()
            parts = [dict(id="sample", label="Тест", items=[
                element(kind, x=10+i%4*8, y=i//4*8, z=0, material=("blue", "red", "steel", "teal")[i%4])
                for i, kind in enumerate(KINDS)])]
            original.write_text(json.dumps(dict(parts=parts)), encoding="utf-8")
            run = ["--python", renderer.__file__, "--"]
            execute(source, *run, "build", root, source)
            self.assertEqual(source.read_bytes(), before)
            from PIL import Image
            for name in renderer.VIEWS:
                data = (root / (name + ".png")).read_bytes()
                self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(struct.unpack(">II", data[16:24]), (1920, 1080))
                with Image.open(root / (name + ".png")) as image:
                    sample = image.convert("RGB").resize((192, 108))
                    pixels = sample.get_flattened_data() if hasattr(sample, "get_flattened_data") else list(sample.getdata())
                self.assertGreater(sum(b-r > 38 for r,g,b in pixels), 90)
                self.assertGreater(sum(r-b > 38 for r,g,b in pixels), 90)
                self.assertLess(max(pixels[0]), 110)
                self.assertLess(sum(max(rgb) >= 253 for rgb in pixels), 100)
            reopen = [root / "result.blend", *run, "inspect", root]
            parts[0]["items"].append(element())
            original.write_text(json.dumps(dict(parts=parts)), encoding="utf-8")
            execute(*reopen, expected=17)
            self.assertFalse(report.exists())
            parts[0]["items"].pop()
            parts[0]["items"][0]["x"] += 1
            original.write_text(json.dumps(dict(parts=parts)), encoding="utf-8")
            execute(*reopen, expected=17)
            self.assertFalse(report.exists())
            parts[0]["items"][0]["x"] -= 1
            original.write_text(json.dumps(dict(parts=parts)), encoding="utf-8")
            execute(*reopen)
            result = json.loads(report.read_text(encoding="utf-8"))
            self.assertEqual(result["base"], dict(meshes=1, faces=6))
            self.assertEqual(result["cameras"], list(renderer.VIEWS))
            observed, = result["parts"]
            self.assertEqual(observed["items"], len(KINDS))
            self.assertGreater(observed["faces"], 100)
            self.assertLessEqual(observed["meshes"], len(renderer.COLORS))
