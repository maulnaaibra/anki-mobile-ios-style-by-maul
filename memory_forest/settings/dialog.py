""



from __future__ import annotations

import math

from aqt import gui_hooks, mw
from aqt.qt import QDialog, QDialogButtonBox, QEvent, QGuiApplication, QMessageBox, QTabWidget, QTimer, QVBoxLayout

from .. import i18n, news, presets
from ..edition import debug_available, debug_edition, is_plus, language
from ..events import NATURE_LABELS, nature_level
from ..i18n import N_, t, tx
from ..seasons import offer_day, today
from . import whats_new
from .about import AboutTab
from .decks import DecksTab
from .forest_tab import ForestTab
from .heatmap_tab import HeatmapTab
from .scenery_picker import ROW_H, ROWS_FEWEST, ROWS_SHOWN
from .scenery_tab import SceneryTab
from .widgets import Scrolled, follow_direction, mirror

DIALOG_MIN_WIDTH = 460

DEBUG_MIN_WIDTH = 760

APPLY_DEBOUNCE_MS = 250

CITY_RECHECK_MS = 4000

TITLE_BAR = 32
SHRINK_TRIES = 5
SHOW_WHOLE_TRIES = 3



DATA_KEYS = ("excluded_decks", "ignore_before", "keep_earlier_trees", "keep_suspended", "calendar_record", "streak_from_start",
             "streak_week", "streak_week_since", "language")




OUTSIDE_KEYS = ("calendar_shade", "calendar", "hidden_visitors")


RESTORE_TITLE = N_("settings.dialog.restore_defaults")
RESTORE_BUTTON = N_("settings.dialog.restore_defaults_2")
RESTORE_QUESTION = N_("settings.dialog.put_the_settings_back_to_their")
RESTORE_NOTE = N_("settings.dialog.resets_the_scenery_customize_and_surprise")


_last_tab = ""

OLD_TAB_KEYS = {"general": "scenery", "fine": "scenery", "history": "decks"}


def restore_note(defaults: dict) -> str:
    ""

    return tx(RESTORE_NOTE, nature=tx(NATURE_LABELS[nature_level(defaults.get("nature"))]))


class NoDebugTab:
    ""



    def connect(self, _changed) -> None:
        pass

    def sync(self) -> None:
        pass

    def values(self) -> dict:
        return {}


def debug_tab(cfg: dict):
    ""
    if not debug_available(cfg):
        return NoDebugTab()
    from .debug import DebugTab
    return DebugTab(cfg)


