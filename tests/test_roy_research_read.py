"""Подстановка страниц и подтверждений, без базы и сети."""
from hashlib import sha256
from unittest import TestCase
from unittest.mock import Mock, patch

from streamxr.roy import research


_URL = "https://docs.python.org/3/tutorial/"
_QUOTE = "Python supports several programming paradigms."
_PACKET = {"question": "Найди Python", "context": [["внутренний разговор", "закрытые сведения"]]}


def _row(i):
    return {"title": "Python", "url": f"https://www.python.org/docs/{i}", "snippet": "Описание языка"}


def _page(url, text=_QUOTE):
    return {"title": "Python", "url": url, "text": text, "sha256": sha256(text.encode()).hexdigest()}


class ReadingTest(TestCase):
    def setUp(self):
        self.read = self.enterContext(patch.object(research.web_reader, "read", side_effect=_page))
        self.search = self.enterContext(patch.object(research.public_search, "lookup", return_value=[_row(i) for i in range(4)]))
        self.science = self.enterContext(patch.object(research.literature, "lookup", return_value=[_row(1)]))
        self.think = self.enterContext(patch.object(research.planning, "_dialog",
                                       return_value={"source":"1","answer":"Поддерживает несколько парадигм.","quote":_QUOTE}))
        self.learn = Mock()
        self.learn.rank.side_effect = lambda a,q,rows: list(reversed(rows))

    def test_explicit_link_no_context_no_search(self):
        packet = {**_PACKET, "question": "Прочитай " + _URL}
        self.assertTrue(research.scope(dict(body=packet["question"],peer=0,quote_kind="")))
        route = research.route("fixture", packet)
        self.assertEqual(route, ("read",_URL))
        answer, link = research.enrich("fixture", packet, *route, lambda:True, learning=self.learn)
        self.read.assert_called_once_with(_URL)
        self.search.assert_not_called()
        self.assertIn(_URL,link)
        self.assertNotIn("внутренний", str(self.think.call_args))
        self.assertNotIn(_URL, str(self.think.call_args))
        self.learn.proof.assert_called_once_with("read","docs.python.org",_URL,_page(_URL)["sha256"],_QUOTE)

    def test_private_redirect_and_unrequested_link(self):
        doi = "https://doi.org/10.1073/pnas.2507109122"
        self.assertEqual(research.route("fixture", {"question":"Открой "+doi}), ("read",doi))
        for value in ("http://example.org", "https://localhost/", "https://127.0.0.1/", "https://x:y@example.org/",
                      _URL+"?a=2", _URL+"%3Ftoken%3Dcopy", _URL+"#secret", _URL+"login", _URL+" "+_URL):
            self.assertFalse(research.scope(dict(body="Прочитай "+value,peer=0,quote_kind="")), value)
        for prefix in ("Не открывай ", "Это мой проект ", "Без интернета "):
            self.assertFalse(research.scope(dict(body=prefix+_URL,peer=0,quote_kind="")), prefix)
        research.enrich("fixture",_PACKET,"read",_URL,lambda:True)
        self.read.assert_not_called()
        self.search.assert_not_called()

    def test_redirect_attributes_text_and_learns_original_candidate(self):
        self.read.side_effect=lambda url: _page(_URL)
        _,link=research.enrich("fixture",_PACKET,"search","Python",lambda:True,learning=self.learn)
        self.assertIn(_URL,link)
        self.learn.proof.assert_called_once_with("search","Python",_row(3)["url"],_page(_URL)["sha256"],_QUOTE)

    def test_rank_then_two_pages_proof_matches_selected_url(self):
        _,link=research.enrich("fixture",_PACKET,"search","Python",lambda:True,learning=self.learn)
        self.assertEqual([x.args[0] for x in self.read.call_args_list], [_row(3)["url"],_row(2)["url"]])
        self.assertIn(_row(3)["url"],link)
        self.assertIn("quote",self.think.call_args.args[3]["required"])
        self.assertEqual([x["kind"] for x in self.think.call_args.args[2]["evidence"]],
                         ["page","page","snippet","snippet"])
        self.learn.proof.assert_called_once_with("search","Python",_row(3)["url"],_page(_URL)["sha256"],_QUOTE)

    def test_weak_invented_or_other_page_quote_is_not_learning(self):
        self.read.side_effect=lambda url: _page(url,"Другие слова описывают совсем иной факт." if url.endswith("/2") else _QUOTE)
        for quote in ("Python", "Другие слова описывают совсем иной факт.", _QUOTE.lower(), ""):
            self.think.return_value["quote"]=quote
            _,link=research.enrich("fixture",_PACKET,"search","Python",lambda:True,learning=self.learn)
            self.assertEqual(link,"")
        self.learn.proof.assert_not_called()

    def test_scientific_metadata_is_not_page_evidence(self):
        packet={"question":"Найди научные статьи про Python"}
        self.think.side_effect=[{"tool":"search","term":"Python"},{"source":"1","answer":"Статья о языке."}]
        self.read.side_effect=lambda url:None
        route=research.route("fixture",packet)
        _,link=research.enrich("fixture",packet,*route,lambda:True,learning=self.learn)
        self.science.assert_called_once_with("Python")
        self.assertIn("Crossref",link)
        self.assertNotIn("quote",self.think.call_args.args[3]["required"])
        self.learn.proof.assert_not_called()

    def test_scientific_fallback_shows_doi_without_claiming_review(self):
        row = dict(_row(1),title="Example study",url="https://doi.org/10.1234/abcde")
        self.science.return_value=[row]
        self.think.return_value={"source":"1","answer":"Непроверенный тезис","quote":"Нет"}
        answer,link=research.enrich("fixture",_PACKET,"literature","Python",lambda:True,learning=self.learn)
        self.assertIn("Crossref",answer)
        self.assertNotIn("тезис",answer)
        self.assertIn(row["url"],link)
        self.learn.proof.assert_not_called()

    def test_passage_reaches_late_question(self):
        excerpt = "strange quasar supernova"
        data = "filler "*1250 + excerpt + " filler"*200
        fragment = research._passage(data,excerpt)
        self.assertLessEqual(len(fragment),3200)
        self.assertIn(excerpt,fragment)

    def test_revocation_after_first_read(self):
        with self.assertRaises(ValueError):
            research.enrich("fixture",_PACKET,"search","Python",lambda:not self.read.called)
        self.read.assert_called_once()
        self.think.assert_not_called()
