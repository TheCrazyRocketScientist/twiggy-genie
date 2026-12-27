"""Current weather per city for Genie's suggestions (bonus). Open-Meteo needs no key; only city coordinates are
sent. Cached per city per hour so the system prompt stays identical (and prefix-cacheable) within the hour."""

import time

import httpx

from app.constants import LOCALITIES

_cache: dict[str, tuple[int, dict | None]] = {}  # city -> (hour bucket, conditions or None if unavailable)


def conditions(temp_c: float, rain_mm: float, code: int) -> dict:
    sky = "raining" if rain_mm > 0.1 or 51 <= code <= 99 else "cloudy" if code in (2, 3, 45, 48) else "clear"
    feel = "hot" if temp_c >= 32 else "warm" if temp_c >= 25 else "mild" if temp_c >= 18 else "cold"
    return {"feel": feel, "sky": sky, "temp_c": round(temp_c)}


def describe(temp_c: float, rain_mm: float, code: int) -> str:
    c = conditions(temp_c, rain_mm, code)
    return f"{c['feel']} and {c['sky']}, about {c['temp_c']}°C"


async def current(city: str) -> str | None:
    """A short description such as "warm and raining, about 27°C", or None if unknown or unavailable."""
    c = await current_conditions(city)
    return f"{c['feel']} and {c['sky']}, about {c['temp_c']}°C" if c else None


async def current_conditions(city: str) -> dict | None:
    """{"feel", "sky", "temp_c"} for the city now, or None if unknown or unavailable."""
    if city not in LOCALITIES:
        return None
    hour = int(time.time() // 3600)
    if city in _cache and _cache[city][0] == hour:
        return _cache[city][1]
    lat, lng = LOCALITIES[city]["City Centre"]
    try:
        async with httpx.AsyncClient(timeout=2) as http:
            r = await http.get("https://api.open-meteo.com/v1/forecast", params={
                "latitude": lat, "longitude": lng, "current": "temperature_2m,precipitation,weather_code"})
            c = r.raise_for_status().json()["current"]
        now = conditions(c["temperature_2m"], c["precipitation"], c["weather_code"])
    except (httpx.HTTPError, KeyError, ValueError):
        now = None  # suggestions just won't mention the weather; cached so an outage isn't retried every turn
    _cache[city] = (hour, now)
    return now
