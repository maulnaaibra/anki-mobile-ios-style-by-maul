""




















from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass


DAILY = "daily"
LOOK = ("environment", "landscape", "landmark", "weather", "time_of_day")
SKY = ("weather", "time_of_day")


@dataclass(frozen=True)
class Preset:
    ""

    key: str
    label: str
    environment: str
    landscape: str
    landmark: str = "none"
    weather: str = "clear"
    time: str = "day"
    note: str = ""

    season: tuple = ()

    @property
    def name(self) -> str:
        ""
        return f"preset.{self.key}"

    def values(self) -> dict:
        ""
        return {"environment": self.environment, "landscape": self.landscape,
                "landmark": self.landmark, "weather": self.weather, "time_of_day": self.time}


try:
    from . import catalog
    from .i18n import N_
except ImportError:
    import catalog
    from i18n import N_


def _month_day(text: str) -> tuple:
    month, day = (int(n) for n in text.split("-"))
    return month, day


def _season(spec: dict | None) -> tuple:
    ""

    if not spec:
        return ()
    starts, ends = _month_day(spec["from"]), _month_day(spec["to"])
    return _dt.date(int(spec["first"]), *starts), starts, ends


def _catalogue() -> tuple:
    ""
    out = []
    for env, spec in catalog.entries("envs").items():
        p = spec.get("preset")
        if p:
            out.append(Preset(p.get("key", env), p["label"], env, p["landscape"], p.get("landmark", "none"),
                              p.get("weather", "clear"), p.get("time", "day"), p.get("note", ""), _season(p.get("season"))))


    out.append(Preset("daily", N_("preset.daily"), DAILY, DAILY, DAILY, DAILY, DAILY,
                      N_("preset.daily.note")))
    return tuple(out)



FOREST_PRESETS: tuple = _catalogue()

CUSTOM = "custom"


def by_key(presets=FOREST_PRESETS) -> dict:
    return {p.key: p for p in presets}


def home_time(environment: str) -> str:
    ""

    return next((p.time for p in FOREST_PRESETS if p.environment == environment), "day")


def unlocked(preset: Preset, date) -> bool:
    ""

    if not preset.season or date is None:
        return True
    first, starts, ends = preset.season
    return date >= first and starts <= (date.month, date.day) <= ends


def available(date, presets=FOREST_PRESETS) -> tuple:
    ""
    return tuple(p for p in presets if unlocked(p, date))


def hidden_environments(date, presets=FOREST_PRESETS) -> set:
    ""
    return {p.environment for p in presets if not unlocked(p, date)} - {p.environment for p in available(date, presets)}


def surprise_turns(date, presets=FOREST_PRESETS) -> list:
    ""

    return [p for p in available(date, presets) if p.environment != DAILY]


def left_out(cfg: dict) -> set:
    ""
    keys = cfg.get("surprise_left_out") if isinstance(cfg, dict) else None
    return {k for k in keys if isinstance(k, str)} if isinstance(keys, list) else set()


def _turns(date, presets, leave_out) -> list:
    every = surprise_turns(date, presets)
    return [p for p in every if p.key not in leave_out] or every


def _season_changes(date, presets) -> list:
    ""

    days = set()
    for p in presets:
        if p.season:
            first, starts, ends = p.season
            for year in range(first.year, date.year + 1):
                days.add(_dt.date(year, *starts))
                days.add(_dt.date(year, *ends) + _dt.timedelta(days=1))
    return sorted(d for d in days if d <= date)


def of_the_day(date, presets=FOREST_PRESETS, leave_out=()) -> Preset:
    ""







    shift = 0
    for day in _season_changes(date, presets):
        before, turn = _turns(day - _dt.timedelta(days=1), presets, leave_out), _turns(day, presets, leave_out)
        if turn == before:
            continue
        yesterday = before[(day.toordinal() - 1 + shift) % len(before)]
        shift = 1 if turn[day.toordinal() % len(turn)] == yesterday and len(turn) > 1 else 0
    turn = _turns(date, presets, leave_out)
    return turn[(date.toordinal() + shift) % len(turn)]




def surprise_catalogue(cfg: dict) -> tuple:
    return FOREST_PRESETS


def todays(cfg: dict, date) -> Preset:
    ""
    return of_the_day(date, surprise_catalogue(cfg), left_out(cfg))


def in_season(date, presets=FOREST_PRESETS) -> Preset | None:
    ""
    for p in available(date, presets):
        if p.season and p.season[1] <= (date.month, date.day) <= p.season[2]:
            return p
    return None


def season_ends(preset: Preset, date) -> _dt.date:
    ""
    return _dt.date(date.year, *preset.season[2]) + _dt.timedelta(days=1)


def _before_its_week(tag: str | None, date, presets) -> bool:
    ""
    key, _, year = (tag or "").rpartition(":")
    p = by_key(presets).get(key)
    return bool(p and p.season and year.isdigit() and date < _dt.date(int(year), *p.season[1]))



SEASONS_REMEMBERED = 10


def follow_season(cfg: dict, record: dict | None, date, presets=FOREST_PRESETS, every_season: bool = False) -> tuple:
    ""









    record = record if isinstance(record, dict) else {}
    done, active = list(record.get("done") or []), record.get("active")
    look = {k: cfg.get(k) for k in LOOK}
    now = in_season(date, presets)
    tag = f"{now.key}:{date.year}" if now else None
    change = {}
    gone = set() if every_season else hidden_environments(date, presets)
    if isinstance(active, dict) and active.get("tag") != tag:

        if look == active.get("applied") or look.get("environment") in gone:
            change = dict(active.get("before") or {})
        if _before_its_week(active.get("tag"), date, presets):
            done = [t for t in done if t != active.get("tag")]
        active = None
    elif look.get("environment") in gone:
        change = apply(presets[0].key, look, presets)
    if now and tag not in done:
        before = change or look
        change = apply(now.key, before, presets)
        active = {"tag": tag, "before": before, "applied": change}
        done.append(tag)
    return change, {"done": done[-SEASONS_REMEMBERED:], "active": active}


def follows_real_sky(cfg: dict) -> bool:
    ""
    return all(cfg.get(k) == "auto" for k in SKY)


def match(cfg: dict, presets=FOREST_PRESETS) -> str:
    ""






    keys = [k for k in LOOK if not (follows_real_sky(cfg) and k in SKY)]
    for p in presets:
        values = p.values()
        if all(cfg.get(k) == values[k] for k in keys):
            return p.key
    return CUSTOM


def nearest(cfg: dict, presets=FOREST_PRESETS) -> tuple:
    ""





    keys = [k for k in LOOK if not (follows_real_sky(cfg) and k in SKY)]
    own = [p for p in presets if p.environment == cfg.get("environment")]
    best = own[0] if own else max(presets, key=lambda p: sum(cfg.get(k) == p.values()[k] for k in keys))
    return best, [k for k in keys if cfg.get(k) != best.values()[k]]


def options(presets=FOREST_PRESETS) -> list:
    ""
    return [(p.key, p.name) for p in presets] + [(CUSTOM, N_("preset.custom"))]


def apply(key: str, current: dict, presets=FOREST_PRESETS) -> dict:
    ""







    spec = by_key(presets).get(key)
    if not spec:
        return dict(current)
    values = dict(spec.values())
    if follows_real_sky(current):
        values.update(dict.fromkeys(SKY, "auto"))
    return values