class SettingsDialog(QDialog):
    def __init__(self, module: str, on_change, on_phone, reopen, parent=None, focus: str = "", carry: dict | None = None):
        ""


        super().__init__(parent or mw)
        self.module = module
        self.on_change, self.on_phone = on_change, on_phone
        self.reopen = reopen
        cfg = dict(mw.addonManager.getConfig(module) or {})
        i18n.set_override(language(cfg))



        follow_direction(self)
        carry = carry or {}



        self.opened = cfg
        self.original = dict(carry.get("original", cfg))
        self.setWindowTitle("Memory Forest Plus" if is_plus() else "Memory Forest")
        self.setMinimumWidth(DIALOG_MIN_WIDTH)



        tags = news.tile_tags(cfg, today(cfg))
        self.scenery = SceneryTab(cfg, [k for k, t in tags.items() if t == "new"], [k for k, t in tags.items() if t == "improved"])
        self.custom = self.scenery.custom
        self.heatmap = HeatmapTab(cfg)
        self.forest = ForestTab(cfg, on_phone, carry.get("phone_was"))
        self.decks = DecksTab(cfg, self.original)


        self.debug = debug_tab(cfg)
        shown = [(self.scenery, t("settings.dialog.scenery")), (self.forest, t("settings.dialog.forest")),
                 (self.heatmap, t("settings.dialog.heatmap")), (self.decks, t("settings.dialog.decks"))]
        if not isinstance(self.debug, NoDebugTab):
            self.setMinimumWidth(DEBUG_MIN_WIDTH)
            shown.append((self.debug, "Debug"))

        self._whole = QTimer(self); self._whole.setSingleShot(True); self._whole.setInterval(0)
        self._whole.timeout.connect(self._show_whole_step)
        self._whole_tries = 0
        tabs = self.tabs = QTabWidget()
        tabs.currentChanged.connect(self._show_whole)
        self.about = AboutTab(cfg)




        self.pages = {self.forest: Scrolled(self.forest)}
        self.pages[self.heatmap] = Scrolled(self.heatmap, cap=lambda: self.pages[self.forest].sizeHint().height())
        if not isinstance(self.debug, NoDebugTab):


            self.pages[self.debug] = Scrolled(self.debug, cap=lambda: self.pages[self.forest].sizeHint().height())
        for widget, name in shown + [(self.about, t("settings.dialog.about"))]:
            tabs.addTab(self._page(widget), name)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
                                   | QDialogButtonBox.StandardButton.RestoreDefaults)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText(t("settings.dialog.done"))

        buttons.button(QDialogButtonBox.StandardButton.Cancel).setText(t("settings.dialog.cancel"))
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).setText(tx(RESTORE_BUTTON))
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        buttons.button(QDialogButtonBox.StandardButton.RestoreDefaults).clicked.connect(self.restore_defaults)

        layout = QVBoxLayout(self)
        layout.addWidget(tabs)
        layout.addWidget(buttons)

        self._debounce = QTimer(self); self._debounce.setSingleShot(True); self._debounce.setInterval(APPLY_DEBOUNCE_MS)
        self._theme_pending = False
        self._debounce.timeout.connect(self.apply)
        self.scenery.preset.currentIndexChanged.connect(self._preset_chosen)
        self.scenery.real_sky.toggled.connect(self._real_sky_toggled)

        self.forest.animations.on_change(lambda: self.scenery.picker.animate(self.forest.animations.currentData() != "off"))
        for tab in (self.scenery, self.forest, self.heatmap, self.decks, self.about, self.debug):
            tab.connect(self._changed)

        self.about.language.currentIndexChanged.connect(lambda _i: QTimer.singleShot(0, self._reopen_here))

        self._city_check = QTimer(self); self._city_check.setSingleShot(True); self._city_check.setInterval(CITY_RECHECK_MS)
        self._city_check.timeout.connect(self._sync)
        self.finished.connect(self._release)
        self.scenery.city.editingFinished.connect(self._city_check.start)
        self._reverting = True
        self._sync()




        self.show_tab(_last_tab)

        targets = self.news_targets()
        for key in news.setting_tags(cfg, today(cfg)):
            if key in targets:
                tab = targets[key][0]

                if key in getattr(tab, "new_tab_keys", ()):
                    whats_new.tag_tab(self.tabs, self.tabs.indexOf(self._page(tab)))
                else:
                    whats_new.tag(tab, targets[key][1])
        self.show_news(focus)


        mirror(self)
        tabs.currentChanged.connect(lambda _i: mirror(self))
        self.layout().activate()
        self.fit_screen()
        self.adjustSize()
        if carry.get("geometry") is not None:
            self.restoreGeometry(carry["geometry"])

        if hasattr(gui_hooks, "theme_did_change"):
            gui_hooks.theme_did_change.append(self._theme_changed)

    def fit_screen(self) -> None:
        ""

        room = self._room()
        if room is None:
            return


        QTimer.singleShot(0, lambda: self.resize(self.width(), max(self.minimumHeight(), min(room, self.sizeHint().height()))))
        over = self.minimumSizeHint().height() - room
        if over <= 0:
            return
        halves = math.ceil(over / (ROW_H / 2))
        rows = max(ROWS_FEWEST, ROWS_SHOWN - halves / 2)
        need = self.minimumSizeHint().height() - round((ROWS_SHOWN - rows) * ROW_H)
        self.scenery.picker.set_rows(rows)
        self.scenery.surprise.picker.set_rows(rows)


        self._shrink_to(need, SHRINK_TRIES)

    def _room(self) -> int | None:
        ""

        holder = self.parent()
        screen = holder.screen() if holder is not None and hasattr(holder, "screen") else QGuiApplication.primaryScreen()
        return None if screen is None else screen.availableGeometry().height() - TITLE_BAR

    def _show_whole(self, *_args) -> None:
        ""



        self._whole_tries = SHOW_WHOLE_TRIES
        self._whole.start()

    def _show_whole_step(self) -> None:
        page = self.tabs.currentWidget()
        if not isinstance(page, Scrolled) or page.widget() is self.debug:
            return
        over, room = page.verticalScrollBar().maximum(), self._room()
        if over > 0 and room is not None and self.height() < room:
            self.resize(self.width(), min(room, self.height() + over))
        if self._whole_tries > 0:
            self._whole_tries -= 1
            self._whole.start()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._show_whole()

    def _shrink_to(self, height: int, tries: int) -> None:
        if self.minimumHeight() > height and tries > 0:
            QTimer.singleShot(0, lambda: self._shrink_to(height, tries - 1))
            return
        self.resize(self.width(), max(height, self.minimumHeight()))

    def _page(self, tab):
        ""
        return self.pages.get(tab, tab)

    def tab_widgets(self) -> dict:
        return {"scenery": self.scenery, "forest": self.forest, "heatmap": self.heatmap, "decks": self.decks, "debug": self.debug, "about": self.about}

    def show_tab(self, key: str) -> bool:
        tab = self.tab_widgets().get(OLD_TAB_KEYS.get(key, key))
        if tab is None or isinstance(tab, NoDebugTab) or self.tabs.indexOf(self._page(tab)) < 0:
            return False
        self.tabs.setCurrentWidget(self._page(tab))
        return True

    def tab_key(self) -> str:
        current = self.tabs.currentWidget()
        return next((k for k, tab in self.tab_widgets().items() if self._page(tab) is current), "")

    def news_targets(self) -> dict:
        ""
        return {key: (tab, widget, name) for tab in (self.scenery, self.forest, self.heatmap, self.decks, self.about)
                for key, (widget, name) in tab.news_targets().items()}

    def show_news(self, focus: str) -> None:
        ""

        if not focus or self.show_tab(focus):
            return
        target = self.news_targets().get(focus)
        if target is None:
            return
        tab, widget, _name = target
        self.tabs.setCurrentWidget(self._page(tab))
        if hasattr(tab, "reveal"):
            tab.reveal(widget)
        if focus not in getattr(tab, "new_tab_keys", ()):
            whats_new.tag(tab, widget)
        if tab in self.pages:
            self.pages[tab].ensureWidgetVisible(widget)
        widget.setFocus()

    def _preset_chosen(self, *_args) -> None:
        ""
        key = self.scenery.preset.currentData()
        if key != presets.CUSTOM:
            self.custom.set_look(presets.apply(key, self.custom.look()))
        self._changed()

    def _day(self):
        ""

        return offer_day(dict(self._current(), **self.debug.values()))

    def _real_sky_toggled(self, on: bool) -> None:
        ""

        if on:
            self.custom.set_look({"weather": "auto", "time_of_day": "auto"})
        else:
            spec = presets.by_key().get(self.scenery.preset.currentData())
            self.custom.set_look({"weather": spec.weather if spec else "clear", "time_of_day": spec.time if spec else "day"})
        self._changed()

    def _sync(self) -> None:
        ""

        day = self._day()
        self.scenery.offer(day, self.custom.look(), debug_edition(dict(self._current(), **self.debug.values())))
        self.about.show_news(dict(self._current(), **self.debug.values()))
        self.scenery.sync()
        self.forest.sync()
        key = self.scenery.preset.currentData()
        if key == presets.CUSTOM:
            env = self.custom.look().get("environment")
            key = next((p.key for p in presets.FOREST_PRESETS if p.environment == env), presets.FOREST_PRESETS[0].key)
        self.heatmap.set_scenery(key, dict(self._current(), **self.scenery.values(), **self.debug.values()))
        self.heatmap.trees_kept(self.decks.since_on.isChecked() and self.decks.keep_trees.isChecked())
        self.heatmap.sync()
        self.decks.sync()
        self.debug.sync()

    def _changed(self, *_args) -> None:
        self._sync()
        self._debounce.start()

    def values(self) -> dict:

        known = mw.addonManager.addonConfigDefaults(self.module) or {}
        cfg = {k: v for k, v in self.opened.items() if k in known and k not in OUTSIDE_KEYS}
        cfg.update({k: v for k, v in self._current().items() if k in OUTSIDE_KEYS})
        for tab in (self.scenery, self.forest, self.heatmap, self.about, self.debug):
            cfg.update(tab.values())
        cfg.update(self.decks.values(self._current()))


        return {k: v for k, v in cfg.items() if known.get(k, object()) != v}

    def _current(self) -> dict:
        return mw.addonManager.getConfig(self.module) or {}

    def changeEvent(self, event) -> None:
        ""
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and hasattr(self, "decks"):
            self.decks.reload(self._current())
        super().changeEvent(event)

    def apply(self) -> None:
        was_active = self.isActiveWindow()
        mw.addonManager.writeConfig(self.module, self.values())
        self.on_change()


        look = {k: self._current().get(k) for k in presets.LOOK}
        if look != self.custom.look():
            self.custom.offer(offer_day(self._current()))
            self.custom.set_look(look)
            self._sync()



        if was_active:
            QTimer.singleShot(0, self._keep_focus)

    def _keep_focus(self) -> None:
        if self.isVisible() and not self.isActiveWindow() and mw.isActiveWindow():
            focused = self.focusWidget()
            self.raise_(); self.activateWindow()
            if focused:
                focused.setFocus()

    def _restore_confirmed(self, known: dict) -> bool:
        box = follow_direction(QMessageBox(self))
        box.setIcon(QMessageBox.Icon.Question)
        box.setWindowTitle(tx(RESTORE_TITLE))
        box.setText(tx(RESTORE_QUESTION))
        box.setInformativeText(restore_note(known))
        restore = box.addButton(tx(RESTORE_TITLE), QMessageBox.ButtonRole.AcceptRole)
        keep = box.addButton(QMessageBox.StandardButton.Cancel)
        keep.setText(t("settings.dialog.cancel"))
        mirror(box)
        box.setDefaultButton(keep)
        box.setEscapeButton(keep)
        box.exec()
        return box.clickedButton() is restore

    def restore_defaults(self) -> None:
        known = mw.addonManager.addonConfigDefaults(self.module) or {}
        if not self._restore_confirmed(known):
            return
        self._debounce.stop()
        self._reverting = False


        mw.addonManager.writeConfig(self.module, {k: v for k, v in self.values().items() if k in DATA_KEYS})
        self.on_change()
        self.close()

        self.reopen(self.module, self.on_change, self.on_phone,
                    carry={"original": self.original, "phone_was": self.forest.phone_was})

    def _release(self, *_args) -> None:
        ""


        global _last_tab
        _last_tab = self.tab_key()
        self.decks.days = None

        if hasattr(gui_hooks, "theme_did_change"):
            gui_hooks.theme_did_change.remove(self._theme_changed)

    def _theme_changed(self) -> None:
        ""





        if not self._theme_pending:
            self._theme_pending = True
            QTimer.singleShot(0, self._reopen_here)

    def _reopen_here(self) -> None:
        ""

        if not self.isVisible():
            return
        if self._debounce.isActive():
            self._debounce.stop()
            self.apply()
        self._reverting = False
        geometry = self.saveGeometry()
        self.close()
        self.reopen(self.module, self.on_change, self.on_phone,
                    carry={"original": self.original, "phone_was": self.forest.phone_was, "geometry": geometry})

    def accept(self) -> None:
        self._debounce.stop()
        self.apply()
        super().accept()

    def reject(self) -> None:
        ""

        self._debounce.stop()
        if self._reverting:
            known = mw.addonManager.addonConfigDefaults(self.module) or {}
            cfg = {k: v for k, v in self.original.items() if k not in OUTSIDE_KEYS}
            cfg.update({k: v for k, v in self._current().items() if k in OUTSIDE_KEYS})


            self.decks.reload(self._current())
            if self.decks.changed_outside:
                cfg["excluded_decks"] = self.decks.cancelled()
            mw.addonManager.writeConfig(self.module, {k: v for k, v in cfg.items()
                                                      if k in known and known.get(k) != v})
            self.forest.put_phone_back()
            self.on_change()
        super().reject()
