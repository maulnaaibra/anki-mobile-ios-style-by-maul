""

from __future__ import annotations

import re
import sys

from aqt.qt import (
    QT_VERSION_STR,
    QAbstractButton,
    QApplication,
    QButtonGroup,
    QCalendarWidget,
    QCheckBox,
    QColor,
    QComboBox,
    QDateEdit,
    QEvent,
    QFormLayout,
    QFrame,
    QGroupBox,
    QGuiApplication,
    QHBoxLayout,
    QIcon,
    QLabel,
    QLineEdit,
    QLocale,
    QObject,
    QPixmap,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSize,
    QSizePolicy,
    Qt,
    QTabBar,
    QTextCharFormat,
    QTimer,
    QToolButton,
    QTransform,
    QVBoxLayout,
    QWidget,
)

from .. import i18n
from .palette import ERROR, HINT, LINK, chevron, color, radius, readable



PICTURE_BUTTON_STYLE = """
QPushButton {{ border: 1px solid {line}; border-radius: 7px; padding: 6px 10px; font-size: 13px;
              background: rgba(128, 128, 128, 0.10); }}
QPushButton:hover {{ background: rgba(128, 128, 128, 0.20); }}
QPushButton:checked {{ border: 2px solid {ring}; padding: 5px 9px; background: rgba(128, 128, 128, 0.16);{weight} }}
"""


def picture_button_style(bold: bool = True) -> str:
    return PICTURE_BUTTON_STYLE.format(line=color("BORDER_SUBTLE"), ring=color("BORDER_FOCUS"),
                                       weight=" font-weight: bold;" if bold else "")


def direction() -> Qt.LayoutDirection:
    ""


    return Qt.LayoutDirection.RightToLeft if i18n.direction() == "rtl" else Qt.LayoutDirection.LeftToRight


def rtl() -> bool:
    ""
    return i18n.direction() == "rtl"


def app_rtl() -> bool:
    ""

    return QGuiApplication.layoutDirection() == Qt.LayoutDirection.RightToLeft


def mirror_css(css: str, on: bool | None = None) -> str:
    ""

    if not (rtl() if on is None else on):
        return css
    return re.sub(r"\b(left|right)\b", lambda m: "right" if m.group(1) == "left" else "left", css)


def leading(widget: QWidget | None = None):
    ""



    if widget.isRightToLeft() if widget is not None else rtl():
        return Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignAbsolute
    if app_rtl():
        return Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignAbsolute
    return Qt.AlignmentFlag.AlignLeft


def forward(widget: QWidget, key) -> int:
    ""
    ahead = key in (Qt.Key.Key_Right, Qt.Key.Key_Down)
    if widget.isRightToLeft() and key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
        ahead = not ahead
    return 1 if ahead else -1






RLE, LRE, PDF = "\u202b", "\u202a", "\u202c"


RLM = "\u200f"
TAG = re.compile(r"<[a-zA-Z!/][^>]*>")


def unmarked(text: str) -> str:
    return text.replace(RLE, "").replace(LRE, "").replace(PDF, "").replace(RLM, "")


def bidi(text: str, on: bool | None = None) -> str:
    ""

    on = rtl() if on is None else on
    if not text or on == app_rtl():
        return text
    mark = RLE if on else LRE
    return "\n".join(mark + line + PDF for line in unmarked(text).split("\n"))


class _Bidi(QObject):
    ""


    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.Paint:
            _embed(obj)
        return False


def _embed(w: QWidget) -> None:
    on = w.isRightToLeft()
    if isinstance(w, QLabel):
        text = w.text()
        if on and text and not text.startswith(RLM):


            if w.textFormat() == Qt.TextFormat.AutoText and TAG.search(text.lstrip().split("\n", 1)[0]):
                w.setTextFormat(Qt.TextFormat.RichText)
            w.setText(RLM + text)
    elif isinstance(w, QAbstractButton):
        if w.text() != bidi(w.text(), on):
            w.setText(bidi(w.text(), on))
    elif isinstance(w, QGroupBox):
        if w.title() != bidi(w.title(), on):
            w.setTitle(bidi(w.title(), on))
    elif isinstance(w, QTabBar):
        for i in range(w.count()):
            if w.tabText(i) != bidi(w.tabText(i), on):
                w.setTabText(i, bidi(w.tabText(i), on))
    elif isinstance(w, QComboBox):
        for i in range(w.count()):
            if w.itemText(i) != bidi(w.itemText(i), on):
                w.setItemText(i, bidi(w.itemText(i), on))


