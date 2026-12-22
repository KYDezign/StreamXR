"""Synthetic documents only. No project names, credentials or runtime access."""
from copy import deepcopy
import hashlib
import json
import unittest
from urllib.parse import quote

from streamxr.roy.semantic_exchange import load_domain


def entity(key, **extra):
    return {"@id":"urn:test:entity:"+key, "@type":"Entity", "id":key, "key":key, "type":"asset",
            "source":"PRIVATE_SOURCE", "title":"PRIVATE_NAME", "revision":"r1", **extra}


def metric(code, quality, period="2029-01"):
    return {"@id":"urn:test:metric:child:"+code+":"+quote(period,safe=""), "@type":"Metric",
            "id":code, "owner":"urn:test:entity:child", "unit":"kg", "fact":13.6, "plan":15,
            "quality":quality, "period":period, "source":"PRIVATE_SOURCE", "title":"PRIVATE_METRIC",
            "revision":"r1"}


class ExchangeTests(unittest.TestCase):
    def setUp(self):
        self.root = entity("root", functionTitle="PRIVATE_FUNCTION")
        self.child = entity("child", parent=self.root["@id"], functionReview="PRIVATE_REASON",
                            relation=[dict(role="sample", target=self.root["@id"])])
        self.entities = {"@graph":[self.root,self.child]}
        self.metrics = {"@graph":[metric("first", "demo"), metric("second", "scenario"),
                                  metric("offset", "scenario", "Т+99 с")]}

    def load(self):
        return load_domain("local", self.entities, self.metrics)

    def test_local_files_hashes_and_duplicate_fields(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from streamxr.roy.semantic_exchange import inspect_export
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = json.dumps(self.entities,indent=2).encode()
            (root/"entities.jsonld").write_bytes(data)
            (root/"metrics.jsonld").write_bytes(json.dumps(self.metrics).encode())
            result = inspect_export("local", root)
            self.assertEqual(result["fileSha256"]["entities"],hashlib.sha256(data).hexdigest())
            self.assertEqual(result["sha256"],self.load()["sha256"])
            self.assertNotIn("PRIVATE", json.dumps(result))
            (root/"metrics.jsonld").write_bytes(b'{"@graph": [], "@graph": []}')
            with self.assertRaises(ValueError):
                inspect_export("local", root)

    def test_digest_and_aggregate_only(self):
        source=deepcopy(self.metrics)
        out=self.load()
        self.assertEqual(self.metrics,source)
        self.assertEqual((out["entities"],out["metrics"],out["functionReview"],out["relations"],out["roots"]),
                         (2,3,1,1,1))
        self.assertEqual(out["quality"],dict(demo=1,scenario=2))
        self.assertEqual(out["periods"],{"2029-01":{"demo":1,"scenario":1},"Т+99 с":{"demo":0,"scenario":1}})
        self.assertNotIn("PRIVATE", json.dumps(out))
        raw=json.dumps(source,sort_keys=True,ensure_ascii=False,separators=(",",":"))+"\n"
        self.assertEqual(out["sha256"]["metrics"],hashlib.sha256(raw.encode()).hexdigest())
        self.assertNotEqual(out["fingerprint"], load_domain("elsewhere", self.entities, source)["fingerprint"])

    def test_live_and_invalid_observations(self):
        original=self.metrics["@graph"][0]
        for patch in (dict(quality="live"), dict(quality="live",source=""),dict(fact=True),
                      dict(plan=float("nan")),dict(fact=float("inf")),dict(unit=" "),dict(period="2029-13"),
                      dict(period="Т+32 с"),dict(revision="r2"),dict(source=""),dict(owner=self.root["@id"]),
                      dict(owner="urn:test:missing"),dict(project_id="other"),{"@type":"other"},
                      {"@id":self.root["@id"]},{"@id":""}):
            with self.subTest(patch=patch):
                self.metrics["@graph"][0]={**original,**patch}
                with self.assertRaises(ValueError):
                    self.load()

    def test_reject_duplicate_owner_metric_period_and_duplicate_entity(self):
        self.metrics["@graph"].append({**self.metrics["@graph"][0],"@id":"urn:test:copy"})
        with self.assertRaises(ValueError):
            self.load()
        self.metrics["@graph"].pop()
        self.entities["@graph"].append(dict(self.child))
        with self.assertRaises(ValueError):
            self.load()

    def test_cycles_and_cross_snapshot_pointers(self):
        for patch in (dict(parent=self.child["@id"]),dict(parent="urn:test:unknown"),
                      dict(manager=self.child["@id"]),dict(functionParent=self.child["@id"]),
                      dict(function="urn:test:unknown"),dict(location="urn:test:unknown"),
                      dict(relation=[{"role":"test","target":"urn:test:unknown"}]),
                      dict(projectId="foreign"),dict(quality="live"),dict(revision="r2")):
            with self.subTest(patch=patch):
                self.entities["@graph"][1]={**self.child,**patch}
                with self.assertRaises(ValueError):
                    self.load()
        self.entities["@graph"][1]=self.child
        self.root["manager"]=self.child["@id"]  # combined parent/manager cycle
        with self.assertRaises(ValueError):
            self.load()

    def test_untrusted_or_different_contexts(self):
        for context in ("https://example.invalid/",{"@import":"uri"}, {"@vocab":"urn:other:"}):
            self.entities["@context"]=context
            with self.assertRaises(ValueError):
                self.load()

    def test_deep_graph_uses_no_recursion_or_sampling(self):
        graph=[self.root]
        for i in range(20_001):
            graph.append(entity(str(i),parent=graph[-1]["@id"]))
        graph.reverse()
        out=load_domain("local", {"@graph":graph},{"@graph":[]})
        self.assertEqual(out["entities"],20_002)
        self.assertEqual(out["quality"],dict(demo=0,scenario=0))
        graph[-1]["parent"]=graph[0]["@id"]
        with self.assertRaises(ValueError):
            load_domain("local", {"@graph":graph},{"@graph":[]})
