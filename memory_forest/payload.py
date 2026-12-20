""


from __future__ import annotations

import datetime as _dt
import time
from types import SimpleNamespace

from aqt import mw

from . import (
    events_state,
    forest_data,
    heatmap_look,
    i18n,
    journal,
    live_weather,
    marks,
    milestones,
    news,
    presets,
    scene,
    study_log,
    year_log,
)
from .edition import debug_available, debug_edition, language
from .phone_note import phone_cards
from .recap import finished as finished_decks
from .recap import for_page as recap_for_page
from .scope import anki_today, changes, counts_since, day_cutoff, deck_ids, excluded_decks, since, trees_since
from .seasons import follow_season, season_returns
from .seasons import today as scenery_day
from .state import (
    ANIMATION_VALUES,
    MAX_WIDTH_DEFAULT,
    MAX_WIDTH_MAX,
    MAX_WIDTH_MIN,
    MODULE,
    TEST_TREES_DEFAULT,
    TEST_TREES_MAX,
    WEEK_START_DAYS,
    animation_mode,
    calendar_fill,
    calendar_on,
    calendar_shade,
    calendar_view,
    calendar_width,
    clamp_int,
    config,
    forget_remembered,
    hidden_visitors,
    keeps_suspended,
    layout,
    load_state,
    log,
    remembered,
    save_state,
    settings_open,
    shows_record,
    streak_from_start,
    streak_week,
    streak_week_since,
    week_start,
)


PAGE_LEAVES_OUT = ("mature", "day")



ZOOM_RELEASED = False


milestones.debugging = lambda: debug_available() and not debug_edition()

CALENDAR_DUE_DAYS = 800
NEW_TREE_GLOW_DAYS = 7

TEST_REVIEWS_PER_CARD, TEST_DAY_REVIEWS = 4, 40


TEST_SECS_PER_REVIEW = (5, 12)

TEST_LIT_EVERY = 5



_deep: dict[str, list] = {}


def _for_page(tree: dict) -> dict:
    return {k: v for k, v in tree.items() if k not in PAGE_LEAVES_OUT}


def deep_trees(key: str) -> list:
    ""
    return [_for_page(t) for t in _deep.get(key, [])]


_forest_cache: dict = {}

_logs: dict = {}

_answer_times: dict = {}


def after_sync() -> None:
    ""



    _logs.clear()
    _answer_times.clear()
    _forest_cache.clear()
    _deep.clear()
    forget_remembered()


def collection_loaded(_col=None) -> None:
    ""



    after_sync()


def _forest(did: int | None = None, cfg: dict | None = None, changed=None) -> dict:
    ""


    col = mw.col
    cfg = config() if cfg is None else cfg
    cutoff = day_cutoff(col)
    excluded, start, suspended, skip = excluded_decks(cfg), trees_since(cfg), keeps_suspended(cfg), phone_cards()
    counted = counts_since(cfg, cutoff)
    changed = changes() if changed is None else changed
    key = (changed, cutoff, frozenset(excluded), start, counted, suspended, frozenset(skip))
    cached = _forest_cache.get(did)
    if changed is not None and cached and cached[0] == key:
        return cached[1]
    started = time.perf_counter()
    dids = deck_ids(did, excluded) if did else None
    owner, log_ = _logs.get(did, (None, None))
    here = getattr(col, "path", None) or id(col)
    if owner != here:
        log_ = study_log.ReviewLog()
    rows = study_log.load_rows(col.db, cutoff, dids, excluded=excluded, since=start, suspended=suspended, skip=skip, log=log_)
    value = forest_data.build_forest(rows, cutoff, col.sched.today, time.time(), counted)
    log(f"built {len(value['trees'])} trees{f' for deck {did}' if did else ''} in {(time.perf_counter() - started) * 1000:.0f} ms")



    if did is not None:
        for kept in (_forest_cache, _logs):
            for other in [d for d in kept if d is not None and d != did]:
                del kept[other]
    _forest_cache[did] = (key, value)
    _logs[did] = (here, log_)
    return value


