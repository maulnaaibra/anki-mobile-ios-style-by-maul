""




from __future__ import annotations

import json
import re




DEFAULT_DECAY = 0.5

STABILITY_RECALL = 0.9

_S_RE = re.compile(r'"s"\s*:\s*(-?[0-9.]+(?:[eE][-+]?\d+)?)')
_DECAY_RE = re.compile(r'"decay"\s*:\s*([0-9.]+(?:[eE][-+]?\d+)?)')


def retrievability(stability: float, elapsed_days: float, data: str) -> float:
    ""
    m = _DECAY_RE.search(data or "")
    try:
        decay = float(m.group(1)) if m else DEFAULT_DECAY
    except ValueError:
        decay = DEFAULT_DECAY
    if not 0 < decay < 1:
        decay = DEFAULT_DECAY
    factor = STABILITY_RECALL ** (-1.0 / decay) - 1
    return (1 + factor * elapsed_days / stability) ** -decay


def stability(data: str):
    ""


    if not data:
        return None
    m = _S_RE.search(data)
    if m:
        try:
            s = float(m.group(1))
        except ValueError:
            return None
        return s if s > 0 else None
    try:
        s = json.loads(data).get("s")
    except (ValueError, AttributeError):
        return None
    return float(s) if isinstance(s, (int, float)) and s > 0 else None
