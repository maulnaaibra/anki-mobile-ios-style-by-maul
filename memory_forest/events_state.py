""





from __future__ import annotations

from aqt import mw

from . import events, forest_data, milestones, study_log
from .i18n import t, tn
from .phone_note import phone_cards, phone_decks
from .scope import counts_since, day_cutoff, deck_ids, excluded_decks, since
from .state import _profile, load_state, remembered, save_state, settings_open





_synced: set = set()
_syncing = False


def nature_level(cfg: dict) -> str:
    return events.nature_level(cfg.get("nature"))


def nature_rules(cfg: dict) -> dict:
    ""
    return events.rules(nature_level(cfg), cfg.get("nature_custom"))


def sync_started() -> None:
    global _syncing
    _syncing = True


def sync_finished() -> None:
    global _syncing
    _syncing = False
    _synced.add(_profile())


def _syncs() -> bool:
    ""
    pm = getattr(mw, "pm", None)
    try:
        auth = getattr(pm, "sync_auth", None)
        if callable(auth):
            return auth() is not None
        return bool((getattr(pm, "profile", None) or {}).get("syncKey"))
    except Exception:
        return True


def settled() -> bool:
    ""


    return not _syncing and (_profile() in _synced or not _syncs())


def _nature_days(cfg: dict, forest: dict, changed=None, own: bool = False) -> set:
    ""




    col = mw.col
    phone, cards = phone_decks(), phone_cards()
    start = since(cfg)
    if not own and excluded_decks(cfg) == phone and start is None and forest.get("review_days") is not None:
        return forest["review_days"]
    days = remembered("nature_days", changed and (changed, day_cutoff(col), frozenset(phone), frozenset(cards)),
                      lambda: study_log.load_review_days(col.db, day_cutoff(col), phone, cards))
    if start is None:
        return days

    first = study_log.days_ago(start, day_cutoff(col))
    return {d for d in days if d <= first}





_strikes: dict = {}
STRIKES_KEPT = 4


def _seen(state: dict, key: str) -> bool:
    ""


    seen = state.get("strike_seen")
    if not isinstance(seen, str):
        return False
    if seen[:1].isdigit() and key[:1].isdigit():
        return key <= seen
    return key == seen


def strike_payload(out: dict, seen_key: str, date, playable: bool = True, since: str | None = None) -> dict:
    ""







    latest = out["latest"]
    _strikes.pop(seen_key, None)
    _strikes[seen_key] = latest
    while len(_strikes) > STRIKES_KEPT:
        del _strikes[next(iter(_strikes))]
    state = load_state()
    news = latest["ago"] <= events.STRIKE_NEWS_DAYS and (since is None or date(latest["ago"]) >= since)
    fresh = news and playable and not _seen(state, seen_key)
    return {
        "craters": [dict(c, date=date(c["ago"])) for c in out["craters"]],
        "strike": {"date": date(latest["ago"]), "lost": latest["lost"], **(strike_before(seen_key) if fresh else {}),
                   "seen": seen_key, "fresh": fresh, "news": news,
                   "told": news and (fresh or state.get("strike_seen_day") == mw.col.sched.today)},
    }


def strike_rule_since(level: str, after: int, live: bool) -> str | None:
    ""





    rule = f"merciless:{after}" if level == "merciless" else level
    state = load_state()
    kept = state.get("strike_rule") if isinstance(state.get("strike_rule"), dict) else None
    if kept is not None and kept.get("rule") == rule:
        since = kept.get("since")
        return since if isinstance(since, str) else None
    if not live:
        return None if kept is None else ago_date(0)
    since = None if kept is None else ago_date(0)
    state["strike_rule"] = {"rule": rule, "since": since}
    save_state(state)
    return since


def keep_strike_rule(cfg: dict) -> None:
    ""


    strike_rule_since(nature_level(cfg), nature_rules(cfg)["strike_after"], True)


def strike_before(seen_key: str) -> dict | None:
    ""

    latest = _strikes.get(seen_key)
    if latest is None:
        return None
    before = forest_data.merge_old({"trees": latest["before"]})
    return {"before": before["trees"], "merged": before.get("merged")}


def ago_date(ago: int) -> str:
    return study_log.day_date(ago, day_cutoff(mw.col)).isoformat()


def _backlog(cfg: dict, changed=None) -> dict:
    ""


    col = mw.col
    today = col.sched.today
    excluded, skip, cutoff = excluded_decks(cfg), phone_cards(), day_cutoff(col)
    overdue, counts = remembered("backlog", changed and (changed, today, cutoff, frozenset(excluded), frozenset(skip)),
                                 lambda: study_log.load_backlog(col.db, today, cutoff, events.REVIEW_HELL_USUAL_DAYS, excluded, skip))
    usual = events.usual_reviews(counts)
    hell = events.review_hell(overdue, usual)
    state = load_state()
    day = lambda key: state.get(key) if type(state.get(key)) is int else None
    cleared = events.backlog_cleared(overdue, today, day("hell_day"), day("backlog_cleared"))
    remember = {k: today for k, on in (("hell_day", hell > 0), ("backlog_cleared", cleared)) if on and state.get(k) != today}
    if hell and state.get("hell_level") != round(hell, 3):
        remember["hell_level"] = round(hell, 3)
    if remember:
        state.update(remember)
        save_state(state)
    out = {"overdue": overdue, "usual": round(usual), "hell": round(hell, 3), "cleared": cleared}
    if cleared:
        level = state.get("hell_level")
        out["was"] = level if isinstance(level, (int, float)) and 0 < level <= 1 else 0.5
    return out


