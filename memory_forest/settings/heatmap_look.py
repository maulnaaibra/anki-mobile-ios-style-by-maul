""



from __future__ import annotations

import datetime as _dt

from aqt.qt import (
    QButtonGroup,
    QCheckBox,
    QColor,
    QColorDialog,
    QEvent,
    QGridLayout,
    QHBoxLayout,
    QIcon,
    QImage,
    QLabel,
    QMenu,
    QObject,
    QPainter,
    QPainterPath,
    QPalette,
    QPen,
    QPixmap,
    QPoint,
    QProxyStyle,
    QPushButton,
    QRect,
    QRectF,
    QSize,
    QStyle,
    QStyleOptionMenuItem,
    Qt,
    QVBoxLayout,
    QWidget,
)
from aqt.theme import theme_manager

from .. import heatmap_look as HL
from .. import presets, scene
from ..i18n import N_, t, tx
from ..live_weather import for_config
from ..seasons import today
from .widgets import JoinedChoice, bidi, follow_direction, form, forward, hint, picture_button_style, pixel_ratio, rtl, style_name



STRIP_GAP = 2
ICON_W, ICON_H = 4 * (HL.TILE + STRIP_GAP) - STRIP_GAP, HL.TILE
SWATCH_W, SWATCH_H = 28, 16
BUTTON_COLUMNS, BUTTON_GAP = 3, 6
SCENERY_LABEL = N_("settings.heatmap_look.scenery")




PICK_LABEL = " {name} \u25be"
PICK_TIP = N_("settings.heatmap_look.your_current_scenerys_colours_or_another")
FOLLOW_NAME = N_("settings.heatmap_look.current_scenery")



TILE_PICK_TIP = N_("settings.heatmap_look.your_current_scenerys_tiles_or_another")
BUSIER_LABEL = N_("settings.heatmap_look.busier_days")

READY_TIPS = {"olive": N_("settings.heatmap_look.review_heatmaps_olive_deep_olive_green"),
              "lime": N_("settings.heatmap_look.lime_green_to_bright_lime"),
              "ice": N_("settings.heatmap_look.review_heatmaps_ice_deep_blue_to"),
              "magenta": N_("settings.heatmap_look.review_heatmaps_magenta_deep_pink_to"),
              "flame": N_("settings.heatmap_look.review_heatmaps_flame_bright_red_to")}



BUSIER_TIPS = {"lighter": N_("settings.heatmap_look.in_ankis_dark_mode_busier_days"),
               "darker": N_("settings.heatmap_look.busier_days_are_darker_in_ankis")}

TILE_LABELS = {k: f"heatmap_style.{k}" for k in HL.TILE_SPECS}
TILE_TIPS = {k: f"heatmap_style.{k}.tip" if v.get("tip") else "" for k, v in HL.TILE_SPECS.items()}

FAINT_NOTES = {("light",): N_("settings.heatmap_look.your_busiest_colour_is_hard_to"),
               ("dark",): N_("settings.heatmap_look.your_busiest_colour_is_hard_to_2"),
               ("dark", "light"): N_("settings.heatmap_look.your_busiest_colour_is_hard_to_3")}




def page_bg() -> tuple:
    ""
    return HL.PAGES["dark" if getattr(theme_manager, "night_mode", False) else "light"], getattr(theme_manager, "night_mode", False)


def forest_hour(cfg: dict) -> str:
    ""

    real, place, _error = for_config(cfg)
    try:
        return scene.choose_mood(cfg, _dt.datetime.combine(today(cfg), _dt.datetime.now().time()), real, place)["time"]
    except Exception:
        return ""


def _pixmap(pixels: dict, w: int, h: int, scale: int = 1) -> QPixmap:
    ""
    img = QImage(w, h, QImage.Format.Format_ARGB32)
    img.fill(QColor(0, 0, 0, 0))
    for (x, y), c in pixels.items():
        if 0 <= x < w and 0 <= y < h:
            img.setPixelColor(x, y, QColor(*(max(0, min(255, int(v))) for v in c)))
    dpr = max(1, round(pixel_ratio()))
    pm = QPixmap.fromImage(img.scaled(w * dpr * scale, h * dpr * scale, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.FastTransformation))
    pm.setDevicePixelRatio(dpr)
    return pm




