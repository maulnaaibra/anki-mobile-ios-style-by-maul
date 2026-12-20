""











from __future__ import annotations

import json
import re

from aqt import mw

from .state import log

STYLE_ID = "af-bars"
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")
PNG = re.compile(r"^data:image/png;base64,[A-Za-z0-9+/=]+$")
MAX_PICTURE = 20_000

JS = """(function (look, needsPill) {
  var style = document.getElementById(%(id)s);
  if (!look) { if (style) style.remove(); return; }
  if (!style) {
    if (needsPill && !document.body.classList.contains('fancy')) return;
    var probe = document.createElement('div');
    probe.style.background = 'var(--canvas)';
    document.body.appendChild(probe);
    var canvas = getComputedStyle(probe).backgroundColor;
    probe.remove();
    if (getComputedStyle(document.body).backgroundColor !== canvas) return;
    style = document.createElement('style');
    style.id = %(id)s;
    document.head.appendChild(style);
  }
  style.textContent = 'html, body { background: ' + look.colour + (look.picture ? ' url("' + look.picture + '") 0 0 / 100%% 100%% no-repeat' : '')
    + ' !important; image-rendering: auto; }';
})(%(look)s, %(pill)s)"""

_looks: tuple | None = None


def _bars() -> list:
    ""
    top, bottom = _looks or (None, None)
    toolbar = getattr(getattr(mw, "toolbar", None), "web", None)
    return [(web, look, pill) for web, look, pill in ((toolbar, top, True), (getattr(mw, "bottomWeb", None), bottom, False)) if web]


def _apply(web, look, pill: bool) -> None:
    try:
        web.eval(JS % {"id": json.dumps(STYLE_ID), "look": json.dumps(look), "pill": json.dumps(pill)})
    except Exception:
        log("could not colour Anki's bars")


def _look(colour, picture) -> dict | None:
    if not isinstance(colour, str) or not HEX.match(colour):
        return None
    ok = isinstance(picture, str) and len(picture) <= MAX_PICTURE and PNG.match(picture)
    return {"colour": colour, "picture": picture if ok else ""}


def tint(args: list) -> None:
    ""
    global _looks
    try:
        sent = json.loads(":".join(args)) if args else None
    except ValueError:
        sent = None
    looks = None
    if isinstance(sent, dict):
        top, bottom = _look(sent.get("topColour"), sent.get("top")), _look(sent.get("bottomColour"), sent.get("bottom"))
        looks = (top, bottom) if top and bottom else None
    _looks = looks
    for web, look, pill in _bars():
        _apply(web, look, pill)


def on_page_loaded(web) -> None:
    ""
    if _looks is None:
        return
    for bar, look, pill in _bars():
        if web is bar:
            _apply(web, look, pill)


def on_will_set_content(web_content, context) -> None:
    ""



    if _looks is None:
        return
    from aqt.deckbrowser import DeckBrowser
    from aqt.overview import Overview
    if isinstance(context, (DeckBrowser, Overview)) and "af-panel" not in (getattr(web_content, "body", "") or ""):
        tint([])


def on_state_change(new_state: str, _old_state: str) -> None:
    ""

    if new_state not in ("deckBrowser", "overview") and _looks is not None:
        tint([])
