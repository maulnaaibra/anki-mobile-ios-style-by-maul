""













from __future__ import annotations

import datetime as _dt
import os

from . import catalog, presets, release_notes, state
from .edition import debug_available, debug_edition, edition_presets
from .state import USER_FILES, log
from .store import load_json, save_json

NEWS_PATH = os.path.join(USER_FILES, "news.json")
NOTE_DAYS = 3
TAG_DAYS = 14

NOTE, DOT, IMPROVED = "note", "dot", "improved"

DEBUG_NOTE = "debug_note"
DEBUG_SCENERY = "debug_scenery"
DEBUG_NEWS = (
    {"needs": "", "announce": {"id": DEBUG_NOTE, "kind": NOTE, "title": "New: a test note",
                               "text": "Made up, and only here while debug is on. The button opens the About tab.",
                               "action": "Open the About tab", "opens": "about"}},
    {"needs": "scenery:bamboo", "announce": {"id": DEBUG_SCENERY, "kind": DOT}},
)

def _versions() -> list:
    return release_notes.load()


def view(cfg: dict) -> dict:
    ""


    here = set(presets.by_key())
    pretend = debug_edition(cfg)
    ships = edition_presets(pretend)
    scenery = here if ships is None else here & ships
    lands = set(catalog.entries("landscapes"))
    if ships is not None:
        lands &= {p.landscape for p in presets.FOREST_PRESETS if p.key in scenery}

    return {"scenery": scenery, "landscape": lands, "edition": {pretend} if pretend else None}


def _items(cfg: dict | None = None) -> list:
    ""

    found = [e for v in _versions() for e in release_notes.items(v)]
    if cfg is None or debug_available(cfg):
        found += list(DEBUG_NEWS)
    found = [e for e in found if isinstance(e.get("announce"), dict) and e["announce"].get("id")]
    return found if cfg is None else [e for e in found if release_notes.has(e, view(cfg))]


def _scenery(entry: dict) -> str:
    ""
    return next((n.split(":", 1)[1] for n in (entry.get("needs") or "").split() if n.startswith("scenery:")), "")


def offered(cfg: dict) -> list:
    ""
    return [dict(e["announce"], scenery=_scenery(e)) for e in _items(cfg)]



SETTINGS_SUFFIX = ":settings"
SETTING_TAG = "setting:"


def _ids(announce: dict) -> list:
    ""
    return [announce["id"]] + ([announce["id"] + SETTINGS_SUFFIX] if announce.get("settings") else [])


def _all_ids() -> list:
    return [i for e in _items() for i in _ids(e["announce"])]



_fresh_at_start: bool | None = None


def started() -> None:
    ""

    global _fresh_at_start
    _fresh_at_start = not os.path.exists(NEWS_PATH) and not load_json(state.STATE_PATH)


def _load() -> dict:
    ""


    if not os.path.exists(NEWS_PATH):
        fresh = _fresh_at_start if _fresh_at_start is not None else not load_json(state.STATE_PATH)
        record = {"seen": _all_ids() if fresh else [], "shown": {}, "tags": {}}
        if fresh:
            record["installed"] = _dt.date.today().isoformat()
        _save(record)
        return record
    record = load_json(NEWS_PATH)
    seen = record.get("seen")
    shown = record.get("shown")
    tags = record.get("tags")
    return {**({"installed": record["installed"]} if record.get("installed") else {}),
            "seen": [s for s in seen if isinstance(s, str)] if isinstance(seen, list) else [],
            "shown": shown if isinstance(shown, dict) else {},
            "tags": {k: t for k, t in tags.items() if isinstance(t, dict)} if isinstance(tags, dict) else {}}


def settling_in(days: int) -> bool:
    ""

    try:
        return (_dt.date.today() - _dt.date.fromisoformat(_load().get("installed") or "")).days < days
    except ValueError:
        return False


def _save(record: dict) -> None:
    try:
        save_json(NEWS_PATH, record)
    except OSError:
        log(f"could not save {NEWS_PATH}")


def mark_seen(ids) -> None:
    record = _load()
    known = set(_all_ids())
    new = [i for i in ids if i in known and i not in record["seen"]]
    if new:
        record["seen"] += new
        _save(record)


def note(cfg: dict, day: _dt.date, held: bool = False) -> dict | None:
    ""



    notes = [e for e in offered(cfg) if e["kind"] == NOTE]
    record = _load()
    entry = next((e for e in notes if e["id"] != DEBUG_NOTE), None)
    if entry is None:
        entry = next((e for e in notes if e["id"] == DEBUG_NOTE), None)
    if entry is None or entry["id"] in record["seen"]:
        return None
    try:
        first = _dt.date.fromisoformat(record["shown"].get(entry["id"]) or "")
    except (TypeError, ValueError):
        first = None
    if held:
        pass
    elif first is None or first > day:
        record["shown"][entry["id"]] = day.isoformat()
        _save(record)
    elif (day - first).days >= NOTE_DAYS:
        mark_seen([entry["id"]])
        return None
    return {"id": entry["id"], "title": entry.get("title", ""), "text": entry.get("text", ""), "action": entry.get("action", "")}