SMOOTH_R = 1.8


def flipped(pm: QPixmap) -> QPixmap:
    ""

    if not rtl():
        return pm
    out = QPixmap.fromImage(pm.toImage().mirrored(True, False))
    out.setDevicePixelRatio(pm.devicePixelRatio())
    return out


def strip(look: dict, drawer: str = HL.TILE_DEFAULT, sample: bool = False, page: tuple | None = None, gaps: bool = True,
          smooth: tuple | None = None) -> QPixmap:
    ""
    return flipped(_strip(look, drawer, sample, page, gaps, smooth))


def _strip(look: dict, drawer: str = HL.TILE_DEFAULT, sample: bool = False, page: tuple | None = None, gaps: bool = True,
           smooth: tuple | None = None) -> QPixmap:
    ""




    bg, dark = page or page_bg()
    shades = HL.shades(look["colours"], bg, dark, look.get("exact", False), look.get("flipLight", False), look.get("darker", False),
                       look.get("hour"))
    scale = 2 if sample else 1
    pm = _pixmap(_strip_pixels(shades, drawer, dark, gaps), ICON_W, ICON_H, scale)
    return _smoothed(pm, shades, scale, *smooth) if smooth else pm


def tile_sample(look: dict, key: str, cfg: dict, here_env: str) -> QPixmap:
    ""


    key = HL.tile_style(dict(cfg, calendar_tiles=key), here_env)
    gaps, smooth = HL.TILE_STYLE[key]
    spec = HL.TILE_SPECS[key]
    drawer = "flat" if smooth and spec.get("smoothRadius") else HL.tile_env(dict(cfg, calendar_tiles=key), here_env)
    corners = (spec.get("smoothRadius", SMOOTH_R), spec.get("smoothGrow", 0)) if smooth and gaps else None
    return flipped(_pair(_strip(look, drawer, sample=True, gaps=gaps, smooth=corners), gaps))




PAIR_W, PAIR_H = 2 * (2 * HL.TILE + STRIP_GAP), 2 * ICON_H


def _pair(pm: QPixmap, gaps: bool = True) -> QPixmap:
    ""


    dpr = pm.devicePixelRatio()
    out = QPixmap(int(PAIR_W * dpr), int(PAIR_H * dpr))
    out.setDevicePixelRatio(dpr)
    out.fill(QColor(0, 0, 0, 0))
    p = QPainter(out)
    w = 2 * HL.TILE
    for at, src in ((0, 0), (w + (2 * STRIP_GAP if gaps else 0), 3 * 2 * (HL.TILE + STRIP_GAP))):
        p.drawPixmap(QRectF(at, 0, w, PAIR_H), pm, QRectF(src * dpr, 0, w * dpr, PAIR_H * dpr))
    p.end()
    return out






MENU_SHADE = {True: 1, False: 2}


def menu_tile(look: dict, key: str, cfg: dict, here_env: str) -> QPixmap:
    ""

    key = HL.tile_style(dict(cfg, calendar_tiles=key), here_env)
    gaps, smooth = HL.TILE_STYLE[key]
    spec = HL.TILE_SPECS[key]
    drawer = "flat" if smooth and spec.get("smoothRadius") else HL.tile_env(dict(cfg, calendar_tiles=key), here_env)
    corners = (spec.get("smoothRadius", SMOOTH_R), spec.get("smoothGrow", 0)) if smooth and gaps else None
    pm = _strip(look, drawer, sample=True, gaps=gaps, smooth=corners)
    shade = MENU_SHADE[page_bg()[1]]
    dpr = pm.devicePixelRatio()
    out = QPixmap(int(QUAD * dpr), int(QUAD * dpr))
    out.setDevicePixelRatio(dpr)
    out.fill(QColor(0, 0, 0, 0))
    w, at = 2 * HL.TILE, (QUAD - 2 * HL.TILE) / 2
    p = QPainter(out)
    p.drawPixmap(QRectF(at, at, w, w), pm, QRectF(shade * 2 * (HL.TILE + STRIP_GAP) * dpr, 0, w * dpr, w * dpr))
    p.end()
    return out


