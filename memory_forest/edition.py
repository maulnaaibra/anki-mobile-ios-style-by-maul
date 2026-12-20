""



from __future__ import annotations

import json
import os

from . import i18n, presets
from .state import ADDON_DIR, config


PLUS_PACKAGE, PLUS_NAME, DEV_PACKAGE = "memory_forest_plus", "Memory Forest Plus", "anki_forest"


def manifest(folder: str = ADDON_DIR) -> dict:
    ""
    try:
        with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def is_plus() -> bool:
    ""
    pretend = debug_edition()
    if pretend:
        return pretend == "plus"
    return manifest().get("package") == PLUS_PACKAGE


def is_plus_folder(folder: str, meta=None) -> bool:
    ""

    names = (os.path.basename(folder.rstrip(os.sep)), manifest(folder).get("package"), getattr(meta, "provided_name", None))
    return PLUS_PACKAGE in names or PLUS_NAME in names


def debug_available(cfg: dict | None = None) -> bool:
    ""

    cfg = config() if cfg is None else cfg
    return bool(cfg.get("debug", False)) and os.path.exists(os.path.join(ADDON_DIR, "debug_events.py"))



EDITIONS_FILE = os.path.join(ADDON_DIR, "editions.json")
DEBUG_EDITIONS = ("base", "plus")


def debug_edition(cfg: dict | None = None) -> str:
    ""

    cfg = config() if cfg is None else cfg
    edition = cfg.get("debug_edition") or ""
    return edition if edition in DEBUG_EDITIONS and debug_available(cfg) else ""


def language(cfg: dict | None = None) -> str:
    ""

    cfg = config() if cfg is None else cfg
    picked = str(cfg.get("language") or "")
    return picked if picked in i18n.available() else ""


def edition_presets(edition: str) -> set | None:
    ""

    if not edition:
        return None
    try:
        with open(EDITIONS_FILE, encoding="utf-8") as f:
            envs = json.load(f)[edition]["envs"]
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return {p.key for p in presets.FOREST_PRESETS
            if envs == "*" or p.environment in envs or p.key == presets.DAILY}


def _surprise_catalogue(cfg: dict) -> tuple:
    ""
    ships = edition_presets(debug_edition(cfg))
    return presets.FOREST_PRESETS if ships is None else tuple(p for p in presets.FOREST_PRESETS if p.key in ships)


presets.surprise_catalogue = _surprise_catalogue
