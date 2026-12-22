"""Independent, synthetic proof and cross-subject tests. No network or model calls."""
from copy import deepcopy
from hashlib import sha256
import json
import unittest
from unittest.mock import patch

from streamxr.roy import scene_part_video as video, scene_plan as plan, scene_visual as vision
from streamxr.roy import workshop_evidence as media


def digest(s):
    return sha256(s.encode()).hexdigest()


def asset(label, source, value):
    sha = digest(label)
    n = 32 if label.startswith("P") else 36
    return dict(id=label, source=source, filename="photo-"+sha[:24]+".jpg", sha256=sha, dhash=value*n)


class WorkshopEvidence(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.object(plan.brain_mcp, "call", side_effect=AssertionError))
        self.enterContext(patch("socket.getaddrinfo", side_effect=AssertionError))
        self.cfg = dict(id="sample", atlas=1, public_cache=True, public_qwen_xhigh=True)
        model = plan.selection(self.cfg)
        self.addCleanup(plan._active.reset,plan._active.set((model,lambda:None)))
        self.url = "https://example.org/study.mp4"
        clip = digest("local")
        self.photo = asset("P1","S1","0")
        self.local = dict(asset("V1","C1","a"), clip_sha256=clip, t=7.5, url="", clue="Силуэт")
        self.public = dict(asset("V2","U1","f"), clip_sha256=digest("web"), t=12, url=self.url)
        self.link = dict(source="U1",kind="direct",url=self.url)
        self.p = dict(photos=[self.photo], sources=[dict(id="S1",kind="page")],
                      video=dict(frames=[self.local,self.public],links=[self.link]),
                      visual=dict(method=vision.VERSION,classification={
                          k:dict(kind="candidate") for k in ("P1","V1","V2")}))
        self.data = dict(catalog=[dict(id="part_001",label="Макет"),dict(id="part_002",label="Стенд")],
                         cursor=0, part=self.p, clips=[dict(sha256=clip)], workshop={})
        self.index = dict(binding=video._binding(self.cfg,self.data),model=model,
                          duration=30, cells=16, receipts=[dict(checked=True,sha256=digest("contact"))],
                          matches=[dict(t=7.5,id="part_001",cell=4,clue="Силуэт")])
        self.data["clip_index"] = {clip:self.index}

    def candidates(self):
        return media.evidence(self.p,cfg=self.cfg,data=self.data)

    def pin(self):
        self.data["workshop"]["draft"] = dict(id="part_001", evidence=self.candidates(), refs={
            r["id"]:r["sha256"] for r in self.p["photos"]+self.p["video"]["frames"]})
        media.register(self.cfg,self.data)

    def test_only_confirmed_sources_no_identifiers_in_prompt_except_short_codes(self):
        self.assertEqual(self.candidates(), {"P1":"S1","V1":"C1","V2":"U1"})
        self.assertEqual(media.evidence(self.p), {"P1":"S1","V2":"U1"})
        self.p["sources"][0]["kind"] = "title"
        self.p["visual"]["classification"]["V1"]["kind"] = "general"
        self.p["visual"]["classification"]["V2"]["kind"] = "reject"
        self.assertEqual(self.candidates(), {})

    def test_local_video_must_match_current_catalog_and_decoded_cell(self):
        for key,bad in (("binding","other"), ("receipts",[]), ("duration",7),
                        ("cells",3),("model",{}),("matches",[])):
            with self.subTest(key=key), patch.dict(self.index,{key:bad}):
                self.assertNotIn("V1",self.candidates())
        hit = self.index["matches"][0]
        for key,bad in (("id","part_002"), ("t",7.6), ("clue","wrong")):
            with self.subTest(key=key), patch.dict(hit,{key:bad}):
                self.assertNotIn("V1",self.candidates())
        with patch.dict(self.local,source="C2"):
            self.assertNotIn("V1",self.candidates())
        with patch.dict(self.cfg,id="other"):
            self.assertNotIn("V1",self.candidates())

    def test_public_video_requires_unique_direct_link_with_matching_id(self):
        for field,bad in (("kind","card"), ("url",self.url+"x"), ("source","U2")):
            with self.subTest(field=field), patch.dict(self.link,{field:bad}):
                self.assertNotIn("V2",self.candidates())
        for url in ("file:///sample.mp4","https://example.org/image.jpg","https://localhost/a.mp4",""):
            with self.subTest(url=url), patch.dict(self.link,url=url), patch.dict(self.public,url=url):
                self.assertNotIn("V2",self.candidates())
        self.p["video"]["links"].append(deepcopy(self.link))
        self.assertNotIn("V2",self.candidates())

    def test_embedded_frame_requires_page_and_direct_clip(self):
        self.link["source"] = self.public["source"] = "S1"
        self.assertEqual(self.candidates()["V2"],"S1")
        self.p["sources"][0]["kind"] = "title"
        self.assertNotIn("V2",self.candidates())

    def test_invalid_fingerprint_timestamp_name_or_duplicate_key(self):
        for key,bad in (("dhash","f"*32), ("t",float("nan")), ("t", True),
                        ("sha256","bad"), ("clip_sha256","x"*64),
                        ("filename","../x.jpg"), ("id","V1")):
            with self.subTest(key=key), patch.dict(self.public,{key:bad}), self.assertRaises(ValueError):
                self.candidates()
        self.p["sources"].append(dict(id="S1",kind="reference"))
        with self.assertRaises(ValueError):
            self.candidates()

    def test_one_subject_can_revise_but_not_loan_assets_to_another(self):
        self.pin()
        w = self.data["workshop"]
        ledger = deepcopy(w["evidence_owners"])
        self.assertEqual(len(ledger),3)
        media.register(self.cfg,self.data)
        self.assertEqual(ledger,w["evidence_owners"])
        serialized = json.dumps(ledger,ensure_ascii=False)
        for word in ("http", "Макет", "Силуэт", ".jpg"):
            self.assertNotIn(word,serialized)
        self.data["cursor"] = 1
        self.assertEqual(self.candidates(),{})
        with self.assertRaises(ValueError):
            media.register(self.cfg,self.data)
        self.assertEqual(ledger,w["evidence_owners"])

    def test_screen_removes_exact_and_similar_repeats_before_classification(self):
        self.pin()
        self.data["cursor"] = 1
        del self.p["visual"]
        self.p["photos"].extend([dict(asset("P2","S1","0"),dhash="0"*31+"1"),asset("P3","S1","f")])
        self.p["video"]["frames"].append(dict(asset("V3","U1","1"),url=self.url,t=12,
                                               clip_sha256=self.public["clip_sha256"]))
        self.assertEqual(media.screen(self.data),5)
        self.assertEqual([r["id"] for r in self.p["photos"]],["P1"])
        self.assertEqual(self.p["photos"][0]["sha256"], digest("P3"))
        self.assertEqual(self.p["video"]["frames"],[])
        self.assertEqual(media.screen(self.data),0)

    def test_within_batch_duplicate_rejected_by_final_guard(self):
        self.p["photos"].append(asset("P2","S1","0"))
        self.p["visual"]["classification"]["P2"] = dict(kind="candidate")
        with self.assertRaises(ValueError):
            self.candidates()
        with self.assertRaises(ValueError):
            media.screen(self.data)

    def test_no_registration_when_pinned_file_hash_changed(self):
        self.pin()
        w = self.data["workshop"]
        del w["evidence_owners"]
        w["draft"]["refs"]["P1"] = "f"*64
        with self.assertRaises(ValueError):
            media.register(self.cfg,self.data)
        self.assertNotIn("evidence_owners", w)


if __name__ == "__main__":
    unittest.main()
