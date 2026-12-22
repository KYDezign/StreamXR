"""Synthetic workshop and mesh stubs only. No project, Blender process or model."""
from hashlib import sha256
import json
import os
from pathlib import Path
from base64 import b64decode
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
import zlib

from streamxr.roy import workshop_blender as w

try:
    import numpy as np
except ImportError:
    np = None


SOURCE = """def layout():
    for i in range(2):
        box((i,1,1), (2,1,1), 'steel')
"""


def projection(name):
    """Two overlapping boxes occupy a 3:1:1 volume on the technical background."""
    from PIL import Image, ImageDraw
    image = Image.new("L", (w.WIDTH, w.HEIGHT), 249)
    draw = ImageDraw.Draw(image)
    if name == "iso":
        draw.polygon([(200, 320), (680, 320), (810, 240), (330, 240)], fill=180)
        draw.polygon([(680, 320), (810, 240), (810, 400), (680, 480)], fill=90)
        draw.rectangle((200, 320, 680, 480), fill=130)
    elif name == "right":
        draw.rectangle((432, 304, 591, 463), fill=90)
    else:
        draw.rectangle((272, 304, 751, 463), fill=180 if name == "top" else 130)
    return image


class Workshop(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.run_dir = self.root / "trial"
        self.exe = self.root / "test.exe"
        self.exe.write_bytes(b"not an executable")
        self.code = self.root / "Исходники" / "Код"
        self.code.mkdir(parents=True)
        hashes = {}
        for name in (*w.LIBRARIES, "F_layout"):
            file = self.code / (name + ".py")
            file.write_bytes(name.encode())
            hashes[name] = w._hash(file)
        self.manifest = self.root / "Проверка" / "v11-inputs.json"
        self.manifest.parent.mkdir()
        w._write(self.manifest, hashes)
        self.pins = dict(manifest=w._hash(self.manifest), blender=w._hash(self.exe))
        self.enterContext(patch.object(w, "BLENDER", self.exe))
        self.enterContext(patch.object(w, "MANIFEST", self.pins["manifest"]))
        self.start = self.enterContext(patch.object(w.subprocess, "Popen", side_effect=self.child))
        self.modules = {"form": SOURCE, "support": SOURCE}
        self.tamper = None

    def build(self, guard=lambda: True):
        return w.build(self.root, self.pins, self.run_dir, self.modules, guard)

    def child(self, args, **opts):
        mode, location, digest, supplied = args[args.index("--")+1:]
        run = Path(location)
        self.assertEqual(opts["cwd"], run)
        self.assertTrue({"-b", "--factory-startup", "--disable-autoexec", "--offline-mode"} <= set(args))
        self.assertEqual(str(self.exe), args[0])
        self.assertEqual(w._hash(run / "inputs.json"), digest)
        body = json.loads((run / "inputs.json").read_text("utf8"))
        self.assertEqual(tuple(body["kernels"]), w.LIBRARIES)
        self.assertNotIn("F_layout", body["kernels"])
        self.assertEqual(body["modules"]["form"][1], ["box", [[1, 1, 1], [2, 1, 1], "steel"]])
        blend = run / "result.blend"
        if mode == "build":
            self.assertNotIn(str(blend), args)
            blend.write_bytes(b"synthetic scene")
        else:
            self.assertEqual(mode, "readback")
            self.assertLess(args.index(str(blend)), args.index("--python"))
            self.assertEqual(w._hash(blend), supplied)
        report = dict(inputs=digest, blend=w._hash(blend), meshes=2, faces=12, vertices=16,
                      modules={k: dict(meshes=1, faces=6, vertices=8) for k in self.modules})
        if mode == "readback":
            report["views"] = {}
            for name in w.VIEWS:
                path = run / (name + ".png")
                image = projection(name)
                image.save(path)
                if self.tamper == "truncated" and name == "front":
                    # The expected dimensions and digest alone do not prove a readable view.
                    path.write_bytes(path.read_bytes()[:24])
                report["views"][name] = w._hash(path)
            if self.tamper == "blend":
                blend.write_bytes(b"changed")
            elif self.tamper == "module":
                report["modules"].pop("support")
            elif self.tamper == "png":
                path.write_bytes(b"changed")
            elif self.tamper == "inputs":
                (run / "inputs.json").write_bytes(b"changed")
        w._write(run / (mode + ".json"), report)
        return Mock(returncode=0, poll=Mock(return_value=0))

    def test_two_processes_bound_to_the_same_inputs_and_blend(self):
        result = self.build()
        self.assertEqual(self.start.call_count, 2)
        self.assertEqual(result["sha256"], w._hash(Path(result["path"])))
        self.assertEqual(result["geometry"]["faces"], 12)
        outline = b64decode(result["outline"], validate=True)
        self.assertEqual(len(outline), 3 * 32 * 32)
        top, front, right = (outline[i:i+1024] for i in range(0, len(outline), 1024))
        self.assertEqual(top, front)
        self.assertGreater(sum(right), sum(front))
        self.assertEqual(set(result["views"]), {"iso", "front", "top", "right"})
        with self.assertRaises(ValueError):
            self.build()
        self.assertEqual(self.start.call_count, 2)

    def test_reject_changed_library_manifest_or_executable(self):
        for path in (self.manifest, self.code / "A_geometry.py", self.exe):
            with self.subTest(path=path):
                original = path.read_bytes()
                path.write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    self.build()
                path.write_bytes(original)
        self.start.assert_not_called()

    def test_scope_and_hard_link_refused(self):
        self.run_dir = self.root / ".." / self.root.name / "trial"
        with self.assertRaises(ValueError):
            self.build()
        self.run_dir = self.root / "trial"
        # Windows can refuse creation of links even in the fixture directory.
        original = Path.stat
        def linked(path, *args, **kwargs):
            info = original(path, *args, **kwargs)
            if path == self.code / "A_geometry.py" and kwargs.get("follow_symlinks", True):
                return os.stat_result((*info[:3], 2, *info[4:]))
            return info
        with patch.object(Path, "stat", linked), self.assertRaisesRegex(ValueError, "workshop file"):
            self.build()
        self.start.assert_not_called()

    def test_bad_module_never_launched_even_if_other_modules_are_valid(self):
        for text in ("def layout():\n    import os", "def layout():\n    flush(mats)"):
            self.modules["support"] = text
            with self.assertRaisesRegex(ValueError, "support"):
                self.build()
        self.start.assert_not_called()
        self.assertFalse(self.run_dir.exists())

    def test_missing_module_or_changed_files_fail_readback(self):
        for self.tamper in ("module", "blend", "inputs", "png", "truncated"):
            with self.subTest(change=self.tamper):
                self.run_dir = self.root / self.tamper
                with self.assertRaises(ValueError):
                    self.build()

    def test_cancellation_and_timeout_terminate_active_child(self):
        with self.assertRaisesRegex(ValueError, "cancelled"):
            self.build(lambda: False)
        self.start.assert_not_called()
        for reason in ("cancelled", "timeout"):
            with self.subTest(reason=reason):
                self.run_dir = self.root / reason
                process = Mock(poll=Mock(return_value=None))
                self.start.side_effect = None
                self.start.return_value = process
                self.start.reset_mock()
                with patch.object(w, "TIMEOUT", -1), self.assertRaisesRegex(ValueError, reason):
                    self.build(lambda: reason == "timeout" or not self.start.called)
                process.kill.assert_called_once()
                process.wait.assert_called_once()


class Elements:
    def __init__(self, values, stride):
        self.values, self.stride = values, stride

    def __len__(self):
        return len(self.values)//self.stride

    def foreach_get(self, prop, target):
        for i, v in enumerate(self.values):
            target[i] = v


class SampleMesh(dict):
    type = "MESH"
    name = "M00_Test"
    hide_render = False
    matrix_world = SimpleNamespace(is_identity=True)

    def __init__(self):
        super().__init__(roy_module="test")
        vertices = [0, 0, 0, 1, 0, 0, 0, 1, 0, 0, 0, 1]
        triangles = Elements([0, 1, 2, 0, 2, 3, 0, 3, 1, 1, 2, 3], 3)
        self.data = SimpleNamespace(vertices=Elements(vertices, 3), loops=Elements(triangles.values, 1),
                                    polygons=Elements([0, 3, 6, 9], 1), materials=[SimpleNamespace(name="steel")],
                                    loop_triangles=triangles, calc_loop_triangles=lambda: None)


class Measurement(unittest.TestCase):
    def setUp(self):
        class Scene(dict):
            pass
        scene = Scene(roy_workshop="abc")
        self.ob = SampleMesh()
        scene.objects = [self.ob]
        self.bpy = SimpleNamespace(context=SimpleNamespace(scene=scene),
                                   data=SimpleNamespace(libraries=[], cameras=[]),
                                   app=SimpleNamespace(version_string="5.2.0 LTS"))

    def test_editing_one_module_preserves_other_random_details_and_names(self):
        # A tiny substitute for the original shared group buffer and C's seeded RNG.
        scene = self.bpy.context.scene
        scene.unit_settings = SimpleNamespace()
        self.bpy.context.view_layer = Mock()
        self.bpy.ops = Mock()
        libraries = dict.fromkeys(w.LIBRARIES, "")
        libraries.update(C_frames="import random\nR=random.Random(11)",
                         E_look="def look(): return {'steel': 1}\ndef flush(mats): raise AssertionError",
                         A_geometry="""
import bpy
class Mesh(dict):
    type = 'MESH'
_buffers = {}
def group(name):
    global current
    current = name
def box(c, s, m):
    _buffers[(current, m)] = R.random()
def ball(*args):
    pass
def flush(mats):
    for (name, _), v in _buffers.items():
        mesh = Mesh(value=v)
        mesh.name = name
        bpy.context.scene.objects.append(mesh)
    _buffers.clear()
""")
        manifest = json.dumps({k: sha256(v.encode()).hexdigest() for k, v in libraries.items()})
        job = dict(kernels=libraries, manifest=manifest, modules={})
        calls = w._calls(SOURCE)
        def replay(orders):
            scene.objects = []
            job["modules"] = orders
            w._assemble(self.bpy, job, "abc")
            return {o["roy_module"]: (o.name, o["value"]) for o in scene.objects}
        with patch.dict(w.sys.modules, {"bpy": self.bpy}), patch.object(w, "MANIFEST", sha256(manifest.encode()).hexdigest()):
            before = replay({"a": calls, "b": calls})
            after = replay({"a": calls[:1], "b": calls})
            self.assertNotEqual(before["a"], after["a"])
            self.assertEqual(before["b"], after["b"])
            self.assertEqual(before["b"], replay({"b": calls})["b"])
            libraries["A_geometry"] += "\nraise AssertionError"
            with self.assertRaisesRegex(ValueError, "changed library"):
                replay({"b": calls})

    def test_geometry_signature_accounts_for_actual_vertices_and_faces(self):
        def measure():
            return w._measure(self.bpy, ["test"], "abc")["modules"]["test"]
        original = measure()
        self.assertEqual(original["bounds"], [[0., 0., 0.], [1., 1., 1.]])
        self.ob.data.vertices.values[1] = .25
        changed = measure()
        self.assertNotEqual(original["geometry_sha256"], changed["geometry_sha256"])
        self.ob.data.loops.values[0] = 3
        self.assertNotEqual(changed["geometry_sha256"], measure()["geometry_sha256"])
        with self.assertRaisesRegex(ValueError, "missing module"):
            w._measure(self.bpy, ["test", "lost"], "abc")

    @unittest.skipIf(np is None, "requires the Blender Python NumPy package")
    def test_depth_and_four_technical_projections_of_a_stub_mesh(self):
        xy = np.array([[0, 0, 1], [3, 0, 1], [0, 3, 1]], dtype=float)
        t = np.array([[0, 1, 2]])
        depth = np.full((4, 4), -np.inf)
        for z in (4, 0, 1):
            w._raster(np, depth, xy + [0, 0, z], t)
        self.assertEqual(depth[1, 1], 5)
        self.assertFalse(np.isfinite(depth[3, 3]))
        root = Path(self.enterContext(TemporaryDirectory()))
        hashes = w._projections(self.bpy, root, [[0, 0, 0], [1, 1, 1]])
        self.assertEqual(set(hashes), set(w.VIEWS))
        for name, digest in hashes.items():
            data = (root / (name + ".png")).read_bytes()
            self.assertEqual(sha256(data).hexdigest(), digest)
            scanlines = zlib.decompress(data[41:-16])
            self.assertEqual(len(scanlines), w.HEIGHT * (w.WIDTH+1))
            self.assertGreater(len(set(scanlines)), 2)
