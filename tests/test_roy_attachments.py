"""Запросы к файлам через вход Роя. Только временная БД, без сети."""
import time
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import attachments as a, dialogue, file_worker, listening, rooms, vision, transport
from tests import test_roy_dialogue as fx

DOC = {"file_name":"sample.pptx","file_id":"Doc_1"}
SLIDES = "Слайд 1\nДобыча ниже плана.\n\nСлайд 2\nОтгрузка выросла на 12 процентов."
ANSWER = {"answer":"Отгрузка выросла на 12 процентов.", "id":"1","quote":"Отгрузка выросла на 12 процентов."}


class Attachments(TestCase):
    def setUp(self):
        c = self.c = fx.DialogueTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.addCleanup(listening.forget,c.db,fx.CHAT)
        c.now=int(time.time())
        c.core.chat_model.return_value="fixture:1b"
        with c.db:rooms._switch(c.bot,fx.CHAT,"talk")
        self.read=self.enterContext(patch.object(file_worker,"parse",return_value={"text":SLIDES}))
        self.infer=self.enterContext(patch.object(a.planning,"_dialog",return_value=ANSWER))
        c.api.attachment.return_value=b"synthetic"

    def tearDown(self):
        self.c.tearDown()

    def post(self,chat=fx.CHAT,actor=fx.OWNER,**extra):
        c=self.c
        c.mid+=1
        self.msg={"message_id":c.mid,"date":c.now,"from":{"id":actor,"is_bot":False},
             "chat":{"id":chat,"type":"private" if chat>0 else "supergroup"},**extra}
        c.bot.handle({"update_id":c.mid+500,"message":self.msg})
        return c.mid

    def reply(self):
        c=self.c
        self.assertTrue(dialogue.respond(c.db,c.core,c.api))
        self.assertFalse(dialogue.respond(c.db,c.core,c.api))
        c.assert_no_tasks()
        self.assertFalse(c.db.execute("SELECT 1 FROM dialogue WHERE photo_id<>''").fetchone())
        return c.db.execute("SELECT * FROM outbox ORDER BY id DESC LIMIT 1").fetchone()

    def test_long_attachment_does_not_hold_other_chats(self):
        c=self.c
        self.post(document=DOC,caption="Рой, прочитай презентацию",message_thread_id=17)
        c.send("Рой, что дальше?",message_thread_id=17)
        c.send("Рой, что дальше?",chat=fx.OWNER)
        with patch.object(dialogue,"_reply",return_value=True) as got:
            self.assertTrue(dialogue.respond(c.db,c.core,c.api,files=False))
            self.assertEqual(got.call_args.args[2]["chat"],fx.OWNER)
            with c.db:c.db.execute("DELETE FROM dialogue WHERE chat=?",(fx.OWNER,))
            self.assertFalse(dialogue.respond(c.db,c.core,c.api,files=False))
        self.assertTrue(dialogue.respond(c.db,c.core,c.api,files=True))
        self.assertFalse(dialogue.respond(c.db,c.core,c.api,files=True))
        with patch.object(dialogue,"_reply",return_value=True) as got:
            self.assertTrue(dialogue.respond(c.db,c.core,c.api,files=False))
            self.assertEqual(got.call_args.args[2]["topic"],17)

    def test_follow_up_without_name_uses_file_reader(self):
        c=self.c
        c.send("Рой",message_thread_id=10)
        self.post(document=DOC,caption="Что на слайде 2?",message_thread_id=10)
        with patch("streamxr.roy.attention.decide",return_value="reply"):
            self.assertTrue(listening.process(c.db,c.core))
        self.assertFalse(dialogue.respond(c.db,c.core,c.api,files=False))
        self.assertTrue(dialogue.respond(c.db,c.core,c.api,files=True))
        self.read.assert_called_once_with(b"synthetic",".pptx")
        c.api.photo.assert_not_called()
        result=c.db.execute("SELECT * FROM outbox ORDER BY id DESC LIMIT 1").fetchone()
        self.assertIn("Слайд 2",result["body"])
        self.assertEqual(result["topic"],10)

    def test_follow_up_same_sender_only_after_address_decision(self):
        c=self.c
        c.send("Рой")
        self.post(document=DOC)
        c.send("Изучи документ и расскажи что на слайде 2?")
        self.read.assert_not_called()
        with patch("streamxr.roy.attention.decide",return_value="reply"):
            self.assertTrue(listening.process(c.db,c.core))
        self.assertIn("Слайд 2",self.reply()["body"])
        self.read.assert_called_once_with(b"synthetic",".pptx")

    def test_outbox_delay_only_affects_one_topic(self):
        c=self.c
        with c.db:
            dialogue.send(c.db,fx.CHAT,"late 1",thread=10,mid=80)
            c.db.execute("UPDATE outbox SET due=?",(c.now+20,))
            dialogue.send(c.db,fx.CHAT,"late 2",thread=10,mid=82)
            dialogue.send(c.db,fx.CHAT,"ready",thread=11,mid=90)
        c.api.send.return_value=120
        c.bot.flush()
        self.assertEqual(c.api.send.call_args_list[0].args,(fx.CHAT,"ready"))
        self.assertEqual(c.api.send.call_count,1)
        c.now+=30
        c.bot.flush()
        self.assertEqual([x.args[1] for x in c.api.send.call_args_list],["ready","late 1","late 2"])
        c.api.send.reset_mock()

    def test_recoverable_error_does_not_hold_other_chats(self):
        c=self.c
        c.send("Рой, как дела?")
        c.send("Рой, ты тут?",chat=fx.OWNER)
        with patch.object(dialogue.conversation,"generate",side_effect=ValueError()):
            self.assertFalse(dialogue.respond(c.db,c.core,c.api))
        with patch.object(dialogue.conversation,"generate",return_value=({"subject":"general","answer":"Всё в порядке."},"")):
            self.assertTrue(dialogue.respond(c.db,c.core,c.api))
        self.assertEqual(1,c.db.execute("select count(*) from dialogue where state='queued'").fetchone()[0])
        self.assertEqual(fx.OWNER,c.db.execute("select owner from outbox").fetchone()[0])

    def test_slide_guest_same_thread(self):
        mid=self.post(actor=fx.OTHER,caption="Рой, что на слайде 2?",document=DOC,message_thread_id=15)
        result=self.reply()
        self.assertEqual((result["owner"],result["topic"],result["reply_mid"]),(fx.CHAT,15,mid))
        self.assertIn("Слайд 2",result["body"])
        self.assertIn("12 процентов",result["body"])
        self.c.api.attachment.assert_called_once_with("Doc_1",".pptx")
        self.read.assert_called_once_with(b"synthetic",".pptx")

    def test_false_claim_is_not_published(self):
        self.post(chat=fx.OWNER,document=DOC,caption="Что на слайде 2?")
        self.infer.return_value={**ANSWER,"answer":"Выручка 909 тысяч"}
        result=self.reply()
        self.assertNotIn("909",result["body"])
        self.assertIn("Слайд 2",result["body"])
        self.assertEqual(result["owner"],fx.OWNER)

    def test_invalid_and_oversize(self):
        self.post(chat=fx.OWNER,document=dict(DOC,file_size=19*1024*1024))
        self.assertIn("18 МиБ",self.reply()["body"])
        self.post(chat=fx.OWNER,document=dict(DOC,file_name="run.exe"))
        self.assertIn("Формат",self.reply()["body"])
        self.c.api.attachment.assert_not_called()

    def test_protected(self):
        self.post(chat=fx.OWNER,voice={"file_id":"A"},has_protected_content=True)
        self.reply()
        self.c.api.attachment.assert_not_called()

    def test_private_speech_with_remote_profile(self):
        self.post(chat=fx.OWNER,voice={"file_id":"voice_15"})
        self.read.return_value=dict(transcript="Запуск запланирован на май.",frames=[],duration=2,truncated=False)
        with patch.object(a.brain,"snapshot",return_value={"provider":"codex"}):
            self.assertIn("на май",self.reply()["body"])
        self.c.api.attachment.assert_called_once_with("voice_15",".oga")
        self.infer.assert_not_called()

    def test_quoted_and_revoked(self):
        self.post(document=DOC)
        self.c.send("Рой, что на слайде 2?",reply_to_message=self.msg)
        self.assertIn("12 процентов",self.reply()["body"])
        self.post(document=DOC,caption="Рой, прочитай")
        with self.c.db:rooms._switch(self.c.bot,fx.CHAT,"off")
        dialogue.respond(self.c.db,self.c.core,self.c.api)
        self.assertEqual(self.read.call_count,1)

    def test_video_frames_and_transcript(self):
        self.post(chat=fx.OWNER,video_note={"file_id":"V"})
        self.read.return_value=dict(transcript="Пример.",frames=[(63.5,b"frame")],duration=301,truncated=True)
        with patch.object(vision,"describe",return_value="Грузовик.") as see:
            result=self.reply()["body"]
        see.assert_called_once()
        self.assertIn("01:03",result)
        self.assertIn("Грузовик",result)
        self.assertIn("Пример",result)
        self.assertIn("5 минут",result)

    def test_owner_direct_clip_uses_local_file_queue_in_original_chat(self):
        c = self.c
        c.send("Рой, разбери видео https://www.python.org/demo.mp4", message_thread_id=17)
        queued=c.db.execute("SELECT photo_id,quote_kind FROM dialogue WHERE state='queued'").fetchone()
        self.assertEqual(tuple(queued),("public:clip","attachment"))
        self.read.return_value=dict(transcript="",frames=[(1.5,b"frame")],duration=3,truncated=False)
        with patch("streamxr.roy.public_clip.fetch",return_value=(b"local",".mp4")) as fetched, \
             patch.object(vision,"describe",return_value="Башня у края площадки."), \
             patch.object(a.brain,"snapshot",return_value={"provider":"codex"}):
            self.assertFalse(dialogue.respond(c.db,c.core,c.api,files=False))
            self.assertTrue(dialogue.respond(c.db,c.core,c.api,files=True))
            self.assertEqual(fetched.call_count,1)
        self.assertTrue(self.read.call_args.kwargs["local_clip"])
        target,thread,body=c.db.execute("SELECT owner,topic,body FROM outbox ORDER BY id DESC LIMIT 1").fetchone()
        self.assertEqual((target,thread),(fx.CHAT,17))
        self.assertIn("Башня",body)
        self.assertIn("00:01.5",body)
        c.api.attachment.assert_not_called()

    def test_decode_failure(self):
        self.post(chat=fx.OWNER,audio={"file_name":"t.flac","file_id":"X"})
        self.read.side_effect=ValueError("private_text")
        result=self.reply()["body"]
        self.assertNotIn("private_text",result)
        self.assertIn("Запись",result)

    def test_group_split(self):
        self.post(caption="Рой, расшифруй",voice={"file_id":"V"},message_thread_id=17)
        self.read.return_value=dict(transcript="Тест. "*1020,frames=[],duration=260,truncated=False)
        self.assertIn("часть текста",self.reply()["body"])
        lines=self.c.db.execute("select owner,topic,length(body) from outbox").fetchall()
        self.assertEqual(len(lines),3)
        self.assertTrue(all(c==fx.CHAT and t==17 and n<=1500 for c,t,n in lines))

    def test_extension_and_telegram_agree(self):
        self.assertEqual(file_worker.SUFFIXES,{"."+suffix for suffix in transport._ATTACHMENTS})
        for ext in file_worker.SUFFIXES:
            self.assertTrue(transport._attachment_path(ext).fullmatch("documents/file_34"+ext))
