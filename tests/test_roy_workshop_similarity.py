import hashlib
from pathlib import Path
import tempfile
import unittest

from streamxr.roy import workshop_similarity as sim


class DistinctScenes(unittest.TestCase):
    def setUp(self):
        self.home=Path(self.enterContext(tempfile.TemporaryDirectory()))

    def make(self, offset, side, change=None):
        from PIL import Image, ImageDraw
        hashes={}
        for key in ("top","front","right"):
            im=Image.new("L",(1024,768),249)
            draw=ImageDraw.Draw(im)
            draw.rectangle((offset,offset,offset+side-1,offset+side-1),fill=105)
            if key==change:
                draw.rectangle((offset,offset,offset+side//2,offset+side//2),fill=249)
            p=self.home/(key+".png")
            im.save(p)
            hashes[key]=hashlib.sha256(p.read_bytes()).hexdigest()
        return sim.descriptor(self.home,hashes)

    def test_scale_and_translation_cannot_turn_one_object_into_two(self):
        first=self.make(60,200)
        other=self.make(121,400)
        history=[dict(id="one",outlines=[first])]
        self.assertTrue(sim.conflict(history,"two",other))
        self.assertFalse(sim.conflict(history,"one",other))
        self.assertFalse(sim.conflict([dict(id="one")],"two",other))

    def test_single_different_elevation_and_small_detail(self):
        a=self.make(30,200)
        b=self.make(80,400,"right")
        self.assertFalse(sim.close(a,b))
        cells=bytearray(sim.base64.b64decode(a))
        cells[12]=0
        self.assertTrue(sim.close(a,sim.base64.b64encode(cells).decode()))

    def test_cannot_compare_invalid_inputs(self):
        for bad in ("",None, "!"*4096):
            with self.assertRaises(ValueError):
                sim.close(bad,bad)