def _smoothed(pm: QPixmap, shades, scale: int, radius: float, grow: float) -> QPixmap:
    ""

    dpr = pm.devicePixelRatio()
    out = QPixmap(pm.size())
    out.setDevicePixelRatio(dpr)
    out.fill(QColor(0, 0, 0, 0))
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    face = HL.TILE - 1
    for i, (colour, _tone, _edge) in enumerate(shades):
        x0 = i * (HL.TILE + STRIP_GAP)


        rect = QRectF(x0 * scale, 0, (face + 2 * grow) * scale, (face + 2 * grow) * scale)
        path = QPainterPath()
        path.addRoundedRect(rect, (radius + grow) * scale, (radius + grow) * scale)
        p.fillPath(path, QColor(*(int(v) for v in colour)))
        p.save()
        p.setClipPath(path)
        src = QRectF(x0 * scale * dpr, 0, face * scale * dpr, face * scale * dpr)
        p.drawPixmap(QRectF((x0 + grow) * scale, grow * scale, face * scale, face * scale), pm, src)
        p.restore()
    p.end()
    return out


def _strip_pixels(shades, drawer: str, dark: bool, gaps: bool = True) -> dict:


    sample = HL.TILE_SPECS.get(drawer, {}).get("sample")
    if sample in ("round", "contours") and gaps:
        return round_tiles(shades, outlined=sample == "contours", dark=dark)
    if sample == "contours":
        return contour_pixels(shades, dark)
    if sample == "round":
        return rounded_pixels(shades, dark)
    pixels = {}
    for i, shade in enumerate(shades):
        for (x, y), c in HL.tile_pixels(drawer, shade, i).items():
            pixels[x + i * (HL.TILE + STRIP_GAP), y] = c
    return pixels


def rounded_pixels(shades, dark: bool = True) -> dict:
    ""

    w, h, pixels = ICON_W, HL.TILE - 1, {}
    for x in range(w):
        i = min(3, x // (HL.TILE + STRIP_GAP))
        colour, tone, _edge = shades[i]
        for y in range(h):
            lx = x - i * (HL.TILE + STRIP_GAP)
            pixels[x, y] = tone if (HL.hash_str(f"{i},{lx >> 1},{y >> 1}") & 3) == 0 else colour
    _cut_corners(pixels, w, h)
    return pixels


def round_tiles(shades, outlined: bool = False, dark: bool = True) -> dict:
    ""

    pixels, face = {}, HL.TILE - 1
    for i, (colour, _tone, _edge) in enumerate(shades):
        tile = {}
        for x in range(face):
            for y in range(face):
                tile[x, y] = colour
        _cut_corners(tile, face, face)
        if outlined:
            ink = HL.mix(shades[3][2], HL.DARK, 0.45 if dark else 0.35)
            for (x, y) in list(tile):
                if any((x + dx, y + dy) not in tile for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
                    tile[x, y] = ink
        for (x, y), c in tile.items():
            pixels[x + i * (HL.TILE + STRIP_GAP), y] = c
    return pixels


def _cut_corners(pixels: dict, w: int, h: int) -> None:
    for cx, cy, dx, dy in ((0, 0, 1, 1), (w - 1, 0, -1, 1), (0, h - 1, 1, -1), (w - 1, h - 1, -1, -1)):
        for p in ((cx, cy), (cx + dx, cy), (cx, cy + dy)):
            pixels.pop(p, None)


def contour_pixels(shades, dark: bool = True) -> dict:
    ""

    w, h, pixels = ICON_W, HL.TILE - 1, {}
    ink = HL.mix(shades[3][2], HL.DARK, 0.45 if dark else 0.35)
    band = [min(3, round(3 * x / (w - 1))) for x in range(w)]
    for x in range(w):
        for y in range(h):
            rises = x + 1 < w and band[x + 1] > band[x]
            pixels[x, y] = shades[min(3, band[x] + 1)][2] if rises else shades[band[x]][0]
    _cut_corners(pixels, w, h)
    for (x, y) in list(pixels):
        if any((x + dx, y + dy) not in pixels for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))):
            pixels[x, y] = ink
    return pixels


QUAD = 2 * HL.TILE + STRIP_GAP


