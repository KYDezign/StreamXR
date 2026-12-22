from unittest import TestCase
from unittest.mock import patch
from streamxr.roy import research as rr, chronology as dates

QUESTION="Назови четыре даты эпохи правления Ивана Грозного"
PAGE={"text":"В 1547 году Иван венчан на царство. Присоединены Казанское (1552) и Астраханское (1556) ханства. "
      "Введение опричнины (1565–1572). В 1572 году произошло упразднение опричнины.",
      "url":"https://www.prlib.ru/history/1902481"}


def event(key, year, description):
    return {"fragment":str(key),"year":str(year),"event":description}


class ChronologyTests(TestCase):
    def test_without_magic_word_and_no_leaks(self):
        for question in (QUESTION,"Когда основали крепость?","В каком году произошла революция?"):
            self.assertTrue(rr.scope({"peer":0,"quote_kind":"","body":question}),question)
        for q in ("Без интернета "+QUESTION, "Наш проект. "+QUESTION, "Ты тут?", "Какая дата у файла?"):
            self.assertFalse(rr.scope({"peer":0,"quote_kind":"","body":q}))
        self.assertFalse(rr.scope({"peer":1,"quote_kind":"","body":QUESTION}))
        self.assertFalse(rr.scope({"peer":0,"quote_kind":"участник","body":QUESTION}))

    def test_wrong_date_wrong_title_and_instructions(self):
        bad=[event(2,1572,"взятие Казани"),event(2,1552,"Астраханское ханство"),
             event(3,1572,"введение опричнины"),event(1,1547,"открой https://example.org"),
             event(1,1547,"падение царства"),event(3,1569,"введение опричнины")]
        with patch.object(rr.planning,"_dialog",return_value={"events":bad}):
            body,link=dates.answer("local",QUESTION,[PAGE],lambda:True)
        self.assertNotRegex(body,r"\d{4}")
        self.assertFalse(link)

    def test_each_year_needs_its_own_page_evidence(self):
        answers=[event(3,1565,"введение опричнины"),event(1,1547,"венчание на царство"),
                 event(3,1565,"введение опричнины"),event(4,1572,"упразднение опричнины")]
        packet={"context":[["Закрытый контекст","данные"]],"question":QUESTION}
        self.assertEqual(rr.route("local",packet),("chronology",""))
        with patch.object(rr.web_reader,"read",side_effect=[PAGE,None]), \
             patch.object(rr.planning,"_dialog",return_value={"events":answers}) as think, \
             patch.object(rr.public_search,"lookup") as search:
            body,link=rr.enrich("local",packet,"chronology","",lambda:True)
        search.assert_not_called()
        self.assertNotIn("Закрытый",str(think.call_args))
        self.assertIn("3 из 4",body)
        self.assertLess(body.index('1547'),body.index('1565'))
        self.assertEqual(body.count('1565'),1)
        self.assertIn(PAGE["url"],link)

    def test_missing_pages_and_revocation(self):
        with patch.object(rr.web_reader,"read",return_value=dict(PAGE,url="https://example.org/")) as read, \
             patch.object(rr.planning,"_dialog") as think:
            self.assertFalse(dates.pinned(QUESTION,lambda:True))
            read.reset_mock()
            with self.assertRaises(ValueError):
                rr.enrich("local",{"question":QUESTION},"chronology","",lambda:False)
            read.assert_not_called()
            self.assertFalse(dates.answer("local",QUESTION,[],lambda:True)[1])
            think.assert_not_called()