def _new_ancient_today(forest: dict, today: _dt.date, start: str | None = None) -> bool:
    ""







    state = load_state()
    days = sorted(t["day"] for t in forest["trees"] if t["stage"] == forest_data.ANCIENT)
    every = state.get("ancient") if isinstance(state.get("ancient"), dict) else {}
    key = "all" if start is None else f"from {start}"
    known = every.get(key, state.get("ancient_days") if key == "all" else None)
    event = state.get("ancient_event") == today.isoformat()
    turned = set() if known is None else set(days) - set(known)
    if not settings_open() and (known is None or turned):
        if turned:


            turned |= set(state.get("ancient_event_days") or []) if event else set()
            state.update(ancient_event=today.isoformat(), ancient_event_days=sorted(turned))
            event = True

        every = {k: sorted(set(v) | turned) for k, v in every.items() if isinstance(v, list)}
        state["ancient"] = dict(every, **{key: sorted(set(days) | set(known or []))})
        state.pop("ancient_days", None)
        save_state(state)
    return event and bool(set(state.get("ancient_event_days") or []) & set(days))


def _lit_by_deck(forest: dict, did: int, test: bool, cfg: dict, changed=None) -> dict:
    ""
    if test:
        lit = {t["ago"] for t in forest["trees"][::TEST_LIT_EVERY]}
    else:
        col = mw.col
        dids, suspended, skip = deck_ids(did, excluded_decks(cfg)), keeps_suspended(cfg), phone_cards()
        lit = remembered("deck_days", changed and (changed, day_cutoff(col), tuple(dids), suspended, frozenset(skip)),
                         lambda: study_log.load_deck_days(col.db, day_cutoff(col), dids, suspended, skip))
    trees = [dict(t, dim=t["ago"] not in lit) for t in forest["trees"]]
    return dict(forest, trees=trees, lit_count=sum(1 for t in trees if not t["dim"]))


def debug_tools(cfg: dict):
    ""

    if not debug_available(cfg):
        return None
    from . import debug_events, fake_forest
    return SimpleNamespace(debug_events=debug_events, fake_forest=fake_forest)


