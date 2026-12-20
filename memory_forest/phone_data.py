""










from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os

try:
    from . import catalog, scene
except ImportError:
    import catalog
    import scene


VERSION = 1

TEMP_UPLOAD_DEGREES = 3


SCHEDULE_DAYS = 14


LIVE_WEATHER_HOURS = 6

PHONE_MAX_WIDTH = 1200


DESKTOP_ONLY = ("channel", "deckId", "deckName", "highlight", "litCount", "weatherError", "news", "newDot")


SCRIPT_PREFIX = "_memory_forest-"
BOOT = "phone.js"


def bundle(scripts=None, web: str = catalog.WEB) -> str:
    ""




    parts = [os.path.join(web, rel) for rel in (catalog.core_scripts(web) if scripts is None else scripts)]
    with open(os.path.join(web, "forest.css"), encoding="utf-8") as f:
        css = f.read()
    out = ["/* Memory Forest, for the card that shows it on your phone. Written by the add-on: "
           "edits here are lost at the next sync. */",
           f"(function () {{ const s = document.createElement('style'); s.textContent = {json.dumps(css)}; "
           "document.head.appendChild(s); })();"]
    for path in parts + [os.path.join(web, BOOT)]:
        with open(path, encoding="utf-8") as f:
            out.append(f.read())
    return "\n".join(out) + "\n"


def scenery(days: list, web: str = catalog.WEB) -> list:
    ""
    out = []
    for day in days:
        out += [rel for rel in catalog.scenery_files(day.get("mood") or {}, web) if rel not in out]
    return out


def all_scenery(web: str = catalog.WEB) -> list:
    ""


    styles = []
    for rel in ("heatmap", f"{catalog.DRAFTS}/heatmap"):
        folder = os.path.join(web, rel)
        styles += [f"{rel}/{n}" for n in sorted(os.listdir(folder)) if n.endswith(".js")
                   and f"{rel}/{n}" not in catalog.SCRIPTS] if os.path.isdir(folder) else []
    return [f"{kind}/{key}.js" for kind in catalog.KINDS for key in catalog.entries(kind)
            if os.path.exists(os.path.join(web, kind, f"{key}.js"))] + styles


def part_name(rel: str, text: bytes) -> str:
    ""
    kind, key = rel[:-len(".js")].rsplit("/", 1)
    kind = kind.replace("/", "-")
    return f"{SCRIPT_PREFIX}{kind}-{key}-{hashlib.sha1(text).hexdigest()[:10]}.js"


def _hhmm(iso: str | None, fallback: _dt.time) -> str:
    ""
    try:
        when = _dt.datetime.fromisoformat(iso) if iso else None
    except ValueError:
        when = None
    if when is None:
        return fallback.strftime("%H:%M")
    return (when.astimezone() if when.tzinfo else when).strftime("%H:%M")


def schedule(cfg: dict, now: _dt.datetime, real: dict | None = None, place: dict | None = None,
             scene_name=lambda _date: {}, days: int = SCHEDULE_DAYS) -> list:
    ""



    out = []
    for i in range(days):
        date = now.date() + _dt.timedelta(days=i)
        noon = _dt.datetime.combine(date, _dt.time(12))
        mood = scene.choose_mood(cfg, noon, real if i == 0 else None, place if i == 0 else None)
        entry = {"date": date.isoformat(), "dayNumber": date.toordinal(), "mood": mood, **scene_name(date)}
        if mood.get("source") == "real":
            plain = scene.choose_mood(cfg, noon)
            entry["fallback"] = {"weather": plain["weather"], "wind": plain["wind"], "source": plain["source"]}
            entry["liveUntil"] = int((now + _dt.timedelta(hours=LIVE_WEATHER_HOURS)).timestamp() * 1000)
        out.append(entry)
    return out


def day_looks(days: list, look: dict | None, look_of) -> list:
    ""





    if look is None:
        return []
    files = list(look.get("files") or ())
    for day in days:
        own = look_of(day["mood"])
        if own != look:
            day["look"] = own
        files += [f for f in own.get("files") or () if f not in files]
    return files


def phone_payload(page: dict, cfg: dict, now: _dt.datetime, script: str, real: dict | None = None,
                  place: dict | None = None, scene_name=lambda _date: {}, parts: dict | None = None,
                  days: list | None = None) -> dict:
    ""

    data = {k: v for k, v in page.items() if k not in DESKTOP_ONLY}


    if data.get("calendar"):
        data["calendar"] = dict(data["calendar"], browse=False)



    hidden = set(data.get("hiddenVisitors") or ())
    if hidden:
        for key in ("visitors", "animalDays"):
            if isinstance(data.get(key), list):
                data[key] = [v for v in data[key] if not (isinstance(v, dict) and v.get("key") in hidden)]
    if isinstance(data.get("layout"), dict):
        data["layout"] = {"first": data["layout"].get("first", "forest")}
    data.update(
        v=VERSION,
        script=script,
        parts=parts or {},
        updated=now.isoformat(timespec="minutes"),
        inAnki=False,
        tooltips=True,
        maxWidth=PHONE_MAX_WIDTH,


        strike=dict(page["strike"], fresh=False) if page.get("strike") else None,
        days=schedule(cfg, now, real, place, scene_name) if days is None else days,
        sun={"rise": _hhmm((real or {}).get("sunrise"), scene.DEFAULT_SUNRISE),
             "set": _hhmm((real or {}).get("sunset"), scene.DEFAULT_SUNSET),
             "twilight": int(scene.TWILIGHT.total_seconds() // 60)},
    )
    return data


def encode(data: dict) -> str:
    ""

    text = json.dumps(data, ensure_ascii=True, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def same_forest(old: str, new: dict) -> bool:
    ""

    try:
        was = json.loads(old)
    except ValueError:
        return False
    if not isinstance(was, dict):
        return False

    def gist(data: dict) -> dict:


        days = [{k: v for k, v in d.items() if k != "liveUntil"} for d in data.get("days") or []]
        for d in days:
            if isinstance(d.get("mood"), dict):
                d["mood"] = {k: v for k, v in d["mood"].items() if k != "temp"}
        return dict({k: v for k, v in data.items() if k != "updated"}, days=days)

    def temp(data: dict):
        mood = ((data.get("days") or [{}])[0].get("mood") or {})
        return mood.get("temp") if isinstance(mood.get("temp"), (int, float)) else None
    def live_until(data: dict):
        until = ((data.get("days") or [{}])[0]).get("liveUntil")
        return until if isinstance(until, (int, float)) else None
    now = json.loads(encode(new))
    a, b = temp(was), temp(now)
    near = a == b or (a is not None and b is not None and abs(a - b) < TEMP_UPLOAD_DEGREES)


    held, fresh = live_until(was), live_until(now)
    expiring = held is not None and fresh is not None and held < fresh - LIVE_WEATHER_HOURS * 3600 * 1000 / 2
    return near and not expiring and gist(was) == gist(now)