def _pond_days(cfg: dict, changed=None) -> set:
    ""
    col, excluded, skip = mw.col, excluded_decks(cfg), phone_cards()
    return remembered("pond_days", changed and (changed, day_cutoff(col), frozenset(excluded), frozenset(skip)),
                      lambda: study_log.load_review_days(col.db, day_cutoff(col), excluded, skip))


def _mark_cured(trees: list, cfg: dict, changed=None, dids: list | None = None) -> list:
    ""

    col, excluded, skip = mw.col, excluded_decks(cfg), phone_cards()
    key = (changed, day_cutoff(col), frozenset(excluded), frozenset(skip), dids and tuple(dids))
    cured = remembered("cured", changed and key,
                       lambda: study_log.load_cured(col.db, day_cutoff(col), events.CURED_DAYS, excluded, skip, dids))
    return [dict(t, cured=cured[t["ago"]]) if cured.get(t["ago"]) else t for t in trees] if cured else trees


def _animals(forest: dict, struck: int | None, did: int | None = None, start: str | None = None,
             skip: frozenset = frozenset(), surprises: dict | None = None) -> dict:
    ""







    today = mw.col.sched.today
    key = "all" if struck is None else str(struck)
    if did is not None:
        key = f"deck {did} {key}"
    if start is not None:
        key = f"from {start} {key}"
    state = load_state()
    every = state.get("animals")
    every = every if isinstance(every, dict) and all(isinstance(v, dict) for v in every.values()) else {}
    known = every.get(key)
    first = known is None
    known = {k: v for k, v in (known or {}).items() if v is None or type(v) is int}




    days = forest.get("milestone_days", forest.get("review_days")) or set()
    stats = forest_data.milestone_stats(
        forest["stats"], days, skip, study_log.day_date(0, day_cutoff(mw.col)), surprises) if milestones.released() else forest["stats"]
    arrived = milestones.arrivals(stats, known, None if first or settings_open() else today)
    if not settings_open() and arrived != every.get(key):
        state["animals"] = dict(every, **{key: arrived})
        save_state(state)
    return dict(forest, visitors=milestones.visitors(stats, arrived, today), milestone_stats=stats)


def _surprise_days(cfg: dict, changed=None) -> dict:
    ""


    col, excluded, skip = mw.col, excluded_decks(cfg), phone_cards()
    key = (day_cutoff(col), frozenset(excluded), frozenset(skip))
    past = remembered("surprise_days", key, lambda: study_log.load_surprise_days(col.db, day_cutoff(col), excluded, skip))
    now = remembered("surprise_today", changed and (changed, *key),
                     lambda: study_log.load_surprise_days(col.db, day_cutoff(col), excluded, skip, today=True))
    return {k: past[k] | now[k] for k in past}


def _held(days: set, after: int = 1) -> frozenset:
    ""


    if settled():
        return frozenset()
    last = _last_shown("strike")
    return frozenset(d for d in events.strikes(days, after) if last is None or ago_date(d) > last)


def _last_shown(kind: str) -> str | None:
    ""

    state = load_state()
    shown = state.get("shown") if isinstance(state.get("shown"), dict) else {}

    days = [d for d in (shown.get(kind), state.get("strike_seen") if kind == "strike" else None)
            if isinstance(d, str) and d[:1].isdigit()]
    return max(days, default=None)


def _shows(kind: str, day: str, remember: bool) -> bool:
    ""



    if not settled():
        return _last_shown(kind) == day
    if remember:
        _remember_shown(kind, day)
    return True


def _remember_shown(kind: str, day: str) -> None:
    state = load_state()
    shown = state.get("shown") if isinstance(state.get("shown"), dict) else {}
    if shown.get(kind) != day:
        state["shown"] = dict(shown, **{kind: day})
        save_state(state)


def _new_cards_left(cfg: dict, changed=None, dids: list | None = None) -> bool:
    ""


    col, excluded, skip = mw.col, excluded_decks(cfg), phone_cards()
    return remembered("new_left", changed and (changed, frozenset(excluded), frozenset(skip), dids and tuple(dids)),
                      lambda: study_log.has_new_cards(col.db, excluded, skip, dids))


