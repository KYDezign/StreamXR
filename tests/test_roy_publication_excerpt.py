"""Fictional articles only. No HTTP, local project or provider access."""
from hashlib import sha256
from unittest import TestCase
from unittest.mock import patch

from streamxr.roy import scene_photos as photos


class PublicationExcerpt(TestCase):
    target = dict(label="Лунный маяк ЛМ-12", alias="ЛМ-12")
    row = dict(url="https://fiction.example/story", title="Выдача", kind="snippet", excerpt="Заметка")
    filler = "Смотрители рассказали про устройство далёкого острова. "

    def article(self, body, captions=()):
        article = dict(title="Островное обозрение", text=body)
        with patch.object(photos.web_reader,"_extract",return_value=article):
            return photos._publication(self.row, ("text/html", b""), self.target, captions)

    def test_middle_and_tail_preserve_the_read_body_hash(self):
        for suffix in (self.filler * 70, ""):
            with self.subTest(tail=not suffix):
                body = self.filler * 85 + "Здесь строят лунный маяк ЛМ-12 на острове. " + suffix
                cleaned = photos.scene_research._clean(body,12000)
                result = self.article(body)
                fragment = result["excerpt"]
                self.assertEqual(result["kind"],"page")
                self.assertIn("ЛМ-12",fragment[:240])
                self.assertIn(fragment,cleaned)
                self.assertLessEqual(len(fragment),1600)
                self.assertEqual(result["sha256"],sha256(cleaned.encode("utf-8")).hexdigest())

    def test_actual_designation_over_an_unrelated_code_and_number(self):
        body = "Лунный маяк ЛМ-120 открыт 12 мая. " + self.filler*41 + "Установлен ЛМ-12."
        result = self.article(body)
        self.assertIn("Установлен ЛМ-12.",result["excerpt"])
        self.assertNotIn("ЛМ-120",result["excerpt"])

    def test_caption_alone_never_becomes_article_text(self):
        result = self.article(self.filler*55,["ЛМ-12 со стороны моря"])
        self.assertEqual(result["kind"],"page")
        self.assertNotIn("ЛМ-12",result["excerpt"])
        self.assertEqual(result["excerpt"],(self.filler*55)[:1600])

    def test_unrelated_or_out_of_scope_stays_a_snippet(self):
        for body in (self.filler*55+"ЛМ-120", self.filler*250+"ЛМ-12"):
            self.assertEqual(self.article(body),self.row)

    def test_short_page_preserved(self):
        body = self.filler + "На острове открыт ЛМ-12."
        self.assertEqual(self.article(body)["excerpt"],body)

    def test_long_unbroken_lead_cannot_mask_the_last_designation(self):
        body = "а"*2300 + " На острове открыт ЛМ-12."
        self.assertIn("ЛМ-12",self.article(body)["excerpt"][:240])
