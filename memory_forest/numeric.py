""

from __future__ import annotations

try:
    from statistics import median
except ImportError:
    def median(values) -> float:
        v = sorted(values)
        mid = len(v) // 2
        return v[mid] if len(v) % 2 else (v[mid - 1] + v[mid]) / 2
