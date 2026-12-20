""


from __future__ import annotations

import datetime as _dt
import os

from . import events, presets
from .edition import debug_available
from .state import USER_FILES, config, log, save_config, storage_writable
from .store import load_json, save_json


SEASON_PATH = os.path.join(USER_FILES, "season.json")


def today(cfg: dict | None = None) -> _dt.date:
    ""


    cfg = config() if cfg is None else cfg
    day = _dt.date.today()
    if not debug_available(cfg):
        return day
    try:
        day = _dt.date.fromisoformat(cfg.get("debug_date") or "") or day
    except (TypeError, ValueError):
        pass
    if cfg.get("test_forest"):
        day += _dt.timedelta(days=events.timeline_days(events.timeline_steps(cfg.get("debug_timeline")))[0])
    return day


def offer_day(cfg: dict | None = None) -> _dt.date | None:
    ""


    cfg = config() if cfg is None else cfg
    if debug_available(cfg) and not (cfg.get("debug_date") or ""):
        return None
    return today(cfg)


def follow_season(cfg: dict, day: _dt.date | None = None) -> dict:
    ""



    day = day or today(cfg)
    writable = storage_writable()
    record = load_json(SEASON_PATH)
    change, kept = presets.follow_season(cfg, record, day, every_season=offer_day(cfg) is None)
    if writable and kept != record:
        try:
            save_json(SEASON_PATH, kept)
        except OSError:
            log(f"could not save {SEASON_PATH}")
    if change and any(cfg.get(k) != v for k, v in change.items()):
        cfg = dict(cfg, **change)
        if writable:
            save_config(cfg)
    return cfg


def forget_seasons() -> None:
    ""
    try:
        save_json(SEASON_PATH, {})
    except OSError:
        log(f"could not save {SEASON_PATH}")


def season_returns(cfg: dict, today: _dt.date) -> _dt.date | None:
    ""
    active = load_json(SEASON_PATH).get("active")
    now = presets.in_season(today)
    if not (now and isinstance(active, dict) and active.get("tag") == f"{now.key}:{today.year}"):
        return None
    if {k: cfg.get(k) for k in presets.LOOK} != active.get("applied") or active.get("before") == active.get("applied"):
        return None
    return presets.season_ends(now, today)
