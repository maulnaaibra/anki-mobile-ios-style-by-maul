""

from __future__ import annotations

import base64
import json
import os

from aqt import mw
from aqt.qt import QFileDialog, QStandardPaths
from aqt.utils import askUser, tooltip

from . import recap
from .i18n import t
from .state import log

PNG_HEAD = "data:image/png;base64,"


def handle(message: str) -> None:
    ""


    parts = message.split(":", 4)
    if len(parts) < 4 or not parts[3].isdigit():
        return
    what, year = parts[2], int(parts[3])
    early = len(parts) == 5 and parts[4] == "early"
    if what == "opened":
        recap.answer(year, recap.OPENED, early)
    elif what == "dismissed":
        recap.answer(year, recap.DISMISSED, early)
    elif what == "save" and len(parts) == 5 and parts[4].startswith(PNG_HEAD):
        save(year, base64.b64decode(parts[4][len(PNG_HEAD):]))


def default_path(year: int) -> str:
    ""

    where = getattr(QStandardPaths, "StandardLocation", QStandardPaths).PicturesLocation
    folder = QStandardPaths.writableLocation(where) or os.path.expanduser("~")
    return os.path.join(folder, f"memory-forest-{year}.png")


def saved_js(name: str | None) -> str:
    ""

    return ("document.dispatchEvent(new CustomEvent('memory-forest-recap-saved', "
            f"{{detail: {json.dumps(name)}}}))")


def save(year: int, png: bytes) -> str:
    ""
    path, _ = QFileDialog.getSaveFileName(mw, t("recap.save_title"), default_path(year), "PNG (*.png)")
    if not path:
        return ""
    if not path.lower().endswith(".png"):
        path += ".png"


        if os.path.exists(path) and not askUser(t("recap.replace_file", name=os.path.basename(path))):
            return ""
    try:
        with open(path, "wb") as f:
            f.write(png)
    except OSError:
        log(f"could not save the year's picture to {path}")
        tooltip(t("recap.could_not_save"))
        web = getattr(getattr(mw, "deckBrowser", None), "web", None)
        if web is not None and hasattr(web, "eval"):
            web.eval(saved_js(None))
        return ""

    web = getattr(getattr(mw, "deckBrowser", None), "web", None)
    if web is not None and hasattr(web, "eval"):
        web.eval(saved_js(os.path.basename(path)))
    else:
        tooltip(t("recap.saved"))
    return path
