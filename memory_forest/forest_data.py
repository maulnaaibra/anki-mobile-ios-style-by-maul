""












from __future__ import annotations

import datetime as _dt
import hashlib

if __package__:
    from .memory import retrievability, stability
    from .milestones import visitors
    from .numeric import median
    from .study_log import DAY_SECS, Rows, day_date, days_ago
else:
    from memory import retrievability, stability
    from milestones import visitors
    from numeric import median
    from study_log import DAY_SECS, Rows, day_date, days_ago


MATURE_DAYS = 21
OLD_DAYS = 180
ANCIENT_DAYS = 365
SEEDLING, SAPLING, YOUNG, MATURE, OLD, ANCIENT = range(6)

SAPLING_LEARNING_SHARE = 0.5


CROWN_SIZE_CARDS = (15, 40)

PINE_PERCENT = 34

HEALTH_THRESHOLDS = (0.12, 0.25, 0.45)

HEALTH_MIN_STAGE = MATURE



BREAK_DAYS = 7



TREES_PER_POND = 20




MAX_INDIVIDUAL_TREES = 730


def _seed(day: int) -> int:
    return int.from_bytes(hashlib.sha1(f"anki-forest-{day}".encode()).digest()[:4], "big") & 0x7FFFFFFF


def make_tree(day: int, ago: int, date: str, n: int, stage: int, health: int,
          remembered: float, strength: float, struggling: int, measured: bool = True) -> dict:
    ""
    seed = _seed(day)
    return {
        "day": day,
        "ago": ago,
        "date": date,
        "n": n,
        "stage": stage,
        "size": 0 if n < CROWN_SIZE_CARDS[0] else 1 if n < CROWN_SIZE_CARDS[1] else 2,
        "health": health,
        "kind": 1 if seed % 100 < PINE_PERCENT else 0,
        "seed": seed,
        "remembered": round(remembered, 3),
        "strength": round(strength, 1),
        "struggling": struggling,
        "measured": measured,
    }


def make_forest(trees: list, streak: int, longest: int, reviews: int, today_reviews: int) -> dict:
    stats = {
        "trees": len(trees),
        "cards": sum(t["n"] for t in trees),
        "ancient": sum(1 for t in trees if t["stage"] == ANCIENT),
        "old": sum(1 for t in trees if t["stage"] == OLD),
        "young": sum(1 for t in trees if t["stage"] == YOUNG),
        "yellowing": sum(1 for t in trees if t["health"] > 0),
        "streak": streak,
        "longest_streak": longest,
        "reviews": reviews,
        "today_reviews": today_reviews,
        "forest_age": trees[0]["ago"] if trees else 0,
        "oldest_date": trees[0]["date"] if trees else None,
        "planted_today": bool(trees and trees[-1]["ago"] == 0),
        "today_cards": trees[-1]["n"] if trees and trees[-1]["ago"] == 0 else 0,
        "ponds": sum(1 for t in trees if t.get("gap")),
        "mature_cards": sum(t.get("mature", 0) for t in trees),
    }
    return {"trees": trees, "stats": stats, "visitors": visitors(stats),
            "forest_seed": trees[0]["seed"] if trees else 0}


def _stage(strengths: list, learning_share: float, is_today: bool) -> int:
    if is_today:
        return SEEDLING
    if not strengths or learning_share > SAPLING_LEARNING_SHARE:
        return SAPLING
    m = median(strengths)
    if m >= ANCIENT_DAYS:
        return ANCIENT
    if m >= OLD_DAYS:
        return OLD
    if m >= MATURE_DAYS:
        return MATURE
    return YOUNG


def _health(struggling_share: float) -> int:
    level = 0
    for threshold in HEALTH_THRESHOLDS:
        if struggling_share >= threshold:
            level += 1
    return level


def rebuild(forest: dict, trees: list, review_days: set | None = None, reviews: int | None = None) -> dict:
    ""



    days = forest.get("review_days") or set() if review_days is None else review_days
    streak, longest = _streaks(set(days))
    s = forest["stats"]
    out = dict(forest, **make_forest(trees, streak, longest, s["reviews"] if reviews is None else reviews, s["today_reviews"]))
    if "lit_count" in forest:
        out["lit_count"] = sum(1 for t in trees if not t.get("dim"))
    return out


