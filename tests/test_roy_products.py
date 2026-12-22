"""Проверка товаров на синтетической витрине, без сети."""
import json
import unittest
from unittest.mock import patch

from streamxr.roy import products


_PATH = "/product/index/id/123/"
_URL = "https://zoozavr.ru" + _PATH
_LIST = ('<section data-product-id="123"><a href="'+_URL+'">Клетка для грызунов</a>'
         '<div data-testid="productPrice">1 250 ₽ 1 800 ₽</div></section>')


def _item(**changes):
    row={"@type":"Product","name":"Клетка для грызунов","description":"Для хомяков",
         "offers":{"@type":"Offer","price":1250,"priceCurrency":"RUB","availability":"InStock","url":_URL,**changes}}
    return '<script type="application/ld+json">'+json.dumps(row,ensure_ascii=False)+'</script>'


class ProductsTest(unittest.TestCase):
    def test_explicit_category_and_card_price(self):
        for word in ("клетка","клетку","Клетки"):
            with patch.object(products,"_get",side_effect=[_LIST+_LIST,_item()]) as get:
                self.assertEqual(products.lookup(word+" для хомяка"),
                                 [{"title":"Клетка для грызунов","url":_URL,"price":1250,"features":[]}])
                self.assertEqual(get.call_args_list[0].args[0],"/catalog/index/name/rodent_cage/")
                self.assertEqual(get.call_args.args[0],_PATH)

    def test_no_unverified_prices_or_other_species(self):
        for markup in ("", _item(price=0), _item(priceCurrency="USD"), _item(availability="OutOfStock"),
                       _item(url="https://example.org/"), _item().replace("хомяков","крыс"),
                       _item().replace("Клетка","Домик")):
            with patch.object(products,"_get",side_effect=[_LIST,markup]):
                self.assertEqual(products.lookup("клетку для хомяка"),[])

    def test_reject_secrets_and_addresses(self):
        with patch.object(products,"_get") as get:
            for value in (None,"https://example.org", "Bearer abc", "test@mail.org", "1234567890"):
                self.assertEqual(products.lookup(value),[])
            get.assert_not_called()

    def test_search_for_another_category(self):
        with patch.object(products,"_get",return_value="") as get:
            self.assertEqual(products.lookup("корм для кошек"),[])
            self.assertTrue(get.call_args.args[0].startswith("/search/results/?qt="))

    def test_feature_matching_uses_card_details_and_normalizes_inflections(self):
        photo = "Клетка для хомяка, прозрачная крышка, серый корпус, колесо, платформа, труба-туннель, домик."
        self.assertEqual(set(products.features(photo)),
                         {"прозрачный","крышка","серый","колесо","платформа","тоннель","домик"})
        self.assertEqual(products.features("с трубой, тоннелем и туннелями"), ["тоннель"])
        self.assertEqual(products.features("без домика и колеса. Поилка продаётся отдельно. Сервис."), [])
        self.assertEqual(products.features("непрозрачный, ручка на крыше, беговые колёса"), ["колесо","ручка"])
        card = _item().replace("Для хомяков","Для хомячков. С беговым колесом, домиком и миской.")
        card = card.replace("Клетка для грызунов","Двухэтажная голубая клетка для грызунов")
        with patch.object(products,"_get",side_effect=[_LIST,card]):
            item, = products.lookup("клетку для хомяка")
        self.assertEqual(set(item["features"]),{"двухэтажный","голубой","колесо","домик","миска"})
        self.assertEqual(set(products.features(photo)) & set(item["features"]), {"колесо","домик"})
