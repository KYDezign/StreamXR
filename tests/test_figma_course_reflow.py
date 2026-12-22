import copy
import json
import sqlite3
import unittest
from unittest.mock import patch

from streamxr.runtime import figma_course_intake as intake
from streamxr.runtime import figma_course_practice as course
from streamxr.runtime import figma_course_reflow as reflow
from streamxr.runtime.figma_course_sources import PublishedBlocks


class TextReflowTest(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.db.row_factory=sqlite3.Row
        course.migrate_practice(self.db)
        self.db.execute("create table notes(source text primary key, skill text,evidence text,exercise text,criterion text,level text)")
        course.start_attempt(self.db,"local",course.TARGET)
        self.passage="Change the text resizing to Auto height to prevent content from bleeding over the bottom edge of the bounding box."
        page=PublishedBlocks()
        page.feed("<article><ol><li>"+self.passage+"</li></ol></article>")
        page.close()
        self.assertEqual(intake.route_source(self.db,reflow.SOURCE,self.passage.replace("box.","box ."),page,"Text layers"),reflow.TECHNIQUE)
        row,note=course.start_attempt(self.db,"local",course.TARGET)
        self.assertEqual(note["evidence"],self.passage)
        self.assertEqual(note["exercise"],reflow.EXERCISE)
        self.ident=row["id"]
        self.spec=reflow.check_spec({"kind":"text_reflow","width":320,"secondWidth":1024,"padding":20,
            "characters":"После проверки задания можно открыть каждый результат и сравнить фактические размеры карточки с условиями самостоятельного упражнения."})
        course.move(self.db,self.ident,"observe_queued",spec=json.dumps(self.spec),node_id="4:12",observe_job="a"*32)

    def row(self):
        return self.db.execute("select * from practice_attempts where id=?",(self.ident,)).fetchone()

    def frame(self,stage,width,text_height):
        return {"file_key":course.TARGET,"page_id":"3:69","attempt_id":self.ident,"node_id":"4:12","kind":"text_reflow",
                "stage":stage,"width":width,"height":text_height+40,"padding":[20]*4,"layoutMode":"VERTICAL","primaryAxisSizingMode":"AUTO",
                "children":[{"id":"4:13","name":"Подпись","type":"TEXT","characters":self.spec["characters"],
                             "x":20,"y":20,"width":width-40,"height":text_height,"lineHeight":24,"missingFont":False,
                             "visible":True,"textTruncation":"DISABLED","textAutoResize":"HEIGHT","horizontalSizing":"FILL"}]}

    def first(self):
        course.complete_exam(self.db,self.row(),{"id":"a"*32,"data":self.frame("initial",320,96)})
        self.assertEqual(self.row()["state"],"resize_pending")
        course.move(self.db,self.ident,"observe_queued",observe_job="b"*32)

    def test_explanation_observations_keep_card_and_caption_separate(self):
        frame = self.frame("initial", 320, 96)
        observation = reflow.measured_state(frame, self.spec["characters"])
        self.assertEqual((observation["card"]["node_id"], observation["card"]["height"]), ("4:12", 136))
        self.assertEqual((observation["caption"]["id"], observation["caption"]["width"], observation["caption"]["height"]),
                         ("4:13", 280, 96))
        self.assertTrue(observation["captionMatchesPlan"])
        self.assertFalse(reflow.measured_state(frame, "Другая подпись")["captionMatchesPlan"])

    def test_two_live_reads_remain_ungraded_without_mentor(self):
        self.first()
        course.complete_exam(self.db,self.row(),{"id":"b"*32,"data":self.frame("resized",1024,24)})
        self.assertEqual(self.row()["state"],"locally_verified")
        self.assertIsNone(self.row()["review"])

    def test_clipping_changed_identity_and_no_reflow_are_rejected(self):
        self.first()
        wide=self.frame("resized",1024,24)
        mutations=[("height",40),("child.id","4:99"),("child.characters","другая подпись"),
                   ("child.textTruncation","ENDING"),("child.textAutoResize","NONE"),("child.visible",False),
                   ("child.missingFont",True),("child.width",1008)]
        for field,value in mutations:
            with self.subTest(field=field):
                framed=copy.deepcopy(wide)
                if field.startswith("child."):framed["children"][0][field[6:]]=value
                else:framed[field]=value
                course.complete_exam(self.db,self.row(),{"id":"b"*32,"data":framed})
                self.assertEqual(self.row()["state"],"contradicted")
        course.complete_exam(self.db,self.row(),{"id":"b"*32,"data":self.frame("resized",1024,96)})
        self.assertEqual(self.row()["state"],"contradicted")
        del wide["children"][0]["height"]
        course.complete_exam(self.db,self.row(),{"id":"b"*32,"data":wide})
        self.assertEqual(self.row()["state"],"unverified")

    def test_capability_uses_the_bound_attempt_and_accepts_an_inflight_legacy_read(self):
        with patch.object(course,"submit",return_value="d"*32) as submit:
            self.assertFalse(course.ensure_capability(self.db,self.row(),"next"))
        submit.assert_called_once_with("figma_exam_capabilities",{"file_key":course.TARGET,"attempt_id":self.ident})
        self.assertEqual(self.row()["state"],"checking_text_adapter")
        result={"status":"answered","data":{"attempt_id":"wrong","page_id":"3:69","training":{
            "file_key":course.TARGET,"page_id":"3:69","kinds":["text_reflow"],"resize":"figma_exam_resize"}}}
        with patch.object(course,"receipt",return_value=result):
            self.assertFalse(course.ensure_capability(self.db,self.row(),"next"))
        row=self.row()
        self.assertEqual(row["state"],"waiting_for_text_adapter")
        self.assertIsNone(row["capability_receipt"])
        course.move(self.db,self.ident,"checking_text_adapter",capability_job="e"*32,capability_action=None)
        with patch.object(course,"receipt",return_value={"status":"error","summary":"old session expired"}) as legacy:
            self.assertFalse(course.ensure_capability(self.db,self.row(),"next"))
        legacy.assert_called_once_with("figma_read","e"*32)
        course.move(self.db,self.ident,"checking_text_adapter",capability_job="f"*32,capability_action="figma_exam_capabilities")
        result["data"]["attempt_id"]=self.ident
        with patch.object(course,"receipt",return_value=result):
            self.assertTrue(course.ensure_capability(self.db,self.row(),"next"))
        self.assertEqual(self.row()["state"],"ready")

    def test_line_breaks_and_short_labels_do_not_qualify(self):
        for text in ["слишком коротко",self.spec["characters"]+"\nещё", "a"*100]:
            with self.assertRaises(ValueError):
                reflow.check_spec({**self.spec,"characters":text})

    def test_negative_source_sentence_does_not_assign_exercise(self):
        page=PublishedBlocks()
        sentence="Do not use auto height if the text layer's height will grow and shrink."
        page.feed("<article><p>"+sentence+"</p></article>")
        page.close()
        self.assertIsNone(reflow.passage(page))
