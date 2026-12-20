""


from __future__ import annotations

from aqt.qt import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from .. import presets
from ..i18n import N_, t, tx
from .scenery_picker import SceneryPicker
from .widgets import Link, hint

BACK = N_("settings.customize.sceneries")
TITLE = N_("preset.daily")

NOTE = N_("settings.surprise.untick_the_ones_youd_rather_not")
ONE_LEFT = N_("settings.surprise.only_one_ticked_the_same_scenery")
HEADER_GAP = 12


def turn_keys(offered) -> list:
    ""
    specs = presets.by_key()
    return [k for k in offered if k in specs and k != presets.DAILY]


HEADER_BELOW = 8


class SurprisePage(QWidget):
    def __init__(self, cfg: dict, on_back, on_change, animate: bool):
        super().__init__()


        self.left_out = presets.left_out(cfg)
        self.on_change = on_change
        self.offered = []
        self.back = Link(tx(BACK), on_back)
        self.title = QLabel(tx(TITLE))
        font = self.title.font(); font.setBold(True); self.title.setFont(font)
        self.note = hint("")
        header = QHBoxLayout()
        header.setSpacing(HEADER_GAP)
        header.addWidget(self.back)
        header.addWidget(self.title)
        header.addWidget(self.note, 1)
        self.picker = SceneryPicker(self._ticked, animate, many=True)
        self.picker.allow_search(False)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.addLayout(header)
        v.addSpacing(HEADER_BELOW)
        v.addWidget(self.picker)

    def heightForWidth(self, width: int) -> int:
        ""


        if self.sizePolicy().verticalPolicy() == QSizePolicy.Policy.Ignored:
            return -1
        return super().heightForWidth(width)

    def offer(self, offered, day) -> None:
        ""
        self.offered = turn_keys(offered)
        self.picker.set_choices(self.offered, None, day)
        self.picker.set_ticked(self._kept())
        self._count()

    def _ticked(self, _key: str) -> None:
        ticked = set(self.picker.ticked())
        self.left_out = {k for k in self.left_out if k not in self.offered} | {k for k in self.offered if k not in ticked}
        self._count()
        self.on_change()

    def _kept(self) -> list:
        ""


        return [k for k in self.offered if k not in self.left_out] or list(self.offered)

    def kept(self) -> int:
        return len(self._kept())

    def link_text(self) -> str:
        ""
        kept, every = self.kept(), len(self.offered)
        if kept == every:
            return t("settings.surprise.surprise_me_dailys_sceneries_all_n", n=every)
        return t("settings.surprise.surprise_me_dailys_sceneries_kept_of", kept=kept, n=every)

    def _count(self) -> None:
        self.note.setText(tx(ONE_LEFT if self.kept() == 1 else NOTE))

    def values(self) -> dict:
        return {"surprise_left_out": sorted(self.left_out)}
