""






from __future__ import annotations

import bisect
import datetime as _dt
from collections.abc import Iterable
from dataclasses import dataclass, field

if __package__:
    from .numeric import median
else:
    from numeric import median

DAY_SECS = 86400

LAPSE_WINDOW_DAYS = 7



STUDY_TYPES = "(0, 1, 2, 3)"

ANSWERED = f"ease > 0 and type in {STUDY_TYPES}"







def _preview(r: str = "") -> str:
    ""
    return f"({r}type = 3 and ({r}lastIvl < 0 or {r}factor = 0))"


PREVIEW = _preview()

TREE_ANSWER = f"{ANSWERED} and not {PREVIEW}"
TREE_ANSWER_R = f"r.ease > 0 and r.type in {STUDY_TYPES} and not {_preview('r.')}"



HOME_DUE = "case when c.odid != 0 and c.odue != 0 then c.odue else c.due end"
HAS_DUE_DAY = "c.type != 0 and c.queue in (2, 3, 4)"

TIMESTAMP = 1_000_000_000



ACTIVE_DAYS = 60



CURED_IVL = 21


@dataclass
class Rows:
    ""

    cards: list
    first_last: dict
    recent_lapses: set
    review_days: set
    total_reviews: int
    today_reviews: int
    leeches: set = field(default_factory=set)
    day_reviews: dict = field(default_factory=dict)
    day_time: dict = field(default_factory=dict)


