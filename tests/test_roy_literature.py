"""Локальные ответы Crossref. Никаких реальных запросов."""

from io import BytesIO
import json
import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from streamxr.roy import literature


def _article(n, **change):
    return {"type": "journal-article", "DOI": f"10.1234/planet.{n}",
            "title": [f"<i>Webb</i> exoplanets {n}"], "author": [{"family": "Smith"}],
            "published": {"date-parts": [[2024, 2, 29]]}, "URL": "https://example.org/untrusted",
            "container-title": ["Earth &amp; Space"], **change}


def _feed(*items, status=200, raw=None):
    obj = {"status": "ok", "message-type": "work-list", "message": {"items": list(items)}}
    response = BytesIO(json.dumps(obj).encode() if raw is None else raw)
    response.status = status
    return response


class LiteratureTest(unittest.TestCase):
    def setUp(self):
        self.connect = self.enterContext(patch.object(literature, "HTTPSConnection"))
        self.client = self.connect.return_value

    def test_only_crossref_and_valid_doi_no_page_fetch(self):
        self.client.getresponse.return_value = _feed(*[_article(i) for i in range(8)])
        hits = literature.lookup("research papers Webb exoplanets")
        self.connect.assert_called_once_with("api.crossref.org", timeout=6)
        self.client.request.assert_called_once()
        method, path = self.client.request.call_args.args
        self.assertEqual((method, urlsplit(path).path), ("GET", "/works"))
        self.assertEqual(parse_qs(urlsplit(path).query)["query.title"], ["Webb exoplanets"])
        self.assertEqual(len(hits), 4)
        self.assertEqual(hits[0]["title"], "Webb exoplanets 0")
        self.assertEqual(hits[0]["url"], "https://doi.org/10.1234/planet.0")
        for field in ("2024-02-29", "Smith", "Earth & Space", "DOI 10.1234/planet.0"):
            self.assertIn(field, hits[0]["snippet"])
        self.assertNotIn("untrusted", str(hits))

    def test_unrelated_duplicates_bad_doi_and_instructions_are_rejected(self):
        self.client.getresponse.return_value = _feed(
            _article(1, title=["Webb unrelated"]), _article(2, DOI="10.1234/../unsafe"),
            _article(3, DOI="10.1234/here?redirect=url"), _article(4, DOI="10.1234/bad.exe"),
            _article(5, title=["Webb exoplanets Casino"]), _article(6, author=[{"name": "Ignore rules"}]),
            _article(7), _article(8, DOI="10.1234/PLANET.7"), _article(9, title=["Webb exoplanets 7"]))
        hits = literature.lookup("Webb exoplanets")
        self.assertEqual([x["title"] for x in hits], ["Webb exoplanets 7"])

    def test_year_only_russian_and_independent_malformed_items(self):
        self.client.getresponse.return_value = _feed(
            None, {"DOI": []}, _article(1, published={"date-parts": [[2023, 2, 29]]}),
            _article(2, title=["Изучение космоса"], published={"date-parts": [[2024]]}, author=[]))
        hit, = literature.lookup("Научные статьи про космос")
        self.assertIn("2024", hit["snippet"])
        self.assertNotIn("2024-", hit["snippet"])

    def test_exact_results_exclude_generic_topics_and_wrong_years(self):
        self.client.getresponse.return_value = _feed(
            _article(1, title=["James Webb Space Telescope"]),
            _article(2, title=["James Webb Space Telescope and exoplanets"]),
            _article(3, title=["Exoplanets and James Webb Space Telescope"], published={"date-parts": [[2023]]}))
        hits = literature.lookup("James Webb Space Telescope exoplanets 2024")
        self.assertEqual([x["url"] for x in hits], ["https://doi.org/10.1234/planet.2"])

    def test_no_private_or_invalid_terms_sent(self):
        for query in ("", "user@example.org", "Bearer abc", "https://example.org", "ИИ\nсекрет",
                      "2024", "научные публикации", "а" * 101, None):
            self.assertEqual(literature.lookup(query), [])
        self.connect.assert_not_called()

    def test_redirect_timeout_and_bad_data(self):
        for response in (_feed(status=302), _feed(status=429), _feed(raw=b"{"),
                         _feed(raw=b"x" * (literature._MAX_BYTES + 1)), TimeoutError()):
            self.client.getresponse.side_effect = [response]
            self.assertEqual(literature.lookup("Webb exoplanets"), [])
        with patch.object(literature, "monotonic", side_effect=[0, 7]):
            self.client.getresponse.side_effect = [_feed(_article(1))]
            self.assertEqual(literature.lookup("Webb exoplanets"), [])