def payload(did: int | None = None, highlight: bool = False, show_forest: bool = True) -> dict:
    cfg = heatmap_look.follow_season(follow_season(config()))
    i18n.set_override(language(cfg))

    tools = debug_tools(cfg)
    test = bool(tools) and bool(cfg.get("test_forest", False))
    changed = None if test else changes()
    forest = (dict(tools.fake_forest.make(clamp_int(cfg.get("test_trees"), TEST_TREES_DEFAULT, 0, TEST_TREES_MAX)), test=True) if test
              else _forest(None if highlight else did, cfg, changed))
    if highlight and did:
        forest = _lit_by_deck(forest, did, test, cfg, changed)



    first = forest["trees"]
    first_week = bool(first) and first[0]["ago"] < NEW_TREE_GLOW_DAYS

    own = did if did and not highlight else None
    planted = forest["trees"]
    forest, extras = events_state.apply(forest, cfg, test, changed, own, frozenset() if test or not milestones.released() else _streak_skips(forest, cfg, own, changed))
    if tools:
        forest, extras = tools.debug_events.apply(forest, extras, cfg)
    now = _dt.datetime.now()
    today = anki_today()
    all_trees = forest["trees"]
    ann_all = milestones.anniversaries(all_trees, today)
    start = str(cfg.get("ignore_before")) if trees_since(cfg) is not None else None
    new_ancient = False if test or (did and not highlight) else _new_ancient_today(forest, today, start)

    forest = forest_data.merge_old(forest)
    drawn = len(forest["trees"])
    merged_count = len(all_trees) - drawn
    zoom = ZOOM_RELEASED or (debug_available(cfg) and not debug_edition(cfg))
    if zoom:
        _deep[str(did or "")] = all_trees[:merged_count]

    ann = [i - merged_count for i in ann_all if i >= merged_count]

    if first_week and all_trees and all_trees[-1]["ago"] == 0:
        ann = [len(all_trees) - 1]

    real, place, weather_error = live_weather.for_config(cfg)

    day = scenery_day(cfg)
    mood = scene.choose_mood(cfg, _dt.datetime.combine(day, now.time()), real, place)
    evs = scene.events(forest["stats"], today, new_ancient)
    _log_day(cfg, day, today, mood, forest, test, did)
    calendar = _calendar(forest, all_trees, cfg, test, changed, did, highlight)




    look_back = None if did or test else _recap(dict(forest, trees=all_trees), cfg, day, mood, changed, planted)


    if not did and len(all_trees) > 1 and news.settling_in(1):
        welcome = i18n.t("journal.grown_from_your_reviews_since", date=i18n.day_month_year(_dt.date.fromisoformat(all_trees[0]["date"])))
    else:
        welcome = ""

    return {


        "trees": [_for_page(t) for t in forest["trees"]],
        "stats": _page_stats(forest, cfg, test, did, highlight, changed, calendar),
        "visitors": milestones.for_page(forest["visitors"], mw.col.sched.today),

        **_more_visitors(forest, cfg, tools),
        "anniversaries": ann,
        "mood": mood,
        "journal": events_state.news_line(extras) or journal.journal(dict(forest, trees=all_trees), mood, today, ann_all, evs,
                                                                     extras.get("stagnation", 0.0)) or welcome,
        "events": evs,
        "merged": forest.get("merged"),
        "forestSeed": forest["forest_seed"],
        "dayNumber": today.toordinal(),
        "testForest": test,
        "animations": ANIMATION_VALUES[animation_mode(cfg)],
        "tooltips": True,
        "i18n": i18n.page_strings(),
        "zoom": zoom,
        "maxWidth": clamp_int(cfg.get("max_width"), MAX_WIDTH_DEFAULT, MAX_WIDTH_MIN, MAX_WIDTH_MAX),


        "layout": layout(cfg, deck_screen=bool(did)),
        "credit": mood.get("source") == "real",
        "weatherError": weather_error,
        "environmentName": i18n.scenery("env", mood["environment"]),
        **_scene_name(cfg, day),
        "inAnki": True,
        "channel": MODULE,
        "deckId": did,
        "deckName": mw.col.decks.name_if_exists(did) if did else None,
        "highlight": bool(highlight and did),
        "litCount": forest.get("lit_count"),


        "news": None if did or not show_forest else news.note(cfg, day, held=bool(look_back and look_back.get("entry") == "card")),
        "newDot": news.cog_dot(cfg),


        "recap": look_back,

        "showForest": show_forest,


        "calendar": _with_look(calendar, cfg, mood),
        **extras,
    }





def week_start_day(cfg: dict) -> int:
    ""

    chosen = week_start(cfg)
    if chosen != "system":
        return WEEK_START_DAYS[chosen]
    try:
        from aqt.qt import QLocale
        day = QLocale.system().firstDayOfWeek()
        return int(getattr(day, "value", day)) % 7
    except Exception:
        return WEEK_START_DAYS["monday"]


def _cards_changed(changed):
    ""




    return changed and (changed[0], changed[3])


def _by_day(name: str, cutoff: int, dids: list | None, excluded, begin: int | None, skip, changed, load) -> dict:
    ""


    key = changed and (_cards_changed(changed), cutoff, tuple(dids or ()), frozenset(excluded), begin, frozenset(skip))
    past = remembered(name, key, lambda: {ago: n for ago, n in load(begin).items() if ago > 0})
    out = dict(past)
    out.update(load(max(begin or 0, cutoff - study_log.DAY_SECS)))
    return out


def _day_reviews(cutoff: int, dids: list | None, excluded, begin: int | None, skip, changed) -> dict:
    ""



    name = ("day_reviews" if begin is None else "day_reviews_since") + (":deck" if dids else "")
    return _by_day(name, cutoff, dids, excluded, begin, skip, changed,
                   lambda since: study_log.load_day_reviews(mw.col.db, cutoff, dids, excluded, since, skip))


def _day_time(cutoff: int, dids: list | None, excluded, skip, changed, oldest: int, known: dict | None = None) -> list:
    ""


    seconds = known if known is not None else _by_day(
        "day_time" + (":deck" if dids else ""), cutoff, dids, excluded, None, skip, changed,
        lambda since: study_log.load_day_time(mw.col.db, cutoff, dids, excluded, skip, since))
    return [seconds.get(ago, 0) for ago in range(oldest, -1, -1)]


