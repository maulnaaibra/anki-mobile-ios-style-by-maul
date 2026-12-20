""


from __future__ import annotations

import inspect
import os

from aqt import mw

from .state import USER_FILES
from .weather import WeatherCache

_weather = WeatherCache(os.path.join(USER_FILES, "weather.json"))
_refreshing = False


_redraw = None


def redraw_with(redraw) -> None:
    global _redraw
    _redraw = redraw


def _maybe_refresh(city: str) -> None:
    global _refreshing
    if _refreshing or not _weather.needs_refresh(city):
        return
    _refreshing = True

    def done(future) -> None:
        global _refreshing
        _refreshing = False
        try:
            result = future.result()
        except Exception:
            return
        if result is not None and mw.state == "deckBrowser" and _redraw:
            _redraw()



    extra = {"uses_collection": False} if "uses_collection" in inspect.signature(mw.taskman.run_in_background).parameters else {}
    mw.taskman.run_in_background(lambda: _weather.refresh(city), done, **extra)


def for_config(cfg: dict) -> tuple:
    ""


    city = (cfg.get("city") or "").strip()
    real = place = None
    error = ""
    if city and (cfg.get("weather") or "auto") == "auto":
        real, place = _weather.current(city), _weather.place(city)
        if real is None:
            error = _weather.failing(city)
        _maybe_refresh(city)
    return real, place, error


def city_problem(city: str) -> str:
    ""
    return _weather.failing(city) if city.strip() else ""
