""






from __future__ import annotations

import datetime as _dt
import hashlib

try:
    from . import catalog
    from . import presets as presets_mod
    from .i18n import N_
except ImportError:
    import catalog
    import presets as presets_mod
    from i18n import N_



WEATHER_LABELS = {"clear": N_("scene.clear"), "cloudy": N_("scene.cloudy"), "fog": N_("scene.fog"), "rain": N_("scene.rain"),
                  "storm": N_("scene.thunderstorm"), "snow": N_("scene.snow"), "deep_winter": N_("scene.deep_winter"),
                  "after_rain": N_("scene.after_the_rain")}
TIME_LABELS = {"dawn": N_("scene.dawn"), "day": N_("scene.day"), "golden_hour": N_("scene.golden_hour"), "dusk": N_("scene.dusk"),
               "night": N_("scene.night")}
WEATHERS = tuple(WEATHER_LABELS)
TIMES = tuple(TIME_LABELS)




ENVIRONMENTS = catalog.labels("envs")
LANDSCAPES = catalog.labels("landscapes")
LANDMARKS = catalog.labels("landmarks")

SYNODIC_MONTH = 29.530588853
KNOWN_NEW_MOON = _dt.datetime(2000, 1, 6, 18, 14, tzinfo=_dt.timezone.utc)

DEFAULT_SUNRISE = _dt.time(6, 30)
DEFAULT_SUNSET = _dt.time(19, 0)


TWILIGHT = _dt.timedelta(minutes=60)


WIND_CHANCE = 0.3


METEOR_SHOWER_STREAKS = (100, 200, 365, 500, 730, 1000)
PERSEIDS = (8, 12)

DAYS_PER_YEAR = 365


def _roll(date: _dt.date, salt: str) -> float:
    ""
    h = hashlib.sha1(f"{date.isoformat()}|{salt}".encode()).digest()
    return int.from_bytes(h[:4], "big") / 2**32


def moon_phase(when: _dt.datetime) -> float:
    ""
    if when.tzinfo is None:
        when = when.astimezone()
    days = (when - KNOWN_NEW_MOON).total_seconds() / 86400
    return (days / SYNODIC_MONTH) % 1.0


def time_of_day(now: _dt.datetime, sunrise: _dt.datetime | None = None, sunset: _dt.datetime | None = None) -> str:
    sunrise = sunrise or _dt.datetime.combine(now.date(), DEFAULT_SUNRISE)
    sunset = sunset or _dt.datetime.combine(now.date(), DEFAULT_SUNSET)
    if sunrise - TWILIGHT <= now < sunrise + TWILIGHT:
        return "dawn"
    if sunset - TWILIGHT <= now < sunset + TWILIGHT:
        return "dusk"
    if sunset - 2 * TWILIGHT <= now < sunset - TWILIGHT:
        return "golden_hour"
    if sunrise + TWILIGHT <= now < sunset - TWILIGHT:
        return "day"
    return "night"


def _parse_iso(iso: str | None) -> _dt.datetime | None:
    try:
        return _dt.datetime.fromisoformat(iso) if iso else None
    except ValueError:
        return None


def preset_weather(cfg: dict, today, base) -> str:
    ""

    spec = presets_mod.by_key().get(presets_mod.match(cfg))
    weather = spec.weather if spec else base.weather
    if weather == presets_mod.DAILY:
        weather = today.weather
    return weather if weather in WEATHERS else base.weather


def choose_mood(cfg: dict, now: _dt.datetime, real: dict | None = None, place: dict | None = None) -> dict:
    ""



    date = now.date()
    today, base = presets_mod.todays(cfg, date), presets_mod.FOREST_PRESETS[0]

    def setting(key: str, attr: str) -> str:
        value = cfg.get(key) or getattr(base, attr)
        return getattr(today, attr) if value == presets_mod.DAILY else value

    env_cfg, weather_cfg, time_cfg = setting("environment", "environment"), setting("weather", "weather"), setting("time_of_day", "time")
    landscape, landmark = setting("landscape", "landscape"), setting("landmark", "landmark")

    clock, sunrise, sunset, polar = now, None, None, None
    use_real = real is not None and weather_cfg == "auto"
    if use_real:


        sunrise, sunset = _parse_iso(real.get("sunrise")), _parse_iso(real.get("sunset"))
        polar = real.get("polar")
        if sunrise and sunset and sunrise.tzinfo:
            clock = (now if now.tzinfo else now.astimezone()).astimezone(_dt.timezone.utc)

            noon = sunrise + (sunset - sunrise) / 2
            moved = _dt.timedelta(days=round((clock - noon) / _dt.timedelta(days=1)))
            sunrise, sunset = sunrise + moved, sunset + moved
        else:
            sunrise = sunset = None

    if weather_cfg in WEATHERS:
        weather, source = weather_cfg, "manual"
    elif use_real:
        weather, source = real["weather"], "real"
    else:

        weather, source = preset_weather(cfg, today, base), "preset"

    if time_cfg in TIMES:
        time = time_cfg
    elif polar:
        time = "day" if polar == "day" else "night"
    else:
        time = time_of_day(clock, sunrise, sunset)

    environment = env_cfg if env_cfg in ENVIRONMENTS else base.environment

    windy = bool(real.get("windy")) if use_real else (weather in ("cloudy", "rain", "storm") and _roll(date, "wind") < WIND_CHANCE)
    if landscape not in LANDSCAPES:
        landscape = base.landscape
    if landmark not in LANDMARKS:
        landmark = base.landmark



    home = presets_mod.home_time(environment)
    mood = {"time": time, "home": home, "clock": time_cfg not in TIMES, "weather": weather, "special": environment, "wind": windy,
            "environment": environment, "landscape": landscape, "landmark": landmark,
            "moon": round(moon_phase(now), 3), "source": source}
    if use_real:
        mood["temp"] = real.get("temp")
        mood["city"] = (place or {}).get("name")
    return mood


def events(stats: dict, today: _dt.date, new_ancient: bool = False) -> list:
    ""
    out = []
    streak = stats.get("streak", 0)
    if streak in METEOR_SHOWER_STREAKS or (today.month, today.day) == PERSEIDS:
        out.append("meteor_shower")
    age = stats.get("forest_age", 0)
    if age and age % DAYS_PER_YEAR == 0:
        out.append("harvest_moon")
    if new_ancient:
        out.append("new_ancient")
    return out
