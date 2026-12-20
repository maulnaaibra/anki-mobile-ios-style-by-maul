""








from __future__ import annotations

from aqt.qt import QCheckBox, QLabel, QVBoxLayout, QWidget

from ..i18n import N_, t, tx
from ..payload import week_start_day
from ..scope import anki_today
from ..state import (
    STREAK_WEEKS,
    calendar_fill,
    calendar_on,
    calendar_width,
    shows_record,
    streak_from_start,
    streak_week,
    streak_week_since,
    week_start,
)
from .forest_tab import beside, shown
from .heatmap_look import LookControls
from .widgets import Choice, JoinedChoice, Tab, form, group, hint


WIDTH_OPTIONS = [("fixed", N_("settings.heatmap.fixed")), ("forest", N_("settings.heatmap.follow_the_forest")),
                 ("full", N_("settings.heatmap.full_width"))]
WIDTH_TIPS = {"fixed": N_("settings.heatmap.680_px_or_less_where_there"),
              "forest": N_("settings.heatmap.85_of_the_forests_width"),
              "full": N_("settings.heatmap.85_of_the_room_it_has")}
FILL_OPTIONS = [("more", N_("settings.heatmap.more_months")), ("bigger", N_("settings.heatmap.bigger_days"))]
FILL_TIPS = {"more": N_("settings.heatmap.every_day_the_same_size_a"),
             "bigger": N_("settings.heatmap.ten_months_with_bigger_days_to")}

FILL_NOTE = N_("settings.heatmap.by_year_and_streak_always_fit")

WEEK_OPTIONS = [("system", N_("settings.heatmap.auto")), ("monday", N_("settings.heatmap.mon")),
                ("sunday", N_("settings.heatmap.sun")), ("saturday", N_("settings.heatmap.sat"))]
WEEK_TIPS = {"system": N_("settings.heatmap.your_systems_first_day_of_the"), "monday": N_("settings.heatmap.monday"),
             "sunday": N_("settings.heatmap.sunday"), "saturday": N_("settings.heatmap.saturday")}

DAY_NAMES = (N_("settings.heatmap.sunday"), N_("settings.heatmap.monday"), N_("settings.heatmap.tuesday"), N_("settings.heatmap.wednesday"),
             N_("settings.heatmap.thursday"), N_("settings.heatmap.friday"), N_("settings.heatmap.saturday"))
DAY_SHORT = (N_("settings.heatmap.sun"), N_("settings.heatmap.mon"), N_("settings.heatmap.tue"), N_("settings.heatmap.wed"),
             N_("settings.heatmap.thu"), N_("settings.heatmap.fri"), N_("settings.heatmap.sat"))

STREAK_FROM_OPTIONS = [(False, N_("settings.heatmap.your_first_review")), (True, N_("settings.heatmap.the_start_date"))]




START_NOTE = N_("settings.heatmap.your_forests_start_date_is_set")

STREAK_WEEK_OPTIONS = [(7, N_("settings.heatmap.every_day")), (6, N_("settings.heatmap.6_days_a_week")),
                       (5, N_("settings.heatmap.5_days_a_week"))]

STREAK_WEEK_NOTE = N_("settings.heatmap.a_day_off_keeps_your_streak")
HINT_GAP = 4


def tips(texts: dict) -> dict:
    ""
    return {k: tx(tip) for k, tip in texts.items()}


def with_hint(field, text: str) -> QWidget:
    ""

    box = QWidget()
    v = QVBoxLayout(box)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(HINT_GAP)
    v.addWidget(field)
    v.addWidget(hint(text))
    return box


class WeekChoice(JoinedChoice):
    ""


    def __init__(self, value: str):
        super().__init__(shown(WEEK_OPTIONS), value, "system", tips(WEEK_TIPS))

    def label_for(self, key, label: str) -> tuple:
        tip = self.tips[key]
        if key == "system":
            day = week_start_day({})
            label = t("settings.heatmap.auto_day", auto=label, day=tx(DAY_SHORT[day]))
            tip = t("settings.heatmap.your_systems_first_day_of_the_tooltip_the", day=tx(DAY_NAMES[day]))
        return label, tip


