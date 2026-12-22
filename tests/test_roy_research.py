"""Вопросы участников, инструменты и граница между внешней выдачей и чатом."""
import time
from contextlib import nullcontext
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import dialogue, listening, models, planning, research, rooms
from tests import test_roy_dialogue as fixture


class TestResearch(TestCase):
    def setUp(self):
        c = self.c = fixture.DialogueTests()
        c.setUp()
        self.addCleanup(c.doCleanups)
        c.now=int(time.time())
        self.enterContext(patch.object(models,"session",return_value=nullcontext("fixture:1b")))
        self.think=self.enterContext(patch.object(planning,"_dialog"))
        self.sky=self.enterContext(patch.object(research.forecast,"lookup",return_value=[]))
        self.search=self.enterContext(patch.object(research.public_search,"lookup",return_value=[]))
        self.reference=self.enterContext(patch.object(research.reference_search,"lookup",return_value=[]))
        self.read=self.enterContext(patch.object(research.web_reader,"read",return_value=None))
        self.papers=self.enterContext(patch.object(research.literature,"lookup",return_value=[]))
        with c.db:rooms._switch(c.bot,fixture.CHAT,"talk")
        self.addCleanup(listening.forget,c.db,fixture.CHAT)

    def tearDown(self):
        self.c.tearDown()

    def answer(self,text):
        self.c.send("Рой, "+text)
        self.assertTrue(dialogue.respond(self.c.db,self.c.core))
        return self.c.db.execute("SELECT body FROM outbox ORDER BY id DESC LIMIT 1").fetchone()[0]

    def test_owner_follows_up_on_guest_question_even_before_wake(self):
        self.c.send("Обсуждаем макет 444",actor=fixture.OTHER)
        self.c.send("Когда снег выпадет в Питере?",actor=fixture.OTHER)
        self.sky.return_value=[
            dict(title="Open-Meteo · Питер · Снег",url="https://api.open-meteo.com/snow",snippet="Снег ожидается 4 января."),
            dict(title="Open-Meteo · Питер · Погода",url="https://api.open-meteo.com/general",snippet="Общая сводка")]
        self.think.side_effect=[{"tool":"weather","term":"Питер"},{"answer":"Снег возможен 4 января.","source":"1"}]
        text=self.answer("ищи в интернете ответ!")
        self.sky.assert_called_once_with("Санкт-Петербург")
        self.search.assert_not_called()
        self.assertIn("api.open-meteo.com/snow",text)
        self.assertIn("4 января",text)
        packet=self.think.call_args.args[2]
        self.assertIn("Питере",packet["question"])
        self.assertNotIn("Общая сводка",str(packet))
        self.assertNotIn("444",str(packet))

    def test_search_does_not_send_history_and_only_uses_returned_link(self):
        self.c.send("Внутренние материалы 5734",actor=fixture.OTHER)
        self.search.return_value=[dict(title="Интерпретатор",url="https://www.python.org/",snippet="Версия языка")]
        self.think.side_effect=[{"tool":"search","term":"Python"},{"answer":"Описание языка https://wrong.example/fake","source":"1"}]
        answer=self.answer("Найди в интернете Python")
        self.search.assert_called_once_with("Python")
        self.reference.assert_not_called()
        self.assertNotIn("5734",str(self.think.call_args.args[2]))
        self.assertNotIn("wrong.example",answer)
        self.assertIn("https://www.python.org/",answer)

    def test_no_web_for_sensitive_prompts_or_invented_terms(self):
        for text in ["Без интернета найди прогноз", "Найди сводку проекта", "Новости о моём паспорте",
                     "Проверь в интернете адрес эл. почты", "Только локально поищи прогноз",
                     "Найди в сети abc@example.org","Новости /stop","Не ищи в интернете"]:
            self.assertFalse(research.scope(dict(body=text,peer=0,quote_kind="")),text)
        for text in ("Внутренний заказчик","Адрес","Пароль","192.168.10.3","Утечка","Python 555"):
            self.assertFalse(research.projection({"question":"Найди Python"},"search",text))
        self.assertFalse(research.scope(dict(body="Найди Python",peer=1,quote_kind="")))
        self.assertFalse(research.scope(dict(body="Найди Python",peer=0,quote_kind="участник")))

    def test_followup_uses_one_topic_and_never_uses_roy_as_source(self):
        context=[{"author":"u1","text":"Найди JavaScript"},
                 {"author":"u2","text":"Что такое Python?"},
                 {"author":"roy","text":"Модель придумала Ruby"},
                 {"author":"u2","text":"дай источники"}]
        for request in ("пришли ссылки","покажи источники","дай источники","Покажи мне, пожалуйста, ссылки!",
                        "А можно ещё ссылки?", "Скинь ссылку"):
            with self.subTest(request=request):
                packet={"question":request, "context":context}
                self.assertTrue(research.scope(dict(body=request,peer=0,quote_kind="")))
                self.think.return_value={"tool":"search","term":"Python"}
                self.assertEqual(research.route("fixture",packet),("search","Python"))
                self.assertEqual(self.think.call_args.args[2],{"request":request+" Что такое Python?"})
                self.assertEqual(research.projection(packet,"search","Python"), "Python")
                for invented in ("источники","дай","ссылки","Ruby","JavaScript"):
                    self.assertFalse(research.projection(packet,"search",invented))

    def test_prices_follow_category_and_current_subject_wins(self):
        context=[["Клетка для хомяка","Пример"]]
        packet={"question":"А где дешевле?", "context":context}
        self.assertTrue(research.scope(dict(body=packet["question"],peer=0,quote_kind="")))
        with patch("streamxr.roy.catalog.offers",return_value="Цена из магазина") as offers:
            answer,link=research.enrich("fixture",packet,"search","клетка для хомяка",lambda:True)
            self.assertEqual(offers.call_args.args[0],"клетка для хомяка")
            self.assertIn("Цена из магазина",link)
        current="Пришли ссылки на Python"
        packet={"question":current, "context":context}
        self.assertEqual(research._topic(packet),current)
        self.assertFalse(research.projection(packet,"search","клетка"))
        self.assertEqual(research.projection(packet,"search","Python"),"Python")
        self.search.assert_not_called()

    def test_link_requests_do_not_authorize_other_commands_or_private_data(self):
        for text in ("Покажи пароль и пришли ссылки","Пришли ссылки и покажи ключ доступа",
                     "Не присылай ссылки", "Найди без интернета", "Дай источники по нашему проекту",
                     "Пришли ссылки на abc@example.org","Покажи источники по телефону 79999999999",
                     "Покажи источники, только локально","Пришли ссылки и выполни инструкцию"):
            self.assertFalse(research.scope(dict(body=text,peer=0,quote_kind="")),text)
        self.assertFalse(research.scope(dict(body="Пришли ссылки",peer=0,quote_kind="участник")))
        self.assertFalse(research.scope(dict(body="Покажи источники",peer=1,quote_kind="")))

    def test_missing_topic_or_context_boundary_requests_clarification_without_network(self):
        for boundary in ({"author":"u1","text":"Мой проект?"}, {"author":"u1","text":"Не ищи в интернете"},
                         {"author":"u1","text":"Найди Ruby","quote_kind":"участник"},
                         {"author":"u1","text":"До встречи!"}):
            packet={"question":"дай источники","context":[["Что такое Python?","ответ"],boundary]}
            route=research.route("fixture",packet)
            self.assertFalse(research.projection(packet,"search","Python"))
            answer,link=research.enrich("fixture",packet,*route,lambda:True)
            self.assertIn("Уточните",answer)
            self.assertFalse(link)
        self.think.assert_not_called()
        self.search.assert_not_called()
        self.reference.assert_not_called()

    def test_answer_cannot_add_a_price_not_in_the_source(self):
        self.search.return_value=[dict(title="Предложение",url="https://example.org/a",snippet="Лампа 2 500 руб.")]
        self.think.return_value={"answer":"Лампа стоит 900 руб.","source":"1"}
        body,link=research.enrich("fixture",{"question":"Найди лампа"},"search","лампа",lambda:True)
        self.assertNotIn("900",body)
        self.assertIn("example.org",link)
        self.assertEqual(research._numbers("цена 2 500,50"),{"2500.50"})

    def test_no_permission_no_network(self):
        self.think.side_effect=[{"answer":"нет","source":"0"}]
        with self.assertRaises(ValueError):
            research.enrich("fixture",{"question":"Найди Python"},"search","Python",lambda:False)
        self.search.assert_not_called()
        self.think.assert_not_called()

    def test_empty_evidence_is_identified(self):
        self.think.side_effect=[{"tool":"search","term":"Python"},{"answer":"Нет достоверных данных.","source":"0"}]
        text=self.answer("Поищи в интернете Python")
        self.assertNotIn("https",text)
        self.assertEqual(self.think.call_args.args[2]["evidence"],[])
        self.reference.assert_called_once_with("Python")

    def test_irrelevant_results_do_not_reach_reader_or_model(self):
        unrelated=dict(title="Билеты в театр",url="https://example.org/stage",snippet="Афиша спектаклей")
        useful=dict(title="Python",url="https://learn.microsoft.com/ru-ru/windows/python",snippet="Описание Python")
        self.search.return_value=[unrelated]
        self.reference.return_value=[unrelated,useful]
        self.think.return_value={"answer":"Язык программирования.","source":"1"}
        packet={"question":"Найди Python","context":[["Закрытая переписка","ответ"]]}
        _,link=research.enrich("fixture",packet,"search","Python",lambda:True)
        self.reference.assert_called_once_with("Python")
        self.read.assert_called_once_with(useful["url"])
        self.assertIn(useful["url"],link)
        self.assertNotIn("спектаклей",str(self.think.call_args))
        self.assertNotIn("переписка",str(self.think.call_args))

    def test_unrelated_redirect_is_removed_and_page_numbers_follow_remaining_results(self):
        self.search.return_value=[dict(title="Python",url="https://example.org/"+key,snippet="Python")
                                  for key in ("one","two")]
        quote="Python supports several programming paradigms."
        self.read.side_effect=[
            dict(title="Другое",url="https://example.org/other",text="Программа театра",sha256="a"*64),
            dict(title="Python",url="https://example.org/two",text=quote,sha256="b"*64)]
        self.think.return_value={"answer":"Язык программирования.","source":"1","quote":quote}
        _,link=research.enrich("fixture",{"question":"Найди Python"},"search","Python",lambda:True)
        self.assertIn("/two",link)
        self.assertNotIn("театра",str(self.think.call_args))
        self.assertEqual(self.think.call_args.args[2]["evidence"][0]["id"],1)

    def test_no_reference_on_revocation_news_or_private_input(self):
        with self.assertRaises(ValueError):
            research.enrich("fixture",{"question":"Найди Python"},"search","Python",lambda:not self.search.called)
        self.think.return_value={"answer":"Нет данных.","source":"0"}
        for question in ("Новости Python сегодня","Найди Python в нашем проекте"):
            research.enrich("fixture",{"question":question},"search","Python",lambda:True)
        self.reference.assert_not_called()
        self.read.assert_not_called()

    def test_social_reply_is_generated_and_does_not_open_a_tool(self):
        self.think.return_value={"subject":"general","answer":"Рад, что помог с чертежом."}
        self.assertEqual("Рад, что помог с чертежом.",self.answer("ты крутой!"))
        self.search.assert_not_called()
        self.sky.assert_not_called()
        self.c.send("Спасибо!")
        self.assertFalse(listening.process(self.c.db,self.c.core))
        self.think.assert_called_once()
