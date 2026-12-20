""

















from __future__ import annotations

import datetime as _dt
import hashlib
import json
import os
import traceback

from aqt import mw

from . import events_state, heatmap_look, i18n, live_weather, payload, phone_data
from .edition import DEV_PACKAGE, PLUS_PACKAGE, is_plus_folder, manifest
from .i18n import N_, tx
from .phone_note import OLD_PHONE_SWITCH, PHONE_DECK, PHONE_NOTETYPE, phone_note_ids, phone_on, remember_phone_cards
from .seasons import follow_season, today
from .state import config, log

HERE = os.path.dirname(os.path.abspath(__file__))

FIELDS = ("About", "Forest")
ABOUT = N_("phone.memory_forest_keeps_your_forest_here")

NEW_PER_DAY, REVIEWS_PER_DAY = 100, 9999



STEPS = [1 / 60] * 50




WAITING = (N_("phone.your_forest_arrives_with_the_next_sync"), N_("phone.your_forest_is_on_its_way"))


def _waiting_words() -> dict:
    ""
    en = i18n.english()
    out = {"en": [en[k] for k in WAITING]}
    for tag in i18n.available()[1:]:
        have = i18n.translations(tag)
        out[tag] = [have[k]["text"] if k in have else en[k] for k in WAITING]
    return out


_FRONT = """<div id="memory-forest-phone" class="af-panel"></div>
<script type="application/json" id="memory-forest-phone-data">{{Forest}}</script>
<script>
(function () {
  var root = document.getElementById('memory-forest-phone'), data = null;
  try { data = JSON.parse(document.getElementById('memory-forest-phone-data').textContent); } catch (e) {}
  var words = WAITING_WORDS, lang = String((data && data.i18n && data.i18n.lang) || navigator.language || 'en');
  var tag = words[lang] ? lang : words[lang.split('-')[0]] ? lang.split('-')[0] : 'en', say = words[tag];
  // (a line of its own, in its language's direction: a right-to-left one set left to right put its full stop first)
  function wait(text) { root.textContent = text; root.className += ' af-phone-wait'; root.dir = /^(ar|fa|he|ug|ur|yi)$/.test(tag.split('-')[0]) ? 'rtl' : 'ltr'; }
  if (!data || !data.script) { wait(say[0]); return; }
  var s = document.createElement('script');
  s.src = data.script;
  s.charset = 'utf-8';
  s.setAttribute('data-root', 'memory-forest-phone');
  s.onerror = function () { wait(say[1]); };
  document.body.appendChild(s);
})();
</script>"""
_front = None


def front() -> str:
    ""

    global _front
    if _front is None:
        _front = _FRONT.replace("WAITING_WORDS", json.dumps(_waiting_words(), ensure_ascii=True, separators=(",", ":")))
    return _front


