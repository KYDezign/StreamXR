from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import scene_team as team


class BriefingSources(TestCase):
    def test_architect_sees_caption_and_actual_publication_but_no_file_metadata(self):
        sources=[dict(id="S1",kind="snippet",title="title",excerpt="text"),
                 dict(id="S2",kind="page",title="title",excerpt="text")]
        photos=[dict(id="P1",source="S2",caption="  Actual caption  ",filename="private",sha256="digest"),
                dict(id="P2",source="S2",caption="",url="private"),
                dict(id="P3",source="S1",caption="Other caption")]
        p=dict(sources=sources,photos=photos,visual=dict(method=team.vision.VERSION,
               classification={r["id"]:dict(kind="candidate") for r in photos},views=[],map="m",change="c"))
        data=dict(team={},part=p,catalog=[dict(id="part_001")],cursor=0,attempt=1)
        reply=dict(brief="test",sources="S1 S2",photos="P1 P2 P3",**team.SLOTS)
        with patch.object(team.vision,"sheets",return_value=[]), \
                patch.object(team.plan,"current_model",return_value={}), \
                patch.object(team.plan,"request",return_value=reply) as request:
            self.assertEqual(team.briefing(dict(topic="test"),data,lambda:None),"fabricate")
        self.assertEqual(request.call_args.args[1]["photo_sources"],[
            dict(id="P1",source="S2",source_kind="page",caption="Actual caption"),
            dict(id="P2",source="S2",source_kind="page",caption=""),
            dict(id="P3",source="S1",source_kind="snippet",caption="Other caption")])
        self.assertEqual(p["refs"],["S2"])
        self.assertEqual(p["matches"],["P1"])

    def test_no_invented_caption_or_source(self):
        p=dict(sources=[],photos=[])
        self.assertEqual(team._photo_sources(p),[])
        p["photos"].append(dict(id="P1",source="S3",caption="  "))
        self.assertEqual(team._photo_sources(p),[
            dict(id="P1",source="S3",source_kind="unknown",caption="")])
