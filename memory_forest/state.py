""


from __future__ import annotations

import datetime as _dt
import os

from aqt import mw

from .store import load_json, save_json

ADDON_DIR = os.path.dirname(__file__)
USER_FILES = os.path.join(ADDON_DIR, "user_files")
STATE_PATH = os.path.join(USER_FILES, "state.json")
MODULE = mw.addonManager.addonFromModule(__name__)


MAX_WIDTH_DEFAULT, MAX_WIDTH_MIN, MAX_WIDTH_MAX = 800, 400, 2000
TEST_TREES_DEFAULT, TEST_TREES_MAX = 150, 5000






LAYOUTS = {
    "under": ("below", "below"),
    "beside": ("side", "side"),
    "one_beside": ("side", "below"),
    "above": ("above", "below"),


    "behind": ("behind", "below"),
}
LAYOUT_DEFAULT, LAYOUT_SIDES, LAYOUT_FIRST = "under", ("right", "left"), ("forest", "heatmap")



LAYOUT_BEHIND_HEAT, LAYOUT_BEHIND_HEAT_DEFAULT = ("under", "beside"), "under"




CALENDAR_WIDTHS = ("fixed", "forest", "full")
CALENDAR_FILLS = ("more", "bigger")

OFF_VALUES = (False, "false", "False", 0, "0")


def config() -> dict:
    return mw.addonManager.getConfig(MODULE) or {}


def storage_writable() -> bool:
    ""


    return os.access(USER_FILES if os.path.isdir(USER_FILES) else ADDON_DIR, os.W_OK)


def save_config(cfg: dict) -> None:
    ""

    known = mw.addonManager.addonConfigDefaults(MODULE) or {}
    mw.addonManager.writeConfig(MODULE, {k: v for k, v in cfg.items() if k in known and known[k] != v})




_settings_open = False


def settings_open() -> bool:
    return _settings_open


def set_settings_open(is_open: bool) -> None:
    global _settings_open
    _settings_open = is_open


def log(msg: str) -> None:
    print(f"[anki_forest] {msg}")


def clamp_int(value, default: int, low: int, high: int) -> int:
    ""
    try:
        return max(low, min(high, int(value)))
    except (TypeError, ValueError):
        return default


def _profile() -> str:
    ""

    return getattr(getattr(mw, "pm", None), "name", None) or "User 1"


def load_state() -> dict:
    whole = load_json(STATE_PATH)
    mine = whole.get(_profile())
    return mine if isinstance(mine, dict) else {}


def save_state(state: dict) -> None:
    try:
        whole = load_json(STATE_PATH)
        whole[_profile()] = state
        save_json(STATE_PATH, whole)
    except OSError:
        pass



_remembered: dict = {}


def remembered(name: str, key, work):
    ""

    hit = _remembered.get(name)
    if key is not None and hit and hit[0] == key:
        return hit[1]
    answer = work()
    _remembered[name] = (key, answer)
    return answer


def forget_remembered() -> None:
    _remembered.clear()




ANIMATION_VALUES = {"on": True, "off": False, "system": "system"}


def animation_mode(cfg: dict | None = None) -> str:
    ""
    value = (cfg if cfg is not None else config()).get("animations", True)
    return "system" if value == "system" else "off" if value in OFF_VALUES else "on"


def keeps_suspended(cfg: dict | None = None) -> bool:
    ""
    return (cfg if cfg is not None else config()).get("keep_suspended", True) not in OFF_VALUES




CALENDAR_VIEWS = ("timeline", "by_year", "streak")
CALENDAR_SCREENS = {"main": "calendar_main", "decks": "calendar_decks"}
CALENDAR_SHADES = ("reviews", "time", "median")


def calendar_shade(cfg: dict | None = None) -> str:
    ""
    value = (cfg if cfg is not None else config()).get("calendar_shade", "reviews")
    return value if value in CALENDAR_SHADES else "reviews"


def calendar_view(cfg: dict | None = None) -> str:
    ""


    value = (cfg if cfg is not None else config()).get("calendar", "timeline")
    return value if value in CALENDAR_VIEWS else "timeline"


def shows_on_finished(cfg: dict | None = None) -> bool:
    ""

    return (cfg if cfg is not None else config()).get("finished_decks", True) not in OFF_VALUES


