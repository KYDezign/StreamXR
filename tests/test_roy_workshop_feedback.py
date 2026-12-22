"""Reproduce the compiler verdict and synthetic readback receipts without any editor."""
from copy import deepcopy
import json
from unittest import TestCase

from streamxr.roy import workshop_code as code, workshop_feedback as feedback
from streamxr.roy.workshop import digest


def source(x=0,material="blue"):
    return f"def layout():\n    box(({x},0,1),(2,2,2),'{material}')"


def item(src):
    normalized = code.compile_module(src)
    return dict(code=src,hash=digest(normalized),signature=code.structure(normalized))


def build(phase,key,x=0,review="NONE",compare=False):
    src = source(x)
    tag = digest([phase,key,src])
    mesh = dict(meshes=1,vertices=8,faces=6,geometry_sha256=digest(["mesh",tag]),
                bounds=[[x-1,-1,0],[x+1,1,2]])
    g = dict(inputs=digest(["inputs",tag]),blend=tag,modules={key:mesh},meshes=1,vertices=8,faces=6)
    views = {name:digest([name,tag]) for name in ("top","front","right","iso")}
    labels = [p+k for p in (("new ","old ") if compare else ("new ",)) for k in views]
    return dict(phase=phase,sha256=tag,geometry=g,views=views,hashes={key:item(src)["hash"]},
                signature=code.model_structure({key:src}),review=dict(module=review,lesson="SECRET 321"),
                check_sheets=[dict(checked=True,labels=labels,sha256=digest(labels))])


class Feedback(TestCase):
    def setUp(self):
        self.w = dict(history=digest("history"),lessons=["base"])
        rejected = source(material="SECRET")
        self.d = dict(id="SECRET",profile={"model":"SECRET"},code={"m01":item(source())},
                      attempts=[dict(module="m01",problem="неизвестный материал",
                                     sha=digest(rejected),rejected=rejected)],
                      configurations=[dict(modules=["m01"])],builds=[build(0,"m01")])

    def test_only_verified_rejection_transfers_and_never_twice(self):
        self.assertEqual(feedback.learn(self.w,self.d),1)
        self.assertEqual(feedback.learn(self.w,self.d),0)
        proof, = self.w["verified_lessons"]
        self.assertEqual(proof["signal"],"material")
        self.assertEqual(proof["before"],self.d["attempts"][0]["sha"])
        self.assertEqual(proof["after"],self.d["code"]["m01"]["hash"])
        self.assertEqual(proof["blend"],self.d["builds"][0]["sha256"])
        self.assertEqual(len(self.w["lessons"]),2)
        for word in ("SECRET","def layout","m01","неизвестный материал"):
            self.assertNotIn(word,json.dumps(self.w,ensure_ascii=False))

    def test_spoofed_diagnostic_or_missing_independent_evidence(self):
        for path,value in [
                (("attempts",0,"problem"),"неизвестный материал SECRET"),
                (("attempts",0,"rejected"),source()), (("attempts",0,"sha"),"0"*64),
                (("attempts",0,"module"),"m02"), (("builds",),[]),
                (("builds",0,"geometry","blend"),"0"*64), (("builds",0,"geometry","vertices"),7),
                (("builds",0,"geometry","modules","m01","geometry_sha256"),"bad"),
                (("builds",0,"check_sheets",0,"checked"),False),
                (("builds",0,"views"),{}), (("builds",0,"review","module"),"m01"),
                (("builds",0,"hashes","m01"),"0"*64), (("code","m01","code"),source(1))]:
            with self.subTest(path=path):
                d = deepcopy(self.d)
                target = d
                for k in path[:-1]:
                    target = target[k]
                target[path[-1]] = value
                self.assertEqual(feedback.learn(self.w,d),0)
        self.d["attempts"][0].update(rejected=source(),sha=digest(source()))
        self.assertEqual(feedback.learn(self.w,self.d),0)
        self.assertNotIn("verified_lessons",self.w)

    def test_same_phase_geometry_fix_survives_interleaving(self):
        self.d["attempts"].clear()
        self.d["configurations"].append(dict(modules=["m02"]))
        self.d["code"]["m02"] = item(source())
        self.d["builds"] = [build(0,"m01",107,"m01"),build(1,"m02"),build(0,"m01",compare=True)]
        self.assertEqual(feedback.learn(self.w,self.d),1)
        proof, = self.w["verified_lessons"]
        self.assertEqual(proof["signal"],"readback")
        self.assertEqual(proof["before"],self.d["builds"][0]["sha256"])

    def test_reviewer_opinion_is_not_independent_evidence(self):
        self.d["attempts"].clear()
        self.assertEqual(feedback.learn(self.w,self.d),0)
        for old,comparison in [(build(0,"m01",10,"m01"),True),(build(0,"m01",107,"m01"),False),
                               (build(0,"m01",107,"NONE"),True),(build(1,"m01",107,"m01"),True)]:
            self.d["builds"] = [old,build(0,"m01",compare=comparison)]
            self.assertEqual(feedback.learn(self.w,self.d),0)
