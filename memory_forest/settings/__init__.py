""




from __future__ import annotations

from aqt.qt import Qt

from ..events_state import keep_strike_rule
from ..state import config, set_settings_open
from .dialog import SettingsDialog

_open: SettingsDialog | None = None


def _closed(dialog: SettingsDialog) -> None:
    global _open
    if _open is dialog:
        _open = None
        set_settings_open(False)
        keep_strike_rule(config())


def open_settings(module: str, on_change, on_phone, focus: str = "", carry: dict | None = None) -> None:
    ""



    global _open
    if _open is not None and _open.isVisible():
        _open.show_news(focus)
        _open.raise_(); _open.activateWindow()
        return
    dialog = SettingsDialog(module, on_change, on_phone, open_settings, focus=focus, carry=carry)

    dialog.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
    dialog.finished.connect(lambda _result: _closed(dialog))
    dialog.setWindowModality(Qt.WindowModality.NonModal)
    _open = dialog
    set_settings_open(True)
    dialog.show()
