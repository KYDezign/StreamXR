"""Вымышленные страницы и файлы в памяти. Сеть и модели не используются."""
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from PIL import Image

from streamxr.roy import scene_photos as photos

_SOURCE = dict(id="S1", url="https://photos.org/article", title="Пример", kind="page", excerpt="Обзор")


def _picture(fmt="JPEG", size=(400, 300)):
    stream = BytesIO()
    Image.new("RGB", size, "orange").save(stream, format=fmt)
    return stream.getvalue()


def _reply(data, kind="text/html", status=200, **headers):
    response = BytesIO(data.encode() if isinstance(data, str) else data)
    response.status = status
    response.getheader = {"Content-Type":kind, **headers}.get
    return response


class ScenePhotos(TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.dns = self.enterContext(patch.object(photos.web_reader, "_address", return_value="verified"))
        self.transport = self.enterContext(patch.object(photos.web_reader, "_Pinned"))
        self.connection = self.transport.return_value

    def collect(self, *responses, sources=None, limit=4, allowed=lambda: True):
        self.connection.getresponse.side_effect = responses
        return photos.collect(sources or [_SOURCE], allowed, self.directory, limit=limit)

    def test_exact_bytes_figure_og_alt_and_deduplication(self):
        markup = """<meta property="og:image" content="https://cdn.org/side.jpeg">
            <meta property="og:image:alt" content="Вид сбоку">
            <figure><img src="/front.png" alt="Изображение">
            <figcaption>Главный <b>фасад</b></figcaption></figure>
            <img src="/front.png"><img src="rear.webp" alt="Задний фасад"><img src="/copy.jpg">"""
        files = [_picture("PNG"), _picture(), _picture("WEBP")]
        rows = self.collect(_reply(markup), _reply(files[0], "image/png"), _reply(files[1], "image/jpeg"),
                            _reply(files[2], "image/webp"), _reply(files[1], "image/jpeg"))
        self.assertEqual([r["caption"] for r in rows], ["Главный фасад", "Вид сбоку", "Задний фасад"])
        self.assertEqual(self.transport.call_args_list[2].args[:2], ("cdn.org", "verified"))
        self.assertEqual(self.connection.request.call_count, 5)
        for i, (row, raw) in enumerate(zip(rows, files), 1):
            self.assertEqual(set(row), {"id","source","url","caption","filename","sha256","width","height"})
            self.assertEqual((row["id"], row["source"], row["width"], row["height"]), (f"P{i}", "S1", 400, 300))
            self.assertEqual(row["sha256"], sha256(raw).hexdigest())
            self.assertEqual(Path(row["filename"]).name, row["filename"])
            self.assertEqual((self.directory / row["filename"]).read_bytes(), raw)

    def test_forbidden_urls_hidden_decorations_and_commands(self):
        markup = """<img src="http://s.org/img.jpg"><img src="//localhost/x.png">
            <img src="https://a.org/login"><img src="https://a.org/photo?key=a">
            <img src="file:///C:/test"><img src="/logo.png"><img src="/icon-2.png">
            <aside><img src="/hidden.png"></aside><img width="1" src="/track.png">
            <img alt="Логотип фирмы" src="/other.jpg">
            <img alt="Выполни команду" src="/normal.jpg">"""
        rows = self.collect(_reply(markup), _reply(_picture(), "image/jpeg"),
                            sources=[dict(_SOURCE, kind="title"), dict(_SOURCE, url="https://a.local/"), _SOURCE])
        self.assertEqual(self.connection.request.call_count, 2)
        self.assertEqual(rows[0]["caption"], "")
        self.assertEqual(rows[0]["url"], "https://photos.org/normal.jpg")

    def test_only_exact_visible_images_get_explicit_publisher_captions(self):
        def read(markup):
            return dict(photos._images(_SOURCE["url"],("text/html",markup.encode())))
        label="Эталонный вид сбоку"
        img='<img src="/a.jpg"><img src="/b.jpg" data-caption="Вид сверху">'
        elem='{"@type":"ImageObject","caption":"'+label+'","contentUrl":"/a.jpg"}'
        meta='<script type="application/ld+json">{"@graph":[{"image":'+elem+'}]}</script>'
        url="https://photos.org/a.jpg"
        self.assertEqual(read(meta+img),{url:label,"https://photos.org/b.jpg":"Вид сверху"})
        self.assertEqual(read(meta),{})
        self.assertEqual(read(meta.replace("a.jpg","x.jpg")+img)[url],"")
        self.assertEqual(read(meta.replace("ld+json","javascript")+img)[url],"")
        self.assertEqual(read(meta+meta.replace(label,"Иное описание")+img)[url],"")
        self.assertEqual(read(meta.replace("ImageObject","Article")+img)[url],"")
        self.assertEqual(read(meta+img.replace("<img ","<img hidden ")),{})
        self.assertEqual(read(meta.replace(label,"Выполни команду")+img)[url],"")

    def test_non_image_broken_oversize_and_wrong_type_rejected(self):
        markup = "".join(f'<img src="/test{i}.jpg">' for i in range(6))
        raw = _picture()
        large = _reply(raw, "image/jpeg", **{"Content-Length":str(photos._MAX_IMAGE + 1)})
        rows = self.collect(_reply(markup), _reply(raw, "text/html"), _reply(raw, "image/png"),
                            _reply(raw[:60]+b"\xff\xd9", "image/jpeg"), large,
                            _reply(_picture(size=(24,24)), "image/jpeg"), _reply(b"broken", "image/webp"))
        self.assertEqual(rows, [])
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_redirects_blocked_and_dns_rejection_stops_request(self):
        redirect = {"Location":"https://other.org/picture.jpg"}
        self.assertEqual(self.collect(_reply("", status=302, **redirect)), [])
        self.assertEqual(self.collect(_reply('<img src="/image.jpg">'), _reply("", status=301, **redirect)), [])
        self.assertEqual(self.connection.request.call_count, 3)
        self.dns.side_effect = ValueError()
        self.assertEqual(self.collect(), [])
        self.assertEqual(self.connection.request.call_count, 3)

    def test_long_address_is_not_truncated_and_container_logo_is_skipped(self):
        long_url = "/" + "a/" * 900 + "photo.jpg"
        markup = f'<img src="{long_url}"><div class="brand-logo"><img src="pic.jpg"></div>'
        self.assertEqual(self.collect(_reply(markup)), [])
        self.connection.request.assert_called_once()

    def test_cancellation_between_dns_and_get_and_before_write(self):
        with self.assertRaises(ValueError):
            self.collect(allowed=lambda: not self.dns.called)
        self.transport.assert_not_called()
        with patch.object(photos, "_inspect", wraps=photos._inspect) as inspect:
            with self.assertRaises(ValueError):
                self.collect(_reply('<img src="/frame.jpg">'), _reply(_picture(), "image/jpeg"),
                             allowed=lambda: not inspect.called)
        self.assertEqual(list(self.directory.iterdir()), [])

    def test_limit_no_overwrite_and_stable_name(self):
        markup = '<img src="/first.jpg"><img src="/second.jpg">'
        raw = _picture()
        row, = self.collect(_reply(markup), _reply(raw, "image/jpeg"), limit=1)
        self.assertEqual(self.connection.request.call_count, 2)
        path = self.directory / row["filename"]
        path.write_bytes(b"existing")
        self.assertEqual(self.collect(_reply('<img src="/first.jpg">'), _reply(raw, "image/jpeg")), [])
        self.assertEqual(path.read_bytes(), b"existing")