def quad(look: dict, drawer: str = HL.TILE_DEFAULT) -> QPixmap:
    ""

    bg, dark = page_bg()
    shades = HL.shades(look["colours"], bg, dark, look.get("exact", False), look.get("flipLight", False), look.get("darker", False),
                       look.get("hour"))
    pixels = {}
    for i, shade in enumerate(shades):
        for (x, y), c in HL.tile_pixels(drawer, shade, i).items():
            pixels[x + (i % 2) * (HL.TILE + STRIP_GAP), y + (i // 2) * (HL.TILE + STRIP_GAP)] = c
    return flipped(_pixmap(pixels, QUAD, QUAD))


def swatch(hex_colour: str) -> QPixmap:
    pm = QPixmap(SWATCH_W * 2, SWATCH_H * 2)
    pm.setDevicePixelRatio(2)
    pm.fill(QColor(0, 0, 0, 0))
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor(128, 128, 128, 160), 1))
    p.setBrush(QColor(hex_colour))
    p.drawRoundedRect(QRectF(0.5, 0.5, SWATCH_W - 1, SWATCH_H - 1), 3, 3)
    p.end()
    return pm


def option_button(label: str, tip: str = "") -> QPushButton:
    ""
    b = QPushButton(f" {label}")
    b.setIconSize(QSize(ICON_W, ICON_H))
    b.setAutoDefault(False)
    b.setCheckable(True)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setStyleSheet(picture_button_style(bold=False))
    if tip:
        b.setToolTip(tip)
    return b


class PickButton(QPushButton):
    ""




    def __init__(self, choices, icons, tip: str, follow: str = HL.MATCH):
        super().__init__(PICK_LABEL.format(name=tx(SCENERY_LABEL)))

        self.choices, self.icons, self.follow, self.key, self.picked = choices, icons, follow, follow, None
        self.setIconSize(QSize(ICON_W, ICON_H))
        self.setAutoDefault(False)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(picture_button_style(bold=False))
        self.setToolTip(tip)
        self.clicked.connect(self._open)

    def nextCheckState(self) -> None:
        ""

        if self.isChecked() and self.group() is not None and self.group().checkedButton() is not self:
            self.setChecked(False)

    def takes(self, key) -> bool:
        return any(k == key for k, _name in self.choices())

    def set_key(self, key) -> None:
        ""
        self.key = key
        name = tx(SCENERY_LABEL) if key == self.follow else next((n for k, n in self.choices() if k == key), key)
        self.setText(PICK_LABEL.format(name=name))

    def _open(self) -> None:
        menu = follow_direction(QMenu(self))
        menu.setStyleSheet(f"QMenu {{ icon-size: {QUAD}px; }}")
        icons = self.icons()
        for i, (key, name) in enumerate(self.choices()):
            if i == 1:
                menu.addSeparator()
            act = menu.addAction(icons[key], bidi(name, menu.isRightToLeft()))
            act.setIconVisibleInMenu(True)
            if self.isChecked() and key == self.key:
                font = act.font(); font.setBold(True); act.setFont(font)
            act.triggered.connect(lambda _c=False, k=key: self._pick(k))
        if menu.isRightToLeft():
            menu._style = _MenuRightToLeft()
            menu.setStyle(menu._style)

        at = self.rect().bottomLeft()
        if self.isRightToLeft():
            at = self.rect().bottomRight() - QPoint(menu.sizeHint().width() - 1, 0)
        menu.exec(self.mapToGlobal(at))

    def _pick(self, key) -> None:
        was = self.isChecked() and self.key
        self.set_key(key)
        self.setChecked(True)
        if was and was != key and self.picked:
            self.picked()


