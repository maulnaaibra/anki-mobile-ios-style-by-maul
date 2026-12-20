""









from __future__ import annotations

import json
import os

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
KINDS = ("envs", "landscapes", "landmarks")



SCRIPTS = (
    "util.js", "i18n.js", "strings_en.js", "layout.js", "scenery.js", "theme.js", "animals.js", "visitors_1_7.js", "visitors.js", "ponds.js", "tooltips.js",
    "caption.js", "guide.js", "news.js", "recap.js", "hover.js", "visit.js", "core.js", "effects.js", "effects/weather.js", "effects/ambience.js",
    "engines/pixel/trees.js", "engines/pixel/sky.js", "engines/pixel/ground.js",
    "engines/pixel/water.js", "engines/pixel/engine.js",

    "calendar/base.js", "calendar/history.js", "calendar/shades.js", "calendar/tiles.js", "calendar/marks.js",
    "calendar/paint.js", "calendar/size.js", "calendar/highlight.js", "calendar/draw.js", "calendar/tooltips.js",
    "calendar/input.js", "calendar/calendar.js",

    "heatmap/flat.js", "heatmap/round.js", "heatmap/contours.js",

    "events.js", "events/crows.js", "events/robins.js", "events/grass.js", "events/tumbleweeds.js",
    "events/flowers.js", "events/asteroid.js", "events/fire.js",
)



DRAFTS = "drafts"





BUNDLE = "forest.bundle.js"


def core_scripts(web: str = WEB) -> tuple:
    ""
    return (BUNDLE,) if os.path.exists(os.path.join(web, BUNDLE)) else SCRIPTS


def draft_scripts(web: str = WEB) -> tuple:
    ""

    folder = os.path.join(web, DRAFTS)
    if not os.path.isdir(folder):
        return ()
    out = []
    for root, dirs, names in os.walk(folder):
        dirs.sort()
        rel = os.path.relpath(root, web).replace(os.sep, "/")
        out += [f"{rel}/{n}" for n in sorted(names) if n.endswith(".js")]
    return tuple(out)


def scenery_files(mood: dict, web: str = WEB) -> list:
    ""

    out = []
    for kind, key in zip(KINDS, (mood.get("special"), mood.get("landscape"), mood.get("landmark"))):
        rel = f"{kind}/{key}.js"
        if key and os.path.exists(os.path.join(web, rel)):
            out.append(rel)
    return out


def entries(kind: str) -> dict:
    ""
    folder = os.path.join(WEB, kind)
    found = {}
    for name in sorted(os.listdir(folder)):
        if name.endswith(".json"):
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                found[name[:-len(".json")]] = json.load(f)

    def order(item):
        key, spec = item
        return ((spec.get("preset") or spec).get("order", 0), key)
    return dict(sorted(found.items(), key=order))


def labels(kind: str) -> dict:
    ""
    return {key: spec["label"] for key, spec in entries(kind).items()}
