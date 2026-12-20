""





















from __future__ import annotations

import zlib

if __package__:
    from .i18n import N_
    from .numeric import median
else:
    from i18n import N_
    from numeric import median

NATURE_LABELS = {"peaceful": N_("events.peaceful"), "wild": N_("events.wild"), "merciless": N_("events.merciless")}
DEFAULT_NATURE = "peaceful"





NATURE_NOTES = {
    "peaceful": N_("events.miss_a_day_nothing_is_lost"),
    "wild": N_("events.miss_n_days_in_a_row_smoke"),
    "merciless": N_("events.miss_n_days_of_reviews_an_asteroid"),
}

NATURE_SWITCH_NOTE = N_("events.switch_back_any_time_and_every")
BAD_HABITS_NOTE = N_("events.bad_habits_leave_marks_too")


def nature_level(value) -> str:
    ""
    return value if isinstance(value, str) and value in NATURE_LABELS else DEFAULT_NATURE


def calm(level: str) -> bool:
    ""
    return level == "peaceful"




STRIKE_NEWS_DAYS = 7

CRATER_GONE_DAYS = 400





FIRE_FROM, FIRE_PER_DAY, FIRE_MAX, FIRE_HEAL_DAYS = 3, 0.05, 0.5, 7




BIG_DAY_WINDOW, BIG_DAY_JUMP, BIG_DAY_MORE, BIG_DAY_HISTORY = 14, 1.25, 2, 7




STAGNANT_AFTER, STAGNANT_FULL, STAGNANT_REVIEWING = 7, 30, 3





REVIEW_HELL_TIMES, REVIEW_HELL_MIN, REVIEW_HELL_USUAL_DAYS = 2, 30, 30


BACKLOG_CLEARED_WITHIN = 7



CURED_DAYS = 7


LOOKBACK_DAYS = 3660





MARKS = ("crows", "grass", "tumbleweeds")

NUMBERS = {
    "strike_after": ("merciless", 1, 1, 14),
    "fire_from": ("wild", FIRE_FROM, 1, 14),
    "fire_heal": ("wild", FIRE_HEAL_DAYS, 1, 30),
    "grass_after": (None, STAGNANT_AFTER, 3, 60),
}


def own_rules(level: str) -> dict:
    ""
    out = {m: not calm(level) for m in MARKS}
    out.update({key: own for key, (_level, own, _lo, _hi) in NUMBERS.items()})
    return out


def custom_values(level: str, raw) -> dict:
    ""


    own, out = own_rules(level), {}
    if not isinstance(raw, dict):
        return out
    for key, value in raw.items():
        if key in MARKS:
            if isinstance(value, bool) and value != own[key]:
                out[key] = value
        elif key in NUMBERS:
            belongs, _own, lo, hi = NUMBERS[key]
            if belongs not in (None, level) or type(value) is not int or not lo <= value <= hi:
                continue
            if value != own[key]:
                out[key] = value
    return out


def rules(level: str, raw=None) -> dict:
    ""
    return dict(own_rules(level), **custom_values(level, raw))


def missed_now(review_days: set) -> int:
    ""
    run = 0
    while run < LOOKBACK_DAYS and run not in review_days:
        run += 1
    return run


def _runs(review_days: set, oldest: int) -> list:
    ""

    out, start = [], None
    for d in range(oldest, 0, -1):
        if d in review_days:
            if start is not None:
                out.append((start, d + 1))
            start = None
        elif start is None:
            start = d
    if start is not None:
        out.append((start, 1))
    return out


def strikes(review_days: set, after: int = 1) -> list:
    ""


    if not review_days:
        return []
    return [start - (after - 1) for start, end in _runs(review_days, min(max(review_days), LOOKBACK_DAYS))
            if start - end + 1 >= after]


def _streak_before(review_days: set, ago: int) -> int:
    ""
    d = ago
    while d not in review_days and d < LOOKBACK_DAYS:
        d += 1
    run = 0
    while d + run in review_days:
        run += 1
    return run


