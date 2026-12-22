"""Публичный прогноз Open-Meteo. На входе только выделенное название города."""

from datetime import datetime, timedelta
from http.client import HTTPException, HTTPSConnection
import json
import math
import re
from time import monotonic
from urllib.parse import urlencode, urlsplit


_LIMIT = 96 * 1024
_GEOCODE = "https://geocoding-api.open-meteo.com/v1/search?"
_FORECAST = "https://api.open-meteo.com/v1/forecast?"
_NAME = re.compile(r"[^\W\d_]+(?:[-'’ ][^\W\d_]+){0,6}")
_QUESTION = re.compile(r"\b(когда|где|какая|будет|выпадет|погода|снег|дождь|прогноз|weather|when|forecast|snow|rain)\b", re.I)


def _read(url, deadline):
    remaining = deadline - monotonic()
    if remaining <= 0:
        raise TimeoutError
    parts = urlsplit(url)
    # Только два фиксированных HTTPS-адреса, без переходов на другие узлы.
    conn = HTTPSConnection(parts.hostname, timeout=min(remaining, 4))
    try:
        conn.request("GET", parts.path + "?" + parts.query, headers={"Accept": "application/json"})
        with conn.getresponse() as response:
            if response.status != 200:
                raise ValueError("Нет данных")
            body = response.read(_LIMIT + 1)
            if len(body) > _LIMIT or monotonic() > deadline:
                raise ValueError("Лимит ответа")
            return json.loads(body)
    finally:
        conn.close()


def _number(value):
    if type(value) not in (int, float) or not math.isfinite(value):
        raise ValueError("Нет измерения")
    return value


def _snow(data, now):
    # Open-Meteo маркирует сумму осадков временем окончания часа.
    hourly = data["hourly"]
    end = now.replace(minute=0, second=0, microsecond=0)
    first = ""
    for stamp, amount in zip(hourly["time"], hourly["snowfall"], strict=True):
        hour = datetime.fromisoformat(stamp)
        if hour <= now:
            continue
        if hour != end + timedelta(hours=1) or amount is None or _number(amount) < 0:
            break
        if amount > 0 and not first:
            first = (f"Ближайшая дата и интервал со снегом — {end:%d.%m.%Y %H:%M}–"
                     f"{hour:%d.%m.%Y %H:%M}, около {amount:g} см за час.")
            if end - now >= timedelta(days=7):
                first += " Это предварительный прогноз, дата и время могут измениться."
        end = hour
    if end <= now:
        return ""
    return f"Прогноз до {end:%d.%m.%Y %H:%M}. " + (first or "Снег в этом интервале не прогнозируется.")


def lookup(city: str) -> list[dict]:
    """Вернуть факты для ответа Роя. При сбое не подменять прогноз догадкой."""
    if not isinstance(city, str) or not 2 <= len(city) <= 80 or not _NAME.fullmatch(city) or _QUESTION.search(city):
        return []
    if city.casefold() in {"питер", "питере", "спб", "санкт-петербурге", "в питере", "в санкт-петербурге"}:
        city = "Санкт-Петербург"
    elif city.casefold() in {"москве", "в москве"}:
        city = "Москва"
    deadline = monotonic() + 7
    try:
        geo = _read(_GEOCODE + urlencode({"name": city, "count": 1, "language": "ru"}), deadline)
        place = geo["results"][0]
        lat, lon = _number(place["latitude"]), _number(place["longitude"])
        if abs(lat) > 90 or abs(lon) > 180:
            return []
        location = ", ".join(filter(None, (place["name"], place.get("country"))))
        base = {"latitude": lat, "longitude": lon, "timezone": "auto", "forecast_days": 16}
        snow = {"hourly": "snowfall"}
        general = {"current": "temperature_2m", "daily": "temperature_2m_min,temperature_2m_max,precipitation_sum"}
        data = _read(_FORECAST + urlencode(base | snow | general), deadline)
        now = datetime.fromisoformat(data["current"]["time"])
        stamp = f"{location}, местное время {now:%d.%m.%Y %H:%M} ({data['timezone']}). "
        hits = []
        snow_text = _snow(data, now)
        if snow_text:
            hits.append({"title": f"Open-Meteo · {location} · Снег", "url": _FORECAST + urlencode(base | snow),
                         "snippet": stamp + snow_text})
        summary = [f"Сейчас {_number(data['current']['temperature_2m']):g} °C."]
        daily = data["daily"]
        for day, low, high, rain in list(zip(daily["time"], daily["temperature_2m_min"],
                                             daily["temperature_2m_max"], daily["precipitation_sum"], strict=True))[:3]:
            if None not in (low, high, rain):
                summary.append(f"{datetime.fromisoformat(day):%d.%m} от {_number(low):g} до {_number(high):g} °C, "
                               f"осадки {_number(rain):g} мм.")
        hits.append({"title": f"Open-Meteo · {location} · Погода", "url": _FORECAST + urlencode(base | general),
                     "snippet": stamp + " ".join(summary)})
        return hits
    except (OSError, HTTPException, KeyError, IndexError, TypeError, ValueError, OverflowError, RecursionError):
        return []
