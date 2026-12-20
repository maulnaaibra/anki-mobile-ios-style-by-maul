""


from __future__ import annotations

import json
import os
import time
import traceback

from aqt import mw
from aqt.qt import QShortcut

from . import bars, onigiri
from .catalog import core_scripts, draft_scripts, scenery_files
from .edition import manifest
from .payload import payload
from .scope import excluded_decks
from .state import MODULE, calendar_on, config, log, shows_on_deck_list, shows_on_finished

WEB = f"/_addons/{MODULE}/memory_forest/web"
WEB_DIR = os.path.join(os.path.dirname(__file__), "web")
BOOT = "forest.js"


ROOT = f"memory-forest-{MODULE}"

CALENDAR_ROOT = ROOT + "-calendar"


def _url(rel: str) -> str:
    ""


    try:
        stamp = int(os.path.getmtime(os.path.join(WEB_DIR, rel)))
    except OSError:
        stamp = 0
    return f"{WEB}/{rel}?v={stamp}"


def _main_panel() -> tuple | None:
    ""

    cfg = config()
    forest, calendar = shows_on_deck_list(cfg), calendar_on("main", cfg)
    return (forest, calendar) if forest or calendar else None


def _deck_panel(deck: dict) -> tuple | None:
    ""



    cfg = config()
    if deck.get("dyn") or deck["id"] in excluded_decks(cfg):
        return None
    mode = cfg.get("deck_forest_mode", "highlight")
    if mode not in ("highlight", "own", "off"):
        log(f"unknown deck_forest_mode {mode!r}; showing no deck forest")
        mode = "off"
    forest = mode != "off"
    if not forest and not calendar_on("decks", cfg):
        return None
    return deck["id"], mode != "own", forest





_shared: dict = {}
SHARE_S = 2.0


def _info(did: int | None, highlight: bool, show_forest: bool, share: bool) -> dict:
    ""
    kept = _shared.pop((did, highlight), None)
    if kept and time.monotonic() - kept[0] < SHARE_S:
        info = kept[1]
    else:
        info = payload(did, highlight, show_forest or share)
        if share:
            _shared[(did, highlight)] = (time.monotonic(), info)



    return info if show_forest or info.get("showForest") is False else dict(info, showForest=False, news=None, recap=None)


def _panel_parts(did: int | None = None, highlight: bool = False, show_forest: bool = True,
                 show_calendar: bool = True, root: str = ROOT, share: bool = False) -> tuple:
    ""

    info = _info(did, highlight, show_forest, share)
    if not show_calendar:
        info = dict(info, calendar=None)
    mood = info["mood"]
    data = json.dumps(info, ensure_ascii=False).replace("</", "<\\/")


    look = (info.get("calendar") or {}).get("look") or {}
    srcs = ([_url(s) for s in core_scripts() + draft_scripts()] + [_url(rel) for rel in scenery_files(mood)]
            + [_url(rel) for rel in look.get("files") or [] if rel not in scenery_files(mood) + list(draft_scripts())] + [_url(BOOT)])
    srcs.pop()
    return root, data, srcs


def _panel_html(did: int | None = None, highlight: bool = False, show_forest: bool = True,
                show_calendar: bool = True, root: str = ROOT, share: bool = False) -> str:
    root, data, srcs = _panel_parts(did, highlight, show_forest, show_calendar, root, share)
    boot = _url(BOOT)
    return (
        f'<link rel="stylesheet" href="{_url("forest.css")}">'
        + f'<div id="{root}" class="af-panel"></div>'
        + f'<script type="application/json" id="{root}-data">{data}</script>'
        + "".join(f'<script src="{src}"></script>' for src in srcs)
        + f'<script src="{boot}" data-root="{root}"></script>'
    )


def on_deck_browser(deck_browser, content) -> None:
    ""



    release_shortcuts()
    shows = _main_panel()
    if shows is None:
        return
    split = _split()
    if split and not shows[0]:
        return
    try:


        content.stats = _panel_html(show_forest=shows[0], show_calendar=not split, share=_both_tiles(shows)) + content.stats
    except Exception:
        log("could not render the forest:\n" + traceback.format_exc())


def on_deck_browser_calendar(deck_browser, content) -> None:
    ""


    if not _split():
        return
    shows = _main_panel()
    if shows is None or not shows[1]:
        return
    try:
        content.stats = _panel_html(show_forest=False, root=CALENDAR_ROOT, share=_both_tiles(shows)) + content.stats
    except Exception:
        log("could not render the study calendar:\n" + traceback.format_exc())












def tile_name(name: str | None) -> str:
    ""
    return f"{name or 'Memory Forest'} Heatmap"


CALENDAR_TILE = tile_name(manifest().get("name"))
on_deck_browser_calendar.__module__ = CALENDAR_TILE


def _split() -> bool:
    ""
    return onigiri.is_placed(on_deck_browser_calendar)


def _both_tiles(shows: tuple) -> bool:
    ""
    return bool(shows[0] and shows[1]) and _split() and onigiri.is_placed(on_deck_browser)