def apply(forest: dict, cfg: dict, test: bool, changed=None, did: int | None = None, skip: frozenset = frozenset()) -> tuple:
    ""






    level, rules = nature_level(cfg), nature_rules(cfg)
    days = forest.get("review_days") or set()
    dids = deck_ids(did, excluded_decks(cfg)) if did is not None and not test else None
    extras = {"nature": level, "craters": [], "strike": None, "doom": None, "fire": None,
              "strikeAfter": rules["strike_after"]}
    reviewing = days
    if not test:

        nature_days = _nature_days(cfg, forest, changed, own=did is not None)
        if did is not None:
            reviewing = nature_days
            forest = dict(forest, trees=forest_data.with_ponds(forest["trees"], _pond_days(cfg, changed), ago_date,
                                                               counts_since(cfg, day_cutoff(mw.col))))
        struck = None
        live = not settings_open()
        strike_since = strike_rule_since(level, rules["strike_after"], live)
        if level == "merciless":
            after = rules["strike_after"]
            out = events.merciless(forest["trees"], nature_days, _held(nature_days, after), after)
            if out["hits"] and settled() and live:
                _remember_shown("strike", ago_date(out["hits"][-1]))
            if out["latest"]:
                extras.update(strike_payload(out, ago_date(out["latest"]["ago"]), ago_date, live, strike_since))
            if out["hits"]:


                hit = out["hits"][-1]
                struck = mw.col.sched.today - hit
                reviews = sum(n for d, n in (forest.get("day_reviews") or {}).items() if d < hit)
                forest = forest_data.rebuild(forest, out["trees"], {d for d in days if d < hit}, reviews)
                forest["milestone_days"] = {d for d in days if d < hit}

            if out["doom"] and _shows("doom", ago_date(0), live):
                extras["doom"] = out["doom"]
        elif level == "wild":
            trees, fire = events.set_fire(forest["trees"], nature_days, forest_data.MAX_INDIVIDUAL_TREES,
                                          rules["fire_from"], rules["fire_heal"])


            kind = "smoke" if fire and fire["smoke"] else "fire" if fire and fire["trees"] else None
            if kind is None or _shows(kind, ago_date(fire["began"]), live):
                forest, extras["fire"] = dict(forest, trees=trees), fire
        start = str(cfg.get("ignore_before")) if since(cfg) is not None else None
        if start and counts_since(cfg, day_cutoff(mw.col)) is not None:


            start += " kept"
        forest = _animals(forest, struck, did, start, skip, _surprise_days(cfg, changed) if milestones.released() else None)
    forest = dict(forest, trees=events.mark_big_days(forest["trees"]))
    extras["stagnation"] = events.stagnation(forest["trees"], reviewing, rules["grass_after"])
    if extras["stagnation"] and not test and not _new_cards_left(cfg, changed, dids):
        extras["stagnation"] = 0.0
    if not test:
        extras["backlog"] = _backlog(cfg, changed)
        forest = dict(forest, trees=_mark_cured(forest["trees"], cfg, changed, dids))
    return keep_calm(forest, extras, cfg)


def keep_calm(forest: dict, extras: dict, cfg: dict) -> tuple:
    ""


    on = events.marks(nature_rules(cfg))
    extras = dict(extras, marks=on)
    if not on["crows"]:
        forest = dict(forest, trees=events.calm_trees(forest["trees"]))
    if not on["grass"] and "stagnation" in extras:
        extras["stagnation"] = 0.0
    if not on["tumbleweeds"] and extras.get("backlog"):

        backlog = extras["backlog"]
        extras["backlog"] = dict(backlog, hell=0.0, cleared=False)
        if backlog.get("cleared"):
            extras["cleared_quietly"] = True
    return forest, extras


def fire_line(extras: dict) -> str:
    ""

    fire = extras.get("fire")
    if not fire:
        return ""
    if fire.get("smoke"):
        missed = fire.get("from", events.FIRE_FROM) - 1
        if not missed:
            return t("events.smoke_is_rising_from_your_forest_study")
        return tn("events.smoke_is_rising_from_your_forest_n", missed)
    if fire["out"]:
        return t("events.the_last_of_the_fire_is")
    if not fire["news"]:
        return ""
    n = fire["trees"]

    return tn("events.a_fire_broke_out_while_you",
              n, trees=n, days=fire.get("heal", events.FIRE_HEAL_DAYS))


def strike_line(extras: dict) -> str:
    ""

    strike = extras.get("strike")
    if not strike or not strike["news"] or not strike.get("told"):
        return ""
    lost = strike["lost"]
    return tn("events.an_asteroid_took_your_forest_of", lost, trees=lost)


def news_line(extras: dict) -> str:
    ""

    line = strike_line(extras) or fire_line(extras)
    if line:
        return line
    backlog = extras.get("backlog")
    if backlog and backlog["cleared"]:
        return t("events.you_cleared_your_overdue_reviews_the")
    if extras.get("cleared_quietly"):
        return t("events.you_cleared_your_overdue_reviews")
    return ""


def mark_seen(key: str) -> None:
    ""

    state = load_state()
    if not _seen(state, key):
        state["strike_seen"] = key
    state["strike_seen_day"] = mw.col.sched.today
    save_state(state)
