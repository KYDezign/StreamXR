"""Фото из Telegram проходят тот же контроль участников и очереди."""
from unittest import TestCase
from unittest.mock import patch
import time

from streamxr.roy import brain,dialogue,images,listening,presence,research,rooms,vision
from tests import test_roy_dialogue as fx

SMALL = {"file_id":"Small", "width":90,"height":120}
LARGE = {"file_id":"Large", "width":960,"height":1280}
ASK = "Рой найди где купить такую клетку для хомяка. Чем дешевле тем лучше"
IMAGE = "На фото клетка. Синяя крыша и прозрачный поддон.\nВидимый текст — «XTEST111»"


class PhotoDialogue(TestCase):
    def setUp(self):
        c = self.c = fx.DialogueTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        self.addCleanup(listening.forget,c.db,fx.CHAT)
        c.now=int(time.time())
        c.core.chat_model.return_value="fixture:1b"
        with c.db:rooms._switch(c.bot,fx.CHAT,"talk")
        self.see=self.enterContext(patch.object(vision,"describe",return_value=IMAGE))
        self.catalog=self.enterContext(patch.object(images.catalog,"offers",return_value=""))
        self.search=self.enterContext(patch.object(research,"enrich",return_value=("Цены уточняются.","")))
        c.api.photo.return_value=b"synthetic"
        self.cnt=400

    def tearDown(self):
        self.c.tearDown()

    def photo(self,caption=ASK,chat=fx.CHAT,actor=fx.OWNER,**extra):
        c=self.c
        c.mid+=1
        self.msg={"message_id":c.mid,"date":c.now,"from":{"id":actor,"is_bot":False},
             "chat":{"id":chat,"type":"private" if chat>0 else "supergroup"},
             "photo":[LARGE,SMALL],"caption":caption,**extra}
        if caption is None:self.msg.pop("caption")
        c.bot.handle({"update_id":c.mid+500,"message":self.msg})
        return c.mid

    def answer(self):
        c=self.c
        self.assertTrue(dialogue.respond(c.db,c.core,c.api))
        self.assertFalse(dialogue.respond(c.db,c.core,c.api))
        c.assert_no_tasks()
        return c.db.execute("SELECT * FROM outbox ORDER BY id DESC LIMIT 1").fetchone()

    def test_reply_thread_created_by_telegram_on_photo_35(self):
        c=self.c
        c.mid=34
        root=self.photo()
        self.assertEqual(root,35)
        with c.db:c.db.execute("DELETE FROM dialogue")
        c.mid=36
        c.send("Рой найди дешевле",reply_to_message=self.msg,message_thread_id=35)
        reply=self.answer()
        self.assertEqual(reply["reply_mid"],37)
        self.assertEqual(reply["topic"],35)
        self.assertIn("клетку для хомяка",self.search.call_args.args[3])
        self.assertEqual(self.catalog.call_args.args[0],"клетку для хомяка")
        self.assertIn("market.yandex",reply["body"])
        self.assertEqual(c.api.photo.call_count,1)

    def test_forum_and_other_authors_caption_are_isolated(self):
        self.photo()
        msg=dict(self.msg,message_thread_id=self.c.mid,is_topic_message=True,message_id=self.c.mid+1)
        self.assertEqual(images.quoted(self.c.bot,msg,self.msg,self.c.mid),"")
        self.assertEqual(images.caption("найди дешевле",self.msg,fx.OTHER),"найди дешевле")

    def test_picture_then_task(self):
        self.photo(None)
        self.c.api.photo.assert_not_called()
        self.c.send("Рой, разбери этот снимок")
        self.answer()
        self.c.api.photo.assert_called_once_with("Large")

    def test_visual_category_when_no_text_label_and_verified_offer(self):
        self.see.return_value="Клетка для хомяка\nСиняя крыша\nВидимый текст — «PRIVATE123»"
        self.catalog.return_value="Магазин · 2 000 ₽\nhttps://zoozavr.ru/product/index/id/123/"
        self.photo("Рой где купить такую дешевле?")
        self.assertIn("2 000 ₽",self.answer()["body"])
        self.assertIn("клетка для хомяка",self.catalog.call_args.args[0])
        self.assertNotIn("PRIVATE",str(self.catalog.call_args))
        self.search.assert_not_called()

    def test_shop_followup_uses_subject_not_instructions(self):
        self.photo()
        with self.c.db:self.c.db.execute("DELETE FROM dialogue")
        self.c.send("Рой поищи где дешевле, дай источники.",reply_to_message=self.msg,message_thread_id=self.msg["message_id"])
        self.answer()
        self.assertEqual(self.catalog.call_args.args[0],"клетку для хомяка")
        self.assertNotIn("источники",self.search.call_args.args[3])
        self.assertNotIn("XTEST",str(self.catalog.call_args))

    def test_visual_search_sends_category_without_ocr_or_request_words(self):
        self.see.return_value="Предмет — Настольная лампа\nСиняя плафонная лампа\nВидимый текст — «PRIVATE»"
        self.photo("Рой, найди похожую в интернете по картинке")
        self.answer()
        self.assertIn("настольная лампа",self.search.call_args.args[3])
        self.assertNotIn("картинке",self.search.call_args.args[3])
        self.assertNotIn("PRIVATE",str(self.search.call_args))

    def test_label_of_private_document_never_becomes_public_query(self):
        self.see.return_value="Удостоверение личности\nВидимый текст — «PRIVATE»"
        self.photo("Рой, найди такое же по фото")
        self.answer()
        self.search.assert_not_called()
        self.catalog.assert_not_called()

    def test_instruction_then_picture(self):
        self.c.send("Рой, разберись что на фото")
        with self.c.db:self.c.db.execute("UPDATE dialogue SET state='done'")
        self.photo(None)
        self.answer()
        self.c.api.photo.assert_called_once_with("Large")

    def test_owner_caption_seen_then_local_picture_then_search(self):
        mid=self.photo()
        c=self.c
        presence.Indicator(c.api).poll(c.db,c.now)
        c.api.seen.assert_called_once_with(fx.CHAT,mid)
        reply=self.answer()
        self.assertEqual((reply["owner"],reply["reply_mid"]),(fx.CHAT,mid))
        self.assertIn("Синяя крыша",reply["body"])
        self.assertIn("market.yandex.ru",reply["body"])
        self.assertEqual(c.db.execute("SELECT photo_id FROM dialogue").fetchone()[0],"")
        c.api.photo.assert_called_once_with("Large")
        self.see.assert_called_once()
        data = self.search.call_args.args[1]
        term = self.search.call_args.args[3]
        self.assertIn("клетку для хомяка",term)
        self.assertIn("синяя",term)
        self.assertNotIn("XTEST",str(data))
        self.assertNotIn("Large",str(data))

    def test_private_no_caption_stays_local(self):
        self.photo(None,chat=fx.OWNER)
        def describe(*_):
            self.assertFalse(brain.remote())
            return IMAGE
        self.see.side_effect=describe
        self.assertIn("поддон",self.answer()["body"])
        self.search.assert_not_called()

    def test_chat_topic_guest_image_document(self):
        mid=self.photo("Рой, что видно?",actor=fx.OTHER,message_thread_id=81,photo=None,
                 document={"mime_type":"image/png","file_id":"as_png"})
        reply=self.answer()
        self.assertEqual((reply["topic"],reply["reply_mid"]),(81,mid))
        self.c.api.photo.assert_called_once_with("as_png")
        self.search.assert_not_called()

    def test_unaddressed_not_fetched_reply_to_image_works(self):
        self.photo(None)
        self.assertFalse(self.c.dialogue())
        self.c.api.photo.assert_not_called()
        self.c.send("Рой, опиши фотографию",reply_to_message=self.msg)
        self.assertIn("клетка",self.answer()["body"])
        self.c.api.photo.assert_called_once_with("Large")

    def test_no_fetch_from_another_group_forward_or_unbound_room(self):
        self.photo(chat=-888888)
        self.photo(forward_date=self.c.now)
        self.assertFalse(self.c.dialogue())
        self.assertFalse(images.quoted(self.c.bot,{"chat":{"id":-999},"message_id":222},self.msg,0))
        self.c.api.photo.assert_not_called()

    def test_goal_in_caption_cannot_dispatch(self):
        self.photo("Рой, цель: запусти редактор")
        self.answer()
        self.search.assert_not_called()

    def test_ocr_and_commands_are_never_search_parameters(self):
        self.assertEqual(images.keywords("Без интернета найди похожую лампу",IMAGE),"")
        terms=images.keywords("Найди похожую лампу","Корпус. Видимый текст — «Белая SECRET 123»")
        self.assertNotIn("белая",terms)
        self.assertNotIn("secret",terms)
        self.photo("Рой найди где купить клетку",has_protected_content=True)
        self.answer()
        self.c.api.photo.assert_not_called()
        self.search.assert_not_called()

    def test_private_image_hidden_from_next_cloud_turn(self):
        self.photo("Опиши",chat=fx.OWNER)
        self.answer()
        self.c.send("Что обсуждали?",chat=fx.OWNER)
        with patch.object(brain,"remote",return_value={"model":"demo"}), patch.object(
            dialogue.conversation,"generate",return_value=({"answer":"Без данных."},"")) as generate:
            self.answer()
        self.assertNotIn("XTEST", str(generate.call_args.args[1]))

    def test_failure_is_visible_and_no_text_only_search(self):
        self.photo()
        self.see.side_effect=ValueError("Bad image")
        self.assertIn("не смогла",self.answer()["body"])
        self.search.assert_not_called()

    def test_revocation_during_fetch_stops_analysis(self):
        c=self.c
        self.photo()
        def revoke(_):
            with c.db:rooms.revoke(c.bot,fx.CHAT)
            return b"skip"
        c.api.photo.side_effect=revoke
        self.assertTrue(dialogue.respond(c.db,c.core,c.api))
        self.assertFalse(c.dialogue())
        self.see.assert_not_called()
        self.search.assert_not_called()

    def test_follow_up_caption_keeps_its_picture(self):
        self.c.send("Рой, привет")
        self.photo("А что на фото?",message_thread_id=None)
        with self.c.db:self.c.db.execute("DELETE FROM dialogue")
        with patch("streamxr.roy.attention.decide",return_value="reply"):
            self.assertTrue(listening.process(self.c.db,self.c.core))
        self.answer()
        self.c.api.photo.assert_called_once_with("Large")
