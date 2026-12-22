"""Synthetic camera bounds, PNG fixtures and mocked children only."""
from hashlib import sha256
from itertools import product
import math
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

from streamxr.roy import workshop_blender as w
from tests import test_roy_workshop_blender as fx


class Presentation(TestCase):
    def setUp(self):
        case = self.case = fx.Workshop()
        case.setUp()
        self.addCleanup(case.doCleanups)

    def child(self, args, **kwargs):
        from PIL import Image
        process = self.case.child(args, **kwargs)
        mode, location, digest, supplied = args[args.index("--")+1:]
        if mode == "readback":
            run = Path(location)
            path = run / "beauty.png"
            img = Image.linear_gradient("L").resize(w.BEAUTY_SIZE).convert("RGB")
            img.save(path)
            self.key = sha256(path.read_bytes()).hexdigest()
            w._write(run / "beauty.json", dict(inputs=digest, blend=supplied, sha256=self.key))
        return process

    def test_build_keeps_four_views_and_verifies_optional_image(self):
        self.case.start.side_effect = self.child
        result = self.case.build()
        self.assertEqual(self.case.start.call_count, 2)
        self.assertEqual(result["beauty"], self.key)
        self.assertEqual(set(result["views"]), set(w.VIEWS))
        self.assertNotIn("beauty", result["geometry"])
        self.assertEqual(Path(result["path"]).read_bytes(), b"synthetic scene")
        run = self.case.run_dir
        self.assertIsNone(w._checked_beauty(run, "different", result["sha256"]))
        self.assertIsNone(w._checked_beauty(run, result["inputs_sha256"], "different"))
        with (run / "beauty.png").open("ab") as f:
            f.write(b"changed")
        self.assertIsNone(w._checked_beauty(run, result["inputs_sha256"], result["sha256"]))

    def test_blender_crash_after_technical_report_is_optional(self):
        def crash(args, **kwargs):
            process = self.case.child(args, **kwargs)
            if "readback" in args:
                process.returncode = 17
                (self.case.run_dir / "beauty.png").write_bytes(b"partial")
            return process
        self.case.start.side_effect = crash
        result = self.case.build()
        self.assertNotIn("beauty", result)
        self.assertEqual(set(result["views"]), set(w.VIEWS))

    def test_optional_timeout_kills_only_readback_after_views_are_saved(self):
        hung = Mock(poll=Mock(return_value=None), returncode=-1)
        def stall(args, **kwargs):
            process = self.case.child(args, **kwargs)
            return hung if "readback" in args else process
        self.case.start.side_effect = stall
        with patch.object(w, "BEAUTY_TIMEOUT", -1):
            result = self.case.build()
        hung.kill.assert_called_once()
        self.assertEqual(set(result["views"]), set(w.VIEWS))
        self.assertNotIn("beauty", result)

    def test_camera_is_lower_than_iso_and_keeps_all_corners_inside_margins(self):
        def dot(p, q):
            return sum(a*b for a, b in zip(p, q))
        for size in ((80, 20, 15), (12, 72, 20), (10, 10, 90)):
            bounds = ((100, 25, -5), tuple(a+b for a,b in zip((100,25,-5), size)))
            corners = list(product(*zip(*bounds)))
            pos, back, right = w._framing(bounds, [corners])
            self.assertLess(back[2], 1/math.sqrt(3))
            self.assertGreater(back[2], .4)
            up = (-back[2]*right[1], back[2]*right[0], back[0]*right[1]-back[1]*right[0])
            for corner in corners:
                rel = tuple(a-b for a,b in zip(pos, corner))
                depth = dot(rel, back)
                self.assertGreater(depth, 0)
                self.assertLessEqual(abs(dot(rel, right))*w.LENS/depth, 18*.901)
                self.assertLessEqual(abs(dot(rel, up))*w.LENS/depth, 18*.901*960/1536)

    def test_tall_row_behind_short_row(self):
        front = list(product((-30, 30), (-10, -5), (0, 3)))
        rear = list(product((-30, 30), (5, 10), (0, 20)))
        _, back, _ = w._framing(((-30,-10,0),(30,10,20)), [front, rear])
        self.assertLess(back[1], 0)