def _streaks(review_days: set, free: frozenset = frozenset()) -> tuple:
    ""


    if not review_days:
        return 0, 0
    current, d = 0, 0
    while d in review_days or d in free or d == 0:
        current += d in review_days
        d += 1
    longest = run = 0
    for d in range(max(review_days), -1, -1):
        run = run + 1 if d in review_days else run if d in free else 0
        longest = max(longest, run)
    return current, longest


def milestone_stats(stats: dict, review_days: set, skip: frozenset, today: _dt.date, surprise_days: dict | None = None) -> dict:
    ""








    days = set(review_days)
    if not days:
        return dict(stats, milestone_streak=0, milestone_streak_now=0, study_days=0, longest_away=0)
    current, longest = _streaks(days, skip)
    away = run = 0
    for d in range(max(days), -1, -1):
        if d in days:
            away, run = max(away, run), 0
        else:
            run += 1
    def date(d):
        return today - _dt.timedelta(days=d)
    studied = {date(d) for d in days}
    months = {}
    for day in studied:
        months.setdefault((day.year, day.month), set()).add(day.day)

    full = False
    for (y, m) in months:
        first = _dt.date(y, m, 1)
        last = (first.replace(day=28) + _dt.timedelta(days=4)).replace(day=1) - _dt.timedelta(days=1)
        if last > today:
            continue
        if all((today - d_).days in days or (today - d_).days in skip
               for d_ in (first + _dt.timedelta(days=i) for i in range(last.day))):
            full = True
            break
    years = {}
    for (y, m) in months:
        years.setdefault(y, set()).add(m)

    try:
        born = _dt.date.fromisoformat(str(stats.get("oldest_date") or ""))
    except ValueError:
        born = date(max(days))

    def birthday_in(y):
        try:
            return _dt.date(y, born.month, born.day)
        except ValueError:
            return _dt.date(y, 2, 28)
    birthday = any(birthday_in(y) in studied for y in range(born.year + 1, today.year + 1))
    extra = surprise_days or {}
    weekend = any(day.weekday() == 5 and day + _dt.timedelta(days=1) in studied for day in studied)
    january = any(day.month == 1 and day.day <= 7 for day in studied)

    def any_of(name):
        return bool(set(extra.get(name) or ()) & days)
    return dict(stats, weekend=weekend, january=january, morning=any_of("morning"), evening=any_of("evening"),
                clean_day=any_of("clean"), cleared_day=any_of("cleared"), milestone_streak=longest, milestone_streak_now=current, study_days=len(days), longest_away=away, full_month=full,
                birthday_studied=birthday, all_months=any(len(ms) == 12 for ms in years.values()))


def days_off(review_days: set, free: frozenset, per_week: int, since: int | None, today: _dt.date, week_start: int) -> frozenset:
    ""



    if not per_week or since is None or not review_days:
        return frozenset()
    used: dict = {}
    out = []
    for d in range(min(since, max(review_days)), 0, -1):
        if d in review_days or d in free:
            continue
        day = today - _dt.timedelta(days=d)
        week = (day - _dt.timedelta(days=((day.weekday() + 1) % 7 - week_start) % 7)).toordinal()
        if used.get(week, 0) < per_week:
            used[week] = used.get(week, 0) + 1
            out.append(d)
    return frozenset(out)


def _breaks(review_days: set, oldest: int, counts_from: int | None = None) -> list:
    ""



    if counts_from is not None:
        oldest = min(oldest, counts_from)
    out = []
    gap = 0
    for d in range(oldest, -1, -1):
        if d in review_days:
            if gap >= BREAK_DAYS:
                out.append((d, gap))
            gap = 0
        else:
            gap += 1
    return out


POND_KEYS = ("gap", "gap_from", "gap_to")


