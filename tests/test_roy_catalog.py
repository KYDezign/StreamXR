from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import catalog, research


class CatalogTests(TestCase):
    def setUp(self):
        self.items=[{"price":p,"url":f"https://zoozavr.ru/product/index/id/{i}/",
                     "title":f"Клетка для хомяка №{i}"} for i,p in enumerate((2530.5,1200,1100,3800))]
        self.source=self.enterContext(patch("streamxr.roy.products.lookup",return_value=self.items))

    def test_prices_track_original_items(self):
        answer=catalog.offers("клетку для хомяка",lambda:True)
        self.assertIn("1 100 ₽ · Клетка для хомяка №2\n"+self.items[2]["url"],answer)
        self.assertIn("2 530,5 ₽",answer)
        self.assertNotIn("3 800",answer)
        self.assertLess(answer.index("1 100"),answer.index("1 200"))

    def test_visual_match_beats_cheapest_wrong_item(self):
        self.items[0]["features"]=["колесо","домик"]
        self.items[2]["features"]=["крышка"]
        text=catalog.offers("клетку для хомяка",lambda:True,"Прозрачная крышка, колесо, домик и труба-туннель.")
        self.assertIn(self.items[0]["url"],text)
        self.assertNotIn(self.items[2]["url"],text)
        self.assertIn("Нет подтверждения",text)

    def test_no_price_injection(self):
        for item in self.items:item["url"]="https://example.com/product/"
        self.assertFalse(catalog.offers("клетку для хомяка",lambda:True))

    def test_revoke(self):
        self.assertFalse(catalog.offers("клетку для хомяка",lambda:False))
        self.source.assert_not_called()

    def test_search_does_not_invent_prices(self):
        q = "Где купить клетку для хомяка?"
        answer,link=research.enrich("fixture",{"question":q},"search","клетку для хомяка",lambda:True)
        self.assertIn("клетку для хомяка",answer)
        self.assertIn("1 100 ₽",link)
        self.assertIn(self.items[2]["url"],link)