class _MenuRightToLeft(QProxyStyle):
    ""




    def __init__(self) -> None:
        super().__init__(style_name())

        self._at: dict = {}

    def _columns(self, opt, widget) -> tuple[int, int]:
        ""
        key = (opt.maxIconWidth, opt.rect.height())
        if key not in self._at:
            width, h = max(opt.rect.width(), 200), opt.rect.height()
            img = QImage(width, h, QImage.Format.Format_ARGB32_Premultiplied)
            img.fill(0)
            red = QColor(255, 0, 0)
            pm = QPixmap(max(opt.maxIconWidth, 1), max(opt.maxIconWidth, 1))
            pm.fill(red)
            o = QStyleOptionMenuItem(opt)
            o.rect, o.direction = QRect(0, 0, width, h), Qt.LayoutDirection.LeftToRight
            o.state, o.icon, o.text = QStyle.StateFlag.State_Enabled, QIcon(pm), "\u2588\u2588"
            p = QPainter(img)
            self.baseStyle().drawControl(QStyle.ControlElement.CE_MenuItem, o, p, widget)
            p.end()
            row = [img.pixelColor(x, h // 2) for x in range(width)]
            icon = [x for x, c in enumerate(row) if c == red]
            after = icon[-1] + 1 if icon else 0
            words = [x for x in range(after, width) if row[x].alpha() > 100]
            self._at[key] = (icon[0] if icon else 4, words[0] if words else after + 6)
        return self._at[key]

    def drawControl(self, element, opt, p, widget=None) -> None:
        if (element != QStyle.ControlElement.CE_MenuItem or opt.direction != Qt.LayoutDirection.RightToLeft
                or opt.menuItemType != QStyleOptionMenuItem.MenuItemType.Normal):
            super().drawControl(element, opt, p, widget)
            return
        icon_x, words_x = self._columns(opt, widget)
        bare = QStyleOptionMenuItem(opt)
        bare.icon, bare.text, bare.direction = QIcon(), "", Qt.LayoutDirection.LeftToRight
        self.baseStyle().drawControl(element, bare, p, widget)
        r = opt.rect
        on = bool(opt.state & QStyle.StateFlag.State_Enabled)
        if not opt.icon.isNull():
            size = self.pixelMetric(QStyle.PixelMetric.PM_SmallIconSize, opt, widget)
            pm = opt.icon.pixmap(QSize(size, size), QIcon.Mode.Normal if on else QIcon.Mode.Disabled)
            w, h = round(pm.width() / pm.devicePixelRatio()), round(pm.height() / pm.devicePixelRatio())
            p.drawPixmap(r.right() + 1 - icon_x - w, r.top() + (r.height() - h) // 2, pm)
        selected = bool(opt.state & QStyle.StateFlag.State_Selected)
        p.save()
        p.setFont(opt.font)
        align = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute | Qt.AlignmentFlag.AlignVCenter
        self.drawItemText(p, r.adjusted(0, 0, -words_x, 0), int(align | Qt.TextFlag.TextSingleLine), opt.palette,
                          on, opt.text.split("\t")[0],
                          QPalette.ColorRole.HighlightedText if selected else QPalette.ColorRole.Text)
        p.restore()


class OneOf(QButtonGroup):
    ""




    def __init__(self, parent):
        super().__init__(parent)
        self.keys = {}
        self.buttonToggled.connect(lambda _b, _on: self._tab_stop())

    def add(self, key, button) -> None:
        self.keys[key] = button
        self.addButton(button)
        button.installEventFilter(self)
        self._tab_stop()

    def _tab_stop(self) -> None:
        for b in self.keys.values():
            b.setFocusPolicy(Qt.FocusPolicy.StrongFocus if b.isChecked() else Qt.FocusPolicy.ClickFocus)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            shown = [b for b in self.keys.values() if b.isVisible() and b.isEnabled()]
            if obj in shown:
                at = shown.index(obj) + forward(obj, event.key())
                if 0 <= at < len(shown):
                    if isinstance(shown[at], PickButton):
                        shown[at].setChecked(True)
                    else:
                        shown[at].click()
                    shown[at].setFocus()
            return True
        return False

    def currentData(self):
        key = next((k for k, b in self.keys.items() if b.isChecked()), None)
        b = self.keys.get(key)
        return b.key if isinstance(b, PickButton) else key

    def set_quietly(self, key) -> None:
        b = self.keys.get(key)
        if b is None:
            b = next((p for p in self.keys.values() if isinstance(p, PickButton) and p.takes(key)), None)
            if b is not None:
                b.set_key(key)
        if b is not None:
            self.blockSignals(True)
            b.setChecked(True)
            self.blockSignals(False)
            self._tab_stop()


class LookControls(QObject):
    ""

    def __init__(self, cfg: dict):
        super().__init__()
        self.cfg = cfg
        self.here = "golden_lake"
        self.edition_cfg = cfg
        self.hour = ""
        self.mine = HL.mine(cfg)
        self.changed = None
        self.source = OneOf(self)

        ready = QGridLayout()
        ready.setContentsMargins(0, 0, 0, 0)
        ready.setSpacing(BUTTON_GAP)

        self.scenery = PickButton(self._scenery_choices, self._scenery_icons, tx(PICK_TIP))
        self.scenery.picked = self._announce
        self.source.add("scenery", self.scenery)
        ready.addWidget(self.scenery, 0, 0)
        self.ready = {}


        for key, label in HL.READY_LABELS.items():
            b = option_button(tx(label), tx(READY_TIPS.get(key, "")))
            self.ready[key] = b
            self.source.add(HL.READY_PREFIX + key, b)
        self.ready_grid = ready

        self.yours = option_button(t("settings.heatmap_look.custom"), t("settings.heatmap_look.colours_you_pick_one_dim_to"))
        self.source.add(HL.MINE, self.yours)
        self.first = QPushButton()
        self.second = QPushButton()
        for b, tip, i in ((self.first, t("settings.heatmap_look.your_colour_with_a_blend_the"), 0), (self.second, t("settings.heatmap_look.the_busiest_days_colour"), 1)):
            b.setIconSize(QSize(SWATCH_W, SWATCH_H))
            b.setAutoDefault(False)
            b.setToolTip(tip)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, i=i: self._pick_colour(i))
        self.blend = QCheckBox(t("settings.heatmap_look.blend_into"))
        self.blend.setChecked(HL.mine_two(cfg))
        self.blend.toggled.connect(self._blend_toggled)
        mine_row = QHBoxLayout()
        mine_row.setContentsMargins(0, 0, 0, 0)
        mine_row.addWidget(self.yours)
        mine_row.addSpacing(8)
        mine_row.addWidget(self.first)
        mine_row.addSpacing(8)
        mine_row.addWidget(self.blend)
        mine_row.addWidget(self.second)
        mine_row.addStretch(1)

        self.busier = JoinedChoice([(k, tx(label)) for k, label in HL.BUSIER], HL.busier(cfg), "lighter",
                                   {k: tx(tip) for k, tip in BUSIER_TIPS.items()})
        self.busier_box = QWidget()
        busier_row = QHBoxLayout(self.busier_box)
        busier_row.setContentsMargins(0, 0, 0, 0)
        busier_row.addWidget(QLabel(tx(BUSIER_LABEL)))
        busier_row.addSpacing(BUTTON_GAP)
        busier_row.addWidget(self.busier)
        busier_row.addStretch(1)
        self.faint = hint("")

        self.tile_choice = OneOf(self)
        tiles_row = QGridLayout()
        tiles_row.setContentsMargins(0, 0, 0, 0)
        tiles_row.setSpacing(BUTTON_GAP)

        self.tile_pick = PickButton(self._tile_choices, self._tile_icons, tx(TILE_PICK_TIP), follow=HL.TILE_FOLLOW)
        self.tile_pick.setIconSize(QSize(PAIR_W, PAIR_H))
        self.tile_pick.picked = self._announce
        self.tile_choice.add(HL.TILE_FOLLOW, self.tile_pick)

        self.tile_buttons = {}
        for key in HL.BASIC_TILES:
            b = option_button(tx(TILE_LABELS[key]), tx(TILE_TIPS[key]))
            b.setIconSize(QSize(PAIR_W, PAIR_H))
            self.tile_buttons[key] = b
            self.tile_choice.add(key, b)
        self.tiles_grid = tiles_row
        self.tile_choice.set_quietly(HL.tiles_choice(cfg))


        self.tile_choice.buttonToggled.connect(lambda _b, on: on and self._announce())
        for line in (self.faint,):
            line.setVisible(False)


        self.colours = QVBoxLayout()


        rows = form()
        rows.setVerticalSpacing(BUTTON_GAP)
        rows.addRow(ready)

        mine_box = QVBoxLayout()
        mine_box.setContentsMargins(0, 0, 0, 0)
        mine_box.addLayout(mine_row)
        mine_box.addWidget(self.faint)
        rows.addRow(mine_box)
        rows.addRow(self.busier_box)
        self.colours.addLayout(rows)
        self.tiles_box = QVBoxLayout()
        self.tiles_box.addLayout(tiles_row)
        self.source.buttonToggled.connect(lambda _b, on: on and self._announce())
        self.busier.on_change(self._announce)
        self.source.set_quietly(HL.colours_choice(cfg))
        self._drawn = None
        self._laid = None
        self.set_scenery("golden_lake", cfg)

    def on_change(self, changed) -> None:
        self.changed = changed

    def _announce(self) -> None:
        self.refresh()
        if self.changed:
            self.changed()

    def _blend_toggled(self, _on: bool) -> None:
        self.source.keys[HL.MINE].setChecked(True)
        self._announce()

    def _pick_colour(self, i: int) -> None:
        picked = QColorDialog.getColor(QColor(self.mine[i]), (self.first, self.second)[i].window(), t("settings.heatmap_look.your_colour") if i == 0 else t("settings.heatmap_look.your_busiest_days_colour"))
        if not picked.isValid():
            return
        self.mine[i] = picked.name().lower()
        if i == 1 and not self.blend.isChecked():
            self.blend.blockSignals(True)
            self.blend.setChecked(True)
            self.blend.blockSignals(False)
        if self.source.currentData() != HL.MINE:
            self.source.keys[HL.MINE].setChecked(True)
        else:
            self._announce()

    def set_scenery(self, key: str, edition_cfg: dict) -> None:
        ""

        spec = presets.by_key().get(key)
        if key == presets.DAILY:
            spec = presets.todays(edition_cfg, today(edition_cfg))
        self.here = spec.key if spec else self.here
        self.edition_cfg = edition_cfg
        self.hour = forest_hour(edition_cfg)


        colours = list(self.ready)
        tiles = [k for k in self.tile_buttons if HL.tile_shown(k, edition_cfg)]
        own_tiles = [k for k, _name in self._tile_choices()]

        if self._laid != (colours, tiles):
            self._laid = (colours, tiles)
            self._place(self.ready_grid, [self.scenery] + [self.ready[k] for k in colours], [self.ready[k] for k in self.ready if k not in colours])

            self._place(self.tiles_grid, [self.tile_pick] + [self.tile_buttons[k] for k in tiles], [self.tile_buttons[k] for k in self.tile_buttons if k not in tiles],
                        columns=len(tiles) + 1)

            self._even([self.scenery, *(self.ready[k] for k in colours), self.yours])
        source = self.source.currentData()
        offered = [*colours, *(k[len(HL.READY_PREFIX):] for k, _n in self._scenery_choices() if k != HL.MATCH)]
        if source is None or (source.startswith(HL.READY_PREFIX) and source[len(HL.READY_PREFIX):] not in offered):
            self.source.set_quietly(HL.MATCH)
        if self.tile_choice.currentData() not in tiles + own_tiles:
            self.tile_pick.set_key(HL.TILE_FOLLOW)
            self.tile_choice.set_quietly(HL.TILE_FOLLOW)
        self.refresh()

    def _scenery_choices(self) -> list:
        ""


        known = presets.by_key()
        return [(HL.MATCH, tx(FOLLOW_NAME))] + [(HL.READY_PREFIX + k, tx(known[k].name)) for k in HL.SCENERY_READY
                                           if k in known and HL.scenery_ready_env(k, self.edition_cfg)]

    def _scenery_icons(self) -> dict:
        ""
        here_env = presets.by_key()[self.here].environment
        cfg = dict(self.edition_cfg, **self._values_now())
        drawn = HL.tile_env(cfg, here_env)
        drawn = drawn if drawn in HL.DRAWERS else HL.TILE_DEFAULT
        return {key: QIcon(quad(HL.preview_look(dict(cfg, calendar_colours=key), here_env, self.hour), drawn)) for key, _name in self._scenery_choices()}

    def _tile_choices(self) -> list:
        ""



        names = {p.environment: p.name for p in presets.FOREST_PRESETS}
        return [(HL.TILE_FOLLOW, tx(FOLLOW_NAME))] + [(k, tx(names.get(HL.TILE_ENVS[k], TILE_LABELS[k]))) for k in HL.SCENERY_TILES
                                                 if HL.tile_shown(k, self.edition_cfg)]

    def _tile_icons(self) -> dict:
        ""




        here_env = presets.by_key()[self.here].environment
        cfg = dict(self.edition_cfg, **self._values_now(), calendar_colours=HL.MATCH)
        icons = {}
        for key, _name in self._tile_choices():
            env = HL.TILE_ENVS.get(key, here_env)
            icons[key] = QIcon(menu_tile(HL.preview_look(dict(cfg, calendar_tiles=key), env, self.hour), key, cfg, env))
        return icons

    def _values_now(self) -> dict:
        return {"calendar_mine": list(self.mine), "calendar_mine_two": self.blend.isChecked(),
                "calendar_tiles": self.tile_choice.currentData() or HL.TILE_FOLLOW,
                "calendar_busier": self.busier.currentData() or "lighter"}

    @staticmethod
    def _even(buttons: list) -> None:
        widest = max(b.sizeHint().width() for b in buttons)
        for b in buttons:
            b.setMinimumWidth(widest)

    @staticmethod
    def _place(grid, shown: list, hidden: list, columns: int = BUTTON_COLUMNS) -> None:
        ""

        for b in shown + hidden:
            grid.removeWidget(b)
        for b in hidden:
            b.setVisible(False)
        rows = max(1, -(-len(shown) // max(1, columns)))
        sizes = [len(shown) // rows + (1 if r < len(shown) % rows else 0) for r in range(rows)]
        places = [(r, c) for r, n in enumerate(sizes) for c in range(n)]
        for b, (row, col) in zip(shown, places):
            grid.addWidget(b, row, col)
            if b.parent() is not None:
                b.setVisible(True)
        used = max(sizes) if shown else 0
        for c in range(grid.columnCount() + 1):
            grid.setColumnStretch(c, 1 if c == used else 0)

    def values(self) -> dict:
        return {
            "calendar_colours": self.source.currentData() or HL.MATCH,
            "calendar_mine": list(self.mine),
            "calendar_mine_two": self.blend.isChecked(),
            "calendar_tiles": self.tile_choice.currentData() or HL.TILE_FOLLOW,
            "calendar_busier": self.busier.currentData() or "lighter",
        }

    def refresh(self) -> None:
        ""

        if self.busier_box.parent() is not None:
            dark = page_bg()[1]
            self.busier_box.setVisible(dark)


        mine_look = HL.preview_look(dict(self.edition_cfg, **self.values()), presets.by_key()[self.here].environment)
        faint = HL.faint_on(mine_look["colours"]) if self.source.currentData() == HL.MINE else []
        self.faint.setText(tx(FAINT_NOTES[tuple(p for p in ("dark", "light") if p in faint)]) if faint else "")
        if self.faint.parent() is not None:
            self.faint.setVisible(bool(faint))
        state = (self.here, self.hour, repr(sorted(self.values().items())), HL.debug_edition(self.edition_cfg), page_bg())
        if state == self._drawn:
            return
        self._drawn = state
        here_env = presets.by_key()[self.here].environment
        cfg = dict(self.edition_cfg, **self.values())

        drawn = HL.tile_env(cfg, here_env)
        drawn = drawn if drawn in HL.DRAWERS else HL.TILE_DEFAULT
        self.scenery.setIcon(QIcon(strip(HL.preview_look(dict(cfg, calendar_colours=self.scenery.key), here_env, self.hour), drawn)))
        for key, b in self.ready.items():
            look = HL.preview_look(dict(cfg, calendar_colours=HL.READY_PREFIX + key), here_env)
            b.setIcon(QIcon(strip(look, drawn)))
        self.yours.setIcon(QIcon(strip(HL.preview_look(dict(cfg, calendar_colours=HL.MINE), here_env), drawn)))
        for b, c in ((self.first, self.mine[0]), (self.second, self.mine[1])):
            icon = QIcon(swatch(c))
            icon.addPixmap(swatch(c), QIcon.Mode.Disabled)
            b.setIcon(icon)
        self.second.setEnabled(self.blend.isChecked())
        look = HL.preview_look(cfg, here_env, self.hour)
        for key, b in self.tile_buttons.items():
            b.setIcon(QIcon(tile_sample(look, key, cfg, here_env)))
        self.tile_pick.setIcon(QIcon(tile_sample(look, self.tile_pick.key, cfg, here_env)))
