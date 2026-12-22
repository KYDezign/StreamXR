"""Synthetic Telegram evidence with real ZIP/PDF boundaries, never a service token or a user file."""
from io import BytesIO
from unittest import TestCase, skipUnless
from unittest.mock import patch
from zipfile import ZipFile
import zlib

from streamxr.roy import (attachments, chronology, document_visuals, file_worker, offer_pages,
                          recordings, research, vision, web_reader)


def _pdf(overpaint=False):
    image = zlib.compress(bytes(range(128))*96)
    stream = b"q 128 0 0 96 0 0 cm /Plate Do Q\n"+(b"0 g 10 10 24 24 re f\n" if overpaint else b"")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 128 96] /Contents 4 0 R "
        b"/Resources << /XObject << /Plate 5 0 R >> >> >>",
        b"<< /Length %d >>\nstream\n"%len(stream)+stream+b"endstream",
        b"<< /Type /XObject /Subtype /Image /ColorSpace /DeviceGray /Width 128 /Height 96 "
        b"/BitsPerComponent 8 /Filter /FlateDecode /Length %d >>\nstream\n"%len(image)+image+b"\nendstream",
    ]
    content = b"%PDF-1.4\n"
    offsets = []
    for i, block in enumerate(objects,1):
        offsets.append(len(content))
        content += b"%d 0 obj\n"%i+block+b"\nendobj\n"
    start = len(content)
    content += b"xref\n0 6\n0000000000 65535 f \n"+b"".join(b"%010d 00000 n \n"%n for n in offsets)
    return content+b"trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"%start


def _office(files):
    stream = BytesIO()
    with ZipFile(stream,'w') as archive:
        for name, body in files.items():
            archive.writestr(name, body)
    return stream.getvalue()


class DocumentReview(TestCase):
    @skipUnless(file_worker._WHEEL.is_file(),"isolated PDF reader unavailable")
    def test_scanned_pdf_only_extracts_visible_uncovered_page(self):
        result = file_worker.parse(_pdf(), ".pdf")
        label, raw = result["illustrations"][0]
        self.assertEqual(label,"Страница 1")
        self.assertTrue(raw.startswith(b"\x89PNG"))
        with self.assertRaises(ValueError):
            file_worker.parse(_pdf(overpaint=True), ".pdf")

    def test_slide_keeps_only_embedded_visible_picture(self):
        picture = document_visuals._png(64,40,1,bytes(range(64))*40)
        markup = '<sld><pic><blip embed="i"/></pic></sld>'
        links = '<Relationships><Relationship Id="i" Target="../media/image1.png"/></Relationships>'
        fixture = _office({
            "ppt/slides/slide1.xml":markup.replace("<sld>",'<sld show="0">'),
            "ppt/slides/slide2.xml":markup,
            "ppt/slides/slide3.xml":markup,
            "ppt/slides/slide4.xml":markup.replace("<pic>",'<pic><srcRect l="1000"/>'),
            "ppt/slides/_rels/slide1.xml.rels":links,
            "ppt/slides/_rels/slide2.xml.rels":links,
            "ppt/slides/_rels/slide3.xml.rels":links.replace('Id="i"','Id="i" TargetMode="External"'),
            "ppt/slides/_rels/slide4.xml.rels":links,
            "ppt/media/image1.png":picture,
        })
        result = file_worker.parse(fixture, ".pptx")
        self.assertEqual(result["illustrations"],[("Слайд 2",picture)])
        with patch.object(vision, "describe", return_value="Видимый текст — «Рост на 12 процентов»") as see, \
                patch.object(attachments.planning, "_dialog",
                             return_value={"answer":"Рост на 12 процентов","id":"1","quote":"Рост на 12 процентов"}):
            answer = attachments._illustrated(result, "fixture", "Что на слайде 2?", lambda:True)
        self.assertEqual(see.call_args.args[:2], ("fixture",picture))
        self.assertIn("Слайд 2",answer)
        self.assertIn("12 процентов",answer)

    def test_excel_real_cached_values_and_chart_no_expression(self):
        fixture = _office({
            "xl/worksheets/sheet1.xml":'<worksheet><sheetData><row><c r="A1"><f>HIDDEN()</f><v>34</v></c>'
                                       '</row></sheetData><drawing id="d"/></worksheet>',
            "xl/worksheets/_rels/sheet1.xml.rels":'<Relationships><Relationship Id="d" Target="../drawings/drawing1.xml"/></Relationships>',
            "xl/drawings/drawing1.xml":'<drawing><graphicFrame><chart id="c"/></graphicFrame></drawing>',
            "xl/drawings/_rels/drawing1.xml.rels":'<Relationships><Relationship Id="c" Target="../charts/chart1.xml"/></Relationships>',
            "xl/charts/chart1.xml":'<chart><ser><tx><v>Факт</v></tx><val><numRef><f>HIDDEN()</f>'
                                   '<numCache><pt idx="0"><v>41</v></pt></numCache></numRef></val></ser></chart>',
        })
        text = file_worker.parse(fixture, ".xlsx")["text"]
        for token in ("Лист 1", "A1 34", "Диаграмма", "Факт", "0=41"):
            self.assertIn(token,text)
        self.assertNotIn("HIDDEN",text)

    def test_ocr_revoke_and_no_number_borrowed_from_other_page(self):
        result = {"text":"Страница 1\nОтгрузили 102 вагона.\n\nСтраница 2\nОтгрузили 89 вагонов.",
                  "illustrations":[("Страница 2",b"fixture")]}
        with patch.object(vision, "describe") as see, self.assertRaises(ValueError):
            attachments._illustrated(result, "fixture", "Что на странице 2?", lambda:False)
        see.assert_not_called()
        with patch.object(attachments.planning,"_dialog",return_value={
                "answer":"102 вагона","quote":"Отгрузили 89 вагонов.","id":"2"}):
            reply = attachments._summary('fixture','Что на странице 2?',result['text'])
        self.assertNotIn("102",reply)
        self.assertIn("89",reply)

    def test_speech_segment_labels_check_duration_monotonicity_and_noise(self):
        sample = ("1\n00:00:00,000 --> 00:00:02,100\n[Music]\n\n"
                  "2\n00:00:03,250 --> 00:00:05,000\nПервая фраза.\n\n"
                  "3\n00:01:00,250 --> 00:01:04,000\nДальше.\n")
        text = recordings._timed_speech(sample, 70)
        self.assertEqual(text,"00:03.25 · Первая фраза.\n01:00.25 · Дальше.")
        self.assertFalse(recordings._timed_speech(sample,10))
        self.assertFalse(recordings._timed_speech(sample.replace("00:01:00","00:00:01"),70))