BACK = "{{FrontSide}}"
CSS = """.card { margin: 0; padding: 0; }
.af-panel { margin-top: 12px; }
/* the line the card shows while it has no forest to draw (the template, web/phone.js): quiet, off the screen's edges */
.af-panel.af-phone-wait { margin: 0; padding: 32px 20px; font: 14px/1.5 -apple-system, "Segoe UI", system-ui, sans-serif; color: #676c69; text-align: center; }
.night_mode .af-panel.af-phone-wait, .nightMode .af-panel.af-phone-wait { color: #a3a8a5; }
/* the full-screen icons: on the forest's corner, and at the end of the calendar's footer (web/phone.js) */
.af-turn.af-expand { position: absolute; z-index: 3; top: 8px; right: 8px; box-sizing: border-box; width: 36px; height: 36px; min-height: 0; margin: 0; padding: 0;
  display: flex; align-items: center; justify-content: center; border: 0; border-radius: 50%; background: rgba(40, 42, 41, 0.5); color: rgba(255, 255, 255, 0.92);
  line-height: 0; -webkit-tap-highlight-color: transparent; }
/* (in the forest's other corner in right to left, as the deck list's cog is: forest.css .af-rtl .af-scene .af-top) */
.af-rtl .af-turn.af-expand:not(.af-expand-cal) { right: auto; left: 8px; }
.af-turn.af-expand::after { content: ''; position: absolute; left: -4px; top: -4px; right: -4px; bottom: -4px; }
.af-turn.af-expand-cal { position: relative; top: auto; right: auto; flex: none; order: 5; width: 30px; height: 30px; margin: 0 0 0 12px; background: rgba(128, 128, 128, 0.16); color: inherit; }
.af-turn.af-expand-cal::after { left: -7px; top: -7px; right: -7px; bottom: -7px; }
.af-phone-shell:fullscreen .af-panel, .af-phone-shell:fullscreen .af-cal { position: static; }
/* (and without the panel's margins over and under it, which a phone held sideways has no room for: they pushed the forest off the screen's foot) */
.af-phone-shell:fullscreen .af-panel { margin: 0 auto; }
.af-phone-shell.af-full-cal:fullscreen .af-cal { margin-top: 0; }  /* (the calendar alone: no forest above to keep its 24px from) */
.af-phone-shell:fullscreen .af-turn.af-expand-cal { position: absolute; top: 12px; right: 12px; width: 36px; height: 36px; margin: 0; }
/* the calendar's footer: Today (only while today is off screen) and the key on one row, the journal its own last line */
.af-cal-swiped .af-cal-foot { flex-wrap: wrap; align-items: center; min-height: 30px; margin-top: 4px; }
.af-cal-swiped .af-cal-foot .af-cal-key { order: 2; flex-wrap: nowrap; white-space: nowrap; margin-left: auto; }
/* (beside the icon, as in right to left: forest.css's .af-cal-shade + .af-cal-key, as specific and read later, had it centred) */
.af-panel:not(.af-rtl) .af-cal-swiped .af-cal-foot > .af-cal-key { margin-left: auto; }
.af-cal-swiped .af-cal-acts { order: 1; margin: 0; }
.af-rtl .af-cal-swiped .af-cal-foot > .af-cal-acts { margin: 0; }  /* (at the row's start in right to left too: forest.css's desktop margins floated Today to the middle) */
.af-cal-swiped .af-cal-journal { order: 9; flex: 1 0 100%; margin: 8px 0 0; }
.af-rtl .af-cal-swiped .af-cal-journal { margin: 8px 0 0; }  /* (the whole row, as left to right) */
.af-cal-swiped .af-cal-today { position: relative; height: 28px; line-height: 26px; padding: 0 12px !important; font-size: 12.5px; border-radius: 14px !important; }
.af-cal-swiped .af-cal-today::after { content: ''; position: absolute; left: -4px; right: -4px; top: -8px; bottom: -8px; }
/* the one line under it all, and the greys, readable on AnkiDroid's day and night cards */
.af-phone-shell { --fg-subtle: #676c69; }
.night_mode .af-phone-shell, .nightMode .af-phone-shell { --fg-subtle: #a3a8a5; }
.af-phone-note { font: 11px/1.4 var(--af-font, -apple-system, "Segoe UI", system-ui, sans-serif); color: var(--fg-subtle, #8a8f8c); text-align: left; margin: 16px auto 12px; padding: 0 12px; width: 100%; box-sizing: border-box; }
/* (as wide as the forest above it, web/phone.js: on its two edges however wide the screen) */
.af-phone-note[style*="max-width"] { padding: 0; }
.af-phone-shell .af-info { border-bottom-color: rgba(128, 128, 128, 0.45); }
.af-turn[hidden] { display: none; }
.af-sideways { position: fixed; top: 0; left: 0; transform-origin: top left; box-sizing: border-box;
               display: flex; flex-direction: column; justify-content: center; }
.af-sideways .af-panel { margin: 0 auto; }
.af-sideways .af-phone-note { margin-bottom: 0; }
.af-sideways .af-cap-tip { display: none !important; }
.af-phone-stage { display: flex; flex-direction: column; justify-content: center; }
.af-phone-shell:fullscreen { overflow: hidden; }
.af-phone-shell.af-full-cal:fullscreen .af-cal { box-sizing: border-box; padding: 14px 18px 10px; border-radius: 14px; background: rgba(128, 128, 128, 0.12); }
.af-phone-shell:fullscreen .af-caption, .af-phone-shell:fullscreen .af-phone-note { display: none; }
.af-phone-shell:fullscreen .af-phone-stage:not(.af-sideways) { display: flex; flex-direction: column; justify-content: center; height: 100%; }
.af-phone-shell .af-visit-btn { height: 36px; min-width: 42px; }
.af-phone-shell:fullscreen .af-visit { position: absolute; left: 8px; right: 8px; bottom: 8px; margin: 0; padding: 2px 10px;
                                       border-radius: 10px; background: rgba(18, 22, 20, 0.8); color: #eef2ec; }
.af-phone-shell:fullscreen .af-visit-about b { color: #fff; }
.af-phone-shell:fullscreen .af-visit-btn { height: 32px; min-width: 44px; font-size: 20px; line-height: 1; }
.af-phone-shell:fullscreen .af-visit { flex-wrap: nowrap; }
.af-phone-shell:fullscreen .af-visit-about { flex: 1 1 auto; min-width: 0; }
.af-phone-shell:fullscreen .af-visit-acts { flex: none; flex-wrap: nowrap; }"""