def load_rows(db, day_cutoff: int, dids: list | None = None,
              excluded: Iterable | None = None, since: int | None = None, suspended: bool = False,
              skip: Iterable | None = None, log: ReviewLog | None = None) -> Rows:
    ""













    in_decks, only = _filters(dids, excluded, skip)
    since_ms = int(since) * 1000 if since else 0

    after = only + (f" and id >= {since_ms}" if since_ms else "")
    cards = db.all(
        "select c.id, c.type, c.queue, c.ivl, c.data "
        "from cards c "
        f"where c.type != 0{'' if suspended else ' and c.queue != -1'}{in_decks}"
    )
    first_last, day_reviews, day_time = (log or ReviewLog()).read(db, day_cutoff, only, since_ms)
    if since_ms:
        cards = [row for row in cards if first_last.get(row[0], (row[0],))[0] >= since_ms]
    lapse_since_ms = (day_cutoff - LAPSE_WINDOW_DAYS * DAY_SECS) * 1000
    recent_lapses = {
        row[0] for row in db.all(f"select distinct cid from revlog where type = 1 and ease = 1 and id > ?{after}", lapse_since_ms)
    }

    total, today = sum(day_reviews.values()), day_reviews.get(0, 0)

    active_ms = (day_cutoff - ACTIVE_DAYS * DAY_SECS) * 1000
    active = {cid for cid, (_first, last) in first_last.items() if last >= active_ms}
    leeches = {row[0] for row in db.all(
        f"select c.id from cards c join notes n on n.id = c.nid where lower(n.tags) like '% leech %' "
        f"and c.ivl < {CURED_IVL}{in_decks}")} & active
    return Rows(cards, first_last, recent_lapses, set(day_reviews), total, today, leeches, dict(day_reviews),
                {d: ms // 1000 for d, ms in day_time.items()})


def undone(db, newest: int) -> bool:
    ""

    return bool(newest) and not db.scalar("select exists (select 1 from revlog where id = ?)", newest)


class ReviewLog:
    ""









    def __init__(self):
        self.key = None
        self.newest = 0
        self.first_last: dict = {}
        self.day_reviews: dict = {}
        self.day_time: dict = {}

    def read(self, db, day_cutoff: int, only: str, since_ms: int) -> tuple:
        ""

        key = (day_cutoff, only, since_ms)
        newest = db.scalar("select max(id) from revlog") or 0
        if key != self.key or newest < self.newest or undone(db, self.newest):
            self._read_all(db, day_cutoff, only, since_ms, newest)
            self.key = key
        elif newest > self.newest:
            self._add(db, day_cutoff, only, since_ms, newest)
        self.newest = newest
        return self.first_last, self.day_reviews, self.day_time

    def _read_all(self, db, day_cutoff: int, only: str, since_ms: int, newest: int) -> None:


        self.first_last = {
            cid: (first, last)
            for cid, first, last in db.all(
                f"select cid, min(id), max(id) from revlog not indexed "
                f"where {TREE_ANSWER} and id <= ?{only} group by cid", newest)
        }
        since = f" and id >= {since_ms}" if since_ms else ""
        days = db.all(
            f"select (? - 1 - id / 1000) / {DAY_SECS}, count(), sum(time) from revlog "
            f"where {ANSWERED} and id < ? and id <= ?{only}{since} group by 1",
            day_cutoff, day_cutoff * 1000, newest,
        )
        self.day_reviews = {d: n for d, n, _ms in days}
        self.day_time = {d: ms for d, _n, ms in days}

    def _add(self, db, day_cutoff: int, only: str, since_ms: int, newest: int) -> None:
        for cid, rid, took, preview in db.all(f"select cid, id, time, {PREVIEW} from revlog where id > ? and id <= ? and {ANSWERED}"
                                              f"{only}", self.newest, newest):
            if not preview:
                first, last = self.first_last.get(cid, (rid, rid))
                self.first_last[cid] = (min(first, rid), max(last, rid))
            if rid < day_cutoff * 1000 and rid >= since_ms:
                day = (day_cutoff - 1 - rid // 1000) // DAY_SECS
                self.day_reviews[day] = self.day_reviews.get(day, 0) + 1
                self.day_time[day] = self.day_time.get(day, 0) + took


def _filters(dids: list | None, excluded: Iterable | None, skip: Iterable | None = None) -> tuple:
    ""

    ids = ",".join(str(int(d)) for d in dids) if dids else ""
    out = ",".join(str(int(d)) for d in excluded) if excluded else ""
    cids = ",".join(str(int(c)) for c in skip) if skip else ""


    home = "coalesce(nullif(c.odid, 0), c.did)"
    in_decks = ((f" and (c.did in ({ids}) or c.odid in ({ids}))" if ids else "") + (f" and {home} not in ({out})" if out else "")
                + (f" and c.id not in ({cids})" if cids else ""))
    only = ((f" and cid in (select id from cards c where c.did in ({ids}) or c.odid in ({ids}))" if ids else "")
            + (f" and cid not in (select id from cards c where {home} in ({out}))" if out else "")
            + (f" and cid not in ({cids})" if cids else ""))
    return in_decks, only


def load_review_days(db, day_cutoff: int, excluded: Iterable | None = None, skip: Iterable | None = None) -> set:
    ""



    _in_decks, only = _filters(None, excluded, skip)
    return {day for (day,) in db.all(
        f"select distinct (? - 1 - id / 1000) / {DAY_SECS} from revlog "
        f"where {ANSWERED} and id < ?{only}", day_cutoff, day_cutoff * 1000)}


def load_backlog(db, today: int, day_cutoff: int, days: int, excluded: Iterable | None = None,
                 skip: Iterable | None = None) -> tuple:
    ""



    in_decks, only = _filters(None, excluded, skip)
    overdue = db.scalar(
        f"select count() from cards c where {HAS_DUE_DAY} "
        f"and ({HOME_DUE}) < ?{in_decks}", today) or 0
    counts = [n for _day, n in db.all(
        f"select (? - 1 - id / 1000) / {DAY_SECS}, count() from revlog "
        f"where {ANSWERED} and id >= ? and id < ?{only} group by 1",
        day_cutoff, (day_cutoff - (days + 1) * DAY_SECS) * 1000, (day_cutoff - DAY_SECS) * 1000)]
    return overdue, counts


def load_free_days(db, day_cutoff: int, dids: list | None, excluded: Iterable | None = None,
                   skip: Iterable | None = None) -> list:
    ""








    _in_decks, only = _filters(dids, excluded, skip)
    found = _due_levels(db, day_cutoff, only)
    if found is None:
        return []
    oldest, studied, due = found
    runs, level = [], 0
    for d in range(0, oldest + 1):
        level += due[d]
        if d not in studied and level <= 0:
            if runs and runs[-1][0] == d - 1:
                runs[-1][0] = d
            else:
                runs.append([d, d])
    return runs[::-1]


def _spans(day_cutoff: int, only: str) -> tuple:
    ""



    day = f"(({int(day_cutoff)} - 1 - id / 1000) / {DAY_SECS})"



    spans = (f"select cid, {day} as d, case when ivl > 0 then {day} - ivl "
             f"when ivl < 0 then ({int(day_cutoff)} - 1 - id / 1000 + ivl) / {DAY_SECS} end as due_on, "
             f"lead({day}) over (partition by cid order by id) as next from revlog not indexed where id < {int(day_cutoff) * 1000} and not {PREVIEW}{only}")
    return day, spans


def _due_levels(db, day_cutoff: int, only: str):
    ""


    day, spans = _spans(day_cutoff, only)
    oldest = db.all(f"select max({day}) from revlog where id < ? and not {PREVIEW}{only}", day_cutoff * 1000)[0][0]
    if oldest is None:
        return None
    studied = {d for (d,) in db.all(f"select distinct {day} from revlog where {ANSWERED} and id < ?{only}",
                                    day_cutoff * 1000)}




    ranges = (f"select min(due_on, {oldest}) as older, case when next is not null then next + 1 "
              f"when cid in (select id from cards where queue in (1, 2, 3)) then 0 else -1 end as newer from ({spans}) "
              "where due_on is not null")
    due = [0] * (oldest + 2)
    after = sorted(studied)
    for older, newer, n in db.all(f"select older, newer, count() from ({ranges}) where older >= max(newer, 0) group by 1, 2"):
        if newer < 0:
            at = bisect.bisect_right(after, older)
            newer = after[at - 1] + 1 if at else 0
            if newer > older:
                continue
        due[newer] += n
        due[older + 1] -= n
    return oldest, studied, due


def load_surprise_days(db, day_cutoff: int, excluded: Iterable | None = None, skip: Iterable | None = None,
                       today: bool = False) -> dict:
    ""









    _in_decks, only = _filters(None, excluded, skip)
    day = f"(({int(day_cutoff)} - 1 - id / 1000) / {DAY_SECS})"
    hour = "cast(strftime('%H', id / 1000, 'unixepoch', 'localtime') as integer)"
    rows = db.all(f"select {day}, sum({hour} between 4 and 9), sum({hour} >= 20 or {hour} < 4), count(), sum(ease = 1), "
                  f"sum(type = 1) from revlog where {ANSWERED} and id >= ? and id < ?{only} group by 1",
                  *(((int(day_cutoff) - DAY_SECS) * 1000, int(day_cutoff) * 1000) if today else (0, (int(day_cutoff) - DAY_SECS) * 1000)))
    out = {"morning": set(), "evening": set(), "clean": set(), "cleared": set()}
    reviewed = set()
    for d, morning, evening, n, again, reviews in rows:
        if morning:
            out["morning"].add(d)
        if evening:
            out["evening"].add(d)
        if d and n >= 20 and not again:
            out["clean"].add(d)
        if reviews:
            reviewed.add(d)
    found = None if today else _due_levels(db, day_cutoff, only)
    if found is not None:

        _day, spans = _spans(day_cutoff, only)
        reviewed &= {d for (d,) in db.all(f"select distinct next from ({spans}) where next is not null and due_on >= next")}
        oldest, _studied, due = found
        level = 0
        for d in range(0, oldest + 1):
            level += due[d]
            if d and d in reviewed and level <= 0:
                out["cleared"].add(d)
    return out


def load_deleted_cards(db, day_cutoff: int, excluded: Iterable | None = None, skip: Iterable | None = None) -> dict:
    ""




    _in_decks, only = _filters(None, excluded, skip)
    return {day: (gone, cards) for day, gone, cards in db.all(
        f"select (? - 1 - id / 1000) / {DAY_SECS}, count(distinct case when cid not in (select id from cards) then cid end) as gone, "
        f"count(distinct cid) from revlog where {ANSWERED} and id < ?{only} group by 1 having gone > 0",
        day_cutoff, day_cutoff * 1000)}


def load_day_reviews(db, day_cutoff: int, dids: list | None, excluded: Iterable | None = None, since: int | None = None,
                     skip: Iterable | None = None) -> dict:
    ""



    _in_decks, only = _filters(dids, excluded, skip)
    since_part = f" and id >= {int(since) * 1000}" if since else ""
    return dict(db.all(
        f"select (? - 1 - id / 1000) / {DAY_SECS}, count() from revlog "
        f"where {ANSWERED} and id < ?{only}{since_part} group by 1",
        day_cutoff, day_cutoff * 1000))


def load_day_time(db, day_cutoff: int, dids: list | None, excluded: Iterable | None = None,
                  skip: Iterable | None = None, since: int | None = None) -> dict:
    ""


    _in_decks, only = _filters(dids, excluded, skip)
    since_part = f" and id >= {int(since) * 1000}" if since else ""
    return {ago: ms // 1000 for ago, ms in db.all(
        f"select (? - 1 - id / 1000) / {DAY_SECS}, sum(time) from revlog "
        f"where {ANSWERED} and id < ?{only}{since_part} group by 1",
        day_cutoff, day_cutoff * 1000)}


def load_day_answer_time(db, day_cutoff: int, dids: list | None, excluded: Iterable | None = None,
                         skip: Iterable | None = None, since_ms: int = 0) -> dict:
    ""


    _in_decks, only = _filters(dids, excluded, skip)
    since = f" and id >= {int(since_ms)}" if since_ms else ""
    answers = (f"select (? - 1 - id / 1000) / {DAY_SECS} as ago, time from revlog "
               f"where {ANSWERED} and id < ?{only}{since}")
    ranked = (f"select ago, time, row_number() over (partition by ago order by time) as r, "
              f"count() over (partition by ago) as n from ({answers})")
    return {ago: ms / 1000 for ago, ms in db.all(
        f"select ago, avg(time) from ({ranked}) where r in ((n + 1) / 2, (n + 2) / 2) group by ago",
        day_cutoff, day_cutoff * 1000)}


class AnswerTimes:
    ""





    def __init__(self):
        self.key = None
        self.newest = 0
        self.days: dict = {}

    def read(self, db, day_cutoff: int, dids: list | None, excluded: Iterable | None = None,
             skip: Iterable | None = None, cards=None) -> dict:
        key = (day_cutoff, tuple(dids or ()), frozenset(excluded or ()), frozenset(skip or ()), cards)
        newest = db.scalar("select max(id) from revlog") or 0
        if key != self.key or newest < self.newest or undone(db, self.newest):
            self.days = load_day_answer_time(db, day_cutoff, dids, excluded, skip)
            self.key = key
        elif newest > self.newest:
            first = db.scalar("select min(id) from revlog where id > ?", self.newest)
            ago = (day_cutoff - 1 - first // 1000) // DAY_SECS
            self.days.update(load_day_answer_time(db, day_cutoff, dids, excluded, skip,
                                                  (day_cutoff - (ago + 1) * DAY_SECS) * 1000))
        self.newest = newest
        return self.days


def load_due(db, today: int, days: int, excluded: Iterable | None = None, skip: Iterable | None = None,
             dids: list | None = None) -> list:
    ""




    in_decks, _only = _filters(dids, excluded, skip)
    out = [0] * days
    for queue, due, n in db.all(
            f"select c.queue, {HOME_DUE}, count() "
            f"from cards c where c.type != 0 and c.queue in (1, 2, 3, 4){in_decks} group by 1, 2"):
        ahead = 0 if queue == 1 or due >= TIMESTAMP else max(0, due - today)
        if ahead < days:
            out[ahead] += n
    return out


def has_new_cards(db, excluded: Iterable | None = None, skip: Iterable | None = None, dids: list | None = None) -> bool:
    ""


    in_decks, _only = _filters(dids, excluded, skip)
    return bool(db.scalar(f"select exists (select 1 from cards c where c.type = 0 and c.queue != -1{in_decks})"))


def load_cured(db, day_cutoff: int, days: int, excluded: Iterable | None = None, skip: Iterable | None = None,
               dids: list | None = None) -> dict:
    ""


    in_decks, _only = _filters(dids, excluded, skip)
    since_ms = (day_cutoff - days * DAY_SECS) * 1000
    out: dict = {}
    for _cid, first in db.all(
        f"select c.id, (select min(r.id) from revlog r where r.cid = c.id and {TREE_ANSWER_R}) "
        "from cards c join notes n on n.id = c.nid "
        f"where lower(n.tags) like '% leech %' and c.queue != -1 and c.ivl >= {CURED_IVL}{in_decks} "
        f"and exists (select 1 from revlog r where r.cid = c.id and r.ivl >= {CURED_IVL} "
        f"and r.lastIvl < {CURED_IVL} and r.id >= ?)", since_ms):
        if first is None:
            continue
        ago = days_ago(first / 1000, day_cutoff)
        if ago >= 0:
            out[ago] = out.get(ago, 0) + 1
    return out


def load_deck_days(db, day_cutoff: int, dids: list, suspended: bool = False, skip: Iterable | None = None) -> set:
    ""




    ids = ",".join(str(int(d)) for d in dids)
    not_skipped, _only = _filters(None, None, skip)
    rows = db.all(
        "select distinct (? - 1 - coalesce((select min(r.id) from revlog r "
        f"where r.cid = c.id and {TREE_ANSWER_R}), c.id) / 1000) / {DAY_SECS} "
        f"from cards c where c.type != 0{'' if suspended else ' and c.queue != -1'} and (c.did in ({ids}) or c.odid in ({ids})){not_skipped}",
        day_cutoff,
    )
    return {int(row[0]) for row in rows if row[0] is not None and row[0] >= 0}


def load_tree_days(db, day_cutoff: int, skip: Iterable | None = None) -> dict:
    ""







    not_skipped, _only = _filters(None, None, skip)
    out: dict = {}
    for did, ago, active in db.all(
            "select coalesce(nullif(c.odid, 0), c.did), (? - 1 - coalesce((select min(r.id) from revlog r "
            f"where r.cid = c.id and {TREE_ANSWER_R}), c.id) / 1000) / {DAY_SECS}, "
            f"max(c.queue != -1) from cards c where c.type != 0{not_skipped} group by 1, 2", day_cutoff):
        if ago is not None and ago >= 0:
            out.setdefault(did, {})[int(ago)] = bool(active)
    return out


def tree_days(days: dict, dids: Iterable, since_ago: int | None = None, suspended: bool = True) -> set:
    ""


    out = set()
    for did in dids:
        for ago, active in days.get(did, {}).items():
            if (suspended or active) and (since_ago is None or ago <= since_ago):
                out.add(ago)
    return out


def day_search(days_ago_from: int, until_days_ago: int | None = None, suspended: bool = False) -> list:
    ""






    newest = days_ago_from if until_days_ago is None else until_days_ago
    terms = [f"introduced:{days_ago_from + 1}"] + ([] if suspended else ["-is:suspended"])
    if newest > 0:
        terms.append(f"-introduced:{newest}")
    return terms


def day_answer_times(db, day_cutoff: int, offset: int) -> dict:
    ""
    return days_answer_times(db, day_cutoff, [(offset, offset)])


def day_card_totals(db, day_cutoff: int, offset: int, mode: str) -> dict:
    ""
    return days_card_totals(db, day_cutoff, [(offset, offset)], mode)


def _days_where(day_cutoff: int, runs: list) -> tuple:
    ""


    args = []
    for first, last in runs:
        args += [(day_cutoff + (first - 1) * DAY_SECS) * 1000, (day_cutoff + last * DAY_SECS) * 1000]
    return _any_of(["(id >= ? and id < ?)"] * len(runs), " or "), args


def days_answer_times(db, day_cutoff: int, runs: list) -> dict:
    ""

    where, args = _days_where(day_cutoff, runs)
    times = {}
    for cid, elapsed in db.all(
        f"select cid, time from revlog where {where} "
        f"and {ANSWERED}", *args):
        times.setdefault(cid, []).append(elapsed)
    return {cid: median(values) for cid, values in times.items()}


def days_card_totals(db, day_cutoff: int, runs: list, mode: str) -> dict:
    ""

    where, args = _days_where(day_cutoff, runs)
    aggregate = "count()" if mode == "reviews" else "sum(time)"
    return dict(db.all(
        f"select cid, {aggregate} from revlog where {where} "
        f"and {ANSWERED} group by cid", *args))


def calendar_search(db, offset: int, today: int, due: bool = False) -> list:
    ""






    if due and offset == 0:
        learning = [cid for (cid,) in db.all("select id from cards where queue = 1 order by id")]


        borrowed = [cid for (cid,) in db.all(
            f"select c.id from cards c where {HAS_DUE_DAY} and c.odid != 0 "
            f"and (({HOME_DUE}) <= ? or c.odue >= {TIMESTAMP}) order by c.id", today)]
        cids = ",".join(map(str, learning + borrowed))
        return [f"((is:due -deck:filtered) OR cid:{cids})" if cids else "is:due -deck:filtered", "-is:suspended", "-is:buried"]
    if offset > 0:
        borrowed = [cid for (cid,) in db.all(
            f"select c.id from cards c where {HAS_DUE_DAY} and c.odid != 0 and c.odue = ? order by c.id", today + offset)]

        new = [cid for (cid,) in db.all(
            "select id from cards where type = 0 and odid != 0 and odue = ? order by id", today + offset)]
        terms = [f"(prop:due={offset} OR cid:{','.join(map(str, borrowed))})" if borrowed else f"prop:due={offset}"]
        return terms + ([f"-cid:{','.join(map(str, new))}"] if new else [])
    return [f"prop:rated={offset}" if offset else "rated:1"]


def first_study(db, cid: int) -> bool:
    ""

    return (db.scalar(f"select {PREVIEW} from revlog where cid = ? order by id desc limit 1", cid) == 0
            and db.scalar(f"select count() from revlog where cid = ? and {TREE_ANSWER}", cid) == 1)


def calendar_days_search(runs: list) -> list:
    ""



    terms = []
    for first, last in runs:
        if last == 0:
            terms.append(f"prop:rated>={first}" if first else "rated:1")
        else:
            terms += [f"prop:rated={d}" for d in range(first, last + 1)]
    return [_any_of(terms)] if terms else []


OR_FLAT = 64


def _any_of(terms: list, joint: str = " OR ") -> str:
    ""



    if len(terms) == 1:
        return terms[0]
    if len(terms) > OR_FLAT:
        step = -(-len(terms) // OR_FLAT)
        terms = [_any_of(terms[i:i + step], joint) for i in range(0, len(terms), step)]
    return "(" + joint.join(terms) + ")"


def days_ago(ts_seconds: float, day_cutoff: int) -> int:
    ""
    return int((day_cutoff - 1 - ts_seconds) // DAY_SECS)


def load_deck_firsts(db, excluded: Iterable | None = None, since: int | None = None) -> list:
    ""





    in_decks, _only = _filters(None, excluded)
    if since is None:
        firsts, args = f"select cid, min(id) as first from revlog where {ANSWERED} group by cid", ()
    else:

        firsts = (f"select cid, min(id) as first from revlog r where id >= ? and {ANSWERED} group by cid "
                  f"having not exists (select 1 from revlog o where o.cid = r.cid and o.id < ? and {ANSWERED})")
        args = (int(since), int(since))
    return db.all(
        "select coalesce(nullif(c.odid, 0), c.did), count(), sum(c.type = 0), max(f.first) from cards c "
        f"left join ({firsts}) f on f.cid = c.id "
        f"where not (c.type = 0 and c.queue = -1){in_decks} group by 1", *args)


def day_date(days: int, day_cutoff: int) -> _dt.date:
    ""
    return _dt.datetime.fromtimestamp(day_cutoff - days * DAY_SECS - DAY_SECS // 2).date()


def day_start(date: _dt.date, day_cutoff: int) -> int:
    ""
    days = (day_date(0, day_cutoff) - date).days
    return day_cutoff - (days + 1) * DAY_SECS

