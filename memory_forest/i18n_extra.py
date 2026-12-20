""




from __future__ import annotations

import json
import os

try:
    from . import catalog as files
except ImportError:
    import catalog as files

HERE = os.path.dirname(os.path.abspath(__file__))


def _read(path: str) -> dict:
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def scenery_english(web: str | None = None) -> dict:
    ""
    web = web or files.WEB
    out = {}
    for kind, prefix in (("envs", "env"), ("landscapes", "landscape"), ("landmarks", "landmark")):
        folder = os.path.join(web, kind)
        for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
            if not name.endswith(".json"):
                continue
            spec, key = _read(os.path.join(folder, name)), name[:-5]
            if spec.get("label"):
                out[f"{prefix}.{key}"] = spec["label"]
            preset = spec.get("preset")
            if isinstance(preset, dict) and preset.get("label"):
                pk = preset.get("key", key)
                out[f"preset.{pk}"] = preset["label"]
                if preset.get("note"):
                    out[f"preset.{pk}.note"] = preset["note"]

    plus = os.path.join(HERE, "settings", "plus.json")
    if os.path.exists(plus):
        try:
            with open(plus, encoding="utf-8") as f:
                for spec in json.load(f):
                    out.setdefault(f"preset.{spec['key']}", spec["label"])
                    if spec.get("note"):
                        out.setdefault(f"preset.{spec['key']}.note", spec["note"])
        except (OSError, ValueError, KeyError, TypeError):
            pass

    for folder in (os.path.join(web, "heatmap"), os.path.join(web, "drafts", "heatmap")):
        for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else ():
            if name.endswith(".json"):
                spec, key = _read(os.path.join(folder, name)), name[:-5]
                if spec.get("label"):
                    out.setdefault(f"heatmap_style.{key}", spec["label"])
                if spec.get("tip"):
                    out.setdefault(f"heatmap_style.{key}.tip", spec["tip"])
    return out


def english() -> dict:
    return scenery_english()