def steps_aside() -> bool:
    ""





    if manifest(HERE).get("package") in (PLUS_PACKAGE, DEV_PACKAGE):
        return False
    try:
        am = mw.addonManager
        for meta in am.all_addon_meta():
            folder = am.addonsFolder(meta.dir_name)
            if not meta.enabled or os.path.abspath(folder) == HERE or not is_plus_folder(folder, meta):
                continue
            return True
    except Exception:
        log("could not tell whether Memory Forest Plus is installed:\n" + traceback.format_exc())
    return False


def _same_named(col) -> list:
    ""


    mm = col.models
    try:
        ids = sorted(e.id for e in mm.all_names_and_ids() if e.name == PHONE_NOTETYPE)
    except AttributeError:
        m = mm.by_name(PHONE_NOTETYPE)
        return [m] if m else []
    return [m for m in (mm.get(i) for i in ids) if m]


def _up_to_date(mm, m) -> None:
    t = m["tmpls"][0]
    if (t["qfmt"], t["afmt"], m["css"]) != (front(), BACK, CSS):
        t["qfmt"], t["afmt"], m["css"] = front(), BACK, CSS
        mm.update_dict(m)


def _notetype(col) -> list:
    ""


    mm = col.models
    found = _same_named(col)
    if not found:
        m = mm.new(PHONE_NOTETYPE)
        for name in FIELDS:
            mm.add_field(m, mm.new_field(name))
        t = mm.new_template("Forest")
        t["qfmt"], t["afmt"] = front(), BACK
        mm.add_template(m, t)
        m["css"] = CSS
        mm.add(m)
        return [mm.by_name(PHONE_NOTETYPE)]
    for m in found:
        _up_to_date(mm, m)
    return found


def _options(col, did: int) -> None:
    ""


    deck = col.decks.get(did, default=False)
    if not deck or deck.get("dyn"):
        return
    if deck.get("conf", 1) == 1:

        conf = next((c for c in col.decks.all_config() if c["name"] == PHONE_DECK), None) or col.decks.add_config(PHONE_DECK)
        deck["conf"] = conf["id"]
        col.decks.save(deck)
    conf = col.decks.config_dict_for_deck_id(did)
    if not conf or conf.get("name") != PHONE_DECK:
        return
    steps = conf["new"]["delays"]
    same_steps = len(steps) == len(STEPS) and all(abs(a - b) < 1e-4 for a, b in zip(steps, STEPS))
    if (conf["new"]["perDay"], conf["rev"]["perDay"]) != (NEW_PER_DAY, REVIEWS_PER_DAY) or not same_steps:
        conf["new"]["perDay"], conf["rev"]["perDay"], conf["new"]["delays"] = NEW_PER_DAY, REVIEWS_PER_DAY, STEPS
        col.decks.update_config(conf)


def _note(col):
    ""




    nids = phone_note_ids(col)
    if not nids:
        return None
    types_ = _notetype(col)
    if len(types_) > 1:
        remember_phone_cards(col.card_ids_of_note(nids[0]))
    if len(nids) > 1:
        extra = nids[1:]
        remember_phone_cards([cid for nid in extra for cid in col.card_ids_of_note(nid)])
        col.remove_notes(extra)
        log(f"took away {len(extra)} extra note{'s' if len(extra) != 1 else ''} for your phone, made on another computer")
    mine = col.decks.id_for_name(PHONE_DECK)
    if mine:
        _options(col, mine)
    return col.get_note(nids[0])


def _about_now(note) -> bool:
    ""


    want, have = tx(ABOUT), note["About"]
    if have == want:
        return False
    en = i18n.english()[ABOUT]
    known = {en, i18n.pseudo(en), i18n.pseudo(en, rtl=True)} | {
        t[ABOUT]["text"] for t in (i18n.translations(tag) for tag in i18n.available()[1:]) if ABOUT in t}
    if have not in known:
        return False
    note["About"] = want
    return True


def _make(col) -> None:
    ""
    types_ = _notetype(col)
    note = col.new_note(types_[0])
    note["About"], note["Forest"] = tx(ABOUT), ""
    did = col.decks.id(PHONE_DECK)
    _options(col, did)
    col.add_note(note, did)
    log("made the note that takes the forest to your phone")





_names: dict = {}

_written: tuple = (None, frozenset())


def _named(key: str, paths: list, name) -> str:
    stamp = tuple(os.path.getmtime(p) for p in paths)
    hit = _names.get(key)
    if not hit or hit[0] != stamp:
        hit = _names[key] = (stamp, name())
    return hit[1]


def _read(path: str) -> bytes:
    with open(path, "rb") as f:
        return f.read()