def mirror(root: QWidget) -> None:
    ""



    if not (root.isRightToLeft() or app_rtl()):
        return
    if not root.window().testAttribute(Qt.WidgetAttribute.WA_SetLayoutDirection):
        return
    side = Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignJustify
    for w in [root] + root.findChildren(QWidget):
        if isinstance(w, (QLabel, QLineEdit)):
            a = w.alignment()
            if not (a & Qt.AlignmentFlag.AlignHCenter or a & Qt.AlignmentFlag.AlignAbsolute):
                start = Qt.AlignmentFlag.AlignRight if w.isRightToLeft() else Qt.AlignmentFlag.AlignLeft
                w.setAlignment((a & ~side) | start | Qt.AlignmentFlag.AlignAbsolute)
        if isinstance(w, (QLabel, QAbstractButton, QGroupBox, QTabBar, QComboBox)) and not w.property("af_bidi"):
            if isinstance(w, QAbstractButton) and not w.text():
                continue
            w.setProperty("af_bidi", True)
            if w.isRightToLeft() and mac_native():
                _mac_right_to_left(w)
            _embed(w)
            w.installEventFilter(_Bidi(w))


def style_name() -> str:
    ""



    style = QApplication.style()
    name = style.objectName().lower() if style is not None else ""
    if name:
        return name
    if sys.platform != "darwin":
        try:
            import aqt
            from aqt.theme import WidgetStyle, theme_manager
            if aqt.mw.pm.get_widget_style() != WidgetStyle.ANKI:
                return (getattr(theme_manager, "_default_style", None) or "fusion").lower()
        except Exception:
            pass
        return "fusion"
    mac = "macintosh" if QT_VERSION_STR.startswith("5.") else "macos"
    try:
        import aqt
        from aqt.theme import WidgetStyle
        return "fusion" if aqt.mw.pm.get_widget_style() == WidgetStyle.ANKI else mac
    except Exception:
        return mac


def mac_native() -> bool:
    ""
    return style_name() in ("macos", "macintosh")




RTL_COMBO_STYLE = """
QComboBox {{ border: 1px solid {line}; border-radius: {radius}; padding: 3px 8px 3px 24px;
            background: {ground}; color: {fg}; }}
QComboBox:focus, QComboBox:on {{ border-color: {focus}; }}
QComboBox::drop-down {{ subcontrol-origin: padding; subcontrol-position: center left; width: 20px; border: none; }}
"""


def _mac_right_to_left(w: QWidget) -> None:
    ""

    if isinstance(w, QComboBox) and not w.styleSheet():
        arrow = chevron()
        w.setStyleSheet(RTL_COMBO_STYLE.format(line=color("BORDER_SUBTLE"), radius=radius(), ground=color("BUTTON_BG"),
                                               fg=color("FG"), focus=color("BORDER_FOCUS"))
                        + (f"QComboBox::down-arrow {{ image: url({arrow}); width: 12px; height: 12px; }}" if arrow else ""))
    elif isinstance(w, (QCheckBox, QRadioButton)) and w.text():
        w.setText("\u2002" + unmarked(w.text()))


def follow_direction(widget: QWidget) -> QWidget:
    ""

    widget.setLayoutDirection(direction())
    return widget


def pixel_ratio() -> float:
    ""
    screen = QGuiApplication.primaryScreen()
    return screen.devicePixelRatio() if screen else 1.0




GROUP_MARGINS = (12, 10, 12, 10)
GROUP_TITLE_GAP = 6
HINT_PX = 12

