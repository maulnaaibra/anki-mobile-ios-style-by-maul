""



from __future__ import annotations

from aqt import colors
from aqt.theme import theme_manager


OLD = {
    "FG": "TEXT_FG",
    "FG_SUBTLE": "SLIGHTLY_GREY_TEXT",
    "FG_DISABLED": "DISABLED",
    "BORDER_SUBTLE": "FAINT_BORDER",
    "BORDER_FOCUS": "FOCUS_BORDER",
    "CANVAS_CODE": "FRAME_BG",
    "CANVAS_ELEVATED": "FRAME_BG",
    "BUTTON_BG": "FRAME_BG",
}

OLDER = {"FOCUS_BORDER": "HIGHLIGHT_BG"}
OLD_RADIUS = "5px"


HINT = ("#5c5c5c", "#a3a3a3")
ERROR = ("#b42318", "#f87171")
LINK = ("#1d5fd1", "#8ab4ff")


def color(name: str) -> str:
    ""
    if hasattr(theme_manager, "var") and hasattr(colors, name):
        return theme_manager.var(getattr(colors, name))
    old = OLD[name]
    if not hasattr(colors, old):
        old = OLDER[old]
    return theme_manager.color(getattr(colors, old))


def readable(pair: tuple) -> str:
    ""
    return pair[1] if getattr(theme_manager, "night_mode", False) else pair[0]


def radius() -> str:
    ""
    try:
        from aqt import props
        return theme_manager.var(props.BORDER_RADIUS)
    except (ImportError, AttributeError):
        return OLD_RADIUS


def chevron() -> str | None:
    ""

    themed = getattr(theme_manager, "themed_icon", None)
    return themed("mdi:chevron-down") if themed else None
