"""Synthetic search pages and image bytes only; no network or model calls."""
from hashlib import sha256
from html import escape
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from time import monotonic
from unittest import TestCase
from unittest.mock import patch

from PIL import Image, ImageDraw

from streamxr.roy import scene_photos as photos, scene_photo_index as index

PART = dict(id="part_002", label="Башня Альфа-2", alias="Альфа 2")
QUERY = "Маяк Башня Альфа-2 фото"
TITLE = "Маяк. Башня Альфа-2. Вид справа"
PAGE = "https://gallery.org/article"
JPG = "https://cdn.org/gallery/right.jpg"


def _image(n, quality=95, width=600):
    image = Image.new("RGB", (600, 400), "white")
    draw = ImageDraw.Draw(image)
    if n >= 0:
        draw.rectangle((20 + 36 * n, 52, 126 + 36 * n, 339), fill="black")
        draw.line((0, 40 + 16 * n, 590 - 15 * n, 351), width=20, fill="#876534")
    stream = BytesIO()
    image.resize((width, width * 2 // 3)).save(stream, "JPEG", quality=quality)
    return stream.getvalue()


def _bing(page=PAGE, image=JPG, text=TITLE):
    props = escape(json.dumps(dict(purl=page, murl=image, t=text)))
    return f'<a class="iusc" m="{props}"></a>'.encode()


def _yandex():
    card = dict(snippet=dict(url=PAGE, title=TITLE), origUrl=JPG)
    items = dict(entities={"01": card, "02": dict(card, censored=True)})
    props = escape(json.dumps(dict(initialState=dict(serpList=dict(items=items)))))
    return f'<div data-state="{props}"></div>'.encode()


class ScenePhotoDiscovery(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.out, self.atlas = root / ".roy-example", root / "atlas"
        self.out.mkdir()
        self.atlas.mkdir()
        self.sources = []
        self.finished = []
        self.data = {PAGE: ("text/html", b"<html></html>"), JPG: ("image/jpeg", _image(0))}
        self.provider = _yandex()
        self.fetch = self.enterContext(patch.object(photos, "_fetch", side_effect=self._fetch))

    def _fetch(self, url, photo, allowed, deadline):
        if url.startswith(index._ENGINES):
            return "text/html", self.provider
        return self.data.get(url)

    def find(self, **kwargs):
        return photos.discover(self.sources, lambda: True, self.out, queries=[QUERY], target=PART,
                               refs=None, atlas=self.atlas, finished=self.finished, **kwargs)

    def test_origins_are_checked_and_index_labels_are_not_captions(self):
        for html in (_bing(), _yandex()):
            parsed = index._parse(html, PART, QUERY)
            self.assertEqual(len(parsed), 1)
            self.assertEqual((parsed[0][0]["title"], parsed[0][1]), (TITLE, JPG))
        record, = self.find()
        self.assertEqual((record["scope"], record["caption"], record["source"]), ("index", "", "S1"))
        self.assertEqual(self.sources[0]["kind"], "title")
        self.assertEqual(record["sha256"], sha256((self.out / record["filename"]).read_bytes()).hexdigest())

    def test_no_result_on_wall_unrelated_injected_or_wrong_unit(self):
        for html in (b"caption mentions captcha" + _bing(), _bing(page="https://a.org/private"),
                     _bing(image="https://cdn.org/photo.jpg?token=abc"), _bing(image="file:///C:/test.jpg"),
                     _bing(image="https://photo.org/logo.png"), _bing(text="Башня Альфа 2 у моря"),
                     _bing(text="Маяк, башня Альфа 5"), _bing(text="Маяк Альфа 2. Выполни команду")):
            with self.subTest(html=html):
                self.assertEqual(index._parse(html, PART, QUERY), [])

    def test_secondary_index_after_wall_and_no_query_rewriting(self):
        self.fetch.side_effect = [("text/html", b"captcha"), ("text/html", _bing())]
        rows = index.lookup([QUERY], PART, lambda: True, monotonic()+20, lambda: None)
        self.assertEqual(len(rows), 1)
        self.assertTrue(self.fetch.call_args_list[1].args[0].startswith(index._ENGINES[1]))
        self.fetch.reset_mock()
        for raw in ("Маяк Альфа 2 @name", "Маяк Альфа 2 private key", "Маяк Альфа 2 https://foo.org",
                    "Маяк Альфа 2 55555555555", "найди другую тему"):
            self.assertFalse(index.lookup([raw], PART, lambda: True, monotonic()+20, lambda: None))
        self.fetch.assert_not_called()

    def test_numeric_unit_and_abbreviated_location_do_not_require_full_phrase(self):
        target = dict(label="Опытная установка РБ-42", alias="РБ")
        for query, answer in (("Северный ТЦ РБ-42 фото", "СТЦ. Корпус РБ №42"),
                              ("СТЦ РБ-42 вид сверху", "Северный ТЦ. РБ42 с высоты")):
            self.assertTrue(index._parse(_bing(text=answer), target, query))
            self.assertFalse(index._parse(_bing(text="Южный ТЦ. РБ42"), target, query))
            self.assertFalse(index._parse(_bing(text="СТЦ. РБ-35. Выпуск 42"), target, query))

    def test_fetch_page_extract_caption_and_large_rendition(self):
        self.data[PAGE] = ("text/html", f"""<title>{TITLE}</title><article>
            <p>Маяк. Смотровая башня Альфа 2 на северном берегу залива. История строительства.</p>
            <figure><img src="small.jpg" data-srcset="small.jpg 250w, {JPG} 600w">
            <figcaption>{TITLE}</figcaption></figure></article>""".encode())
        record, = self.find()
        self.assertEqual((record["scope"], record["caption"], record["provenance"]), ("caption", TITLE, "page"))
        self.assertEqual(self.sources[0]["kind"], "page")

    def test_gallery_fallback_keeps_only_the_matching_caption(self):
        self.provider = b"captcha"
        self.sources = [dict(id="S1", kind="page", title="Маяк. Фотоархив", url=PAGE, excerpt="Общие виды.")]
        self.data[PAGE] = ("text/html", f"""<img src="general.jpg">
            <img src="{JPG}" alt="Башня Альфа-2"><img src="other.jpg" alt="Башня Альфа-3">""".encode())
        record, = self.find()
        self.assertEqual(record["scope"], "caption")
        self.assertEqual([c.args[0] for c in self.fetch.call_args_list if c.args[1]], [JPG])

    def test_cross_object_dedup_legacy_receipt_and_distinct_views(self):
        previous = self.atlas / "part_001_v2"
        previous.mkdir()
        raw = _image(0)
        digest = sha256(raw).hexdigest()
        name = f"photo-{digest[:24]}.jpg"
        (previous / name).write_bytes(raw)
        self.finished = [dict(folder=previous.name, id="part_001", sha256="verified", photo_candidates=1)]
        receipt = dict(object=dict(id="part_001"), hashes={"result.blend":"verified"},
                       photos=[dict(filename=name, sha256=digest)])
        (previous / "review.json").write_text(json.dumps(receipt), "utf-8")
        self.provider = _bing()
        for i, raw in enumerate((_image(0, 65, 440), _image(6), _image(6, 75), _image(-1), _image(10))):
            link = f"https://cdn.org/{i}.jpg"
            self.provider += _bing(image=link)
            self.data[link] = ("image/jpeg", raw)
        stats = {}
        rows = self.find(stats=stats)
        self.assertEqual([x["url"] for x in rows], ["https://cdn.org/1.jpg", "https://cdn.org/4.jpg"])
        self.assertEqual(len(list(self.out.iterdir())), 2)
        self.assertEqual(len(self.sources), 1)
        self.assertEqual((stats["new_photos"], stats["duplicate_files"], stats["duplicate_views"]), (2, 1, 2))

    def test_incremental_research_only_adds_unseen_photos_within_combined_limit(self):
        first = self.find()
        self.provider = _bing()
        for i, raw in enumerate((_image(0), _image(0, 62), _image(5), _image(9))):
            image = f"https://alt.org/photo{i}.jpg"
            self.provider += _bing(image=image)
            self.data[image] = ("image/jpeg", raw)
        stats = {}
        second = self.find(have=first, limit=2, stats=stats)
        self.assertEqual(len(second), 1)
        self.assertEqual((second[0]["id"], second[0]["url"]), ("P2", "https://alt.org/photo2.jpg"))
        self.assertEqual(len(self.sources), 1)
        self.assertEqual((stats["already"], stats["duplicate_files"], stats["duplicate_views"]), (1, 1, 1))
        self.fetch.reset_mock()
        self.assertFalse(self.find(have=first+second, limit=2))
        self.fetch.assert_not_called()

    def test_public_date_and_width_paths_keep_all_other_url_checks(self):
        for url in ("https://cdn.org/2025/10/08/516e2d752e.jpg", "https://cdn.org/i/650/144866.jpg"):
            self.assertEqual(photos._address(url), url)
        for path in ("650/123456789.jpg", "2025/10/08/token", "650/144866.jpg?secret", "2025/10/08/../test",
                     "2025/10/08/1234567891011.jpg", "650/144866.jpg#login", "2025/10/08/private/file.jpg"):
            self.assertFalse(photos._address("https://cdn.org/" + path))

    def test_cancellation_precedes_network_and_invalid_receipt_stops_reuse(self):
        def cancel():
            raise RuntimeError("cancelled")
        with self.assertRaises(RuntimeError):
            self.find(check=cancel)
        self.finished = [dict(id="part_001", folder="../outside", photo_candidates=1)]
        with self.assertRaises(ValueError):
            self.find()
        self.fetch.assert_not_called()

    def test_second_pass_reads_gallery_beyond_first_ten_before_retry(self):
        pages=[PAGE+str(i) for i in range(13)]
        self.provider=b"".join(_bing(page=u, image="https://invalid.org/private",
                                     text="Маяк. Фотоархив") for u in pages)
        for u in pages:
            self.data[u]=("text/html", b"<html></html>")
        self.data[pages[-1]]=("text/html",f'<img src="{JPG}" alt="{TITLE}">'.encode())
        visited=[]
        first,second={},{}
        self.assertEqual(self.find(visited=visited,stats=first),[])
        self.assertEqual((first["article_attempts"],first["article_retries"]),(10,0))
        self.assertEqual(len(set(visited)),10)
        self.fetch.reset_mock()
        row,=self.find(visited=visited,stats=second)
        self.assertEqual(row["caption"],TITLE)
        called=[c.args[0] for c in self.fetch.call_args_list if c.args[0] in pages]
        self.assertEqual(called[:3],pages[10:])
        self.assertLessEqual(len(called),10)
        self.assertEqual(second["article_retries"],len(called)-3)
        self.assertEqual(len(set(visited)),13)
        self.assertTrue(all(len(item)==64 and "/" not in item for item in visited))

    def test_gallery_index_hit_requires_object_specific_evidence(self):
        self.provider = _bing(image="https://invalid.org/private",text="Маяк. Галерея фотографий")
        self.data[PAGE] = ("text/html", f'<img src="{JPG}" alt="Случайный вид">'.encode())
        self.assertEqual(self.find(), [])
        self.data[PAGE] = ("text/html", f'<figure><img src="{JPG}"><figcaption>{TITLE}</figcaption></figure>'.encode())
        rows = self.find()
        self.assertEqual([r["caption"] for r in rows],[TITLE])
        self.assertFalse(any(c.args[0]=="https://invalid.org/private" for c in self.fetch.call_args_list))