CHOICE_GAP, CHOICE_ROW_GAP = 14, 4


def combo(options, value, fallback=None) -> QComboBox:
    ""

    box = QComboBox()
    for key, label in options:
        box.addItem(label, key)
    i = box.findData(value)
    if i < 0 and fallback is not None:
        i = box.findData(fallback)
    box.setCurrentIndex(max(i, 0))
    return box


class Choice(QWidget):
    ""



    def __init__(self, options, value, fallback=None, vertical: bool = False, gap: int | None = None, stretch: bool = True):
        super().__init__()
        self.group = QButtonGroup(self)
        self.buttons = {}
        lay = QVBoxLayout(self) if vertical else QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(gap if gap is not None else CHOICE_ROW_GAP if vertical else CHOICE_GAP)
        for key, label in options:
            b = self.make_button(key, label)
            self.group.addButton(b)
            self.buttons[key] = b
            lay.addWidget(b)
        if stretch and not vertical:
            lay.addStretch(1)

        try:
            offered = value in self.buttons
        except TypeError:
            offered = False
        self.set_quietly(value if offered else fallback)
        if self.currentData() is None and self.buttons:
            self.set_quietly(next(iter(self.buttons)))

    def make_button(self, _key, label: str):
        return QRadioButton(label)

    def setFocus(self) -> None:
        ""
        button = self.buttons.get(self.currentData())
        if button is not None:
            button.setFocus()

    def currentData(self):
        return next((k for k, b in self.buttons.items() if b.isChecked()), None)

    def set_quietly(self, value) -> None:
        ""
        button = self.buttons.get(value)
        if button is None:
            return
        self.group.blockSignals(True)
        button.setChecked(True)
        self.group.blockSignals(False)

    def on_change(self, changed) -> None:
        ""
        self.group.buttonToggled.connect(lambda _b, on: on and changed())





JOINED_STYLE = """
QPushButton {{ border: 1px solid {line}; border-left-width: {left}px; border-radius: 0; padding: 3px 10px 3px {pad}px;
              border-top-left-radius: {r0}px; border-bottom-left-radius: {r0}px;
              border-top-right-radius: {r1}px; border-bottom-right-radius: {r1}px;
              background: rgba(128, 128, 128, 0.10); }}
QPushButton:hover {{ background: rgba(128, 128, 128, 0.20); }}
QPushButton:checked {{ background: rgba(128, 128, 128, 0.38); border-color: {ring}; border-left-width: 1px; padding-left: {pad_on}px; }}
QPushButton:disabled {{ color: {off}; background: rgba(128, 128, 128, 0.05); }}
QPushButton:checked:disabled {{ color: {off}; background: rgba(128, 128, 128, 0.22); border-color: {line}; }}
"""



JOINED_PAD = 10
JOINED_RADIUS = 6


class JoinedChoice(Choice):
    ""



    def __init__(self, options, value, fallback=None, tips: dict | None = None):
        self.keys, self.tips = [k for k, _label in options], tips or {}
        super().__init__(options, value, fallback, gap=0, stretch=False)
        self.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
        for b in self.buttons.values():
            b.installEventFilter(self)
        self.group.buttonToggled.connect(lambda _b, _on: self._tab_stop())
        self._tab_stop()

    def _tab_stop(self) -> None:
        for b in self.buttons.values():
            b.setFocusPolicy(Qt.FocusPolicy.StrongFocus if b.isChecked() else Qt.FocusPolicy.ClickFocus)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            keys = list(self.buttons)
            at = keys.index(self.currentData()) + forward(obj, event.key())
            if 0 <= at < len(keys):
                self.buttons[keys[at]].setChecked(True)
                self.buttons[keys[at]].setFocus()
            return True
        return False

    def label_for(self, key, label: str) -> tuple:
        ""
        return label, self.tips.get(key, "")

    def make_button(self, key, label: str):
        at = self.keys.index(key)
        first, last = at == 0, at == len(self.keys) - 1
        label, tip = self.label_for(key, label)
        b = QPushButton(label)
        if tip:
            b.setToolTip(tip)
        b.setAutoDefault(False)
        b.setCheckable(True)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(mirror_css(JOINED_STYLE.format(line=color("BORDER_SUBTLE"), ring=color("BORDER_FOCUS"), off=color("FG_DISABLED"),
                                            left=1 if first else 0, pad=JOINED_PAD, pad_on=JOINED_PAD - (0 if first else 1),
                                            r0=JOINED_RADIUS if first else 0, r1=JOINED_RADIUS if last else 0)))
        return b


