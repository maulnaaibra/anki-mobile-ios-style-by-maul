""


from __future__ import annotations

import sys


_SETTINGS = ".core.config"
_found = None


_missed_at = -1


def _settings():
    global _found, _missed_at
    if _found is not None and sys.modules.get(_found.__name__) is _found:
        return _found
    if _found is None and len(sys.modules) == _missed_at:
        return None
    _found = None
    for name, module in list(sys.modules.items()):
        if (name.endswith(_SETTINGS) and module is not None and hasattr(module, "get_config_readonly")
                and hasattr(module, "_place_external_widgets")):
            _found = module
            break
    _missed_at = -1 if _found is not None else len(sys.modules)
    return _found


def placed() -> set:
    ""

    module = _settings()
    if module is None:
        return set()
    try:
        layout = module.get_config_readonly().get("externalWidgetLayout") or {}

        grid = layout.get("grid", layout) if isinstance(layout, dict) else {}
        return {str(k) for k in grid} if isinstance(grid, dict) else set()
    except Exception:
        return set()


def is_placed(callback) -> bool:
    return f"{callback.__module__}.{callback.__name__}" in placed()