def _dots(cfg: dict) -> list:
    ""
    seen = set(_load()["seen"])
    return [e for e in offered(cfg) if e["kind"] == DOT and e["id"] not in seen]


def dots(cfg: dict) -> list:
    ""
    return [e["scenery"] for e in _dots(cfg) if e["scenery"]]


def _improved(cfg: dict) -> list:
    ""

    have = set(view(cfg)["scenery"])
    seen = set(_load()["seen"])
    return [e for e in offered(cfg) if e["kind"] == IMPROVED and e["id"] not in seen
            and have.intersection(e.get("sceneries") or [])]


def cog_dot(cfg: dict) -> str:
    ""

    found = _dots(cfg)
    if any(e["scenery"] for e in found) or _improved(cfg):
        return "scenery"
    return "settings" if found else ""


def cog_opens(cfg: dict) -> str:
    ""

    if cog_dot(cfg) != "settings":
        return ""
    return next((e["settings"][0] for e in _dots(cfg) if e.get("settings")), "")


def settings_opened(cfg: dict) -> list:
    ""

    found = _dots(cfg)
    if found:
        mark_seen([e["id"] for e in found])
    return [e["scenery"] for e in found if e["scenery"]]


def improved_opened(cfg: dict) -> list:
    ""


    have = view(cfg)["scenery"]
    seen = set(_load()["seen"])
    found = [e for e in offered(cfg) if e["kind"] == IMPROVED and e["id"] not in seen]
    if found:
        mark_seen([e["id"] for e in found])
    return [k for e in found for k in e.get("sceneries") or [] if k in have]


def tile_tags(cfg: dict, day: _dt.date) -> dict:
    ""



    real_new = {e["scenery"] for e in _dots(cfg) if e["id"] != DEBUG_SCENERY}
    found = dict.fromkeys(settings_opened(cfg), "new")
    for k in improved_opened(cfg):
        if k not in real_new:
            found[k] = "improved"
    keep = _keep_tags({k: {"kind": kind, "since": day.isoformat()} for k, kind in found.items()}, day)
    return {k: t.get("kind", "new") for k, t in keep.items() if not k.startswith(SETTING_TAG)}


def _keep_tags(new: dict, day: _dt.date) -> dict:
    ""

    record = _load()
    tags = dict(record["tags"], **new)
    keep = {}
    for k, t in tags.items():
        try:
            since = _dt.date.fromisoformat(t.get("since") or "")
        except (TypeError, ValueError):
            continue
        if (day - since).days < TAG_DAYS:
            keep[k] = t
    if keep != record["tags"]:
        record["tags"] = keep
        _save(record)
    return keep


def setting_tags(cfg: dict, day: _dt.date) -> list:
    ""


    seen = set(_load()["seen"])
    fresh = [e for e in offered(cfg) if e.get("settings") and e["id"] + SETTINGS_SUFFIX not in seen]
    if fresh:
        mark_seen([e["id"] + SETTINGS_SUFFIX for e in fresh])
    new = {SETTING_TAG + k: {"kind": "new", "since": day.isoformat()} for e in fresh for k in e["settings"]}
    return [k[len(SETTING_TAG):] for k in _keep_tags(new, day) if k.startswith(SETTING_TAG)]


def tried(key: str) -> None:
    ""
    record = _load()
    if key in record["tags"]:
        del record["tags"][key]
        _save(record)


def opens(news_id: str) -> str:
    ""

    return next((e["announce"].get("opens", "") for e in _items() if e["announce"]["id"] == news_id), "")


def about(cfg: dict) -> list:
    ""
    return release_notes.about(release_notes.for_edition(_versions(), view(cfg)))


def unseen(cfg: dict) -> list:
    ""
    seen = set(_load()["seen"])
    return [e for e in offered(cfg) if e["id"] not in seen]



def replay_update() -> None:
    ""


    versions = _versions()
    newest = {i for e in (release_notes.items(versions[0]) if versions else [])
              if isinstance(e.get("announce"), dict) and e["announce"].get("id") for i in _ids(e["announce"])}
    older = [i for i in _all_ids() if i not in newest] + [e["announce"]["id"] for e in DEBUG_NEWS]
    _save({"seen": older, "shown": {}})


def update_label() -> str:
    ""
    versions = [v.get("version", "") for v in _versions()[:2]]
    return f"{versions[1]} to {versions[0]}" if len(versions) == 2 else versions[0] if versions else "the newest version"


def replay_fresh() -> None:
    ""
    _save({"seen": _all_ids(), "shown": {}})