def _ponds(trees: list, breaks: list, date_of) -> None:
    ""





    ponds: list = []
    for resumed, length in breaks:
        i = next((k for k, t in enumerate(trees) if t["ago"] <= resumed), len(trees))
        if ponds and i <= ponds[-1][0] + 1:
            ponds[-1][1] += length
            ponds[-1][3] = resumed + 1
        else:
            ponds.append([i, length, resumed + length, resumed + 1])


    kept = 0
    for i, days, began, ended in ponds:
        if kept >= max(1, i // TREES_PER_POND):
            continue
        kept += 1
        tree = trees[min(i, len(trees) - 1)]
        tree.update(gap=days, gap_from=date_of(began), gap_to=date_of(ended))


def with_ponds(trees: list, review_days: set, date_of, counts_from: int | None = None) -> list:
    ""


    out = [{k: v for k, v in t.items() if k not in POND_KEYS} for t in trees]
    if out:
        _ponds(out, _breaks(review_days, out[0]["ago"], counts_from), date_of)
    return out


def build_forest(rows: Rows, day_cutoff: int, today: int, now_ts: float | None = None,
                 counts_from: int | None = None) -> dict:
    ""





    now_ts = now_ts if now_ts is not None else day_cutoff - DAY_SECS / 2
    cohorts: dict = {}
    for cid, ctype, queue, ivl, data in rows.cards:
        first_last = rows.first_last.get(cid)
        first_ms = first_last[0] if first_last else cid
        d = days_ago(first_ms / 1000, day_cutoff)
        if d < 0:
            continue
        c = cohorts.setdefault(d, {"n": 0, "learning": 0, "strengths": [], "struggling": 0, "r": [], "suspended": 0})
        c["n"] += 1
        stab = stability(data)
        if ctype == 1:
            c["learning"] += 1
        else:
            c["strengths"].append(stab if stab is not None else max(ivl, 0))


        if queue == -1:
            c["suspended"] += 1
            continue
        if ctype == 3 or cid in rows.recent_lapses:
            c["struggling"] += 1
        if stab is not None and first_last:
            elapsed = max(0.0, (now_ts - first_last[1] / 1000) / DAY_SECS)
            c["r"].append(retrievability(stab, elapsed, data))



    def per_day(cids: set) -> dict:
        out: dict = {}
        for cid in cids:
            fl = rows.first_last.get(cid)
            d = days_ago((fl[0] if fl else cid) / 1000, day_cutoff)
            if d >= 0:
                out[d] = out.get(d, 0) + 1
        return out
    leeches = per_day(rows.leeches)

    trees = []
    for d in sorted(cohorts, reverse=True):
        c = cohorts[d]
        n = c["n"]


        active = n - c["suspended"]
        stage = _stage(c["strengths"], c["learning"] / n, d == 0)
        health = _health(c["struggling"] / active) if active and stage >= HEALTH_MIN_STAGE else 0
        strength = round(median(c["strengths"]), 1) if c["strengths"] else 0
        measured = bool(active) and len(c["r"]) >= active / 2
        remembered = sum(c["r"]) / len(c["r"]) if c["r"] else 1 - c["struggling"] / active if active else 1.0
        t = make_tree(today - d, d, day_date(d, day_cutoff).isoformat(), n, stage, health,
                  remembered, strength, c["struggling"], measured)
        t["mature"] = sum(1 for s in c["strengths"] if s >= MATURE_DAYS)
        if c["suspended"]:
            t["suspended"] = c["suspended"]
        if leeches.get(d):
            t["leeches"] = leeches[d]
        trees.append(t)

    if trees:
        _ponds(trees, _breaks(rows.review_days, trees[0]["ago"], counts_from), lambda d: day_date(d, day_cutoff).isoformat())

    current, longest = _streaks(rows.review_days)
    forest = make_forest(trees, current, longest, rows.total_reviews, rows.today_reviews)
    forest["review_days"] = rows.review_days
    forest["day_reviews"] = rows.day_reviews
    forest["day_time"] = rows.day_time
    return forest


def merge_old(forest: dict, limit: int = MAX_INDIVIDUAL_TREES) -> dict:
    ""





    trees = forest["trees"]
    if len(trees) <= limit:
        return forest
    old, kept = trees[:len(trees) - limit], trees[len(trees) - limit:]
    merged = {
        "count": len(old),
        "cards": sum(t["n"] for t in old),
        "ancient": sum(1 for t in old if t["stage"] == ANCIENT),
        "ponds": sum(1 for t in old if t.get("gap")),
        "from_date": old[0]["date"],
        "to_date": old[-1]["date"],
        "from_ago": old[0]["ago"],
        "to_ago": old[-1]["ago"],
    }
    return dict(forest, trees=kept, merged=merged)
