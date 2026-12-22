from unittest import TestCase
from unittest.mock import patch, Mock
from io import BytesIO
import re
import time

from streamxr.roy import research, reconstruction as rc, video_review as v, recordings, public_clip, file_worker, attachments


class Video(TestCase):
    def test_local_worker_rejects_chat_paths_and_validates_video(self):
        for path in ["relative.mp4", "https://example.net/example.mp4", __file__]:
            with self.assertRaises(ValueError):
                file_worker.parse_local_video(path)

    def test_local_storyboard_keeps_intervals_separate_from_single_frames(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import base64,json
        with TemporaryDirectory() as place:
            p=Path(place).resolve()/"clip.mp4"
            p.write_bytes(b"0123ftypisom")
            jpg=base64.b64encode(b"\xff\xd8\xffx\xff\xd9").decode()
            reply=json.dumps(dict(duration=25,frames=[[5,jpg]],truncated=False,transcript="")).encode()
            with patch.object(file_worker,"_exchange",return_value=reply) as exchange:
                d=file_worker.parse_local_video(p,options=v.options("с 00:05 до 00:21"),sheets=True)
                self.assertEqual(d["cell_seconds"],1)
                self.assertTrue(exchange.call_args.kwargs["disk"])
                self.assertTrue(exchange.call_args.kwargs["sheets"])
                self.assertEqual(len(d["sheets"]),1)
                self.assertNotIn("frames",d)

    def test_select_unusual_and_requested_view(self):
        def probe(t):
            return bytes([198 if 6.1 < t < 6.6 else 48 if t < 4 else 75 if t < 9 else 106])*576
        selected = v.targets(12, v.options("Сравни ракурсы на 00:04.5 без звука"), probe, time.monotonic()+3)
        self.assertIn(4.5,selected)
        self.assertEqual(len(selected),4)
        self.assertTrue(any(6.1<t<6.6 for t in selected))
        self.assertLess(min(selected),1)
        self.assertGreater(max(selected),11)
        self.assertEqual(v.options("пометка 01:02:09,25")["at"],[3729.25])
        self.assertEqual(v.stamp(4.5),"00:04.5")

    def test_no_empty_visual_claim(self):
        self.assertTrue(v.options("только визуально")["visual"])
        self.assertFalse(v.options("кадры и звук")["visual"])
        desc = Mock(side_effect=["вышка",ValueError(), "секрет"])
        notes, failed = v.timed_notes([(0,b"A"),(2,b"A"),(5,b"B"),(6,b"C")],"?",desc,lambda:True,re.compile("секрет"))
        self.assertEqual(desc.call_count,3)
        self.assertEqual(notes,["00:00 · вышка","00:02 · вышка"])
        self.assertEqual(failed,["00:05","00:06"])
        with self.assertRaises(ValueError):
            v.timed_notes([(0,b"A")],"?",desc,Mock(side_effect=ValueError()),re.compile("secret"))

    def test_limits_and_single_failed_seek(self):
        for p in ([float("nan")],[-1], [1]*5, [True],["4"],[86400]):
            with self.assertRaises(ValueError):
                v.checked({"visual":True,"deep":False,"at":p})
        with self.assertRaises(ValueError):
            file_worker.parse(b"anything",".pdf",local_clip=True)
        jpg=b"\xff\xd8\xfftest\xff\xd9"
        with patch.object(recordings,"_run",side_effect=[ValueError(),jpg,jpg,ValueError()]), \
             patch.object(v,"targets",return_value=[0,5,8,11]):
            out=recordings._frames(None,"mov",time.monotonic()+45,0,12,v.checked(None))
        self.assertEqual(out,[(5,jpg),(8,jpg)])

    def test_direct_video_private_scope(self):
        url = "https://www.python.org/demo.mp4"
        msg = "Разбери видео "+url
        self.assertEqual(public_clip.source(msg),url)
        for text in [msg+"?key=x",msg+" "+url,"Не разбирай "+url, "Разбери https://127.0.0.1/a.mp4",url]:
            self.assertFalse(public_clip.source(text))
        with patch.object(public_clip.web_reader,"_address") as dns:
            with self.assertRaises(ValueError):
                public_clip.fetch(msg,lambda: False)
            dns.assert_not_called()
        with patch.object(public_clip.web_reader,"_address",return_value="1.1.1.1"), \
             patch.object(public_clip.web_reader,"_Pinned") as conn:
            data=b"1234ftypisom1234"
            def mock(status):
                res=BytesIO(data)
                res.status=status
                res.getheader={"Content-Length":str(len(data)),"Content-Type":"video/mp4"}.get
                conn.return_value.getresponse.return_value=res
            mock(200)
            self.assertEqual(public_clip.fetch(msg,lambda:True),(data,".mp4"))
            mock(302)
            with self.assertRaises(ValueError):
                public_clip.fetch(msg,lambda:True)
            mock(200)
            with self.assertRaises(ValueError):
                public_clip.fetch(msg,Mock(side_effect=[True,True,False]))

    def test_report_and_timestamp(self):
        row={"photo_id":".mp4:id","body":"Сравни ракурсы только визуально на 00:07"}
        result=dict(transcript="",frames=[(1,b"a"),(3,b"b")],truncated=False,duration=4)
        with patch.object(file_worker,"parse",return_value=result) as parse, \
             patch("streamxr.roy.vision.describe",side_effect=["Виден фасад","Видно крышу"]), \
             patch.object(attachments,"_summary",return_value="Выдумка на 00:09"):
            text=attachments.reply(Mock(),row,"model",lambda:True)
        self.assertTrue(parse.call_args.kwargs["options"]["visual"])
        self.assertIn("00:07 недоступен",text)
        self.assertIn("00:01 · Виден фасад",text)
        self.assertIn("00:03 · Видно крышу",text)
        self.assertNotIn("00:09",text)
        self.assertNotIn("речи",text)


class ReferenceResearch(TestCase):
    subject = "Найди реальное здание вокзала по фото для 3D реконструкции в Blender"
    def test_intent(self):
        self.assertTrue(rc.exact(self.subject+" с 100% сходством"))
        self.assertFalse(rc.exact("Рендер Blender с разрешением 100%"))
        self.assertFalse(rc.applies("Проверь метрики Blender"))
        self.assertFalse(rc.applies("Сравни фотографии с выставки"))
        for q in ["без сети", "нашего проекта", "не ищи", "с паролем"]:
            with patch.object(research,"route") as called:
                self.assertIsNone(rc.preflight("x",self.subject+" "+q,lambda:True))
                called.assert_not_called()

    def test_preflight_sanitized_and_revoked(self):
        def source(q):
            n=len(search.call_args_list)
            return [dict(url=f"https://s{n}.org/p",title=f"Здание вокзала {n}",snippet="Фотографии вокзала")]
        def read(url):
            return dict(text="Здание вокзала материал",title="Фото вокзала",url=url,sha256="b"*64)
        with patch.object(research,"route",return_value=("search","здание вокзала")), \
             patch.object(research.public_search,"lookup",side_effect=source) as search, \
             patch.object(research.web_reader,"read",side_effect=read):
            report=rc.preflight("x",self.subject,lambda:True)
            self.assertEqual(report["read"],5)
            self.assertEqual(set(report["pages"][0]),{"sha256","url"})
            self.assertEqual([x.args[0] for x in search.call_args_list],
                             ["здание вокзала"]+["здание вокзала "+q for q in rc.FACETS])
            search.reset_mock()
            with self.assertRaises(ValueError):
                research.scan("здание вокзала",Mock(side_effect=[True,False]))
            self.assertEqual(search.call_count,1)
            search.reset_mock()
            with patch.object(research,"route",return_value=("search","посторонний объект")):
                self.assertIsNone(rc.preflight("x",self.subject,lambda:True))
                search.assert_not_called()

    def test_mirrors(self):
        row=dict(url="https://a.org/photo",title="Вид башни")
        copies=[row,dict(row,url="https://b.org/copy"),dict(row,url="https://a.org/photo?utm=a",title="Вид 2")]
        self.assertEqual(rc.expand("башня",copies,lambda q:[],lambda *a:[],lambda:None),[row])