class HeatmapTab(Tab):
    def __init__(self, cfg: dict):
        super().__init__()

        self.calendar_main = QCheckBox(t("settings.heatmap.main_screen"))
        self.calendar_main.setChecked(calendar_on("main", cfg))
        self.calendar_decks = QCheckBox(t("settings.heatmap.deck_screens"))
        self.calendar_decks.setChecked(calendar_on("decks", cfg))
        self.week = WeekChoice(week_start(cfg))
        self.heat_width = JoinedChoice(shown(WIDTH_OPTIONS), calendar_width(cfg), "forest", tips(WIDTH_TIPS))
        self.fill = JoinedChoice(shown(FILL_OPTIONS), calendar_fill(cfg), "more", tips(FILL_TIPS))
        self.fill_label = QLabel(t("settings.heatmap.fill_it_with"))

        self.record = QCheckBox(t("settings.heatmap.show_the_reviews_from_before_your"))
        self.record.setChecked(shows_record(cfg))
        self.streak_from = Choice(shown(STREAK_FROM_OPTIONS), streak_from_start(cfg), False)
        self._streak_pick = self.streak_from.currentData()
        self._streak_free = True
        self._trees_kept = False

        self.streak_week = Choice(shown(STREAK_WEEK_OPTIONS), streak_week(cfg), 7)
        self.week_was = (self.streak_week.currentData(), streak_week_since(cfg))





        layout = self.layout_form = form()
        layout.addRow(t("settings.heatmap.show_on"), beside(self.calendar_main, self.calendar_decks))

        self.width_row = beside(self.heat_width, self.fill_label, self.fill)
        width_box = self.width_box = QWidget()
        wv = QVBoxLayout(width_box)
        wv.setContentsMargins(0, 0, 0, 0)
        wv.setSpacing(HINT_GAP)
        wv.addLayout(self.width_row)
        wv.addWidget(hint(tx(FILL_NOTE)))
        layout.addRow(t("settings.heatmap.width"), width_box)
        layout.addRow(t("settings.heatmap.week_starts_on"), self.week)
        layout.addRow("", self.record)
        streak = self.start_form = form()
        streak.addRow(t("settings.heatmap.your_streak_counts"), with_hint(self.streak_week, tx(STREAK_WEEK_NOTE)))

        self.streak_from_box = with_hint(self.streak_from, tx(START_NOTE))
        streak.addRow(t("settings.heatmap.your_streak_counts_from"), self.streak_from_box)


        labels = [f.itemAt(r, f.ItemRole.LabelRole).widget() for f in (layout, streak) for r in range(f.rowCount())
                  if f.itemAt(r, f.ItemRole.LabelRole) and f.itemAt(r, f.ItemRole.LabelRole).widget()]
        widest = max(label.sizeHint().width() for label in labels)
        for label in labels:
            label.setFixedWidth(widest)


        self.look = LookControls(cfg)
        v = QVBoxLayout(self)
        self.colours_group = group(t("settings.heatmap.colours"), self.look.colours)
        v.addWidget(self.colours_group)
        self.tiles_group = group(t("settings.heatmap.style"), self.look.tiles_box)
        v.addWidget(self.tiles_group)
        self.layout_group = group(t("settings.heatmap.layout"), layout)
        v.addWidget(self.layout_group)
        v.addWidget(group(t("settings.heatmap.streak"), streak))
        v.addStretch(1)


    new_tab_keys = ("calendar",)

    def news_targets(self) -> dict:
        ""
        return {"calendar": (self.layout_group.title, "Study heatmap"),
                "streak_from_start": (self.streak_from, "Your streak counts from"),
                "streak_week": (self.streak_week, "Your streak counts"),
                "calendar_colours": (self.colours_group.title, "Heatmap colours"),
                "calendar_tiles": (self.tiles_group.title, "Heatmap style"),
                "calendar_width": (self.heat_width, "Width"), "calendar_fill": (self.fill, "Fill it with")}

    def connect(self, changed) -> None:
        for choice in (self.week, self.heat_width, self.fill, self.streak_from, self.streak_week):
            choice.on_change(changed)
        for box in (self.calendar_main, self.calendar_decks, self.record):
            box.toggled.connect(changed)
        self.look.on_change(changed)

    def set_scenery(self, key: str, edition_cfg: dict) -> None:
        ""

        self.look.set_scenery(key, edition_cfg)

    def trees_kept(self, kept: bool) -> None:
        ""


        self._trees_kept = kept

    def sync(self) -> None:

        on = self.calendar_main.isChecked() or self.calendar_decks.isChecked()
        self.week.setEnabled(on); self.record.setEnabled(on)
        for w in (self.heat_width, self.fill_label, self.fill):
            w.setEnabled(on)
        for field in (self.width_box, self.week):
            label = self.layout_form.labelForField(field)
            if label is not None:
                label.setEnabled(on)





        record = self.record.isChecked() or not on or self._trees_kept
        if record and not self.streak_from.isEnabled():
            self.streak_from.set_quietly(self._streak_pick)
        elif not record and self.streak_from.isEnabled():
            self._streak_pick = self.streak_from.currentData()
            self.streak_from.set_quietly(True)
        self.streak_from.setEnabled(record)
        self._streak_free = record
        label = self.start_form.labelForField(self.streak_from_box)
        if label is not None:
            label.setEnabled(record)
        for g in (self.colours_group, self.tiles_group):
            g.setEnabled(on)
        self.fit()

    def values(self) -> dict:
        return {
            "calendar_week_start": self.week.currentData(),
            "calendar_width": self.heat_width.currentData(),
            "calendar_fill": self.fill.currentData(),
            "calendar_main": self.calendar_main.isChecked(),
            "calendar_decks": self.calendar_decks.isChecked(),
            "calendar_record": self.record.isChecked(),

            "streak_from_start": self.streak_from.currentData() if self._streak_free else self._streak_pick,
            **self.week_values(),
            **self.look.values(),
        }

    def week_values(self) -> dict:
        ""


        week = self.streak_week.currentData()
        was, since = self.week_was
        if week not in STREAK_WEEKS or week == 7:
            return {"streak_week": 7, "streak_week_since": ""}
        keep = since if week == was and since is not None else anki_today()
        return {"streak_week": week, "streak_week_since": keep.isoformat()}