def _day_answer_time(cutoff: int, dids: list | None, excluded, skip, changed, oldest: int) -> list:
    ""


    here = tuple(dids or ())
    for other in [k for k in _answer_times if k and k != here]:
        del _answer_times[other]
    times = _answer_times.setdefault(here, study_log.AnswerTimes())
    days = remembered("day_answer_time", changed and (changed, cutoff, tuple(dids or ()), frozenset(excluded), frozenset(skip)),
                      lambda: times.read(mw.col.db, cutoff, dids, excluded, skip, _cards_changed(changed)))

    return [None if days.get(ago) is None else round(days[ago], 1) for ago in range(oldest, -1, -1)]


def _page_stats(forest: dict, cfg: dict, test: bool, did: int | None, highlight: bool, changed, calendar: dict) -> dict:
    ""






    stats = forest["stats"]
    if test:
        if not calendar or not calendar["daysOff"]:
            return stats
        days = calendar["days"]
        studied = {len(days) - 1 - i for i, n in enumerate(days) if n}
        streak, _longest = forest_data._streaks(studied, frozenset(calendar["daysOff"]))
        return dict(stats, streak=streak, streak_week=streak_week(cfg))
    begin, kept = since(cfg), trees_since(cfg) is None
    calendar_here = calendar_on("decks" if did else "main", cfg)

    from_start = begin is not None and (streak_from_start(cfg) or (calendar_here and not kept and not shows_record(cfg)))
    own = bool(did and highlight and calendar_here)
    cutoff, excluded, skip = day_cutoff(mw.col), excluded_decks(cfg), phone_cards()
    dids = deck_ids(did, excluded) if did and (own or not highlight) else None


    forest_days = forest.get("day_reviews")
    if forest_days is not None and (dids is None) == (did is None or highlight) and from_start != kept:
        days = set(forest_days)
    else:
        days = set(_day_reviews(cutoff, dids, excluded, begin if from_start else None, skip, changed))
    free = _free_days(cutoff, dids, excluded, skip, changed)
    streak, longest = forest_data._streaks(days, free | _days_off(cfg, cutoff, days, free))
    return dict(stats, streak=streak, longest_streak=longest, streak_week=streak_week(cfg))


def _more_visitors(forest: dict, cfg: dict, tools) -> dict:
    ""

    if not milestones.released():
        return {}
    return {
        "moreVisitors": True,

        "allVisitors": bool(tools) and bool(cfg.get("debug_animals_all_out")),
        "busyVisitors": bool(tools) and bool(cfg.get("debug_animals_busy")),

        "hiddenVisitors": hidden_visitors(cfg),

        "guide": milestones.guide(forest.get("milestone_stats") or forest["stats"], forest["visitors"]),
    }


def _streak_skips(forest: dict, cfg: dict, did: int | None, changed) -> frozenset:
    ""

    cutoff, excluded = day_cutoff(mw.col), excluded_decks(cfg)
    dids = deck_ids(did, excluded) if did else None
    free = _free_days(cutoff, dids, excluded, phone_cards(), changed)
    return free | _days_off(cfg, cutoff, set(forest.get("review_days") or ()), free)


def _days_off(cfg: dict, cutoff: int, review_days: set, free: frozenset, ago: int | None = None) -> frozenset:
    ""


    per_week, chosen = 7 - streak_week(cfg), streak_week_since(cfg)
    if not per_week or (chosen is None and ago is None):
        return frozenset()
    today = anki_today(cutoff)
    ago = (today - chosen).days if ago is None else ago
    return forest_data.days_off(review_days, free, per_week, ago, today, week_start_day(cfg)) if ago >= 0 else frozenset()


def _free_days(cutoff: int, dids: list | None, excluded, skip, changed) -> frozenset:
    ""

    runs = _free_runs(cutoff, dids, excluded, skip, changed)
    return frozenset(d for older, newer in runs for d in range(newer, older + 1))


def _free_runs(cutoff: int, dids: list | None, excluded, skip, changed) -> list:


    return remembered("free_days", changed and (_cards_changed(changed), cutoff, tuple(dids or ()), frozenset(excluded), frozenset(skip)),
                      lambda: study_log.load_free_days(mw.col.db, cutoff, dids, excluded, skip))


