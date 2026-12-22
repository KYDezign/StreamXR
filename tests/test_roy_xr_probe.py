from unittest import TestCase

from scripts.roy_xr_probe import read_figma


class XrInputTests(TestCase):
    def setUp(self):
        self.xml = (b'<frame id="1:2" name="Board" width="640" height="360">'
                    b'<instance id="1:3" name="Mark" width="120" height="90"/></frame>')

    def test_metadata_keeps_source_id_and_width(self):
        data = read_figma(self.xml, ("1:2", "1:3"))
        self.assertEqual([(i["id"], i["native"], i["value"]) for i in data],
                         [("Panel", "1:2", 640), ("Mark", "1:3", 120)])

    def test_crossed_missing_duplicate_and_bad_dimensions_rejected(self):
        for ids in (("1:3", "1:2"), ("1:2", "1:2"), ("1:2", "2:3")):
            with self.assertRaises(ValueError):
                read_figma(self.xml, ids)
        for data in (self.xml.replace(b"1:3", b"1:2"), self.xml.replace(b"640", b"nan"),
                     self.xml.replace(b"120", b"-7"), self.xml.replace(b"360", b"10000"),
                     b"<!DOCTYPE frame>" + self.xml, b"0" * (1024 * 1024 + 1)):
            with self.assertRaises(ValueError):
                read_figma(data, ("1:2", "1:3"))