def on_overview(overview, content) -> None:
    ""


    release_shortcuts()
    try:
        shows = _deck_panel(mw.col.decks.current())
        if shows is None:
            return
        content.table += _panel_html(*shows)
    except Exception:
        log("could not render the deck forest:\n" + traceback.format_exc())


def on_page_loaded(web) -> None:
    ""



    if web is not getattr(mw.overview, "web", None):
        return


    release_shortcuts()
    if mw.state != "overview" or mw.col is None:
        return
    if not _on_congrats(web):
        return
    try:
        shows = _deck_panel(mw.col.decks.current()) if shows_on_finished() else None
        if shows is None:
            bars.tint([])
            return
        root, data, srcs = _panel_parts(*shows)
    except Exception:
        log("could not render the finished deck's forest:\n" + traceback.format_exc())
        return


    js = (f"(function () {{ if (document.getElementById({json.dumps(root)})) return;"
          f" const box = document.createElement('div'); box.className = 'af-finished';"
          f" const css = document.createElement('link'); css.rel = 'stylesheet'; css.href = {json.dumps(_url('forest.css'))};"
          f" const el = document.createElement('div'); el.id = {json.dumps(root)}; el.className = 'af-panel';"
          f" const d = document.createElement('script'); d.type = 'application/json'; d.id = {json.dumps(root + '-data')};"
          f" d.textContent = JSON.stringify({data});"
          f" box.append(css, el, d); document.body.append(box);"
          f" for (const src of {json.dumps(srcs + [_url(BOOT)])}) {{ const s = document.createElement('script');"
          f" s.src = src; s.async = false; if (src.indexOf({json.dumps(BOOT)}) >= 0) s.dataset.root = {json.dumps(root)};"
          f" box.append(s); }} }})()")
    web.eval(js)


def _on_congrats(web) -> bool:
    ""

    try:
        return "congrats" in web.url().toString()
    except Exception:
        return False


_held: list = []


def hold_shortcuts(hold: bool) -> None:
    ""

    if hold and not _held:
        _held.extend(s for s in mw.findChildren(QShortcut) if s.isEnabled())
        for s in _held:
            s.setEnabled(False)
    elif not hold:
        for s in _held:
            try:
                s.setEnabled(True)
            except RuntimeError:
                pass
        _held.clear()


def release_shortcuts(*_args) -> None:
    ""

    hold_shortcuts(False)


def refresh() -> None:
    ""





    if mw.col is None:
        return
    release_shortcuts()
    if mw.state == "deckBrowser":
        shows, web = _main_panel(), mw.deckBrowser.web
        if shows is not None and _split():


            _swap_tiles(web, shows)
        elif shows is not None:
            _swap_or_reload(web, mw.deckBrowser.refresh, show_forest=shows[0])
        else:
            js = f"!!(document.getElementById({json.dumps(ROOT)}) || document.getElementById({json.dumps(CALENDAR_ROOT)}))"
            web.evalWithCallback(js, lambda there: mw.deckBrowser.refresh() if there else None)
    elif mw.state == "overview":
        shows = _deck_panel(mw.col.decks.current())
        web = mw.overview.web
        if shows is not None and _on_congrats(web):


            if shows_on_finished():
                _swap_or_reload(web, lambda: on_page_loaded(web), *shows)
            else:
                web.eval("document.querySelectorAll('.af-finished').forEach(e => e.remove())")
        elif shows is not None:
            _swap_or_reload(web, mw.overview.refresh, *shows)
        else:
            js = f"!!document.getElementById({json.dumps(ROOT)})"
            web.evalWithCallback(js, lambda there: mw.overview.refresh() if there else None)


def _swap_tiles(web, shows: tuple) -> None:
    ""

    reload = mw.deckBrowser.refresh


    want = {ROOT: shows[0] and onigiri.is_placed(on_deck_browser), CALENDAR_ROOT: shows[1]}
    js = f"[{json.dumps(ROOT)}, {json.dumps(CALENDAR_ROOT)}].map(id => !!document.getElementById(id))"

    def swap(there) -> None:
        if not isinstance(there, list) or [bool(t) for t in there] != list(want.values()):
            reload()
            return
        share = _both_tiles(shows)
        if want[ROOT]:
            _swap_or_reload(web, reload, show_forest=True, show_calendar=False, share=share)
        if shows[1]:
            _swap_or_reload(web, reload, show_forest=False, root=CALENDAR_ROOT, share=share)

    web.evalWithCallback(js, swap)


def _swap_or_reload(web, reload, did: int | None = None, highlight: bool = False, show_forest: bool = True,
                    show_calendar: bool = True, root: str = ROOT, share: bool = False) -> None:
    try:
        root, data, srcs = _panel_parts(did, highlight, show_forest, show_calendar, root, share)
    except Exception:
        log("could not rebuild the forest:\n" + traceback.format_exc())
        return

    js = (f"(function () {{ const r = document.getElementById({json.dumps(root)}); "
          f"return r && r.afSwap ? r.afSwap({data}, {json.dumps(srcs)}) : false; }})()")
    web.evalWithCallback(js, lambda swapped: None if swapped else reload())