def _scripts(col, days: list, extra=()) -> tuple:
    ""




    web = phone_data.catalog.WEB
    core = [os.path.join(web, rel) for rel in phone_data.catalog.core_scripts(web)] + [
        os.path.join(web, "forest.css"), os.path.join(web, phone_data.BOOT)]

    def bundle() -> bytes:
        return phone_data.bundle().encode("utf-8")
    name = _named("bundle", core, lambda: f"{phone_data.SCRIPT_PREFIX}{hashlib.sha1(bundle()).hexdigest()[:10]}.js")
    files, names = {name: bundle}, {}
    for rel in phone_data.all_scenery(web):
        path = os.path.join(web, rel)
        names[rel] = _named(rel, [path], lambda rel=rel, path=path: phone_data.part_name(rel, _read(path)))
        files[names[rel]] = lambda path=path: _read(path)
    global _written
    here = col.media.dir()


    for fname, text in files.items():
        if not os.path.exists(os.path.join(here, fname)):
            col.media.write_data(fname, text())
    if _written != (here, frozenset(files)):
        old = [f for f in os.listdir(here) if f.startswith(phone_data.SCRIPT_PREFIX) and f.endswith(".js") and f not in files]
        if old:
            col.media.trash_files(old)
        _written = (here, frozenset(files))

    return name, {rel: names[rel] for rel in phone_data.scenery(days, web) + list(extra) if rel in names}


def _keep_new(col, note) -> None:
    ""
    stale = [cid for cid in col.card_ids_of_note(note.id)
             if (card := col.get_card(cid)).type != 0 or card.queue < 0]
    if stale:
        try:
            col.sched.schedule_cards_as_new(stale, restore_position=True, reset_counts=True)
        except TypeError:
            col.sched.schedule_cards_as_new(stale)


def remove() -> None:
    ""







    global _written
    col = mw.col
    if col is None:
        return
    try:
        mids = [m["id"] for m in _same_named(col)]
        if not mids:
            return
        ours = f"select id from notes where mid in ({','.join('?' * len(mids))})"
        nids = col.db.list(ours, *mids)
        if nids:
            remember_phone_cards(col.db.list(f"select id from cards where nid in ({ours})", *mids))
            col.remove_notes(nids)
        mine = col.decks.id_for_name(PHONE_DECK)
        gone = bool(nids)
        if mine and len(col.decks.deck_and_child_ids(mine)) == 1 and not col.db.scalar(
                "select count() from cards where did = ? or odid = ?", mine, mine):
            col.decks.remove([mine])
            gone = True
        folder = col.media.dir()
        _written = (None, frozenset())
        scripts = [] if steps_aside() else [
            f for f in os.listdir(folder) if f.startswith(phone_data.SCRIPT_PREFIX) and f.endswith(".js")]
        if scripts:
            col.media.trash_files(scripts)
        if gone or scripts:
            log("took the forest off your phone")
    except Exception:
        log("could not take the forest off your phone:\n" + traceback.format_exc())


def switch(on: bool) -> bool:
    ""

    col = mw.col
    if col is None:
        return False
    if col.get_config(OLD_PHONE_SWITCH, None) is not None:
        try:
            col.remove_config(OLD_PHONE_SWITCH)
        except Exception:
            log("could not take away the old phone setting:\n" + traceback.format_exc())
    had = bool(col.decks.id_for_name(PHONE_DECK))
    if on and not phone_on(col):
        try:
            _make(col)
        except Exception:
            log("could not make the note that takes the forest to your phone:\n" + traceback.format_exc())
        publish()
    elif not on:
        remove()
    return had != bool(col.decks.id_for_name(PHONE_DECK))


def after_sync() -> None:
    ""
    publish()


def publish() -> None:
    ""

    col = mw.col
    cfg = heatmap_look.follow_season(follow_season(config()))
    if col is None or steps_aside():
        return
    if not phone_on(col):
        remove()
        return
    try:
        note = _note(col)
        real, place, _error = live_weather.for_config(cfg)
        name = getattr(payload, "_scene_name", None)
        now = _dt.datetime.combine(today(cfg), _dt.datetime.now().time())
        page = payload.payload()
        strike = page.get("strike")
        if strike and strike.get("news") and "before" not in strike:


            page = dict(page, strike=dict(strike, **(events_state.strike_before(strike["seen"]) or {})))
        scene_name = (lambda date: name(cfg, date)) if name else (lambda _date: {})
        days = phone_data.schedule(cfg, now, real, place, scene_name)

        looks = phone_data.day_looks(days, (page.get("calendar") or {}).get("look"), lambda mood: heatmap_look.page_look(cfg, mood))
        script, parts = _scripts(col, days, looks)
        data = phone_data.phone_payload(page, cfg, now, script, real, place, scene_name, parts, days)
        fresh = not phone_data.same_forest(note["Forest"], data)
        if fresh:
            note["Forest"] = phone_data.encode(data)
        if _about_now(note) or fresh:
            try:
                col.update_note(note, skip_undo_entry=True)
            except TypeError:
                col.update_note(note)
        _keep_new(col, note)
    except Exception:
        log("could not update the forest for your phone:\n" + traceback.format_exc())
