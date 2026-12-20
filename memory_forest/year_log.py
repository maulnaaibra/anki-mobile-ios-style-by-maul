""












from __future__ import annotations

import datetime as _dt

from . import presets, scene

PREFIX = "memoryForestDays."
DAILY = "daily"


def key(day: _dt.date) -> str:
    return f"{PREFIX}{day.year:04d}-{day.month:02d}"


def scenery(cfg: dict, day: _dt.date) -> str:
    ""

    which = presets.match(cfg)
    return presets.todays(cfg, day).key if which == DAILY else which


def record(col, cfg: dict, day: _dt.date, mood: dict, shown: _dt.date | None = None) -> bool:
    ""



    entry_key = key(day)
    was = _month(col, entry_key).get(str(day.day)) or {}
    now = {"s": scenery(cfg, shown or day)}
    seen = list(was.get("w") or [])
    if mood.get("source") == "real" and mood.get("weather") in scene.WEATHERS and mood["weather"] not in seen:
        seen.append(mood["weather"])
    if seen:
        now["w"] = seen
    if now == was:
        return False

    kept = _raw(col, entry_key)
    kept[str(day.day)] = dict(kept.get(str(day.day)) if isinstance(kept.get(str(day.day)), dict) else {}, **now)
    col.set_config(entry_key, kept)
    return True


def days(col, year: int) -> dict:
    ""

    out = {}
    for m in range(1, 13):
        for d, entry in sorted(_month(col, f"{PREFIX}{year:04d}-{m:02d}").items(), key=lambda kv: int(kv[0])):
            try:
                day = _dt.date(year, m, int(d))
            except ValueError:
                continue
            out[day] = {"scenery": entry["s"], "weather": list(entry.get("w") or [])}
    return out


def _raw(col, entry_key: str) -> dict:
    ""
    try:
        kept = col.get_config(entry_key, {})
    except Exception:
        return {}
    return dict(kept) if isinstance(kept, dict) else {}


def _month(col, entry_key: str) -> dict:
    ""
    out = {}
    for d, entry in _raw(col, entry_key).items():
        if not (isinstance(d, str) and d.isdigit() and 1 <= int(d) <= 31 and isinstance(entry, dict)):
            continue
        if not (isinstance(entry.get("s"), str) and entry["s"]):
            continue
        clean = {"s": entry["s"]}
        w = entry.get("w")
        if isinstance(w, list):
            w = [x for x in w if isinstance(x, str)]
            if w:
                clean["w"] = w
        out[d] = clean
    return out
