""



from __future__ import annotations

from aqt.qt import QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QSizePolicy, QStackedWidget, QVBoxLayout, QWidget

from .. import news, presets
from ..edition import debug_edition, edition_presets
from ..i18n import N_, t, tx
from ..live_weather import city_problem
from ..seasons import offer_day
from ..state import animation_mode
from .customize import Customize
from .patreon import banner
from .scenery_picker import SceneryPicker
from .surprise_page import SurprisePage
from .widgets import Link, Tab, error_style, group, hint, resize_with, set_options, set_quietly

CITY_NOTE = N_("settings.scenery.live_weather_from_met_norway_places")
CITY_MIN_W = 120
SEARCH_W = 240
LINK_GAP = 24
TILES, CUSTOMIZE, SURPRISE = 0, 1, 2


def preset_options(day, chosen: str | None, edition: str = "") -> list:
    ""


    ships = edition_presets(edition)
    return presets.options(tuple(p for p in presets.FOREST_PRESETS if p.key == chosen
                                 or (presets.unlocked(p, day) and (ships is None or p.key in ships))))


class SceneryTab(Tab):
    def __init__(self, cfg: dict, new_keys=(), improved_keys=()):
        super().__init__()


        self.preset = QComboBox(self)
        self.preset.setVisible(False)
        day = offer_day(cfg)
        set_options(self.preset, preset_options(day, presets.match(cfg), debug_edition(cfg)))
        set_quietly(self.preset, presets.match(cfg))
        self.picker = SceneryPicker(self._picked, animation_mode(cfg) != "off")
        self.picker.new_keys = set(new_keys)
        self.picker.improved_keys = set(improved_keys)
        self.picker.set_choices(self.scenery_choices(), presets.match(cfg), day)
        self.real_sky = QCheckBox(t("settings.scenery.follow_the_real_weather_and_time"))
        self.real_sky.setChecked(presets.follows_real_sky(cfg))
        self.city = QLineEdit(cfg.get("city", ""))
        self.city.setPlaceholderText(t("settings.scenery.your_city_e_g_berlin"))
        self.city.setMinimumWidth(CITY_MIN_W)
        self.city_status = hint("")
        self.city_status.setStyleSheet(error_style())
        self.custom = Customize(cfg, lambda: self.show_customize(False))
        self.customize = Link("", lambda: self.show_customize(True))

        self._changed = None
        self.surprise = SurprisePage(cfg, lambda: self.show_page(TILES), self._surprise_changed, animation_mode(cfg) != "off")
        self.surprise_link = Link("", lambda: self.show_page(SURPRISE))
        self.surprise.offer(self.scenery_choices(), day)
        self.picker.set_left_out(self.surprise.left_out)
        self.picker.search.setFixedWidth(SEARCH_W)



        tiles = QWidget()
        tv = QVBoxLayout(tiles)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.addWidget(self.picker)
        links = QHBoxLayout()
        links.setSpacing(LINK_GAP)
        links.addWidget(self.customize)
        links.addWidget(self.surprise_link)
        links.addStretch(1)
        tv.addLayout(links)
        self.stack = QStackedWidget()
        self.stack.addWidget(tiles)
        self.stack.addWidget(self.custom)
        self.stack.addWidget(self.surprise)
        self._size_to_page()



        sv = QVBoxLayout()
        sv.addWidget(self.stack)
        sky = QHBoxLayout()
        sky.addWidget(self.real_sky)
        sky.addWidget(self.city, 1)
        sv.addLayout(sky)
        sv.addWidget(self.city_status)
        sv.addWidget(hint(tx(CITY_NOTE)))
        v = QVBoxLayout(self)
        v.addWidget(banner())
        v.addWidget(group(t("settings.scenery.scenery"), sv, beside=self.picker.search))
        v.addStretch(1)

    def show_customize(self, on: bool) -> None:
        self.show_page(CUSTOMIZE if on else TILES)

    def show_page(self, page: int) -> None:
        ""

        was = self.stack.currentIndex()
        if page == was:
            return

        def turn() -> None:
            self.stack.setCurrentIndex(page)
            self._size_to_page()
            self.picker.allow_search(page == TILES)
        resize_with(self, turn)
        {CUSTOMIZE: self.custom.back, SURPRISE: self.surprise.back}.get(
            page, self.customize if was == CUSTOMIZE else self.surprise_link).setFocus()

    def _surprise_changed(self) -> None:
        self.picker.set_left_out(self.surprise.left_out)
        self._surprise_line()
        if self._changed:
            self._changed()

    def _surprise_line(self) -> None:
        ""

        self.surprise_link.setText(self.surprise.link_text())
        self.surprise_link.setVisible(self.preset.currentData() == presets.DAILY)

    def _size_to_page(self) -> None:
        ""

        for i in range(self.stack.count()):
            page = self.stack.widget(i)
            vertical = QSizePolicy.Policy.Preferred if i == self.stack.currentIndex() else QSizePolicy.Policy.Ignored
            page.setSizePolicy(QSizePolicy.Policy.Preferred, vertical)
        self.stack.updateGeometry()

    def customizing(self) -> bool:
        return self.stack.currentIndex() == CUSTOMIZE

    def offer(self, day, look: dict, edition: str = "") -> None:
        ""

        set_options(self.preset, preset_options(day, presets.match(look), edition))
        self.picker.set_choices(self.scenery_choices(), presets.match(look), day)
        self.custom.offer(day)
        self.surprise.offer(self.scenery_choices(), day)

    def _picked(self, key: str) -> None:
        ""

        if key in self.picker.new_keys or key in self.picker.improved_keys:
            news.tried(key)
        i = self.preset.findData(key)
        if i >= 0:
            self.preset.setCurrentIndex(i)

    def scenery_choices(self) -> list:
        ""
        return [self.preset.itemData(i) for i in range(self.preset.count()) if self.preset.itemData(i) != presets.CUSTOM]

    def news_targets(self) -> dict:
        ""
        return {"real_weather": (self.real_sky, "Follow the real weather"), "city": (self.city, "Your city"),
                **self.custom.news_targets()}

    def reveal(self, widget) -> None:
        ""
        if self.custom.isAncestorOf(widget):
            self.show_customize(True)

    def connect(self, changed) -> None:
        self._changed = changed
        self.city.editingFinished.connect(changed)
        self.custom.connect(changed)

    def sync(self) -> None:
        ""

        look = self.custom.look()
        key = presets.match(look)
        set_quietly(self.preset, key)
        self.picker.set_current(key)
        self.real_sky.blockSignals(True)
        self.real_sky.setChecked(presets.follows_real_sky(look))
        self.real_sky.blockSignals(False)
        live = look["weather"] == "auto"

        problem = city_problem(self.city.text()) if live else ""
        self.city_status.setText("" if not problem else
                                 t("settings.scenery.couldnt_find_this_city_check_the") if problem.startswith("city not found")
                                 else t("settings.scenery.couldnt_reach_the_weather_service_trying"))
        self.city.setEnabled(live)
        self.city_status.setVisible(bool(problem))
        self.custom.sync()
        self.customize.setText(self.custom.link_text())
        self._surprise_line()
        if key != presets.DAILY and self.stack.currentIndex() == SURPRISE:
            self.show_page(TILES)
        self.fit()

    def values(self) -> dict:
        return {"city": self.city.text().strip(), **self.custom.values(), **self.surprise.values()}
