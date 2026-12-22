import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from streamxr.runtime import figma_course_lifecycle as lifecycle


class CourseHandoffTest(unittest.TestCase):
    def test_roles_can_overlap_across_releases_without_overriding_user_pause(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            first, second = "1" * 64, "2" * 64
            (root / "runtime-generation").write_text(second, encoding="ascii")
            (root / "pause").write_bytes(lifecycle.LEGACY_HANDOFF)
            with patch.dict(os.environ, {"STREAMXR_COURSE_GENERATION": first}):
                self.assertTrue(lifecycle.at_boundary(root))
            with patch.dict(os.environ, {"STREAMXR_COURSE_GENERATION": second}):
                lifecycle.register(root, "mentor")
                self.assertEqual(second, (root / "mentor.generation").read_text(encoding="ascii"))
                self.assertFalse(lifecycle.at_boundary(root))
                (root / "pause").write_bytes(b"paused")
                self.assertTrue(lifecycle.at_boundary(root))
                self.assertTrue(lifecycle.user_paused(root))
