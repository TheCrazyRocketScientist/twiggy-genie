"""Current weather per city for Genie's suggestions (bonus). Open-Meteo needs no key; only city coordinates are
sent. Cached per city per hour so the system prompt stays identical (and prefix-cacheable) within the hour."""

import time

import httpx

CITY_COORDS = {"Bengaluru": (12.968, 77.587), "Chennai": (13.069, 80.275), "Delhi": (28.622, 77.215),
               "Hyderabad": (17.389, 78.48), "Mumbai": (19.059, 72.878), "Pune": (18.512, 73.874)}
_cache: dict[str, tuple[int, str]] = {}  # city -> (hour bucket, description)


def describe(temp_c: float, rain_mm: float, code: int) -> str:
    sky = "raining" if rain_mm > 0.1 or 51 <= code <= 99 else "cloudy" if code in (2, 3, 45, 48) else "clear"
    feel = "hot" if temp_c >= 32 else "warm" if temp_c >= 25 else "mild" if temp_c >= 18 else "cold"
    return f"{feel} and {sky}, about {round(temp_c)}°C"


async def current(city: str) -> str | None:
    """A short description such as "warm and raining, about 27°C", or None if unknown or unavailable."""
    if city not in CITY_COORDS:
        return None
    hour = int(time.time() // 3600)
    if city in _cache and _cache[city][0] == hour:
        return _cache[city][1]
    lat, lng = CITY_COORDS[city]
    try:
        async with httpx.AsyncClient(timeout=2) as http:
            r = await http.get("https://api.open-meteo.com/v1/forecast", params={
                "latitude": lat, "longitude": lng, "current": "temperature_2m,precipitation,weather_code"})
            c = r.raise_for_status().json()["current"]
        text = describe(c["temperature_2m"], c["precipitation"], c["weather_code"])
    except (httpx.HTTPError, KeyError, ValueError):
        return None  # suggestions just won't mention the weather
    _cache[city] = (hour, text)
    return text