def _wipe(trees: list, hits: list, review_days: set) -> tuple:
    ""




    craters, latest, prev = [], None, None
    for ago in hits:
        lost = [t for t in trees if t["ago"] >= ago and (prev is None or t["ago"] < prev)]
        prev = ago
        if lost:
            latest = {"ago": ago, "lost": len(lost), "streak": _streak_before(review_days, ago), "before": lost}
            if ago <= CRATER_GONE_DAYS:
                craters.append({k: v for k, v in latest.items() if k != "before"})
    kept = [t for t in trees if not hits or t["ago"] < hits[-1]]
    if hits and kept and kept[0].get("gap"):

        kept[0] = {k: v for k, v in kept[0].items() if k != "gap"}
    return craters, latest, kept


def merciless(trees: list, review_days: set, hold: frozenset = frozenset(), after: int = 1) -> dict:
    ""









    hits = [d for d in strikes(review_days, after) if d not in hold]
    craters, latest, kept = _wipe(trees, hits, review_days)
    doom, missed = None, missed_now(review_days)
    if review_days and 0 not in review_days and 1 <= missed <= after:
        doom = {"missed": missed, "grace": after, "left": after - missed}
    return {"hits": hits, "trees": kept, "craters": craters, "latest": latest, "doom": doom}


def fire_state(review_days: set, fire_from: int = FIRE_FROM, heal: int = FIRE_HEAL_DAYS) -> dict | None:
    ""





    if not review_days:
        return None
    share, healed, run, missed, began, epoch, out = 0.0, 0, 0, 0, None, 0, False
    for d in range(min(max(review_days), LOOKBACK_DAYS), -1, -1):
        if d in review_days:
            run = 0
            if share:
                healed += 1
                if healed >= heal:
                    share, out = 0.0, d == 0
        elif d:
            run += 1
            out = False
            if run >= fire_from:
                if not share:
                    began = d + run - 1
                    epoch = sum(1 for x in review_days if x > began)
                    missed = 0
                share = min(FIRE_MAX, max(share, FIRE_PER_DAY * (run - fire_from + 1)))
                healed, missed = 0, max(missed, run)
    if not share and not out:
        return None

    news = bool(share) and (healed == 0 or (healed == 1 and 0 in review_days))
    return {"share": share, "healed": healed, "missed": missed, "began": began, "epoch": epoch, "out": out, "news": news}


def smoke_state(review_days: set, fire_from: int = FIRE_FROM, heal: int = FIRE_HEAL_DAYS) -> dict | None:
    ""



    run = missed_now(review_days) - 1
    if not review_days or run != fire_from - 1 or fire_state(review_days, fire_from, heal):
        return None
    return {"began": run, "epoch": sum(1 for x in review_days if x > run)}


def _fire_lot(trees: list, share: float, began: int, epoch: int, limit: int | None) -> set:
    ""


    pool = [t for t in (trees[-limit:] if limit else trees) if t["ago"] > began]
    n = min(len(pool), max(1, round(share * len(pool)))) if pool else 0
    lot = lambda t: zlib.crc32(f"fire|{t.get('seed', t['ago'])}|{epoch}".encode())
    return {id(t) for t in sorted(pool, key=lot)[:n]}


def set_fire(trees: list, review_days: set, limit: int | None = None, fire_from: int = FIRE_FROM,
             heal: int = FIRE_HEAL_DAYS) -> tuple:
    ""





    st = fire_state(review_days, fire_from, heal)
    if st is None:
        warn = smoke_state(review_days, fire_from, heal)
        if warn is None:
            return trees, None
        smoking = _fire_lot(trees, FIRE_PER_DAY, warn["began"], warn["epoch"], limit)
        info = {"left": 0, "trees": 0, "missed": fire_from - 1, "began": warn["began"], "out": False, "news": False,
                "smoke": len(smoking), "from": fire_from, "heal": heal}
        return [dict(t, smoke=1) if id(t) in smoking else t for t in trees], info
    info = {"left": 0, "trees": 0, "missed": st["missed"], "began": st["began"], "out": st["out"], "news": st["news"], "smoke": 0,
            "from": fire_from, "heal": heal}
    if not st["share"]:
        return trees, info
    burning = _fire_lot(trees, st["share"], st["began"], st["epoch"], limit)
    burn = round(1 - st["healed"] / heal, 3)
    info.update(left=heal - st["healed"], trees=len(burning))
    return [dict(t, burn=burn) if id(t) in burning else t for t in trees], info





