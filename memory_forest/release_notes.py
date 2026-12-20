
""






















from __future__ import annotations

import html
import json
import os
import re

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "release_notes.json")
SECTIONS = (("new", "New"), ("improved", "Improved"), ("fixed", "Fixed"), ("notes", ""))

HTML_START = "<div><b>What's new</b></div>\n"
HTML_END = "<div><b>Support</b></div>"


def load(path: str = PATH) -> list:
    ""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return []
    versions = data.get("versions") if isinstance(data, dict) else None
    return versions if isinstance(versions, list) else []


def item(entry) -> dict:
    ""
    return entry if isinstance(entry, dict) else {"text": entry}


def has(entry, have: dict) -> bool:
    ""

    for need in (item(entry).get("needs") or "").split():
        kind, _, key = need.partition(":")
        got = have.get(kind, set())
        if got is not None and not (key in got if key else got):
            return False
    return True


def for_edition(versions: list, have: dict) -> list:
    ""

    out = []
    for v in versions:
        kept = {"version": v["version"]}
        if v.get("summary"):
            kept["summary"] = v["summary"]
        plus = list(v.get("plus", []))
        for key, _head in SECTIONS:
            items = [e for e in v.get(key, []) if has(e, have)]
            plus += [item(e)["plus"] for e in v.get(key, []) if not has(e, have) and item(e).get("plus")]
            if items:
                kept[key] = items
        if plus:
            kept["plus"] = list(dict.fromkeys(plus))
        out.append(kept)
    return out


def plus_line(version: dict) -> str:
    ""

    names = version.get("plus") or []
    if not names:
        return ""
    said = names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]
    return f"Also new in Memory Forest Plus: {said}."


def items(version: dict, sections=tuple(k for k, _h in SECTIONS)) -> list:
    ""
    return [item(e) for key in sections for e in version.get(key, [])]


def to_html(versions: list) -> str:
    ""

    out = []
    for v in versions:
        out.append(f"<i>{v['version']}</i>")
        if v.get("summary"):
            out.append(f"<div>{v['summary']}</div>")
        for key, head in SECTIONS:
            if v.get(key):
                if head:
                    out.append(f"<div><b>{head}</b></div>")
                out.append("<ul>")
                out += [f"<li>{item(e)['text']}</li>" for e in v[key]]
                out.append("</ul>")
        if plus_line(v):
            out.append(f"<div>{plus_line(v)}</div>")
    return "\n".join(out) + "\n"


def in_page(page: str, versions: list) -> str:
    ""
    start = page.index(HTML_START) + len(HTML_START)
    return page[:start] + to_html(versions) + page[page.index(HTML_END, start):]


def about(versions: list) -> list:
    ""

    out = []
    for v in versions:
        sections = [(head, [e["text"] for e in items(v, (key,))]) for key, head in SECTIONS if head]
        sections = [(head, lines) for head, lines in sections if lines] + [("", [plus_line(v)])] * bool(plus_line(v))
        if sections:
            out.append((v["version"], v.get("summary", ""), sections))
    return out


def _markdown(fragment: str) -> str:
    ""
    fragment = re.sub(r"</?b>", "**", fragment)
    fragment = re.sub(r'<a href="([^"]*)">(.*?)</a>', r"[\2](\1)", fragment)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", "", fragment)).split())


def to_markdown(versions: list, version: str) -> str | None:
    ""

    v = next((v for v in versions if v.get("version") == version), None)
    if v is None:
        return None
    lines = [_markdown(v["summary"])] if v.get("summary") else []
    for key, head in SECTIONS:
        if v.get(key):
            if head:
                lines += ([""] if lines else []) + [f"### {head}", ""]
            lines += ["- " + _markdown(item(e)["text"]) for e in v[key]]
    if plus_line(v):
        lines += ([""] if lines else []) + [_markdown(plus_line(v))]
    return "\n".join(lines) + "\n"
