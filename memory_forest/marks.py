""




from __future__ import annotations

import datetime as _dt

KEY = "memoryForestImportantDays"

ICONS = ("pin", "exam", "trip", "birthday", "star", "heart", "done", "sick")
NAME_MAX = 40


def important_days(col) -> list:
    ""


    try:
        days = col.get_config(KEY, [])
    except Exception:
        return []
    if not isinstance(days, list):
        return []
    out = {}
    for d in days:
        mark = _mark(d)
        if mark:
            out[mark["day"]] = mark
    return [out[day] for day in sorted(out)]


def set_mark(col, day: str, icon: str = ICONS[0], name: str = "") -> None:
    ""
    if not _is_date(day):
        raise ValueError(f"not a date: {day!r}")
    mark = {"day": day, "icon": icon if icon in ICONS else ICONS[0], "name": _clean(name)}
    col.set_config(KEY, [m for m in important_days(col) if m["day"] != day] + [mark])


def unmark(col, day: str) -> None:
    ""
    col.set_config(KEY, [m for m in important_days(col) if m["day"] != day])


def _mark(d) -> dict | None:
    ""
    if _is_date(d):
        return {"day": d, "icon": ICONS[0], "name": ""}
    if isinstance(d, dict) and _is_date(d.get("day")):
        icon = d.get("icon")
        return {"day": d["day"], "icon": icon if icon in ICONS else ICONS[0], "name": _clean(d.get("name"))}
    return None


def _clean(name) -> str:
    ""
    return " ".join(str(name).split())[:NAME_MAX] if isinstance(name, str) else ""


def _is_date(day) -> bool:
    try:
        _dt.date.fromisoformat(day)
        return True
    except (TypeError, ValueError):
        return False
