"""Проверка поиска Роя на искусственных RSS-лентах без сетевых обращений."""
from io import BytesIO
from datetime import datetime, timezone
from email.utils import format_datetime
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit
from xml.sax.saxutils import escape

from streamxr.roy import public_search as search


def item(title, url, snippet="Python 3 developer guide"):
    return (f"<item><title>{escape(title)}</title><link>{escape(url)}</link>"
            f"<description>{escape(snippet)}</description><pubDate>Sat, 19 Dec 2026 10:00:00 GMT</pubDate></item>")


def feed(*items, status=200, raw=None):
    data = ("<rss><channel>" + "".join(items) + "</channel></rss>").encode() if raw is None else raw
    response = BytesIO(data)
    response.status = status
    return response


class PublicSearch(TestCase):
    def setUp(self):
        mock = patch.object(search, "HTTPSConnection")
        self.connect = mock.start()
        self.addCleanup(mock.stop)
        self.client = self.connect.return_value

    def test_fixed_request_and_four_bounded_hits(self):
        query = "Python & developer guide"
        self.client.getresponse.return_value = feed(
            item("Other topic", "https://example.org/other", "Travel information"),
            item("Python casino developer", "https://example.org/spam"),
            item("<b>Python</b> developer guide", "https://example.org/main", "a" * 800),
            item("Python developer guide", "https://example.org/duplicate"),
            item("Python developer", "https://example.org/main"),
            *(item(f"Python {i}", f"https://example.org/{i}") for i in range(10)))
        hits = search.lookup(query)
        self.assertEqual(len(hits), 4)
        self.assertEqual(hits[0], {"title": "Python developer guide", "url": "https://example.org/main", "snippet": "a" * 360})
        self.assertEqual(hits[1]["title"], "Python 0")
        self.assertEqual(self.connect.call_args.args, ("www.bing.com",))
        self.assertLessEqual(self.connect.call_args.kwargs["timeout"], 5)
        method, path = self.client.request.call_args.args
        self.assertEqual(method, "GET")
        self.assertEqual(parse_qs(urlsplit(path).query), {"q": [query], "format": ["rss"]})
        self.client.request.assert_called_once()

    def test_russian_news_fallback_never_uses_html_as_evidence(self):
        link = "https://news.google.com/rss/articles/ABC_123?oc=5"
        self.client.getresponse.side_effect = [
            feed(item("Погода в Стокгольме", "https://example.org/a", "Сегодня погода")),
            feed(item("Погода в Москве", link, '<a href="https://example.org">untrusted</a>'))]
        hits = search.lookup("погода в Москве сегодня")
        self.assertEqual([h["url"] for h in hits], [link])
        self.assertIn("19 Dec 2026", hits[0]["snippet"])
        self.assertNotIn("untrusted", str(hits))
        self.assertEqual(self.connect.call_args.args, ("news.google.com",))

    def test_exact_news_headline_precedes_incidental_mention(self):
        prefix = "https://news.google.com/rss/articles/"
        self.client.getresponse.return_value = feed(item("Здание видно из космоса", prefix+"abc"),
            item("Новости космоса за неделю",prefix+"def"))
        clock=self.enterContext(patch.object(search,"datetime"))
        clock.now.return_value=datetime(2026,12,20,tzinfo=timezone.utc)
        self.assertEqual(search.lookup("новости космоса")[0]["url"], prefix + "def")

    def test_news_must_be_recent_and_dated(self):
        prefix="https://news.google.com/rss/articles/"
        old=item("Новости ИИ",prefix+"old").replace("19 Dec 2026","19 Dec 2000")
        new=item("Новости ИИ сегодня",prefix+"new").replace("Sat, 19 Dec 2026 10:00:00 GMT",
            format_datetime(datetime.now(timezone.utc),usegmt=True))
        self.client.getresponse.return_value=feed(old,new)
        data=search.lookup("новости ИИ")
        self.assertEqual([r["url"] for r in data],[prefix+"new"])
        self.assertIn("UTC",data[0]["snippet"])
        self.assertNotIn(":",data[0]["snippet"])

    def test_rejects_bad_links_and_wrong_version(self):
        bad = ["http://example.org/", "javascript:alert(1)", "https://localhost/", "https://example.local",
               "https://127.0.0.1/", "https://[::1]/", "https://[broken", "https://example.org:8080/",
               "https://bit.ly/abc", "https://example.org/%0a", "https://example.org@elsewhere.org",
               "https://example.org/redirect?url=https://elsewhere.org", "https://example.org/" + "a" * 600]
        self.client.getresponse.return_value = feed(
            *(item("Python 3.14", url) for url in bad),
            item("Python 3.11", "https://example.org/wrong"))
        self.assertEqual(search.lookup("Python 3.14"), [])

    def test_no_follow_redirect_or_parse_broken_or_excessive_feeds(self):
        for result in (feed(status=302), feed(status=202), feed(raw=b"<broken>"),
                       feed(raw=b"<!DOCTYPE rss><rss/>"), feed(raw=b"x" * (search._MAX_BYTES + 1)), TimeoutError()):
            self.client.getresponse.side_effect = [result]
            self.assertEqual(search.lookup("Python"), [])
        self.assertEqual(self.connect.call_count, 6)

    def test_rejects_multiline_private_or_oversized_input_before_network(self):
        for query in ("", None, "  ", "user@example.org", "Python\nchat", "password=dummy",
                      "a" * 241, "https://example.org/path"):
            self.assertEqual(search.lookup(query), [])
        self.connect.assert_not_called()
