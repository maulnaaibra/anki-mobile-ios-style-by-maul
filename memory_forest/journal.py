""




from __future__ import annotations

import datetime as _dt

try:
    from . import i18n
    from .i18n import t, tn, tx
    from .milestones import arrived_line
except ImportError:
    import i18n
    from i18n import t, tn, tx
    from milestones import arrived_line


def _fmt_date(iso: str) -> str:
    return i18n.day_month_year(_dt.date.fromisoformat(iso), short=True)




TREE_MILESTONES = (1, 10, 25, 50, 100, 250, 500, 1000, 2000, 5000)
STREAK_MILESTONES = (7, 30, 50, 100, 200, 365, 500, 730, 1000)


CLEAR_SKIES = ("clear", "after_rain")


def journal(forest: dict, mood: dict, today: _dt.date, anniversary_idx: list, evs: list = (), stagnation: float = 0.0) -> str:
    ""





    s = forest["stats"]
    trees = forest["trees"]
    if not trees:
        return t("journal.study_some_new_cards_and_your")

    for v in forest.get("visitors", []):
        line = arrived_line(v) if v.get("new") else None
        if line:
            return tx(line)

    starry = mood["time"] == "night" and mood.get("weather") in CLEAR_SKIES
    if "harvest_moon" in evs and starry:
        return t("journal.a_harvest_moon_rises_over_your")
    if "meteor_shower" in evs and starry:
        return t("journal.meteors_are_falling_tonight")
    if "new_ancient" in evs:
        if starry:
            return t("journal.one_of_your_trees_became_ancient_2")
        return t("journal.one_of_your_trees_became_ancient")
    if anniversary_idx:
        tree = trees[anniversary_idx[0]]
        years = today.year - _dt.date.fromisoformat(tree["date"]).year
        date = _fmt_date(tree["date"])
        if years == 1:
            return t("journal.the_tree_you_planted_on_date_2", date=date)
        return tn("journal.the_tree_you_planted_on_date", years, date=date)


    if s["planted_today"]:
        if s["trees"] in TREE_MILESTONES:

            if s["trees"] == 1:
                return tn("journal.your_first_tree_it_holds_n", s["today_cards"], cards=s["today_cards"])
            return tn("journal.your_count_th_tree_planted_today", s["today_cards"], count=s["trees"], cards=s["today_cards"])
        if s["streak"] in STREAK_MILESTONES:

            return tn("journal.days_days_in_a_row_the", s["streak"], days=s["streak"])



    if stagnation:

        days = trees[-1]["ago"]
        if days < 7:
            return tn("journal.the_grass_is_growing_tall_no_new_cards_days", days)
        weeks = days // 7
        if weeks < 2:
            return t("journal.the_grass_is_growing_tall_no_2")
        return tn("journal.the_grass_is_growing_tall_no", weeks)



    return ""