TIMELINE_KINDS = ("study", "review", "away")
TIMELINE_HAPPENINGS = ("leech", "cure")
TIMELINE_MAX_DAYS, TIMELINE_MAX_HAPPENINGS = 3650, 50


def timeline_steps(raw) -> list:
    ""


    out, total = [], 0
    for step in raw if isinstance(raw, list) else []:
        if not (isinstance(step, list) and len(step) == 2 and type(step[1]) is int):
            continue
        if step[0] in TIMELINE_KINDS:
            n = min(step[1], TIMELINE_MAX_DAYS - total)
            total += max(0, n)
        elif step[0] in TIMELINE_HAPPENINGS:
            n = min(step[1], TIMELINE_MAX_HAPPENINGS)
        else:
            continue
        if n > 0:
            out.append([step[0], n])
    return out


def timeline_days(steps: list) -> tuple:
    ""





    days = [s for s in steps if s[0] in TIMELINE_KINDS]
    span = sum(n for _kind, n in days)
    ago, new, reviewed, happened = span, [], set(), []
    for kind, n in steps:
        if kind in TIMELINE_HAPPENINGS:
            happened.append((kind, ago, n))
            continue
        for _ in range(n):
            if kind != "away":
                reviewed.add(ago)
            if kind == "study":
                new.append(ago)
            ago -= 1
    if days and days[-1][0] != "away":
        reviewed.add(0)
    return span, new, reviewed, happened


def mark_big_days(trees: list) -> list:
    ""


    out = []



    oldest_first = all(a["ago"] > b["ago"] for a, b in zip(trees, trees[1:]))
    for i, t in enumerate(trees):
        t = {k: v for k, v in t.items() if k != "big"}
        if i >= BIG_DAY_HISTORY:
            if oldest_first:
                window, j = [], i - 1
                while j >= 0 and trees[j]["ago"] <= t["ago"] + BIG_DAY_WINDOW:
                    window.append(trees[j]["n"])
                    j -= 1
            else:
                window = [u["n"] for u in trees[:i] if t["ago"] < u["ago"] <= t["ago"] + BIG_DAY_WINDOW]
            best = max(window, default=0)
            if best and t["n"] >= best * BIG_DAY_JUMP and t["n"] >= best + BIG_DAY_MORE:
                t["big"] = best
        out.append(t)
    return out


def stagnation(trees: list, review_days: set, after: int = STAGNANT_AFTER) -> float:
    ""


    if not trees or not any(d in review_days for d in range(STAGNANT_REVIEWING)):
        return 0.0
    idle = trees[-1]["ago"]
    if idle < after:
        return 0.0
    return min(1.0, (idle - after + 1) / (STAGNANT_FULL - STAGNANT_AFTER + 1))


def usual_reviews(day_counts: list) -> float:
    ""
    counts = [n for n in day_counts if n > 0]
    return float(median(counts)) if counts else 0.0


def review_hell(overdue: int, usual: float) -> float:
    ""
    limit = max(REVIEW_HELL_MIN, REVIEW_HELL_TIMES * usual)
    if overdue <= limit:
        return 0.0
    return min(1.0, overdue / limit - 1)


def backlog_cleared(overdue: int, today: int, hell_day: int | None, cleared_day: int | None) -> bool:
    ""


    if cleared_day == today:
        return True
    return (overdue == 0 and hell_day is not None and 0 <= today - hell_day <= BACKLOG_CLEARED_WITHIN
            and (cleared_day is None or cleared_day < hell_day))


def marks(r: dict) -> dict:
    ""
    return {m: bool(r[m]) for m in MARKS}


def calm_trees(trees: list) -> list:
    ""

    return [{k: v for k, v in t.items() if k != "leeches"} if t.get("leeches") else t for t in trees]