def _test_time(days: list, oldest: int) -> list:
    ""

    lo, hi = TEST_SECS_PER_REVIEW
    return [n * (lo + (oldest - i) * 7 % (hi - lo + 1)) for i, n in enumerate(days)]


def _calendar(forest: dict, trees: list, cfg: dict, test: bool, changed=None, did: int | None = None,
              highlight: bool = False) -> dict | None:
    ""






    if not calendar_on("decks" if did else "main", cfg):
        return None
    col = mw.col
    cutoff = day_cutoff(col)
    excluded, skip = excluded_decks(cfg), phone_cards()
    dids = deck_ids(did, excluded) if did and not test else None
    animals = not did or not highlight
    day_time = None
    if test:



        studied = forest.get("review_days")
        if studied is None:
            streak = forest["stats"]["streak"]
            studied = ({t["ago"] for t in trees} - {streak}) | set(range(streak))
        learned = {t["ago"]: t["n"] for t in trees}
        day_reviews = {ago: learned.get(ago, 0) * TEST_REVIEWS_PER_CARD or TEST_DAY_REVIEWS for ago in studied}
    elif dids and highlight:
        day_reviews = _day_reviews(cutoff, dids, excluded, trees_since(cfg), skip, changed)
    else:
        day_reviews, day_time = forest.get("day_reviews") or {}, forest.get("day_time")


    begin, forest_start, own = since(cfg), None, day_reviews
    hidden_before = None
    counted, counts_from = None if test else counts_since(cfg, cutoff), None
    if counted is not None:
        counts_from = study_log.day_date(counted, cutoff).isoformat()
    elif begin and not test and shows_record(cfg):
        forest_start = study_log.day_date((cutoff - 1 - begin) // study_log.DAY_SECS, cutoff).isoformat()
        day_reviews, day_time = _day_reviews(cutoff, dids, excluded, None, skip, changed), None
    elif begin and not test:
        hidden_before = study_log.day_date((cutoff - 1 - begin) // study_log.DAY_SECS, cutoff).isoformat()
    oldest = max(day_reviews, default=0)
    days = [day_reviews.get(ago, 0) for ago in range(oldest, -1, -1)]
    due = remembered("calendar_due", changed and (changed, cutoff, frozenset(excluded), frozenset(skip), tuple(dids or ())),
                     lambda: study_log.load_due(col.db, col.sched.today, CALENDAR_DUE_DAYS, excluded, skip, dids))
    return {"view": calendar_view(cfg), "shadeBy": calendar_shade(cfg), "weekStart": week_start_day(cfg), "start": study_log.day_date(oldest, cutoff).isoformat(), "days": days, "due": due,

            "planted": [[t["ago"], t["n"]] for t in trees],
            "animals": milestones.for_page(milestones.animal_days(forest.get("visitors") or [], trees, own, col.sched.today, test))
                       if animals else [],


            "time": _test_time(days, oldest) if test else _day_time(cutoff, dids, excluded, skip, changed, oldest, day_time),

            "answerTime": [] if test else _day_answer_time(cutoff, dids, excluded, skip, changed, oldest),


            "ponds": [[t["gap_from"], t["gap_to"]] for t in trees if t.get("gap") and t.get("gap_from") and t.get("gap_to")],
            "forestStart": forest_start,
            "hiddenBefore": hidden_before,

            "countsFrom": counts_from,
            "streakFromStart": streak_from_start(cfg),
            "marks": marks.important_days(col),


            "gone": [] if test or dids else sorted([ago, n, of] for ago, (n, of) in remembered(
                "deleted_cards", changed and (_cards_changed(changed), cutoff, frozenset(excluded), frozenset(skip)),
                lambda: study_log.load_deleted_cards(col.db, cutoff, excluded, skip)).items() if ago <= oldest),

            "free": [] if test else [r for r in _free_runs(cutoff, dids, excluded, skip, changed) if r[1] <= oldest],



            "daysOff": sorted(_days_off(cfg, cutoff, set(studied), frozenset(), oldest)) if test else sorted(_days_off(
                cfg, cutoff, {a for a, n in (own if (forest_start or counts_from) and streak_from_start(cfg) else day_reviews).items() if n},
                _free_days(cutoff, dids, excluded, skip, changed))),
            "browse": not test}


def _recap(forest: dict, cfg: dict, day: _dt.date, mood: dict, changed, planted: list | None = None) -> dict | None:
    ""
    try:
        cutoff, excluded = day_cutoff(mw.col), excluded_decks(cfg)
        free = _free_days(cutoff, None, excluded, phone_cards(), changed)
        off = _days_off(cfg, cutoff, set(forest.get("day_reviews") or ()), free)
        today = anki_today(cutoff)


        when = today if day == _dt.date.today() else day
        record = None
        if since(cfg) is not None and counts_since(cfg, cutoff) is None and shows_record(cfg):


            days = _day_reviews(cutoff, None, excluded, None, phone_cards(), changed)
            oldest = max(days, default=0)
            record = (days, dict(enumerate(reversed(_day_time(cutoff, None, excluded, phone_cards(), changed, oldest)))))
        return recap_for_page(forest, when, today, mw.col.sched.today, lambda ago: study_log.day_date(ago, cutoff),
                              free, off, week_start_day(cfg), lambda cal: _with_look(cal, cfg, mood), planted, record,
                              lambda year: _finished_decks(year, cutoff, excluded))
    except Exception as e:
        log(f"could not work out the year's recap: {e!r}")
        return None






_finished_cache: dict = {}


def _finished_decks(year: int, cutoff: int, excluded: set) -> list:
    ""
    db = mw.col.db
    names = {d.id: d.name for d in mw.col.decks.all_names_and_ids(include_filtered=False)}



    cards = tuple(db.all("select did, count(), sum(queue = 0), sum(queue < 0) from cards group by did"))
    key = (year, cutoff, cards, tuple(sorted(names.items())), tuple(sorted(excluded)))
    if _finished_cache.get("key") != key:

        rows = study_log.load_deck_firsts(db, excluded, study_log.day_start(_dt.date(year, 1, 1), cutoff) * 1000)
        day = lambda ms: study_log.day_date((cutoff - 1 - ms // 1000) // study_log.DAY_SECS, cutoff)
        _finished_cache.update(key=key, value=finished_decks(rows, names, year, day, frozenset(excluded)))
    return _finished_cache["value"]


def _log_day(cfg: dict, day: _dt.date, today: _dt.date, mood: dict, forest: dict, test: bool, did) -> None:
    ""

    if test or did or not forest["stats"].get("today_reviews") or day != _dt.date.today():
        return
    try:
        year_log.record(mw.col, cfg, today, mood, shown=day)
    except Exception as e:
        log(f"could not keep the day for next year's recap: {e}")


def _with_look(cal: dict | None, cfg: dict, mood: dict) -> dict | None:
    ""


    size = {"width": calendar_width(cfg), "fill": calendar_fill(cfg)}
    return None if cal is None else dict(cal, look=heatmap_look.page_look(cfg, mood), size=size)


def _scene_name(cfg: dict, today: _dt.date) -> dict:
    ""

    key = presets.match(cfg)
    if key == presets.FOREST_PRESETS[0].key:
        return {}
    if key == "daily":
        pick = presets.todays(cfg, today)
        return {"sceneName": i18n.tx(pick.name),
                "sceneTip": i18n.t("panel.todays_scenery_from_surprise_me_daily")}
    if key == presets.CUSTOM:
        name = i18n.scenery("env", cfg["environment"]) if cfg.get("environment") in scene.ENVIRONMENTS else ""
        return {"sceneName": name, "sceneTip": i18n.t("panel.your_own_mix_from_customize_in")} if name else {}
    spec = presets.by_key()[key]
    name = i18n.tx(spec.name)
    back = season_returns(cfg, today)
    if back:
        return {"sceneName": name,
                "sceneTip": i18n.t("panel.seasonal_scenery_for_this_week_only", date=i18n.day_month(back))}
    if spec.season:
        last = presets.season_ends(spec, today) - _dt.timedelta(days=1)
        return {"sceneName": name, "sceneTip": i18n.t("panel.seasonal_scenery_here_until_date", date=i18n.day_month(last))}
    return {"sceneName": name}
