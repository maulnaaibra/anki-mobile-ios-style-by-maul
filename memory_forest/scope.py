""


from __future__ import annotations

import datetime as _dt

from aqt import mw

from . import study_log
from .phone_note import phone_cards, phone_decks
from .state import config, keeps_earlier_trees


def excluded_decks(cfg: dict | None = None) -> set:
    ""



    out = phone_decks()
    for did in (cfg if cfg is not None else config()).get("excluded_decks") or []:
        try:
            out.update(mw.col.decks.deck_and_child_ids(int(did)))
        except Exception:
            continue
    return out


def changes():
    ""





    col = mw.col
    if col is None:
        return None
    cids = ",".join(str(int(c)) for c in phone_cards())
    not_phone = f" where id not in ({cids})" if cids else ""
    not_phone_note = f" where id not in (select nid from cards where id in ({cids}))" if cids else ""
    try:
        return (getattr(col, "path", None) or id(col), col.db.scalar("select max(id) from revlog"),
                *col.db.all(f"select max(mod), count() from cards{not_phone}")[0],
                col.db.scalar(f"select max(mod) from notes{not_phone_note}"))
    except Exception:
        return None


def day_cutoff(col) -> int:
    ""

    sched = col.sched
    return sched.day_cutoff if hasattr(sched, "day_cutoff") else sched.dayCutoff


def anki_today(cutoff: int | None = None) -> _dt.date:
    ""
    return study_log.day_date(0, day_cutoff(mw.col) if cutoff is None else cutoff)


def since(cfg: dict) -> int | None:
    ""

    try:
        date = _dt.date.fromisoformat(str(cfg.get("ignore_before") or ""))
    except ValueError:
        return None
    cutoff = day_cutoff(mw.col)
    return study_log.day_start(min(date, anki_today(cutoff)), cutoff)


def trees_since(cfg: dict) -> int | None:
    ""

    return None if keeps_earlier_trees(cfg) else since(cfg)


def counts_since(cfg: dict, cutoff: int) -> int | None:
    ""

    begin = since(cfg) if keeps_earlier_trees(cfg) else None
    return None if begin is None else study_log.days_ago(begin, cutoff)


def _filtered_subdecks(did: int) -> tuple:
    ""
    family = mw.col.decks.deck_and_child_ids(did)
    if len(family) == 1:
        return family, set()
    real = {d.id for d in mw.col.decks.all_names_and_ids(include_filtered=False)}
    return family, {d for d in family if d != did and d not in real}


def deck_ids(did: int, excluded: set) -> list:
    ""

    family, filtered = _filtered_subdecks(did)
    return [d for d in family if d not in excluded and d not in filtered]


def borrowed_from_elsewhere(did: int) -> list:
    ""

    family, filtered = _filtered_subdecks(did)
    if not filtered:
        return []
    inside, lent = ",".join(str(int(d)) for d in family), ",".join(str(int(d)) for d in filtered)
    return [cid for (cid,) in mw.col.db.all(f"select id from cards where did in ({lent}) and odid not in ({inside}) order by id")]
