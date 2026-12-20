""




from __future__ import annotations

import html

from aqt.qt import QBoxLayout, QCheckBox, QEvent, QFormLayout, QHBoxLayout, QLabel, QLayout, QObject, QSizePolicy, Qt, QWidget

from ..i18n import t
from .widgets import app_rtl, bidi, unmarked

NEW_STYLE = "color: white; background: #2f8f52; border-radius: 4px; padding: 1px 5px; font-size: 10px; font-weight: bold;"

NEW_HTML = ' <span style="background-color: #2f8f52; color: white; font-size: 10px; font-weight: bold;">&nbsp;{new}&nbsp;</span>'


def pill() -> QLabel:
    label = QLabel(t("settings.picker.new"))
    label.setStyleSheet(NEW_STYLE)
    label.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
    return label




TAB_ROOM = "\u2002"
TAB_GAP = 6
PILL_GAP = 8




TAB_ROOM_RTL = "\u00a0"


def tab_text(name: str, pill_width: int, space_width: int, room: str = TAB_ROOM) -> str:
    ""
    return name + room * -(-(pill_width + TAB_GAP) // max(1, space_width))


class _KeepPlaced(QObject):
    ""

    def __init__(self, bar, place):
        super().__init__(bar)
        self.place = place

    def eventFilter(self, obj, event):
        if event.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.LayoutRequest, QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.place()
        return False


def tag_tab(tabs, index: int) -> None:
    ""
    bar = tabs.tabBar()
    if index < 0 or bar.property("af_new_tab"):
        return
    bar.setProperty("af_new_tab", True)
    name, badge = unmarked(tabs.tabText(index)), pill()
    badge.setParent(bar)
    badge.adjustSize()
    fm = bar.fontMetrics()
    room = TAB_ROOM_RTL if bar.isRightToLeft() or app_rtl() else TAB_ROOM
    text = tab_text(name, badge.width(), fm.horizontalAdvance(room), room)
    tabs.setTabText(index, bidi(text, bar.isRightToLeft()))

    def place() -> None:


        r = bar.tabRect(index)
        half, room = fm.horizontalAdvance(text) // 2, fm.horizontalAdvance(name) + TAB_GAP
        x = r.center().x() + half - room - badge.width() if bar.isRightToLeft() else r.center().x() - half + room
        badge.move(x, r.center().y() - badge.height() // 2 + 1)
    bar.installEventFilter(_KeepPlaced(bar, place))
    badge.show()
    place()


def _holds(item, widget: QWidget) -> bool:
    ""
    if item is None:
        return False
    if item.widget() is widget:
        return True
    inner = item.layout()
    return inner is not None and any(_holds(inner.itemAt(i), widget) for i in range(inner.count()))


def _form_label(root: QWidget, widget: QWidget) -> QLabel | None:
    ""


    own_words = isinstance(widget, QCheckBox)
    for form in root.findChildren(QFormLayout):
        for row in range(form.rowCount()):
            field = form.itemAt(row, QFormLayout.ItemRole.FieldRole)
            if _holds(field, widget):
                if own_words and field.widget() is not widget:
                    return None
                label = form.itemAt(row, QFormLayout.ItemRole.LabelRole)
                if label is not None and isinstance(label.widget(), QLabel):
                    return label.widget()
    return None


def _box(root: QWidget, widget: QWidget) -> QBoxLayout | None:
    ""
    layouts = ([root.layout()] if root.layout() else []) + root.findChildren(QLayout)
    return next((lay for lay in layouts if isinstance(lay, QBoxLayout) and lay.indexOf(widget) >= 0), None)


def _tag_label(root: QWidget, label: QLabel) -> None:
    fixed = label.minimumWidth() if label.minimumWidth() == label.maximumWidth() else 0
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setText(label.text() + NEW_HTML.format(new=html.escape(t("settings.picker.new"))))

    if fixed and label.sizeHint().width() > fixed:
        wider = label.sizeHint().width()
        for other in root.findChildren(QLabel):
            if other.minimumWidth() == fixed == other.maximumWidth():
                other.setFixedWidth(wider)


def tag(root: QWidget, widget: QWidget) -> bool:
    ""


    if widget.property("af_new"):
        return True
    label = widget if isinstance(widget, QLabel) else _form_label(root, widget)
    if label is not None:
        _tag_label(root, label)
    else:
        box = _box(root, widget)
        if box is None:
            return False
        i = box.indexOf(widget)
        if box.direction() in (QBoxLayout.Direction.LeftToRight, QBoxLayout.Direction.RightToLeft):
            box.insertWidget(i + 1, pill(), 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            stretch = box.stretch(i)
            box.removeWidget(widget)
            row = QHBoxLayout()
            row.setSpacing(PILL_GAP)

            wide = widget.layout() is not None or widget.sizePolicy().horizontalPolicy() in (
                QSizePolicy.Policy.Expanding, QSizePolicy.Policy.MinimumExpanding)
            row.addWidget(widget, 1 if wide else 0)
            row.addWidget(pill(), 0, Qt.AlignmentFlag.AlignTop if widget.sizeHint().height() > 40 else Qt.AlignmentFlag.AlignVCenter)
            if not wide:
                row.addStretch(1)
            box.insertLayout(i, row, stretch)
    widget.setProperty("af_new", True)
    return True
