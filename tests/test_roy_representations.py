from copy import deepcopy
from unittest import TestCase
from streamxr.roy import representations as view


class Representations(TestCase):
    def setUp(self):
        self.sessions={key:"session-"+key for key in ("figma","blender","unreal","card")}
        self.source={"owner":"lead","project":"p1","source":"catalog","assets":[]}
        for asset, parent in (("unit",None),("pump","unit")):
            links={kind:"rep-"+asset+"-"+kind for kind in self.sessions}
            self.source["assets"].append(dict(id=asset,parent=parent,links=links,unit="m",dimension="length",
                                              value=2,metric="width"))
        self.rev=view.digest(self.source)
        self.rows=[dict(id=f"sample-{native}",kind=kind,session=self.sessions[kind],asset=item["id"],
                        native=native,name="Одинаковая подпись",quality="verified",revision=self.rev,
                        source="catalog",project="p1",time=55,unit="m",dimension="length",value=2,metric="width")
                   for item in self.source["assets"] for kind,native in item["links"].items()]

    def compare(self,rows=None):
        return view.compare(self.source,self.rows if rows is None else rows,project="p1",owner="lead",
                            revision=self.rev,sessions=self.sessions,since=50,now=60)

    def test_identity_survives_rename_and_order(self):
        result=self.compare()
        self.assertEqual((2,8,True),tuple(result[k] for k in ("assets","observations","complete")))
        self.assertEqual(self.compare(self.rows[::-1]),result)
        self.rows[0]["name"]="Переименовано"
        self.assertNotEqual(self.compare()["evidence"],result["evidence"])
        self.assertEqual(self.compare()["revision"],result["revision"])

    def test_stale_mixed_or_fabricated_observations(self):
        for key,bad in {"session":"prior","revision":"a"*64,"asset":"pump","native":"other","value":2.1,
                        "source":"untrusted","time":49,"unit":"cm","dimension":"mass","quality":"reported",
                        "metric":"height","project":"p2","id":self.rows[1]["id"]}.items():
            with self.subTest(key=key),self.assertRaises(ValueError):
                self.compare([{**self.rows[0],key:bad},*self.rows[1:]])
        for rows in (self.rows[:-1],self.rows+[self.rows[0]],[*self.rows[:-1],self.rows[0]]):
            with self.assertRaises(ValueError):
                self.compare(rows)

    def test_false_owner_cycle_and_duplicate_do_not_pass_even_with_new_digest(self):
        baseline=deepcopy(self.source)
        for key in ("owner","parent","links","id"):
            self.source=deepcopy(baseline)
            if key=="owner":
                self.source["owner"]="other"
            else:
                self.source["assets"][0][key]=self.source["assets"][1][key] if key!="parent" else "pump"
            self.rev=view.digest(self.source)
            for item in self.rows:
                item["revision"]=self.rev
            with self.subTest(key=key),self.assertRaises(ValueError):
                self.compare()

    def test_graph_state_and_appearance_are_independent_observations(self):
        height=dict(value=1.5,dimension="length",unit="m")
        self.source["facets"]={
            a["id"]:dict(relations={"feeds":"pump"} if not a["parent"] else {},
                          state="ready",appearance=dict(height=height,visible=True,finish="graphite"))
            for a in self.source["assets"]}
        self.rev=view.digest(self.source)
        for row in self.rows:
            child=row["asset"]=="pump"
            row.update(revision=self.rev,facets=dict(
                parent=None if not child else "rep-unit-"+row["kind"],
                relations={} if child else {"feeds":"rep-pump-"+row["kind"]},state="ready",
                appearance=dict(height=height.copy(),visible=True,finish="graphite")))
        self.assertTrue(self.compare()["facets"])
        for bad in (dict(parent="rep-unit-blender"),dict(state="unknown"),dict(relations={}),
                    dict(appearance=dict(height=height,visible=1,finish="graphite")),
                    dict(appearance=dict(height=dict(height,unit="cm"),visible=True,finish="graphite"))):
            other=deepcopy(self.rows)
            other[2]["facets"].update(bad)
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                self.compare(other)
        self.rows[-1].pop("facets")
        with self.assertRaises(ValueError):
            self.compare()