class SearchReview(TestCase):
    def test_exact_model_not_accessory_or_different_variant(self):
        name = "Кофемолка Atlas 7"
        for other in (name+" Pro",name+" Plus","Чехол для "+name,name.replace("Atlas","Other")):
            self.assertFalse(offer_pages.variant_matches(other,name,name))
        self.assertTrue(offer_pages.variant_matches(name,name,name))
        self.assertFalse(offer_pages.active(dict(validFrom="2099-01-02T10:00:00+03:00")))
        self.assertFalse(offer_pages.active(dict(priceValidUntil="2000-01-01")))
        self.assertTrue(offer_pages.active(dict(validThrough="2099-01-01")))

    def test_no_price_leak_from_variant_or_search_snippet(self):
        query, wrong = "кофемолка Atlas 7", "Кофемолка Atlas 7 Pro"
        url = "https://shop.example.org/p/2"
        rows = [dict(title=wrong, snippet=wrong+" 12 рублей", url=url)]
        page = dict(url=url, title=wrong, text=wrong, sha256="d"*64, offer=dict(name=wrong,kopecks=1200))
        with patch("streamxr.roy.catalog.offers",return_value=""), \
                patch.object(research.public_search, "lookup", return_value=rows), \
                patch.object(research.web_reader, "read", side_effect=[page,None]), \
                patch.object(research.planning,"_dialog",side_effect=AssertionError):
            packet = {"question":"Где купить "+query+"?"}
            first, link = research.enrich("fixture",packet,"search",query,lambda:True)
            self.assertIn(wrong,first)
            self.assertIn(url,link)
            fallback, _ = research.enrich("fixture",packet,"search",query,lambda:True)
            self.assertNotIn("12",first+fallback)
            self.assertIn("подтвердить",fallback)

    def test_conflicting_primary_text_never_becomes_a_verified_quotation(self):
        quote = "Срок ремонта проекта Atlas составляет 12 часов."
        pages = [dict(url=f"https://shop.example.org/{i}", title="Atlas", text=quote.replace("12",str(i)),
                      sha256="a"*64) for i in (12,15)]
        rows = [dict(url=p["url"], title="Atlas", snippet=p["text"]) for p in pages]
        with patch.object(research.public_search,"lookup",return_value=rows), \
                patch.object(research.web_reader,"read",side_effect=pages), \
                patch.object(research.planning,"_dialog",return_value=dict(source="1",quote=quote,answer="12 часов.")):
            answer, link = research.enrich("fixture", {"question":"Найди Atlas"}, "search", "Atlas",lambda:True)
        self.assertIn("разные значения",answer)
        for page in pages:
            self.assertIn(page["url"],link)

    def test_publication_date_distinct_from_event(self):
        body = ('<head><meta property="article:published_time" content="2025-01-11T08:13:00Z"/></head>'
                '<main>Опубликовано 11 января 2025 года. В 1991 году состоялось открытие выставки.</main>')
        p = web_reader._extract(body.encode(),"text/html","https://museum.example.org/show")
        self.assertEqual(p['published'],"2025-01-11")
        self.assertEqual([x[-1] for x in chronology._records([p])], [["1991"]])
