import asyncio

import httpx

from app import weather


def test_describe_buckets():
    assert weather.describe(27, 2.0, 61) == "warm and raining, about 27°C"
    assert weather.describe(34, 0, 0) == "hot and clear, about 34°C"
    assert weather.describe(15, 0, 3) == "cold and cloudy, about 15°C"


def test_unavailable_weather_is_omitted_not_an_error(monkeypatch):
    class Down:
        def __init__(self, *a, **kw): pass
        async def __aenter__(self): return self
        async def __aexit__(self, *a): pass
        async def get(self, *a, **kw): raise httpx.ConnectTimeout("down")

    monkeypatch.setattr(weather.httpx, "AsyncClient", Down)
    monkeypatch.setattr(weather, "_cache", {})
    assert asyncio.run(weather.current("Pune")) is None
    assert asyncio.run(weather.current("Atlantis")) is None