class Link(QLabel):
    ""



    def __init__(self, text: str, on_click):
        super().__init__(text)
        self.on_click = on_click
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        self.setStyleSheet(f"QLabel {{ color: {readable(LINK)}; }} QLabel:focus, QLabel:hover {{ text-decoration: underline; }}"
                           f" QLabel:disabled {{ color: {readable(HINT)}; text-decoration: none; }}")

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.Type.EnabledChange:
            self.setCursor(Qt.CursorShape.PointingHandCursor if self.isEnabled() else Qt.CursorShape.ArrowCursor)
        super().changeEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.on_click()
        else:
            super().mousePressEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return, Qt.Key.Key_Enter):
            self.on_click()
        else:
            super().keyPressEvent(event)


class Tab(QWidget):
    ""




    def minimumSizeHint(self) -> QSize:
        hint = super().minimumSizeHint()
        width = self.width() if self.width() > 0 else hint.width()
        return QSize(hint.width(), max(hint.height(), self.heightForWidth(max(width, hint.width()))))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self.fit()

    def fit(self) -> None:
        grow_window(self)


def form() -> QFormLayout:
    ""


    out = QFormLayout()
    out.setFormAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    out.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    out.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
    return out


def group(title: str, layout, beside: QWidget | None = None) -> QWidget:
    ""


    layout.setContentsMargins(*GROUP_MARGINS)
    frame = QGroupBox()
    frame.setLayout(layout)
    out = QWidget()
    v = QVBoxLayout(out)
    v.setContentsMargins(0, 0, 0, 0)
    v.setSpacing(GROUP_TITLE_GAP)
    out.title = QLabel(title)
    if beside is None:
        v.addWidget(out.title)
    else:
        row = QWidget()
        h = QHBoxLayout(row)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(out.title, 0, Qt.AlignmentFlag.AlignBottom)
        h.addStretch(1)
        h.addWidget(beside)
        row.setMinimumHeight(beside.sizeHint().height())
        v.addWidget(row)
    v.addWidget(frame)
    return out


def date_field(display_format: str) -> QDateEdit:
    ""


    box = QDateEdit()
    box.setCalendarPopup(True)

    here = QLocale(i18n.format_lang().replace("-", "_"))
    box.setLocale(here)
    box.calendarWidget().setLocale(here)
    box.setDisplayFormat(display_format)
    box.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
    arrow = chevron()
    box.setStyleSheet(f"""
    QDateEdit {{
        padding: 2px 4px 2px 6px;
        border: 1px solid {color("BORDER_SUBTLE")};
        border-radius: {radius()};
        background: {color("CANVAS_CODE")};
    }}
    QDateEdit:focus, QDateEdit:on {{ border-color: {color("BORDER_FOCUS")}; }}
    QDateEdit QLineEdit {{ border: none; background: transparent; padding: 0; }}
    QDateEdit::drop-down {{
        subcontrol-origin: border;
        subcontrol-position: top right;
        width: 20px;
        border: none;
    }}
    """ + (f"QDateEdit::down-arrow {{ image: url({arrow}); }}" if arrow else ""))
    cal = box.calendarWidget()
    cal.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
    cal.setStyleSheet(f"""
    QCalendarWidget QWidget#qt_calendar_navigationbar {{ background: {color("CANVAS_ELEVATED")}; }}
    QCalendarWidget QToolButton {{
        color: {color("FG")};
        background: transparent;
        border: none;
        border-radius: {radius()};
        padding: 3px 6px;
    }}
    QCalendarWidget QToolButton:hover {{ background: {color("BUTTON_BG")}; }}
    QCalendarWidget QToolButton::menu-indicator {{ image: none; }}
    QCalendarWidget QAbstractItemView {{
        background: {color("CANVAS_ELEVATED")};
        color: {color("FG")};
        selection-background-color: {color("BORDER_FOCUS")};
        selection-color: white;
        outline: none;
    }}
    QCalendarWidget QAbstractItemView:disabled {{ color: {color("FG_DISABLED")}; }}
    """)

    plain = QTextCharFormat()
    plain.setForeground(QColor(color("FG")))
    for day in (Qt.DayOfWeek.Saturday, Qt.DayOfWeek.Sunday):
        cal.setWeekdayTextFormat(day, plain)

    down = QPixmap(arrow) if arrow else QPixmap()


    cal.setLayoutDirection(direction())
    back = -90 if rtl() else 90
    for name, angle in (("qt_calendar_prevmonth", back), ("qt_calendar_nextmonth", -back)):
        button = cal.findChild(QToolButton, name)
        if button is not None and not down.isNull():
            button.setIcon(QIcon(down.transformed(QTransform().rotate(angle))))
    return box


