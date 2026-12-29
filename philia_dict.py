# Philia UI Mobile - kamus popup ala Yomitan (import ZIP Yomitan/Yomichan)
# Modul ini murni Python standard library (tanpa aqt) supaya mudah dites.
import html as _html
import json
import os
import re
import threading
import time
import zipfile

_lock = threading.RLock()
_state_lock = threading.Lock()
_import_state = {
    "running": False,
    "done": False,
    "error": "",
    "msg": "",
    "title": "",
    "terms": 0,
    "kanji": 0,
    "path": "",
}
_schema_ready = set()
_has_cache = {"key": None, "ts": 0.0, "value": False}


def _connect(db_path):
    import sqlite3
    con = sqlite3.connect(db_path, timeout=20)
    try:
        con.execute("PRAGMA busy_timeout=20000")
        con.execute("PRAGMA synchronous=NORMAL")
    except Exception:
        pass
    return con


_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS dicts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    format INTEGER DEFAULT 0,
    revision TEXT DEFAULT '',
    author TEXT DEFAULT '',
    description TEXT DEFAULT '',
    priority INTEGER DEFAULT 0,
    enabled INTEGER DEFAULT 1,
    term_count INTEGER DEFAULT 0,
    kanji_count INTEGER DEFAULT 0,
    imported_at REAL DEFAULT 0,
    source_name TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS terms (
    dict_id INTEGER NOT NULL,
    expression TEXT NOT NULL,
    reading TEXT DEFAULT '',
    rules TEXT DEFAULT '',
    tags TEXT DEFAULT '',
    score INTEGER DEFAULT 0,
    glossary TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS kanji (
    dict_id INTEGER NOT NULL,
    character TEXT NOT NULL,
    onyomi TEXT DEFAULT '',
    kunyomi TEXT DEFAULT '',
    tags TEXT DEFAULT '',
    definitions TEXT DEFAULT '',
    strokes INTEGER,
    grade INTEGER,
    frequency INTEGER,
    radical TEXT DEFAULT '',
    score INTEGER DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_terms_expr ON terms(expression COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_terms_read ON terms(reading COLLATE NOCASE);
CREATE INDEX IF NOT EXISTS idx_terms_dict ON terms(dict_id);
CREATE INDEX IF NOT EXISTS idx_kanji_char ON kanji(character);
CREATE INDEX IF NOT EXISTS idx_kanji_dict ON kanji(dict_id);
"""


def ensure_db(db_path):
    d = os.path.dirname(db_path)
    if d and not os.path.isdir(d):
        os.makedirs(d, exist_ok=True)
    key = os.path.abspath(db_path)
    with _lock:
        if key in _schema_ready and os.path.isfile(db_path):
            return
        con = _connect(db_path)
        try:
            try:
                con.execute("PRAGMA journal_mode=WAL")
            except Exception:
                pass
            con.executescript(_SCHEMA_SQL)
            con.commit()
            _schema_ready.add(key)
        finally:
            con.close()


def _invalidate_cache():
    _has_cache["key"] = None
    _has_cache["ts"] = 0.0
    _has_cache["value"] = False


def has_dictionaries(db_path):
    if not db_path or not os.path.isfile(db_path):
        return False
    now = time.time()
    key = os.path.abspath(db_path)
    with _lock:
        if _has_cache["key"] == key and (now - _has_cache["ts"]) < 1.5:
            return bool(_has_cache["value"])
    try:
        con = _connect(db_path)
        try:
            row = con.execute("SELECT 1 FROM dicts WHERE enabled=1 LIMIT 1").fetchone()
            val = row is not None
        finally:
            con.close()
    except Exception:
        val = False
    with _lock:
        _has_cache.update({"key": key, "ts": now, "value": val})
    return val


def list_dictionaries(db_path):
    if not db_path or not os.path.isfile(db_path):
        return []
    try:
        ensure_db(db_path)
        con = _connect(db_path)
        try:
            rows = con.execute(
                "SELECT id, title, format, revision, author, description, priority, "
                "enabled, term_count, kanji_count, imported_at, source_name "
                "FROM dicts ORDER BY priority ASC, id ASC"
            ).fetchall()
        finally:
            con.close()
    except Exception:
        return []
    out = []
    for r in rows:
        out.append(
            {
                "id": r[0],
                "title": r[1] or "",
                "format": r[2] or 0,
                "revision": r[3] or "",
                "author": r[4] or "",
                "description": r[5] or "",
                "priority": r[6] or 0,
                "enabled": bool(r[7]),
                "term_count": int(r[8] or 0),
                "kanji_count": int(r[9] or 0),
                "imported_at": r[10] or 0,
                "source_name": r[11] or "",
            }
        )
    return out


def delete_dictionary(db_path, dict_id):
    try:
        ensure_db(db_path)
        did = int(dict_id)
        con = _connect(db_path)
        try:
            con.execute("BEGIN IMMEDIATE")
            con.execute("DELETE FROM terms WHERE dict_id=?", (did,))
            con.execute("DELETE FROM kanji WHERE dict_id=?", (did,))
            con.execute("DELETE FROM dicts WHERE id=?", (did,))
            con.commit()
        finally:
            con.close()
        _invalidate_cache()
        return True
    except Exception:
        return False


def get_import_state():
    with _state_lock:
        return dict(_import_state)


def reset_import_state():
    with _state_lock:
        if _import_state.get("running"):
            return
        _import_state.update(
            {
                "done": False,
                "error": "",
                "msg": "",
                "title": "",
                "terms": 0,
                "kanji": 0,
                "path": "",
            }
        )


def start_import(db_path, zip_path):
    with _state_lock:
        if _import_state.get("running"):
            return False
        _import_state.update(
            {
                "running": True,
                "done": False,
                "error": "",
                "msg": "Membaca file kamus...",
                "title": "",
                "terms": 0,
                "kanji": 0,
                "path": zip_path or "",
            }
        )
    t = threading.Thread(target=_import_worker, args=(db_path, zip_path), daemon=True)
    t.start()
    return True


def _set_state(**kw):
    with _state_lock:
        _import_state.update(kw)


def _pick_members(zf):
    """Cari file bank di ZIP; utamakan yang paling dangkal."""
    index_candidates = []
    term_banks = {}
    kanji_banks = {}
    for info in zf.infolist():
        if info.is_dir():
            continue
        name = info.filename.replace("\\", "/")
        base = name.rsplit("/", 1)[-1]
        depth = name.count("/")
        low = base.lower()
        if low == "index.json":
            index_candidates.append((depth, name))
        elif re.fullmatch(r"term_bank_\d+\.json", low):
            m = re.search(r"(\d+)", low)
            n = int(m.group(1)) if m else 0
            if n not in term_banks or depth < term_banks[n][0]:
                term_banks[n] = (depth, name)
        elif re.fullmatch(r"kanji_bank_\d+\.json", low):
            m = re.search(r"(\d+)", low)
            n = int(m.group(1)) if m else 0
            if n not in kanji_banks or depth < kanji_banks[n][0]:
                kanji_banks[n] = (depth, name)
    index_members = [n for _, n in sorted(index_candidates)]
    term_members = [term_banks[k][1] for k in sorted(term_banks)]
    kanji_members = [kanji_banks[k][1] for k in sorted(kanji_banks)]
    return index_members, term_members, kanji_members


def _to_text(val):
    if val is None:
        return ""
    if isinstance(val, str):
        return val
    if isinstance(val, (list, tuple)):
        return ", ".join(_to_text(x) for x in val if x is not None and x != "")
    if isinstance(val, dict):
        if "text" in val:
            return _to_text(val.get("text"))
        if "content" in val:
            return _to_text(val.get("content"))
        return ""
    return str(val)


def _to_int(val):
    try:
        if val is None or val == "":
            return None
        return int(val)
    except Exception:
        return None


def _read_json_member(zf, name):
    with zf.open(name, "r") as fh:
        raw = fh.read()
    try:
        text = raw.decode("utf-8-sig")
    except Exception:
        text = raw.decode("utf-8", "ignore")
    return json.loads(text)


def _parse_kanji_entry(entry):
    if not isinstance(entry, (list, tuple)) or not entry:
        return None
    ch = _to_text(entry[0]).strip()
    if not ch:
        return None
    onyomi = _to_text(entry[1]) if len(entry) > 1 else ""
    kunyomi = _to_text(entry[2]) if len(entry) > 2 else ""
    tags = ""
    definitions = []
    stats = {}
    for v in entry[3:]:
        if isinstance(v, dict):
            if any(k in v for k in ("strokes", "grade", "frequency", "radical")):
                stats = v
        elif isinstance(v, (list, tuple)):
            if not definitions:
                definitions = list(v)
            elif not tags:
                tags = _to_text(v)
        elif isinstance(v, str):
            if not tags:
                tags = v
            elif not definitions:
                definitions = [v]
    return {
        "character": ch,
        "onyomi": onyomi,
        "kunyomi": kunyomi,
        "tags": tags,
        "definitions": definitions,
        "strokes": _to_int(stats.get("strokes")),
        "grade": _to_int(stats.get("grade")),
        "frequency": _to_int(stats.get("frequency")),
        "radical": _to_text(stats.get("radical")),
    }


def _import_worker(db_path, zip_path):
    con = None
    dict_id = None
    try:
        if not zip_path or not os.path.isfile(zip_path):
            raise RuntimeError("File ZIP tidak ditemukan.")
        ensure_db(db_path)
        with zipfile.ZipFile(zip_path, "r") as zf:
            index_members, term_members, kanji_members = _pick_members(zf)
            if not term_members and not kanji_members:
                raise RuntimeError(
                    "Bukan kamus Yomitan/Yomichan (tidak ada term_bank_N.json / kanji_bank_N.json)."
                )
            meta = {}
            if index_members:
                try:
                    meta = _read_json_member(zf, index_members[0]) or {}
                except Exception:
                    meta = {}
            if not isinstance(meta, dict):
                meta = {}
            title = str(meta.get("title") or os.path.splitext(os.path.basename(zip_path))[0]).strip()
            if not title:
                title = "Kamus"
            fmt = _to_int(meta.get("format")) or 0
            revision = str(meta.get("revision") or "")
            author = str(meta.get("author") or "")
            description = str(meta.get("description") or "")
            priority = _to_int(meta.get("priority")) or 0
            _set_state(title=title, msg=f"Mengimpor '{title}'...")

            con = _connect(db_path)
            try:
                con.execute("PRAGMA journal_mode=WAL")
            except Exception:
                pass
            con.execute("BEGIN IMMEDIATE")
            # Ganti kamus dengan judul sama supaya import ulang versi baru bersih.
            old_ids = [r[0] for r in con.execute("SELECT id FROM dicts WHERE title=?", (title,)).fetchall()]
            for oid in old_ids:
                con.execute("DELETE FROM terms WHERE dict_id=?", (oid,))
                con.execute("DELETE FROM kanji WHERE dict_id=?", (oid,))
                con.execute("DELETE FROM dicts WHERE id=?", (oid,))
            cur = con.execute(
                "INSERT INTO dicts (title, format, revision, author, description, priority, enabled, "
                "term_count, kanji_count, imported_at, source_name) VALUES (?,?,?,?,?,?,1,0,0,?,?)",
                (
                    title,
                    fmt,
                    revision,
                    author,
                    description,
                    priority,
                    time.time(),
                    os.path.basename(zip_path),
                ),
            )
            dict_id = cur.lastrowid
            term_count = 0
            kanji_count = 0
            batch = []
            for bname in term_members:
                try:
                    bank = _read_json_member(zf, bname)
                except Exception:
                    continue
                if not isinstance(bank, list):
                    continue
                for entry in bank:
                    try:
                        if not isinstance(entry, (list, tuple)) or len(entry) < 6:
                            continue
                        expr = _to_text(entry[0])
                        if not expr:
                            continue
                        reading = _to_text(entry[1])
                        tags = _to_text(entry[2])
                        rules = _to_text(entry[3])
                        score = _to_int(entry[4]) or 0
                        glossary = entry[5]
                        try:
                            gl_json = json.dumps(glossary, ensure_ascii=False)
                        except Exception:
                            gl_json = json.dumps(_to_text(glossary), ensure_ascii=False)
                        batch.append((dict_id, expr, reading, rules, tags, score, gl_json))
                        term_count += 1
                    except Exception:
                        continue
                if len(batch) >= 4000:
                    con.executemany(
                        "INSERT INTO terms (dict_id, expression, reading, rules, tags, score, glossary) "
                        "VALUES (?,?,?,?,?,?,?)",
                        batch,
                    )
                    batch.clear()
                _set_state(
                    terms=term_count,
                    msg=f"Mengimpor '{title}': {term_count} kata...",
                )
            if batch:
                con.executemany(
                    "INSERT INTO terms (dict_id, expression, reading, rules, tags, score, glossary) "
                    "VALUES (?,?,?,?,?,?,?)",
                    batch,
                )
                batch.clear()
            kbank = []
            for bname in kanji_members:
                try:
                    bank = _read_json_member(zf, bname)
                except Exception:
                    continue
                if not isinstance(bank, list):
                    continue
                for entry in bank:
                    try:
                        parsed = _parse_kanji_entry(entry)
                        if not parsed:
                            continue
                        defs = json.dumps(parsed["definitions"], ensure_ascii=False)
                        kbank.append(
                            (
                                dict_id,
                                parsed["character"],
                                parsed["onyomi"],
                                parsed["kunyomi"],
                                parsed["tags"],
                                defs,
                                parsed["strokes"],
                                parsed["grade"],
                                parsed["frequency"],
                                parsed["radical"],
                                0,
                            )
                        )
                        kanji_count += 1
                    except Exception:
                        continue
                if len(kbank) >= 1000:
                    con.executemany(
                        "INSERT INTO kanji (dict_id, character, onyomi, kunyomi, tags, definitions, "
                        "strokes, grade, frequency, radical, score) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                        kbank,
                    )
                    kbank.clear()
                _set_state(
                    kanji=kanji_count,
                    msg=f"Mengimpor '{title}': {term_count} kata, {kanji_count} kanji...",
                )
            if kbank:
                con.executemany(
                    "INSERT INTO kanji (dict_id, character, onyomi, kunyomi, tags, definitions, "
                    "strokes, grade, frequency, radical, score) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    kbank,
                )
            con.execute(
                "UPDATE dicts SET term_count=?, kanji_count=? WHERE id=?",
                (term_count, kanji_count, dict_id),
            )
            con.commit()
            dict_id = None
        _invalidate_cache()
        _set_state(
            running=False,
            done=True,
            error="",
            terms=term_count,
            kanji=kanji_count,
            msg=f"Kamus '{title}' terpasang: {term_count} kata, {kanji_count} kanji",
        )
    except Exception as e:
        try:
            if con is not None:
                con.rollback()
        except Exception:
            pass
        try:
            if con is not None and dict_id is not None:
                con.execute("DELETE FROM terms WHERE dict_id=?", (dict_id,))
                con.execute("DELETE FROM kanji WHERE dict_id=?", (dict_id,))
                con.execute("DELETE FROM dicts WHERE id=?", (dict_id,))
                con.commit()
        except Exception:
            pass
        _set_state(
            running=False,
            done=True,
            error=str(e) or "Gagal import kamus",
            msg="Gagal import: " + (str(e) or "file tidak valid"),
        )
    finally:
        try:
            if con is not None:
                con.close()
        except Exception:
            pass
        try:
            if zip_path and os.path.basename(zip_path).startswith("philia_pick_"):
                os.remove(zip_path)
        except Exception:
            pass


# ---------------------------------------------------------------------------
# Lookup
# ---------------------------------------------------------------------------

_CJK_RANGES = (
    (0x3400, 0x4DBF),
    (0x4E00, 0x9FFF),
    (0xF900, 0xFAFF),
    (0x20000, 0x2A6DF),
    (0x2A700, 0x2B73F),
    (0x2B740, 0x2B81F),
    (0x2B820, 0x2CEAF),
)


def _is_cjk(ch):
    if not ch:
        return False
    o = ord(ch[0])
    for lo, hi in _CJK_RANGES:
        if lo <= o <= hi:
            return True
    return False


def _is_word_char(ch, latin=False):
    if not ch:
        return False
    if ch.isspace():
        return False
    o = ord(ch)
    if 0x3040 <= o <= 0x30FF:  # kana
        return True
    if _is_cjk(ch):
        return True
    if ch.isalnum() or ch in "'’-_":
        return True
    return False


_PUNCT = set("、。，．！？!?.,:;()[]{}「」『』【】〈〉《》…・~〜\"'“”‘’\n\r\t ")


def _valid_candidate(text):
    if not text:
        return False
    if "\n" in text or "\r" in text or "\t" in text:
        return False
    for ch in text:
        if ch in _PUNCT and ch != "'" and ch != "’" and ch != "-" and ch != "_":
            return False
        if ch.isspace():
            return False
    return True


def _latin_candidates(text, pos):
    out = []
    n = len(text)
    if n == 0:
        return out

    def is_latin_char(ch):
        if not ch:
            return False
        if ch.isspace():
            return False
        return ch.isalnum() or ch in "'’-_"

    seeds = []
    for p in (pos, pos - 1):
        if 0 <= p < n and is_latin_char(text[p]):
            seeds.append(p)
    # juga cek karakter latin di sekitar pos
    for p in range(max(0, pos - 1), min(n, pos + 2)):
        if p < n and is_latin_char(text[p]):
            seeds.append(p)
    seen = set()
    for p in seeds:
        if p in seen:
            continue
        seen.add(p)
        a = p
        while a > 0 and is_latin_char(text[a - 1]):
            a -= 1
        b = p + 1
        while b < n and is_latin_char(text[b]):
            b += 1
        word = text[a:b].strip("-_")
        if not word:
            continue
        wl = word.lower()
        cands = [word]
        if wl != word:
            cands.append(wl)
        if wl.endswith("'s") or wl.endswith("’s"):
            base = word[:-2]
            if base:
                cands.append(base)
                cands.append(base.lower())
        for c in cands:
            if c and c not in out:
                out.append(c)
    return out


def _cjk_candidates(text, pos):
    n = len(text)
    if n == 0:
        return []
    pos = max(0, min(n, pos))
    found = {}
    max_len = 14
    # substring yang memotong posisi caret (start <= pos <= end)
    starts = range(max(0, pos - 10), min(n, pos) + 1)
    for a in starts:
        if a >= n:
            continue
        if not _is_word_char(text[a]):
            continue
        max_b = min(n, a + max_len)
        for b in range(a + 1, max_b + 1):
            if not _is_word_char(text[b - 1]):
                break
            if b < pos:
                continue
            cand = text[a:b]
            if not _valid_candidate(cand):
                continue
            if any(_is_cjk(c) or (0x3040 <= ord(c) <= 0x30FF) for c in cand):
                key = cand
                score = (len(cand) * 100) - abs((a + b) / 2.0 - pos) * 4.0
                # prefer candidate yang benar-benar memuat karakter di pos/pos-1
                if a <= pos - 1 and b >= pos:
                    score += 15
                if a <= pos and b >= pos + 1:
                    score += 10
                if key not in found or score > found[key]:
                    found[key] = score
    cands = sorted(found.items(), key=lambda kv: (-kv[1], -len(kv[0])))
    return [c for c, _s in cands]


def _deinflect_candidates(surface):
    """Daftar kemungkinan bentuk kamus dari kata Jepang terinfleksi (ringkas)."""
    if not surface or len(surface) < 2:
        return []
    out = []
    seen = set()

    def add(w):
        if w and w != surface and w not in seen:
            seen.add(w)
            out.append(w)

    def add_ichidan_or_godan(stem):
        if not stem:
            return
        add(stem + "る")
        if stem:
            last = stem[-1]
            godan = {
                "き": "く", "ぎ": "ぐ", "し": "す", "ち": "つ", "に": "ぬ",
                "ひ": "ぶ", "み": "む", "り": "る", "い": "う",
            }
            if last in godan:
                add(stem[:-1] + godan[last])
            if stem.endswith("し"):
                add(stem + "する")

    def i_to_u(stem):
        if not stem:
            return
        last = stem[-1]
        mp = {
            "き": "く", "ぎ": "ぐ", "し": "す", "ち": "つ", "に": "ぬ",
            "ひ": "ぶ", "み": "む", "り": "る", "い": "う",
        }
        if last in mp:
            add(stem[:-1] + mp[last])
        if stem.endswith("し"):
            add(stem + "する")

    def e_to_u(stem):
        if not stem:
            return
        last = stem[-1]
        mp = {
            "け": "く", "げ": "ぐ", "せ": "す", "て": "つ", "ね": "ぬ",
            "べ": "ぶ", "め": "む", "れ": "る", "え": "う",
        }
        if last in mp:
            add(stem[:-1] + mp[last])
        if stem.endswith("し"):
            add(stem + "する")

    # ます / ました / ません / ませんでした
    for suf in ("ませんでした", "ません", "ました", "ます"):
        if surface.endswith(suf):
            stem = surface[: -len(suf)]
            if stem:
                add_ichidan_or_godan(stem)
                if stem.endswith("し"):
                    add(stem + "する")
            break

    # ない / なかった / なくて / ないで
    for suf in ("なかった", "なくて", "ないで", "ない"):
        if surface.endswith(suf):
            stem = surface[: -len(suf)]
            if stem:
                add_ichidan_or_godan(stem)
                # godan a-row: 書かない -> 書く
                last = stem[-1]
                amp = {
                    "か": "く", "が": "ぐ", "さ": "す", "た": "つ", "な": "ぬ",
                    "ば": "ぶ", "ま": "む", "ら": "る", "わ": "う", "あ": "う",
                }
                if last in amp:
                    add(stem[:-1] + amp[last])
                if stem.endswith("し"):
                    add(stem + "する")
            break

    # て / で / た / だ
    if surface.endswith("て") or surface.endswith("で"):
        add(surface[:-1] + "る")
        if surface.endswith("って"):
            base = surface[:-2]
            add(base + "う")
            add(base + "つ")
            add(base + "る")
        elif surface.endswith("いて"):
            add(surface[:-2] + "く")
            if surface.startswith("行"):
                add("行く")
        elif surface.endswith("いで"):
            add(surface[:-2] + "ぐ")
        elif surface.endswith("して"):
            add(surface[:-2] + "す")
            add(surface[:-2] + "する")
        elif surface.endswith("んで"):
            base = surface[:-2]
            add(base + "ぶ")
            add(base + "む")
            add(base + "ぬ")
    if surface.endswith("た") or surface.endswith("だ"):
        add(surface[:-1] + "る")
        if surface.endswith("った"):
            base = surface[:-2]
            add(base + "う")
            add(base + "つ")
            add(base + "る")
            if base.startswith("行"):
                add("行く")
        elif surface.endswith("いた"):
            add(surface[:-2] + "く")
        elif surface.endswith("いだ"):
            add(surface[:-2] + "ぐ")
        elif surface.endswith("した"):
            add(surface[:-2] + "す")
            add(surface[:-2] + "する")
        elif surface.endswith("んだ"):
            base = surface[:-2]
            add(base + "ぶ")
            add(base + "む")
            add(base + "ぬ")

    # かった (adjektiva-i) / くない
    if surface.endswith("かった"):
        add(surface[:-3] + "い")
    if surface.endswith("くない"):
        add(surface[:-3] + "い")
    if surface.endswith("ければ") and len(surface) > 3:
        add(surface[:-3] + "い")

    # ば (kondisional)
    if surface.endswith("れば") and len(surface) > 2:
        add_ichidan_or_godan(surface[:-2])
    elif surface.endswith("ば") and len(surface) > 1:
        e_to_u(surface[:-1])
        add(surface[:-1] + "る")

    # う/よう (volisional)
    if surface.endswith("よう") and len(surface) > 2:
        stem = surface[:-2]
        add(stem + "る")
        i_to_u(stem)
    elif surface.endswith("う") and len(surface) > 1:
        stem = surface[:-1]
        # o-dan -> u-dan
        if stem:
            last = stem[-1]
            omp = {
                "こ": "く", "ご": "ぐ", "そ": "す", "と": "つ", "の": "ぬ",
                "ぼ": "ぶ", "も": "む", "ろ": "る", "お": "う",
            }
            if last in omp:
                add(stem[:-1] + omp[last])

    # れる / られる (potensial/pasif)
    if surface.endswith("られる") and len(surface) > 3:
        add(surface[:-3] + "る")
    if surface.endswith("れる") and len(surface) > 2:
        stem = surface[:-2]
        add(stem + "る")
        last = stem[-1] if stem else ""
        emp = {
            "け": "く", "げ": "ぐ", "せ": "す", "て": "つ", "ね": "ぬ",
            "べ": "ぶ", "め": "む", "れ": "る", "え": "う",
        }
        if last in emp:
            add(stem[:-1] + emp[last])
    # させる (kausatif)
    if surface.endswith("させる") and len(surface) > 3:
        add(surface[:-3] + "る")
    if surface.endswith("せる") and len(surface) > 2:
        add(surface[:-2] + "る")

    return out


def _query_terms(con, cand, limit=40):
    rows = con.execute(
        "SELECT t.expression, t.reading, t.rules, t.tags, t.score, t.glossary, "
        "d.id, d.title, d.priority, d.term_count "
        "FROM terms t JOIN dicts d ON d.id=t.dict_id "
        "WHERE d.enabled=1 AND t.expression = ? COLLATE NOCASE "
        "ORDER BY d.priority ASC, d.id ASC, t.score DESC LIMIT ?",
        (cand, limit),
    ).fetchall()
    if rows:
        return rows
    rows = con.execute(
        "SELECT t.expression, t.reading, t.rules, t.tags, t.score, t.glossary, "
        "d.id, d.title, d.priority, d.term_count "
        "FROM terms t JOIN dicts d ON d.id=t.dict_id "
        "WHERE d.enabled=1 AND t.reading = ? COLLATE NOCASE "
        "ORDER BY d.priority ASC, d.id ASC, t.score DESC LIMIT ?",
        (cand, limit),
    ).fetchall()
    return rows


def _query_kanji(con, ch, limit=12):
    return con.execute(
        "SELECT k.character, k.onyomi, k.kunyomi, k.tags, k.definitions, k.strokes, "
        "k.grade, k.frequency, k.radical, k.score, d.id, d.title, d.priority "
        "FROM kanji k JOIN dicts d ON d.id=k.dict_id "
        "WHERE d.enabled=1 AND k.character = ? "
        "ORDER BY d.priority ASC, d.id ASC, k.score DESC LIMIT ?",
        (ch, limit),
    ).fetchall()


def lookup(db_path, payload):
    """Cari kata/kanji dari payload JS. Mengembalikan dict siap dikirim ke JS."""
    now = time.time()
    rid = payload.get("rid", "") if isinstance(payload, dict) else ""
    if not db_path or not os.path.isfile(db_path):
        return {"rid": rid, "kind": "none", "html": "", "query": ""}
    ensure_db(db_path)
    text = str(payload.get("text") or "") if isinstance(payload, dict) else ""
    sel = str(payload.get("sel") or "") if isinstance(payload, dict) else ""
    try:
        pos = int(payload.get("pos", 0)) if isinstance(payload, dict) else 0
    except Exception:
        pos = 0
    if len(text) > 300:
        text = text[:300]
    pos = max(0, min(len(text), pos))
    con = _connect(db_path)
    try:
        has_dicts = con.execute("SELECT 1 FROM dicts WHERE enabled=1 LIMIT 1").fetchone()
        if not has_dicts:
            return {"rid": rid, "kind": "none", "html": "", "query": ""}

        candidates = []
        sel_clean = sel.strip()
        if sel_clean and len(sel_clean) <= 64:
            if "\n" not in sel_clean and "\r" not in sel_clean:
                candidates.append(sel_clean)
                if sel_clean.lower() != sel_clean:
                    candidates.append(sel_clean.lower())

        latin = _latin_candidates(text, pos) if text else []
        for c in latin:
            if c not in candidates:
                candidates.append(c)
        cjk = _cjk_candidates(text, pos) if text else []
        for c in cjk:
            if c not in candidates:
                candidates.append(c)

        # Coba kandidat terurut: exact dulu; kandidat CJK panjang boleh
        # dicoba deinfleksi sebelum turun ke substring yang lebih pendek.
        tried = set()
        matched_rows = []
        matched_surface = ""
        for cand in candidates:
            if cand in tried:
                continue
            tried.add(cand)
            rows = _query_terms(con, cand)
            if rows:
                matched_rows = rows
                matched_surface = cand
                break
            if any(_is_cjk(c) or (0x3040 <= ord(c) <= 0x30FF) for c in cand):
                for base in _deinflect_candidates(cand):
                    if base in tried:
                        continue
                    tried.add(base)
                    rows = _query_terms(con, base)
                    if rows:
                        matched_rows = rows
                        matched_surface = base
                        break
                if matched_rows:
                    break

        if matched_rows:
            html_str = _render_terms_html(matched_rows)
            if html_str:
                return {
                    "rid": rid,
                    "kind": "terms",
                    "html": html_str,
                    "query": matched_surface,
                }

        # Fallback kanji: karakter di sekitar posisi tap atau selection 1 char
        kanji_chars = []
        if sel_clean and len(sel_clean) == 1 and _is_cjk(sel_clean):
            kanji_chars.append(sel_clean)
        for p in (pos, pos - 1, pos + 1):
            if 0 <= p < len(text):
                ch = text[p]
                if _is_cjk(ch) and ch not in kanji_chars:
                    kanji_chars.append(ch)
        for ch in kanji_chars:
            krows = _query_kanji(con, ch)
            if krows:
                html_str = _render_kanji_html(krows)
                if html_str:
                    return {"rid": rid, "kind": "kanji", "html": html_str, "query": ch}
        return {"rid": rid, "kind": "none", "html": "", "query": ""}
    finally:
        con.close()


def lookup_kanji(db_path, payload):
    rid = payload.get("rid", "") if isinstance(payload, dict) else ""
    ch = str(payload.get("char") or "").strip() if isinstance(payload, dict) else ""
    if not ch or not _is_cjk(ch[0]):
        return {"rid": rid, "kind": "none", "html": "", "query": ch}
    ch = ch[0]
    if not db_path or not os.path.isfile(db_path):
        return {"rid": rid, "kind": "none", "html": "", "query": ch}
    ensure_db(db_path)
    con = _connect(db_path)
    try:
        krows = _query_kanji(con, ch)
        if not krows:
            return {"rid": rid, "kind": "none", "html": "", "query": ch}
        return {"rid": rid, "kind": "kanji", "html": _render_kanji_html(krows), "query": ch}
    finally:
        con.close()


# ---------------------------------------------------------------------------
# Rendering (aman: semua teks di-escape)
# ---------------------------------------------------------------------------

_ALLOWED_TAGS = {
    "span", "div", "p", "br", "b", "strong", "i", "em", "u", "s", "small",
    "sub", "sup", "ruby", "rt", "rp", "ul", "ol", "li", "table", "thead",
    "tbody", "tr", "td", "th", "details", "summary",
}


def _esc(text):
    return _html.escape(str(text or ""), quote=True)


_STYLE_KEYS = {
    "fontWeight": "font-weight",
    "fontStyle": "font-style",
    "fontSize": "font-size",
    "textDecorationLine": "text-decoration-line",
    "verticalAlign": "vertical-align",
    "marginTop": "margin-top",
    "marginBottom": "margin-bottom",
    "marginLeft": "margin-left",
    "marginRight": "margin-right",
    "paddingTop": "padding-top",
    "paddingBottom": "padding-bottom",
    "paddingLeft": "padding-left",
    "paddingRight": "padding-right",
    "lineHeight": "line-height",
    "letterSpacing": "letter-spacing",
    "whiteSpace": "white-space",
    "wordBreak": "word-break",
}


def _safe_style_attr(style):
    if not isinstance(style, dict):
        return ""
    bits = []
    for k, v in style.items():
        css_k = _STYLE_KEYS.get(str(k))
        if not css_k:
            continue
        val = str(v or "").strip()
        if not val or len(val) > 80:
            continue
        if not re.fullmatch(r"[#(),.%\-\w\s]+", val):
            continue
        bits.append(f"{css_k}:{val}")
    if not bits:
        return ""
    return " style='" + _esc(";".join(bits)) + "'"


def _structured_html(node):
    if node is None:
        return ""
    if isinstance(node, bool):
        return ""
    if isinstance(node, (int, float)):
        return _esc(node)
    if isinstance(node, str):
        return _esc(node).replace("\n", "<br>")
    if isinstance(node, (list, tuple)):
        return "".join(_structured_html(x) for x in node)
    if isinstance(node, dict):
        typ = str(node.get("type") or "").lower()
        if typ == "text":
            return _esc(node.get("text") or "").replace("\n", "<br>")
        if typ == "image":
            alt = node.get("alt") or node.get("title") or ""
            return f"<span class='ml-dict-img'>[{_esc(alt)}]</span>" if alt else ""
        if typ == "structured-content":
            return _structured_html(node.get("content"))
        tag = str(node.get("tag") or "").lower()
        content = node.get("content")
        if content is None:
            data = node.get("data")
            if isinstance(data, (str, list, tuple)) or (
                isinstance(data, dict) and ("content" in data or "tag" in data or "type" in data)
            ):
                content = data
        inner = _structured_html(content)
        if tag in _ALLOWED_TAGS:
            if tag == "br":
                return "<br>"
            attrs = _safe_style_attr(node.get("style"))
            return f"<{tag}{attrs}>{inner}</{tag}>"
        return inner
    return _esc(node)


def _glossary_html(glossary, budget=12000):
    parts = []
    used = 0

    def add_item(item):
        nonlocal used
        if used >= budget:
            return
        if isinstance(item, str):
            txt = _esc(item).replace("\n", "<br>")
            if txt:
                piece = f"<div class='ml-dict-sense'>{txt}</div>"
                parts.append(piece)
                used += len(txt)
        elif isinstance(item, dict):
            if str(item.get("type") or "").lower() == "structured-content" or item.get("tag"):
                txt = _structured_html(item)
                if txt:
                    parts.append(f"<div class='ml-dict-sense'>{txt}</div>")
                    used += len(txt)
            elif "text" in item:
                txt = _esc(item.get("text") or "").replace("\n", "<br>")
                if txt:
                    parts.append(f"<div class='ml-dict-sense'>{txt}</div>")
                    used += len(txt)
            else:
                txt = _structured_html(item)
                if txt:
                    parts.append(f"<div class='ml-dict-sense'>{txt}</div>")
                    used += len(txt)
        elif isinstance(item, (list, tuple)):
            for sub in item:
                add_item(sub)
        elif item is not None:
            txt = _esc(item)
            if txt:
                parts.append(f"<div class='ml-dict-sense'>{txt}</div>")
                used += len(txt)

    if isinstance(glossary, str):
        try:
            parsed = json.loads(glossary)
        except Exception:
            parsed = glossary
    else:
        parsed = glossary
    if isinstance(parsed, list):
        for it in parsed:
            add_item(it)
    else:
        add_item(parsed)
    if used >= budget:
        parts.append("<div class='ml-dict-more'>…</div>")
    return "".join(parts) or "<div class='ml-dict-sense'>-</div>"


def _expr_html(expr):
    out = []
    for ch in str(expr or ""):
        if _is_cjk(ch):
            out.append(f"<span class='ml-dict-kanji' data-k='{_esc(ch)}'>{_esc(ch)}</span>")
        else:
            out.append(_esc(ch))
    return "".join(out)


def _render_terms_html(rows):
    parts = []
    seen = set()
    count = 0
    for r in rows:
        try:
            expr, reading, rules, tags, score, glossary, did, title, priority, term_count = r
        except Exception:
            continue
        key = (str(did), str(expr), str(reading), str(glossary)[:120])
        if key in seen:
            continue
        seen.add(key)
        if count >= 18:
            break
        count += 1
        expr_s = str(expr or "")
        reading_s = str(reading or "")
        head = f"<span class='ml-dict-expr'>{_expr_html(expr_s)}</span>"
        if reading_s and reading_s != expr_s:
            head += f"<span class='ml-dict-reading'>{_esc(reading_s)}</span>"
        tags_s = str(tags or "").strip()
        if tags_s:
            head += f"<span class='ml-dict-tags'>{_esc(tags_s)}</span>"
        defs = _glossary_html(glossary)
        src = f"<div class='ml-dict-src'>{_esc(title)}</div>"
        parts.append(
            "<div class='ml-dict-entry'>"
            f"<div class='ml-dict-head'>{head}</div>"
            f"<div class='ml-dict-def'>{defs}</div>"
            f"{src}"
            "</div>"
        )
    return "".join(parts)


def _kanji_defs_html(raw):
    if isinstance(raw, str):
        try:
            val = json.loads(raw)
        except Exception:
            val = raw
    else:
        val = raw
    if isinstance(val, list):
        items = []
        for x in val:
            if x is None:
                continue
            t = _structured_html(x) if not isinstance(x, str) else _esc(x).replace("\n", "<br>")
            if t:
                items.append(t)
        if items:
            return "<br>".join(items) if all(len(i) < 60 for i in items) else "".join(
                f"<div class='ml-dict-sense'>{i}</div>" for i in items
            )
    elif val:
        return _structured_html(val)
    return ""


def _render_kanji_html(rows):
    parts = []
    seen = set()
    for r in rows:
        try:
            (
                ch,
                onyomi,
                kunyomi,
                tags,
                defs,
                strokes,
                grade,
                frequency,
                radical,
                score,
                did,
                title,
                priority,
            ) = r
        except Exception:
            continue
        key = (str(did), str(ch), str(onyomi), str(kunyomi), str(defs)[:80])
        if key in seen:
            continue
        seen.add(key)
        meta = []
        if onyomi:
            meta.append(f"<div><span class='ml-dict-k'>On</span> {_esc(onyomi)}</div>")
        if kunyomi:
            meta.append(f"<div><span class='ml-dict-k'>Kun</span> {_esc(kunyomi)}</div>")
        extra = []
        if strokes is not None:
            extra.append(f"{strokes} coretan")
        if grade is not None:
            extra.append(f"Grade {grade}")
        if frequency is not None:
            extra.append(f"Frekuensi {frequency}")
        if radical:
            extra.append(f"Radikal {radical}")
        extra_html = (
            f"<div class='ml-dict-kmeta'>{_esc(' · '.join(extra))}</div>" if extra else ""
        )
        d = _kanji_defs_html(defs)
        defs_html = f"<div class='ml-dict-def'><div class='ml-dict-sense'>{d}</div></div>" if d else ""
        parts.append(
            "<div class='ml-dict-entry ml-dict-kanji-entry'>"
            f"<div class='ml-dict-kanji-head'><div class='ml-dict-kanji-big'>{_esc(ch)}</div>"
            f"<div class='ml-dict-kanji-meta'>{''.join(meta)}{extra_html}</div></div>"
            f"{defs_html}"
            f"<div class='ml-dict-src'>{_esc(title)}</div>"
            "</div>"
        )
    return "".join(parts)
