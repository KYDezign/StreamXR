"""Проверки погоды Роя на локальных ответах без сети и профиля."""

import unittest
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from streamxr.roy import forecast


_GEO = {"results": [{"name": "Санкт-Петербург", "country": "Россия",
                     "latitude": 59.93863, "longitude": 30.31413}]}


def _data(amounts):
    return {
        "timezone": "Europe/Moscow",
        "current": {"time": "2026-12-21T22:15", "temperature_2m": -1},
        "hourly": {"time": ["2026-12-21T22:00", "2026-12-21T23:00", "2026-12-22T00:00"],
                   "snowfall": amounts},
        "daily": {"time": ["2026-12-21", "2026-12-22"], "temperature_2m_min": [-5, -4],
                  "temperature_2m_max": [1, 0], "precipitation_sum": [0.2, 1.5]},
    }


class ForecastTest(unittest.TestCase):
    def test_snow_interval_crosses_midnight(self):
        with patch.object(forecast, "_read", side_effect=[_GEO, _data([3, 0, 0.6])]) as read:
            snow, general = forecast.lookup("Питере")
        self.assertIn("21.12.2026 23:00–22.12.2026 00:00", snow["snippet"])
        self.assertIn("0.6 см", snow["snippet"])
        self.assertIn("22.12 от -4 до 0 °C", general["snippet"])
        self.assertNotEqual(snow["url"], general["url"])
        for hit in (snow, general):
            self.assertEqual(set(hit), {"title", "url", "snippet"})
            self.assertTrue(hit["url"].startswith("https://api.open-meteo.com/v1/forecast?"))
            self.assertIn("21.12.2026 22:15 (Europe/Moscow)", hit["snippet"])
        query = parse_qs(urlsplit(read.call_args_list[0].args[0]).query)
        self.assertEqual(query["name"], ["Санкт-Петербург"])
        self.assertEqual(read.call_count, 2)

    def test_past_snow_and_gaps_do_not_extend_forecast(self):
        with patch.object(forecast, "_read", side_effect=[_GEO, _data([5, 0, None])]):
            snow, _ = forecast.lookup("Санкт-Петербург")
        self.assertIn("до 21.12.2026 23:00", snow["snippet"])
        self.assertIn("не прогнозируется", snow["snippet"])
        with patch.object(forecast, "_read", side_effect=[_GEO, _data([0, None, 2])]):
            hits = forecast.lookup("Санкт-Петербург")
        self.assertEqual(len(hits), 1)
        self.assertIn("Погода", hits[0]["title"])

    def test_city_only(self):
        with patch.object(forecast, "_read") as read:
            for value in (None, "", "а" * 81, "Когда снег выпадет в Питере", "в Питере?", "token=abc",
                          "https://example.org", "Москва\nпривет", "город 123", "mail@example.org"):
                self.assertEqual(forecast.lookup(value), [])
            read.assert_not_called()
        for raw, city in (("Питер", "Санкт-Петербург"), ("в Питере", "Санкт-Петербург"),
                          ("Санкт-Петербурге", "Санкт-Петербург"), ("Москве", "Москва"),
                          ("New York", "New York"), ("Ростов-на-Дону", "Ростов-на-Дону")):
            with patch.object(forecast, "_read", return_value={"results": []}) as read:
                self.assertEqual(forecast.lookup(raw), [])
                self.assertEqual(parse_qs(urlsplit(read.call_args.args[0]).query)["name"], [city])

    def test_no_fabricated_answer_on_error(self):
        for problem in (TimeoutError(), ValueError(), {}, None, _data([False]), _data([0, 2])):
            with patch.object(forecast, "_read", side_effect=[_GEO, problem]):
                self.assertEqual(forecast.lookup("Питер"), [])

    def test_reject_redirects_and_oversized_data(self):
        with patch.object(forecast, "HTTPSConnection") as https:
            conn = https.return_value
            response = conn.getresponse.return_value.__enter__.return_value
            response.status = 302
            self.assertEqual(forecast.lookup("Питер"), [])
            response.read.assert_not_called()
            https.assert_called_once_with("geocoding-api.open-meteo.com", timeout=4)
            response.status = 200
            response.read.return_value = b" " * (forecast._LIMIT + 1)
            self.assertEqual(forecast.lookup("Питер"), [])
            response.read.assert_called_once_with(forecast._LIMIT + 1)
            self.assertEqual(conn.close.call_count, 2)
