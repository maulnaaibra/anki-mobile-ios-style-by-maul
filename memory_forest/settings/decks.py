""

from __future__ import annotations

import datetime as _dt

from aqt import mw
from aqt.qt import (
    QCheckBox,
    QDate,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QPalette,
    Qt,
    QTimer,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from .. import i18n, study_log
from ..i18n import N_, t, tn, tx
from ..phone_note import phone_cards, phone_decks
from ..scope import anki_today, day_cutoff
from ..state import OFF_VALUES, keeps_earlier_trees, log
from .widgets import Tab, date_field, group, grow_window, hint

DECK_ROLE = Qt.ItemDataRole.UserRole
DATE_FORMAT = "d MMMM yyyy"
DECKS_NOTE = N_("settings.decks.unticked_decks_grow_no_trees_you")
SINCE_NOTE = N_("settings.decks.days_before_date_grow_no_trees")
KEEP_NOTE = N_("settings.decks.your_trees_from_before_it_stay")
SINCE_OFF_NOTE = N_("settings.decks.your_forest_starts_on_your_first")
SUSPENDED_NOTE = N_("settings.decks.they_keep_their_trees_size_but")
COUNTING = N_("settings.decks.counting_your_trees")

UNFOLD_UNDER = 15

WHAT_COUNTS_GAP = 8

KEEP_INDENT = 22


def _ids(cfg: dict) -> set:
    ""
    out = set()
    for did in cfg.get("excluded_decks") or []:
        try:
            out.add(int(did))
        except (TypeError, ValueError):
            pass
    return out


def outside_moves(before: set, after: set, left_out: set, brought_back: set) -> tuple:
    ""

    added, removed = after - before, before - after
    return (left_out | added) - removed, (brought_back | removed) - added


def undo_here(original: set, left_out: set, brought_back: set) -> set:
    ""
    return (original - brought_back) | left_out


class DecksTab(Tab):
    def __init__(self, cfg: dict, original: dict | None = None):
        super().__init__()
        self.excluded = _ids(cfg)


        self.known = set(self.excluded)


        self.original = _ids(original) if original is not None else set(self.excluded)
        self.left_out_outside: set = set()
        self.brought_back_outside: set = set()
        self.changed_outside = False

        self.days: dict | None = None
        self.today = anki_today()
        self.decks = QTreeWidget()
        self.decks.setHeaderHidden(True)

        self.decks.setColumnCount(2)
        header = self.decks.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self._fill_decks()
        since = None
        try:
            since = _dt.date.fromisoformat(str(cfg.get("ignore_before") or ""))
        except ValueError:
            pass
        self.since_on = QCheckBox(t("settings.decks.start_the_forest_on"))
        self.since_on.setChecked(since is not None)
        self.since = date_field(t("settings.decks.date_format"))


        today = QDate(self.today.year, self.today.month, self.today.day)
        self.since.setMaximumDate(today)


        self.since.setDate(QDate(since.year, since.month, since.day) if since else QDate(today.year(), today.month(), 1))
        self.keep_trees = QCheckBox(t("settings.decks.keep_the_trees_from_before_it"))
        self.keep_trees.setChecked(keeps_earlier_trees(cfg))
        self.summary = QLabel(tx(COUNTING))
        deck_box = QVBoxLayout(); deck_box.addWidget(self.decks); deck_box.addWidget(self.summary); deck_box.addWidget(hint(tx(DECKS_NOTE)))
        sv = QVBoxLayout()
        since_row = QHBoxLayout(); since_row.addWidget(self.since_on); since_row.addWidget(self.since); since_row.addStretch(1)
        self.since_hint = hint(self._since_note())
        self._first = None

        keep_row = QHBoxLayout(); keep_row.addSpacing(KEEP_INDENT); keep_row.addWidget(self.keep_trees); keep_row.addStretch(1)
        sv.addLayout(since_row); sv.addLayout(keep_row); sv.addWidget(self.since_hint)
        sv.addSpacing(WHAT_COUNTS_GAP)
        self.keep_suspended = QCheckBox(t("settings.decks.keep_suspended_cards_in_their_trees"))
        self.keep_suspended.setChecked(cfg.get("keep_suspended", True) not in OFF_VALUES)
        sv.addWidget(self.keep_suspended); sv.addWidget(hint(tx(SUSPENDED_NOTE)))
        hv = QVBoxLayout(self)
        hv.addWidget(group(t("settings.decks.decks"), deck_box), 1)
        hv.addWidget(group(t("settings.decks.what_counts"), sv))

        QTimer.singleShot(0, self._load_days)

    def _load_days(self) -> None:
        ""

        try:
            cutoff = day_cutoff(mw.col)
            days = study_log.load_tree_days(mw.col.db, cutoff, phone_cards())
            today = anki_today(cutoff)
        except Exception as e:
            log(f"decks: tree counts unavailable ({e!r})")
            self.summary.hide()
            return
        self.days, self.today = days, today
        self.recount()

    def _fill_decks(self) -> None:
        ""

        items: dict = {}
        phone = phone_decks()
        self.items: dict = {}
        for deck in mw.col.decks.all_names_and_ids(include_filtered=False):
            if deck.id in phone:
                continue
            parent, _sep, leaf = deck.name.rpartition("::")
            item = QTreeWidgetItem([leaf if parent in items else deck.name])
            item.setData(0, DECK_ROLE, deck.id)
            item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            (items[parent] if parent in items else self.decks.invisibleRootItem()).addChild(item)
            items[deck.name] = item
            self.items[deck.id] = item
        self._paint_decks()
        if len(self.items) < UNFOLD_UNDER:
            self.decks.expandAll()
        else:
            self._show_left_out()

    def _show_left_out(self) -> None:
        ""
        for did in self.excluded:
            item = self.items.get(did)
            parent = item.parent() if item is not None else None
            while parent is not None:
                parent.setExpanded(True)
                parent = parent.parent()

    def reload(self, cfg: dict) -> None:
        ""

        outside = _ids(cfg)
        if outside == self.known:
            return
        self.changed_outside = True
        self.left_out_outside, self.brought_back_outside = outside_moves(
            self.known, outside, self.left_out_outside, self.brought_back_outside)

        self.excluded = (outside | (self.excluded - self.known)) - (self.known - self.excluded)
        self.known = outside
        self._paint_decks()
        self._show_left_out()
        self.recount()

    def cancelled(self) -> list:
        ""
        return sorted(undo_here(self.original, self.left_out_outside, self.brought_back_outside))

    def _paint_decks(self) -> None:
        ""

        def paint(item, parent_off: bool) -> None:
            off = parent_off or item.data(0, DECK_ROLE) in self.excluded
            item.setCheckState(0, Qt.CheckState.Unchecked if off else Qt.CheckState.Checked)
            item.setDisabled(parent_off)
            for i in range(item.childCount()):
                paint(item.child(i), off)
        self.decks.blockSignals(True)
        root = self.decks.invisibleRootItem()
        for i in range(root.childCount()):
            paint(root.child(i), False)
        self.decks.blockSignals(False)

    def _counted(self) -> set:
        ""
        return {did for did, item in self.items.items()
                if item.checkState(0) == Qt.CheckState.Checked and not item.isDisabled()}

    def recount(self) -> None:
        ""

        if self.days is None:
            return
        days, counted = self.days, self._counted()
        since_ago = (self.today - self.since.date().toPyDate()).days if self.since_on.isChecked() and not self.keep_trees.isChecked() else None
        suspended = self.keep_suspended.isChecked()

        dim = self.decks.palette().color(QPalette.ColorRole.PlaceholderText)
        self.decks.blockSignals(True)
        root = self.decks.invisibleRootItem()
        for i in range(root.childCount()):
            self._deck_trees(root.child(i), days, counted, since_ago, suspended, dim)
        self.decks.blockSignals(False)


        growing = counted | (set(days) - set(self.items) - phone_decks())
        total = study_log.tree_days(days, growing, since_ago, suspended)
        everything = study_log.tree_days(days, growing, None, suspended)
        trees, earlier = _trees_text(len(total)), len(everything) - len(total)
        self.summary.setText(tn("settings.decks.your_forest_trees_n_earlier_ones", earlier, trees=trees)
                             if earlier > 0 else t("settings.decks.your_forest_trees", trees=trees))
        self._show_first_day(max(everything) if everything else None)

        grow_window(self)

    def _deck_trees(self, item, days: dict, counted: set, since_ago: int | None, suspended: bool, dim) -> set:
        ""


        did = item.data(0, DECK_ROLE)
        out = study_log.tree_days(days, [did], since_ago, suspended) if did in counted else set()
        for i in range(item.childCount()):
            out |= self._deck_trees(item.child(i), days, counted, since_ago, suspended, dim)
        if did not in counted:
            out = set()
        item.setText(1, _trees_text(len(out)) if out else t("settings.decks.no_trees"))
        item.setForeground(1, dim)
        item.setTextAlignment(1, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return out

    def _show_first_day(self, oldest: int | None) -> None:
        ""

        self._first = None if oldest is None else self.today - _dt.timedelta(days=oldest)
        if self._first is not None:
            first, chosen = self._first, self.since.date().toPyDate()
            self.since.blockSignals(True)
            self.since.setMinimumDate(QDate(*(min(first, chosen) if self.since_on.isChecked() else first).timetuple()[:3]))
            self.since.blockSignals(False)
        self._show_hint()

    def _show_hint(self) -> None:
        ""



        first = self._first
        text = (self._since_note() if self.since_on.isChecked() else
                tx(SINCE_OFF_NOTE, first=i18n.day_month_year(first)) if first is not None else "")
        self.since_hint.setText(text)
        if self.since_hint.parent() is not None:
            self.since_hint.setVisible(bool(text))

    def _since_note(self) -> str:
        chosen = self.since.date().toPyDate()
        return tx(KEEP_NOTE if self.keep_trees.isChecked() else SINCE_NOTE, date=i18n.day_month_year(chosen))

    def news_targets(self) -> dict:
        ""
        return {"excluded_decks": (self.decks, "Decks in the forest"), "ignore_before": (self.since_on, "Start the forest on a date"),
                "keep_earlier_trees": (self.keep_trees, "Keep the trees from before the start date"),
                "keep_suspended": (self.keep_suspended, "Suspended cards")}

    def connect(self, changed) -> None:
        def deck_toggled(item, _column) -> None:
            did = item.data(0, DECK_ROLE)
            if item.checkState(0) == Qt.CheckState.Checked:
                self.excluded.discard(did)
            else:
                self.excluded.add(did)
            self._paint_decks()
            changed()
        self.decks.itemChanged.connect(deck_toggled)
        self.since_on.toggled.connect(changed)
        self.keep_trees.toggled.connect(changed)
        self.keep_suspended.toggled.connect(changed)
        self.since.dateChanged.connect(changed)

    def sync(self) -> None:
        self.since.setEnabled(self.since_on.isChecked())
        self.keep_trees.setEnabled(self.since_on.isChecked())
        self.recount()
        self._show_hint()

    def values(self, cfg: dict) -> dict:
        ""
        self.reload(cfg)

        excluded = self.excluded & {d.id for d in mw.col.decks.all_names_and_ids(include_filtered=False)}
        self.known = set(excluded)
        return {
            "excluded_decks": sorted(excluded),
            "ignore_before": self.since.date().toString("yyyy-MM-dd") if self.since_on.isChecked() else "",
            "keep_earlier_trees": self.keep_trees.isChecked(),
            "keep_suspended": self.keep_suspended.isChecked(),
        }


def _trees_text(n: int) -> str:
    return tn("caption.n_trees", n)
