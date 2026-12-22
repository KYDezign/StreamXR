from unittest import TestCase
from unittest.mock import patch
import json

from streamxr.roy import research as r, books


class BookSearch(TestCase):
    def setUp(self):
        self.topic="Найди в интернете книгу французского автора- Синий город"
        self.packet={"question":"Не ври, ищи!", "context":[[self.topic,"Нет подтверждения"]]}
        self.lookup=self.enterContext(patch.object(books,"_get",side_effect=self.page))
        self.generic=self.enterContext(patch.object(r.public_search,"lookup",return_value=[]))
        self.reference=self.enterContext(patch.object(r.reference_search,"lookup",return_value=[]))
        self.model=self.enterContext(patch.object(r.planning,"_dialog",return_value=dict(source="0",answer="не знаю")))
        self.read=self.enterContext(patch.object(r.web_reader,"read",return_value=None))

    def page(self,host,path,timeout):
        if host=="ast.ru":
            return ('<a class="card__title text-clip" href="/book/town-12/">Синий город</a>'
                    '<p class="card__text text-clip">Я. Смит</p>')
        if host=="www.labirint.ru":
            return ('<a href="/books/124/" class="product-card__name">Синий город</a>'
                    '<div class="product-card__author"><a href="/authors/739/" title="Я. Смит"></a></div>')
        return json.dumps(dict(docs=[dict(key="/works/OL152W",author_name=["Я. Смит"],title="Синий город")]))

    def test_followup_preserves_requested_title_even_when_model_adds_tokens(self):
        for question in ("Не ври ищи", "Не ври, ищи!", "Ищи лучше", "Попробуй ещё раз, ищи"):
            packet=dict(self.packet,question=question)
            self.assertEqual(r._topic(packet),self.topic)
            answer,link=r.enrich("test",packet,"search","Синий город Другая фамилия",lambda:True)
            self.assertIn("Я. Смит",answer)
            self.assertIn("https://ast.ru/book/town-12/",link)
            for call in self.lookup.call_args_list:
                self.assertIn(books.quote("Синий город"),call.args[1])
                self.assertNotIn(books.quote("Другая"),call.args[1])
        self.generic.assert_not_called()
        self.reference.assert_not_called()

    def test_quote_or_new_topic_never_sends_unrelated_history(self):
        for history in ([{"author":"peer","text":self.topic}],[[self.topic,""],["наш проект",""]],[]):
            packet=dict(self.packet,context=history)
            self.assertNotEqual(r._topic(packet),self.topic)
            r.enrich("test",packet,"search","Синий город",lambda:True)
        self.lookup.assert_not_called()
        q="Не ври, ищи Python"
        self.assertEqual(r._topic(dict(self.packet,question=q)),q)
        self.assertFalse(r.public("Не ищи в интернете книгу про проект"))

    def test_revocation_and_page_scope(self):
        checks=iter([True,False])
        with self.assertRaises(ValueError):
            r.enrich("test",self.packet,"search","Синий город",lambda:next(checks))
        self.lookup.assert_not_called()
        self.assertEqual(list(books._list("ast.ru",'<a class="card__title" href="/book/noauthor/">Синий город</a><div></div><p class="card__text">Другой</p>')),[])
        self.assertEqual(list(books._list("openlibrary.org",json.dumps(dict(docs=[dict(key="//host/x",title="Test",author_name=["A"])])))),[])

    def test_no_title_only_publication_or_social_promise(self):
        self.lookup.side_effect=lambda *args:json.dumps({"docs":[]})
        text,link=r.enrich("test",self.packet,"search","Синий город",lambda:True)
        self.assertIn("Синий город",text)
        self.assertFalse(link)
        self.assertTrue(self.generic.called)
        self.assertNotIn("Не нашёл доступного источника",text)

    def test_no_unrelated_news_if_catalogue_is_down(self):
        self.lookup.side_effect=OSError()
        self.generic.return_value=[dict(title="Синий город",snippet="Выставка и фильм",
                                        url="https://news.google.com/articles/123")]
        answer,link=r.enrich("test",self.packet,"search","Синий город",lambda:True)
        self.assertIn("не удалось подтвердить",answer)
        self.assertFalse(link)
        self.model.assert_not_called()

    def test_unsupported_date_or_origin_and_mismatched_title(self):
        quote="Синий город написан известным английским писателем Я. Смитом."
        self.read.return_value=dict(title="Синий город",text=quote,url="https://ast.ru/book/town-12/",sha256="0"*64)
        for extra in (" (IV век до н. э.)",", IV век",", французский автор",", 1852"):
            self.model.return_value=dict(answer="«Синий город» — Я. Смит, английский автор"+extra+".",source="1",quote=quote)
            answer,link=r.enrich("test",self.packet,"search","Синий город",lambda:True)
            self.assertNotIn(extra.strip(),answer)
            self.assertIn("Я. Смит",answer)
            self.assertIn("ast.ru",link)
            if extra.startswith(" ("):
                self.assertIn("английский",answer)
        row=dict(title="Синий город",snippet="Я. Смит")
        self.assertFalse(books.supported("«Серый город» — Я. Смит.",self.topic,row,quote))
        self.assertEqual(list(books._list("ast.ru",'<a data-class="card__title" data-href="/book/foo/">Синий город</a><p class="card__text">Я. Смит</p>')),[])

    def test_article_quote_and_author_for_selected_result(self):
        quote="Синий город написан известным английским писателем Я. Смитом."
        self.read.return_value=dict(title="Синий город",text=quote,url="https://ast.ru/book/town-12/",sha256="0"*64)
        self.model.return_value=dict(answer="«Синий город» — Я. Смит, английский автор.",source="1",quote=quote)
        answer,link=r.enrich("test",self.packet,"search","Синий город",lambda:True)
        self.assertIn("английский",answer)
        self.assertIn("ast.ru",link)