def grow_window(widget: QWidget) -> None:
    ""


    win = widget.window()
    if win is widget or not win.isVisible():
        return
    need = win.minimumSizeHint().height()
    if win.height() < need:
        win.resize(win.width(), need)


def resize_with(widget: QWidget, change, tries: int = 5) -> None:
    ""



    win = widget.window()
    if win is widget:
        change()
        return

    old = win.minimumSizeHint().height()
    extra = max(0, win.height() - old)

    def fit(left: int) -> None:
        want = win.minimumSizeHint().height() + extra
        if left > 0 and (win.minimumSizeHint().height() == old or want < win.minimumHeight()):
            QTimer.singleShot(0, lambda: fit(left - 1))
            return
        win.resize(win.width(), max(want, win.minimumHeight()))
    change()
    QTimer.singleShot(0, lambda: fit(tries))

def hint_style() -> str:
    return f"color: {readable(HINT)}; font-size: {HINT_PX}px;"


def error_style() -> str:
    return f"color: {readable(ERROR)}; font-size: {HINT_PX}px;"


def hint(text: str) -> QLabel:
    ""
    label = QLabel(text)
    label.setWordWrap(True)
    label.setStyleSheet(hint_style())
    return label


def set_options(box: QComboBox, options) -> None:
    ""

    if [(box.itemData(i), unmarked(box.itemText(i))) for i in range(box.count())] == list(options):
        return
    current = box.currentData()
    box.blockSignals(True)
    box.clear()
    for key, label in options:
        box.addItem(label, key)
    box.setCurrentIndex(max(box.findData(current), 0))
    box.blockSignals(False)


def set_quietly(box: QComboBox, value) -> None:
    ""
    box.blockSignals(True)
    i = box.findData(value)
    if i >= 0:
        box.setCurrentIndex(i)
    box.blockSignals(False)


SCROLL_MIN_H = 320


class Scrolled(QScrollArea):
    ""



    def __init__(self, tab: QWidget, cap=None):
        super().__init__()
        self.cap = cap
        self.setWidget(tab)
        self.setWidgetResizable(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.viewport().setAutoFillBackground(False)
        tab.setAutoFillBackground(False)

    def bar(self) -> int:
        ""

        return self.verticalScrollBar().sizeHint().width()

    def sizeHint(self) -> QSize:
        inner = self.widget().minimumSizeHint().expandedTo(self.widget().sizeHint())
        height = inner.height() if self.cap is None else min(inner.height(), max(SCROLL_MIN_H, self.cap()))
        return QSize(inner.width() + self.bar(), height + 2 * self.frameWidth())

    def minimumSizeHint(self) -> QSize:
        return QSize(self.widget().minimumSizeHint().width() + self.bar(), SCROLL_MIN_H)
