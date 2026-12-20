""




from __future__ import annotations

from aqt import mw

from .state import load_state, save_state


PHONE_NOTETYPE = "Memory Forest"


OLD_PHONE_SWITCH = "memoryForestPhone"


def phone_note_ids(col) -> list:
    ""

    try:
        mids = [e.id for e in col.models.all_names_and_ids() if e.name == PHONE_NOTETYPE]
    except AttributeError:
        m = col.models.by_name(PHONE_NOTETYPE)
        mids = [m["id"]] if m else []
    if not mids:
        return []
    return col.db.list(f"select id from notes where mid in ({','.join('?' * len(mids))}) order by id", *mids)


def phone_on(col=None) -> bool:
    ""




    col = mw.col if col is None else col
    return col is not None and bool(phone_note_ids(col))



PHONE_DECK = "Memory Forest"

_phone_decks: tuple = (None, None, frozenset())
_phone_cards: tuple = (None, None, frozenset())


def phone_decks() -> set:
    ""


    global _phone_decks
    try:
        col = mw.col
        mod = col.mod
        if _phone_decks[0] is col and _phone_decks[1] == mod:
            return set(_phone_decks[2])
        did = col.decks.id_for_name(PHONE_DECK)
        found = {did} if did else set()
    except Exception:
        return set()
    _phone_decks = (col, mod, frozenset(found))
    return found


def phone_cards() -> set:
    ""




    global _phone_cards
    try:
        col = mw.col
        mod = col.mod
        if _phone_cards[0] is col and _phone_cards[1] == mod:
            return set(_phone_cards[2])
        m = col.models.by_name(PHONE_NOTETYPE)
        found = set(col.db.list("select id from cards where nid in (select id from notes where mid = ?)", m["id"])) if m else set()
    except Exception:
        return set()
    if found:
        remember_phone_cards(found)
    found |= {c for c in load_state().get("phone_cards") or [] if isinstance(c, int)}
    _phone_cards = (col, mod, frozenset(found))
    return found


def remember_phone_cards(cids) -> None:
    ""
    global _phone_cards
    state = load_state()
    known = {c for c in state.get("phone_cards") or [] if isinstance(c, int)}
    if set(cids) - known:
        state["phone_cards"] = sorted(known | set(cids))
        save_state(state)
    _phone_cards = (None, None, frozenset())