def shows_record(cfg: dict | None = None) -> bool:
    ""

    return (cfg if cfg is not None else config()).get("calendar_record", True) not in OFF_VALUES


def keeps_earlier_trees(cfg: dict | None = None) -> bool:
    ""


    value = (cfg if cfg is not None else config()).get("keep_earlier_trees", False)
    return bool(value) and value not in OFF_VALUES


def streak_from_start(cfg: dict | None = None) -> bool:
    ""

    value = (cfg if cfg is not None else config()).get("streak_from_start", False)
    return bool(value) and value not in OFF_VALUES





STREAK_WEEKS = (7, 6, 5)


def hidden_visitors(cfg: dict | None = None) -> list:
    ""

    value = (cfg if cfg is not None else config()).get("hidden_visitors")
    return [k for k in value if isinstance(k, str)] if isinstance(value, list) else []


def streak_week(cfg: dict | None = None) -> int:
    ""
    value = (cfg if cfg is not None else config()).get("streak_week", 7)
    return value if value in STREAK_WEEKS and not isinstance(value, bool) else 7


def streak_week_since(cfg: dict | None = None) -> _dt.date | None:
    ""
    try:
        return _dt.date.fromisoformat(str((cfg if cfg is not None else config()).get("streak_week_since") or ""))
    except ValueError:
        return None




WEEK_START_DAYS = {"monday": 1, "sunday": 0, "saturday": 6}
WEEK_STARTS = ("system", *WEEK_START_DAYS)


def week_start(cfg: dict | None = None) -> str:
    ""
    value = (cfg if cfg is not None else config()).get("calendar_week_start", "system")
    return value if value in WEEK_STARTS else "system"


def calendar_on(screen: str, cfg: dict | None = None) -> bool:
    ""

    return (cfg if cfg is not None else config()).get(CALENDAR_SCREENS[screen], True) not in OFF_VALUES


def layout_key(cfg: dict | None = None) -> str:
    ""
    key = (cfg if cfg is not None else config()).get("layout", LAYOUT_DEFAULT)
    return key if isinstance(key, str) and key in LAYOUTS else LAYOUT_DEFAULT


def layout_side(cfg: dict | None = None) -> str:
    ""
    side = (cfg if cfg is not None else config()).get("layout_side", "right")
    return side if side in LAYOUT_SIDES else "right"


def layout_behind_heatmap(cfg: dict | None = None) -> str:
    ""
    place = (cfg if cfg is not None else config()).get("layout_behind_heatmap", LAYOUT_BEHIND_HEAT_DEFAULT)
    return place if place in LAYOUT_BEHIND_HEAT else LAYOUT_BEHIND_HEAT_DEFAULT


def layout_first(cfg: dict | None = None) -> str:
    ""

    first = (cfg if cfg is not None else config()).get("layout_first", "forest")
    return first if first in LAYOUT_FIRST else "forest"


def layout(cfg: dict | None = None, deck_screen: bool = False) -> dict:
    ""





    cfg = cfg if cfg is not None else config()
    first = layout_first(cfg)
    key = layout_key(cfg)
    if deck_screen:


        if key == "behind":
            return {"forest": "behind", "heatmap": "below", "first": first}
        return {"forest": "below", "heatmap": "below", "first": first}
    places = [layout_side(cfg) if p == "side" else p for p in LAYOUTS[key]]


    forest, heatmap = places if first == "forest" or key == "behind" else places[::-1]
    if key == "behind" and layout_behind_heatmap(cfg) == "beside":
        heatmap = layout_side(cfg)
    return {"forest": forest, "heatmap": heatmap, "first": first}


def calendar_width(cfg: dict | None = None) -> str:
    ""
    width = (cfg if cfg is not None else config()).get("calendar_width", "forest")
    return width if width in CALENDAR_WIDTHS else "forest"


def calendar_fill(cfg: dict | None = None) -> str:
    ""
    fill = (cfg if cfg is not None else config()).get("calendar_fill", "more")
    return fill if fill in CALENDAR_FILLS else "more"


def shows_on_deck_list(cfg: dict | None = None) -> bool:
    ""

    return (cfg if cfg is not None else config()).get("main_forest", True) not in OFF_VALUES
