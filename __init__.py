import os
import shutil
import sys
import platform
import traceback
import json
import threading
import time
import urllib.request
import urllib.parse
import http.server
import socketserver
import re
import zipfile
import mimetypes
import hashlib

from aqt import mw, gui_hooks
from aqt.qt import (
    QAction,
    QApplication,
    QCheckBox,
    QDesktopServices,
    QDialog,
    QDialogButtonBox,
    QEvent,
    QFileDialog,
    QGuiApplication,
    QHBoxLayout,
    QImage,
    QLabel,
    QMenu,
    QMessageBox,
    QObject,
    QPoint,
    QPushButton,
    QSize,
    QSlider,
    QSplitter,
    QTimer,
    QUrl,
    QVBoxLayout,
    QWidget,
    Qt,
)

ADDON_DIR = os.path.dirname(__file__)
WEB_DIR = os.path.join(ADDON_DIR, "web")
os.makedirs(WEB_DIR, exist_ok=True)

PKG = None
try:
    PKG = mw.addonManager.addonFromModule(__name__)
except Exception:
    PKG = os.path.basename(ADDON_DIR)

try:
    mw.addonManager.setWebExports(__name__, r"web/.*")
except Exception as e:
    print("MobileLook setWebExports error:", e)

_philia_dict = None


def _get_dict_mod():
    """Import modul kamus secara lazy (jangan sentuh sqlite3 saat startup)."""
    global _philia_dict
    if _philia_dict is not None:
        return _philia_dict
    try:
        from . import philia_dict as mod
    except Exception:
        try:
            import philia_dict as mod
        except Exception:
            return None
    _philia_dict = mod
    return _philia_dict

DEFAULTS = {"enabled": True, "mobile_only": True, "wallpaper": "", "wallpaper_enabled": True, "wallpaper_slideshow": False, "wallpaper_interval": 60, "wallpaper_list": [], "wallpaper_slots": {}, "wallpaper_slideshow_photos": [], "wallpaper_slideshow_active": "", "dim": 35, "blur": 0, "opacity": 100, "ankiconnect": False, "discord_presence": True, "deck_order": {}, "webBindPort": 8765, "theme_mode": "system", "ui_style": "ios", "topbar_collapsed": False, "update_skip_version": 0, "update_notify": True}
_PICKER_REF = {}

# Auto-update: add-on ambil kode terbaru dari GitHub / PC lewat Tailscale
ADDON_VERSION = 179
DISPLAY_VERSION = "1.5.2"
UPDATE_BASES = [
    "https://raw.githubusercontent.com/maulnaaibra/anki-mobile-ios-style-by-maul/main",
    "https://github.com/maulnaaibra/anki-mobile-ios-style-by-maul/raw/refs/heads/main",
    "http://100.92.3.88:8090",
    "http://ibrauhuy-1.tailabb513.ts.net:8090",
    "https://cdn.jsdelivr.net/gh/maulnaaibra/anki-mobile-ios-style-by-maul@main",
]
_update_lock = threading.Lock()


def is_mobile_device():
    try:
        if os.environ.get("MOBILELOOK_FORCE_MOBILE") == "1":
            return True
        if sys.platform.lower() in ("ios", "android"):
            return True
        if platform.system().lower() in ("ios", "android"):
            return True
        home = os.path.expanduser("~").replace("\\", "/").lower()
        if "/var/mobile" in home or "/containers/data/application" in home:
            return True
        if "/data/user/" in home or "/storage/emulated/" in home:
            return True
        blob = (sys.executable + " " + " ".join(sys.argv) + " " + home).lower()
        if "kioku" in blob or "ankimobile" in blob:
            return True
    except Exception:
        pass
    return False


REQUIRED_CORS = [
    "http://localhost",
    "http://127.0.0.1",
] + [
    f"http://{host}:{port}"
    for port in (5173, 5180, 5181, 5182, 5183, 5184, 5185, 5199)
    for host in ("127.0.0.1", "localhost")
] + [
    "http://192.168.1.5:5180",
    "https://philiatracker.my.id",
    "https://www.philiatracker.my.id",
    "https://homeserver.tailabb513.ts.net",
    "https://homeserver.tailabb513.ts.net:8443",
    "https://ibrauhuy-1.tailabb513.ts.net",
    "https://ibrauhuy-1.tailabb513.ts.net:8443",
]
ALLOWED_CONF_KEYS = set(DEFAULTS.keys()) | {
    "webBindAddress", "webBindPort", "webCorsOriginList", "webCorsOrigin",
    "ignoreOriginList", "apiPollInterval", "apiLogPath", "apiVersion",
    "webBacklog", "webTimeout",
}


def get_conf():
    conf = mw.addonManager.getConfig(__name__)
    if not isinstance(conf, dict):
        conf = {}
    for k, v in DEFAULTS.items():
        conf.setdefault(k, v)
    # bersihkan key lama (mis. sisa Memory Forest) yang tersimpan di meta config
    for k in list(conf.keys()):
        if k not in ALLOWED_CONF_KEYS:
            conf.pop(k, None)
    # paksa setting AnkiConnect yang benar (walau config lama di HP masih 0.0.0.0)
    conf["webBindAddress"] = "0.0.0.0"
    conf["webBindPort"] = 8765
    conf["apiPollInterval"] = 100
    origins = conf.get("webCorsOriginList")
    if not isinstance(origins, list):
        origins = []
    for o in REQUIRED_CORS:
        if o not in origins:
            origins.append(o)
    conf["webCorsOriginList"] = origins
    if not isinstance(conf.get("ignoreOriginList"), list):
        conf["ignoreOriginList"] = []
    return conf


def save_conf(conf):
    mw.addonManager.writeConfig(__name__, conf)


def _style_active(conf=None):
    try:
        if conf is None:
            conf = get_conf()
        if not conf.get("enabled", True):
            return False
        if conf.get("mobile_only", True) and not is_mobile_device():
            return False
        return True
    except Exception:
        return False


def _ui_style(conf=None):
    try:
        if conf is None:
            conf = get_conf()
        v = str(conf.get("ui_style", "ios") or "ios").strip().lower()
        if v in ("classic", "native", "default", "anki"):
            return "classic"
        return "ios"
    except Exception:
        return "ios"


def _use_ios_ui(conf=None):
    try:
        if conf is None:
            conf = get_conf()
        return bool(_style_active(conf))
    except Exception:
        return False


def _use_classic_ui(conf=None):
    try:
        if conf is None:
            conf = get_conf()
        if not _style_active(conf):
            return False
        return _ui_style(conf) == "classic"
    except Exception:
        return False

def _ensure_wallpaper_blur(name, blur):
    try:
        blur = int(round(float(blur)))
    except Exception:
        blur = 0
    if blur <= 0:
        return ""
    blur = max(1, min(30, blur))
    src = os.path.join(WEB_DIR, name)
    if not os.path.isfile(src):
        return ""
    try:
        _h = hashlib.md5(name.encode("utf-8", "ignore")).hexdigest()[:10]
    except Exception:
        _h = "img"
    cache_name = f"wallpaper_blur3_{blur}_{_h}.jpg"
    cache = os.path.join(WEB_DIR, cache_name)
    try:
        if (
            os.path.isfile(cache)
            and os.path.getsize(cache) > 0
            and os.path.getmtime(cache) >= os.path.getmtime(src)
        ):
            return cache_name
    except Exception:
        pass
    try:
        img = QImage(src)
        if img.isNull():
            return ""
        w, h = img.width(), img.height()
        if w < 2 or h < 2:
            return ""
        out = None
        try:
            # Blur halus (mirip filter: blur CSS) dihitung sekali di resolusi terbatas,
            # lalu di-upscale halus. Hasilnya di-cache supaya halaman tidak blur ulang.
            from aqt.qt import (
                QGraphicsScene,
                QGraphicsPixmapItem,
                QGraphicsBlurEffect,
                QPainter,
                QPixmap,
                QColor,
                QRectF,
            )
            try:
                sw_css = max(200.0, float(mw.width()))
                sh_css = max(300.0, float(mw.height()))
            except Exception:
                sw_css, sh_css = 390.0, 844.0
            cover = max(sw_css / float(w), sh_css / float(h))
            sigma_src = float(blur) / max(0.05, cover)
            src_long = max(w, h)
            out_long = min(src_long, 1280)
            out_scale = out_long / float(src_long)
            proc_long = min(out_long, 960)
            proc_scale = proc_long / float(src_long)
            tw = max(2, int(round(w * proc_scale)))
            th = max(2, int(round(h * proc_scale)))
            small = img.scaled(
                tw,
                th,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            radius = max(0.6, 1.75 * sigma_src * proc_scale)
            pad = int(radius * 2.2) + 2
            pw, ph = tw + 2 * pad, th + 2 * pad
            canvas = QImage(pw, ph, QImage.Format.Format_ARGB32_Premultiplied)
            canvas.fill(QColor(0, 0, 0, 0))
            # Perluas tepi dengan pantulan gambar (tanpa zoom) supaya hasil blur
            # tidak gelap di pinggir dan framing tetap sama dengan wallpaper asli.
            variants = [
                small,
                small.mirrored(True, False),
                small.mirrored(False, True),
                small.mirrored(True, True),
            ]
            ni = (pad + tw - 1) // tw
            nj = (pad + th - 1) // th
            painter = QPainter(canvas)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            for gi in range(-ni, ni + 1):
                for gj in range(-nj, nj + 1):
                    var = variants[(1 if gi & 1 else 0) + (2 if gj & 1 else 0)]
                    painter.drawImage(pad + gi * tw, pad + gj * th, var)
            painter.end()
            scene = QGraphicsScene()
            item = QGraphicsPixmapItem(QPixmap.fromImage(canvas))
            eff = QGraphicsBlurEffect()
            eff.setBlurRadius(radius)
            try:
                eff.setBlurHints(QGraphicsBlurEffect.BlurHint.QualityHint)
            except Exception:
                pass
            item.setGraphicsEffect(eff)
            scene.addItem(item)
            blurred = QImage(pw, ph, QImage.Format.Format_ARGB32_Premultiplied)
            blurred.fill(QColor(0, 0, 0, 0))
            painter = QPainter(blurred)
            painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
            scene.render(
                painter,
                QRectF(0, 0, pw, ph),
                QRectF(-3, -3, pw + 6, ph + 6),
            )
            painter.end()
            cropped = blurred.copy(pad, pad, tw, th)
            ow = max(2, int(round(w * out_scale)))
            oh = max(2, int(round(h * out_scale)))
            out = cropped.scaled(
                ow,
                oh,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            try:
                scene.clear()
            except Exception:
                pass
        except Exception:
            out = None
        if out is None or out.isNull():
            # Fallback: perkecil bertahap lalu perbesar halus.
            factor = max(3, min(40, blur * 2 + 1))
            sw = max(2, w // factor)
            sh = max(2, h // factor)
            small = img
            while (
                small.width() // 2 >= sw
                and small.height() // 2 >= sh
                and small.width() > 8
                and small.height() > 8
            ):
                small = small.scaled(
                    max(2, small.width() // 2),
                    max(2, small.height() // 2),
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            if small.width() != sw or small.height() != sh:
                small = small.scaled(
                    sw,
                    sh,
                    Qt.AspectRatioMode.IgnoreAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            out = small.scaled(
                w,
                h,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        if out.save(cache, "JPEG", 90):
            return cache_name
    except Exception:
        pass
    return ""


_WALLPAPER_SLOTS = ("home", "overview", "review")
_WALLPAPER_SLOT_LABELS = {"home": "Beranda", "overview": "Overview", "review": "Review"}


def _normalize_wallpaper_slots(conf):
    raw = conf.get("wallpaper_slots")
    if not isinstance(raw, dict):
        raw = {}
    out = {}
    for key in _WALLPAPER_SLOTS:
        entry = raw.get(key)
        lst = []
        active = ""
        if isinstance(entry, dict):
            rlist = entry.get("list")
            if isinstance(rlist, list):
                for n in rlist:
                    if isinstance(n, str) and n and n not in lst and os.path.isfile(os.path.join(WEB_DIR, n)):
                        lst.append(n)
            a = entry.get("active") or ""
            if isinstance(a, str) and a in lst:
                active = a
        if not active and lst:
            active = lst[0]
        out[key] = {"list": lst, "active": active}
    if not out["home"]["list"]:
        legacy = []
        rlist = conf.get("wallpaper_list")
        if isinstance(rlist, list):
            for n in rlist:
                if isinstance(n, str) and n and n not in legacy and os.path.isfile(os.path.join(WEB_DIR, n)):
                    legacy.append(n)
        cur = conf.get("wallpaper") or ""
        if isinstance(cur, str) and cur and cur not in legacy and os.path.isfile(os.path.join(WEB_DIR, cur)):
            legacy.append(cur)
        if legacy:
            active = cur if cur in legacy else legacy[0]
            out["home"] = {"list": legacy, "active": active}
    conf["wallpaper_slots"] = out
    home = out["home"]
    conf["wallpaper"] = home.get("active") or ""
    conf["wallpaper_list"] = list(home.get("list") or [])
    return out


def _wallpaper_slot_for_context(context):
    try:
        name = type(context).__name__
    except Exception:
        name = ""
    if name == "Overview":
        return "overview"
    if name in ("Reviewer", "ReviewerBottomBar"):
        return "review"
    return "home"


def _slideshow_photo_list(conf):
    out = []
    try:
        raw = conf.get("wallpaper_slideshow_photos")
        if isinstance(raw, list):
            for n in raw:
                if isinstance(n, str) and n and n not in out and os.path.isfile(os.path.join(WEB_DIR, n)):
                    out.append(n)
    except Exception:
        pass
    return out


def _wallpaper_active_for_slot(conf, slot="home"):
    try:
        if conf.get("wallpaper_slideshow", False):
            photos = _slideshow_photo_list(conf)
            if photos:
                act = conf.get("wallpaper_slideshow_active") or ""
                if act in photos:
                    return act
                return photos[0]
        slots = _normalize_wallpaper_slots(conf)
        entry = slots.get(slot) or {}
        name = entry.get("active") or ""
        if name and os.path.isfile(os.path.join(WEB_DIR, name)):
            return name
        if slot != "home":
            home = (slots.get("home") or {}).get("active") or ""
            if home and os.path.isfile(os.path.join(WEB_DIR, home)):
                return home
    except Exception:
        pass
    return ""


def wallpaper_url(conf, slot="home"):
    if not conf.get("wallpaper_enabled", True):
        return ""
    name = _wallpaper_active_for_slot(conf, slot)
    if not name:
        return ""
    path = os.path.join(WEB_DIR, name)
    if not os.path.isfile(path):
        return ""
    blur = int(conf.get("blur", 0) or 0)
    use_name = name
    if blur > 0:
        bn = _ensure_wallpaper_blur(name, blur)
        if bn:
            use_name = bn
    upath = os.path.join(WEB_DIR, use_name)
    try:
        v = int(os.path.getmtime(upath))
    except Exception:
        v = 1
    return f"/_addons/{PKG}/web/{use_name}?v={v}"


def _wallpaper_rotation_list(conf, slot="home"):
    try:
        slots = _normalize_wallpaper_slots(conf)
        return list((slots.get(slot) or {}).get("list") or [])
    except Exception:
        return []


_wallpaper_timer = None


def _push_wallpaper_map(conf=None):
    try:
        if conf is None:
            conf = get_conf()
        mapping = {}
        for slot in _WALLPAPER_SLOTS:
            mapping[slot] = wallpaper_url(conf, slot)
        js = "(function(){try{if(window.__mlSetWallpaperMap)window.__mlSetWallpaperMap(%s);}catch(e){}})();" % json.dumps(mapping)
        seen = set()
        for w in QApplication.allWidgets():
            try:
                if not hasattr(w, "eval") or not hasattr(w, "url"):
                    continue
                if id(w) in seen:
                    continue
                seen.add(id(w))
                w.eval(js)
            except Exception:
                pass
        for attr in ("web", "bottomWeb", "toolbarWeb"):
            ww = getattr(mw, attr, None)
            if ww is not None:
                try:
                    ww.eval(js)
                except Exception:
                    pass
    except Exception:
        pass


def _wallpaper_slideshow_next():
    try:
        conf = get_conf()
        if not conf.get("wallpaper_enabled", True) or not conf.get("wallpaper_slideshow", False):
            return
        photos = _slideshow_photo_list(conf)
        if len(photos) < 2:
            return
        cur = conf.get("wallpaper_slideshow_active") or ""
        try:
            idx = photos.index(cur)
        except ValueError:
            idx = -1
        nxt = photos[(idx + 1) % len(photos)]
        if nxt == cur:
            return
        conf["wallpaper_slideshow_photos"] = photos
        conf["wallpaper_slideshow_active"] = nxt
        save_conf(conf)
        _push_wallpaper_map(conf)
    except Exception:
        log_error("wallpaper slideshow")


def _ensure_wallpaper_slideshow():
    global _wallpaper_timer
    try:
        conf = get_conf()
        photos = _slideshow_photo_list(conf)
        active = bool(
            conf.get("wallpaper_enabled", True)
            and conf.get("wallpaper_slideshow", False)
            and len(photos) >= 2
        )
        if not active:
            if _wallpaper_timer is not None:
                try:
                    _wallpaper_timer.stop()
                except Exception:
                    pass
            return
        try:
            interval = int(conf.get("wallpaper_interval", 60) or 60)
        except Exception:
            interval = 60
        interval = max(1, min(86400, interval))
        if _wallpaper_timer is None:
            t = QTimer(mw)
            t.timeout.connect(_wallpaper_slideshow_next)
            _wallpaper_timer = t
            mw._ml_wallpaper_timer = t
        ms = interval * 1000
        if getattr(mw, "_ml_wallpaper_interval_ms", None) != ms:
            mw._ml_wallpaper_interval_ms = ms
            _wallpaper_timer.setInterval(ms)
        if not _wallpaper_timer.isActive():
            _wallpaper_timer.start()
    except Exception:
        pass


# ============================================================
# iOS / AnkiMobile-style theme
# ============================================================

IOS_VARS = """
:root {
  --ios-blue: #007aff;
  --ios-green: #34c759;
  --ios-red: #ff3b30;
  --ios-orange: #ff9500;
  --ios-bg: #f2f2f7;
  --ios-bar: #f9f9f9;
  --ios-card: #ffffff;
  --ios-card2: #ececf2;
  --ios-text: #000000;
  --ios-muted: rgba(60, 60, 67, .60);
  --ios-faint: rgba(60, 60, 67, .30);
  --ios-sep: rgba(60, 60, 67, .29);
  --ios-fill: rgba(120, 120, 128, .16);
  --ios-shadow: 0 1px 3px rgba(0, 0, 0, .06);
  --ios-font: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display",
    "Helvetica Neue", "Segoe UI", system-ui, sans-serif;
}
html.ml-dark {
  --ios-blue: #0a84ff;
  --ios-green: #30d158;
  --ios-red: #ff453a;
  --ios-orange: #ff9f0a;
  --ios-bg: #000000;
  --ios-bar: #1c1c1e;
  --ios-card: #1c1c1e;
  --ios-card2: #2c2c2e;
  --ios-text: #ffffff;
  --ios-muted: rgba(235, 235, 245, .60);
  --ios-faint: rgba(235, 235, 245, .30);
  --ios-sep: rgba(84, 84, 88, .65);
  --ios-fill: rgba(120, 120, 128, .24);
  --ios-shadow: none;
}
"""

NO_DRAG_CSS = """
html, body {
  overflow-x: clip !important;
  max-width: 100vw !important;
  -webkit-user-select: none !important;
  user-select: none !important;
  -webkit-touch-callout: none !important;
  -webkit-user-drag: none !important;
  overscroll-behavior: none !important;
  touch-action: pan-y !important;
  overflow-anchor: none !important;
  -webkit-tap-highlight-color: transparent !important;
}
body { overscroll-behavior-y: contain !important; }
html.ml-bg-paused *,
html.ml-bg-paused *::before,
html.ml-bg-paused *::after {
  animation-play-state: paused !important;
  transition: none !important;
}
@keyframes mlFadeIn {
  from { opacity: 0; }
  to { opacity: 1; }
}
@keyframes mlDeckIn {
  from { opacity: 0; transform: translateY(6px); }
  to { opacity: 1; transform: translateY(0); }
}
@keyframes mlCardIn {
  from { opacity: 0; transform: scale(.985); }
  to { opacity: 1; transform: scale(1); }
}
img, a, table, tr, td, div, span {
  -webkit-user-drag: none !important;
  user-drag: none !important;
}
html, body, html body *, html body *::before, html body *::after {
  -webkit-user-select: none !important;
  user-select: none !important;
  -webkit-touch-callout: none !important;
  -webkit-user-drag: none !important;
}
input, textarea, [contenteditable="true"] {
  -webkit-user-select: text !important;
  user-select: text !important;
}
/* Anki 26 Svelte editor memakai shadow DOM (.rich-text-editable -> anki-editable).
   Selector [contenteditable=true] di light DOM tidak menembus shadow root,
   jadi host-nya harus diizinkan memilih teks (diwariskan ke dalam shadow). */
html body .rich-text-editable, html body .rich-text-editable * {
  -webkit-user-select: text !important;
  user-select: text !important;
}
::-webkit-scrollbar { width: 0 !important; height: 0 !important; display: none !important; }

#ml-sheet-overlay {
  position: fixed !important;
  inset: 0 !important;
  z-index: 99999 !important;
  background: rgba(0, 0, 0, .48) !important;
  display: flex !important;
  align-items: flex-end !important;
  justify-content: center !important;
  padding: 0 8px calc(10px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) 8px !important;
  box-sizing: border-box !important;
  animation: mlFadeIn .15s ease-out both !important;
}
#ml-sheet {
  width: 100% !important;
  max-width: 520px !important;
  border-radius: 18px !important;
  padding: 6px !important;
  background: var(--ios-card) !important;
  border: 1px solid var(--ios-sep) !important;
  box-shadow: 0 18px 50px rgba(0, 0, 0, .5) !important;
  overflow: hidden !important;
  box-sizing: border-box !important;
  animation: mlDeckIn .18s ease-out both !important;
}
#ml-sheet .ml-sheet-title {
  padding: 10px 12px 6px !important;
  text-align: center !important;
  font-family: var(--ios-font) !important;
  font-size: 13px !important;
  font-weight: 600 !important;
  color: var(--ios-muted) !important;
  white-space: nowrap !important;
  overflow: hidden !important;
  text-overflow: ellipsis !important;
}
#ml-sheet .ml-sheet-btn {
  display: block !important;
  width: 100% !important;
  padding: 13px 12px !important;
  margin: 2px 0 !important;
  border: none !important;
  border-radius: 10px !important;
  background: transparent !important;
  color: var(--ios-blue) !important;
  font-family: var(--ios-font) !important;
  font-size: 17px !important;
  font-weight: 500 !important;
  text-align: center !important;
  cursor: pointer !important;
  box-sizing: border-box !important;
  transition: background-color .08s ease, color .08s ease !important;
  touch-action: none !important;
  -webkit-tap-highlight-color: transparent !important;
}
#ml-sheet .ml-sheet-btn.ml-hot {
  background: var(--ios-blue) !important;
  color: #ffffff !important;
}
#ml-sheet .ml-sheet-btn.ml-danger { color: var(--ios-red) !important; }
#ml-sheet .ml-sheet-btn.ml-hot.ml-danger {
  background: var(--ios-red) !important;
  color: #ffffff !important;
}
#ml-sheet .ml-sheet-cancel {
  margin-top: 4px !important;
  border-radius: 10px !important;
  border: none !important;
  background: var(--ios-card) !important;
  font-weight: 700 !important;
}
@media (max-height: 620px) {
  #ml-sheet .ml-sheet-btn {
    padding: 9px 10px !important;
    margin: 1px 0 !important;
    font-size: 15px !important;
  }
  #ml-sheet .ml-sheet-title { padding: 6px 10px 3px !important; font-size: 12px !important; }
  #ml-sheet .ml-sheet-cancel { margin-top: 2px !important; }
}
@media (max-height: 470px) {
  #ml-sheet .ml-sheet-btn {
    padding: 6px 8px !important;
    margin: 0 !important;
    font-size: 14px !important;
  }
  #ml-sheet .ml-sheet-title { padding: 4px 8px 2px !important; font-size: 11px !important; }
  #ml-sheet .ml-sheet-cancel { margin-top: 1px !important; }
  #ml-sheet-overlay { padding-bottom: calc(6px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) !important; }
}
#ml-floating-bar {
  position: fixed !important;
  left: 0 !important;
  right: 0 !important;
  bottom: calc(12px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) !important;
  z-index: 99990 !important;
  display: flex !important;
  align-items: center !important;
  justify-content: space-between !important;
  gap: 12px !important;
  padding: 0 calc(24px + var(--ml-safe-right, 0px)) 0 calc(24px + var(--ml-safe-left, 0px)) !important;
  margin: 0 !important;
  box-sizing: border-box !important;
  pointer-events: none !important;
  font-family: var(--ios-font) !important;
  background: transparent !important;
  animation: mlDeckIn .2s ease-out both !important;
}
#ml-floating-bar button.ml-float-pill {
  pointer-events: auto !important;
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  gap: 7px !important;
  min-height: 46px !important;
  padding: 0 18px !important;
  margin: 0 !important;
  border-radius: 999px !important;
  border: 0.5px solid rgba(255, 255, 255, .16) !important;
  background: rgba(44, 44, 46, .80) !important;
  color: #ffffff !important;
  font-family: var(--ios-font) !important;
  font-size: 15px !important;
  font-weight: 600 !important;
  line-height: 1 !important;
  white-space: nowrap !important;
  box-shadow: 0 6px 20px rgba(0, 0, 0, .30) !important;
  -webkit-appearance: none !important;
  appearance: none !important;
  box-sizing: border-box !important;
  cursor: pointer !important;
}
html:not(.ml-dark) #ml-floating-bar button.ml-float-pill {
  background: rgba(255, 255, 255, .84) !important;
  color: #1c1c1e !important;
  border-color: rgba(0, 0, 0, .08) !important;
  box-shadow: 0 6px 20px rgba(0, 0, 0, .16) !important;
}
#ml-floating-bar button.ml-float-pill:active { opacity: .72 !important; }
#ml-floating-bar .ml-float-plus { font-size: 17px !important; line-height: 1 !important; font-weight: 500 !important; }
#ml-floating-bar img.ml-float-philia-logo {
  display: block !important;
  width: 22px !important;
  height: 22px !important;
  min-width: 22px !important;
  max-width: 22px !important;
  min-height: 22px !important;
  max-height: 22px !important;
  border-radius: 50% !important;
  object-fit: cover !important;
  flex: 0 0 auto !important;
  border: 1.5px solid rgba(255, 255, 255, .32) !important;
  background: #2f80f7 !important;
  box-shadow: none !important;
  box-sizing: border-box !important;
}
html:not(.ml-dark) #ml-floating-bar img.ml-float-philia-logo { border-color: rgba(0, 0, 0, .14) !important; }
@media (max-width: 370px) {
  #ml-floating-bar {
    gap: 8px !important;
    padding: 0 calc(12px + var(--ml-safe-right, 0px)) 0 calc(12px + var(--ml-safe-left, 0px)) !important;
    bottom: calc(10px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) !important;
  }
  #ml-floating-bar button.ml-float-pill {
    min-height: 42px !important;
    padding: 0 13px !important;
    gap: 5px !important;
    font-size: 14px !important;
  }
  #ml-floating-bar button.ml-float-pill svg { width: 17px !important; height: 17px !important; }
  #ml-floating-bar .ml-float-plus { font-size: 15px !important; }
}
"""


def wallpaper_layer_css(conf, wu, viewport=False):
    if not wu:
        return ""
    try:
        dim = max(0, min(90, int(conf.get("dim", 35)))) / 100.0
    except Exception:
        dim = 0.35
    try:
        blur = max(0, min(30, int(conf.get("blur", 0))))
    except Exception:
        blur = 0
    if "wallpaper_blur" in (wu or ""):
        blur = 0
    try:
        photo_op = max(20, min(100, int(conf.get("opacity", 100)))) / 100.0
    except Exception:
        photo_op = 1.0
    if viewport:
        # Di deck browser topbar (dan bottom bar klasik) menutup bagian atas/bawah,
        # jadi wallpaper cukup seukuran viewport webview supaya tidak ter-zoom.
        if blur > 0:
            pad = 30
            box_css = (
                f"top: -{pad}px !important; left: -{pad}px !important; "
                f"right: auto !important; bottom: auto !important; "
                f"width: calc(100vw + {pad * 2}px) !important; "
                f"height: calc(100vh + {pad * 2}px) !important;"
            )
            transform = "scale(1.05) translateZ(0)"
            filt = f"blur({blur}px)"
        else:
            box_css = (
                "top: 0 !important; left: 0 !important; "
                "right: auto !important; bottom: auto !important; "
                "width: 100vw !important; height: 100vh !important;"
            )
            transform = "none"
            filt = "none"
    elif blur > 0:
        pad = 30
        box_css = (
            f"top: calc(-{pad}px - var(--ml-top-h, 0px)) !important; left: -{pad}px !important; "
            f"right: auto !important; bottom: auto !important; "
            f"width: calc(100vw + {pad * 2}px) !important; "
            f"height: calc(var(--ml-full-h, 100vh) + {pad * 2}px) !important;"
        )
        transform = "scale(1.05) translateZ(0)"
        filt = f"blur({blur}px)"
    else:
        box_css = (
            "top: calc(0px - var(--ml-top-h, 0px)) !important; left: 0 !important; "
            "right: auto !important; bottom: auto !important; "
            "width: 100vw !important; height: var(--ml-full-h, 100vh) !important;"
        )
        transform = "none"
        filt = "none"
    return f"""
html::before {{
  content: "";
  position: fixed !important;
  {box_css}
  z-index: -2 !important;
  background-image: url("{wu}") !important;
  background-size: cover !important;
  background-position: center center !important;
  background-repeat: no-repeat !important;
  filter: {filt} !important;
  transform: {transform} !important;
  opacity: {photo_op};
  pointer-events: none !important;
}}
html::after {{
  content: "";
  position: fixed !important;
  top: 0 !important;
  left: 0 !important;
  right: 0 !important;
  bottom: 0 !important;
  z-index: -1 !important;
  background: rgba(0, 0, 0, {dim});
  pointer-events: none !important;
}}
"""

def _reviewer_wallpaper_css(conf, bottom=False, preblurred=False):
    try:
        blur = 0 if preblurred else max(0, min(30, int(conf.get("blur", 0))))
    except Exception:
        blur = 0
    if blur > 0:
        pad = 30
        main_pos = (
            f"top:-{pad}px !important; left:-{pad}px !important; right:auto !important; bottom:auto !important; "
            f"width:calc(100vw + {pad * 2}px) !important; height:calc(var(--ml-full-h, 100vh) + {pad * 2}px) !important;"
        )
        bottom_pos = (
            f"top:calc(-{pad}px - var(--ml-main-h, 100vh)) !important; left:-{pad}px !important; right:auto !important; bottom:auto !important; "
            f"width:calc(100vw + {pad * 2}px) !important; height:calc(var(--ml-full-h, 100vh) + {pad * 2}px) !important;"
        )
    else:
        main_pos = (
            "top:0 !important; left:0 !important; right:auto !important; bottom:auto !important; "
            "width:100vw !important; height:var(--ml-full-h, 100vh) !important;"
        )
        bottom_pos = (
            "top:calc(0px - var(--ml-main-h, 100vh)) !important; left:0 !important; right:auto !important; bottom:auto !important; "
            "width:100vw !important; height:var(--ml-full-h, 100vh) !important;"
        )
    if bottom:
        return f"""
html, body {{ background: transparent !important; background-image: none !important; }}
html {{ background-color: #000 !important; }}
html::before {{ {bottom_pos} background-size: cover !important; background-position: center center !important; }}
#outer {{ background: transparent !important; border-top: none !important; }}
#ansbut {{ box-shadow: 0 6px 18px rgba(10, 132, 255, .42), 0 1px 3px rgba(0, 0, 0, .28) !important; }}
#middle button {{ box-shadow: 0 5px 16px rgba(0, 0, 0, .26) !important; }}
#middle button[data-ease="1"] {{ box-shadow: 0 6px 18px rgba(201, 52, 43, .42), 0 1px 2px rgba(0, 0, 0, .25) !important; }}
#middle button[data-ease="3"] {{ box-shadow: 0 6px 18px rgba(26, 158, 0, .38), 0 1px 2px rgba(0, 0, 0, .25) !important; }}
.ml-counts {{
  display: table !important;
  margin: 0 auto 5px auto !important;
  padding: 3px 12px !important;
  border-radius: 999px !important;
  background: rgba(20, 20, 22, .58) !important;
  border: 0.5px solid rgba(255, 255, 255, .22) !important;
  box-shadow: 0 4px 12px rgba(0, 0, 0, .28) !important;
  color: #ffffff !important;
  text-shadow: none !important;
}}
.ml-counts .stattxt {{ color: rgba(255, 255, 255, .82) !important; text-shadow: none !important; }}
.ml-counts .new-count {{ color: #5ab0ff !important; }}
.ml-counts .learn-count {{ color: #ff6961 !important; }}
.ml-counts .review-count {{ color: #4cd964 !important; }}
html:not(.ml-dark) .ml-counts {{
  background: rgba(255, 255, 255, .86) !important;
  border-color: rgba(0, 0, 0, .08) !important;
  color: #000000 !important;
}}
html:not(.ml-dark) .ml-counts .stattxt {{ color: rgba(60, 60, 67, .72) !important; }}
html:not(.ml-dark) .ml-counts .new-count {{ color: #007aff !important; }}
html:not(.ml-dark) .ml-counts .learn-count {{ color: #ff3b30 !important; }}
html:not(.ml-dark) .ml-counts .review-count {{ color: #34c759 !important; }}
td.stat button {{ text-shadow: 0 1px 4px rgba(0, 0, 0, .85) !important; }}
"""
    return f"""
html {{ background-color: #000 !important; }}
html body {{ background-color: transparent !important; background-image: none !important; }}
html::before {{ {main_pos} background-size: cover !important; background-position: center center !important; }}
"""


def _overview_wallpaper_readability_css():
    return """
html body > center > h3 {
  display: block !important;
  width: 100% !important;
  background: rgba(255, 255, 255, .84) !important;
  color: #000000 !important;
  padding: 10px 14px !important;
  border-radius: 16px !important;
  border: 1px solid rgba(0, 0, 0, .08) !important;
  box-shadow: 0 4px 18px rgba(0, 0, 0, .14) !important;
  text-shadow: none !important;
  margin: 0 !important;
  box-sizing: border-box !important;
}
html.ml-dark body > center > h3 {
  background: rgba(28, 28, 30, .78) !important;
  color: #ffffff !important;
  border-color: rgba(255, 255, 255, .12) !important;
}
html body > center > .description,
html body > center > .descfont.description {
  display: block !important;
  width: 100% !important;
  background: rgba(255, 255, 255, .86) !important;
  color: #1c1c1e !important;
  padding: 12px 14px !important;
  border-radius: 16px !important;
  border: 1px solid rgba(0, 0, 0, .08) !important;
  box-shadow: 0 4px 18px rgba(0, 0, 0, .14) !important;
  font-size: 14px !important;
  line-height: 1.5 !important;
  margin: 0 !important;
  opacity: 1 !important;
  text-shadow: none !important;
  max-width: 100% !important;
  box-sizing: border-box !important;
  overflow-wrap: anywhere;
}
html.ml-dark body > center > .description,
html.ml-dark body > center > .descfont.description {
  background: rgba(28, 28, 30, .78) !important;
  color: #f5f5f7 !important;
  border-color: rgba(255, 255, 255, .12) !important;
}
html body > center > .description *,
html body > center > .descfont.description * {
  color: inherit !important;
  opacity: 1 !important;
}
html body > center > .description a,
html body > center > .descfont.description a {
  color: var(--ios-blue) !important;
}
"""


# ---------- Reviewer (study card area) ----------
REVIEWER_CSS = """
html { background: var(--ios-bg) !important; }
html body {
  margin: 0 !important;
  padding: 10px 12px 16px !important;
  min-height: 100vh;
  box-sizing: border-box;
  font-family: var(--ios-font);
  background-color: var(--ios-bg);
}
/* Template Senren memakai `.card { display: unset }`; karena <body> juga
   ber-class card, body jadi inline dan background-nya hanya tergambar
   sebagai garis vertikal tipis di tengah. Paksa body tetap block. */
html body.card {
  display: block !important;
  background: transparent !important;
  background-image: none !important;
}
#ml-review-topbar-wrap {
  position: sticky !important;
  top: 10px !important;
  z-index: 9998 !important;
  width: 100% !important;
  max-width: 780px !important;
  margin: 0 auto 8px auto !important;
  padding: 8px 0 6px 0 !important;
  background: transparent !important;
  transition: none !important;
  box-sizing: border-box !important;
}
#ml-review-topbar-wrap.ml-stuck {
  background: var(--ios-bg) !important;
  box-shadow: 0 -12px 0 0 var(--ios-bg), 0 4px 14px rgba(0, 0, 0, .22) !important;
}
#ml-review-topbar {
  position: static !important;
  margin: 0 auto !important;
  flex: none !important;
}
#qa {
  max-width: 780px;
  margin: 0 auto;
  padding: 0 !important;
  background: transparent !important;
  border: none !important;
  border-radius: 0 !important;
  box-shadow: none !important;
  -webkit-backdrop-filter: none !important;
  backdrop-filter: none !important;
  overflow-x: hidden;
}
/* Kartu Grammar CEFR saja: judul panjang dibungkus, definisi tidak dipotong. Deck lain (Kaishi dll) jangan disentuh. */
html body #senren-metadata[data-deck^="Grammar CEFR"] ~ .front .background-box,
html body #senren-metadata-back[data-deck^="Grammar CEFR"] ~ .back .background-box,
html body #senren-back-deck[data-deck^="Grammar CEFR"] ~ .back .background-box {
  display: block !important;
  white-space: normal !important;
  overflow: visible !important;
  max-width: 100% !important;
  min-width: 0 !important;
  width: auto !important;
  box-sizing: border-box !important;
  text-align: center !important;
}
html body #senren-metadata[data-deck^="Grammar CEFR"] ~ .front .background-box > #word,
html body #senren-metadata-back[data-deck^="Grammar CEFR"] ~ .back .background-box > #word,
html body #senren-back-deck[data-deck^="Grammar CEFR"] ~ .back .background-box > #word {
  display: block !important;
  width: 100% !important;
  max-width: 100% !important;
  min-width: 0 !important;
  flex: 1 1 auto !important;
  white-space: normal !important;
  overflow-wrap: anywhere !important;
  word-break: break-word !important;
  line-height: 1.25 !important;
  box-sizing: border-box !important;
}
html body #qa:has(li[data-dictionary="Grammar CEFR"]) .definition-box,
html body #qa:has(li[data-dictionary="Grammar CEFR"]) .glossary-box,
html body #qa:has(li[data-dictionary="Grammar CEFR"]) .definition-box.is-collapsed,
html body #qa:has(li[data-dictionary="Grammar CEFR"]) .glossary-box.is-collapsed,
html body #senren-metadata-back[data-deck^="Grammar CEFR"] ~ .back .definition-box,
html body #senren-metadata-back[data-deck^="Grammar CEFR"] ~ .back .glossary-box,
html body #senren-back-deck[data-deck^="Grammar CEFR"] ~ .back .definition-box,
html body #senren-back-deck[data-deck^="Grammar CEFR"] ~ .back .glossary-box {
  max-height: none !important;
  overflow: visible !important;
}
html body #qa:has(li[data-dictionary="Grammar CEFR"]) .definition-box .yomitan-glossary,
html body #qa:has(li[data-dictionary="Grammar CEFR"]) .glossary-box .yomitan-glossary,
html body #senren-metadata-back[data-deck^="Grammar CEFR"] ~ .back .definition-box .yomitan-glossary,
html body #senren-metadata-back[data-deck^="Grammar CEFR"] ~ .back .glossary-box .yomitan-glossary {
  display: block !important;
  max-height: none !important;
  overflow: visible !important;
}
@media (max-width: 600px) {
  html body { padding: 8px 10px 12px !important; }
  #ml-review-topbar-wrap { top: 8px !important; }
}
"""

# ---------- Reviewer bottom bar ----------
REVIEWER_BOTTOM_CSS = """
html, body {
  background: var(--ios-bar) !important;
  margin: 0 !important;
  padding: 0 !important;
  font-family: var(--ios-font) !important;
  overflow: hidden !important;
  touch-action: none !important;
  overscroll-behavior: none !important;
  -webkit-overflow-scrolling: auto !important;
}
html body { background-image: none !important; }
#outer {
  border-top: 0.5px solid var(--ios-sep) !important;
  display: block !important;
  height: calc(92px + var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px))) !important;
  padding: 6px calc(12px + var(--kioku-safe-right, 0px)) calc(12px + var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px))) calc(12px + var(--kioku-safe-left, 0px)) !important;
  box-sizing: border-box !important;
  width: 100% !important;
  max-width: 100% !important;
  background: var(--ios-bar) !important;
  overflow: visible !important;
}
#innertable, #innertable > tbody {
  display: flex !important;
  flex-wrap: wrap;
  width: 100% !important;
  max-width: 100% !important;
  table-layout: fixed;
}
#innertable > tbody > tr {
  display: flex !important;
  flex-wrap: wrap;
  width: 100% !important;
  max-width: 100% !important;
  align-items: center;
}
#middle {
  order: 1;
  flex: 0 0 100% !important;
  width: 100% !important;
  max-width: 100% !important;
  padding: 0 !important;
  box-sizing: border-box !important;
}
#middle > center { display: block; width: 100%; max-width: 100%; }
#middle table, #middle tbody {
  display: flex !important;
  width: 100% !important;
  max-width: 100% !important;
  gap: 8px;
  box-sizing: border-box !important;
}
#middle tr {
  display: flex !important;
  width: 100% !important;
  max-width: 100% !important;
  gap: 8px;
  box-sizing: border-box !important;
}
#middle td {
  display: block !important;
  flex: 1 1 0;
  padding: 0 !important;
  min-width: 0;
  box-sizing: border-box !important;
}
#middle button {
  width: 100% !important;
  max-width: 100% !important;
  min-width: 0 !important;
  margin: 0 !important;
  border: none !important;
  border-radius: 10px !important;
  color: #fff !important;
  font-family: var(--ios-font) !important;
  font-weight: 500 !important;
  font-size: 17px !important;
  line-height: 1.15 !important;
  white-space: normal !important;
  box-shadow: 0 4px 14px rgba(0, 0, 0, .18) !important;
  -webkit-appearance: none !important;
  box-sizing: border-box !important;
}
#middle button[data-ease] {
  height: 52px !important;
  padding: 4px 6px !important;
  display: flex !important;
  flex-direction: column-reverse !important;
  align-items: center !important;
  justify-content: center !important;
  gap: 1px;
}
#middle button[data-ease="2"], #middle button[data-ease="4"] { display: none !important; }
#middle td.ml-hide-ease,
#middle td:has(button[data-ease="2"]),
#middle td:has(button[data-ease="4"]) { display: none !important; }
#middle button[data-ease="1"] { background: #c9342b !important; box-shadow: 0 5px 16px rgba(201, 52, 43, .30) !important; }
#middle button[data-ease="3"] { background: #1a9e00 !important; box-shadow: 0 5px 16px rgba(26, 158, 0, .28) !important; }
#middle button#defease { box-shadow: none !important; }
#middle .nobold {
  position: static !important;
  display: block !important;
  transform: none !important;
  top: auto !important;
  left: auto !important;
  margin: 0 !important;
  font-size: 12px !important;
  font-weight: 400 !important;
  opacity: .95;
  white-space: nowrap;
}
#ansbut {
  height: 44px !important;
  padding: 10px 14px !important;
  border-radius: 12px !important;
  background: var(--ios-blue) !important;
  color: #fff !important;
  font-size: 17px !important;
  font-weight: 600 !important;
  box-shadow: 0 5px 16px rgba(10, 132, 255, .30) !important;
}
#ansbut .stattxt { display: none !important; }
.ml-counts {
  display: block;
  text-align: center;
  font-family: var(--ios-font) !important;
  font-size: 15px !important;
  font-weight: 500 !important;
  line-height: 16px !important;
  margin: 0 0 5px 0 !important;
  padding: 0 !important;
  color: var(--ios-text) !important;
}
.ml-counts .stattxt {
  position: static !important;
  transform: none !important;
  display: inline !important;
  margin: 0 !important;
  padding: 0 !important;
  font-size: 15px !important;
  line-height: 16px !important;
  color: var(--ios-muted) !important;
}
.ml-counts .new-count { color: var(--ios-blue) !important; }
.ml-counts .learn-count { color: var(--ios-red) !important; }
.ml-counts .review-count { color: var(--ios-green) !important; }
.ml-counts u { text-decoration: underline !important; }
td.stat {
  order: 2;
  flex: 1 1 0 !important;
  padding: 4px 0 0 0 !important;
  margin: 0 !important;
  box-sizing: border-box !important;
}
td.stat:last-child { order: 3; }
td.stat:first-child { padding-right: 4px !important; }
td.stat:last-child { padding-left: 4px !important; }
td.stat button {
  width: 100% !important;
  min-width: 0 !important;
  margin: 0 !important;
  padding: 6px 6px !important;
  background: transparent !important;
  border: none !important;
  color: var(--ios-blue) !important;
  font-family: var(--ios-font) !important;
  font-size: 14px !important;
  font-weight: 400 !important;
  white-space: nowrap;
  box-shadow: none !important;
  box-sizing: border-box !important;
}
.stattxt {
  position: static !important;
  transform: none !important;
  display: inline-block !important;
  margin-left: 4px;
  color: var(--ios-muted) !important;
  font-size: 12px !important;
}
"""

# ---------- Memory Forest compatibility ----------
MF_COMPAT_CSS = """
/* ===== Kompatibilitas Memory Forest (add-on 1255432496) ===== */
html, html body {
  --canvas: var(--ios-bg) !important;
  --canvas-elevated: var(--ios-card) !important;
  --canvas-inset: var(--ios-card) !important;
  --canvas-code: var(--ios-card) !important;
  --canvas-overlay: var(--ios-card) !important;
  --fg: var(--ios-text) !important;
  --fg-subtle: var(--ios-muted) !important;
  --fg-faint: var(--ios-faint) !important;
  --fg-link: var(--ios-blue) !important;
  --border: var(--ios-sep) !important;
  --border-subtle: var(--ios-sep) !important;
  --border-strong: var(--ios-sep) !important;
  --border-focus: var(--ios-blue) !important;
  --accent-card: var(--ios-blue) !important;
  --accent-note: var(--ios-blue) !important;
  --state-new: var(--ios-blue) !important;
  --state-learn: var(--ios-red) !important;
  --state-review: var(--ios-green) !important;
  --button-bg: var(--ios-fill) !important;
  --fill: var(--ios-fill) !important;
}
html.ml-light {
  --af-tip-bg: rgba(18, 22, 20, .72);
  --af-tip-panel: rgb(18, 22, 20);
  --af-tip-fg: #eef2ec;
  --af-tip-soft: #c9d8c4;
  --af-tip-accent: #9fe3b4;
  --af-tip-line: rgba(238, 242, 236, .3);
  --af-tip-faint: rgba(238, 242, 236, .45);
  --af-tip-hover: rgba(238, 242, 236, .08);
  --af-tip-chosen: rgba(238, 242, 236, .18);
}
html.ml-dark {
  --af-tip-bg: rgba(239, 228, 207, .86);
  --af-tip-panel: rgb(239, 228, 207);
  --af-tip-fg: #3b3226;
  --af-tip-soft: #5c4f3e;
  --af-tip-accent: #2f7a45;
  --af-tip-line: rgba(59, 50, 38, .35);
  --af-tip-faint: rgba(59, 50, 38, .5);
  --af-tip-hover: rgba(59, 50, 38, .1);
  --af-tip-chosen: rgba(59, 50, 38, .18);
}
html body > center {
  display: flex !important;
  flex-direction: column !important;
  flex-wrap: nowrap !important;
  align-items: stretch !important;
  justify-content: flex-start !important;
  width: 100% !important;
  max-width: 100% !important;
  margin: 0 !important;
  padding: 0 !important;
  text-align: left !important;
  -webkit-text-align: left !important;
}
html body > center > br { display: none !important; }
html body > center > .ml-deck-list {
  order: 1 !important;
  flex: 0 0 auto !important;
  width: 100% !important;
  max-width: 720px !important;
  margin-left: auto !important;
  margin-right: auto !important;
}
html body > center > .af-panel {
  order: 2 !important;
  display: flex !important;
  flex-direction: column !important;
  align-items: stretch !important;
  flex: 0 0 auto !important;
  position: static !important;
  width: 100% !important;
  max-width: 720px !important;
  margin: 12px auto 0 auto !important;
  padding: 14px 12px 12px 12px !important;
  box-sizing: border-box !important;
  background: var(--ios-card) !important;
  border: 1px solid var(--ios-sep) !important;
  border-radius: 16px !important;
  box-shadow: var(--ios-shadow) !important;
  overflow: hidden !important;
  text-align: left !important;
  -webkit-text-align: left !important;
  direction: ltr;
}
html.ml-dark body > center > .af-panel { background: #1c1c1e !important; }
html body > center > .af-panel.af-carded::before,
html body > center > .af-panel.af-carded::after,
html body > center > .af-panel.af-apart > .af-forest::before,
html body > center > .af-panel.af-apart > .af-cal::before {
  display: none !important;
}
html body > center > .af-panel.af-carded {
  background: var(--ios-card) !important;
  border: 1px solid var(--ios-sep) !important;
  box-shadow: var(--ios-shadow) !important;
  padding: 14px 12px 12px 12px !important;
}
html.ml-dark body > center > .af-panel.af-carded { background: #1c1c1e !important; }
html body > center > #studiedToday { order: 3 !important; }
html body .af-panel .af-forest,
html body .af-panel .af-cal,
html body .af-panel .af-slot-left,
html body .af-panel .af-slot-right,
html body .af-panel .af-slot-below,
html body .af-panel .af-slot-above,
html body .af-panel .af-slot-behind {
  display: flex !important;
  flex-direction: column !important;
  align-items: stretch !important;
  order: initial !important;
  position: static !important;
  inset: auto !important;
  z-index: auto !important;
  overflow: visible !important;
  flex: 0 0 auto !important;
  width: 100% !important;
  max-width: 100% !important;
  min-width: 0 !important;
  height: auto !important;
  margin: 0 !important;
  padding: 0 !important;
  box-sizing: border-box !important;
}
html body .af-panel .af-forest + .af-cal,
html body .af-panel .af-cal + .af-forest { margin-top: 38px !important; }
html body .af-panel .af-forest .af-scene {
  position: relative !important;
  inset: auto !important;
  left: auto !important;
  right: auto !important;
  top: auto !important;
  bottom: auto !important;
  transform: none !important;
  -webkit-transform: none !important;
  width: 100% !important;
  max-width: 100% !important;
  margin: 0 !important;
  border-radius: 12px !important;
  overflow: hidden !important;
  line-height: 0 !important;
}
html body .af-panel .af-forest .af-canvas {
  display: block !important;
  width: 100% !important;
  max-width: 100% !important;
  height: auto !important;
  border-radius: 12px !important;
}
html body .af-panel .af-slot-behind::after { display: none !important; }
html body .af-panel .af-slot-behind .af-caption,
html body .af-panel .af-slot-behind .af-visit {
  position: static !important;
  transform: none !important;
  -webkit-transform: none !important;
  width: auto !important;
  max-width: 100% !important;
  margin: 8px 0 0 0 !important;
  padding: 0 !important;
  justify-content: flex-start !important;
  border-radius: 0 !important;
  background: transparent !important;
  left: auto !important;
  bottom: auto !important;
}
html body .af-panel .af-forest .af-caption,
html body .af-panel .af-visit {
  position: static !important;
  transform: none !important;
  -webkit-transform: none !important;
  display: flex !important;
  flex-wrap: wrap !important;
  justify-content: flex-start !important;
  gap: 2px 0;
  margin: 8px 0 0 0 !important;
  padding: 0 !important;
  color: var(--ios-muted) !important;
  font-family: var(--ios-font) !important;
  font-size: 13px !important;
  line-height: 1.4 !important;
  text-align: left !important;
  width: auto !important;
  max-width: 100% !important;
  left: auto !important;
  bottom: auto !important;
}
html body .af-panel .af-forest .af-caption .af-meta {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 4px;
  justify-content: flex-start !important;
}
html body .af-panel .af-info {
  border-bottom-color: var(--ios-muted) !important;
  color: var(--ios-text) !important;
}
html body .af-panel .af-cal {
  display: block !important;
  width: 100% !important;
  max-width: 100% !important;
  margin: 14px 0 0 0 !important;
}
html body .af-panel .af-cal-grid {
  width: 100% !important;
  max-width: 100% !important;
}
html body .af-panel .af-cal-foot {
  display: flex !important;
  flex-wrap: wrap !important;
  align-items: baseline !important;
  justify-content: flex-start !important;
  gap: 6px 12px !important;
  min-height: 0 !important;
  margin-top: 8px !important;
}
html body .af-panel .af-cal-foot > .af-cal-journal {
  flex: 1 1 100% !important;
  width: 100% !important;
  min-width: 0 !important;
  margin: 0 !important;
  text-align: left !important;
  color: var(--ios-muted) !important;
  font-family: var(--ios-font) !important;
  font-size: 13px !important;
  line-height: 1.45 !important;
}
html body .af-panel .af-cal-foot > .af-cal-journal .af-journal { margin: 0 !important; }
html body .af-panel .af-cal-foot > .af-cal-shade,
html body .af-panel .af-cal-foot > .af-cal-key { display: none !important; }
html body .af-panel .af-cal-acts,
html body .af-panel .af-cal-grid > .af-cal-acts { opacity: 1 !important; }
html body .af-panel .af-cal-grid > .af-cal-acts { display: inline-flex !important; }
html body .af-panel .af-cal-by button,
html body .af-panel .af-cal-chev,
html body .af-panel .af-visit-btn { font-family: var(--ios-font) !important; }
html body .af-panel .af-cal-by button {
  color: var(--ios-text) !important;
  opacity: .72;
}
html body .af-panel .af-cal-by button.af-on {
  color: var(--ios-text) !important;
  opacity: 1 !important;
}
html body .af-panel .af-cal-chev { color: var(--ios-text) !important; }
html body .af-panel .af-cal-months span,
html body .af-panel .af-cal-days span,
html body .af-panel .af-cal-note {
  color: var(--ios-muted) !important;
  font-family: var(--ios-font) !important;
}
html body .af-panel .af-cal-canvas { max-width: 100% !important; }
html body .af-panel .af-news {
  background: var(--ios-card) !important;
  color: var(--ios-text) !important;
  border: 1px solid var(--ios-sep) !important;
  border-radius: 14px !important;
  box-shadow: 0 12px 32px rgba(0, 0, 0, .32) !important;
  font-family: var(--ios-font) !important;
  text-align: left !important;
}
html body .af-panel .af-news-body { color: var(--ios-text) !important; }
html body .af-panel .af-news-acts button {
  color: var(--ios-blue) !important;
  background: transparent !important;
  border: none !important;
  font-family: var(--ios-font) !important;
  font-size: 14px !important;
  font-weight: 600 !important;
  box-shadow: none !important;
  padding: 4px 0 !important;
}
html body .af-panel .af-tip {
  font-family: var(--ios-font) !important;
  border-radius: 12px !important;
}
@media (max-width: 700px) {
  html body .af-panel .af-cal { padding-top: 0 !important; }
  html body .af-panel .af-cal-grid > .af-cal-acts { top: -22px !important; right: 0 !important; }
  html body .af-panel .af-cal-swiped .af-cal-foot > .af-cal-acts { display: none !important; }
}

"""


# ---------- Anki Leaderboard compatibility ----------
LB_COMPAT_CSS = """
/* ===== Kompatibilitas Anki Leaderboard V2 (1338651223) ===== */
html body > center > #shige-lb-container {
  order: 4 !important;
  flex: 0 0 auto !important;
  width: 100% !important;
  max-width: 720px !important;
  margin: 12px auto 0 auto !important;
  padding: 12px !important;
  box-sizing: border-box !important;
  background: var(--ios-card) !important;
  border: 1px solid var(--ios-sep) !important;
  border-radius: 16px !important;
  box-shadow: var(--ios-shadow) !important;
  text-align: left !important;
  -webkit-text-align: left !important;
  direction: ltr !important;
  overflow: visible !important;
  font-family: var(--ios-font) !important;
  color: var(--ios-text) !important;
}
html.ml-dark body > center > #shige-lb-container { background: #1c1c1e !important; }
#shige-lb-container .shige_lb_box_text,
#shige-lb-mini .shige_lb_box_text,
.shige_lb_box_text {
  display: block !important;
  background: transparent !important;
  color: var(--ios-text) !important;
  box-shadow: none !important;
  border-radius: 0 !important;
  padding: 4px 2px !important;
  margin: 0 !important;
  text-align: left !important;
  -webkit-text-align: left !important;
  font-family: var(--ios-font) !important;
  font-size: 13px !important;
  line-height: 1.4 !important;
  white-space: normal !important;
}
#shige-lb-container .shige_lb_box_text a,
#shige-lb-mini .shige_lb_box_text a,
.shige_lb_box_text a {
  color: var(--ios-blue) !important;
  font-weight: 600 !important;
  text-decoration: none !important;
}
#shige-lb-container img { max-width: 100% !important; vertical-align: middle !important; }
html body > center > center {
  order: 5 !important;
  flex: 0 0 auto !important;
  width: 100% !important;
  max-width: 720px !important;
  margin: 12px auto 0 auto !important;
  padding: 0 !important;
  display: block !important;
}
html body > center > center > br { display: none !important; }
#shige-lb-mini {
  order: 5 !important;
  width: 100% !important;
  max-width: 720px !important;
  margin: 12px auto 0 auto !important;
  padding: 12px !important;
  box-sizing: border-box !important;
  background: var(--ios-card) !important;
  border: 1px solid var(--ios-sep) !important;
  border-radius: 16px !important;
  box-shadow: var(--ios-shadow) !important;
  text-align: left !important;
  -webkit-text-align: left !important;
}
html.ml-dark #shige-lb-mini { background: #1c1c1e !important; }
#shige-lb-mini .lb_box_text,
#shige-lb-mini .shige_lb_box_text {
  display: flex !important;
  align-items: center !important;
  gap: 8px !important;
  width: 100% !important;
  padding: 0 !important;
  margin: 0 !important;
  font-family: var(--ios-font) !important;
  font-size: 13px !important;
  font-weight: 600 !important;
  color: var(--ios-text) !important;
  text-align: left !important;
  -webkit-text-align: left !important;
}
#shige-lb-mini .lb_box_text > span,
#shige-lb-mini .shige_lb_box_text > span {
  color: inherit !important;
  font-family: var(--ios-font) !important;
  font-size: 13px !important;
  font-weight: 600 !important;
  line-height: 1.3 !important;
}

"""


# ---------- Deck list ----------
DECK_SELECT_CSS = """
#ml-select-bar {
  position: fixed !important;
  left: 12px !important;
  right: 12px !important;
  bottom: calc(12px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) !important;
  z-index: 99998 !important;
  display: flex !important;
  align-items: center !important;
  gap: 8px !important;
  padding: 8px 10px !important;
  border-radius: 16px !important;
  background: var(--ios-card) !important;
  border: 1px solid var(--ios-sep) !important;
  box-shadow: 0 10px 30px rgba(0, 0, 0, .45) !important;
  box-sizing: border-box !important;
  font-family: var(--ios-font) !important;
  animation: mlDeckIn .18s ease-out both !important;
}
#ml-select-bar .ml-sel-count {
  flex: 0 0 auto !important;
  font-size: 12px !important;
  font-weight: 700 !important;
  color: var(--ios-muted) !important;
  padding: 0 4px !important;
  white-space: nowrap !important;
}
#ml-select-bar button {
  flex: 1 1 0 !important;
  min-width: 0 !important;
  margin: 0 !important;
  padding: 11px 8px !important;
  border-radius: 12px !important;
  border: none !important;
  font-family: var(--ios-font) !important;
  font-size: 14px !important;
  font-weight: 700 !important;
  white-space: nowrap !important;
  box-sizing: border-box !important;
}
#ml-select-bar .ml-sel-filtered {
  background: var(--ios-blue) !important;
  color: #fff !important;
}
#ml-select-bar .ml-sel-cancel {
  background: rgba(120, 120, 128, .22) !important;
  color: var(--ios-text) !important;
}
"""

DICT_POPUP_CSS = """
#ml-dict-popup {
  --pd-accent: #0284c7;
  --pd-accent-2: #0ea5e9;
  --pd-accent-soft: rgba(2, 132, 199, .10);
  --pd-bg-rgb: 248, 250, 252;
  --pd-bg-alpha: .97;
  --pd-border: rgba(2, 132, 199, .26);
  --pd-border-soft: rgba(15, 23, 42, .10);
  --pd-text: #0f172a;
  --pd-text-soft: #475569;
  --pd-text-faint: #64748b;
  --pd-bg-chip: rgba(15, 23, 42, .055);
  --pd-entry-bg: rgba(255, 255, 255, .58);
  --pd-info-bg: rgba(2, 132, 199, .09);
  --pd-info-border: rgba(2, 132, 199, .28);
  --pd-info-label: #0369a1;
  --pd-note-bg: #f1f5f9;
  --pd-note-border: #dbe2ea;
  --pd-note-accent: #94a3b8;
  --pd-example-bg: #f1f5f9;
  --pd-example-border: #dbe2ea;
  --pd-amber: #b45309;
  --pd-amber-soft: #fef3c7;
  --pd-violet: #6d28d9;
  --pd-violet-soft: #ede9fe;
  --pd-green: #047857;
  --pd-green-soft: #dcfce7;
  --pd-rose: #be123c;
  --pd-rose-soft: #ffe4e6;
  --pd-shadow: 0 20px 50px -16px rgba(15, 23, 42, .24), 0 4px 14px -6px rgba(2, 132, 199, .16);
  position: fixed !important;
  left: 10px !important;
  right: 10px !important;
  bottom: calc(10px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) !important;
  z-index: 2147483000 !important;
  display: none !important;
  justify-content: center !important;
  pointer-events: none !important;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "Helvetica Neue", "Segoe UI", system-ui, sans-serif !important;
  box-sizing: border-box !important;
  text-align: left !important;
  line-height: 1.5 !important;
}
html.ml-dark #ml-dict-popup {
  --pd-accent: #38bdf8;
  --pd-accent-2: #7dd3fc;
  --pd-accent-soft: rgba(56, 189, 248, .13);
  --pd-bg-rgb: 24, 26, 31;
  --pd-bg-alpha: .97;
  --pd-border: rgba(56, 189, 248, .26);
  --pd-border-soft: rgba(255, 255, 255, .11);
  --pd-text: #f3f4f6;
  --pd-text-soft: #cbd5e1;
  --pd-text-faint: #94a3b8;
  --pd-bg-chip: rgba(255, 255, 255, .08);
  --pd-entry-bg: rgba(255, 255, 255, .03);
  --pd-info-bg: rgba(56, 189, 248, .12);
  --pd-info-border: rgba(56, 189, 248, .28);
  --pd-info-label: #7dd3fc;
  --pd-note-bg: rgba(255, 255, 255, .045);
  --pd-note-border: rgba(255, 255, 255, .12);
  --pd-note-accent: rgba(255, 255, 255, .28);
  --pd-example-bg: rgba(255, 255, 255, .045);
  --pd-example-border: rgba(255, 255, 255, .11);
  --pd-amber: #fbbf24;
  --pd-amber-soft: rgba(245, 158, 11, .16);
  --pd-violet: #c4b5fd;
  --pd-violet-soft: rgba(139, 92, 246, .20);
  --pd-green: #6ee7b7;
  --pd-green-soft: rgba(16, 185, 129, .16);
  --pd-rose: #fda4af;
  --pd-rose-soft: rgba(244, 63, 94, .16);
  --pd-shadow: 0 26px 70px -16px rgba(0, 0, 0, .72), 0 8px 24px -10px rgba(0, 0, 0, .55);
}
#ml-dict-popup.ml-open { display: flex !important; }
#ml-dict-popup .ml-dict-sheet {
  pointer-events: auto !important;
  width: 100% !important;
  max-width: 500px !important;
  max-height: 66vh !important;
  display: flex !important;
  flex-direction: column !important;
  background: rgba(var(--pd-bg-rgb), var(--pd-bg-alpha)) !important;
  border: 1px solid var(--pd-border) !important;
  border-radius: 16px !important;
  color: var(--pd-text) !important;
  box-shadow: var(--pd-shadow) !important;
  overflow: hidden !important;
  animation: mlDeckIn .16s ease-out both !important;
  box-sizing: border-box !important;
  text-align: left !important;
}
#ml-dict-popup .ml-dict-headbar {
  position: relative !important;
  z-index: 3 !important;
  display: flex !important;
  align-items: flex-start !important;
  justify-content: space-between !important;
  gap: 10px !important;
  padding: 11px 12px 10px 12px !important;
  border-bottom: 1px solid var(--pd-border-soft) !important;
  background: radial-gradient(120% 140% at 0% 0%, var(--pd-accent-soft), transparent 58%), rgba(var(--pd-bg-rgb), var(--pd-bg-alpha)) !important;
  flex: 0 0 auto !important;
  text-align: left !important;
  box-sizing: border-box !important;
}
#ml-dict-popup .ml-dict-head-main {
  display: flex !important;
  flex-direction: column !important;
  gap: 2px !important;
  min-width: 0 !important;
  flex: 1 1 auto !important;
}
#ml-dict-popup .ml-dict-head-title {
  display: flex !important;
  align-items: center !important;
  gap: 7px !important;
  min-width: 0 !important;
}
#ml-dict-popup .ml-dict-head-icon {
  display: block !important;
  width: 16px !important;
  height: 16px !important;
  min-width: 16px !important;
  flex: 0 0 auto !important;
  color: var(--pd-accent) !important;
}
#ml-dict-popup .ml-dict-dict-name {
  color: var(--pd-accent) !important;
  font-size: 12px !important;
  font-weight: 800 !important;
  letter-spacing: .01em !important;
  white-space: nowrap !important;
  overflow: hidden !important;
  text-overflow: ellipsis !important;
  line-height: 1.3 !important;
}
#ml-dict-popup .ml-dict-head-meta {
  color: var(--pd-text-faint) !important;
  font-size: 10px !important;
  font-weight: 600 !important;
  letter-spacing: .04em !important;
  text-transform: uppercase !important;
  line-height: 1.35 !important;
  white-space: nowrap !important;
  overflow: hidden !important;
  text-overflow: ellipsis !important;
}
#ml-dict-popup .ml-dict-head-actions {
  display: flex !important;
  align-items: center !important;
  gap: 4px !important;
  flex: 0 0 auto !important;
}
#ml-dict-popup .ml-dict-close {
  appearance: none !important;
  -webkit-appearance: none !important;
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  width: 30px !important;
  height: 30px !important;
  min-width: 30px !important;
  padding: 0 !important;
  border-radius: 10px !important;
  border: 1px solid var(--pd-border-soft) !important;
  background: var(--pd-bg-chip) !important;
  color: var(--pd-text-soft) !important;
  cursor: pointer !important;
  -webkit-tap-highlight-color: transparent !important;
  box-sizing: border-box !important;
}
#ml-dict-popup .ml-dict-close:active {
  transform: scale(.94) !important;
  background: var(--pd-rose-soft) !important;
  border-color: var(--pd-rose) !important;
  color: var(--pd-rose) !important;
}
#ml-dict-popup .ml-dict-close svg {
  display: block !important;
  width: 15px !important;
  height: 15px !important;
  pointer-events: none !important;
}
#ml-dict-popup .ml-dict-body {
  position: relative !important;
  z-index: 2 !important;
  flex: 1 1 auto !important;
  min-height: 0 !important;
  overflow-y: auto !important;
  -webkit-overflow-scrolling: touch !important;
  overscroll-behavior: contain !important;
  touch-action: pan-y !important;
  padding: 10px 12px 12px 12px !important;
  color: var(--pd-text) !important;
  font-size: 13px !important;
  line-height: 1.5 !important;
  word-break: break-word !important;
  box-sizing: border-box !important;
  text-align: left !important;
  display: flex !important;
  flex-direction: column !important;
  gap: 10px !important;
}
#ml-dict-popup .ml-dict-body,
#ml-dict-popup .ml-dict-body * {
  text-align: left !important;
}
#ml-dict-popup .ml-dict-entry {
  padding: 11px 12px 12px 12px !important;
  border-radius: 13px !important;
  border: 1px solid var(--pd-border-soft) !important;
  background: var(--pd-entry-bg) !important;
  display: flex !important;
  flex-direction: column !important;
  gap: 9px !important;
  box-sizing: border-box !important;
}
#ml-dict-popup .ml-dict-entry + .ml-dict-entry { margin-top: 0 !important; }
#ml-dict-popup .ml-dict-entry-head {
  display: flex !important;
  align-items: flex-start !important;
  justify-content: space-between !important;
  gap: 10px !important;
}
#ml-dict-popup .ml-dict-entry-main {
  min-width: 0 !important;
  flex: 1 1 auto !important;
}
#ml-dict-popup .ml-dict-entry-reading {
  color: var(--pd-accent) !important;
  font-size: 11px !important;
  font-weight: 600 !important;
  line-height: 1.3 !important;
  margin-bottom: 2px !important;
}
#ml-dict-popup .ml-dict-entry-word {
  color: var(--pd-text) !important;
  font-size: 22px !important;
  font-weight: 800 !important;
  line-height: 1.22 !important;
  letter-spacing: -.005em !important;
  font-family: var(--ios-font, -apple-system, system-ui, sans-serif) !important;
}
#ml-dict-popup .ml-dict-kanji-big {
  font-size: 46px !important;
  line-height: 1.05 !important;
  font-weight: 800 !important;
}
#ml-dict-popup .ml-dict-entry-badges {
  display: flex !important;
  flex-wrap: wrap !important;
  justify-content: flex-end !important;
  gap: 4px !important;
  max-width: 56% !important;
  flex: 0 0 auto !important;
}
#ml-dict-popup .ml-dict-chip-row {
  display: flex !important;
  flex-wrap: wrap !important;
  gap: 4px !important;
}
#ml-dict-popup .ml-dict-pill {
  display: inline-flex !important;
  align-items: center !important;
  gap: 3px !important;
  padding: 1.5px 7px !important;
  border-radius: 999px !important;
  border: 1px solid transparent !important;
  font-size: 10px !important;
  font-weight: 700 !important;
  line-height: 1.5 !important;
  letter-spacing: .01em !important;
  white-space: nowrap !important;
  max-width: 100% !important;
  overflow: hidden !important;
  text-overflow: ellipsis !important;
  box-sizing: border-box !important;
}
#ml-dict-popup .ml-dict-pill.is-neutral {
  background: var(--pd-bg-chip) !important;
  border-color: var(--pd-border-soft) !important;
  color: var(--pd-text-soft) !important;
}
#ml-dict-popup .ml-dict-pill.is-dict {
  background: var(--pd-accent-soft) !important;
  border-color: var(--pd-accent) !important;
  color: var(--pd-accent) !important;
}
#ml-dict-popup .ml-dict-pill.is-priority {
  background: var(--pd-amber-soft) !important;
  border-color: var(--pd-amber) !important;
  color: var(--pd-amber) !important;
}
#ml-dict-popup .ml-dict-pill.is-freq {
  background: var(--pd-green-soft) !important;
  border-color: var(--pd-green) !important;
  color: var(--pd-green) !important;
}
#ml-dict-popup .ml-dict-pill.is-pos {
  background: var(--pd-violet-soft) !important;
  border-color: var(--pd-violet) !important;
  color: var(--pd-violet) !important;
}
#ml-dict-popup .ml-dict-def {
  display: flex !important;
  flex-direction: column !important;
  gap: 8px !important;
  color: var(--pd-text) !important;
  font-size: 13px !important;
  line-height: 1.55 !important;
  text-align: left !important;
}
#ml-dict-popup .ml-dict-sense {
  display: flex !important;
  flex-direction: column !important;
  gap: 6px !important;
  padding-left: 9px !important;
  border-left: 2px solid var(--pd-border) !important;
  text-align: left !important;
}
#ml-dict-popup .ml-dict-glosses {
  margin: 0 !important;
  padding: 0 !important;
  list-style: none !important;
  display: flex !important;
  flex-direction: column !important;
  gap: 4px !important;
}
#ml-dict-popup .ml-dict-glosses li {
  position: relative !important;
  padding-left: 13px !important;
  font-size: 13.5px !important;
  font-weight: 500 !important;
  color: var(--pd-text) !important;
  line-height: 1.55 !important;
  text-align: left !important;
}
#ml-dict-popup .ml-dict-glosses li::before {
  content: '' !important;
  position: absolute !important;
  left: 1px !important;
  top: .64em !important;
  width: 5px !important;
  height: 5px !important;
  border-radius: 999px !important;
  background: var(--pd-accent) !important;
}
#ml-dict-popup .ml-dict-section-label {
  display: block !important;
  font-size: 9.5px !important;
  font-weight: 800 !important;
  letter-spacing: .07em !important;
  text-transform: uppercase !important;
  color: var(--pd-text-faint) !important;
  line-height: 1.4 !important;
}
#ml-dict-popup .ml-dict-note {
  padding: 7px 9px !important;
  border-radius: 10px !important;
  background: var(--pd-note-bg) !important;
  border: 1px solid var(--pd-note-border) !important;
  border-left: 3px solid var(--pd-note-accent) !important;
  display: flex !important;
  flex-direction: column !important;
  gap: 2px !important;
  box-sizing: border-box !important;
  text-align: left !important;
}
#ml-dict-popup .ml-dict-note.is-info {
  background: var(--pd-info-bg) !important;
  border: 1px solid var(--pd-info-border) !important;
  border-left: 3px solid var(--pd-accent) !important;
}
#ml-dict-popup .ml-dict-note.is-info .ml-dict-section-label {
  color: var(--pd-info-label) !important;
}
#ml-dict-popup .ml-dict-note p {
  margin: 0 !important;
  padding: 0 !important;
  font-size: 12.5px !important;
  color: var(--pd-text-soft) !important;
  line-height: 1.55 !important;
  text-align: left !important;
}
#ml-dict-popup .ml-dict-note.is-info p {
  color: var(--pd-text) !important;
}
#ml-dict-popup .ml-dict-example {
  padding: 7px 9px !important;
  border-radius: 10px !important;
  background: var(--pd-example-bg) !important;
  border: 1px solid var(--pd-example-border) !important;
  display: flex !important;
  flex-direction: column !important;
  gap: 2px !important;
  box-sizing: border-box !important;
  text-align: left !important;
}
#ml-dict-popup .ml-dict-example-ja {
  font-size: 12.5px !important;
  font-weight: 600 !important;
  color: var(--pd-text) !important;
  line-height: 1.55 !important;
  text-align: left !important;
}
#ml-dict-popup .ml-dict-example-id {
  font-size: 11.5px !important;
  color: var(--pd-text-soft) !important;
  line-height: 1.45 !important;
  text-align: left !important;
}
#ml-dict-popup .ml-dict-xrefs {
  display: flex !important;
  flex-wrap: wrap !important;
  gap: 4px !important;
}
#ml-dict-popup .ml-dict-xref {
  display: inline-flex !important;
  padding: 2px 7px !important;
  border-radius: 8px !important;
  background: var(--pd-bg-chip) !important;
  border: 1px solid var(--pd-border-soft) !important;
  font-size: 10.5px !important;
  font-weight: 600 !important;
  color: var(--pd-text-soft) !important;
  line-height: 1.45 !important;
}
#ml-dict-popup .ml-dict-kanji {
  display: inline !important;
  color: inherit !important;
  border-bottom: 1px dotted rgba(56, 189, 248, .45) !important;
  cursor: pointer !important;
  -webkit-tap-highlight-color: transparent !important;
}
#ml-dict-popup .ml-dict-back {
  appearance: none !important;
  -webkit-appearance: none !important;
  display: inline-flex !important;
  align-items: center !important;
  gap: 4px !important;
  align-self: flex-start !important;
  margin: 0 !important;
  padding: 6px 12px !important;
  border: 1px solid var(--pd-border) !important;
  border-radius: 9px !important;
  background: var(--pd-bg-chip) !important;
  color: var(--pd-text) !important;
  font-size: 11.5px !important;
  font-weight: 700 !important;
  line-height: 1.4 !important;
  cursor: pointer !important;
  -webkit-tap-highlight-color: transparent !important;
}
#ml-dict-popup .ml-dict-back:active {
  background: var(--pd-accent-soft) !important;
  border-color: var(--pd-accent) !important;
  color: var(--pd-accent) !important;
}
#ml-dict-popup .ml-dict-more { color: var(--pd-text-faint) !important; font-size: 12px !important; }
#ml-dict-popup .ml-dict-plain { margin: 0 !important; font-size: 13px !important; line-height: 1.55 !important; }
#ml-dict-popup .ml-dict-def p { margin: 0 0 5px 0 !important; font-size: 13px !important; line-height: 1.55 !important; }
#ml-dict-popup .ml-dict-def ul:not(.ml-dict-glosses),
#ml-dict-popup .ml-dict-def ol {
  margin: 4px 0 !important;
  padding-left: 19px !important;
  display: block !important;
}
#ml-dict-popup .ml-dict-def ul:not(.ml-dict-glosses) {
  list-style: disc outside !important;
}
#ml-dict-popup .ml-dict-def ol { list-style: decimal outside !important; }
#ml-dict-popup .ml-dict-def li { margin: 2px 0 !important; }
#ml-dict-popup .ml-dict-def ruby { ruby-position: over !important; }
#ml-dict-popup .ml-dict-def rt {
  font-size: .55em !important;
  color: var(--pd-text-faint) !important;
  font-weight: 400 !important;
}
#ml-dict-popup .ml-dict-def table { border-collapse: collapse !important; width: 100% !important; margin: 6px 0 !important; }
#ml-dict-popup .ml-dict-def td,
#ml-dict-popup .ml-dict-def th { border-bottom: 1px solid var(--pd-border-soft) !important; padding: 3px 6px !important; vertical-align: top !important; }
@media (max-width: 380px) {
  #ml-dict-popup .ml-dict-headbar { padding: 9px 10px 8px 10px !important; }
  #ml-dict-popup .ml-dict-body { padding: 8px 9px 10px 9px !important; gap: 8px !important; }
  #ml-dict-popup .ml-dict-entry { padding: 9px 10px 10px 10px !important; gap: 7px !important; }
  #ml-dict-popup .ml-dict-entry-word { font-size: 20px !important; }
  #ml-dict-popup .ml-dict-glosses li { font-size: 13px !important; }
}
@media (max-height: 620px) {
  #ml-dict-popup .ml-dict-sheet { max-height: 72vh !important; }
}
"""

IOS_PILLBAR_CSS = """
.ml-ios-pillbar {
  display: flex !important;
  align-items: stretch !important;
  gap: 0 !important;
  width: 100% !important;
  max-width: 520px !important;
  margin: 0 auto 12px auto !important;
  padding: 0 !important;
  border-radius: 999px !important;
  border: 1px solid var(--ios-sep) !important;
  background: var(--ios-card) !important;
  box-shadow: 0 3px 14px rgba(0, 0, 0, .14) !important;
  overflow: hidden !important;
  box-sizing: border-box !important;
}
html:not(.ml-dark) .ml-ios-pillbar {
  background: #ffffff !important;
  border-color: rgba(0, 0, 0, .08) !important;
  box-shadow: 0 3px 14px rgba(0, 0, 0, .10) !important;
}
html.ml-dark .ml-ios-pillbar {
  background: #2c2c2e !important;
  border-color: rgba(255, 255, 255, .10) !important;
}
.ml-ios-pillbar button {
  appearance: none !important;
  -webkit-appearance: none !important;
  flex: 1 1 0 !important;
  min-width: 0 !important;
  margin: 0 !important;
  padding: 12px 6px !important;
  border: none !important;
  border-radius: 0 !important;
  background: transparent !important;
  color: var(--ios-blue) !important;
  font-family: var(--ios-font) !important;
  font-size: 16px !important;
  font-weight: 500 !important;
  line-height: 1.1 !important;
  text-align: center !important;
  white-space: nowrap !important;
  cursor: pointer !important;
  -webkit-tap-highlight-color: transparent;
  box-sizing: border-box !important;
}
html.ml-dark .ml-ios-pillbar button { color: #6cb6ff !important; }
.ml-ios-pillbar button:active { background: rgba(120, 120, 128, .18) !important; }
#ml-review-topbar button { font-size: 15px !important; padding: 12px 4px !important; }
@media (max-width: 360px) {
  #ml-review-topbar button { font-size: 14px !important; }
}
#ml-overview-nav {
  position: sticky !important;
  top: 4px !important;
  z-index: 9997 !important;
}
#ml-overview-nav button { font-size: 15px !important; padding: 12px 4px !important; }
@media (max-width: 380px) {
  #ml-overview-nav button { font-size: 13px !important; padding: 10px 2px !important; }
}
#ml-review-topbar-wrap { animation: none !important; }
#ml-review-topbar { position: static !important; animation: none !important; }
body > center { animation: none !important; }
#ml-review-topbar { animation: none !important; }
"""

DECKBROWSER_CSS = """
html { background-color: var(--ios-bg) !important; }
html body {
  margin: 0 !important;
  padding: calc(var(--ml-deck-top, var(--ml-top-h, 101px)) + 10px) 14px calc(102px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) 14px !important;
  min-height: 100vh;
  box-sizing: border-box;
  color: var(--ios-text) !important;
  background-color: transparent !important;
  background-image: none !important;
  font-family: var(--ios-font) !important;
  -webkit-font-smoothing: antialiased;
}
table.ml-source-table { display: none !important; }
.ml-deck-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
  width: 100%;
  max-width: 720px;
  margin: 0 auto;
  box-sizing: border-box;
  text-align: left !important;
  -webkit-text-align: left !important;
}
.ml-deck-group {
  display: flex;
  flex-direction: column;
  text-align: left !important;
  -webkit-text-align: left !important;
  width: 100%;
  border-radius: 16px;
  background: var(--ios-card) !important;
  overflow: hidden;
  box-sizing: border-box;
  box-shadow: var(--ios-shadow);
}
html.ml-dark .ml-deck-group { background: #1c1c1e !important; }
tr.deck {
  position: relative;
  text-align: left !important;
  -webkit-text-align: left !important;
  display: grid !important;
  grid-template-columns: 1fr auto !important;
  grid-template-rows: auto !important;
  align-items: center !important;
  gap: 0 6px !important;
  width: 100%;
  margin: 0 !important;
  padding: 12px 10px 12px 14px !important;
  border: none !important;
  border-radius: 0 !important;
  background: transparent !important;
  box-shadow: none !important;
  box-sizing: border-box !important;
  cursor: pointer;
  -webkit-user-drag: none !important;
  transition: none !important;
  animation: none !important;
}
tr.deck + tr.deck::before {
  content: "";
  position: absolute;
  top: 0;
  left: 16px;
  right: 16px;
  height: 0.5px;
  background: var(--ios-sep);
  opacity: .75;
  pointer-events: none;
}
tr.deck[data-ml-hidden="1"] { display: none !important; }
#ml-deck-list tr.deck { transition: opacity .12s ease !important; }
#ml-deck-list tr.deck.ml-fading { opacity: 0 !important; }
tr.deck.ml-subdeck {
  background: transparent !important;
  padding: 11px 10px 11px 36px !important;
  margin: 0 !important;
  border-radius: 0 !important;
}
tr.deck.ml-subdeck[data-depth="2"] { padding-left: 50px !important; }
tr.deck.ml-subdeck[data-depth="3"] { padding-left: 64px !important; }
tr.deck td, tr.deck.current td, tr.deck:hover td {
  display: block !important;
  border: none !important;
  padding: 0 !important;
  white-space: normal !important;
  background: transparent !important;
  border-radius: 0 !important;
  transition: none !important;
  animation: none !important;
  transform: none !important;
  translate: none !important;
  scale: none !important;
}
tr.deck td.decktd {
  grid-column: 1;
  grid-row: 1;
  display: grid !important;
  grid-template-columns: 32px minmax(0, 1fr) !important;
  column-gap: 2px !important;
  align-items: start !important;
  min-width: 0;
  max-width: 100% !important;
  overflow: hidden;
  width: 100% !important;
  justify-self: stretch !important;
  align-self: stretch !important;
  text-align: left !important;
  -webkit-text-align: left !important;
}
tr.deck.ml-subdeck td.decktd {
  grid-template-columns: minmax(0, 1fr) !important;
}
tr.deck td:nth-of-type(2), tr.deck td:nth-of-type(3), tr.deck td:nth-of-type(4) {
  display: none !important;
}
tr.deck { grid-template-columns: 1fr !important; }
tr.deck td.opts { display: none !important; }
tr.deck a.deck {
  grid-column: 2;
  grid-row: 1;
  min-width: 0;
  color: var(--ios-text) !important;
  font-family: var(--ios-font) !important;
  font-size: 17px !important;
  font-weight: 700 !important;
  line-height: 1.25 !important;
  text-decoration: none !important;
  display: block !important;
  white-space: normal !important;
  overflow-wrap: anywhere !important;
}
tr.deck.ml-subdeck a.deck {
  grid-column: 1;
}
tr.deck.ml-subdeck a.deck {
  font-size: 16px !important;
  font-weight: 400 !important;
}
tr.deck a.collapse {
  grid-column: 1;
  grid-row: 1;
  align-self: start;
  display: inline-flex !important;
  align-items: center;
  justify-content: center;
  width: 34px;
  height: 34px;
  margin: -6px 0 0 -5px !important;
  padding: 0 !important;
  background: transparent !important;
  color: var(--ios-muted) !important;
  text-decoration: none !important;
  font-family: var(--ios-font) !important;
  font-size: 18px !important;
  font-weight: 500 !important;
  line-height: 1 !important;
  vertical-align: -2px;
  -webkit-tap-highlight-color: transparent;
}
tr.deck a.collapse svg { width: 26px !important; height: 26px !important; display: block !important; pointer-events: none; }
tr.deck span.collapse, tr.deck.ml-subdeck a.collapse { display: none !important; }
.ml-deck-meta {
  grid-column: 2;
  grid-row: 2;
  display: flex;
  flex-wrap: nowrap;
  align-items: baseline;
  gap: 0 2px;
  max-width: 100%;
  overflow: hidden;
  margin: 4px 0 0 0 !important;
  padding: 0 !important;
  font-family: var(--ios-font) !important;
  font-size: 12px !important;
  font-weight: 600 !important;
  line-height: 1.25 !important;
  color: var(--ios-text) !important;
  white-space: nowrap;
}
tr.deck.ml-subdeck .ml-deck-meta { grid-column: 1; margin-left: 0 !important; }

.ml-deck-meta .ml-total { color: var(--ios-text) !important; font-weight: 700; }
.ml-deck-meta .ml-sep { color: var(--ios-faint) !important; font-weight: 400; margin: 0 1px; }
.ml-deck-meta .ml-dot { margin: 0 !important; }
.ml-deck-meta .ml-new { color: var(--ios-blue) !important; }
.ml-deck-meta .ml-learn { color: var(--ios-red) !important; }
.ml-deck-meta .ml-review { color: var(--ios-green) !important; }
.ml-deck-meta .ml-dot { color: var(--ios-faint) !important; font-weight: 700; margin: 0 !important; }
html.ml-dark .ml-deck-meta .ml-new { color: #0a84ff !important; }
html.ml-dark .ml-deck-meta .ml-learn { color: #ff453a !important; }
html.ml-dark .ml-deck-meta .ml-review { color: #30d158 !important; }
tr.deck.current, tr.deck.ml-subdeck.current, tr.deck.ml-subdeck[data-depth="2"].current {
  background: transparent !important;
}
tr.deck.ml-touch, tr.deck:active { background: #ececf2 !important; }
html.ml-dark tr.deck.ml-touch, html.ml-dark tr.deck:active { background: #2c2c2e !important; }
tr.deck.ml-subdeck.ml-touch, tr.deck.ml-subdeck:active { background: #e2e2ea !important; }
html.ml-dark tr.deck.ml-subdeck.ml-touch, html.ml-dark tr.deck.ml-subdeck:active { background: #303033 !important; }
tr.deck, tr.deck * { -webkit-tap-highlight-color: transparent !important; }
tr.deck:active, tr.deck:hover {
  transform: none !important; translate: none !important; scale: none !important;
}
tr.deck a.deck:active, tr.deck a.deck:hover {
  text-decoration: none !important; color: var(--ios-text) !important;
  transform: none !important; translate: none !important; scale: none !important;
}
tr.deck.ml-selected {
  background: rgba(10, 132, 255, .18) !important;
  box-shadow: inset 3px 0 0 var(--ios-blue) !important;
}
html.ml-dark tr.deck.ml-selected { background: rgba(10, 132, 255, .28) !important; }
#studiedToday, #studiedToday > span, html body.af-lay-behind > center > #studiedToday, html body.af-lay-behind > center > #studiedToday > span {
  background: transparent !important;
  box-shadow: none !important;
  border: none !important;
  border-radius: 0 !important;
}
#studiedToday {
  display: block !important;
  max-width: 720px;
  margin: 14px auto 0 !important;
  padding: 2px 10px 12px;
  background: transparent !important;
  box-shadow: none !important;
  color: var(--ios-text) !important;
  text-shadow: 0 1px 3px rgba(0, 0, 0, .55);
  font-family: var(--ios-font) !important;
  font-size: 12.5px;
  line-height: 1.45;
  text-align: center;
  box-sizing: border-box;
}
#ml-sheet-overlay {
  position: fixed !important;
  inset: 0 !important;
  z-index: 99999 !important;
  background: rgba(0, 0, 0, .48) !important;
  display: flex !important;
  align-items: flex-end !important;
  justify-content: center !important;
  padding: 0 8px calc(10px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) 8px !important;
  box-sizing: border-box !important;
  animation: mlFadeIn .15s ease-out both !important;
}
#ml-sheet {
  width: 100% !important;
  max-width: 520px !important;
  border-radius: 18px !important;
  padding: 6px !important;
  background: var(--ios-card) !important;
  border: 1px solid var(--ios-sep) !important;
  box-shadow: 0 18px 50px rgba(0, 0, 0, .5) !important;
  overflow: hidden !important;
  box-sizing: border-box !important;
  animation: mlDeckIn .18s ease-out both !important;
}
#ml-sheet .ml-sheet-title {
  padding: 10px 12px 6px !important;
  text-align: center !important;
  font-family: var(--ios-font) !important;
  font-size: 13px !important;
  font-weight: 600 !important;
  color: var(--ios-muted) !important;
  white-space: nowrap !important;
  overflow: hidden !important;
  text-overflow: ellipsis !important;
}
#ml-sheet .ml-sheet-btn {
  display: block !important;
  width: 100% !important;
  padding: 13px 12px !important;
  margin: 2px 0 !important;
  border: none !important;
  border-radius: 10px !important;
  background: transparent !important;
  color: var(--ios-blue) !important;
  font-family: var(--ios-font) !important;
  font-size: 17px !important;
  font-weight: 500 !important;
  text-align: center !important;
  cursor: pointer !important;
  box-sizing: border-box !important;
  transition: background-color .08s ease, color .08s ease !important;
  touch-action: none !important;
  -webkit-tap-highlight-color: transparent !important;
}
#ml-sheet .ml-sheet-btn.ml-hot {
  background: var(--ios-blue) !important;
  color: #ffffff !important;
}
#ml-sheet .ml-sheet-btn.ml-danger { color: var(--ios-red) !important; }
#ml-sheet .ml-sheet-btn.ml-hot.ml-danger {
  background: var(--ios-red) !important;
  color: #ffffff !important;
}
#ml-sheet .ml-sheet-cancel {
  margin-top: 4px !important;
  border-radius: 10px !important;
  border: none !important;
  background: var(--ios-card) !important;
  font-weight: 700 !important;
}
@media (max-height: 620px) {
  #ml-sheet .ml-sheet-btn {
    padding: 9px 10px !important;
    margin: 1px 0 !important;
    font-size: 15px !important;
  }
  #ml-sheet .ml-sheet-title { padding: 6px 10px 3px !important; font-size: 12px !important; }
  #ml-sheet .ml-sheet-cancel { margin-top: 2px !important; }
}
@media (max-height: 470px) {
  #ml-sheet .ml-sheet-btn {
    padding: 6px 8px !important;
    margin: 0 !important;
    font-size: 14px !important;
  }
  #ml-sheet .ml-sheet-title { padding: 4px 8px 2px !important; font-size: 11px !important; }
  #ml-sheet .ml-sheet-cancel { margin-top: 1px !important; }
  #ml-sheet-overlay { padding-bottom: calc(6px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) !important; }
}

"""

# ---------- Deck overview ----------
OVERVIEW_CSS = """
html { background-color: var(--ios-bg) !important; }
html body {
  margin: 0 !important;
  padding: 14px 16px calc(16px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) 16px !important;
  min-height: 100vh;
  box-sizing: border-box;
  color: var(--ios-text) !important;
  background-color: transparent !important;
  background-image: none !important;
  font-family: var(--ios-font) !important;
}
body > center {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 12px;
  max-width: 720px;
  margin: 0 auto;
}
body > center > h3 {
  color: var(--ios-text) !important;
  font-size: 28px;
  font-weight: 700;
  margin: 4px 0 2px;
  text-align: left;
  font-family: var(--ios-font);
}
body > center > p { display: none; }
body > center > table {
  display: block !important;
  width: 100% !important;
  margin: 0 !important;
  padding: 0 !important;
  border: none !important;
  background: transparent !important;
  box-shadow: none !important;
}
body > center > table > tbody { display: block !important; width: 100% !important; }
body > center > table > tbody > tr {
  display: flex !important;
  flex-direction: column;
  gap: 12px;
  width: 100% !important;
}
body > center > table > tbody > tr > td {
  display: block !important;
  width: 100% !important;
  padding: 0 !important;
  box-sizing: border-box;
}
body > center > table > tbody > tr > td > table {
  display: block !important;
  width: 100% !important;
  padding: 0 16px !important;
  border-radius: 12px !important;
  background: var(--ios-card) !important;
  border: none !important;
  box-shadow: var(--ios-shadow);
  box-sizing: border-box;
}
body > center > table > tbody > tr > td > table tbody { display: block !important; width: 100% !important; }
body > center > table > tbody > tr > td > table tr {
  display: flex !important;
  justify-content: space-between;
  align-items: center;
  padding: 11px 0;
  border-bottom: 0.5px solid var(--ios-sep);
}
body > center > table > tbody > tr > td > table tr:last-child { border-bottom: none; }
body > center > table > tbody > tr > td > table td {
  display: block !important;
  padding: 0 !important;
  color: var(--ios-text) !important;
  font-size: 17px;
  font-family: var(--ios-font);
}
body > center > table > tbody > tr > td > table td:first-child {
  color: var(--ios-text) !important;
  font-weight: 400;
}
body > center > table > tbody > tr > td > table td:last-child { font-weight: 600; }
#study {
  width: 100% !important;
  max-width: 100% !important;
  margin: 0 !important;
  padding: 14px 20px !important;
  border-radius: 12px !important;
  border: none !important;
  background: var(--ios-blue) !important;
  color: #fff !important;
  font-family: var(--ios-font) !important;
  font-size: 17px !important;
  font-weight: 600 !important;
  box-shadow: none !important;
  cursor: pointer;
  -webkit-appearance: none !important;
  box-sizing: border-box !important;
}
#study:active { opacity: .75; }
"""

# ---------- Top toolbar ----------
TOOLBAR_CSS = """
html, body {
  background: var(--ios-bar) !important;
  margin: 0 !important;
  padding: 0 !important;
  font-family: var(--ios-font) !important;
  overflow: hidden !important;
  touch-action: none !important;
  overscroll-behavior: none !important;
  -webkit-overflow-scrolling: auto !important;
}
html body {
  background-image: none !important;
  border-bottom: 0.5px solid var(--ios-sep) !important;
}
.header {
  display: flex;
  justify-content: center;
  align-items: center;
  min-height: 44px;
  padding: 0 4px;
  background: var(--ios-bar) !important;
  box-sizing: border-box;
}
.left-tray, .right-tray { display: none !important; }
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-around;
  width: 100%;
  gap: 0;
  padding: 0;
  border-radius: 0;
  background: transparent !important;
  border: none !important;
  -webkit-backdrop-filter: none !important;
  backdrop-filter: none !important;
}
.toolbar .hitem {
  color: var(--ios-blue) !important;
  font-family: var(--ios-font) !important;
  font-size: 17px !important;
  font-weight: 400 !important;
  padding: 10px 8px !important;
  border-radius: 0 !important;
  text-decoration: none !important;
  white-space: nowrap;
  line-height: 1.2;
  background: transparent !important;
  -webkit-tap-highlight-color: transparent;
}
.toolbar .hitem:hover, .toolbar .hitem:active { opacity: .4; background: transparent !important; }
#sync-spinner { width: 14px; height: 14px; vertical-align: -2px; }
.header {
  position: relative;
  flex-direction: column !important;
  min-height: 0 !important;
  padding: 0 !important;
}
.ml-ac-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 4px;
  width: 100%;
  box-sizing: border-box;
  padding: 3px 8px 2px 8px;
  font-family: var(--ios-font) !important;
  font-size: 9.5px !important;
  font-weight: 600;
  color: var(--ios-muted) !important;
  line-height: 1;
  white-space: nowrap;
  overflow: hidden;
}
.ml-ac-item {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  flex: 0 0 auto;
  min-width: 0;
}
.ml-ac-text { white-space: nowrap; }
.ml-menu-bar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  box-sizing: border-box;
  padding: 4px 10px 1px 8px;
  background: transparent !important;
}
.ml-menu-left {
  display: flex;
  align-items: center;
  gap: 0;
  flex: 1 1 auto;
  min-width: 0;
}
.ml-menu-bar {
  gap: 4px;
  flex-wrap: nowrap;
}
.ml-menu-btn {
  appearance: none;
  -webkit-appearance: none;
  border: none;
  background: transparent;
  color: var(--ios-blue) !important;
  font-family: var(--ios-font) !important;
  font-size: 12px !important;
  font-weight: 500 !important;
  padding: 5px 2px !important;
  margin: 0 !important;
  border-radius: 7px !important;
  line-height: 1.1;
  white-space: nowrap !important;
  flex: 1 1 0 !important;
  min-width: 0 !important;
  text-align: center !important;
}
.ml-menu-btn:active { background: rgba(120, 120, 128, .22) !important; }
.ml-menu-btn.ml-menu-lb {
  flex: 0 0 auto !important;
  padding: 4px 3px !important;
  font-size: 14px !important;
  line-height: 1 !important;
  min-width: 22px !important;
}
.ml-menu-right {
  display: flex;
  flex-direction: row;
  align-items: center;
  justify-content: flex-end;
  gap: 5px;
  flex: 0 0 auto;
  min-width: 0;
  padding-left: 0;
  text-align: right;
}
.ml-menu-brand {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-family: ui-rounded, "SF Pro Rounded", var(--ios-font) !important;
  font-size: 13px !important;
  font-weight: 800 !important;
  color: var(--ios-text) !important;
  white-space: nowrap !important;
  overflow: visible !important;
  text-overflow: clip !important;
  padding-left: 0;
  flex: 0 0 auto !important;
  justify-content: center;
  text-align: center;
  max-width: none !important;
  letter-spacing: -.1px;
  line-height: 1.1;
}
.ml-menu-brand img.ml-anki-logo {
  display: block;
  width: 18px;
  height: 18px;
  min-width: 18px;
  max-width: 18px;
  min-height: 18px;
  max-height: 18px;
  border-radius: 50%;
  object-fit: cover;
  flex: 0 0 auto;
}
.ml-discord-link { display: none !important; }
.ml-switch {
  position: relative;
  display: inline-block;
  width: 28px;
  height: 15px;
  flex: 0 0 auto;
}
.ml-switch input {
  opacity: 0;
  width: 0;
  height: 0;
}
.ml-slider {
  position: absolute;
  cursor: pointer;
  top: 0; left: 0; right: 0; bottom: 0;
  background: rgba(120, 120, 128, .35);
  border-radius: 999px;
  transition: none !important;
}
.ml-slider:before {
  content: "";
  position: absolute;
  height: 11px;
  width: 11px;
  left: 2px;
  top: 2px;
  background: #fff;
  border-radius: 50%;
  transition: none !important;
}
.ml-switch input:checked + .ml-slider { background: var(--ios-green); }
.ml-switch input:checked + .ml-slider:before { transform: translateX(13px); }
.ml-theme-btn {
  appearance: none;
  -webkit-appearance: none;
  border: 1px solid var(--ios-sep);
  background: rgba(120, 120, 128, .16);
  color: var(--ios-text) !important;
  font-family: var(--ios-font) !important;
  font-size: 9px !important;
  font-weight: 700 !important;
  padding: 3px 5px !important;
  margin: 0 !important;
  border-radius: 999px !important;
  white-space: nowrap !important;
  line-height: 1.1;
}
.toolbar {
  display: grid !important;
  grid-template-columns: auto 1fr auto !important;
  align-items: center !important;
  gap: 6px !important;
  padding: 2px 12px 6px !important;
  min-height: 52px !important;
  box-sizing: border-box !important;
}
.toolbar .ml-toolbar-left, .toolbar .ml-toolbar-right {
  display: flex !important;
  align-items: center !important;
  gap: 8px !important;
  min-width: 0 !important;
  width: auto !important;
}
.toolbar .ml-toolbar-left { justify-content: flex-start !important; }
.toolbar .ml-toolbar-right { justify-content: flex-end !important; }
.toolbar .hitem.ml-nav-btn {
  width: 44px !important;
  height: 44px !important;
  min-width: 44px !important;
  padding: 0 !important;
  margin: 0 !important;
  border-radius: 50% !important;
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  background: rgba(120, 120, 128, .22) !important;
  color: var(--ios-text) !important;
  -webkit-tap-highlight-color: transparent;
}
html.ml-dark .toolbar .hitem.ml-nav-btn { background: #2c2c2e !important; }
.toolbar .hitem.ml-nav-btn:hover, .toolbar .hitem.ml-nav-btn:active {
  opacity: .65 !important;
  background: rgba(120, 120, 128, .3) !important;
}
.toolbar .hitem.ml-nav-btn svg {
  width: 21px !important;
  height: 21px !important;
  display: block !important;
  pointer-events: none;
}
.toolbar .hitem.ml-nav-btn #sync-spinner { display: none !important; }
.toolbar .hitem.ml-nav-title {
  grid-column: 2;
  justify-self: center;
  font-family: ui-rounded, "SF Pro Rounded", "SF Pro Display", -apple-system, BlinkMacSystemFont, "Helvetica Neue", sans-serif !important;
  font-size: 28px !important;
  font-weight: 700 !important;
  color: var(--ios-text) !important;
  padding: 6px 2px !important;
  margin: 0 !important;
  background: transparent !important;
  text-decoration: none !important;
  white-space: nowrap !important;
  letter-spacing: -.5px;
  line-height: 1.1 !important;
}
/* menu bar + switch bar tampil rapi di atas navbar */
.ml-menu-bar { padding: 4px 10px 0 8px !important; }
.ml-ac-bar { padding: 1px 10px 2px 8px !important; }
html.ml-topbar-collapsed #ml-menu-bar,
html.ml-topbar-collapsed .ml-ac-bar { display: none !important; }
html.ml-topbar-collapsed .toolbar { padding-top: 4px !important; }
.toolbar .hitem.ml-nav-btn.ml-topbar-toggle {
  width: 36px !important;
  height: 36px !important;
  min-width: 36px !important;
  opacity: .9;
}
.toolbar .hitem.ml-nav-btn.ml-topbar-toggle svg { width: 19px !important; height: 19px !important; }
@media (max-width: 380px) {
  .ml-menu-brand { font-size: 11.5px !important; gap: 4px; }
  .ml-menu-brand img.ml-anki-logo { width: 16px; height: 16px; min-width: 16px; max-width: 16px; min-height: 16px; max-height: 16px; }
  .toolbar { padding: 2px 10px 6px !important; gap: 4px !important; }
  .toolbar .hitem.ml-nav-btn { width: 38px !important; height: 38px !important; min-width: 38px !important; }
  .toolbar .hitem.ml-nav-btn svg { width: 19px !important; height: 19px !important; }
  .toolbar .ml-toolbar-left, .toolbar .ml-toolbar-right { gap: 5px !important; }
  .toolbar .hitem.ml-nav-btn.ml-topbar-toggle { width: 32px !important; height: 32px !important; min-width: 32px !important; }
  .toolbar .hitem.ml-nav-btn.ml-topbar-toggle svg { width: 17px !important; height: 17px !important; }
  .toolbar .hitem.ml-nav-title { font-size: 25px !important; letter-spacing: -.4px; }
  .ml-ac-bar { gap: 6px !important; font-size: 10px !important; }
}
"""

# ---------- Deck list bottom bar ----------
DECKBOTTOM_CSS = """
html, body {
  background: var(--ios-bg) !important;
  margin: 0 !important;
  padding: 0 !important;
  font-family: var(--ios-font) !important;
  overflow: hidden !important;
  touch-action: none !important;
  overscroll-behavior: none !important;
  -webkit-overflow-scrolling: auto !important;
}
html body { background-image: none !important; }
#outer {
  display: block !important;
  padding: 0 !important;
  margin: 0 !important;
  box-sizing: border-box !important;
  width: 100% !important;
  border: none !important;
  background: var(--ios-bg) !important;
}
#header, #header tbody, #header tr { display: block !important; width: 100% !important; }
#header {
  width: 100% !important;
  margin: 0 auto !important;
  border-collapse: collapse !important;
  border-spacing: 0 !important;
}
#header tbody, #header tr { margin: 0 !important; padding: 0 !important; }
#header td {
  display: flex !important;
  justify-content: center !important;
  align-items: center !important;
  width: 100% !important;
  margin: 0 auto !important;
  padding: 6px calc(16px + var(--kioku-safe-right, 0px)) calc(16px + var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px))) calc(16px + var(--kioku-safe-left, 0px)) !important;
  background: var(--ios-bg) !important;
  box-sizing: border-box !important;
}
#header button.ml-orig-btn { display: none !important; }
#ml-bottom-pills {
  display: flex !important;
  align-items: center !important;
  justify-content: space-between !important;
  gap: 12px !important;
  width: 100% !important;
  max-width: 720px !important;
  margin: 0 auto !important;
  box-sizing: border-box !important;
}
#ml-bottom-pills button.ml-bottom-pill {
  appearance: none !important;
  -webkit-appearance: none !important;
  flex: 0 0 auto !important;
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  gap: 7px !important;
  min-height: 46px !important;
  padding: 0 18px !important;
  margin: 0 !important;
  border: none !important;
  border-radius: 999px !important;
  background: rgba(120, 120, 128, .24) !important;
  color: var(--ios-text) !important;
  font-family: var(--ios-font) !important;
  font-size: 15px !important;
  font-weight: 600 !important;
  line-height: 1 !important;
  white-space: nowrap !important;
  box-shadow: none !important;
  cursor: pointer !important;
  -webkit-tap-highlight-color: transparent !important;
  box-sizing: border-box !important;
}
html:not(.ml-dark) #ml-bottom-pills button.ml-bottom-pill { background: rgba(120, 120, 128, .16) !important; }
html.ml-dark #ml-bottom-pills button.ml-bottom-pill { background: #2c2c2e !important; }
#ml-bottom-pills button.ml-bottom-pill:active { opacity: .65 !important; }
#ml-bottom-pills .ml-pill-icon { font-size: 16px !important; line-height: 1 !important; }
#ml-bottom-pills button.ml-bottom-pill.ml-philia-pill { gap: 7px !important; padding: 0 16px !important; }
#ml-bottom-pills img.ml-philia-logo {
  display: block !important;
  width: 22px !important;
  height: 22px !important;
  min-width: 22px !important;
  max-width: 22px !important;
  border-radius: 50% !important;
  object-fit: cover !important;
  flex: 0 0 auto !important;
  border: 1.5px solid rgba(255, 255, 255, .30) !important;
  background: #2f80f7 !important;
  box-shadow: none !important;
  box-sizing: border-box !important;
}
html:not(.ml-dark) #ml-bottom-pills img.ml-philia-logo { border-color: rgba(0, 0, 0, .14) !important; }
#ml-sheet-overlay {
  position: fixed !important;
  inset: 0 !important;
  z-index: 99999 !important;
  background: rgba(0, 0, 0, .48) !important;
  display: flex !important;
  align-items: flex-end !important;
  justify-content: center !important;
  padding: 0 8px calc(10px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) 8px !important;
  box-sizing: border-box !important;
  animation: mlFadeIn .15s ease-out both !important;
}
#ml-sheet {
  width: 100% !important;
  max-width: 520px !important;
  border-radius: 18px !important;
  padding: 6px !important;
  background: var(--ios-card) !important;
  border: 1px solid var(--ios-sep) !important;
  box-shadow: 0 18px 50px rgba(0, 0, 0, .5) !important;
  overflow: hidden !important;
  box-sizing: border-box !important;
  animation: mlDeckIn .18s ease-out both !important;
}
#ml-sheet .ml-sheet-title {
  padding: 10px 12px 6px !important;
  text-align: center !important;
  font-family: var(--ios-font) !important;
  font-size: 13px !important;
  font-weight: 600 !important;
  color: var(--ios-muted) !important;
  white-space: nowrap !important;
  overflow: hidden !important;
  text-overflow: ellipsis !important;
}
#ml-sheet .ml-sheet-btn {
  display: block !important;
  width: 100% !important;
  padding: 13px 12px !important;
  margin: 2px 0 !important;
  border: none !important;
  border-radius: 10px !important;
  background: transparent !important;
  color: var(--ios-blue) !important;
  font-family: var(--ios-font) !important;
  font-size: 17px !important;
  font-weight: 500 !important;
  text-align: center !important;
  cursor: pointer !important;
  box-sizing: border-box !important;
  transition: background-color .08s ease, color .08s ease !important;
  touch-action: none !important;
  -webkit-tap-highlight-color: transparent !important;
}
#ml-sheet .ml-sheet-btn.ml-hot {
  background: var(--ios-blue) !important;
  color: #ffffff !important;
}
#ml-sheet .ml-sheet-btn.ml-danger { color: var(--ios-red) !important; }
#ml-sheet .ml-sheet-btn.ml-hot.ml-danger {
  background: var(--ios-red) !important;
  color: #ffffff !important;
}
#ml-sheet .ml-sheet-cancel {
  margin-top: 4px !important;
  border-radius: 10px !important;
  border: none !important;
  background: var(--ios-card) !important;
  font-weight: 700 !important;
}
@media (max-height: 620px) {
  #ml-sheet .ml-sheet-btn {
    padding: 9px 10px !important;
    margin: 1px 0 !important;
    font-size: 15px !important;
  }
  #ml-sheet .ml-sheet-title { padding: 6px 10px 3px !important; font-size: 12px !important; }
  #ml-sheet .ml-sheet-cancel { margin-top: 2px !important; }
}
@media (max-height: 470px) {
  #ml-sheet .ml-sheet-btn {
    padding: 6px 8px !important;
    margin: 0 !important;
    font-size: 14px !important;
  }
  #ml-sheet .ml-sheet-title { padding: 4px 8px 2px !important; font-size: 11px !important; }
  #ml-sheet .ml-sheet-cancel { margin-top: 1px !important; }
  #ml-sheet-overlay { padding-bottom: calc(6px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) !important; }
}
"""


BOTTOM_HIDDEN_CSS = """
html, body {
  height: 0 !important;
  min-height: 0 !important;
  max-height: 0 !important;
  margin: 0 !important;
  padding: 0 !important;
  overflow: hidden !important;
  background: transparent !important;
}
#outer, #header, center { display: none !important; height: 0 !important; min-height: 0 !important; margin: 0 !important; padding: 0 !important; }
"""


PREVIEW_CSS = """
html, body {
  overflow-x: hidden !important;
  max-width: 100% !important;
}
::-webkit-scrollbar { width: 0 !important; height: 0 !important; display: none !important; }
"""


CLASSIC_TOOLBAR_CSS = """
html, body {
  background: var(--ios-bar) !important;
  margin: 0 !important;
  padding: 0 !important;
  font-family: var(--ios-font) !important;
  overflow: hidden !important;
  touch-action: none !important;
  overscroll-behavior: none !important;
  -webkit-overflow-scrolling: auto !important;
}
html body {
  background-image: none !important;
  border-bottom: 0.5px solid var(--ios-sep) !important;
}
.header {
  position: relative;
  display: flex;
  flex-direction: column !important;
  align-items: stretch !important;
  justify-content: flex-start !important;
  min-height: 0 !important;
  padding: 0 !important;
  background: var(--ios-bar) !important;
  box-sizing: border-box;
}
.left-tray, .right-tray { display: none !important; }
.ml-ac-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  width: 100%;
  box-sizing: border-box;
  padding: 4px 10px 0 10px;
  font-family: var(--ios-font) !important;
  font-size: 11px !important;
  font-weight: 600;
  color: var(--ios-muted) !important;
  line-height: 1;
}
.ml-ac-item {
  display: inline-flex;
  align-items: center;
  gap: 5px;
}
.ml-mode-btn {
  appearance: none;
  -webkit-appearance: none;
  border: 1px solid var(--ios-sep);
  background: rgba(120, 120, 128, .16);
  color: var(--ios-blue) !important;
  font-family: var(--ios-font) !important;
  font-size: 11px !important;
  font-weight: 700 !important;
  padding: 4px 9px !important;
  margin: 0 !important;
  border-radius: 999px !important;
  line-height: 1.1;
  white-space: nowrap;
  -webkit-tap-highlight-color: transparent;
}
.ml-mode-btn:active { opacity: .5; }
.ml-switch {
  position: relative;
  display: inline-block;
  width: 34px;
  height: 18px;
  flex: 0 0 auto;
}
.ml-switch input {
  opacity: 0;
  width: 0;
  height: 0;
}
.ml-slider {
  position: absolute;
  cursor: pointer;
  top: 0; left: 0; right: 0; bottom: 0;
  background: rgba(120, 120, 128, .35);
  border-radius: 999px;
  transition: none !important;
}
.ml-slider:before {
  content: "";
  position: absolute;
  height: 14px;
  width: 14px;
  left: 2px;
  top: 2px;
  background: #fff;
  border-radius: 50%;
  transition: none !important;
}
.ml-switch input:checked + .ml-slider { background: var(--ios-green); }
.ml-switch input:checked + .ml-slider:before { transform: translateX(16px); }
.toolbar {
  display: flex !important;
  align-items: center !important;
  justify-content: space-around !important;
  width: 100% !important;
  gap: 0 !important;
  padding: 0 !important;
  border-radius: 0 !important;
  background: transparent !important;
  border: none !important;
  -webkit-backdrop-filter: none !important;
  backdrop-filter: none !important;
}
.toolbar .hitem {
  color: var(--ios-blue) !important;
  font-family: var(--ios-font) !important;
  font-size: 17px !important;
  font-weight: 400 !important;
  padding: 10px 8px !important;
  border-radius: 0 !important;
  text-decoration: none !important;
  white-space: nowrap;
  line-height: 1.2;
  background: transparent !important;
  -webkit-tap-highlight-color: transparent;
}
.toolbar .hitem:hover, .toolbar .hitem:active { opacity: .4; background: transparent !important; }
#sync-spinner { width: 14px; height: 14px; vertical-align: -2px; }
@media (max-width: 380px) {
  .toolbar .hitem { font-size: 16px !important; padding: 10px 5px !important; }
}
"""


CLASSIC_DECKBOTTOM_CSS = """
html, body {
  background: var(--ios-bar) !important;
  margin: 0 !important;
  padding: 0 !important;
  font-family: var(--ios-font) !important;
  overflow: hidden !important;
  touch-action: none !important;
  overscroll-behavior: none !important;
  -webkit-overflow-scrolling: auto !important;
}
html body { background-image: none !important; }
#outer {
  display: flex !important;
  justify-content: center !important;
  align-items: center !important;
  padding: 0 12px calc(24px + var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px))) !important;
  margin: 0 !important;
  box-sizing: border-box !important;
  width: 100% !important;
  border-top: 0.5px solid var(--ios-sep) !important;
  background: var(--ios-bar) !important;
}
#header, #header tbody, #header tr { display: flex !important; width: 100% !important; }
#header {
  display: block !important;
  width: 100% !important;
  max-width: 720px !important;
  margin: 0 auto !important;
  border-collapse: collapse !important;
  border-spacing: 0 !important;
}
#header tbody, #header tr { margin: 0 !important; padding: 0 !important; }
#header td {
  display: flex !important;
  justify-content: center !important;
  align-items: center !important;
  gap: 8px !important;
  width: 100% !important;
  margin: 0 auto !important;
  padding: 0 !important;
  background: var(--ios-bar) !important;
}
#header button {
  flex: 1 1 0 !important;
  min-width: 0 !important;
  max-width: 240px !important;
  margin: 0 !important;
  padding: 12px 6px !important;
  border-radius: 0 !important;
  border: none !important;
  background: transparent !important;
  color: var(--ios-blue) !important;
  font-family: var(--ios-font) !important;
  font-size: 17px !important;
  font-weight: 400 !important;
  white-space: nowrap;
  text-align: center !important;
  -webkit-appearance: none !important;
  box-shadow: none !important;
  box-sizing: border-box !important;
}
#header button:active { opacity: .4; }
"""


CLASSIC_DECKBROWSER_CSS = """
html { background-color: var(--ios-bg) !important; }
html body {
  margin: 0 !important;
  padding: calc(var(--ml-deck-top, var(--ml-top-h, 101px)) + 12px) 16px calc(102px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) 16px !important;
  min-height: 100vh;
  box-sizing: border-box;
  color: var(--ios-text) !important;
  background-color: transparent !important;
  background-image: none !important;
  font-family: var(--ios-font) !important;
}
html body > center > table {
  display: block !important;
  position: static !important;
  width: 100% !important;
  max-width: 720px;
  margin: 0 auto !important;
  padding: 0 !important;
  border: none !important;
  box-shadow: none !important;
  background: transparent !important;
  overflow: visible !important;
  overflow-x: visible !important;
  overflow-y: visible !important;
  touch-action: pan-y !important;
}
#ml-classic-list {
  display: block !important;
  width: 100% !important;
  max-width: 720px !important;
  margin: 0 auto !important;
  padding: 0 !important;
  box-sizing: border-box !important;
  text-align: left !important;
}
html body > center > table.ml-source-table { display: none !important; }
html body > center > table > tbody { display: block !important; width: 100% !important; }
html body > center > table > tbody > tr:not(.deck) { display: none !important; }
tr.deck {
  display: grid !important;
  grid-template-columns: minmax(0, 1fr) auto;
  grid-template-rows: auto auto auto;
  row-gap: 1px;
  column-gap: 8px;
  align-items: center;
  margin: 0 0 10px 0 !important;
  margin-left: calc(var(--ml-depth, 0) * 16px) !important;
  padding: 10px 14px !important;
  border-radius: 12px !important;
  background: var(--ios-card) !important;
  border: none !important;
  box-shadow: var(--ios-shadow);
  box-sizing: border-box !important;
  cursor: pointer;
  -webkit-user-drag: none !important;
  transition: opacity .12s ease !important;
}
tr.deck.ml-fading { opacity: 0 !important; }
tr.deck[data-ml-hidden="1"] { display: none !important; }
#ml-collapsed-state { display: none !important; }
tr.deck.ml-subdeck {
  background: #ececf2 !important;
  padding: 8px 12px !important;
  margin-bottom: 7px !important;
  border-radius: 10px !important;
}
tr.deck.ml-subdeck a.deck { font-size: 15px !important; }
tr.deck.ml-subdeck a.deck::before { content: "↳ "; color: var(--ios-muted); }
html.ml-dark tr.deck.ml-subdeck {
  background: #242426 !important;
}
tr.deck.ml-subdeck[data-depth="2"] { background: #e4e4ec !important; }
html.ml-dark tr.deck.ml-subdeck[data-depth="2"] {
  background: #2a2a2d !important;
}
tr.deck td, tr.deck a, tr.deck span {
  transform: none !important;
  translate: none !important;
  scale: none !important;
  transition: opacity .12s ease !important;
}
tr.deck td, tr.deck.current td, tr.deck:hover td {
  display: block !important;
  border: none !important;
  padding: 0 !important;
  white-space: nowrap;
  background: transparent !important;
  border-radius: 0 !important;
  transition: none !important;
  animation: none !important;
}
tr.deck td.decktd {
  grid-column: 1;
  grid-row: 1 / span 3;
  min-width: 0;
  width: 100% !important;
  max-width: 100% !important;
  justify-self: stretch !important;
  align-self: stretch !important;
  overflow: hidden;
  text-overflow: ellipsis;
}
tr.deck a.deck {
  color: var(--ios-text) !important;
  font-size: 17px !important;
  font-weight: 400 !important;
  text-decoration: none !important;
  display: inline;
}
tr.deck a.collapse {
  display: inline-flex !important;
  align-items: center;
  justify-content: center;
  width: 28px;
  height: 28px;
  margin-right: 2px;
  padding: 0 !important;
  background: transparent !important;
  color: var(--ios-muted) !important;
  text-decoration: none !important;
  font-size: 18px;
  line-height: 1;
  vertical-align: middle;
  -webkit-tap-highlight-color: transparent;
}
tr.deck a.collapse svg { width: 24px !important; height: 24px !important; display: block !important; pointer-events: none; }
tr.deck span.collapse { display: none !important; }
tr.deck td:nth-of-type(2) { /* new */
  grid-column: 2;
  grid-row: 3;
  text-align: right;
}
tr.deck td:nth-of-type(3) { /* learning */
  grid-column: 2;
  grid-row: 2;
  text-align: right;
}
tr.deck td:nth-of-type(4) { /* due/review */
  grid-column: 2;
  grid-row: 1;
  text-align: right;
}
tr.deck td[align="end"] span {
  display: block !important;
  text-align: right;
  font-size: 15px !important;
  font-weight: 400 !important;
  line-height: 1.15 !important;
  background: none !important;
  padding: 0 !important;
  min-width: 0 !important;
  border-radius: 0 !important;
}
.new-count { color: var(--ios-blue) !important; }
.review-count { color: var(--ios-green) !important; }
.learn-count { color: var(--ios-red) !important; }
.zero-count { color: var(--ios-faint) !important; opacity: 1; }
tr.deck td.opts { display: none !important; }
#studiedToday {
  display: block !important;
  max-width: 720px;
  margin: 14px auto 0 !important;
  padding: 11px 14px;
  border-radius: 12px;
  background: var(--ios-card) !important;
  box-shadow: var(--ios-shadow);
  color: var(--ios-muted) !important;
  font-family: var(--ios-font) !important;
  font-size: 13px;
  line-height: 1.45;
  text-align: center;
  box-sizing: border-box;
}
@media (max-width: 600px) {
  html body { padding: calc(var(--ml-deck-top, var(--ml-top-h, 101px)) + 10px) 14px calc(102px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) 14px !important; }
  tr.deck { padding: 9px 13px !important; }
}
tr.deck.ml-touch, tr.deck:active { background: #ececf2 !important; }
html.ml-dark tr.deck.ml-touch, html.ml-dark tr.deck:active { background: #2c2c2e !important; }
tr.deck.ml-subdeck.ml-touch, tr.deck.ml-subdeck:active { background: #e2e2ea !important; }
html.ml-dark tr.deck.ml-subdeck.ml-touch, html.ml-dark tr.deck.ml-subdeck:active { background: #303033 !important; }
tr.deck, tr.deck * { -webkit-tap-highlight-color: transparent !important; }
tr.deck:active, tr.deck:hover {
  transform: none !important; translate: none !important; scale: none !important;
}
tr.deck a.deck:active, tr.deck a.deck:hover {
  text-decoration: none !important; color: var(--ios-text) !important;
  transform: none !important; translate: none !important; scale: none !important;
}
tr.deck.ml-selected {
  background: #d7e8ff !important;
  box-shadow: inset 3px 0 0 var(--ios-blue) !important;
}
html.ml-dark tr.deck.ml-selected {
  background: #223a5a !important;
  box-shadow: inset 3px 0 0 var(--ios-blue) !important;
}
"""


def css_for_context(context):
    name = type(context).__name__
    conf = get_conf()
    if not _style_active(conf):
        return ""
    style = _ui_style(conf)
    wp_slot = _wallpaper_slot_for_context(context)
    wu = wallpaper_url(conf, wp_slot)
    base = IOS_VARS + NO_DRAG_CSS + IOS_PILLBAR_CSS
    extra = {
        "Reviewer": REVIEWER_CSS,
        "ReviewerBottomBar": REVIEWER_BOTTOM_CSS,
        "DeckBrowser": DECKBROWSER_CSS,
        "DeckBrowserBottomBar": BOTTOM_HIDDEN_CSS,
        "OverviewBottomBar": BOTTOM_HIDDEN_CSS,
        "Overview": OVERVIEW_CSS,
        "TopToolbar": TOOLBAR_CSS,
        "CardLayout": PREVIEW_CSS,
        "Previewer": PREVIEW_CSS,
        "MultiCardPreviewer": PREVIEW_CSS,
        "AddCards": PREVIEW_CSS,
        "Editor": EDITOR_PAGE_CSS,
        "NewEditor": EDITOR_PAGE_CSS,
    }.get(name, "")
    if style == "classic" and name == "DeckBrowser":
        extra = CLASSIC_DECKBROWSER_CSS
    if not extra:
        return IOS_VARS + NO_DRAG_CSS

    if name == "DeckBrowser":
        extra += DECK_SELECT_CSS
    if name in ("DeckBrowser", "Overview"):
        extra += MF_COMPAT_CSS + LB_COMPAT_CSS
    if name in ("Reviewer", "Previewer", "MultiCardPreviewer", "CardLayout", "AddCards"):
        extra += DICT_POPUP_CSS

    layers = ""
    if wu and name in ("Reviewer", "ReviewerBottomBar", "DeckBrowser", "Overview"):
        layers = wallpaper_layer_css(conf, wu, viewport=(name == "DeckBrowser"))

    # Untuk reviewer + bottom bar: wallpaper digambar penuh satu layar lalu disambung antar webview.
    _preblur = "wallpaper_blur" in (wu or "")
    if name == "Reviewer" and wu:
        extra += _reviewer_wallpaper_css(conf, bottom=False, preblurred=_preblur)
    if name == "ReviewerBottomBar" and wu:
        extra += _reviewer_wallpaper_css(conf, bottom=True, preblurred=_preblur)
    if name == "Overview" and wu:
        extra += _overview_wallpaper_readability_css()
    return base + layers + extra


# ============================================================
# Statistics page (SvelteKit /graphs) - iOS style
# ============================================================

STATS_PAGE_CSS = """
html.ml-stats, html.ml-stats:root {
  --ml-bg: #f2f2f7;
  --ml-card: #ffffff;
  --ml-card2: #ececf2;
  --ml-bar: #ffffff;
  --ml-text: #000000;
  --ml-muted: rgba(60, 60, 67, .60);
  --ml-faint: rgba(60, 60, 67, .32);
  --ml-sep: rgba(60, 60, 67, .20);
  --ml-fill: rgba(118, 118, 128, .12);
  --ml-blue: #007aff;
  --ml-green: #34c759;
  --ml-red: #ff3b30;
  --ml-orange: #ff9500;
  --canvas: var(--ml-bg) !important;
  --canvas-elevated: var(--ml-card) !important;
  --canvas-inset: #ffffff !important;
  --canvas-code: #ffffff !important;
  --canvas-glass: rgba(255, 255, 255, .85) !important;
  --fg: var(--ml-text) !important;
  --fg-subtle: var(--ml-muted) !important;
  --fg-faint: var(--ml-faint) !important;
  --fg-link: var(--ml-blue) !important;
  --border: var(--ml-sep) !important;
  --border-subtle: var(--ml-sep) !important;
  --border-focus: var(--ml-blue) !important;
  --accent-card: var(--ml-blue) !important;
  --accent-note: var(--ml-blue) !important;
  --button-bg: var(--ml-card2) !important;
  --fill: var(--ml-fill) !important;
  --state-new: var(--ml-blue) !important;
  --state-learn: var(--ml-red) !important;
  --state-review: var(--ml-green) !important;
  --border-radius-medium: 18px !important;
  --border-radius: 12px !important;
  color-scheme: light;
  background: var(--ml-bg) !important;
}
html.ml-stats.ml-dark, html.ml-stats.ml-dark:root {
  --ml-bg: #000000;
  --ml-card: #1c1c1e;
  --ml-card2: #2c2c2e;
  --ml-bar: #1c1c1e;
  --ml-text: #ffffff;
  --ml-muted: rgba(235, 235, 245, .62);
  --ml-faint: rgba(235, 235, 245, .32);
  --ml-sep: rgba(84, 84, 88, .55);
  --ml-fill: rgba(118, 118, 128, .24);
  --ml-blue: #0a84ff;
  --ml-green: #30d158;
  --ml-red: #ff453a;
  --ml-orange: #ff9f0a;
  --canvas-inset: #2c2c2e !important;
  --canvas-code: #2c2c2e !important;
  --canvas-glass: rgba(28, 28, 30, .88) !important;
  color-scheme: dark;
  background: var(--ml-bg) !important;
}
html.ml-stats body {
  margin: 0 !important;
  padding: 0 !important;
  background: var(--ml-bg) !important;
  color: var(--ml-text) !important;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "Helvetica Neue", system-ui, sans-serif !important;
  -webkit-font-smoothing: antialiased;
  overflow-x: hidden !important;
}
html.ml-stats .range-box {
  display: flex !important;
  flex-direction: column !important;
  align-items: stretch !important;
  gap: 6px !important;
  width: 100% !important;
  box-sizing: border-box !important;
  padding: 8px 12px 8px !important;
  background: var(--ml-bg) !important;
  color: var(--ml-text) !important;
  border-bottom: 0.5px solid var(--ml-sep) !important;
}
html.ml-stats .range-box .spin { display: none !important; }
html.ml-stats .range-box > div:not(.spin):not(.ml-deck-row) {
  display: flex !important;
  flex-wrap: wrap !important;
  justify-content: stretch !important;
  align-items: center !important;
  gap: 6px !important;
  width: 100% !important;
  box-sizing: border-box !important;
}
html.ml-stats .range-box > div:not(.spin):not(.ml-deck-row) > * {
  padding-left: 0 !important;
  padding-right: 0 !important;
}
html.ml-stats .range-box #statisticsSearchText { display: none !important; }
html.ml-stats .range-box .ml-deck-row {
  order: -1 !important;
  display: flex !important;
  align-items: center !important;
  gap: 8px !important;
  width: 100% !important;
  margin: 0 !important;
  padding: 0 !important;
  box-sizing: border-box !important;
}
html.ml-stats .range-box .ml-deck-label {
  flex: 0 0 auto !important;
  color: var(--ml-text) !important;
  font-family: inherit !important;
  font-size: 13px !important;
  font-weight: 600 !important;
  line-height: 1.2 !important;
  white-space: nowrap !important;
}
html.ml-stats .range-box .ml-deck-btn {
  flex: 1 1 auto !important;
  min-width: 0 !important;
  height: 34px !important;
  display: block !important;
  box-sizing: border-box !important;
  padding: 0 10px !important;
  border-radius: 9px !important;
  border: 1px solid var(--ml-sep) !important;
  background: var(--ml-card) !important;
  color: var(--ml-text) !important;
  font-family: inherit !important;
  font-size: 13.5px !important;
  font-weight: 500 !important;
  line-height: 34px !important;
  text-align: left !important;
  white-space: nowrap !important;
  overflow: hidden !important;
  text-overflow: ellipsis !important;
  -webkit-appearance: none !important;
  appearance: none !important;
  cursor: pointer !important;
}
html.ml-stats .range-box .ml-deck-btn:active { opacity: .68 !important; }
html.ml-stats .range-box label {
  position: relative;
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  flex: 1 1 0 !important;
  min-width: 0 !important;
  min-height: 32px !important;
  padding: 4px 6px !important;
  border-radius: 9px !important;
  background: var(--ml-card) !important;
  color: var(--ml-text) !important;
  font-size: 12.5px !important;
  font-weight: 600 !important;
  line-height: 1.15 !important;
  box-sizing: border-box !important;
  border: 1px solid var(--ml-sep) !important;
}
html.ml-stats .range-box label input[type="radio"] {
  position: absolute !important;
  opacity: 0 !important;
  width: 1px !important;
  height: 1px !important;
  margin: 0 !important;
  pointer-events: none !important;
}
html.ml-stats .range-box label.ml-on {
  background: var(--ml-blue) !important;
  border-color: var(--ml-blue) !important;
  color: #ffffff !important;
  box-shadow: 0 1px 4px rgba(10, 132, 255, .20) !important;
}
html.ml-stats .range-box #statisticsSearchText {
  order: 9;
  flex: 1 1 100% !important;
  width: 100% !important;
  max-width: 100% !important;
  min-width: 0 !important;
  height: 40px !important;
  box-sizing: border-box !important;
  padding: 0 12px !important;
  border-radius: 11px !important;
  border: 1px solid var(--ml-sep) !important;
  background: var(--ml-card) !important;
  color: var(--ml-text) !important;
  font-family: inherit !important;
  font-size: 14px !important;
  font-weight: 500 !important;
  outline: none !important;
}
html.ml-stats .range-box #statisticsSearchText:focus {
  border-color: var(--ml-blue) !important;
  box-shadow: 0 0 0 3px rgba(10, 132, 255, .18) !important;
}
html.ml-stats .range-box #statisticsSearchText::placeholder { color: var(--ml-muted) !important; }
html.ml-stats .range-box-pad { height: 10px !important; }
html.ml-stats .graphs-container {
  display: flex !important;
  flex-direction: column !important;
  gap: 12px !important;
  width: auto !important;
  max-width: 760px !important;
  margin: 10px 12px 0 12px !important;
  padding: 0 0 calc(24px + var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px))) 0 !important;
  box-sizing: border-box !important;
  font-size: 14px !important;
}
html.ml-stats .graphs-container > * { width: 100% !important; min-width: 0 !important; }
html.ml-stats .container {
  width: 100% !important;
  box-sizing: border-box !important;
  background: var(--ml-card) !important;
  color: var(--ml-text) !important;
  border: 1px solid var(--ml-sep) !important;
  border-radius: 18px !important;
  padding: 16px 14px 14px 14px !important;
  margin: 0 !important;
  box-shadow: none !important;
  overflow: hidden !important;
}
html.ml-stats .container h1 {
  margin: 0 0 10px 0 !important;
  padding: 0 0 9px 0 !important;
  border-bottom: 0.5px solid var(--ml-sep) !important;
  color: var(--ml-text) !important;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Display", "SF Pro Text", "Helvetica Neue", system-ui, sans-serif !important;
  font-size: 23px !important;
  font-weight: 700 !important;
  line-height: 1.2 !important;
  letter-spacing: -.3px !important;
}
html.ml-stats .help-badge { display: none !important; }
html.ml-stats .subtitle {
  color: var(--ml-muted) !important;
  font-size: 13.5px !important;
  line-height: 1.4 !important;
  margin-bottom: 10px !important;
  text-align: center !important;
}
html.ml-stats .graph svg {
  display: block !important;
  width: 100% !important;
  max-width: 100% !important;
  height: auto !important;
  margin: 6px auto 4px auto !important;
}
html.ml-stats .graph .tick text { fill: var(--ml-muted) !important; opacity: 1 !important; }
html.ml-stats .graph .legend {
  color: var(--ml-text) !important;
  font-size: 14px !important;
  line-height: 1.6 !important;
  text-align: center !important;
}
html.ml-stats .container label {
  display: inline-flex !important;
  align-items: center !important;
  justify-content: center !important;
  gap: 4px !important;
  min-height: 32px !important;
  padding: 5px 8px !important;
  margin: 0 !important;
  border-radius: 999px !important;
  background: var(--ml-fill) !important;
  color: var(--ml-text) !important;
  font-size: 12px !important;
  font-weight: 600 !important;
  line-height: 1.15 !important;
  box-sizing: border-box !important;
  accent-color: var(--ml-blue);
}
html.ml-stats .container label.ml-on {
  background: var(--ml-blue) !important;
  color: #ffffff !important;
}
html.ml-stats .container label input[type="radio"] {
  position: absolute !important;
  opacity: 0 !important;
  width: 1px !important;
  height: 1px !important;
  margin: 0 !important;
  pointer-events: none !important;
}
html.ml-stats .container label input[type="checkbox"] {
  width: 16px !important;
  height: 16px !important;
  margin: 0 !important;
  accent-color: #ffffff !important;
}
html.ml-stats .container label:not(.ml-on) input[type="checkbox"] { accent-color: var(--ml-blue) !important; }
html.ml-stats .container .graph > div {
  display: flex !important;
  flex-wrap: wrap !important;
  justify-content: center !important;
  align-items: center !important;
  gap: 5px 6px !important;
  margin-bottom: 6px !important;
}
html.ml-stats .container table {
  width: 100% !important;
  margin: 10px auto 2px auto !important;
  color: var(--ml-text) !important;
  font-size: 14px !important;
  line-height: 1.45 !important;
  border: none !important;
}
html.ml-stats .container table td {
  padding: 3px 4px !important;
  color: var(--ml-text) !important;
  border: none !important;
}
html.ml-stats .container table td:first-child { color: var(--ml-muted) !important; }
html.ml-stats button {
  font-family: inherit !important;
  border-radius: 12px !important;
}
html.ml-stats .spacer { height: 8px !important; }
html.ml-stats ::-webkit-scrollbar { width: 0 !important; height: 0 !important; display: none !important; }
"""

STATS_PAGE_JS_TEMPLATE = r"""
(function(){
  try {
    var MODE = __MODE__;
    var DARK_DEFAULT = __DARK_DEFAULT__;
    var CSS = __CSS__;
    var DECK_NAME = __DECK_NAME__;
    var mq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
    var curMode = MODE;
    function isDark(){
      if (curMode === 'dark') return true;
      if (curMode === 'light') return false;
      return mq ? mq.matches : DARK_DEFAULT;
    }
    function ensureStyle(){
      var h = document.documentElement;
      if (!h) return;
      h.classList.add('ml-stats');
      if (!document.getElementById('ml-stats-style')) {
        var st = document.createElement('style');
        st.id = 'ml-stats-style';
        st.textContent = CSS;
        (document.head || h).appendChild(st);
      }
    }
    function syncLabels(){
      try {
        var labels = document.querySelectorAll('.range-box label, .container label, .graphs-container label');
        for (var i = 0; i < labels.length; i++) {
          var inp = labels[i].querySelector('input');
          if (inp) labels[i].classList.toggle('ml-on', !!inp.checked);
        }
      } catch (e) {}
    }
    function syncDeckRow(){
      try {
        var rb = document.querySelector('.range-box');
        if (!rb) return;
        var search = document.getElementById('statisticsSearchText');
        if (search) search.style.display = 'none';
        var oldRows = document.querySelectorAll('.range-box .ml-deck-row');
        for (var k = 1; k < oldRows.length; k++) {
          try { oldRows[k].remove(); } catch (e) {}
        }
        var row = document.getElementById('ml-stats-deck-row');
        if (!row) {
          row = document.createElement('div');
          row.id = 'ml-stats-deck-row';
          row.className = 'ml-deck-row';
          var lab = document.createElement('span');
          lab.className = 'ml-deck-label';
          lab.textContent = 'Deck';
          var btn = document.createElement('button');
          btn.type = 'button';
          btn.id = 'ml-stats-deck-btn';
          btn.className = 'ml-deck-btn';
          btn.addEventListener('click', function (ev) {
            try { ev.preventDefault(); ev.stopPropagation(); } catch (e) {}
            try { if (window.pycmd) pycmd('ml_stats_pick_deck'); } catch (e) {}
          });
          row.appendChild(lab);
          row.appendChild(btn);
          rb.insertBefore(row, rb.firstChild);
        } else if (rb.firstChild !== row) {
          rb.insertBefore(row, rb.firstChild);
        }
        var b = document.getElementById('ml-stats-deck-btn');
        if (b) b.textContent = DECK_NAME || 'Deck';
      } catch (e) {}
    }
    function applyTheme(){
      ensureStyle();
      var d = isDark();
      var h = document.documentElement;
      h.classList.toggle('ml-dark', !!d);
      h.classList.toggle('ml-light', !d);
      try { h.classList.toggle('night-mode', !!d); } catch (e) {}
      try { h.style.colorScheme = d ? 'dark' : 'light'; } catch (e) {}
      syncLabels();
      syncDeckRow();
    }
    window.__mlApplyThemeMode = function(m){ curMode = m || 'system'; applyTheme(); };
    function boot(){
      applyTheme();
      document.addEventListener('change', function(){ setTimeout(syncLabels, 0); }, true);
      document.addEventListener('click', function(){ setTimeout(syncLabels, 40); }, true);
      if (mq) {
        try {
          var onMq = function(){ if (curMode === 'system') applyTheme(); };
          if (mq.addEventListener) mq.addEventListener('change', onMq);
          else if (mq.addListener) mq.addListener(onMq);
        } catch (e) {}
      }
      var tries = 0;
      var iv = setInterval(function(){
        applyTheme();
        if (++tries > 30) clearInterval(iv);
      }, 300);
      setInterval(function(){ syncDeckRow(); }, 500);
      var pendingApply = false;
      function scheduleApply(){
        var h = document.documentElement;
        var need = !document.getElementById('ml-stats-style') || (!h.classList.contains('ml-dark') && !h.classList.contains('ml-light')) || (h.classList.contains('night-mode') !== isDark());
        if (!need) { syncLabels(); return; }
        if (pendingApply) return;
        pendingApply = true;
        setTimeout(function(){ pendingApply = false; applyTheme(); }, 120);
      }
      try {
        var mo = new MutationObserver(function(){ scheduleApply(); });
        mo.observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
      } catch (e) {}
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
    else boot();
  } catch (e) {}
})();
"""


def _stats_deck_name():
    try:
        for w in QApplication.topLevelWidgets():
            if type(w).__name__ == "NewDeckStats" and w.isVisible():
                dc = getattr(w, "deck_chooser", None)
                if dc is not None:
                    nm = dc.selected_deck_name()
                    if nm:
                        return nm
    except Exception:
        pass
    try:
        d = mw.col.decks.current()
        if d:
            return d.get("name") or ""
    except Exception:
        pass
    return ""


def stats_page_js():
    mode = get_conf().get("theme_mode", "system")
    if mode not in ("system", "light", "dark"):
        mode = "system"
    return (
        STATS_PAGE_JS_TEMPLATE
        .replace("__MODE__", json.dumps(mode))
        .replace("__DARK_DEFAULT__", "true" if system_is_dark() else "false")
        .replace("__CSS__", json.dumps(STATS_PAGE_CSS))
        .replace("__DECK_NAME__", json.dumps(_stats_deck_name()))
    )


def _stats_early_js():
    mode = get_conf().get("theme_mode", "system")
    if mode not in ("system", "light", "dark"):
        mode = "system"
    return (
        r"""
(function(){
  try {
    if (window.__mlStatsEarly) return;
    window.__mlStatsEarly = true;
    var MODE = __MODE__;
    var DARK_DEFAULT = __DARK_DEFAULT__;
    var CSS = __CSS__;
    function isDark(){
      if (MODE === 'dark') return true;
      if (MODE === 'light') return false;
      try {
        var mq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
        return mq ? mq.matches : DARK_DEFAULT;
      } catch (e) { return DARK_DEFAULT; }
    }
    function apply(){
      try {
        var h = document.documentElement;
        if (!h) return;
        h.classList.add('ml-stats');
        var d = isDark();
        h.classList.toggle('ml-dark', !!d);
        h.classList.toggle('ml-light', !d);
        try { h.style.colorScheme = d ? 'dark' : 'light'; } catch (e) {}
        try { h.style.background = d ? '#000000' : '#f2f2f7'; } catch (e) {}
        if (!document.getElementById('ml-stats-style')) {
          var st = document.createElement('style');
          st.id = 'ml-stats-style';
          st.textContent = CSS;
          (document.head || h).appendChild(st);
        }
      } catch (e) {}
    }
    apply();
    if (!document.documentElement || !document.head) {
      try { document.addEventListener('readystatechange', apply, true); } catch (e) {}
      try { document.addEventListener('DOMContentLoaded', apply, true); } catch (e) {}
      try {
        var mo = new MutationObserver(function(){ apply(); if (document.head && document.getElementById('ml-stats-style')) { try { mo.disconnect(); } catch (e) {} } });
        mo.observe(document, { childList: true, subtree: true });
        setTimeout(function(){ try { mo.disconnect(); } catch (e) {} }, 2500);
      } catch (e) {}
    }
  } catch (e) {}
})();
""".replace("__MODE__", json.dumps(mode))
        .replace("__DARK_DEFAULT__", "true" if system_is_dark() else "false")
        .replace("__CSS__", json.dumps(STATS_PAGE_CSS))
    )


# ============================================================
# Congrats page (SvelteKit /congrats) - deck selesai / kosong
# ============================================================

CONGRATS_PAGE_CSS = """
html.ml-congrats, html.ml-congrats:root {
  --ml-bg: #f2f2f7;
  --ml-card: #ffffff;
  --ml-text: #000000;
  --ml-muted: rgba(60, 60, 67, .60);
  --ml-sep: rgba(60, 60, 67, .18);
  --ml-fill: rgba(118, 118, 128, .12);
  --ml-blue: #007aff;
  background: var(--ml-bg) !important;
  min-height: 100% !important;
}
html.ml-congrats.ml-dark, html.ml-congrats.ml-dark:root {
  --ml-bg: #000000;
  --ml-card: #1c1c1e;
  --ml-text: #ffffff;
  --ml-muted: rgba(235, 235, 245, .62);
  --ml-sep: rgba(84, 84, 88, .55);
  --ml-fill: rgba(120, 120, 128, .24);
  --ml-blue: #0a84ff;
  background: var(--ml-bg) !important;
}
html.ml-congrats body {
  margin: 0 !important;
  padding: 0 !important;
  min-height: 100vh !important;
  background: var(--ml-bg) !important;
  color: var(--ml-text) !important;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "Helvetica Neue", "Segoe UI", system-ui, sans-serif !important;
  text-align: left !important;
  -webkit-font-smoothing: antialiased;
  overflow-x: hidden !important;
  -webkit-tap-highlight-color: transparent !important;
}
html.ml-congrats .container {
  width: 100% !important;
  max-width: 520px !important;
  margin: 0 auto !important;
  padding: calc(72px + env(safe-area-inset-top, 0px)) 14px calc(26px + env(safe-area-inset-bottom, 0px)) 14px !important;
  box-sizing: border-box !important;
  display: block !important;
}
html.ml-congrats .col {
  width: 100% !important;
  max-width: 100% !important;
  margin: 0 !important;
  padding: 0 !important;
  display: block !important;
}
html.ml-congrats .congrats {
  display: block !important;
  width: 100% !important;
  box-sizing: border-box !important;
  background: var(--ml-card) !important;
  color: var(--ml-text) !important;
  border: 1px solid var(--ml-sep) !important;
  border-radius: 20px !important;
  padding: 20px 18px 16px 18px !important;
  box-shadow: 0 10px 32px rgba(0, 0, 0, .16) !important;
  text-align: left !important;
}
html.ml-dark.ml-congrats .congrats {
  background: rgba(28, 28, 30, .94) !important;
  box-shadow: 0 12px 40px rgba(0, 0, 0, .48) !important;
}
html.ml-congrats .congrats h1 {
  font-family: inherit !important;
  font-size: 23px !important;
  line-height: 1.28 !important;
  font-weight: 800 !important;
  letter-spacing: -.3px !important;
  color: var(--ml-text) !important;
  margin: 0 0 13px 0 !important;
  padding: 0 !important;
  text-align: left !important;
  white-space: normal !important;
}
html.ml-congrats .congrats p {
  font-family: inherit !important;
  font-size: 15.5px !important;
  line-height: 1.55 !important;
  font-weight: 400 !important;
  color: var(--ml-text) !important;
  opacity: .9 !important;
  margin: 0 0 11px 0 !important;
  padding: 0 !important;
  text-align: left !important;
}
html.ml-congrats .congrats p:empty { display: none !important; }
html.ml-congrats .congrats a {
  color: var(--ml-blue) !important;
  font-weight: 650 !important;
  text-decoration: none !important;
}
html.ml-congrats .congrats a:active { opacity: .6 !important; }
html.ml-congrats #ml-congrats-nav {
  position: fixed !important;
  top: calc(8px + env(safe-area-inset-top, 0px)) !important;
  left: 10px !important;
  right: 10px !important;
  width: auto !important;
  max-width: 500px !important;
  margin: 0 auto !important;
  z-index: 99999 !important;
  text-align: left !important;
}
html.ml-congrats #ml-congrats-nav button {
  font-size: 15px !important;
  padding: 12px 4px !important;
}
@media (max-width: 380px) {
  html.ml-congrats #ml-congrats-nav button { font-size: 13px !important; padding: 10px 2px !important; }
}
"""


def congrats_page_js():
    conf = get_conf()
    mode = conf.get("theme_mode", "system")
    if mode not in ("system", "light", "dark"):
        mode = "system"
    css = IOS_VARS + IOS_PILLBAR_CSS + CONGRATS_PAGE_CSS
    try:
        wu = wallpaper_url(conf, "overview")
    except Exception:
        wu = ""
    if wu:
        try:
            dim = max(0, min(90, int(conf.get("dim", 35) or 0))) / 100.0
        except Exception:
            dim = 0.35
        rgba = f"rgba(0, 0, 0, {dim:.2f})"
        css += (
            "html.ml-congrats body { background: linear-gradient(" + rgba + "," + rgba + "), "
            "url(" + json.dumps(wu) + ") center center / cover no-repeat fixed !important; }"
        )
    return (
        r"""
(function(){
  try {
    var MODE = __MODE__;
    var DARK_DEFAULT = __DARK_DEFAULT__;
    var CSS = __CSS__;
    function isDark(){
      if (MODE === 'dark') return true;
      if (MODE === 'light') return false;
      try {
        var mq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
        return mq ? mq.matches : DARK_DEFAULT;
      } catch (e) { return DARK_DEFAULT; }
    }
    function applyTheme(){
      try {
        var h = document.documentElement;
        if (!h) return;
        h.classList.add('ml-congrats');
        var d = isDark();
        h.classList.toggle('ml-dark', !!d);
        h.classList.toggle('ml-light', !d);
        try { h.style.colorScheme = d ? 'dark' : 'light'; } catch (e) {}
      } catch (e) {}
    }
    function injectStyle(){
      try {
        if (document.getElementById('ml-congrats-style')) return;
        var st = document.createElement('style');
        st.id = 'ml-congrats-style';
        st.textContent = CSS;
        (document.head || document.documentElement).appendChild(st);
      } catch (e) {}
    }
    function makeNav(){
      try {
        if (!document.body || document.getElementById('ml-congrats-nav')) return;
        var nav = document.createElement('div');
        nav.id = 'ml-congrats-nav';
        nav.className = 'ml-ios-pillbar';
        var items = [
          ['Decks', 'decks'],
          ['Add', 'add'],
          ['Edit', 'edit'],
          ['Browse', 'browse'],
          ['Stats', 'stats']
        ];
        for (var i = 0; i < items.length; i++) {
          (function(label, action){
            var b = document.createElement('button');
            b.type = 'button';
            b.textContent = label;
            b.setAttribute('data-nav', action);
            b.addEventListener('click', function (e) {
              try { e.preventDefault(); e.stopPropagation(); } catch (err) {}
              try { if (window.pycmd) pycmd('ml_nav:' + action); } catch (err) {}
            });
            nav.appendChild(b);
          })(items[i][0], items[i][1]);
        }
        document.body.insertBefore(nav, document.body.firstChild);
      } catch (e) {}
    }
    function run(){ applyTheme(); injectStyle(); makeNav(); }
    run();
    try { document.addEventListener('DOMContentLoaded', run, { once: true }); } catch (e) {}
    try { window.addEventListener('load', run, { once: true }); } catch (e) {}
    try {
      var mo = new MutationObserver(function(){
        injectStyle();
        makeNav();
        if (document.getElementById('ml-congrats-nav')) {
          try { mo.disconnect(); } catch (e) {}
        }
      });
      mo.observe(document.documentElement || document, { childList: true, subtree: true });
      setTimeout(function(){ try { mo.disconnect(); } catch (e) {} run(); }, 3500);
    } catch (e) {}
    window.__mlCongratsApplyTheme = applyTheme;
    window.__mlApplyThemeMode = function(m){ MODE = m || 'system'; applyTheme(); };
    // Swipe dari tepi kiri = kembali ke daftar deck.
    try {
      if (!window.__mlCongratsSwipe) {
        window.__mlCongratsSwipe = true;
        var sx = 0, sy = 0, st = 0, tr = false;
        document.addEventListener('touchstart', function (e) {
          try {
            if (!e.touches || e.touches.length !== 1) return;
            var t = e.touches[0];
            if (t.clientX > 38) { tr = false; return; }
            tr = true; sx = t.clientX; sy = t.clientY; st = Date.now();
          } catch (err) { tr = false; }
        }, { passive: true, capture: true });
        document.addEventListener('touchend', function (e) {
          try {
            if (!tr) return;
            tr = false;
            if (Date.now() - st > 900) return;
            var t = e.changedTouches && e.changedTouches[0];
            if (!t) return;
            var dx = t.clientX - sx, dy = t.clientY - sy;
            if (dx > 65 && Math.abs(dy) < 65 && Math.abs(dx) > Math.abs(dy) * 1.4) {
              try { if (window.pycmd) pycmd('ml_back'); } catch (err) {}
            }
          } catch (err) {}
        }, { passive: true, capture: true });
      }
    } catch (e) {}
  } catch (e) {}
})();
""".replace("__MODE__", json.dumps(mode))
        .replace("__DARK_DEFAULT__", "true" if system_is_dark() else "false")
        .replace("__CSS__", json.dumps(css))
    )

# ============================================================
# Editor page (SvelteKit /editor) - iOS style
# ============================================================

EDITOR_PAGE_CSS = """
html.ml-editor, html.ml-editor:root {
  --ml-bg: #f2f2f7;
  --ml-card: #ffffff;
  --ml-card2: #f7f7fa;
  --ml-bar: #f9f9f9;
  --ml-text: #000000;
  --ml-muted: rgba(60, 60, 67, .60);
  --ml-sep: rgba(60, 60, 67, .22);
  --ml-fill: rgba(118, 118, 128, .12);
  --ml-blue: #007aff;
  --canvas: var(--ml-bg) !important;
  --canvas-elevated: var(--ml-card) !important;
  --canvas-inset: #ffffff !important;
  --canvas-code: #ffffff !important;
  --fg: var(--ml-text) !important;
  --fg-subtle: var(--ml-muted) !important;
  --fg-link: var(--ml-blue) !important;
  --border: var(--ml-sep) !important;
  --border-subtle: var(--ml-sep) !important;
  --border-focus: var(--ml-blue) !important;
  --accent-card: var(--ml-blue) !important;
  --accent-note: var(--ml-blue) !important;
  --button-bg: var(--ml-fill) !important;
  --fill: var(--ml-fill) !important;
  --border-radius: 12px !important;
  color-scheme: light;
  background: var(--ml-bg) !important;
  height: 100% !important;
}
html.ml-editor.ml-dark, html.ml-editor.ml-dark:root {
  --ml-bg: #000000;
  --ml-card: #1c1c1e;
  --ml-card2: #2c2c2e;
  --ml-bar: #1c1c1e;
  --ml-text: #ffffff;
  --ml-muted: rgba(235, 235, 245, .62);
  --ml-sep: rgba(84, 84, 88, .55);
  --ml-fill: rgba(118, 118, 128, .24);
  --ml-blue: #0a84ff;
  --canvas-inset: #2c2c2e !important;
  --canvas-code: #2c2c2e !important;
  color-scheme: dark;
  background: var(--ml-bg) !important;
}
html.ml-editor body {
  height: 100% !important;
  margin: 0 !important;
  padding: 0 !important;
  background: var(--ml-bg) !important;
  color: var(--ml-text) !important;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "Helvetica Neue", system-ui, sans-serif !important;
  -webkit-font-smoothing: antialiased;
  overflow: hidden !important;
}
html.ml-editor .note-editor {
  background: var(--ml-bg) !important;
  color: var(--ml-text) !important;
  font-family: inherit !important;
  height: 100vh !important;
}
html.ml-editor .editor-toolbar {
  background: var(--ml-bar) !important;
  border-bottom: 0.5px solid var(--ml-sep) !important;
  padding: 4px 6px 4px 6px !important;
  margin: 0 !important;
  overflow: hidden !important;
  box-sizing: border-box !important;
  width: 100% !important;
  flex: 0 0 auto !important;
}
html.ml-editor .editor-toolbar .button-toolbar {
  display: flex !important;
  flex-wrap: wrap !important;
  align-items: center !important;
  gap: 3px !important;
  padding-left: 0 !important;
  width: 100% !important;
  min-width: 0 !important;
  box-sizing: border-box !important;
}
html.ml-editor .editor-toolbar .button-group {
  display: inline-flex !important;
  flex-wrap: nowrap !important;
  align-items: center !important;
  gap: 3px !important;
  margin: 0 !important;
}
html.ml-editor .editor-toolbar button,
html.ml-editor .editor-toolbar .icon-button,
html.ml-editor .editor-toolbar [role="button"] {
  min-height: 26px !important;
  height: 26px !important;
  padding: 0 5px !important;
  border-radius: 7px !important;
  background: var(--ml-fill) !important;
  color: var(--ml-text) !important;
  border: none !important;
  box-shadow: none !important;
  font-family: inherit !important;
  font-size: 10.5px !important;
  font-weight: 600 !important;
  line-height: 1 !important;
  white-space: nowrap !important;
}
html.ml-editor .editor-toolbar .icon-button {
  min-width: 26px !important;
  padding: 0 !important;
}
html.ml-editor .editor-toolbar button:active,
html.ml-editor .editor-toolbar .icon-button:active {
  background: var(--ml-blue) !important;
  color: #fff !important;
}
html.ml-editor .editor-toolbar img {
  max-height: 16px !important;
  width: auto !important;
}
html.ml-editor .scroll-area-relative {
  flex: 1 1 auto !important;
  min-height: 90px !important;
  overflow-y: auto !important;
  overscroll-behavior: contain !important;
  touch-action: pan-y !important;
  -webkit-overflow-scrolling: touch !important;
}
html.ml-editor .fields {
  margin-top: 6px !important;
  padding: 0 8px 10px 8px !important;
  gap: 8px !important;
  box-sizing: border-box !important;
}
html.ml-editor .field-container {
  background: var(--ml-card) !important;
  border-radius: 16px !important;
  border: 1px solid var(--ml-sep) !important;
  overflow: hidden !important;
  box-shadow: none !important;
}
html.ml-editor .label-container {
  background: var(--ml-card) !important;
  padding: 6px 10px 4px 10px !important;
  border-top-left-radius: 16px !important;
  border-top-right-radius: 16px !important;
  position: static !important;
}
html.ml-editor .label-container .label-name,
html.ml-editor .label-container .label-name span,
html.ml-editor .label-container > span:not(.collapse-label) {
  color: var(--ml-muted) !important;
  font-family: inherit !important;
  font-size: 12.5px !important;
  font-weight: 700 !important;
  letter-spacing: .25px !important;
  text-transform: uppercase !important;
}
html.ml-editor .label-container .collapse-label {
  color: var(--ml-muted) !important;
}
html.ml-editor .editor-field {
  margin: 0 6px 6px 6px !important;
  border-radius: 10px !important;
  border: 1px solid transparent !important;
  background: var(--ml-card2) !important;
  box-shadow: none !important;
  min-height: 44px !important;
  overflow: hidden !important;
}
html.ml-editor .editor-field:focus-within {
  border-color: var(--ml-blue) !important;
  outline: none !important;
  box-shadow: 0 0 0 3px rgba(10, 132, 255, .18) !important;
}
html.ml-editor .editing-area { background: transparent !important; }
html.ml-editor .rich-text-input,
html.ml-editor .plain-text-input,
html.ml-editor .rich-text-editable,
html.ml-editor .plain-text-input textarea,
html.ml-editor .code-mirror {
  color: var(--ml-text) !important;
  font-family: inherit !important;
  font-size: 17px !important;
  line-height: 1.45 !important;
  background: transparent !important;
  padding: 12px !important;
  min-height: 48px !important;
  box-sizing: border-box !important;
  caret-color: var(--ml-blue) !important;
}
html.ml-editor .tag-editor,
html.ml-editor .tags,
html.ml-editor .tag-list {
  background: var(--ml-card) !important;
  border-radius: 12px !important;
  padding: 4px 8px !important;
  margin: 0 8px 6px 8px !important;
  color: var(--ml-text) !important;
  font-size: 13px !important;
  min-height: 34px !important;
  box-sizing: border-box !important;
}
html.ml-editor .collapsible {
  flex: 0 0 auto !important;
}
html.ml-editor .collapse-label {
  padding: 2px 8px !important;
  min-height: 0 !important;
  line-height: 1.2 !important;
  font-size: 12px !important;
}
html.ml-editor .badge {
  border-radius: 999px !important;
}
html.ml-editor ::-webkit-scrollbar { width: 0 !important; height: 0 !important; display: none !important; }
"""

EDITOR_PAGE_JS_TEMPLATE = r"""
(function(){
  try {
    var MODE = __MODE__;
    var DARK_DEFAULT = __DARK_DEFAULT__;
    var CSS = __CSS__;
    var mq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
    var curMode = MODE;
    function isDark(){
      if (curMode === 'dark') return true;
      if (curMode === 'light') return false;
      return mq ? mq.matches : DARK_DEFAULT;
    }
    function ensureStyle(){
      var h = document.documentElement;
      if (!h) return;
      h.classList.add('ml-editor');
      if (!document.getElementById('ml-editor-style')) {
        var st = document.createElement('style');
        st.id = 'ml-editor-style';
        st.textContent = CSS;
        (document.head || h).appendChild(st);
      }
    }
    function applyTheme(){
      ensureStyle();
      var d = isDark();
      var h = document.documentElement;
      h.classList.toggle('ml-dark', !!d);
      h.classList.toggle('ml-light', !d);
      try { h.classList.toggle('night-mode', !!d); } catch (e) {}
      try { h.style.colorScheme = d ? 'dark' : 'light'; } catch (e) {}
    }
    window.__mlApplyThemeMode = function(m){ curMode = m || 'system'; applyTheme(); };
    function boot(){
      applyTheme();
      if (mq) {
        try {
          var onMq = function(){ if (curMode === 'system') applyTheme(); };
          if (mq.addEventListener) mq.addEventListener('change', onMq);
          else if (mq.addListener) mq.addListener(onMq);
        } catch (e) {}
      }
      var tries = 0;
      var iv = setInterval(function(){
        applyTheme();
        if (++tries > 30) clearInterval(iv);
      }, 300);
      var pendingApply = false;
      function scheduleApply(){
        var h = document.documentElement;
        var need = !document.getElementById('ml-editor-style') || (!h.classList.contains('ml-dark') && !h.classList.contains('ml-light')) || (h.classList.contains('night-mode') !== isDark());
        if (!need) return;
        if (pendingApply) return;
        pendingApply = true;
        setTimeout(function(){ pendingApply = false; applyTheme(); }, 120);
      }
      try {
        var mo = new MutationObserver(function(){ scheduleApply(); });
        mo.observe(document.documentElement, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] });
      } catch (e) {}
    }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', boot);
    else boot();
  } catch (e) {}
})();
"""


def editor_page_js():
    mode = get_conf().get("theme_mode", "system")
    if mode not in ("system", "light", "dark"):
        mode = "system"
    return (
        EDITOR_PAGE_JS_TEMPLATE
        .replace("__MODE__", json.dumps(mode))
        .replace("__DARK_DEFAULT__", "true" if system_is_dark() else "false")
        .replace("__CSS__", json.dumps(EDITOR_PAGE_CSS))
    )


DECK_OPTIONS_CSS = """
html.ml-deckopt, html.ml-deckopt:root {
  --ml-bg: #f2f2f7;
  --ml-card: #ffffff;
  --ml-card2: #ececf2;
  --ml-bar: #f9f9f9;
  --ml-text: #000000;
  --ml-muted: rgba(60, 60, 67, .60);
  --ml-sep: rgba(60, 60, 67, .20);
  --ml-fill: rgba(118, 118, 128, .12);
  --ml-blue: #007aff;
  --ml-red: #ff3b30;
  --ml-green: #34c759;
  --ml-switch: #d1d1d6;
  --canvas: var(--ml-bg) !important;
  --canvas-elevated: var(--ml-card) !important;
  --canvas-inset: var(--ml-card2) !important;
  --fg: var(--ml-text) !important;
  --fg-subtle: var(--ml-muted) !important;
  --fg-faint: var(--ml-muted) !important;
  --fg-link: var(--ml-blue) !important;
  --border: var(--ml-sep) !important;
  --border-subtle: var(--ml-sep) !important;
  --border-focus: var(--ml-blue) !important;
  --accent-card: var(--ml-blue) !important;
  --button-bg: var(--ml-fill) !important;
  --fill: var(--ml-fill) !important;
  color-scheme: light;
}
html.ml-deckopt.ml-dark, html.ml-deckopt.ml-dark:root {
  --ml-bg: #000000;
  --ml-card: #1c1c1e;
  --ml-card2: #2c2c2e;
  --ml-bar: #1c1c1e;
  --ml-text: #ffffff;
  --ml-muted: rgba(235, 235, 245, .62);
  --ml-sep: rgba(84, 84, 88, .55);
  --ml-fill: rgba(118, 118, 128, .24);
  --ml-blue: #0a84ff;
  --ml-red: #ff453a;
  --ml-green: #30d158;
  --ml-switch: #3a3a3c;
  --canvas-inset: #2c2c2e !important;
  color-scheme: dark;
}
html.ml-deckopt, html.ml-deckopt body {
  background: var(--ml-bg) !important;
  color: var(--ml-text) !important;
  font-family: -apple-system, BlinkMacSystemFont, "SF Pro Text", "SF Pro Display", "Helvetica Neue", system-ui, sans-serif !important;
  margin: 0 !important;
  overflow-x: hidden !important;
  touch-action: pan-y !important;
  -webkit-text-size-adjust: 100% !important;
  -webkit-font-smoothing: antialiased;
}
html.ml-deckopt * { box-sizing: border-box; }
html.ml-deckopt ::-webkit-scrollbar { width: 0 !important; height: 0 !important; display: none !important; }
html.ml-deckopt .sticky-container {
  background: var(--ml-bar) !important;
  border-bottom: 0.5px solid var(--ml-sep) !important;
  padding: 8px 10px !important;
  position: sticky !important;
  top: 0 !important;
  z-index: 100 !important;
  box-shadow: 0 2px 10px rgba(0, 0, 0, .12) !important;
}
html.ml-deckopt .sticky-container .container {
  padding: 0 !important;
  margin: 0 !important;
  max-width: 100% !important;
}
html.ml-deckopt .button-bar {
  display: flex !important;
  align-items: center !important;
  gap: 8px !important;
  width: 100% !important;
  min-width: 0 !important;
}
html.ml-deckopt .button-bar .select-container {
  flex: 1 1 auto !important;
  min-width: 0 !important;
  max-width: none !important;
}
html.ml-deckopt .select-container .inner {
  background: var(--ml-card2) !important;
  color: var(--ml-text) !important;
  border: 1px solid var(--ml-sep) !important;
  border-radius: 12px !important;
  padding: 9px 30px 9px 12px !important;
  font-size: 16px !important;
  font-weight: 600 !important;
  min-height: 40px !important;
  display: flex !important;
  align-items: center !important;
  box-shadow: none !important;
  overflow: hidden !important;
  white-space: nowrap !important;
  text-overflow: ellipsis !important;
}
html.ml-deckopt .select-container .label,
html.ml-deckopt .select-container .suffix { color: var(--ml-text) !important; }
html.ml-deckopt .select-container .chevron { color: var(--ml-muted) !important; }
html.ml-deckopt .button-bar .save,
html.ml-deckopt .button-bar .label-button,
html.ml-deckopt .button-bar .icon-button.chevron {
  flex: 0 0 auto !important;
}
html.ml-deckopt .button-bar .d-flex {
  display: flex !important;
  align-items: center !important;
  gap: 8px !important;
  flex: 0 0 auto !important;
  min-width: 0 !important;
}
html.ml-deckopt .button-bar .label-button .save,
html.ml-deckopt .button-bar .save {
  margin: 0 !important;
}
html.ml-deckopt .button-bar .label-button,
html.ml-deckopt .button-bar .icon-button.chevron {
  height: 40px !important;
  min-height: 40px !important;
  border-radius: 12px !important;
}
html.ml-deckopt .button-bar .label-button,
html.ml-deckopt .button-bar .save button,
html.ml-deckopt button.btn-primary {
  background: var(--ml-blue) !important;
  color: #ffffff !important;
  border: none !important;
  border-radius: 12px !important;
  padding: 9px 14px !important;
  min-height: 40px !important;
  font-size: 15px !important;
  font-weight: 700 !important;
  box-shadow: 0 4px 12px rgba(10, 132, 255, .28) !important;
}
html.ml-deckopt .button-bar .icon-button.chevron {
  background: var(--ml-blue) !important;
  color: #ffffff !important;
  border: none !important;
  border-radius: 12px !important;
  min-height: 40px !important;
  min-width: 34px !important;
  box-shadow: 0 4px 12px rgba(10, 132, 255, .28) !important;
}
html.ml-deckopt .deck-options-page {
  background: transparent !important;
  color: var(--ml-text) !important;
  overflow-x: hidden !important;
  overflow-y: auto !important;
  -webkit-overflow-scrolling: touch !important;
}
html.ml-deckopt .container-columns {
  display: block !important;
  width: 100% !important;
  max-width: 720px !important;
  margin: 0 auto !important;
  padding: 12px 12px 32px 12px !important;
}
html.ml-deckopt .row-columns {
  display: flex !important;
  flex-direction: column !important;
  gap: 12px !important;
  margin: 0 !important;
  width: 100% !important;
}
html.ml-deckopt .row-columns > .col,
html.ml-deckopt .container-columns .col {
  width: 100% !important;
  max-width: 100% !important;
  flex: 0 0 auto !important;
  padding: 0 !important;
  margin: 0 !important;
}
html.ml-deckopt .row-columns .container,
html.ml-deckopt .container.svelte-zuiu8u {
  background: var(--ml-card) !important;
  color: var(--ml-text) !important;
  border: 1px solid var(--ml-sep) !important;
  border-radius: 16px !important;
  box-shadow: 0 2px 10px rgba(0, 0, 0, .08) !important;
  padding: 14px !important;
  margin: 0 0 12px 0 !important;
  width: 100% !important;
  max-width: 100% !important;
}
html.ml-deckopt .container.svelte-zuiu8u h1,
html.ml-deckopt .container h1 {
  color: var(--ml-text) !important;
  font-family: inherit !important;
  font-size: 20px !important;
  font-weight: 700 !important;
  line-height: 1.25 !important;
  margin: 0 0 10px 0 !important;
  padding-bottom: 9px !important;
  border-bottom: 0.5px solid var(--ml-sep) !important;
}
html.ml-deckopt h2, html.ml-deckopt h3, html.ml-deckopt h4, html.ml-deckopt h5 {
  color: var(--ml-text) !important;
  font-family: inherit !important;
}
html.ml-deckopt .help-badge .badge,
html.ml-deckopt button.badge {
  background: transparent !important;
  color: var(--ml-blue) !important;
  border: none !important;
  box-shadow: none !important;
  padding: 0 !important;
}
html.ml-deckopt .help-badge svg,
html.ml-deckopt .badge svg { fill: currentColor !important; }
html.ml-deckopt .item,
html.ml-deckopt .dynamically-slottable {
  color: var(--ml-text) !important;
  padding: 6px 0 !important;
}
html.ml-deckopt .setting-title,
html.ml-deckopt label,
html.ml-deckopt .form-label,
html.ml-deckopt .label {
  color: var(--ml-text) !important;
  font-family: inherit !important;
  font-size: 15px !important;
  font-weight: 500 !important;
}
html.ml-deckopt .form-text,
html.ml-deckopt .text-muted,
html.ml-deckopt small,
html.ml-deckopt .subtitle {
  color: var(--ml-muted) !important;
  font-family: inherit !important;
}
html.ml-deckopt a { color: var(--ml-blue) !important; text-decoration: none !important; }
html.ml-deckopt input[type="text"],
html.ml-deckopt input[type="number"],
html.ml-deckopt input[type="search"],
html.ml-deckopt input:not([type]),
html.ml-deckopt textarea,
html.ml-deckopt select {
  background: var(--ml-card2) !important;
  color: var(--ml-text) !important;
  border: 1px solid var(--ml-sep) !important;
  border-radius: 10px !important;
  padding: 8px 10px !important;
  min-height: 38px !important;
  font-family: inherit !important;
  font-size: 16px !important;
  font-weight: 500 !important;
  box-shadow: none !important;
  outline: none !important;
}
html.ml-deckopt input:focus,
html.ml-deckopt textarea:focus,
html.ml-deckopt select:focus {
  border-color: var(--ml-blue) !important;
  box-shadow: 0 0 0 3px rgba(10, 132, 255, .18) !important;
}
html.ml-deckopt .config-input {
  padding-right: 32px !important;
  box-sizing: border-box !important;
  max-width: 100% !important;
}
html.ml-deckopt .config-input > .revert {
  right: 0 !important;
  top: 50% !important;
  transform: translateY(-50%) !important;
  width: 26px !important;
  height: 26px !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  color: var(--ml-blue) !important;
  margin: 0 !important;
  padding: 0 !important;
  z-index: 2 !important;
}
html.ml-deckopt .spin-box {
  background: var(--ml-card2) !important;
  border: 1px solid var(--ml-sep) !important;
  border-radius: 10px !important;
  overflow: hidden !important;
  display: flex !important;
  width: 100% !important;
  align-items: stretch !important;
  min-height: 38px !important;
  height: 38px !important;
}
html.ml-deckopt .spin-box input {
  background: transparent !important;
  border: none !important;
  border-radius: 0 !important;
  box-shadow: none !important;
  min-height: 0 !important;
  height: 100% !important;
  flex: 1 1 auto !important;
  min-width: 0 !important;
  color: var(--ml-text) !important;
  font-size: 16px !important;
  font-weight: 600 !important;
  text-align: right !important;
  padding: 4px 8px !important;
}
html.ml-deckopt .spin-box .spinner {
  width: 30px !important;
  height: 100% !important;
  display: flex !important;
  align-items: center !important;
  justify-content: center !important;
  background: var(--ml-fill) !important;
  color: var(--ml-text) !important;
  border: none !important;
  cursor: pointer !important;
}
html.ml-deckopt .form-check-input {
  -webkit-appearance: none !important;
  appearance: none !important;
  width: 46px !important;
  height: 28px !important;
  min-width: 46px !important;
  border-radius: 999px !important;
  background-color: var(--ml-switch) !important;
  border: 1px solid transparent !important;
  background-image: url("data:image/svg+xml,%3csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3e%3ccircle cx='12' cy='12' r='10' fill='%23ffffff'/%3e%3c/svg%3e") !important;
  background-repeat: no-repeat !important;
  background-size: 24px 24px !important;
  background-position: left 2px center !important;
  box-shadow: 0 1px 2px rgba(0, 0, 0, .18) !important;
  transition: background-color .15s ease, background-position .15s ease !important;
  margin: 0 !important;
  padding: 0 !important;
  box-sizing: border-box !important;
  flex: 0 0 auto !important;
  cursor: pointer !important;
}
html.ml-deckopt .form-check-input:checked {
  background-color: var(--ml-blue) !important;
  border-color: var(--ml-blue) !important;
  background-position: right 2px center !important;
}
html.ml-deckopt .form-check-label { color: var(--ml-text) !important; }
html.ml-deckopt button.btn,
html.ml-deckopt .btn {
  border-radius: 10px !important;
  font-family: inherit !important;
  font-size: 14px !important;
  font-weight: 600 !important;
  box-shadow: none !important;
  border: none !important;
  padding: 8px 12px !important;
  min-height: 36px !important;
}
html.ml-deckopt button.btn-primary,
html.ml-deckopt .btn-primary {
  background: var(--ml-blue) !important;
  color: #ffffff !important;
}
html.ml-deckopt button.btn-secondary,
html.ml-deckopt .btn-secondary {
  background: var(--ml-fill) !important;
  color: var(--ml-text) !important;
}
html.ml-deckopt .icon-button,
html.ml-deckopt .chevron { color: var(--ml-muted) !important; }
html.ml-deckopt .revert { color: var(--ml-blue) !important; }
html.ml-deckopt .revert svg { fill: currentColor !important; width: 22px !important; height: 22px !important; }
html.ml-deckopt .modal-content {
  background: var(--ml-card) !important;
  color: var(--ml-text) !important;
  border: 1px solid var(--ml-sep) !important;
  border-radius: 16px !important;
  box-shadow: 0 18px 50px rgba(0, 0, 0, .45) !important;
}
html.ml-deckopt .modal-header,
html.ml-deckopt .modal-footer { border-color: var(--ml-sep) !important; }
html.ml-deckopt .modal-title { color: var(--ml-text) !important; }
html.ml-deckopt hr { border-color: var(--ml-sep) !important; background: var(--ml-sep) !important; }
html.ml-deckopt code { background: var(--ml-card2) !important; color: var(--ml-text) !important; border-radius: 6px !important; padding: 1px 5px !important; }
"""

DECK_OPTIONS_JS_TEMPLATE = r"""
(function(){
  try {
    var MODE = __MODE__;
    var DARK_DEFAULT = __DARK_DEFAULT__;
    var CSS = __CSS__;
    var mq = window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null;
    var curMode = MODE;
    function isDark(){
      if (curMode === 'dark') return true;
      if (curMode === 'light') return false;
      return mq ? mq.matches : DARK_DEFAULT;
    }
    function lockZoom(){
      try {
        var h = document.documentElement;
        var mv = document.querySelector('meta[name="viewport"]');
        if (!mv) {
          mv = document.createElement('meta');
          mv.setAttribute('name', 'viewport');
          (document.head || h).appendChild(mv);
        }
        mv.setAttribute('content', 'width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no, viewport-fit=cover');
      } catch (e) {}
    }
    function applyTheme(){
      try {
        var h = document.documentElement;
        if (!h) return;
        h.classList.add('ml-deckopt');
        var d = isDark();
        h.classList.toggle('ml-dark', !!d);
        h.classList.toggle('ml-light', !d);
        lockZoom();
        if (!document.getElementById('ml-deckopt-style')) {
          var st = document.createElement('style');
          st.id = 'ml-deckopt-style';
          st.textContent = CSS;
          (document.head || h).appendChild(st);
        }
      } catch (e) {}
    }
    try {
      document.addEventListener('gesturestart', function(e){ e.preventDefault(); }, {passive:false});
      document.addEventListener('gesturechange', function(e){ e.preventDefault(); }, {passive:false});
      document.addEventListener('touchmove', function(e){ if (e.touches && e.touches.length > 1) e.preventDefault(); }, {passive:false});
    } catch (e) {}
    window.__mlApplyThemeMode = function(m){ curMode = m || 'system'; applyTheme(); };
    applyTheme();
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', applyTheme);
    setTimeout(applyTheme, 250);
    setTimeout(applyTheme, 900);
    if (mq) {
      try {
        var onMq = function(){ if (curMode === 'system') applyTheme(); };
        if (mq.addEventListener) mq.addEventListener('change', onMq);
        else if (mq.addListener) mq.addListener(onMq);
      } catch (e) {}
    }
  } catch (e) {}
})();
"""


def deck_options_page_js():
    mode = get_conf().get("theme_mode", "system")
    if mode not in ("system", "light", "dark"):
        mode = "system"
    return (
        DECK_OPTIONS_JS_TEMPLATE
        .replace("__MODE__", json.dumps(mode))
        .replace("__DARK_DEFAULT__", "true" if system_is_dark() else "false")
        .replace("__CSS__", json.dumps(DECK_OPTIONS_CSS))
    )


def _webview_path_str(webview):
    try:
        u = webview.url()
        s = u.toString() if u is not None else ""
    except Exception:
        s = ""
    if not s:
        try:
            s = webview.page().url().toString()
        except Exception:
            s = ""
    return s or ""


def _webview_path_only(webview):
    s = _webview_path_str(webview)
    try:
        return urllib.parse.urlparse(s).path or ""
    except Exception:
        return s


def on_webview_did_inject_style_into_page(webview):
    try:
        if not is_mobile_device():
            return
        conf = get_conf()
        path = _webview_path_only(webview)
        if not path:
            return
        if "/deck-options/" in path:
            if _style_active(conf):
                try:
                    webview.setZoomFactor(1.0)
                except Exception:
                    pass
                webview.eval(deck_options_page_js())
            return
        if not _use_ios_ui(conf):
            return
        if path.rstrip("/").endswith("/graphs"):
            webview.eval(stats_page_js())
        elif path.rstrip("/").endswith("/editor"):
            webview.eval(editor_page_js())
        elif path.rstrip("/").endswith("/congrats"):
            webview.eval(congrats_page_js())
    except Exception:
        log_error("svelte page style")


def _push_theme_to_open_pages():
    if not _style_active():
        return
    ios = _use_ios_ui()
    mode = get_conf().get("theme_mode", "system")
    try:
        for w in QApplication.allWidgets():
            try:
                if not hasattr(w, "eval") or not hasattr(w, "url"):
                    continue
                path = _webview_path_only(w)
                if "/deck-options/" in path or (ios and (path.rstrip("/").endswith("/graphs") or path.rstrip("/").endswith("/editor") or path.rstrip("/").endswith("/congrats") or "legacyPageData" in path)):
                    w.eval("window.__mlApplyThemeMode && window.__mlApplyThemeMode(%s);" % json.dumps(mode))
            except Exception:
                pass
    except Exception:
        pass


# ============================================================
# Stats dialog (Qt shell) - iOS style
# ============================================================

def _qt_palette(dark):
    if dark:
        return {
            "bg": "#000000", "bar": "#1c1c1e", "card": "#1c1c1e", "card2": "#2c2c2e",
            "text": "#ffffff", "muted": "rgba(235,235,245,0.62)", "sep": "rgba(84,84,88,0.55)",
            "fill": "rgba(118,118,128,0.24)", "blue": "#0a84ff", "red": "#ff453a",
            "green": "#30d158", "orange": "#ff9f0a",
        }
    return {
        "bg": "#f2f2f7", "bar": "#ffffff", "card": "#ffffff", "card2": "#ececf2",
        "text": "#000000", "muted": "rgba(60,60,67,0.60)", "sep": "rgba(60,60,67,0.22)",
        "fill": "rgba(118,118,128,0.12)", "blue": "#007aff", "red": "#ff3b30",
        "green": "#34c759", "orange": "#ff9500",
    }


def _titlebar_qss(c):
    return f"""
QWidget#kiokuTitleBar {{ background: {c['bar']} !important; border-bottom: 0.5px solid {c['sep']}; }}
QWidget#kiokuTitleBar QPushButton {{ color: {c['blue']} !important; background: transparent !important; border: none !important; font-size: 16px; font-weight: 600; padding: 4px 10px; }}
QWidget#kiokuTitleBar QLabel {{ color: {c['text']} !important; font-size: 17px; font-weight: 700; }}
"""


def _stats_dialog_qss(c):
    return _titlebar_qss(c) + f"""
QDialog {{ background: {c['bg']} !important; }}
QWidget#mlStatsBottom {{ background: {c['bar']} !important; border-top: 0.5px solid {c['sep']}; }}
QLabel {{ color: {c['text']}; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif; font-size: 14px; font-weight: 600; }}
QPushButton {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 10px;
  padding: 6px 12px; min-height: 28px; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
  font-size: 14px; font-weight: 600;
}}
QPushButton:pressed {{ background: {c['blue']}; color: #ffffff; }}
QPushButton#mlStatsDeckBtn {{
  background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 10px;
  padding: 6px 12px; min-height: 28px; text-align: left; font-weight: 500; font-size: 14px;
}}
QPushButton#mlStatsSave {{ background: {c['blue']}; color: #ffffff; }}
QPushButton#mlStatsSave:pressed {{ opacity: .7; }}
"""


def _style_stats_dialog(dlg):
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        dlg._ml_window_kind = "stats"
        dark = effective_dark()
        c = _qt_palette(dark)
        try:
            dlg.setMinimumWidth(0)
            dlg.setMinimumHeight(0)
        except Exception:
            pass
        form = getattr(dlg, "form", None)
        if form is None:
            return
        deck_area = getattr(form, "deckArea", None)
        button_box = getattr(form, "buttonBox", None)
        web = getattr(form, "web", None)
        restructured = bool(getattr(dlg, "_ml_stats_restructured", False))
        if not restructured:
            try:
                outer = dlg.layout()
                if isinstance(outer, QVBoxLayout):
                    h3 = getattr(form, "horizontalLayout_3", None)
                    if h3 is not None:
                        idx = outer.indexOf(h3)
                        if idx >= 0:
                            outer.takeAt(idx)
                    if deck_area is not None:
                        for lay_attr in ("horizontalLayout_4",):
                            lay = getattr(form, lay_attr, None)
                            if lay is not None:
                                try:
                                    lay.removeWidget(deck_area)
                                except Exception:
                                    pass
                    if button_box is not None and h3 is not None:
                        try:
                            h3.removeWidget(button_box)
                        except Exception:
                            pass
                    bottom = QWidget(dlg)
                    bottom.setObjectName("mlStatsBottom")
                    v = QVBoxLayout(bottom)
                    v.setContentsMargins(12, 6, 12, 8)
                    v.setSpacing(6)
                    if deck_area is not None:
                        try:
                            deck_area.setParent(dlg)
                            deck_area.hide()
                        except Exception:
                            pass
                    if button_box is not None:
                        row = QHBoxLayout()
                        row.setContentsMargins(0, 0, 0, 0)
                        row.setSpacing(8)
                        btns = list(button_box.buttons())
                        btns.sort(key=lambda b: 0 if "pdf" in (b.text() or "").lower() else 1)
                        for b in btns:
                            try:
                                button_box.removeButton(b)
                            except Exception:
                                pass
                            b.setParent(bottom)
                            b.setMinimumHeight(36)
                            b.setMaximumHeight(42)
                            from aqt.qt import QSizePolicy
                            b.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                            if "pdf" in (b.text() or "").lower():
                                b.setObjectName("mlStatsSave")
                            else:
                                try:
                                    b.clicked.disconnect()
                                except Exception:
                                    pass
                                try:
                                    b.clicked.connect(lambda _checked=False, d=dlg: d.reject())
                                except Exception:
                                    pass
                            row.addWidget(b, 1)
                        v.addLayout(row)
                        button_box.hide()
                    outer.addWidget(bottom)
                    if web is not None:
                        try:
                            outer.setStretchFactor(web, 1)
                        except Exception:
                            pass
                    dlg._ml_stats_restructured = True
            except Exception:
                log_error("stats dialog layout")
        if deck_area is not None:
            try:
                deck_area.hide()
            except Exception:
                pass
        # apply styles
        _sqss = _stats_dialog_qss(c)
        if getattr(dlg, "_ml_sqss", None) != _sqss:
            dlg._ml_sqss = _sqss
            dlg.setStyleSheet(_sqss)
        try:
            if web is not None and hasattr(web, "page") and web.page() is not None:
                from aqt.qt import QColor
                web.page().setBackgroundColor(QColor(c["bg"]))
                # Suntik CSS/tema sejak awal load supaya halaman Stats tidak
                # sempat berkedip putih/gelap tiap ganti deck (reload halaman).
                try:
                    mode = get_conf().get("theme_mode", "system")
                    if mode not in ("system", "light", "dark"):
                        mode = "system"
                    from PyQt6.QtWebEngineCore import QWebEngineScript
                    scripts = web.page().scripts()
                    old_sc = getattr(dlg, "_ml_stats_early_script", None)
                    if old_sc is None or getattr(dlg, "_ml_stats_early_mode", None) != mode:
                        if old_sc is not None:
                            try:
                                scripts.remove(old_sc)
                            except Exception:
                                pass
                        sc = QWebEngineScript()
                        sc.setName("ml-stats-early-theme")
                        sc.setSourceCode(_stats_early_js())
                        sc.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
                        sc.setRunsOnSubFrames(False)
                        scripts.insert(sc)
                        dlg._ml_stats_early_script = sc
                        dlg._ml_stats_early_mode = mode
                except Exception:
                    pass
        except Exception:
            pass
        _schedule_clamp_mobile(dlg)
    except Exception:
        log_error("stats dialog style")


_STATS_REUSE_PATCHED = False


def _stats_sig():
    try:
        did = None
        try:
            cur = mw.col.decks.current()
            did = cur.get("id") if cur else None
        except Exception:
            did = None
        return (str(did), time.strftime("%Y-%m-%d"))
    except Exception:
        return ("", "")


def _stats_cleanup_cached(*_a):
    try:
        import aqt
        ent = getattr(aqt.dialogs, "_dialogs", {}).get("NewDeckStats")
        inst = ent[1] if ent else None
        if inst is None:
            return
        inst._ml_stats_keep = False
        orig = getattr(type(inst), "_ml_stats_orig_reject", None)
        if orig is not None:
            try:
                orig(inst)
            except Exception:
                pass
    except Exception:
        pass


def _stats_reopen(self, *args, **kwargs):
    try:
        form = getattr(self, "form", None)
        web = getattr(form, "web", None) if form is not None else None
        if web is None:
            return
        self.show()
        try:
            self.raise_()
            self.activateWindow()
        except Exception:
            pass
        try:
            _style_stats_dialog(self)
        except Exception:
            pass
        sig = _stats_sig()
        last = getattr(self, "_ml_stats_sig", None)
        if last is not None and last != sig:
            try:
                self.refresh()
            except Exception:
                log_error("stats reopen refresh")
        self._ml_stats_sig = sig
        try:
            mode = get_conf().get("theme_mode", "system")
            if mode not in ("system", "light", "dark"):
                mode = "system"
            web.eval("window.__mlApplyThemeMode && window.__mlApplyThemeMode(%s);" % json.dumps(mode))
        except Exception:
            pass
    except Exception:
        log_error("stats reopen")


def _patch_stats_reuse():
    global _STATS_REUSE_PATCHED
    if _STATS_REUSE_PATCHED:
        return
    try:
        from aqt.stats import NewDeckStats
        if not hasattr(NewDeckStats, "_ml_stats_orig_reject"):
            orig_reject = NewDeckStats.reject
            NewDeckStats._ml_stats_orig_reject = orig_reject

            def _stats_reject(self):
                if getattr(self, "_ml_stats_keep", False):
                    try:
                        self.hide()
                        return
                    except Exception:
                        pass
                return orig_reject(self)

            NewDeckStats.reject = _stats_reject
        if not hasattr(NewDeckStats, "reopen"):
            NewDeckStats.reopen = _stats_reopen
        _STATS_REUSE_PATCHED = True
        try:
            gui_hooks.profile_will_close.append(_stats_cleanup_cached)
        except Exception:
            pass
        try:
            QApplication.instance().aboutToQuit.connect(_stats_cleanup_cached)
        except Exception:
            pass
    except Exception:
        log_error("patch stats reuse")


def on_stats_dialog_will_show(dialog):
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        try:
            _patch_stats_reuse()
            dialog._ml_stats_keep = True
            dialog._ml_stats_sig = _stats_sig()
        except Exception:
            pass
        # Penting: panggil langsung SEBELUM dialog.refresh() memulai load /graphs,
        # supaya background gelap + script DocumentCreation sudah terpasang dan
        # halaman tidak berkedip putih saat dibuka.
        try:
            _style_stats_dialog(dialog)
        except Exception:
            log_error("stats dialog style early")
        def _show_stats_web(d=dialog):
            try:
                w = getattr(getattr(d, "form", None), "web", None)
                if w is not None and not w.isVisible():
                    w.show()
            except Exception:
                pass

        QTimer.singleShot(0, _show_stats_web)
        QTimer.singleShot(60, _show_stats_web)
        if not getattr(dialog, "_ml_stats_hooked", False):
            dialog._ml_stats_hooked = True
            QTimer.singleShot(0, lambda d=dialog: _style_stats_dialog(d))
            QTimer.singleShot(120, lambda d=dialog: _style_stats_dialog(d))
        else:
            QTimer.singleShot(0, lambda d=dialog: _style_stats_dialog(d))
    except Exception:
        log_error("stats dialog hook")


# ============================================================
# Browse window - mobile iOS style
# ============================================================

_MOBILE_DELEGATE_CLS = None


def _get_mobile_delegate_cls():
    global _MOBILE_DELEGATE_CLS
    if _MOBILE_DELEGATE_CLS is not None:
        return _MOBILE_DELEGATE_CLS
    from aqt.qt import (
        QStyledItemDelegate,
        QStyle,
        QStyleOptionViewItem,
        QPainter,
        QColor,
        QPen,
        QFont,
        QFontMetrics,
        QRectF,
        Qt,
    )

    class MobileCardDelegate(QStyledItemDelegate):
        def __init__(self, browser):
            super().__init__(browser)
            self._browser = browser

        def _model(self):
            try:
                return self._browser.table._model
            except Exception:
                return None

        def paint(self, painter, option, index):
            try:
                model = self._model()
                if painter is None or model is None or not hasattr(model, "get_row"):
                    return
                try:
                    row = model.get_row(index)
                except Exception:
                    row = None
                if row is None:
                    return
                painter.save()
                painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
                dark = bool(getattr(self._browser, "_ml_dark", True))
                selected = bool(option.state & QStyle.StateFlag.State_Selected)
                disabled = bool(getattr(row, "is_disabled", False))
                if dark:
                    card_c = QColor("#1c1c1e")
                    sel_c = QColor("#12365f")
                    text_c = QColor("#ffffff")
                    muted_c = QColor(235, 235, 245, 150)
                    faint_c = QColor(235, 235, 245, 85)
                    border_c = QColor("#0a84ff")
                else:
                    card_c = QColor("#ffffff")
                    sel_c = QColor("#e3f0ff")
                    text_c = QColor("#000000")
                    muted_c = QColor(60, 60, 67, 150)
                    faint_c = QColor(60, 60, 67, 95)
                    border_c = QColor("#007aff")
                r = QRectF(option.rect).adjusted(8, 4, -8, -4)
                painter.setPen(Qt.PenStyle.NoPen)
                painter.setBrush(sel_c if selected else card_c)
                painter.drawRoundedRect(r, 15, 15)
                if selected:
                    pen = QPen(border_c)
                    pen.setWidthF(1.6)
                    painter.setPen(pen)
                    painter.setBrush(Qt.BrushStyle.NoBrush)
                    painter.drawRoundedRect(r.adjusted(0.8, 0.8, -0.8, -0.8), 14.4, 14.4)
                try:
                    cells = [c.text for c in row.cells]
                except Exception:
                    cells = []
                try:
                    ncols = model.len_columns()
                except Exception:
                    ncols = len(cells)
                try:
                    labels = []
                    for ci in range(ncols):
                        try:
                            labels.append(model._state.column_label(model.column_at_section(ci)))
                        except Exception:
                            labels.append("")
                except Exception:
                    labels = []
                title_idx = -1
                for ci, t in enumerate(cells):
                    if str(t or "").strip():
                        title_idx = ci
                        break
                if title_idx < 0:
                    try:
                        t = model.data(index, Qt.ItemDataRole.DisplayRole)
                        cells = [str(t or "")]
                        title_idx = 0
                    except Exception:
                        cells = [""]
                        title_idx = 0
                title = str(cells[title_idx] or "").strip()
                pieces = []
                for ci, t in enumerate(cells):
                    if ci == title_idx:
                        continue
                    t = str(t or "").strip()
                    if not t:
                        continue
                    lab = labels[ci] if ci < len(labels) else ""
                    lab_l = str(lab or "").lower()
                    if lab and lab_l not in ("sort field", "sortfield", "card type", "note type"):
                        pieces.append(f"{lab}: {t}")
                    else:
                        pieces.append(t)
                sub = "  ·  ".join(pieces[:4])
                if disabled:
                    text_c = muted_c
                inner = r.adjusted(16, 8, -30, -8)
                tf = QFont()
                tf.setPixelSize(17)
                tf.setWeight(QFont.Weight.DemiBold)
                painter.setFont(tf)
                painter.setPen(text_c)
                fm = QFontMetrics(tf)
                title_txt = fm.elidedText(title or "(tanpa teks)", Qt.TextElideMode.ElideRight, max(10, int(inner.width())))
                painter.drawText(QRectF(inner.left(), inner.top(), inner.width(), 24), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), title_txt)
                sf = QFont()
                sf.setPixelSize(12)
                sf.setWeight(QFont.Weight.Medium)
                painter.setFont(sf)
                painter.setPen(muted_c)
                fm2 = QFontMetrics(sf)
                sub_txt = fm2.elidedText(sub, Qt.TextElideMode.ElideRight, max(10, int(inner.width())))
                painter.drawText(QRectF(inner.left(), inner.top() + 24, inner.width(), 18), int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter), sub_txt)
                # status dot from row color
                try:
                    rc = row.color
                    if rc and isinstance(rc, dict):
                        col = rc.get("dark" if dark else "light")
                        if col:
                            painter.setPen(Qt.PenStyle.NoPen)
                            painter.setBrush(QColor(col))
                            painter.drawEllipse(QRectF(r.right() - 48, r.top() + 15, 10, 10))
                except Exception:
                    pass
                # chevron
                cf = QFont()
                cf.setPixelSize(22)
                cf.setWeight(QFont.Weight.Medium)
                painter.setFont(cf)
                painter.setPen(faint_c)
                painter.drawText(QRectF(r.right() - 28, r.top(), 22, r.height()), int(Qt.AlignmentFlag.AlignCenter), "›")
                painter.restore()
            except Exception:
                try:
                    painter.restore()
                except Exception:
                    pass

        def sizeHint(self, option, index):
            from aqt.qt import QSize
            return QSize(100, 80)

    _MOBILE_DELEGATE_CLS = MobileCardDelegate
    return _MOBILE_DELEGATE_CLS


def _strip_menu_amp(mb):
    try:
        for act in mb.actions():
            txt = act.text() or ""
            clean = txt.replace("&", "")
            if clean != txt:
                act.setText(clean)
            menu = act.menu()
            if menu is not None:
                for sub in menu.actions():
                    st = sub.text() or ""
                    if "&" in st:
                        sub.setText(st.replace("&", ""))
                    sm = sub.menu()
                    if sm is not None:
                        for s2 in sm.actions():
                            t2 = s2.text() or ""
                            if "&" in t2:
                                s2.setText(t2.replace("&", ""))
    except Exception:
        pass


_DRAG_SCROLL_FILTER_CLS = None


def _get_drag_scroll_filter_cls():
    global _DRAG_SCROLL_FILTER_CLS
    if _DRAG_SCROLL_FILTER_CLS is not None:
        return _DRAG_SCROLL_FILTER_CLS
    from aqt.qt import QObject, QEvent, Qt, QPoint

    class DragScrollFilter(QObject):
        def __init__(self, view, on_tap=None):
            super().__init__(view)
            self.view = view
            self.vp = view.viewport()
            self.on_tap = on_tap
            self.pressed = False
            self.dragging = False
            self.touch_active = False
            self.last_touch = 0.0
            self.sy = 0
            self.start_val = 0
            self.last_pos = QPoint(0, 0)
            self.start_pos = QPoint(0, 0)
            self.start_time = 0.0
            try:
                self.vp.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)
            except Exception:
                pass
            self.vp.installEventFilter(self)

        def _begin(self, pos):
            self.pressed = True
            self.dragging = False
            self.last_pos = QPoint(pos)
            self.start_pos = QPoint(pos)
            self.start_time = time.time()
            self.sy = int(pos.y())
            try:
                sb = self.view.verticalScrollBar()
                self.start_val = sb.value() if sb is not None else 0
            except Exception:
                self.start_val = 0
            # Jangan pilih/buka apa pun saat jari baru menyentuh; tunggu tap
            # singkat yang benar-benar dilepas tanpa geser.

        def _move(self, pos):
            self.last_pos = QPoint(pos)
            if not self.pressed:
                return False
            dx = int(pos.x()) - int(self.start_pos.x())
            dy = int(pos.y()) - int(self.start_pos.y())
            if not self.dragging and (abs(dx) >= 10 or abs(dy) >= 10):
                self.dragging = True
            if self.dragging:
                try:
                    sb = self.view.verticalScrollBar()
                    if sb is not None:
                        sb.setValue(int(self.start_val - dy))
                except Exception:
                    pass
            # Tidak ada select-at saat drag; item tidak ikut terpilih hanya
            # karena jari lewat di atasnya.
            return True

        def _select_at(self, pos):
            try:
                if self.on_tap is not None:
                    return
                if not hasattr(self.view, "itemAt"):
                    return
                it = self.view.itemAt(pos)
                if it is None:
                    return
                cur = None
                try:
                    cur = self.view.currentItem()
                except Exception:
                    cur = None
                if cur is it:
                    try:
                        if not it.isSelected():
                            it.setSelected(True)
                    except Exception:
                        pass
                    return
                try:
                    self.view.clearSelection()
                except Exception:
                    pass
                try:
                    self.view.setCurrentItem(it)
                except Exception:
                    pass
                try:
                    it.setSelected(True)
                except Exception:
                    pass
            except Exception:
                pass

        def _tap(self, pos):
            try:
                if self.on_tap is not None:
                    self.on_tap(self.view, QPoint(pos))
                    return
                cn = type(self.view).__name__
                if cn == "QTableView":
                    idx = self.view.indexAt(pos)
                    if idx is not None and idx.isValid():
                        from aqt.qt import QItemSelectionModel
                        sm = self.view.selectionModel()
                        if sm is not None:
                            sm.setCurrentIndex(
                                idx,
                                QItemSelectionModel.SelectionFlag.ClearAndSelect
                                | QItemSelectionModel.SelectionFlag.Rows,
                            )
                elif hasattr(self.view, "itemAt"):
                    self._select_at(pos)
            except Exception:
                pass

        def _end(self, pos):
            was_drag = self.dragging
            p = self.last_pos if pos is None else pos
            moved = False
            try:
                dx = int(p.x()) - int(self.start_pos.x())
                dy = int(p.y()) - int(self.start_pos.y())
                moved = abs(dx) >= 10 or abs(dy) >= 10
            except Exception:
                moved = False
            elapsed = 0.0
            try:
                elapsed = time.time() - float(self.start_time)
            except Exception:
                elapsed = 0.0
            self.pressed = False
            self.dragging = False
            if was_drag or moved:
                return True
            # Tahan lama (seperti memilih/tekan lama) bukan tap.
            if elapsed > 0.65:
                return True
            self._tap(p)
            return True

        def eventFilter(self, obj, ev):
            try:
                if obj is not self.vp:
                    return False
                et = ev.type()
                if et == QEvent.Type.TouchBegin:
                    try:
                        pts = ev.points()
                    except Exception:
                        pts = []
                    if len(pts) == 1:
                        self.last_touch = time.time()
                        self.touch_active = True
                        self._begin(pts[0].position().toPoint())
                        try:
                            ev.accept()
                        except Exception:
                            pass
                        return True
                    return False
                if et == QEvent.Type.TouchUpdate and self.touch_active:
                    try:
                        pts = ev.points()
                        if pts:
                            self._move(pts[0].position().toPoint())
                    except Exception:
                        pass
                    try:
                        ev.accept()
                    except Exception:
                        pass
                    return True
                if et in (QEvent.Type.TouchEnd, QEvent.Type.TouchCancel) and self.touch_active:
                    self.touch_active = False
                    self.last_touch = time.time()
                    if et == QEvent.Type.TouchEnd:
                        endpos = self.last_pos
                        try:
                            pts = ev.points()
                            if pts:
                                endpos = pts[0].position().toPoint()
                        except Exception:
                            pass
                        self._end(endpos)
                    else:
                        self.pressed = False
                        self.dragging = False
                    try:
                        ev.accept()
                    except Exception:
                        pass
                    return True
                if et == QEvent.Type.MouseButtonPress and ev.button() == Qt.MouseButton.LeftButton:
                    if time.time() - self.last_touch < 0.45:
                        return True
                    self._begin(ev.position().toPoint())
                    try:
                        self.vp.grabMouse()
                    except Exception:
                        pass
                    return True
                if et == QEvent.Type.MouseMove and self.pressed:
                    if time.time() - self.last_touch < 0.45:
                        return True
                    self._move(ev.position().toPoint())
                    return True
                if et == QEvent.Type.MouseButtonRelease and ev.button() == Qt.MouseButton.LeftButton and self.pressed:
                    if time.time() - self.last_touch < 0.45:
                        return True
                    self._end(ev.position().toPoint())
                    try:
                        self.vp.releaseMouse()
                    except Exception:
                        pass
                    return True
            except Exception:
                pass
            return False

    _DRAG_SCROLL_FILTER_CLS = DragScrollFilter
    return _DRAG_SCROLL_FILTER_CLS


def _install_drag_scroll(view, on_tap=None):
    try:
        if view is None:
            return
        old = getattr(view, "_ml_drag_filter", None)
        if old is not None:
            try:
                if on_tap is not None and old.on_tap is None:
                    old.on_tap = on_tap
            except Exception:
                pass
            return
        view._ml_drag_filter = _get_drag_scroll_filter_cls()(view, on_tap=on_tap)
    except Exception:
        pass


def _grab_scroll_gesture(scroll_area):
    """Pasang QScroller untuk drag-scroll pada area scroll.

    iOS memakai TouchGesture (native touch). LeftMouseButtonGesture di iOS
    membuat layar/dialog tidak responsif karena grab mouse tidak cocok dengan
    event sentuh. Desktop/uji tetap LeftMouseButtonGesture. Kontrol seperti
    slider tetap nyaman karena selalu aktif + ada tombol −/+ dan Detik/Menit.
    """
    try:
        if scroll_area is None:
            return
        from aqt.qt import QScroller
        vp = scroll_area.viewport() if hasattr(scroll_area, "viewport") else scroll_area
        if vp is None:
            return
        try:
            QScroller.ungrabGesture(vp)
        except Exception:
            pass
        try:
            ios = bool(_is_ios_runtime())
        except Exception:
            ios = False
        gesture = (
            QScroller.ScrollerGestureType.TouchGesture
            if ios
            else QScroller.ScrollerGestureType.LeftMouseButtonGesture
        )
        QScroller.grabGesture(vp, gesture)
        try:
            from aqt.qt import QScrollerProperties
            scr = QScroller.scroller(vp)
            props = scr.scrollerProperties()
            props.setScrollMetric(
                QScrollerProperties.ScrollMetric.FrameRate,
                QScrollerProperties.FrameRates.Fps60,
            )
            # Matikan pantulan/overshoot supaya scroll tidak terasa goyang.
            for _m in (
                QScrollerProperties.ScrollMetric.VerticalOvershootPolicy,
                QScrollerProperties.ScrollMetric.HorizontalOvershootPolicy,
            ):
                try:
                    props.setScrollMetric(_m, QScrollerProperties.OvershootPolicy.OvershootAlwaysOff)
                except Exception:
                    pass
            # Mulai scroll lebih cepat (default 5mm terasa diam sesaat).
            try:
                props.setScrollMetric(QScrollerProperties.ScrollMetric.DragStartDistance, 0.003)
            except Exception:
                pass
            scr.setScrollerProperties(props)
        except Exception:
            pass
    except Exception:
        pass


def _browser_qss(c):
    return _titlebar_qss(c) + f"""
QMainWindow, QWidget#centralwidget {{ background: {c['bg']} !important; }}
QWidget#verticalLayoutWidget, QWidget#fieldsArea {{ background: {c['bg']} !important; }}
QWidget#mlEditorBar {{ background: {c['bar']} !important; border-bottom: 0.5px solid {c['sep']} !important; }}
QPushButton#mlEditorBack {{
  background: transparent !important; color: {c['blue']} !important; border: none !important;
  font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
  font-size: 16px !important; font-weight: 600 !important; padding: 8px 8px !important;
  min-height: 0 !important; text-align: left !important;
}}
QPushButton#mlEditorBack:pressed {{ opacity: .6; }}
QLabel#mlEditorTitle {{
  color: {c['text']} !important; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
  font-size: 17px !important; font-weight: 700 !important; background: transparent !important;
}}
QMenuBar {{
  background: {c['bar']}; color: {c['blue']}; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
  font-size: 15px; font-weight: 600; padding: 4px 8px; border: none; border-bottom: 0.5px solid {c['sep']};
}}
QMenuBar::item {{ padding: 6px 9px; margin: 0 1px; border-radius: 9px; background: transparent; }}
QMenuBar::item:selected {{ background: {c['fill']}; }}
QMenu {{
  background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 12px;
  padding: 6px; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif; font-size: 15px;
}}
QMenu::item {{ padding: 9px 16px; border-radius: 8px; background: transparent; }}
QMenu::item:selected {{ background: {c['blue']}; color: #ffffff; }}
QMenu::item:disabled {{ color: {c['muted']}; }}
QMenu::separator {{ height: 1px; background: {c['sep']}; margin: 5px 8px; }}
QComboBox {{
  background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 12px;
  padding: 6px 12px; min-height: 38px; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif; font-size: 16px;
}}
QComboBox:focus {{ border: 2px solid {c['blue']}; padding: 5px 11px; }}
QComboBox::drop-down {{ border: none; background: transparent; width: 28px; }}
QComboBox::down-arrow {{ image: none; width: 0; height: 0; }}
QComboBox QAbstractItemView {{
  background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 12px;
  selection-background-color: {c['blue']}; selection-color: #ffffff; padding: 4px; outline: 0;
}}
QComboBox QLineEdit {{ background: transparent; color: {c['text']}; border: none; selection-background-color: {c['blue']}; }}
QWidget#mlSegSwitch {{ background: {c['fill']}; border-radius: 11px; }}
QPushButton#mlSegBtn {{
  background: transparent; color: {c['text']}; border: none; border-radius: 9px;
  padding: 7px 10px; min-height: 34px; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
  font-size: 13px; font-weight: 700;
}}
QPushButton#mlSegBtn:checked {{ background: {c['blue']}; color: #ffffff; }}
QPushButton#mlSegBtn:pressed {{ opacity: .7; }}
QTableView {{
  background: transparent; alternate-background-color: transparent; border: none; outline: 0;
  color: {c['text']}; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif; font-size: 15px;
}}
QTableView::item {{ border: none; padding: 0; background: transparent; }}
QTableView::item:selected {{ background: transparent; }}
QTableCornerButton::section {{ background: transparent; border: none; }}
QHeaderView {{ background: transparent; }}
QScrollBar:vertical {{ width: 0; background: transparent; }}
QScrollBar:horizontal {{ height: 0; background: transparent; }}
QDockWidget {{ color: {c['text']}; font-size: 15px; }}
QDockWidget QWidget {{ background: {c['bg']}; color: {c['text']}; }}
QDockWidget QLineEdit, QLineEdit {{
  background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 10px;
  padding: 6px 10px; min-height: 34px; font-size: 15px;
}}
QDockWidget QTreeView, QTreeView {{
  background: {c['bg']}; color: {c['text']}; border: none; outline: 0; font-size: 15px;
}}
QDockWidget QTreeView::item:selected, QTreeView::item:selected {{ background: {c['blue']}; color: #ffffff; }}
QPushButton {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 10px; padding: 6px 10px;
  font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif; font-size: 14px; font-weight: 600;
}}
QDockWidget QToolButton {{ background: transparent; color: {c['blue']}; border: none; padding: 4px; }}
"""


def _set_browser_menu_visible(browser, visible):
    try:
        browser._ml_menu_open = bool(visible)
        mb = getattr(browser, "_ml_menu_bar", None)
        if mb is None and hasattr(browser, "menuBar"):
            mb = browser.menuBar()
            browser._ml_menu_bar = mb
        if mb is not None:
            if visible:
                mb.show()
            else:
                mb.hide()
    except Exception:
        pass


def _apply_mobile_switch(browser, c):
    try:
        switch = getattr(browser, "_switch", None)
        if switch is None:
            return
        form = browser.form
        existing = getattr(browser, "_ml_seg", None)
        if existing is not None:
            try:
                if hasattr(existing, "_ml_sync"):
                    existing._ml_sync()
            except Exception:
                pass
            return
        from aqt.qt import QWidget, QHBoxLayout, QPushButton
        try:
            switch.toggled.connect(lambda checked=False, b=browser: QTimer.singleShot(0, lambda: _sync_mobile_switch(b)))
        except Exception:
            pass
        wrap = QWidget(form.widget)
        wrap.setObjectName("mlSegSwitch")
        wrap.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        wrap.setFixedHeight(42)
        lay = QHBoxLayout(wrap)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        btn_cards = QPushButton("Cards", wrap)
        btn_notes = QPushButton("Notes", wrap)
        for b in (btn_cards, btn_notes):
            b.setObjectName("mlSegBtn")
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setFixedHeight(36)
            b.setMinimumWidth(48)
            lay.addWidget(b)
        btn_cards.setChecked(not switch.isChecked())
        btn_notes.setChecked(bool(switch.isChecked()))
        btn_menu = QPushButton("☰", wrap)
        btn_menu.setObjectName("mlSegBtn")
        btn_menu.setCheckable(True)
        btn_menu.setAutoExclusive(False)
        btn_menu.setFixedHeight(36)
        btn_menu.setFixedWidth(40)
        btn_menu.setToolTip("Menu")
        btn_menu.setAccessibleName("Menu")
        btn_menu.setChecked(bool(getattr(browser, "_ml_menu_open", False)))
        lay.addWidget(btn_menu)

        def set_mode(notes):
            try:
                sw = getattr(browser, "_switch", None)
                if sw is None:
                    return
                if bool(sw.isChecked()) != bool(notes):
                    try:
                        sw.setChecked(bool(notes))
                    except Exception:
                        sw.toggle()
                _sync_mobile_switch(browser)
            except Exception:
                pass

        btn_cards.clicked.connect(lambda: set_mode(False))
        btn_notes.clicked.connect(lambda: set_mode(True))
        btn_menu.toggled.connect(lambda checked=False, b=browser: _set_browser_menu_visible(b, checked))

        def sync():
            try:
                notes = bool(switch.isChecked())
                btn_notes.setChecked(notes)
                btn_cards.setChecked(not notes)
                btn_menu.setChecked(bool(getattr(browser, "_ml_menu_open", False)))
            except Exception:
                pass
        wrap._ml_sync = sync
        browser._ml_seg = wrap
        browser._ml_seg_buttons = (btn_cards, btn_notes)
        grid = form.gridLayout
        try:
            grid.removeWidget(switch)
        except Exception:
            pass
        switch.hide()
        grid.addWidget(wrap, 0, 0)
    except Exception:
        log_error("mobile switch")


def _sync_mobile_switch(browser):
    try:
        wrap = getattr(browser, "_ml_seg", None)
        if wrap is not None and hasattr(wrap, "_ml_sync"):
            wrap._ml_sync()
    except Exception:
        pass


def _apply_browser_pages(browser):
    try:
        form = getattr(browser, "form", None)
        if form is None:
            return
        sp = getattr(form, "splitter", None)
        if sp is None or sp.count() < 2:
            return
        listw = sp.widget(0)
        edw = sp.widget(1)
        editing = bool(getattr(browser, "_ml_editing", False))
        h = max(1, sp.height() or sp.sizeHint().height() or 600)
        if editing:
            if listw.isVisible():
                try:
                    listw.setVisible(False)
                except Exception:
                    pass
            if not edw.isVisible():
                try:
                    edw.setVisible(True)
                except Exception:
                    pass
                try:
                    sp.setSizes([0, h])
                except Exception:
                    pass
        else:
            if edw.isVisible():
                try:
                    edw.setVisible(False)
                except Exception:
                    pass
            if not listw.isVisible():
                try:
                    listw.setVisible(True)
                except Exception:
                    pass
                try:
                    sp.setSizes([h, 0])
                except Exception:
                    pass
    except Exception:
        pass


def _open_browser_editor(browser):
    try:
        form = getattr(browser, "form", None)
        if form is None:
            return
        if not getattr(browser, "singleCard", False):
            return
        browser._ml_editing = True
        _apply_browser_pages(browser)
        try:
            edw = form.splitter.widget(1)
            if edw is not None:
                edw.raise_()
        except Exception:
            pass
    except Exception:
        log_error("browser open editor")


def _browser_editor_back(browser):
    try:
        browser._ml_editing = False
        try:
            editor = getattr(browser, "editor", None)
            ew = getattr(editor, "web", None) if editor is not None else None
            if ew is not None:
                ew.eval("(function(){try{var a=document.activeElement;if(a&&a.blur)a.blur();}catch(e){}})();")
                ew.clearFocus()
        except Exception:
            pass
        try:
            QApplication.inputMethod().hide()
        except Exception:
            pass
        _apply_browser_pages(browser)
        try:
            v = getattr(getattr(browser, "form", None), "tableView", None)
            if v is not None:
                v.setFocus()
        except Exception:
            pass
    except Exception:
        log_error("browser editor back")


def _ensure_browser_editor_bar(browser, c):
    try:
        if getattr(browser, "_ml_editor_bar", None) is not None:
            return
        form = getattr(browser, "form", None)
        if form is None:
            return
        sp = getattr(form, "splitter", None)
        if sp is None or sp.count() < 2:
            return
        edw = sp.widget(1)
        if edw is None or edw.layout() is None:
            return
        from aqt.qt import QWidget, QHBoxLayout, QPushButton, QLabel
        bar = QWidget(edw)
        bar.setObjectName("mlEditorBar")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(4)
        btn = QPushButton("‹ Cards", bar)
        btn.setObjectName("mlEditorBack")
        btn.setAutoDefault(False)
        btn.clicked.connect(lambda checked=False, b=browser: _browser_editor_back(b))
        lbl = QLabel("Edit Note", bar)
        lbl.setObjectName("mlEditorTitle")
        lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        spacer = QWidget(bar)
        spacer.setFixedWidth(max(60, btn.sizeHint().width()))
        lay.addWidget(btn)
        lay.addStretch(1)
        lay.addWidget(lbl)
        lay.addStretch(1)
        lay.addWidget(spacer)
        edw.layout().insertWidget(0, bar)
        browser._ml_editor_bar = bar
        browser._ml_editor_back_btn = btn
    except Exception:
        pass


def _browser_table_tap(browser, view, pos):
    try:
        idx = view.indexAt(pos)
        if idx is None or not idx.isValid():
            return
        from aqt.qt import QItemSelectionModel
        sm = view.selectionModel()
        if sm is not None:
            sm.setCurrentIndex(
                idx,
                QItemSelectionModel.SelectionFlag.ClearAndSelect
                | QItemSelectionModel.SelectionFlag.Rows,
            )
        QTimer.singleShot(60, lambda: _open_browser_editor(browser))
    except Exception:
        log_error("browser tap")


def _style_deck_options_dialog(w):
    try:
        if not is_mobile_device() or not _style_active() or w is None:
            return
        if w.windowTitle() != "Options":
            w.setWindowTitle("Options")
        try:
            w.setMinimumSize(0, 0)
        except Exception:
            pass
        c = _qt_palette(effective_dark())
        web = getattr(w, "web", None)
        if web is not None:
            try:
                from aqt.qt import QColor
                web.page().setBackgroundColor(QColor(c["bg"]))
            except Exception:
                pass
            try:
                web.setZoomFactor(1.0)
            except Exception:
                pass
        _schedule_clamp_mobile(w)
    except Exception:
        pass


def _style_browser(browser):
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        browser._ml_window_kind = "browser"
        dark = effective_dark()
        browser._ml_dark = dark
        try:
            browser.setMinimumSize(320, 300)
            browser.centralWidget().setMinimumSize(0, 0)
            for wname in ("widget", "verticalLayoutWidget", "tableView", "searchEdit", "splitter"):
                ww = getattr(form, wname, None)
                if ww is not None:
                    try:
                        ww.setMinimumWidth(0)
                    except Exception:
                        pass
        except Exception:
            pass
        c = _qt_palette(dark)
        form = getattr(browser, "form", None)
        if form is None:
            return
        # Judul pendek supaya tidak menabrak tombol Sidebar di title bar Kioku
        try:
            def _fix_title(b=browser):
                try:
                    if b.windowTitle() != "Browse":
                        b.setWindowTitle("Browse")
                except Exception:
                    pass
            _fix_title()
            if not getattr(browser, "_ml_title_hooked", False):
                browser._ml_title_hooked = True
                browser.windowTitleChanged.connect(lambda _t, b=browser: QTimer.singleShot(0, lambda: _fix_title(b)))
        except Exception:
            pass
        # Splitter selalu vertikal di HP: daftar kartu di atas, editor di bawah.
        try:
            sp = getattr(form, "splitter", None)
            if sp is not None:
                if sp.orientation() != Qt.Orientation.Vertical:
                    sp.setOrientation(Qt.Orientation.Vertical)
                sp.setChildrenCollapsible(False)
        except Exception:
            pass
        # menu bar: tersembunyi sampai tombol menu (☰) ditekan
        mb = browser.menuBar() if hasattr(browser, "menuBar") else None
        if mb is not None:
            _strip_menu_amp(mb)
            try:
                mb.setNativeMenuBar(False)
            except Exception:
                pass
            browser._ml_menu_bar = mb
            if not getattr(browser, "_ml_menu_inited", False):
                browser._ml_menu_inited = True
                browser._ml_menu_open = False
            try:
                if getattr(browser, "_ml_menu_open", False):
                    mb.show()
                else:
                    mb.hide()
            except Exception:
                pass
        _bqss = _browser_qss(c)
        if getattr(browser, "_ml_bqss", None) != _bqss:
            browser._ml_bqss = _bqss
            browser.setStyleSheet(_bqss)
        # table
        view = getattr(form, "tableView", None)
        table = getattr(browser, "table", None)
        model = getattr(table, "_model", None)
        if model is None and view is not None:
            model = view.model()
        if view is not None and model is not None:
            delegate = getattr(browser, "_ml_delegate", None)
            if delegate is None:
                delegate = _get_mobile_delegate_cls()(browser)
                browser._ml_delegate = delegate
            view.setItemDelegate(delegate)
            view.setShowGrid(False)
            view.setAlternatingRowColors(False)
            view.setFrameShape(view.frameShape().__class__.NoFrame)
            view.setVerticalScrollMode(view.verticalScrollMode().__class__.ScrollPerPixel)
            view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
            try:
                view.setStyleSheet("background: transparent; border: none; outline: 0;")
            except Exception:
                pass
            vh = view.verticalHeader()
            if vh is not None:
                vh.hide()
                vh.setDefaultSectionSize(80)
                vh.setSectionResizeMode(vh.ResizeMode.Fixed)
            hh = view.horizontalHeader()
            ncols = 0
            try:
                ncols = model.columnCount()
            except Exception:
                ncols = 0
            if hh is not None:
                hh.hide()
                for cidx in range(1, max(1, ncols)):
                    try:
                        view.setColumnHidden(cidx, True)
                    except Exception:
                        pass
                try:
                    view.setColumnHidden(0, False)
                    hh.setSectionResizeMode(0, hh.ResizeMode.Stretch)
                except Exception:
                    pass
            if not getattr(browser, "_ml_model_connected", False):
                try:
                    model.modelReset.connect(lambda b=browser: QTimer.singleShot(0, lambda: _style_browser(b)))
                    browser._ml_model_connected = True
                except Exception:
                    pass
            # Drag = scroll daftar kartu (bukan seleksi banyak baris).
            try:
                _install_drag_scroll(view, on_tap=lambda v, pos, b=browser: _browser_table_tap(b, v, pos))
                try:
                    view.setDragEnabled(False)
                    view.setVerticalScrollMode(view.verticalScrollMode().__class__.ScrollPerPixel)
                except Exception:
                    pass
            except Exception:
                pass
            # single card selection -> give table a bit more room once
            try:
                single = bool(getattr(browser, "singleCard", False))
                last = getattr(browser, "_ml_last_single", None)
                if single and last is not True:
                    sp = getattr(form, "splitter", None)
                    if sp is not None:
                        sp.setOrientation(Qt.Orientation.Vertical)
                        QTimer.singleShot(60, lambda s=sp: _size_browser_splitter(s))
                browser._ml_last_single = single
            except Exception:
                pass
        # search row
        try:
            se = getattr(form, "searchEdit", None)
            if se is not None:
                se.setMinimumHeight(42)
                try:
                    se.setMinimumWidth(80)
                    se.setSizeAdjustPolicy(se.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                    se.setMinimumContentsLength(6)
                    se.setSizePolicy(se.sizePolicy().horizontalPolicy().Expanding, se.sizePolicy().verticalPolicy().Fixed)
                except Exception:
                    pass
                try:
                    se.setClearButtonEnabled(True)
                except Exception:
                    pass
        except Exception:
            pass
        try:
            browser.centralWidget().setMinimumWidth(1)
            browser.centralWidget().setMinimumSize(0, 0)
        except Exception:
            pass
        _apply_mobile_switch(browser, c)
        # Halaman Browse: daftar kartu = halaman penuh; tap kartu membuka halaman editor penuh.
        try:
            _ensure_browser_editor_bar(browser, c)
            sp = getattr(form, "splitter", None)
            if sp is not None:
                try:
                    sp.setChildrenCollapsible(False)
                except Exception:
                    pass
            if not hasattr(browser, "_ml_editing"):
                browser._ml_editing = False
            _apply_browser_pages(browser)
        except Exception:
            pass
        try:
            tv = getattr(form, "tableView", None)
            if tv is not None and not getattr(browser, "_ml_click_hooked", False):
                browser._ml_click_hooked = True
                def _on_row_clicked(idx, b=browser):
                    try:
                        QTimer.singleShot(40, lambda: _open_browser_editor(b))
                    except Exception:
                        pass
                tv.clicked.connect(_on_row_clicked)
        except Exception:
            pass
        # editor webview -> inject styles via standard url loader hook; also re-run styles when browser re-shown
        try:
            editor = getattr(browser, "editor", None)
            ew = getattr(editor, "web", None) if editor is not None else None
            if ew is not None:
                try:
                    from aqt.qt import QColor
                    ew.page().setBackgroundColor(QColor(c["bg"]))
                except Exception:
                    pass
                try:
                    ew.setStyleSheet(f"background: {c['bg']};")
                except Exception:
                    pass
        except Exception:
            pass
    except Exception:
        log_error("browser style")


def _size_browser_splitter(splitter):
    try:
        if splitter is None:
            return
        if splitter.orientation() != Qt.Orientation.Vertical:
            return
        h = splitter.height() or splitter.sizeHint().height() or 600
        if h <= 10:
            h = 600
        splitter.setSizes([int(h * 0.52), int(h * 0.48)])
    except Exception:
        pass


def on_browser_will_show(browser):
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        if os.environ.get("MOBILELOOK_FORCE_MOBILE") == "1":
            try:
                QTimer.singleShot(120, lambda b=browser: b.showSidebar(False))
            except Exception:
                pass
        QTimer.singleShot(0, lambda b=browser: _style_browser(b))
        QTimer.singleShot(200, lambda b=browser: _style_browser(b))
        QTimer.singleShot(700, lambda b=browser: _style_browser(b))
        QTimer.singleShot(350, lambda b=browser: _size_browser_splitter(getattr(b.form, "splitter", None)))
    except Exception:
        log_error("browser will show")


def on_browser_did_change_row(browser):
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        _style_browser(browser)
    except Exception:
        pass


def _restyle_all_mobile_windows():
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        try:
            if getattr(mw, "_ml_global_qss_dark", None) != effective_dark():
                _apply_global_qt_theme(force=True)
        except Exception:
            pass
        for w in QApplication.topLevelWidgets():
            try:
                kind = getattr(w, "_ml_window_kind", None)
                if kind == "stats":
                    _style_stats_dialog(w)
                elif kind == "browser":
                    _style_browser(w)
                elif kind == "leaderboard":
                    w._ml_lb_sig = None
                    _style_leaderboard_window(w)
                elif kind == "preferences":
                    w._ml_pref_qss = None
                    _style_preferences_window(w)
                elif kind == "addons":
                    w._ml_addons_qss = None
                    _style_addons_window(w)
                else:
                    w._ml_generic_qss = None
                    _style_generic_window(w)
            except Exception:
                pass
    except Exception:
        pass


_ac_mod = None
_ac_started = False


def _find_external_ankiconnect():
    try:
        for name, mod in list(sys.modules.items()):
            if mod is None:
                continue
            if name == __name__ or name.startswith(__name__ + "."):
                continue
            ac = getattr(mod, "ac", None)
            if ac is not None and hasattr(ac, "server") and hasattr(ac, "startWebServer"):
                return mod
    except Exception:
        pass
    return None


def _get_ankiconnect():
    global _ac_mod
    if _ac_mod is not None:
        return _ac_mod
    ext = _find_external_ankiconnect()
    if ext is not None:
        _ac_mod = ext
        return _ac_mod
    from . import ankiconnect as acmod
    _ac_mod = acmod
    return _ac_mod


def _port_in_use(port):
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.4)
    try:
        return s.connect_ex(("127.0.0.1", int(port))) == 0
    except Exception:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


def _ac_running(mod):
    try:
        ac = getattr(mod, "ac", None)
        if ac is None:
            return False
        srv = getattr(ac, "server", None)
        return bool(getattr(srv, "sock", None) is not None)
    except Exception:
        return False


def _ac_http_alive(port=None):
    try:
        if port is None:
            port = int(get_conf().get("webBindPort", 8765) or 8765)
        import json as _json
        data = _json.dumps({"action": "version", "version": 6}).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{int(port)}/",
            data=data,
            headers={"Content-Type": "application/json"},
        )
        with urllib.request.urlopen(req, timeout=2) as r:
            obj = _json.loads(r.read().decode("utf-8", "ignore"))
            return obj.get("result") is not None and obj.get("error") is None
    except Exception:
        return False


def ankiconnect_status_text(http_ok=None):
    try:
        conf = get_conf()
        mod = _ac_mod
        if mod is None:
            ext = _find_external_ankiconnect()
            if ext is not None:
                mod = ext
        running = _ac_running(mod) if mod is not None else False
        port = conf.get("webBindPort", 8765)
        addr = conf.get("webBindAddress", "127.0.0.1")
        err = ""
        try:
            lp = os.path.join(ADDON_DIR, "error.log")
            if os.path.isfile(lp):
                with open(lp, "r", encoding="utf-8", errors="ignore") as f:
                    err = f.read()[-1200:]
        except Exception:
            pass
        lines = [
            f"AnkiConnect switch: {'ON' if conf.get('ankiconnect') else 'OFF'}",
            f"Bind: {addr}:{port}",
            f"Server object running: {running}",
            f"HTTP check: {'menjawab OK' if http_ok is True else 'gagal/tidak menjawab' if http_ok is False else 'sedang dicek...'}",
            f"Modul: {'external' if mod is not None and mod is not _get_bundled_safe() else 'bundled' if mod is not None else 'belum dimuat'}",
        ]
        if err.strip():
            lines.append("---- error.log terakhir ----")
            lines.append(err[-600:])
        return "\n".join(lines)
    except Exception:
        return "Gagal membaca status AnkiConnect:\n" + traceback.format_exc()


def show_ankiconnect_status():
    base_text = ankiconnect_status_text(None)
    def worker():
        port = get_conf().get("webBindPort", 8765)
        ok = _ac_http_alive(port)
        text = ankiconnect_status_text(ok)
        _run_on_main(lambda: QMessageBox.information(mw, "AnkiConnect Status", text))
    threading.Thread(target=worker, daemon=True).start()


def _get_bundled_safe():
    try:
        return sys.modules.get(__name__ + ".ankiconnect")
    except Exception:
        return None


def _start_ac_module(mod):
    try:
        if hasattr(mod, "start_ankiconnect"):
            return bool(mod.start_ankiconnect())
        ac = getattr(mod, "ac", None)
        if ac is None:
            return False
        if getattr(ac, "timer", None) is None:
            ac.initLogging()
            ac.startWebServer()
        return True
    except Exception:
        log_error("ankiconnect start")
        return False


def _stop_ac_module(mod):
    try:
        if hasattr(mod, "stop_ankiconnect"):
            return bool(mod.stop_ankiconnect())
        ac = getattr(mod, "ac", None)
        if ac is None:
            return True
        if getattr(ac, "timer", None) is not None:
            try:
                ac.timer.stop()
            except Exception:
                pass
            ac.timer = None
        try:
            ac.server.close()
        except Exception:
            pass
        return True
    except Exception:
        log_error("ankiconnect stop")
        return False


def set_ankiconnect_enabled(enabled, save=True):
    global _ac_started
    conf = get_conf()
    conf["ankiconnect"] = bool(enabled)
    if save:
        save_conf(conf)
    try:
        mod = _get_ankiconnect()
        if enabled:
            if _ac_running(mod):
                _ac_started = True
                return
            ok = _start_ac_module(mod)
            if not ok:
                log_error("ankiconnect start failed")
            _ac_started = bool(ok)
        else:
            _stop_ac_module(mod)
            _ac_started = False
    except Exception:
        log_error("ankiconnect toggle")


def _bg_supported():
    try:
        import kioku_platform
        return hasattr(kioku_platform, "keep_running_in_background")
    except Exception:
        return False


def _bg_enabled():
    try:
        return bool(mw.pm.meta.get("kioku_keep_running_in_background"))
    except Exception:
        return False


def set_background_enabled(on):
    try:
        mw.pm.meta["kioku_keep_running_in_background"] = bool(on)
        pm = mw.pm
        pm.db.execute("update profiles set data = ? where name = ?", pm._pickle(pm.meta), "_global")
        pm.db.commit()
        import kioku_platform
        kioku_platform.keep_running_in_background(bool(on))
    except Exception:
        log_error("background toggle")


def system_is_dark():
    try:
        app = QGuiApplication.instance()
        if app is not None:
            scheme = app.styleHints().colorScheme()
            s = str(scheme)
            if "Dark" in s:
                return True
            if "Light" in s:
                return False
    except Exception:
        pass
    try:
        from aqt.theme import Theme
        t = mw.pm.theme()
        if t == Theme.DARK:
            return True
        if t == Theme.LIGHT:
            return False
    except Exception:
        pass
    try:
        from aqt.theme import theme_manager
        return bool(theme_manager.night_mode)
    except Exception:
        return False


def effective_dark():
    try:
        mode = get_conf().get("theme_mode", "system")
        if mode == "dark":
            return True
        if mode == "light":
            return False
    except Exception:
        pass
    return system_is_dark()


def _safe_insets():
    try:
        h = mw.windowHandle()
        if h is not None and hasattr(h, "safeAreaMargins"):
            m = h.safeAreaMargins()
            return (
                max(0, int(m.top())),
                max(0, int(m.right())),
                max(0, int(m.bottom())),
                max(0, int(m.left())),
            )
    except Exception:
        pass
    try:
        from kioku.windows import safe_area
        m = safe_area(mw)
        return (
            max(0, int(m.top())),
            max(0, int(m.right())),
            max(0, int(m.bottom())),
            max(0, int(m.left())),
        )
    except Exception:
        pass
    return (0, 0, 0, 0)


def _safe_vars_js(st=None, sr=None, sb=None, sl=None):
    if st is None:
        st, sr, sb, sl = _safe_insets()
    return (
        "(function(){try{var s=document.documentElement.style;"
        f"s.setProperty('--ml-safe-top','{int(st)}px');"
        f"s.setProperty('--ml-safe-right','{int(sr)}px');"
        f"s.setProperty('--ml-safe-bottom','{int(sb)}px');"
        f"s.setProperty('--ml-safe-left','{int(sl)}px');"
        "}catch(e){}})();"
    )


def _layout_metrics():
    try:
        wv = getattr(mw, "web", None)
        bv = getattr(mw, "bottomWeb", None)
        tv = getattr(mw, "toolbarWeb", None)
        wh = max(0, int(wv.height())) if wv is not None else 0
        bh = 0
        if bv is not None and bv.isVisible():
            try:
                bh = max(0, int(bv.height()))
            except Exception:
                bh = 0
        if bh <= 1:
            bh = 0
        overlay = bool(getattr(tv, "_ml_overlay", False)) if tv is not None else False
        th = 0
        if tv is not None and getattr(mw, "state", "") == "deckBrowser" and tv.isVisible() and not getattr(tv, "hidden", False):
            try:
                th = max(0, int(tv.height()))
            except Exception:
                th = 0
        if th <= 1:
            th = 0
        full = wh + bh if overlay else wh + bh + th
        return (wh, bh, max(1, full), th)
    except Exception:
        return (0, 0, 1, 0)


def _layout_vars_js():
    try:
        wh, bh, full, th = _layout_metrics()
        return (
            "(function(){try{var s=document.documentElement.style;"
            f"s.setProperty('--ml-full-h','{int(full)}px');"
            f"s.setProperty('--ml-main-h','{int(wh)}px');"
            f"s.setProperty('--ml-bar-h','{int(bh)}px');"
            f"s.setProperty('--ml-top-h','{int(th)}px');"
            "}catch(e){}})();"
        )
    except Exception:
        return ""


def _publish_safe_vars(force=False):
    try:
        if not is_mobile_device() or not _style_active():
            return
        ins = _safe_insets()
        metrics = _layout_metrics()
        key = (ins, metrics)
        if not force and getattr(mw, "_mobilelook_safe_key", None) == key:
            return
        mw._mobilelook_safe_key = key
        js = _safe_vars_js(*ins) + _layout_vars_js()
        for attr in ("web", "bottomWeb", "toolbarWeb"):
            ww = getattr(mw, attr, None)
            if ww is not None:
                try:
                    ww.eval(js)
                except Exception:
                    pass
    except Exception:
        pass


def _menu_bars():
    bars = []
    try:
        mb = getattr(mw, "menuBar", lambda: None)()
        if mb is not None:
            bars.append(mb)
    except Exception:
        pass
    try:
        fmb = getattr(getattr(mw, "form", None), "menubar", None)
        if fmb is not None and fmb not in bars:
            bars.append(fmb)
    except Exception:
        pass
    return bars


def _restore_native_menubar():
    try:
        for bar in _menu_bars():
            try:
                bar.setMaximumHeight(16777215)
                bar.setMinimumHeight(0)
                bar.setVisible(True)
                bar.show()
            except Exception:
                pass
    except Exception:
        pass


def style_menubar():
    try:
        if not is_mobile_device():
            return
        bars = _menu_bars()
        if _style_active():
            for bar in bars:
                _hide_native_menubar(bar)
            if bars and not getattr(mw, "_mobilelook_mb_timer", None):
                def _tick():
                    for bar in bars:
                        try:
                            if bar.isVisible() or bar.maximumHeight() != 0:
                                _hide_native_menubar(bar)
                        except Exception:
                            pass
                t = QTimer(mw)
                t.setInterval(400)
                t.timeout.connect(_tick)
                t.start()
                mw._mobilelook_mb_timer = t
            QTimer.singleShot(300, lambda: [_hide_native_menubar(b) for b in bars])
            QTimer.singleShot(1000, lambda: [_hide_native_menubar(b) for b in bars])
        else:
            try:
                t = getattr(mw, "_mobilelook_mb_timer", None)
                if t is not None:
                    t.stop()
                    mw._mobilelook_mb_timer = None
            except Exception:
                pass
            _restore_native_menubar()
    except Exception:
        pass


def _hide_native_menubar(mb):
    try:
        mb.hide()
        mb.setMaximumHeight(0)
        mb.setVisible(False)
    except Exception:
        pass


def _set_theme_mode(mode):
    try:
        if mode not in ("system", "light", "dark"):
            mode = "system"
        conf = get_conf()
        conf["theme_mode"] = mode
        save_conf(conf)
        refresh_ui()
        try:
            tb = getattr(getattr(mw, "toolbar", None), "web", None)
            if tb is not None:
                labels = {"system": "Sistem", "light": "Terang", "dark": "Gelap"}
                tb.eval(
                    "(function(){try{window.__ML_THEME_MODE=%s;"
                    "var b=document.getElementById('ml-theme-btn');"
                    "if(b)b.textContent='Tema: %s';"
                    "if(window.__mlApplyTheme)window.__mlApplyTheme();}catch(e){}})()"
                    % (json.dumps(mode), labels.get(mode, "Sistem"))
                )
        except Exception:
            pass
        try:
            _push_theme_to_open_pages()
            _restyle_all_mobile_windows()
        except Exception:
            pass
    except Exception:
        log_error("theme mode")


_ACTIVE_FADES = set()


def _popup_fade_in(w, duration=110):
    try:
        if w is None or not is_mobile_device():
            return
        if getattr(w, "_ml_fade_running", False):
            return
        w._ml_fade_running = True
        from aqt.qt import QPropertyAnimation, QEasingCurve
        try:
            w.setWindowOpacity(0.35)
        except Exception:
            pass
        anim = QPropertyAnimation(w, b"windowOpacity", w)
        anim.setDuration(int(duration))
        anim.setStartValue(0.35)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        def _done():
            try:
                w._ml_fade_running = False
                w._ml_fade_anim = None
                w.setWindowOpacity(1.0)
            except Exception:
                pass
        anim.finished.connect(_done)
        w._ml_fade_anim = anim
        anim.start()
    except Exception:
        try:
            w._ml_fade_running = False
        except Exception:
            pass


def _popup_theme_menu():
    try:
        conf = get_conf()
        cur = conf.get("theme_mode", "system")
        menu = QMenu(mw)
        for key, label in [("system", "Ikut Sistem"), ("light", "Terang (Putih)"), ("dark", "Gelap (Dark)")]:
            act = QAction(label, menu)
            act.setCheckable(True)
            act.setChecked(cur == key)
            act.triggered.connect(lambda checked=False, k=key: _set_theme_mode(k))
            menu.addAction(act)
        try:
            tb = getattr(getattr(mw, "toolbar", None), "web", None)
            if tb is not None:
                pos = tb.mapToGlobal(QPoint(max(8, tb.width() - 190), tb.height() + 2))
            else:
                pos = mw.mapToGlobal(QPoint(200, 90))
        except Exception:
            pos = mw.mapToGlobal(QPoint(200, 90))
        _style_popup_menu(menu)
        menu.popup(pos)
        QTimer.singleShot(0, lambda m=menu: _popup_fade_in(m, 100))
    except Exception:
        log_error("theme menu")


def _menu_bars():
    bars = []
    try:
        mb = getattr(mw, "menuBar", lambda: None)()
        if mb is not None:
            bars.append(mb)
    except Exception:
        pass
    try:
        fmb = getattr(getattr(mw, "form", None), "menubar", None)
        if fmb is not None and fmb not in bars:
            bars.append(fmb)
    except Exception:
        pass
    return bars


def _find_named_menu(name):
    try:
        want = (name or "").replace("&", "").strip().lower()
        for mb in _menu_bars():
            for act in mb.actions():
                txt = (act.text() or "").replace("&", "").strip().lower()
                if txt == want or txt.startswith(want):
                    menu = act.menu()
                    if menu is not None:
                        return menu
    except Exception:
        pass
    return None


def _has_leaderboard_menu():
    try:
        for mb in _menu_bars():
            for act in mb.actions():
                txt = (act.text() or "").replace("&", "").strip().lower()
                if "leaderboard" in txt:
                    return True
    except Exception:
        pass
    return False


def _popup_menu_by_name(name):
    try:
        menu = _find_named_menu(name)
        if menu is None:
            return
        try:
            tb = getattr(getattr(mw, "toolbar", None), "web", None)
            if tb is not None:
                pos = tb.mapToGlobal(QPoint(8, tb.height() + 2))
            else:
                pos = mw.mapToGlobal(QPoint(8, 90))
        except Exception:
            pos = mw.mapToGlobal(QPoint(8, 90))
        _style_popup_menu(menu)
        menu.popup(pos)
        QTimer.singleShot(0, lambda m=menu: _popup_fade_in(m, 100))
    except Exception:
        log_error("popup menu")


def _refit_bottom_bar():
    try:
        bw = getattr(mw, "bottomWeb", None)
        if bw is not None and hasattr(bw, "adjustHeightToFit"):
            bw.adjustHeightToFit()
    except Exception:
        pass


def _ensure_review_bottom_bar():
    """Di iOS tidak ada hover, jadi bottom bar review tidak boleh auto-hide.

    Preferensi desktop 'Hide bottom bar during review' mengandalkan mouse
    masuk ke area bawah untuk menampilkan bar kembali. Di layar sentuh bar
    bisa hilang permanen sehingga Show Answer / Again / Good tidak bisa
    ditekan. Paksa selalu tampil selama state review di mobile.
    """
    try:
        if not is_mobile_device() or not _style_active():
            return
        if getattr(mw, "state", "") != "review":
            return
        pm = getattr(mw, "pm", None)
        if pm is not None and hasattr(pm, "hide_bottom_bar"):
            try:
                if pm.hide_bottom_bar():
                    if hasattr(pm, "set_hide_bottom_bar"):
                        pm.set_hide_bottom_bar(False)
            except Exception:
                pass
        bw = getattr(mw, "bottomWeb", None)
        if bw is None:
            return
        try:
            if getattr(bw, "hidden", False) or not bw.isVisible():
                try:
                    bw.show()
                except Exception:
                    pass
        except Exception:
            pass
        try:
            if int(bw.height()) <= 1:
                bw.adjustHeightToFit()
        except Exception:
            pass
    except Exception:
        pass


def _open_add_sheet():
    try:
        dbweb = getattr(getattr(mw, "deckBrowser", None), "web", None)
        mainweb = getattr(mw, "web", None)
        if getattr(mw, "state", "") == "deckBrowser":
            web = dbweb if dbweb is not None else mainweb
        else:
            web = mainweb if mainweb is not None else dbweb
        if web is not None:
            web.eval("window.__mlOpenAddSheet && window.__mlOpenAddSheet();")
    except Exception:
        log_error("open add sheet")


def _reflow_filtered_deck_grid(form, grid_name, search_name, btn_name, label_limit_name, spin_name, label_order_name, combo_name):
    try:
        grid = getattr(form, grid_name, None)
        if grid is None:
            return
        search = getattr(form, search_name, None)
        btn = getattr(form, btn_name, None)
        label_limit = getattr(form, label_limit_name, None)
        spin = getattr(form, spin_name, None)
        label_order = getattr(form, label_order_name, None)
        combo = getattr(form, combo_name, None)
        for w in (search, btn, label_limit, spin, label_order, combo):
            if w is not None:
                grid.removeWidget(w)
        grid.setHorizontalSpacing(5)
        grid.setVerticalSpacing(6)
        try:
            grid.setContentsMargins(6, 8, 6, 8)
        except Exception:
            pass
        if search is not None:
            try:
                search.setMinimumWidth(0)
            except Exception:
                pass
            grid.addWidget(search, 1, 0, 1, 5)
        if btn is not None:
            try:
                btn.setFixedWidth(70)
            except Exception:
                pass
            grid.addWidget(btn, 1, 5, 1, 1)
        if label_limit is not None:
            grid.addWidget(label_limit, 2, 0, 1, 1)
        if spin is not None:
            try:
                spin.setFixedWidth(60)
            except Exception:
                pass
            grid.addWidget(spin, 2, 1, 1, 1)
        if label_order is not None:
            grid.addWidget(label_order, 2, 2, 1, 1)
        if combo is not None:
            try:
                from aqt.qt import QSizePolicy, QComboBox
                combo.setMinimumWidth(64)
                combo.setMaximumWidth(16777215)
                try:
                    combo.setSizeAdjustPolicy(
                        QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
                    )
                    combo.setMinimumContentsLength(6)
                except Exception:
                    pass
                combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
            except Exception:
                pass
            grid.addWidget(combo, 2, 3, 1, 3)
        try:
            for cidx, stretch in ((0, 0), (1, 0), (2, 0), (3, 1), (4, 1), (5, 0)):
                grid.setColumnStretch(cidx, stretch)
        except Exception:
            pass
    except Exception:
        pass


def _filtered_deck_qss(c):
    try:
        _ensure_ui_icons()
        check_path = os.path.join(WEB_DIR, "ml_check_white.svg").replace("\\", "/")
        chev_path = os.path.join(WEB_DIR, "ml_chev_dark.svg" if effective_dark() else "ml_chev_light.svg").replace("\\", "/")
    except Exception:
        check_path = ""
        chev_path = ""
    return _titlebar_qss(c) + f"""
QDialog {{
  background: {c['bg']}; color: {c['text']};
  font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
}}
QScrollArea#mlFilterScroll {{ border: none; background: transparent; }}
QWidget#mlFilterContent {{ background: transparent; }}
QWidget#mlFilterButtons {{ background: transparent; }}
QLabel {{ color: {c['text']}; font-size: 14px; background: transparent; }}
QGroupBox {{
  background: {c['card']}; border: 1px solid {c['sep']}; border-radius: 16px;
  margin-top: 13px; padding: 14px 10px 10px 10px;
  font-size: 12px; font-weight: 700; color: {c['muted']};
}}
QGroupBox::title {{
  subcontrol-origin: margin; subcontrol-position: top left; left: 12px; top: 3px;
  padding: 0 4px; color: {c['muted']}; background: transparent;
}}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
  background: {c['card2']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 10px;
  padding: 5px 8px; min-height: 22px; font-size: 14px;
  selection-background-color: {c['blue']}; selection-color: #ffffff;
}}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border-color: {c['blue']}; }}
QComboBox::drop-down {{ border: none; background: transparent; width: 22px; }}
QComboBox::down-arrow {{ image: url({chev_path}); width: 11px; height: 11px; }}
QComboBox QAbstractItemView {{
  background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 10px;
  selection-background-color: {c['blue']}; selection-color: #ffffff; outline: 0; padding: 4px;
}}
QPushButton {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 10px;
  padding: 7px 12px; min-height: 28px; font-size: 14px; font-weight: 600;
  font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
}}
QPushButton:pressed {{ background: {c['blue']}; color: #ffffff; }}
QPushButton:default {{ background: {c['blue']}; color: #ffffff; }}
QPushButton[label] {{ background: transparent; color: {c['blue']}; padding: 4px 6px; min-height: 0; border: none; font-weight: 500; }}
QPushButton[label="hint"] {{ color: {c['muted']}; }}
QCheckBox {{ color: {c['text']}; font-size: 14px; spacing: 8px; background: transparent; padding: 2px 0; }}
QCheckBox::indicator {{ width: 20px; height: 20px; border: 1.5px solid {c['sep']}; border-radius: 6px; background: {c['card2']}; }}
QCheckBox::indicator:checked {{ background: {c['blue']}; border-color: {c['blue']}; image: url({check_path}); }}
QScrollBar:vertical {{ width: 4px; background: transparent; margin: 2px 0; }}
QScrollBar::handle:vertical {{ background: {c['sep']}; border-radius: 2px; min-height: 28px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; width: 0; background: transparent; }}
QListWidget#mlFilterSuggest {{
  background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 12px;
  padding: 4px; font-size: 14px; outline: 0;
}}
QListWidget#mlFilterSuggest::item {{ padding: 9px 10px; border-radius: 8px; color: {c['text']}; }}
QListWidget#mlFilterSuggest::item:selected, QListWidget#mlFilterSuggest::item:hover {{
  background: {c['blue']}; color: #ffffff;
}}
QListWidget#mlFilterSuggest QScrollBar:vertical {{ width: 4px; background: transparent; margin: 2px 0; }}
QListWidget#mlFilterSuggest QScrollBar::handle:vertical {{ background: {c['sep']}; border-radius: 2px; min-height: 24px; }}
"""


def _filtered_deck_wrap_scroll(dlg):
    try:
        from aqt.qt import QScrollArea, QFrame, QAbstractScrollArea, QScroller
        form = getattr(dlg, "form", None)
        lay = dlg.layout()
        if form is None or lay is None or getattr(dlg, "_ml_fd_wrapped", False):
            return
        dlg._ml_fd_wrapped = True
        names = ("groupBox_3", "groupBox", "filter2group", "groupBox_2")
        groups = [getattr(form, n, None) for n in names]
        groups = [w for w in groups if w is not None]
        hint_btn = getattr(form, "hint_button", None)
        button_box = getattr(form, "buttonBox", None)
        # remove hint button from its old nested layout
        if hint_btn is not None:
            try:
                for l in dlg.findChildren(__import__("aqt.qt", fromlist=["QHBoxLayout"]).QHBoxLayout):
                    if l.indexOf(hint_btn) >= 0:
                        l.removeWidget(hint_btn)
            except Exception:
                pass
        # clear top-level dialog layout
        while lay.count():
            lay.takeAt(0)
        # scroll area
        scroll = QScrollArea(dlg)
        scroll.setObjectName("mlFilterScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        try:
            scroll.setMinimumHeight(80)
            scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        except Exception:
            pass
        content = QWidget()
        content.setObjectName("mlFilterContent")
        content.setAutoFillBackground(False)
        cl = QVBoxLayout(content)
        cl.setContentsMargins(8, 4, 8, 6)
        cl.setSpacing(8)
        try:
            from aqt.qt import QLayout
            cl.setSizeConstraint(QLayout.SizeConstraint.SetNoConstraint)
        except Exception:
            pass
        for w in groups:
            cl.addWidget(w)
        if hint_btn is not None:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.addStretch(1)
            row.addWidget(hint_btn)
            cl.addLayout(row)
        cl.addStretch(1)
        scroll.setWidget(content)
        try:
            scroll.setVerticalScrollMode(QAbstractScrollArea.ScrollMode.ScrollPerPixel)
        except Exception:
            pass
        try:
            scroll.viewport().setAutoFillBackground(False)
            scroll.setAutoFillBackground(False)
        except Exception:
            pass
        try:
            _grab_scroll_gesture(scroll)
        except Exception:
            pass
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(scroll, 1)
        if button_box is not None:
            bb_wrap = QWidget(dlg)
            bb_wrap.setObjectName("mlFilterButtons")
            bl = QHBoxLayout(bb_wrap)
            bl.setContentsMargins(10, 6, 10, 10)
            bl.addWidget(button_box)
            lay.addWidget(bb_wrap)
        dlg._ml_fd_scroll = scroll
        try:
            scroll.verticalScrollBar().valueChanged.connect(lambda _v: _hide_all_filter_suggest(dlg))
        except Exception:
            pass
    except Exception:
        log_error("filtered wrap scroll")


def _suggest_values_for_op(op, query):
    q = (query or "").strip().lower()
    vals = []
    try:
        if op == "deck":
            for d in mw.col.decks.all_names_and_ids():
                try:
                    dk = mw.col.decks.get(d.id)
                    if dk and dk.get("dyn"):
                        continue
                except Exception:
                    pass
                vals.append(d.name)
        elif op == "tag":
            vals = list(mw.col.tags.all())
        elif op == "note":
            vals = [m.name for m in mw.col.models.all_names_and_ids()]
        elif op == "card":
            seen = set()
            for m in mw.col.models.all():
                for t in m.get("tmpls", []) or []:
                    nm = t.get("name")
                    if nm and nm not in seen:
                        seen.add(nm)
                        vals.append(nm)
        elif op == "is":
            vals = ["new", "learn", "review", "due", "suspended", "buried", "user_buried", "sched_buried"]
        elif op == "flag":
            vals = ["0", "1", "2", "3", "4", "5", "6", "7"]
    except Exception:
        vals = []
    if q:
        vals = [v for v in vals if q in str(v).lower()]
    try:
        vals.sort(key=lambda v: (0 if str(v).lower().startswith(q) else 1, str(v).lower()))
    except Exception:
        pass
    return vals[:200]


def _format_suggest_value(op, value):
    value = str(value)
    if op in ("deck", "tag", "note", "card"):
        return '"' + value.replace('"', '\\"') + '"'
    return value


class _MLFilterSuggest(QObject):
    def __init__(self, dlg, edit, popup):
        super().__init__(dlg)
        self.dlg = dlg
        self.edit = edit
        self.popup = popup
        self.meta = None
        self.edit.textEdited.connect(self._on_text)
        self.popup.itemClicked.connect(self._pick)
        self.popup.itemActivated.connect(self._pick)
        try:
            self.edit.installEventFilter(self)
            self.dlg.installEventFilter(self)
        except Exception:
            pass
        self.popup.hide()

    def eventFilter(self, obj, ev):
        try:
            if obj is self.dlg and ev.type() in (QEvent.Type.Resize, QEvent.Type.Move, QEvent.Type.Hide, QEvent.Type.Close):
                self.popup.hide()
            elif obj is self.edit:
                if ev.type() == QEvent.Type.FocusOut:
                    QTimer.singleShot(180, self._maybe_hide)
                elif ev.type() == QEvent.Type.KeyPress:
                    if self.popup.isVisible():
                        k = ev.key()
                        if k in (Qt.Key.Key_Down, Qt.Key.Key_Up):
                            row = self.popup.currentRow()
                            cnt = self.popup.count()
                            if cnt:
                                if k == Qt.Key.Key_Down:
                                    row = 0 if row < 0 else min(cnt - 1, row + 1)
                                else:
                                    row = cnt - 1 if row < 0 else max(0, row - 1)
                                self.popup.setCurrentRow(row)
                                self.popup.scrollToItem(self.popup.item(row))
                            return True
                        elif k in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                            it = self.popup.currentItem()
                            if it is not None:
                                self._pick(it)
                                return True
                        elif k == Qt.Key.Key_Escape:
                            self.popup.hide()
                            return True
        except Exception:
            pass
        return False

    def _maybe_hide(self):
        try:
            if not self.edit.hasFocus():
                self.popup.hide()
        except Exception:
            pass

    def _on_text(self, _text):
        self.update_suggest()

    def update_suggest(self):
        try:
            text = self.edit.text()
            pos = self.edit.cursorPosition()
            before = text[:pos]
            import re as _re
            m = _re.search(r'(?:^|\s)(-?)(deck|tag|note|is|flag|card):("?)([^"]*)$', before, _re.I)
            if not m:
                self.popup.hide()
                return
            sign = m.group(1) or ""
            op = m.group(2).lower()
            query = m.group(4) or ""
            token_start = m.start(2) - len(sign)
            vals = _suggest_values_for_op(op, query)
            if not vals:
                self.popup.hide()
                return
            self.meta = {"sign": sign, "op": op, "start": token_start, "end": pos}
            try:
                self.dlg._ml_fd_active_ctrl = self
            except Exception:
                pass
            self.popup.clear()
            from aqt.qt import QListWidgetItem
            for v in vals:
                it = QListWidgetItem(str(v))
                it.setSizeHint(QSize(0, 40))
                it.setData(Qt.ItemDataRole.UserRole, str(v))
                self.popup.addItem(it)
            self.popup.setCurrentRow(0)
            self._place()
            self.popup.show()
            self.popup.raise_()
        except Exception:
            try:
                self.popup.hide()
            except Exception:
                pass

    def _place(self):
        try:
            dlg = self.dlg
            edit = self.edit
            if dlg.width() < 40 or dlg.height() < 40:
                return
            w = max(edit.width(), min(320, dlg.width() - 24))
            w = min(w, dlg.width() - 16)
            rows = min(self.popup.count(), 5)
            h = min(220, max(44, rows * 40 + 10))
            p = edit.mapTo(dlg, QPoint(0, edit.height() + 4))
            x = p.x()
            x = max(8, min(x, dlg.width() - w - 8))
            y = p.y()
            bottom = dlg.height() - 12
            try:
                bb = getattr(getattr(dlg, "form", None), "buttonBox", None)
                if bb is not None and bb.isVisible():
                    bottom = min(bottom, bb.mapTo(dlg, QPoint(0, 0)).y() - 6)
            except Exception:
                pass
            if y + h > bottom:
                top_pos = edit.mapTo(dlg, QPoint(0, 0)).y() - h - 4
                if top_pos >= 8:
                    y = top_pos
                else:
                    h = max(80, bottom - y)
            self.popup.setGeometry(int(x), int(y), int(w), int(h))
        except Exception:
            pass

    def _pick(self, item):
        try:
            if item is None or not self.meta:
                return
            if getattr(self.dlg, "_ml_fd_active_ctrl", None) is not self:
                return
            val = item.data(Qt.ItemDataRole.UserRole) or item.text()
            meta = self.meta
            text = self.edit.text()
            repl = meta["sign"] + meta["op"] + ":" + _format_suggest_value(meta["op"], val) + " "
            start = meta["start"]
            end = meta["end"]
            new_text = text[:start] + repl + text[end:]
            self.meta = None
            self.popup.hide()
            self.edit.setText(new_text)
            self.edit.setFocus()
            self.edit.setCursorPosition(start + len(repl))
        except Exception:
            try:
                self.popup.hide()
            except Exception:
                pass


def _hide_all_filter_suggest(dlg):
    try:
        for ctrl in getattr(dlg, "_ml_fd_suggest", []) or []:
            ctrl.popup.hide()
    except Exception:
        pass


def _filtered_deck_setup_suggest(dlg):
    try:
        from aqt.qt import QListWidget, QAbstractItemView, QScroller
        form = getattr(dlg, "form", None)
        if form is None or getattr(dlg, "_ml_fd_suggest_done", False):
            return
        dlg._ml_fd_suggest_done = True
        popup = QListWidget(dlg)
        popup.setObjectName("mlFilterSuggest")
        popup.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        popup.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        popup.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        popup.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        popup.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        popup.setUniformItemSizes(True)
        popup.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        popup.setTextElideMode(Qt.TextElideMode.ElideRight)
        try:
            _grab_scroll_gesture(popup)
        except Exception:
            pass
        ctrls = []
        for nm in ("search", "search_2"):
            ed = getattr(form, nm, None)
            if ed is not None:
                ctrls.append(_MLFilterSuggest(dlg, ed, popup))
        dlg._ml_fd_suggest = ctrls
        popup.hide()
    except Exception:
        log_error("filtered suggest setup")


def _prepare_filtered_deck_dialog(dlg, search=None):
    try:
        dlg.setWindowTitle("Filtered Deck")
        try:
            dlg.setMinimumSize(0, 0)
        except Exception:
            pass
        form = getattr(dlg, "form", None)
        if form is not None:
            _reflow_filtered_deck_grid(form, "gridLayout", "search", "search_button", "label_5", "limit", "label", "order")
            _reflow_filtered_deck_grid(form, "gridLayout_3", "search_2", "search_button_2", "label_6", "limit_2", "label_4", "order_2")
            ww = getattr(form, "previewDelayWidget", None)
            if ww is not None:
                try:
                    ww.setMinimumWidth(0)
                except Exception:
                    pass
            # Label ringkas agar dialog muat di layar iPhone 320-390px tanpa
            # memotong teks di sisi kanan.
            for attr, short, full in [
                ("resched", "Reschedule based on my answers", "Reschedule cards based on my answers in this deck"),
                ("secondFilter", "Enable second filter", "Enable second filter"),
                ("allow_empty", "Create deck even if empty", "Create/update this deck even if empty"),
                ("search_button", "Search", "Search"),
                ("search_button_2", "Search", "Search"),
                ("hint_button", "Show excluded cards", "Show any excluded cards"),
            ]:
                try:
                    ww2 = getattr(form, attr, None)
                    if ww2 is not None and hasattr(ww2, "setText"):
                        if attr in ("resched", "allow_empty", "hint_button"):
                            ww2.setText(short)
                            ww2.setToolTip(full)
                        else:
                            # tombol sudah pendek; jangan ubah label asli bila beda
                            if hasattr(ww2, "toolTip") and full:
                                ww2.setToolTip(full)
                except Exception:
                    pass
            for attr, short in [("label_5", "Limit"), ("label_6", "Limit"), ("label", "selected by"), ("label_4", "selected by")]:
                try:
                    ww2 = getattr(form, attr, None)
                    if ww2 is not None and hasattr(ww2, "setText"):
                        orig = (ww2.text() or "")
                        if len(orig) > len(short):
                            if not hasattr(ww2, "_ml_pref_full_text"):
                                ww2._ml_pref_full_text = orig
                                ww2.setToolTip(orig)
                            ww2.setText(short)
                except Exception:
                    pass
            try:
                form.gridLayout.invalidate()
                form.gridLayout_3.invalidate()
            except Exception:
                pass
            try:
                from aqt.qt import QGroupBox as _QGroupBox
            except Exception:
                _QGroupBox = None
            for gb in (dlg.findChildren(_QGroupBox) if _QGroupBox is not None else []):
                try:
                    lay_gb = gb.layout()
                    if lay_gb is not None:
                        gm = lay_gb.contentsMargins()
                        if gm.left() > 4 or gm.right() > 4:
                            lay_gb.setContentsMargins(4, gm.top(), 4, gm.bottom())
                except Exception:
                    pass
        _filtered_deck_wrap_scroll(dlg)
        try:
            c = _qt_palette(effective_dark())
            dlg.setStyleSheet(_filtered_deck_qss(c))
        except Exception:
            pass
        _filtered_deck_setup_suggest(dlg)
        try:
            from aqt.qt import QApplication
            scr = QApplication.primaryScreen()
            sw = scr.availableGeometry().width() if scr is not None else 0
            sh = scr.availableGeometry().height() if scr is not None else 0
            if sw:
                dlg.setMinimumWidth(0)
                dlg.setMinimumHeight(0)
                # Jangan biarkan dialog lebih lebar/tinggi dari layar.
                nw = min(526, sw)
                nh = min(620, max(360, sh - 20))
                try:
                    dlg.setMaximumWidth(sw)
                    dlg.resize(nw, nh)
                except Exception:
                    pass
        except Exception:
            pass
        def _clear_focus(_d=dlg):
            try:
                if _d.windowTitle() != "Filtered Deck":
                    _d.setWindowTitle("Filtered Deck")
                _d.form.search.clearFocus()
                _d.form.name.clearFocus()
                _d.setFocus()
            except Exception:
                pass
        for _ms in (60, 180, 420):
            QTimer.singleShot(_ms, _clear_focus)
        if search:
            done = {"done": False}
            def _on_loaded(dialog, deck, _d=dlg, _s=search, _done=done):
                if _done["done"]:
                    return
                if dialog is not _d:
                    try:
                        gui_hooks.filtered_deck_dialog_did_load_deck.remove(_on_loaded)
                    except Exception:
                        pass
                    return
                _done["done"] = True
                try:
                    _d.form.search.setText(_s)
                    _d.form.search.clearFocus()
                    _d.setFocus()
                    if _d.windowTitle() != "Filtered Deck":
                        _d.setWindowTitle("Filtered Deck")
                except Exception:
                    pass
                try:
                    gui_hooks.filtered_deck_dialog_did_load_deck.remove(_on_loaded)
                except Exception:
                    pass
            try:
                gui_hooks.filtered_deck_dialog_did_load_deck.append(_on_loaded)
            except Exception:
                pass
            def _fallback():
                if done["done"]:
                    return
                try:
                    if hasattr(dlg, "deck"):
                        done["done"] = True
                        dlg.form.search.setText(search)
                        dlg.form.search.clearFocus()
                        dlg.setFocus()
                except Exception:
                    pass
            QTimer.singleShot(700, _fallback)
    except Exception:
        log_error("prepare filtered dialog")


def _open_filtered_deck_dialog(search=None):
    try:
        from aqt.filtered_deck import FilteredDeckConfigDialog
        dlg = FilteredDeckConfigDialog(mw, 0)
        mw._mobilelook_filtered_dlg = dlg
        _prepare_filtered_deck_dialog(dlg, search)
        dlg.exec()
    except Exception:
        log_error("open filtered deck dialog")


def _confirm_delete_deck(did):
    """Konfirmasi sebelum menghapus deck.

    Anki 26 menaruh konfirmasi di menu desktop, bukan di DeckBrowser._delete.
    Action sheet mobile memanggil _delete langsung, jadi tanpa dialog ini satu
    tap "Hapus Deck" bisa langsung menghapus permanen.
    """
    try:
        name = ""
        try:
            name = mw.col.decks.name(did)
        except Exception:
            name = str(did)
        dlg = QDialog(mw)
        dlg.setWindowTitle("Hapus Deck")
        dlg.setModal(True)
        c = _qt_palette(effective_dark())
        dlg.setStyleSheet(
            _titlebar_qss(c)
            + f"""
QDialog {{ background: {c['bg']}; }}
QLabel#mlDelTitle {{ color: {c['text']}; font-size: 17px; font-weight: 700; background: transparent; }}
QLabel#mlDelBody {{ color: {c['muted']}; font-size: 14px; font-weight: 500; background: transparent; }}
"""
        )
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)
        title = QLabel("Hapus deck ini?")
        title.setObjectName("mlDelTitle")
        lay.addWidget(title)
        body = QLabel(
            f'"{name}" beserta seluruh kartu di dalamnya akan dihapus. '
            "Tindakan ini tidak bisa dibatalkan."
        )
        body.setObjectName("mlDelBody")
        body.setWordWrap(True)
        lay.addWidget(body)
        row = QHBoxLayout()
        row.setSpacing(10)
        btn_no = QPushButton("Batal")
        btn_yes = QPushButton("Hapus")
        base = (
            "QPushButton { border: none; border-radius: 12px; padding: 11px 16px; "
            "min-height: 44px; font-family: -apple-system, 'SF Pro Text', 'Helvetica Neue', sans-serif; "
            "font-size: 16px; font-weight: 600; } "
        )
        btn_no.setStyleSheet(
            base
            + f"QPushButton {{ background: {c['fill']}; color: {c['text']}; }} "
            + f"QPushButton:pressed {{ background: {c['blue']}; color: #ffffff; }}"
        )
        btn_yes.setStyleSheet(
            base
            + "QPushButton { background: #ff453a; color: #ffffff; } "
            + f"QPushButton:pressed {{ background: {c['fill']}; color: {c['text']}; }}"
        )
        for b in (btn_no, btn_yes):
            try:
                b.setAutoDefault(False)
                b.setDefault(False)
            except Exception:
                pass
            b.setMinimumHeight(44)
        try:
            btn_no.setDefault(True)
            btn_no.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            btn_yes.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        except Exception:
            pass
        row.addWidget(btn_no, 1)
        row.addWidget(btn_yes, 1)
        lay.addLayout(row)
        btn_no.clicked.connect(dlg.reject)
        btn_yes.clicked.connect(dlg.accept)
        dlg.setMinimumWidth(320)
        try:
            _clamp_mobile_dialog(dlg)
        except Exception:
            pass
        try:
            _popup_fade_in(dlg, 110)
        except Exception:
            pass
        try:
            QTimer.singleShot(0, btn_no.setFocus)
        except Exception:
            pass
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return False
        try:
            from aqt.operations.deck import remove_decks
            deck_name = mw.col.decks.name(did)
            QTimer.singleShot(
                0,
                lambda d=did, n=deck_name: remove_decks(
                    parent=mw, deck_ids=[d], deck_name=n
                ).run_in_background(),
            )
            return True
        except Exception:
            db = getattr(mw, "deckBrowser", None)
            fn = getattr(db, "_delete", None) if db is not None else None
            if fn is not None:
                QTimer.singleShot(0, lambda: fn(did))
                return True
        return False
    except Exception:
        log_error("confirm delete deck")
        return False


def on_js_message(handled, message, context):
    try:
        if not _style_active():
            return handled
        if isinstance(message, str) and message in ("ml_toggle_style", "ml_mode:toggle"):
            QTimer.singleShot(0, _animate_style_switch)
            return (True, None)
        if isinstance(message, str) and message.startswith("ml_sel_mode:"):
            return (True, None)
        if not _use_ios_ui() and not (
            isinstance(message, str) and message.startswith("ml_")
        ):
            return handled
        if isinstance(message, str) and message.startswith("ml_topbar_collapsed:"):
            try:
                val = message.split(":", 1)[1].strip() == "1"
                conf = get_conf()
                conf["topbar_collapsed"] = bool(val)
                save_conf(conf)
            except Exception:
                log_error("save topbar collapsed")
            return (True, None)
        if isinstance(message, str) and message.startswith("ml_ac:"):
            val = message.split(":", 1)[1].strip() == "1"
            set_ankiconnect_enabled(val, save=True)
            return (True, None)
        if isinstance(message, str) and message.startswith("ml_bg:"):
            val = message.split(":", 1)[1].strip() == "1"
            set_background_enabled(val)
            return (True, None)
        if isinstance(message, str) and message.startswith("ml_wp:"):
            val = message.split(":", 1)[1].strip() == "1"
            conf = get_conf()
            conf["wallpaper_enabled"] = bool(val)
            save_conf(conf)
            refresh_ui()
            return (True, None)
        if isinstance(message, str) and message.startswith("ml_menu:"):
            name = message.split(":", 1)[1].strip()
            QTimer.singleShot(0, lambda n=name: _popup_menu_by_name(n))
            return (True, None)
        if isinstance(message, str) and message == "ml_theme_menu":
            QTimer.singleShot(0, _popup_theme_menu)
            return (True, None)
        if isinstance(message, str) and message == "ml_bottom_fit":
            QTimer.singleShot(0, _refit_bottom_bar)
            return (True, None)
        if isinstance(message, str) and message == "ml_topbar_fit":
            def _fit_topbar():
                try:
                    tb = getattr(mw, "toolbarWeb", None)
                    if tb is not None and hasattr(tb, "adjustHeightToFit"):
                        tb.adjustHeightToFit()
                    _publish_safe_vars(True)
                except Exception:
                    pass
            QTimer.singleShot(0, _fit_topbar)
            QTimer.singleShot(90, _fit_topbar)
            QTimer.singleShot(220, _fit_topbar)
            return (True, None)
        if isinstance(message, str) and message == "ml_discord":
            QTimer.singleShot(0, lambda: QDesktopServices.openUrl(QUrl("https://discord.gg/philiaspace")))
            return (True, None)
        if isinstance(message, str) and message == "ml_philia":
            QTimer.singleShot(0, open_philia_tracker)
            return (True, None)
        if isinstance(message, str) and message == "ml_wallpaper_settings":
            QTimer.singleShot(0, open_settings)
            return (True, None)
        if isinstance(message, str) and message == "ml_add_card":
            QTimer.singleShot(0, lambda: mw.onAddCard())
            return (True, None)
        if isinstance(message, str) and message == "ml_export":
            QTimer.singleShot(0, lambda: mw.onExport())
            return (True, None)
        if isinstance(message, str) and message == "ml_addsheet":
            QTimer.singleShot(0, _open_add_sheet)
            return (True, None)
        if isinstance(message, str) and message == "ml_stats_pick_deck":
            def _pick_stats_deck(ctx=context):
                try:
                    w = None
                    if ctx is not None and type(ctx).__name__ == "NewDeckStats":
                        w = ctx
                    if w is None or not w.isVisible():
                        for cand in QApplication.topLevelWidgets():
                            if cand.isVisible() and type(cand).__name__ == "NewDeckStats":
                                w = cand
                                break
                    if w is not None:
                        dc = getattr(w, "deck_chooser", None)
                        if dc is not None:
                            dc.choose_deck()
                except Exception:
                    log_error("stats pick deck")
            QTimer.singleShot(0, _pick_stats_deck)
            return (True, None)
        if isinstance(message, str) and message.startswith("ml_collapse:"):
            parts = message.split(":")
            if len(parts) >= 3:
                try:
                    did = int(parts[1])
                    coll = parts[2].strip() == "1"
                except Exception:
                    return (True, None)
                def _save_collapse(d=did, c=coll):
                    try:
                        from anki.decks import DeckId, DeckCollapseScope
                        db = getattr(mw, "deckBrowser", None)
                        try:
                            rd = getattr(db, "_render_data", None)
                            if rd is not None:
                                node = mw.col.decks.find_deck_in_tree(rd.tree, DeckId(d))
                                if node is not None:
                                    node.collapsed = bool(c)
                        except Exception:
                            pass
                        try:
                            mw.col.decks.set_collapsed(deck_id=DeckId(d), collapsed=bool(c), scope=DeckCollapseScope.REVIEWER)
                        except TypeError:
                            mw.col.decks.set_collapsed(DeckId(d), bool(c), DeckCollapseScope.REVIEWER)
                    except Exception:
                        log_error("save collapse")
                QTimer.singleShot(0, _save_collapse)
            return (True, None)
        if isinstance(message, str) and message.startswith("ml_deck_order:"):
            try:
                raw = message.split(":", 1)[1]
                data = json.loads(urllib.parse.unquote(raw))
                if isinstance(data, dict):
                    clean = {}
                    for k, v in data.items():
                        if isinstance(v, list):
                            clean[str(k)] = [str(x) for x in v][:5000]
                    conf = get_conf()
                    conf["deck_order"] = clean
                    save_conf(conf)
            except Exception:
                log_error("deck order")
            return (True, None)
        if isinstance(message, str) and message == "ml_page_ready":
            try:
                cname = type(context).__name__ if context is not None else ""
            except Exception:
                cname = ""
            if cname == "DeckBrowser" and getattr(mw, "_ml_mode_active", False) and not getattr(mw, "_ml_mode_out", False):
                QTimer.singleShot(30, _finish_mode_switch)
            if cname in ("DeckBrowser", "Overview", "Reviewer"):
                if getattr(mw, "_ml_trans_active", False) and not getattr(mw, "_ml_trans_out", False):
                    QTimer.singleShot(15, _finish_page_transition)
            try:
                if _is_ios_runtime():
                    QTimer.singleShot(60, _ios_disable_webview_bounce)
            except Exception:
                pass
            try:
                QTimer.singleShot(0, lambda: _sync_web_bg_pause(force=True))
            except Exception:
                pass
            try:
                QTimer.singleShot(0, _apply_web_page_backgrounds)
            except Exception:
                pass
            return (True, None)
        if isinstance(message, str) and message == "ml_page_painted":
            try:
                cname = type(context).__name__ if context is not None else ""
                if cname != "TopToolbar":
                    mw._ml_topbar_hold_until = 0
                    if getattr(mw, "state", "") != "deckBrowser":
                        _update_topbar_for_state()
            except Exception:
                pass
            return (True, None)
        if isinstance(message, str) and message == "ml_pre_trans":
            QTimer.singleShot(0, _start_page_transition)
            return (True, None)
        if isinstance(message, str) and message.startswith("ml_dict_lookup:"):
            try:
                raw = message.split(":", 1)[1]
                payload = json.loads(raw)
                mod = _get_dict_mod()
                if mod is not None:
                    dbp = _dict_db_path()
                    if dbp:
                        resp = mod.lookup(dbp, payload)
                        _dict_eval_js(resp)
            except Exception:
                log_error("dict lookup")
            return (True, None)
        if isinstance(message, str) and message.startswith("ml_dict_kanji:"):
            try:
                raw = message.split(":", 1)[1]
                payload = json.loads(raw)
                mod = _get_dict_mod()
                if mod is not None:
                    dbp = _dict_db_path()
                    if dbp:
                        resp = mod.lookup_kanji(dbp, payload)
                        _dict_eval_js(resp)
            except Exception:
                log_error("dict kanji")
            return (True, None)
        if isinstance(message, str) and message.startswith("ml_nav:"):
            action = message.split(":", 1)[1].strip()
            if action == "decks":
                QTimer.singleShot(0, _start_page_transition)
            def _nav_act(a=action):
                try:
                    if a == "decks":
                        mw.moveToState("deckBrowser")
                    elif a == "add":
                        mw.onAddCard()
                    elif a == "browse":
                        mw.onBrowse()
                    elif a == "edit":
                        if getattr(mw, "state", "") == "review" and getattr(getattr(mw, "reviewer", None), "card", None):
                            mw.onEditCurrent()
                        else:
                            search = ""
                            try:
                                cur = mw.col.decks.current()
                                nm = (cur or {}).get("name")
                                if nm:
                                    esc = str(nm).replace("\\", "\\\\").replace('"', '\\"')
                                    search = f'deck:"{esc}"'
                            except Exception:
                                search = ""
                            try:
                                import aqt
                                if search:
                                    aqt.dialogs.open("Browser", mw, search=(search,))
                                else:
                                    mw.onBrowse()
                            except Exception:
                                mw.onBrowse()
                    elif a == "stats":
                        mw.onStats()
                    elif a == "more":
                        r = getattr(mw, "reviewer", None)
                        if r is not None:
                            fn = getattr(r, "_linkHandler", None)
                            if callable(fn):
                                fn("more")
                            else:
                                fn = getattr(r, "showContextMenu", None)
                                if callable(fn):
                                    fn()
                    elif a == "sync":
                        mw.on_sync_button_clicked()
                except Exception:
                    log_error("nav action " + str(a))
            QTimer.singleShot(0, _nav_act)
            return (True, None)
        if isinstance(message, str) and message == "ml_back":
            QTimer.singleShot(0, _start_page_transition)
            try:
                st = getattr(mw, "state", "")
                if st == "review":
                    mw.moveToState("overview")
                else:
                    mw.moveToState("deckBrowser")
            except Exception:
                pass
            return (True, None)
        if isinstance(message, str) and message.startswith("ml_dopt:"):
            parts = message.split(":")
            if len(parts) >= 3:
                action = parts[1]
                try:
                    did = int(parts[2])
                except Exception:
                    return (True, None)
                if action == "extract":
                    def _extract_deck(d=did):
                        try:
                            name = mw.col.decks.name(d)
                            if "::" not in name:
                                return
                            new_name = name.split("::")[-1].strip()
                            if not new_name:
                                return
                            try:
                                from aqt.operations.deck import rename_deck
                                rename_deck(parent=mw, deck_id=d, new_name=new_name).run_in_background()
                            except Exception:
                                try:
                                    mw.col.decks.rename(d, new_name)
                                except Exception:
                                    pass
                                try:
                                    mw.reset()
                                except Exception:
                                    pass
                        except Exception:
                            log_error("extract deck")
                    QTimer.singleShot(0, _extract_deck)
                    return (True, None)
                if action == "delete":
                    QTimer.singleShot(0, lambda d=did: _confirm_delete_deck(d))
                    return (True, None)
                db = getattr(mw, "deckBrowser", None)
                fn = None
                if action == "options":
                    try:
                        mw.col.decks.select(did)
                    except Exception:
                        pass
                    fn = getattr(db, "_options", None)
                elif action == "rename":
                    fn = getattr(db, "_rename", None)
                elif action == "export":
                    fn = getattr(db, "_export", None)
                if fn is not None:
                    try:
                        fn(did)
                    except Exception:
                        log_error("deck option action " + action)
                else:
                    try:
                        if action == "options":
                            mw.onDeckConf()
                    except Exception:
                        log_error("deck option fallback " + action)
            return (True, None)
        if isinstance(message, str) and message == "ml_filtered_new":
            def _open_filtered_new():
                search = None
                try:
                    cur = mw.col.decks.current()
                    nm = (cur or {}).get("name")
                    if nm:
                        esc = str(nm).replace("\\", "\\\\").replace('"', '\\"')
                        search = f'deck:"{esc}"'
                except Exception:
                    search = None
                _open_filtered_deck_dialog(search)
            QTimer.singleShot(0, _open_filtered_new)
            return (True, None)
        if isinstance(message, str) and message.startswith("ml_filtered:"):
            raw_ids = message.split(":", 1)[1].strip()
            ids = []
            for part in raw_ids.split(","):
                part = part.strip()
                if part:
                    try:
                        ids.append(int(part))
                    except Exception:
                        pass
            names = []
            for did in ids:
                try:
                    names.append(mw.col.decks.name(did))
                except Exception:
                    try:
                        d = mw.col.decks.get(did)
                        if d:
                            names.append(d["name"])
                    except Exception:
                        pass
            if names:
                def _esc(n):
                    return str(n).replace("\\", "\\\\").replace('"', '\\"')
                if len(names) == 1:
                    search = f'deck:"{_esc(names[0])}"'
                else:
                    search = " or ".join(f'deck:"{_esc(n)}"' for n in names)
                def _open_filtered():
                    _open_filtered_deck_dialog(search)
                QTimer.singleShot(0, _open_filtered)
            return (True, None)
        if isinstance(message, str) and message.startswith("open:"):
            QTimer.singleShot(0, _start_page_transition)
    except Exception:
        log_error("js message")
    return handled


def on_webview_will_set_content(web_content, context):
    try:
        conf = get_conf()
        if not _style_active(conf):
            return
        style = _ui_style(conf)
        name = type(context).__name__
        if name == "TopToolbar":
            try:
                enabled = bool(conf.get("ankiconnect", False))
                bg_supported = _bg_supported()
                bg_enabled = _bg_enabled()
                wp_enabled = bool(conf.get("wallpaper_enabled", True))
                has_lb = _has_leaderboard_menu()
                web_content.head += (
                    f"\n<script>window.__ML_AC_ENABLED = {'true' if enabled else 'false'};"
                    f"window.__ML_BG_SUPPORTED = {'true' if bg_supported else 'false'};"
                    f"window.__ML_BG_ENABLED = {'true' if bg_enabled else 'false'};"
                    f"window.__ML_WP_ENABLED = {'true' if wp_enabled else 'false'};"
                    f"window.__ML_HAS_LB = {'true' if has_lb else 'false'};"
                    f"window.__ML_UI_STYLE = {json.dumps(style)};"
                    f"window.__ML_TOPBAR_COLLAPSED = {'true' if conf.get('topbar_collapsed', False) else 'false'};"
                    f"window.__ML_IS_TOPBAR = true;"
                    "try{if(window.__ML_TOPBAR_COLLAPSED)document.documentElement.classList.add('ml-topbar-collapsed');}catch(e){}</script>\n"
                )
                menu_html = (
                    '<div class="ml-menu-bar" id="ml-menu-bar">'
                    '<div class="ml-menu-left">'
                    '<button type="button" class="ml-menu-btn" data-ml-menu="File">File</button>'
                    '<button type="button" class="ml-menu-btn" data-ml-menu="Edit">Edit</button>'
                    '<button type="button" class="ml-menu-btn" data-ml-menu="View">View</button>'
                    '<button type="button" class="ml-menu-btn" data-ml-menu="Tools">Tools</button>'
                    '<button type="button" class="ml-menu-btn" data-ml-menu="Help">Help</button>'
                    '</div>'
                    '<div class="ml-menu-right">'
                    '<span class="ml-menu-brand"><img class="ml-anki-logo" alt="Philia" src="data:image/png;base64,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">Philia Space</span>'
                    '</div>'
                    '</div>'
                )
                if "ml-menu-bar" not in (getattr(web_content, "body", "") or ""):
                    web_content.body = menu_html + (getattr(web_content, "body", "") or "")
            except Exception:
                pass
        css = css_for_context(context)
        if not css:
            return
        mode = conf.get("theme_mode", "system")
        if mode not in ("system", "light", "dark"):
            mode = "system"
        dark_default = "true" if system_is_dark() else "false"
        page_cls = ""
        if name in ("Editor", "NewEditor"):
            page_cls = "ml-editor"
        try:
            _dict_on = bool(_dict_available())
        except Exception:
            _dict_on = False
        theme_js = (
            "<script>(function(){try{"
            "window.__ML_THEME_MODE=" + json.dumps(mode) + ";"
            "window.__ML_PY_VERSION=" + json.dumps(str(ADDON_VERSION)) + ";"
            "window.__ML_UI_STYLE=" + json.dumps(style) + ";"
            "window.__ML_WP_SLOT=" + json.dumps(_wallpaper_slot_for_context(context)) + ";"
            "window.__ML_DICT_ENABLED=" + ("true" if _dict_on else "false") + ";"
            "window.__ML_DECK_ORDER=" + json.dumps(conf.get("deck_order") if isinstance(conf.get("deck_order"), dict) else {}) + ";"
            + _safe_vars_js() + _layout_vars_js() +
            "var PAGE_CLS=" + json.dumps(page_cls) + ";"
            "var mq=window.matchMedia&&window.matchMedia('(prefers-color-scheme: dark)');"
            "window.__mlApplyTheme=function(){var m=window.__ML_THEME_MODE||'system';"
            "var d=m==='dark'?true:m==='light'?false:(mq?mq.matches:" + dark_default + ");"
            "var h=document.documentElement;if(PAGE_CLS)h.classList.add(PAGE_CLS);"
            "h.classList.toggle('ml-dark',!!d);h.classList.toggle('ml-light',!d);"
            "try{h.style.colorScheme=d?'dark':'light';}catch(e){}};"
            "window.__mlApplyThemeMode=function(m){window.__ML_THEME_MODE=m||'system';window.__mlApplyTheme();};"
            "window.__mlApplyTheme();if(mq){if(mq.addEventListener)mq.addEventListener('change',function(){window.__mlApplyTheme();});"
            "else if(mq.addListener)mq.addListener(function(){window.__mlApplyTheme();});}}catch(e){}})();</script>\n"
        )
        if name == "DeckBrowser":
            try:
                if _use_ios_ui():
                    _ensure_topbar_overlay()
                    tb = getattr(mw, "toolbarWeb", None)
                    th = 0
                    if tb is not None:
                        try:
                            if tb.height() > 1:
                                th = int(tb.height())
                        except Exception:
                            th = 0
                        if th <= 1:
                            th = int(getattr(tb, "_ml_overlay_height", 0) or 0)
                    if th <= 1:
                        th = 101
                    web_content.head += f"\n<style>:root{{--ml-deck-top:{th}px;}}</style>\n"
            except Exception:
                pass
        is_hidden_bottom = name in ("DeckBrowserBottomBar", "OverviewBottomBar")
        is_editor_ctx = name in ("Editor", "NewEditor")
        if is_editor_ctx:
            # Halaman Editor memakai CSP ketat (inline script diblokir);
            # pakai script eksternal dari /_addons/ yang diizinkan CSP.
            web_content.head += f"\n<style id='mobile-look-style'>\n{css}\n</style>\n"
        else:
            web_content.head += theme_js + f"\n<style id='mobile-look-style'>\n{css}\n</style>\n"
        try:
            if is_editor_ctx:
                web_content.js.append(
                    f"/_addons/{PKG}/web/page_boot.js?page=editor&mode={mode}&dark={'1' if system_is_dark() else '0'}&v={ADDON_VERSION}"
                )
            elif not is_hidden_bottom:
                web_content.js.append(f"/_addons/{PKG}/web/mobile.js?v={ADDON_VERSION}")
        except Exception:
            pass
        if name in ("Reviewer", "ReviewerBottomBar"):
            for _d in (60, 200, 500, 900):
                try:
                    QTimer.singleShot(_d, lambda: _publish_safe_vars(True))
                except Exception:
                    pass
    except Exception as e:
        print("MobileLook error:", e)


def refresh_ui():
    try:
        mw.reset()
    except Exception:
        pass
    try:
        _ensure_wallpaper_slideshow()
    except Exception:
        pass
    try:
        QTimer.singleShot(0, lambda: _sync_web_bg_pause(force=True))
        QTimer.singleShot(250, lambda: _sync_web_bg_pause(force=True))
    except Exception:
        pass


def log_error(where):
    try:
        with open(os.path.join(ADDON_DIR, "error.log"), "a", encoding="utf-8") as f:
            f.write(f"\n=== {where} ===\n")
            f.write(traceback.format_exc())
    except Exception:
        pass


def show_error(parent, where, err):
    log_error(where)
    try:
        QMessageBox.warning(parent, "Philia UI Mobile", f"Gagal {where}: {err}")
    except Exception:
        pass


def _load_wallpaper_image(path):
    from urllib.parse import unquote
    candidates = [path]
    if path.startswith("file://"):
        candidates.append(unquote(path[7:]))
    img = QImage()
    for p in candidates:
        if not p:
            continue
        try:
            img = QImage(p)
            if not img.isNull():
                return img
        except Exception:
            pass
        try:
            with open(p, "rb") as f:
                data = f.read()
            img = QImage()
            if img.loadFromData(data) and not img.isNull():
                return img
        except Exception:
            pass
    return img


def pick_from_photos_ios(on_result):
    """Buka pemilih foto native iOS (Photos library). on_result(bytes|None, err|None)."""
    try:
        import ctypes
        from rubicon.objc import ObjCClass, ObjCInstance, objc_method
        from rubicon.objc.runtime import load_library

        cls = _PICKER_REF.get("delegate_cls")
        if cls is None:
            NSObject = ObjCClass("NSObject")

            class PickerDelegate(NSObject):
                @objc_method
                def imagePickerController_didFinishPickingMediaWithInfo_(self, picker, info):
                    try:
                        UIKit = load_library("UIKit")
                        UIKit.UIImageJPEGRepresentation.restype = ctypes.c_void_p
                        UIKit.UIImageJPEGRepresentation.argtypes = [ctypes.c_void_p, ctypes.c_float]
                        key = "UIImagePickerControllerOriginalImage"
                        try:
                            kp = ctypes.c_void_p.in_dll(UIKit, "UIImagePickerControllerOriginalImage").value
                            if kp:
                                key = ObjCInstance(kp)
                        except Exception:
                            pass
                        img = info.objectForKey_(key)
                        if img is None:
                            on_result(None, "Gambar tidak ditemukan")
                            return
                        ptr = UIKit.UIImageJPEGRepresentation(img.ptr, 0.92)
                        if not ptr:
                            on_result(None, "Gagal mengubah gambar")
                            return
                        data = ObjCInstance(ptr)
                        n = int(data.length)
                        buf = ctypes.create_string_buffer(n)
                        data.getBytes_length_(buf, n)
                        on_result(buf.raw, None)
                    except Exception as e:
                        log_error("ios picker callback")
                        on_result(None, str(e))
                    finally:
                        try:
                            picker.dismissViewControllerAnimated_completion_(True, None)
                        except Exception:
                            pass

                @objc_method
                def imagePickerControllerDidCancel_(self, picker):
                    on_result(None, None)
                    try:
                        picker.dismissViewControllerAnimated_completion_(True, None)
                    except Exception:
                        pass

            cls = PickerDelegate
            _PICKER_REF["delegate_cls"] = cls

        UIApplication = ObjCClass("UIApplication")
        UIImagePickerController = ObjCClass("UIImagePickerController")
        app = UIApplication.sharedApplication
        root = None
        try:
            windows = app.windows
            for i in range(int(windows.count)):
                w = windows.objectAtIndex_(i)
                if w.isKeyWindow:
                    root = w.rootViewController
                    break
        except Exception:
            pass
        if root is None:
            try:
                root = app.keyWindow.rootViewController
            except Exception:
                root = None
        if root is None:
            return False
        while True:
            try:
                p = root.presentedViewController
            except Exception:
                p = None
            if p is None:
                break
            root = p
        delegate = cls.alloc().init()
        picker = UIImagePickerController.alloc().init()
        picker.delegate = delegate
        _PICKER_REF["delegate"] = delegate
        _PICKER_REF["picker"] = picker
        root.presentViewController_animated_completion_(picker, True, None)
        return True
    except Exception:
        log_error("ios photo picker")
        return False


def _is_ios_device():
    try:
        home = os.path.expanduser("~").replace("\\", "/").lower()
        blob = (sys.platform + " " + platform.system() + " " + home).lower()
        if os.environ.get("MOBILELOOK_FORCE_MOBILE") == "1" and "ios" not in blob and "/var/mobile" not in blob and "/containers/data/application" not in blob:
            return False
        if "ios" in blob or "/var/mobile" in blob or "/containers/data/application" in blob:
            return True
    except Exception:
        pass
    return False


def _ios_top_view_controller():
    try:
        from rubicon.objc import ObjCClass
        UIApplication = ObjCClass("UIApplication")
        app = UIApplication.sharedApplication
        root = None
        try:
            windows = app.windows
            for i in range(int(windows.count)):
                w = windows.objectAtIndex_(i)
                if w.isKeyWindow:
                    root = w.rootViewController
                    break
        except Exception:
            pass
        if root is None:
            try:
                root = app.keyWindow.rootViewController
            except Exception:
                root = None
        if root is None:
            return None
        while True:
            try:
                p = root.presentedViewController
            except Exception:
                p = None
            if p is None:
                break
            root = p
        return root
    except Exception:
        return None


def _ios_doc_pick_deliver(path, err):
    cb = _PICKER_REF.get("doc_cb")
    if _PICKER_REF.get("doc_done"):
        return
    _PICKER_REF["doc_done"] = True
    if callable(cb):
        try:
            cb(path, err)
        except Exception:
            log_error("ios doc picker callback")


def _ios_copy_picked_url(url):
    import ctypes
    import tempfile
    import time as _time
    base_dir = os.path.join(tempfile.gettempdir(), "philia_dict_pick")
    try:
        os.makedirs(base_dir, exist_ok=True)
    except Exception:
        base_dir = tempfile.gettempdir()
    dst = os.path.join(base_dir, "philia_pick_%d_%d.zip" % (int(_time.time() * 1000), os.getpid()))
    started = False
    try:
        try:
            started = bool(url.startAccessingSecurityScopedResource())
        except Exception:
            started = False
        from rubicon.objc import ObjCClass
        ok = False
        try:
            NSURL = ObjCClass("NSURL")
            NSFileManager = ObjCClass("NSFileManager")
            dst_url = NSURL.fileURLWithPath_(dst)
            fm = NSFileManager.defaultManager
            ok = bool(fm.copyItemAtURL_toURL_error_(url, dst_url, None))
        except Exception:
            ok = False
        if not ok:
            NSData = ObjCClass("NSData")
            data = NSData.dataWithContentsOfURL_(url)
            if data is None:
                raise RuntimeError("File tidak bisa dibaca dari Files")
            n = int(data.length)
            if n <= 0:
                raise RuntimeError("File kosong")
            buf = ctypes.create_string_buffer(n)
            data.getBytes_length_(buf, n)
            with open(dst, "wb") as f:
                f.write(buf.raw)
        if not os.path.isfile(dst) or os.path.getsize(dst) <= 0:
            raise RuntimeError("Gagal menyalin file kamus")
        return dst
    finally:
        if started:
            try:
                url.stopAccessingSecurityScopedResource()
            except Exception:
                pass


def _ios_pick_zip(on_result):
    """Pilih file ZIP kamus dari aplikasi Files (iOS/Kioku)."""
    try:
        import ctypes
        from rubicon.objc import ObjCClass, ObjCInstance, objc_method

        _PICKER_REF["doc_cb"] = on_result
        _PICKER_REF["doc_done"] = False

        cls = _PICKER_REF.get("doc_delegate_cls")
        if cls is None:
            NSObject = ObjCClass("NSObject")

            class DocPickerDelegate(NSObject):
                @objc_method
                def documentPicker_didPickDocumentsAtURLs_(self, picker, urls):
                    try:
                        u = None
                        try:
                            u = urls.objectAtIndex_(0)
                        except Exception:
                            try:
                                u = urls[0]
                            except Exception:
                                u = None
                        if u is None:
                            _ios_doc_pick_deliver(None, "File tidak ditemukan")
                        else:
                            p = _ios_copy_picked_url(u)
                            _ios_doc_pick_deliver(p, None)
                    except Exception as e:
                        log_error("ios doc picker urls")
                        _ios_doc_pick_deliver(None, str(e))
                    finally:
                        try:
                            picker.dismissViewControllerAnimated_completion_(True, None)
                        except Exception:
                            pass

                @objc_method
                def documentPicker_didPickDocumentAtURL_(self, picker, url):
                    try:
                        p = _ios_copy_picked_url(url)
                        _ios_doc_pick_deliver(p, None)
                    except Exception as e:
                        log_error("ios doc picker url")
                        _ios_doc_pick_deliver(None, str(e))
                    finally:
                        try:
                            picker.dismissViewControllerAnimated_completion_(True, None)
                        except Exception:
                            pass

                @objc_method
                def documentPickerWasCancelled_(self, picker):
                    _ios_doc_pick_deliver(None, None)
                    try:
                        picker.dismissViewControllerAnimated_completion_(True, None)
                    except Exception:
                        pass

            cls = DocPickerDelegate
            _PICKER_REF["doc_delegate_cls"] = cls

        root = _ios_top_view_controller()
        if root is None:
            return False
        UIDocPicker = ObjCClass("UIDocumentPickerViewController")
        picker = None
        # iOS 14+: pakai UTType + asCopy kalau tersedia.
        try:
            try:
                ctypes.CDLL(
                    "/System/Library/Frameworks/UniformTypeIdentifiers.framework/UniformTypeIdentifiers"
                )
            except Exception:
                pass
            UTType = ObjCClass("UTType")
            ut = None
            try:
                ut = UTType.typeWithFilenameExtension_("zip")
            except Exception:
                ut = None
            if ut is None:
                try:
                    ut = UTType.typeWithIdentifier_("public.zip-archive")
                except Exception:
                    ut = None
            if ut is not None:
                try:
                    picker = UIDocPicker.alloc().initForOpeningContentTypes_asCopy_([ut], True)
                except Exception:
                    picker = UIDocPicker.alloc().initForOpeningContentTypes_([ut])
        except Exception:
            picker = None
        if picker is None:
            picker = UIDocPicker.alloc().initWithDocumentTypes_inMode_(["public.zip-archive", "public.data"], 0)
        delegate = cls.alloc().init()
        picker.delegate = delegate
        _PICKER_REF["doc_delegate"] = delegate
        _PICKER_REF["doc_picker"] = picker
        root.presentViewController_animated_completion_(picker, True, None)
        return True
    except Exception:
        log_error("ios doc picker")
        return False


def _settings_dialog_qss(c):
    try:
        _ensure_ui_icons()
    except Exception:
        pass
    check_path = os.path.join(WEB_DIR, "ml_check_white.svg").replace("\\", "/")
    chev_path = os.path.join(
        WEB_DIR, "ml_chev_dark.svg" if effective_dark() else "ml_chev_light.svg"
    ).replace("\\", "/")
    return _titlebar_qss(c) + f"""
QDialog {{ background: {c['bg']} !important; color: {c['text']} !important; }}
QWidget#mlSetCard {{
  background: {c['card']} !important; border: 1px solid {c['sep']} !important; border-radius: 16px !important;
}}
QLabel {{ color: {c['text']}; font-size: 14px; background: transparent; }}
QLabel#mlSetSection {{ color: {c['muted']}; font-size: 11px; font-weight: 800; letter-spacing: .6px; }}
QLabel#mlSetValue {{ color: {c['text']}; font-size: 15px; font-weight: 600; }}
QLabel#mlSetHint {{ color: {c['muted']}; font-size: 12px; }}
QLabel#mlSetStatus {{ color: {c['text']}; font-size: 13px; font-weight: 500; padding: 6px 0 2px 0; }}
QCheckBox, QRadioButton {{ color: {c['text']}; font-size: 14px; spacing: 8px; background: transparent; padding: 3px 0; }}
QCheckBox::indicator {{
  width: 20px; height: 20px; border: 1.5px solid {c['sep']}; border-radius: 6px; background: {c['card2']};
}}
QCheckBox::indicator:checked {{
  background: {c['blue']}; border-color: {c['blue']}; image: url({check_path});
}}
QCheckBox::indicator:disabled {{ background: {c['fill']}; border-color: {c['sep']}; }}
QRadioButton::indicator {{
  width: 20px; height: 20px; border: 1.5px solid {c['sep']}; border-radius: 10px; background: {c['card2']};
}}
QRadioButton::indicator:checked {{ background: #ffffff; border: 5px solid {c['blue']}; }}
QPushButton {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 12px;
  padding: 8px 10px; min-height: 38px; font-size: 14px; font-weight: 600;
}}
QPushButton:pressed {{ background: {c['blue']}; color: #ffffff; }}
QPushButton#mlSetSave {{ background: {c['blue']}; color: #ffffff; padding: 8px 14px; }}
QPushButton#mlSetClose {{ background: {c['fill']}; color: {c['text']}; padding: 8px 14px; }}
QWidget#mlSetHeader {{ background: transparent; }}
QLabel#mlSetTitle {{ color: {c['text']}; font-size: 17px; font-weight: 700; background: transparent; }}
QPushButton#mlSetDanger {{ color: {c['red']}; }}
QPushButton#mlSetReset {{ color: {c['blue']}; }}
QPushButton#mlSetSeg {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 10px;
  padding: 9px 10px; min-height: 36px; font-size: 14px; font-weight: 600;
}}
QPushButton#mlSetSeg:checked {{ background: {c['blue']}; color: #ffffff; }}
QComboBox {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 10px;
  padding: 8px 10px; min-height: 36px; font-size: 14px; font-weight: 600;
}}
QComboBox::drop-down {{ border: none; width: 22px; background: transparent; }}
QComboBox::down-arrow {{ image: url({chev_path}); width: 11px; height: 11px; }}
QSpinBox {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 10px;
  padding: 8px 10px; min-height: 36px; font-size: 14px; font-weight: 600;
}}
QSpinBox::up-button, QSpinBox::down-button {{ width: 22px; background: transparent; border: none; }}
QComboBox QAbstractItemView {{
  background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']};
  selection-background-color: {c['blue']}; selection-color: #ffffff; outline: 0; padding: 4px;
}}
QPushButton#mlSetStep {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 12px;
  padding: 0; min-width: 44px; max-width: 44px; min-height: 44px; max-height: 44px;
  font-size: 22px; font-weight: 500;
}}
QPushButton#mlSetStep:pressed {{ background: {c['blue']}; color: #ffffff; }}
QSlider {{ min-height: 36px; }}
QSlider::groove:horizontal {{ height: 6px; background: {c['sep']}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {c['blue']}; border-radius: 3px; }}
QSlider::handle:horizontal {{
  background: #ffffff; border: 1px solid rgba(0, 0, 0, .18); width: 26px; height: 26px; margin: -10px 0; border-radius: 13px;
}}
QSlider::handle:horizontal:pressed {{ background: #f2f2f7; border-color: {c['blue']}; }}
QScrollArea {{ border: none; background: {c['bg']}; }}
QScrollArea > QWidget > QWidget {{ background: {c['bg']}; }}
QWidget#mlSetBody {{ background: {c['bg']}; }}
QScrollBar:vertical, QScrollBar:horizontal {{
  width: 0px; height: 0px; background: transparent; margin: 0; border: none;
}}
QScrollBar::handle:vertical, QScrollBar::handle:horizontal {{
  background: transparent; min-height: 0; min-width: 0;
}}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{
  width: 0px; height: 0px; background: transparent; border: none;
}}
"""


def _confirm_remove_photo(parent, body_text, title_text="Hapus foto ini?"):
    try:
        dlg = QDialog(parent)
        dlg.setWindowTitle("Hapus")
        dlg.setModal(True)
        c = _qt_palette(effective_dark())
        dlg.setStyleSheet(
            _titlebar_qss(c)
            + f"""
QDialog {{ background: {c['bg']}; }}
QLabel#mlDelTitle {{ color: {c['text']}; font-size: 17px; font-weight: 700; background: transparent; }}
QLabel#mlDelBody {{ color: {c['muted']}; font-size: 14px; font-weight: 500; background: transparent; }}
"""
        )
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)
        title = QLabel(title_text)
        title.setObjectName("mlDelTitle")
        lay.addWidget(title)
        body = QLabel(body_text)
        body.setObjectName("mlDelBody")
        body.setWordWrap(True)
        lay.addWidget(body)
        row = QHBoxLayout()
        row.setSpacing(10)
        btn_no = QPushButton("Batal")
        btn_yes = QPushButton("Hapus")
        base = (
            "QPushButton { border: none; border-radius: 12px; padding: 11px 16px; "
            "min-height: 44px; font-family: -apple-system, 'SF Pro Text', 'Helvetica Neue', sans-serif; "
            "font-size: 16px; font-weight: 600; } "
        )
        btn_no.setStyleSheet(
            base
            + f"QPushButton {{ background: {c['fill']}; color: {c['text']}; }} "
            + f"QPushButton:pressed {{ background: {c['blue']}; color: #ffffff; }}"
        )
        btn_yes.setStyleSheet(
            base
            + "QPushButton { background: #ff453a; color: #ffffff; } "
            + f"QPushButton:pressed {{ background: {c['fill']}; color: {c['text']}; }}"
        )
        for b in (btn_no, btn_yes):
            try:
                b.setAutoDefault(False)
                b.setDefault(False)
            except Exception:
                pass
            b.setMinimumHeight(44)
        try:
            btn_no.setDefault(True)
            btn_no.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            btn_yes.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        except Exception:
            pass
        row.addWidget(btn_no, 1)
        row.addWidget(btn_yes, 1)
        lay.addLayout(row)
        btn_no.clicked.connect(dlg.reject)
        btn_yes.clicked.connect(dlg.accept)
        dlg.setMinimumWidth(320)
        try:
            _clamp_mobile_dialog(dlg)
        except Exception:
            pass
        try:
            _popup_fade_in(dlg, 110)
        except Exception:
            pass
        try:
            QTimer.singleShot(0, btn_no.setFocus)
        except Exception:
            pass
        return dlg.exec() == QDialog.DialogCode.Accepted
    except Exception:
        log_error("confirm remove photo")
        return False


def _dict_db_path():
    try:
        base = ""
        try:
            base = mw.pm.profileFolder()
        except Exception:
            base = ""
        if not base:
            try:
                base = os.path.dirname(mw.col.path)
            except Exception:
                base = ADDON_DIR
        return os.path.join(base, "philia_dict", "dict.sqlite")
    except Exception:
        return ""


def _dict_available():
    """Cek murah tanpa import sqlite3/modul kamus agar startup aman."""
    try:
        dbp = _dict_db_path()
        if not dbp:
            return False
        return os.path.isfile(dbp) and os.path.getsize(dbp) > 0
    except Exception:
        return False


def _dict_eval_js(resp):
    try:
        w = getattr(mw, "web", None)
        if w is None:
            return
        payload = (
            json.dumps(resp, ensure_ascii=False)
            .replace("\u2028", "\\u2028")
            .replace("\u2029", "\\u2029")
        )
        w.eval(
            "try{if(window.__mlDictReceive)window.__mlDictReceive(%s);}catch(e){}"
            % payload
        )
    except Exception:
        log_error("dict eval")


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Philia UI Mobile v{DISPLAY_VERSION} - Pengaturan")
        self.setMinimumWidth(320)
        self.conf = get_conf()
        self._pending_delete_files = []
        c = _qt_palette(effective_dark())

        from aqt.qt import QScrollArea, QFrame
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        # Header tetap di atas: Tutup / judul / Simpan selalu terlihat walau
        # konten di-scroll atau bagian bawah layar tertutup home indicator.
        header = QWidget(self)
        header.setObjectName("mlSetHeader")
        hl = QHBoxLayout(header)
        hl.setContentsMargins(14, 8, 14, 8)
        hl.setSpacing(8)
        btn_close = QPushButton("Tutup")
        btn_close.setObjectName("mlSetClose")
        btn_close.setAutoDefault(False)
        btn_close.setDefault(False)
        btn_close.setMinimumHeight(38)
        btn_save = QPushButton("Simpan")
        btn_save.setObjectName("mlSetSave")
        btn_save.setAutoDefault(False)
        btn_save.setDefault(False)
        btn_save.setMinimumHeight(38)
        btn_close.clicked.connect(self.reject)
        btn_save.clicked.connect(self.save_and_close)
        self.btn_close_top = btn_close
        self.btn_save_top = btn_save
        title = QLabel("Pengaturan")
        title.setObjectName("mlSetTitle")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        hl.addWidget(btn_close, 0)
        hl.addStretch(1)
        hl.addWidget(title, 0)
        hl.addStretch(1)
        hl.addWidget(btn_save, 0)
        self._header_lay = hl
        outer.addWidget(header, 0)
        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self._scroll.viewport().setAutoFillBackground(False)
        body = QWidget(self)
        body.setObjectName("mlSetBody")
        self._scroll.setWidget(body)
        outer.addWidget(self._scroll, 1)
        layout = QVBoxLayout(body)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(12)
        self._body_lay = layout

        def make_card():
            card = QWidget(body)
            card.setObjectName("mlSetCard")
            v = QVBoxLayout(card)
            v.setContentsMargins(14, 12, 14, 12)
            v.setSpacing(10)
            return card, v

        # Card 2: wallpaper
        card2, v2 = make_card()
        sec = QLabel("WALLPAPER")
        sec.setObjectName("mlSetSection")
        v2.addWidget(sec)
        self.wp_slot = "home"
        slot_row = QHBoxLayout()
        slot_row.setSpacing(6)
        self.wp_slot_btns = {}
        for key, label in [("home", "Beranda"), ("overview", "Overview"), ("review", "Review")]:
            sb = QPushButton(label)
            sb.setObjectName("mlSetSeg")
            sb.setCheckable(True)
            sb.setAutoExclusive(True)
            sb.setChecked(key == "home")
            sb.clicked.connect(lambda checked=False, k=key: self._select_wp_slot(k))
            slot_row.addWidget(sb, 1)
            self.wp_slot_btns[key] = sb
        v2.addLayout(slot_row)
        v2.setSpacing(12)
        v2.addSpacing(8)
        self.wall_label = QLabel("")
        self.wall_label.setWordWrap(True)
        self.wall_label.setObjectName("mlSetStatus")
        v2.addWidget(self.wall_label)
        self.wall_thumbs = QWidget(body)
        self.wall_thumbs_lay = QVBoxLayout(self.wall_thumbs)
        self.wall_thumbs_lay.setContentsMargins(0, 0, 0, 0)
        self.wall_thumbs_lay.setSpacing(0)
        self.wall_thumbs.hide()
        v2.addWidget(self.wall_thumbs)
        self.wall_hint = QLabel("Ketuk foto untuk menghapus")
        self.wall_hint.setObjectName("mlSetHint")
        self.wall_hint.hide()
        v2.addWidget(self.wall_hint)
        row = QHBoxLayout()
        row.setSpacing(8)
        pick_btn = QPushButton("Tambah Gambar")
        pick_btn.clicked.connect(self.pick_wallpaper)
        row.addWidget(pick_btn, 1)
        if is_mobile_device():
            photos_btn = QPushButton("Galeri Foto")
            photos_btn.clicked.connect(self.pick_photos)
            row.addWidget(photos_btn, 1)
        v2.addLayout(row)
        v2.addSpacing(4)
        clear_btn = QPushButton("Reset Wallpaper Halaman Ini")
        clear_btn.setObjectName("mlSetReset")
        clear_btn.clicked.connect(self.reset_wallpaper)
        v2.addWidget(clear_btn)
        self._update_wall_label()
        layout.addWidget(card2)

        # Card 2b: slideshow (fitur terpisah, foto sendiri)
        card_sl, vs = make_card()
        vs.setSpacing(12)
        sec_sl = QLabel("SLIDESHOW")
        sec_sl.setObjectName("mlSetSection")
        vs.addWidget(sec_sl)
        from aqt.qt import QComboBox
        self.slideshow_cb = QCheckBox("Aktifkan slideshow otomatis")
        self.slideshow_cb.setChecked(bool(self.conf.get("wallpaper_slideshow", False)))
        vs.addWidget(self.slideshow_cb)
        desc_sl = QLabel("Foto slideshow punya daftar sendiri, tidak diambil dari Beranda / Overview / Review. Tambah foto di sini sesuka banyak.")
        desc_sl.setWordWrap(True)
        desc_sl.setObjectName("mlSetHint")
        vs.addWidget(desc_sl)
        self.ss_label = QLabel("")
        self.ss_label.setWordWrap(True)
        self.ss_label.setObjectName("mlSetStatus")
        vs.addWidget(self.ss_label)
        self.ss_thumbs = QWidget(body)
        self.ss_thumbs_lay = QVBoxLayout(self.ss_thumbs)
        self.ss_thumbs_lay.setContentsMargins(0, 0, 0, 0)
        self.ss_thumbs_lay.setSpacing(0)
        self.ss_thumbs.hide()
        vs.addWidget(self.ss_thumbs)
        self.ss_hint = QLabel("Ketuk foto untuk menghapus")
        self.ss_hint.setObjectName("mlSetHint")
        self.ss_hint.hide()
        vs.addWidget(self.ss_hint)
        row_ss = QHBoxLayout()
        row_ss.setSpacing(8)
        ss_pick = QPushButton("Tambah Foto")
        ss_pick.clicked.connect(self.pick_slideshow_photos)
        row_ss.addWidget(ss_pick, 1)
        if is_mobile_device():
            ss_gal = QPushButton("Galeri Foto")
            ss_gal.clicked.connect(self.pick_slideshow_gallery)
            row_ss.addWidget(ss_gal, 1)
        vs.addLayout(row_ss)
        ss_reset = QPushButton("Reset Slideshow")
        ss_reset.setObjectName("mlSetReset")
        ss_reset.clicked.connect(self.reset_slideshow)
        vs.addWidget(ss_reset)
        try:
            cur_int = int(self.conf.get("wallpaper_interval", 60) or 60)
        except Exception:
            cur_int = 60
        cur_int = max(1, min(7200, cur_int))
        if cur_int >= 60 and cur_int % 60 == 0:
            unit_secs = 60
        else:
            unit_secs = 1
        self._interval_unit = unit_secs
        head_int = QHBoxLayout()
        head_int.setSpacing(6)
        lbl_int = QLabel("Ganti tiap")
        head_int.addWidget(lbl_int)
        head_int.addStretch(1)
        self.slideshow_val_label = QLabel("")
        self.slideshow_val_label.setObjectName("mlSetValue")
        head_int.addWidget(self.slideshow_val_label)
        vs.addLayout(head_int)
        unit_row = QHBoxLayout()
        unit_row.setSpacing(6)
        self.unit_sec_btn = QPushButton("Detik")
        self.unit_min_btn = QPushButton("Menit")
        for b, secs in ((self.unit_sec_btn, 1), (self.unit_min_btn, 60)):
            b.setObjectName("mlSetSeg")
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setAutoDefault(False)
            b.setDefault(False)
            try:
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            except Exception:
                pass
            b.setChecked(unit_secs == secs)
            unit_row.addWidget(b, 1)
        vs.addLayout(unit_row)
        self.slideshow_slider = QSlider(Qt.Orientation.Horizontal)
        self.slideshow_slider.setRange(1, 120)
        self.slideshow_slider.setMinimumHeight(40)
        self.slideshow_slider.setValue(max(1, min(120, cur_int // unit_secs)))

        def _update_int_label(*_a):
            try:
                val = int(self.slideshow_slider.value())
                unit_txt = "detik" if int(getattr(self, "_interval_unit", 1) or 1) == 1 else "menit"
                self.slideshow_val_label.setText(f"{val} {unit_txt}")
            except Exception:
                pass

        self.slideshow_slider.valueChanged.connect(_update_int_label)
        self.unit_sec_btn.clicked.connect(
            lambda _checked=False: self._set_interval_unit(1, _update_int_label)
        )
        self.unit_min_btn.clicked.connect(
            lambda _checked=False: self._set_interval_unit(60, _update_int_label)
        )
        _update_int_label()
        row_sl = QHBoxLayout()
        row_sl.setSpacing(8)
        self.slideshow_minus = QPushButton("−")
        self.slideshow_plus = QPushButton("+")
        for b, delta in ((self.slideshow_minus, -1), (self.slideshow_plus, 1)):
            b.setObjectName("mlSetStep")
            b.setFixedSize(44, 44)
            b.setAutoDefault(False)
            b.setDefault(False)
            try:
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            except Exception:
                pass
            b.clicked.connect(
                lambda _checked=False, d=delta: self.slideshow_slider.setValue(
                    max(
                        self.slideshow_slider.minimum(),
                        min(self.slideshow_slider.maximum(), self.slideshow_slider.value() + d),
                    )
                )
            )
        row_sl.addWidget(self.slideshow_minus, 0)
        row_sl.addWidget(self.slideshow_slider, 1)
        row_sl.addWidget(self.slideshow_plus, 0)
        vs.addLayout(row_sl)
        # Interval selalu bisa diatur (tidak dikunci oleh checkbox); biar tidak
        # terasa "tidak bisa dipencet" saat checkbox belum dicentang.
        for _w in (
            self.slideshow_slider,
            self.unit_sec_btn,
            self.unit_min_btn,
            self.slideshow_minus,
            self.slideshow_plus,
            lbl_int,
            self.slideshow_val_label,
        ):
            try:
                _w.setEnabled(True)
            except Exception:
                pass
        self._update_slideshow_label()
        layout.addWidget(card_sl)

        # Card 2c: kamus Yomitan/Yomichan
        card_dict, vdict = make_card()
        vdict.setSpacing(10)
        sec_dict = QLabel("KAMUS (YOMITAN / YOMICHAN)")
        sec_dict.setObjectName("mlSetSection")
        vdict.addWidget(sec_dict)
        desc_dict = QLabel(
            "Import file ZIP kamus Yomitan/Yomichan. Setelah terpasang, ketuk teks di kartu saat review untuk melihat arti; ketuk kanji untuk detail kanji."
        )
        desc_dict.setWordWrap(True)
        desc_dict.setObjectName("mlSetHint")
        vdict.addWidget(desc_dict)
        self.dict_status = QLabel("")
        self.dict_status.setWordWrap(True)
        self.dict_status.setObjectName("mlSetStatus")
        vdict.addWidget(self.dict_status)
        self.dict_list_wrap = QWidget(body)
        self._dict_list_lay = QVBoxLayout(self.dict_list_wrap)
        self._dict_list_lay.setContentsMargins(0, 0, 0, 0)
        self._dict_list_lay.setSpacing(8)
        vdict.addWidget(self.dict_list_wrap)
        self.dict_import_btn = QPushButton("Import Kamus (.zip)")
        self.dict_import_btn.clicked.connect(self.pick_dictionary_zip)
        vdict.addWidget(self.dict_import_btn)
        layout.addWidget(card_dict)
        self._dict_was_running = False
        self._dict_timer = QTimer(self)
        self._dict_timer.setInterval(220)
        self._dict_timer.timeout.connect(self._poll_dict_state)
        self._dict_timer.start()
        self._refresh_dict_list()
        self._poll_dict_state()

        # Card update: pengingat update otomatis
        card_upd, vupd = make_card()
        sec_upd = QLabel("UPDATE")
        sec_upd.setObjectName("mlSetSection")
        vupd.addWidget(sec_upd)
        self.update_notify_cb = QCheckBox("Ingatkan update otomatis")
        self.update_notify_cb.setChecked(bool(self.conf.get("update_notify", True)))
        vupd.addWidget(self.update_notify_cb)
        desc_upd = QLabel("Matikan kalau tidak mau notifikasi update muncul lagi saat membuka Kioku. Cek update manual tetap bisa lewat tombol di bawah atau Tools.")
        desc_upd.setWordWrap(True)
        desc_upd.setObjectName("mlSetHint")
        vupd.addWidget(desc_upd)
        btn_check_upd = QPushButton("Cek Update Sekarang")
        btn_check_upd.clicked.connect(lambda: check_for_updates(manual=True))
        vupd.addWidget(btn_check_upd)
        layout.addWidget(card_upd)

        # Card 3: slider
        card3, v3 = make_card()
        for label_text, attr, lo, hi, default, suffix in [
            ("Blur wallpaper", "blur_slider", 0, 30, int(self.conf.get("blur", 0)), "px"),
            ("Opacity foto", "opacity_slider", 20, 100, int(self.conf.get("opacity", 100)), "%"),
            ("Gelap overlay", "dim_slider", 0, 90, int(self.conf.get("dim", 35)), "%"),
        ]:
            head = QHBoxLayout()
            head.setSpacing(8)
            lbl = QLabel(label_text)
            head.addWidget(lbl)
            head.addStretch(1)
            val_lbl = QLabel(f"{max(lo, min(hi, default))}{suffix}")
            val_lbl.setObjectName("mlSetValue")
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            val_lbl.setMinimumWidth(46)
            head.addWidget(val_lbl)
            v3.addLayout(head)
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(lo, hi)
            slider.setValue(max(lo, min(hi, default)))
            slider.setTickInterval(5)
            slider.setTickPosition(QSlider.TickPosition.NoTicks)
            slider.setMinimumHeight(36)
            slider.valueChanged.connect(lambda v, l=val_lbl, s=suffix: l.setText(f"{v}{s}"))
            v3.addWidget(slider)
            setattr(self, attr, slider)
        layout.addWidget(card3)
        layout.addStretch(1)

        try:
            self._scroll.show()
            _grab_scroll_gesture(self._scroll)
        except Exception:
            pass

        self.setStyleSheet(_settings_dialog_qss(c))
        try:
            self._apply_safe_padding()
        except Exception:
            pass
        QTimer.singleShot(0, lambda: _popup_fade_in(self, 110))
        QTimer.singleShot(40, lambda: self._apply_safe_padding())
        QTimer.singleShot(180, lambda: self._apply_safe_padding())

    def _release_scroll(self):
        try:
            from aqt.qt import QScroller
            vp = self._scroll.viewport()
            QScroller.ungrabGesture(vp)
        except Exception:
            pass

    def done(self, r):
        try:
            if getattr(self, "_dict_timer", None) is not None:
                self._dict_timer.stop()
        except Exception:
            pass
        try:
            self._release_scroll()
        except Exception:
            pass
        try:
            return super().done(r)
        except Exception:
            return None

    def _apply_safe_padding(self):
        try:
            st, sr, sb, sl = _safe_insets()
        except Exception:
            st, sr, sb, sl = 0, 0, 0, 0
        try:
            if getattr(self, "_header_lay", None) is not None:
                self._header_lay.setContentsMargins(14 + sl, 8 + st, 14 + sr, 8)
        except Exception:
            pass
        try:
            if getattr(self, "_body_lay", None) is not None:
                self._body_lay.setContentsMargins(14 + sl, 12, 14 + sr, 14 + sb)
        except Exception:
            pass

    def _set_interval_unit(self, secs, update_cb=None):
        try:
            new_unit = 60 if int(secs) == 60 else 1
            cur_unit = int(getattr(self, "_interval_unit", 1) or 1)
            s = getattr(self, "slideshow_slider", None)
            if s is not None and new_unit != cur_unit:
                cur_total = max(1, int(s.value()) * cur_unit)
                if new_unit == 1:
                    # Detik: pertahankan durasi total (mis. 60 menit -> 3600
                    # detik), perluas range slider bila perlu.
                    new_val = max(1, min(7200, cur_total))
                    s.setRange(1, 7200 if new_val > 120 else 120)
                    s.setValue(new_val)
                else:
                    # Menit: bulatkan ke menit terdekat, minimal 1.
                    new_val = max(1, min(120, int(round(cur_total / 60.0)) or 1))
                    s.setRange(1, 120)
                    s.setValue(new_val)
            self._interval_unit = new_unit
            if callable(update_cb):
                update_cb()
        except Exception:
            pass

    def showEvent(self, ev):
        try:
            super().showEvent(ev)
        except Exception:
            pass
        try:
            QTimer.singleShot(0, lambda: self._apply_safe_padding())
            QTimer.singleShot(120, lambda: self._apply_safe_padding())
        except Exception:
            pass

    def _refresh_thumbs(self, wrap, files, active=None, on_delete=None):
        try:
            from aqt.qt import QGridLayout, QPixmap, QImageReader, QToolButton, QIcon
            if wrap is None:
                return
            lay = wrap.layout()
            if lay is None:
                return

            def _clear_layout(l):
                while l is not None and l.count():
                    it = l.takeAt(0)
                    if it is None:
                        continue
                    w = it.widget()
                    if w is not None:
                        try:
                            w.setParent(None)
                        except Exception:
                            pass
                        w.deleteLater()
                    else:
                        sub = it.layout()
                        if sub is not None:
                            _clear_layout(sub)
                            try:
                                sub.deleteLater()
                            except Exception:
                                pass

            _clear_layout(lay)
            if not files:
                wrap.hide()
                return
            c = _qt_palette(effective_dark())
            grid = QGridLayout()
            grid.setContentsMargins(0, 0, 0, 0)
            grid.setSpacing(6)
            cols = 4
            for i, n in enumerate(files):
                btn = QToolButton()
                btn.setFixedSize(56, 56)
                btn.setIconSize(QSize(50, 50))
                btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonIconOnly)
                btn.setAutoRaise(False)
                pm = QPixmap()
                path = os.path.join(WEB_DIR, n)
                try:
                    # Decode langsung di ukuran thumbnail supaya daftar foto
                    # banyak tidak berat / kedap-kedip saat dibuka.
                    rd = QImageReader(path)
                    sz = rd.size()
                    if sz.isValid() and sz.width() > 0 and sz.height() > 0:
                        scaled = sz.scaled(
                            56,
                            56,
                            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                        )
                        rd.setScaledSize(scaled)
                        img = rd.read()
                        if not img.isNull():
                            pm = QPixmap.fromImage(img)
                except Exception:
                    pm = QPixmap()
                if pm.isNull():
                    pm = QPixmap(path)
                if not pm.isNull():
                    if pm.width() > 56 or pm.height() > 56:
                        pm = pm.scaled(
                            56,
                            56,
                            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                            Qt.TransformationMode.SmoothTransformation,
                        )
                    if pm.width() > 56 or pm.height() > 56:
                        x = max(0, (pm.width() - 56) // 2)
                        y = max(0, (pm.height() - 56) // 2)
                        pm = pm.copy(x, y, 56, 56)
                    btn.setIcon(QIcon(pm))
                border = "1px solid %s" % c["sep"]
                btn.setStyleSheet(
                    "QToolButton { border: %s; border-radius: 10px; background: %s; padding: 0; } "
                    "QToolButton:pressed { background: %s; }"
                    % (border, c["card2"], c["fill"])
                )
                btn.setToolTip("Ketuk untuk menghapus foto")
                if on_delete is not None:
                    btn.clicked.connect(lambda _checked=False, fn=n: on_delete(fn))
                badge = QLabel("×", btn)
                badge.setFixedSize(18, 18)
                badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
                try:
                    badge.setAttribute(
                        Qt.WidgetAttribute.WA_TransparentForMouseEvents, True
                    )
                except Exception:
                    pass
                badge.setStyleSheet(
                    "QLabel { background: #ff453a; color: #ffffff; "
                    "border: 1.5px solid rgba(0,0,0,.35); border-radius: 9px; "
                    "font-size: 12px; font-weight: 800; padding: 0; }"
                )
                badge.move(56 - 18 - 2, 2)
                badge.show()
                grid.addWidget(btn, i // cols, i % cols)
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(0)
            row.addLayout(grid)
            row.addStretch(1)
            lay.addLayout(row)
            wrap.show()
        except Exception:
            pass

    def _wp_slots(self):
        return _normalize_wallpaper_slots(self.conf)

    def _ui_wall_list(self, slot=None):
        try:
            slot = slot or getattr(self, "wp_slot", "home")
            slots = self._wp_slots()
            return list((slots.get(slot) or {}).get("list") or [])
        except Exception:
            return []

    def _select_wp_slot(self, key):
        try:
            if key not in _WALLPAPER_SLOTS:
                key = "home"
            self.wp_slot = key
            btn = getattr(self, "wp_slot_btns", {}).get(key)
            if btn is not None:
                btn.setChecked(True)
            self._update_wall_label()
        except Exception:
            pass

    def _update_wall_label(self):
        try:
            slot = getattr(self, "wp_slot", "home")
            label = _WALLPAPER_SLOT_LABELS.get(slot, "Beranda")
            slots = self._wp_slots()
            files = list((slots.get(slot) or {}).get("list") or [])
            active = (slots.get(slot) or {}).get("active") or ""
            if not files:
                if slot == "home":
                    self.wall_label.setText(f"{label}: belum ada gambar")
                else:
                    home_active = (slots.get("home") or {}).get("active") or ""
                    self.wall_label.setText(f"{label}: {'ikut Beranda' if home_active else 'belum ada gambar'}")
            else:
                self.wall_label.setText(f"{label}: {len(files)} gambar")
            try:
                if getattr(self, "wall_hint", None) is not None:
                    self.wall_hint.setVisible(bool(files))
            except Exception:
                pass
            self._refresh_thumbs(
                getattr(self, "wall_thumbs", None),
                files,
                active,
                on_delete=self._remove_wall_photo,
            )
        except Exception:
            pass

    def _update_slideshow_label(self):
        try:
            photos = _slideshow_photo_list(self.conf)
            if photos:
                self.ss_label.setText(f"Slideshow: {len(photos)} foto")
            else:
                self.ss_label.setText("Slideshow: belum ada foto")
            try:
                if getattr(self, "ss_hint", None) is not None:
                    self.ss_hint.setVisible(bool(photos))
            except Exception:
                pass
            self._refresh_thumbs(
                getattr(self, "ss_thumbs", None),
                photos,
                self.conf.get("wallpaper_slideshow_active") or "",
                on_delete=self._remove_slideshow_photo,
            )
        except Exception:
            pass

    def _apply_slideshow_image(self, img):
        try:
            if img is None or img.isNull():
                QMessageBox.warning(
                    self,
                    "Philia UI Mobile",
                    "Gambar tidak bisa dibaca. Coba pilih foto lain atau file JPG/PNG.",
                )
                return False
            max_side = 2200
            if img.width() > max_side or img.height() > max_side:
                img = img.scaled(
                    max_side,
                    max_side,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            try:
                names = set(f for f in os.listdir(WEB_DIR) if f.startswith("wallpaper_ss_"))
            except Exception:
                names = set()
            for n in list(self.conf.get("wallpaper_slideshow_photos") or []):
                if isinstance(n, str):
                    names.add(n)
            max_i = 0
            for n in names:
                m = re.match(r"wallpaper_ss_(\d+)\.", n)
                if m:
                    try:
                        max_i = max(max_i, int(m.group(1)))
                    except Exception:
                        pass
            idx = max_i + 1
            dst_name = f"wallpaper_ss_{idx}.jpg"
            dst = os.path.join(WEB_DIR, dst_name)
            ok = img.save(dst, "JPEG", 92)
            if not ok:
                dst_name = f"wallpaper_ss_{idx}.png"
                dst = os.path.join(WEB_DIR, dst_name)
                ok = img.save(dst, "PNG")
            if not ok:
                QMessageBox.warning(self, "Philia UI Mobile", "Gagal menyimpan foto slideshow.")
                return False
            for f in os.listdir(WEB_DIR):
                if f.startswith("wallpaper_blur"):
                    try:
                        os.remove(os.path.join(WEB_DIR, f))
                    except Exception:
                        pass
            photos = _slideshow_photo_list(self.conf)
            if dst_name not in photos:
                photos.append(dst_name)
            self.conf["wallpaper_slideshow_photos"] = photos
            self.conf["wallpaper_slideshow_active"] = dst_name
            self._update_slideshow_label()
            return True
        except Exception as e:
            show_error(self, "menyimpan foto slideshow", e)
            return False

    def pick_slideshow_photos(self):
        try:
            paths = []
            try:
                paths, _ = QFileDialog.getOpenFileNames(
                    self,
                    "Tambah foto slideshow",
                    os.path.expanduser("~"),
                    "Gambar (*.png *.jpg *.jpeg *.webp *.gif *.bmp *.heic *.heif)",
                )
            except Exception:
                paths = []
            if not paths:
                path, _ = QFileDialog.getOpenFileName(
                    self,
                    "Tambah foto slideshow",
                    os.path.expanduser("~"),
                    "Gambar (*.png *.jpg *.jpeg *.webp *.gif *.bmp *.heic *.heif)",
                )
                if path:
                    paths = [path]
            if not paths:
                return
            for path in paths:
                img = _load_wallpaper_image(path)
                if not self._apply_slideshow_image(img):
                    break
        except Exception as e:
            show_error(self, "memilih foto slideshow", e)

    def pick_slideshow_gallery(self):
        def done(data, err):
            try:
                if err:
                    QMessageBox.warning(self, "Philia UI Mobile", f"Gagal ambil foto: {err}")
                    return
                if data is None:
                    return
                img = QImage()
                ok = img.loadFromData(data)
                if not ok or img.isNull():
                    QMessageBox.warning(self, "Philia UI Mobile", "Foto tidak bisa dibaca.")
                    return
                self._apply_slideshow_image(img)
            except Exception as e:
                show_error(self, "memproses foto slideshow", e)

        try:
            started = pick_from_photos_ios(done)
            if not started:
                self.pick_slideshow_photos()
        except Exception as e:
            show_error(self, "membuka galeri foto", e)

    def _remove_slideshow_photo(self, name):
        try:
            photos = _slideshow_photo_list(self.conf)
            if name not in photos:
                return
            if not _confirm_remove_photo(
                self,
                "Foto ini akan dihapus dari slideshow. Perubahan tersimpan setelah kamu menekan Simpan.",
            ):
                return
            photos = [p for p in photos if p != name]
            self.conf["wallpaper_slideshow_photos"] = photos
            if self.conf.get("wallpaper_slideshow_active") not in photos:
                self.conf["wallpaper_slideshow_active"] = photos[0] if photos else ""
            try:
                self._pending_delete_files.append(name)
            except Exception:
                pass
            self._update_slideshow_label()
        except Exception as e:
            show_error(self, "menghapus foto slideshow", e)

    def _remove_wall_photo(self, name):
        try:
            slot = getattr(self, "wp_slot", "home")
            label = _WALLPAPER_SLOT_LABELS.get(slot, "Beranda")
            slots = self._wp_slots()
            entry = slots.get(slot) or {"list": [], "active": ""}
            lst = list(entry.get("list") or [])
            if name not in lst:
                return
            if not _confirm_remove_photo(
                self,
                f"Gambar ini akan dihapus dari {label}. Perubahan tersimpan setelah kamu menekan Simpan.",
            ):
                return
            lst = [n for n in lst if n != name]
            entry["list"] = lst
            if entry.get("active") not in lst:
                entry["active"] = lst[0] if lst else ""
            slots[slot] = entry
            self.conf["wallpaper_slots"] = slots
            home = slots.get("home") or {}
            self.conf["wallpaper"] = home.get("active") or ""
            self.conf["wallpaper_list"] = list(home.get("list") or [])
            try:
                self._pending_delete_files.append(name)
            except Exception:
                pass
            self._update_wall_label()
        except Exception as e:
            show_error(self, "menghapus wallpaper", e)

    def reset_slideshow(self):
        try:
            photos = _slideshow_photo_list(self.conf)
            self.conf["wallpaper_slideshow_photos"] = []
            self.conf["wallpaper_slideshow_active"] = ""
            # Jangan hapus file sekarang; kalau dialog ditutup tanpa Simpan,
            # foto lama harus tetap ada. Hapus ditunda sampai save_and_close.
            try:
                self._pending_delete_files.extend(photos)
            except Exception:
                pass
            for f in os.listdir(WEB_DIR):
                if f.startswith("wallpaper_blur"):
                    try:
                        os.remove(os.path.join(WEB_DIR, f))
                    except Exception:
                        pass
            self._update_slideshow_label()
        except Exception as e:
            show_error(self, "reset slideshow", e)

    def _apply_image(self, img):
        try:
            if img is None or img.isNull():
                QMessageBox.warning(
                    self,
                    "Philia UI Mobile",
                    "Gambar tidak bisa dibaca. Coba pilih foto lain atau file JPG/PNG.",
                )
                return False
            max_side = 2200
            if img.width() > max_side or img.height() > max_side:
                img = img.scaled(
                    max_side,
                    max_side,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            try:
                names = set(f for f in os.listdir(WEB_DIR) if f.startswith("wallpaper_slide_"))
            except Exception:
                names = set()
            slots = self._wp_slots()
            for k in _WALLPAPER_SLOTS:
                for n in list((slots.get(k) or {}).get("list") or []):
                    names.add(n)
            max_i = 0
            for n in names:
                m = re.match(r"wallpaper_slide_(\d+)\.", n)
                if m:
                    try:
                        max_i = max(max_i, int(m.group(1)))
                    except Exception:
                        pass
            idx = max_i + 1
            dst_name = f"wallpaper_slide_{idx}.jpg"
            dst = os.path.join(WEB_DIR, dst_name)
            ok = img.save(dst, "JPEG", 92)
            if not ok:
                dst_name = f"wallpaper_slide_{idx}.png"
                dst = os.path.join(WEB_DIR, dst_name)
                ok = img.save(dst, "PNG")
            if not ok:
                QMessageBox.warning(self, "Philia UI Mobile", "Gagal menyimpan wallpaper.")
                return False
            for f in os.listdir(WEB_DIR):
                if f.startswith("wallpaper_blur"):
                    try:
                        os.remove(os.path.join(WEB_DIR, f))
                    except Exception:
                        pass
            slot = getattr(self, "wp_slot", "home")
            entry = slots.get(slot) or {"list": [], "active": ""}
            lst = list(entry.get("list") or [])
            if dst_name not in lst:
                lst.append(dst_name)
            entry["list"] = lst
            entry["active"] = dst_name
            slots[slot] = entry
            self.conf["wallpaper_slots"] = slots
            home = slots.get("home") or {}
            self.conf["wallpaper"] = home.get("active") or ""
            self.conf["wallpaper_list"] = list(home.get("list") or [])
            self._update_wall_label()
            return True
        except Exception as e:
            show_error(self, "menyimpan wallpaper", e)
            return False

    def pick_wallpaper(self):
        try:
            paths = []
            try:
                paths, _ = QFileDialog.getOpenFileNames(
                    self,
                    "Tambah wallpaper",
                    os.path.expanduser("~"),
                    "Gambar (*.png *.jpg *.jpeg *.webp *.gif *.bmp *.heic *.heif)",
                )
            except Exception:
                paths = []
            if not paths:
                path, _ = QFileDialog.getOpenFileName(
                    self,
                    "Tambah wallpaper",
                    os.path.expanduser("~"),
                    "Gambar (*.png *.jpg *.jpeg *.webp *.gif *.bmp *.heic *.heif)",
                )
                if path:
                    paths = [path]
            if not paths:
                return
            for path in paths:
                img = _load_wallpaper_image(path)
                if not self._apply_image(img):
                    break
        except Exception as e:
            show_error(self, "memilih wallpaper", e)

    def pick_photos(self):
        def done(data, err):
            try:
                if err:
                    QMessageBox.warning(self, "Philia UI Mobile", f"Gagal ambil foto: {err}")
                    return
                if data is None:
                    return
                img = QImage()
                ok = img.loadFromData(data)
                if not ok or img.isNull():
                    QMessageBox.warning(self, "Philia UI Mobile", "Foto tidak bisa dibaca.")
                    return
                self._apply_image(img)
            except Exception as e:
                show_error(self, "memproses foto", e)

        try:
            started = pick_from_photos_ios(done)
            if not started:
                self.pick_wallpaper()
        except Exception as e:
            show_error(self, "membuka galeri foto", e)

    def reset_wallpaper(self):
        try:
            slot = getattr(self, "wp_slot", "home")
            slots = self._wp_slots()
            entry = slots.get(slot) or {"list": [], "active": ""}
            old_files = list(entry.get("list") or [])
            entry["list"] = []
            entry["active"] = ""
            slots[slot] = entry
            used = set(_slideshow_photo_list(self.conf))
            for k in _WALLPAPER_SLOTS:
                for n in (slots.get(k) or {}).get("list") or []:
                    used.add(n)
            try:
                self._pending_delete_files.extend([n for n in old_files if n not in used])
            except Exception:
                pass
            for f in os.listdir(WEB_DIR):
                if f.startswith("wallpaper_blur"):
                    try:
                        os.remove(os.path.join(WEB_DIR, f))
                    except Exception:
                        pass
            self.conf["wallpaper_slots"] = slots
            home = slots.get("home") or {}
            self.conf["wallpaper"] = home.get("active") or ""
            self.conf["wallpaper_list"] = list(home.get("list") or [])
            self._update_wall_label()
        except Exception as e:
            show_error(self, "reset wallpaper", e)

    def clear_wallpaper(self):
        self.reset_wallpaper()

    def _clear_dict_list(self):
        try:
            lay = getattr(self, "_dict_list_lay", None)
            if lay is None:
                return
            while lay.count():
                it = lay.takeAt(0)
                if it is None:
                    continue
                w = it.widget()
                if w is not None:
                    try:
                        w.setParent(None)
                    except Exception:
                        pass
                    try:
                        w.deleteLater()
                    except Exception:
                        pass
                else:
                    sub = it.layout()
                    if sub is not None:
                        try:
                            sub.deleteLater()
                        except Exception:
                            pass
        except Exception:
            pass

    def _refresh_dict_list(self):
        try:
            self._clear_dict_list()
            lay = getattr(self, "_dict_list_lay", None)
            if lay is None:
                return
            dict_mod = _get_dict_mod()
            if dict_mod is None:
                lbl = QLabel("Modul kamus tidak tersedia.")
                lbl.setObjectName("mlSetHint")
                lay.addWidget(lbl)
                return
            dicts = dict_mod.list_dictionaries(_dict_db_path())
            if not dicts:
                lbl = QLabel("Belum ada kamus terpasang.")
                lbl.setObjectName("mlSetHint")
                lay.addWidget(lbl)
                return
            for d in dicts:
                row_w = QWidget(self.dict_list_wrap)
                row_w.setStyleSheet("background: transparent;")
                rl = QHBoxLayout(row_w)
                rl.setContentsMargins(0, 0, 0, 0)
                rl.setSpacing(8)
                left = QVBoxLayout()
                left.setContentsMargins(0, 0, 0, 0)
                left.setSpacing(1)
                name_lbl = QLabel(str(d.get("title") or "Kamus"))
                name_lbl.setWordWrap(True)
                name_lbl.setStyleSheet("font-size: 14px; font-weight: 600; background: transparent;")
                meta_bits = []
                tc = int(d.get("term_count") or 0)
                kc = int(d.get("kanji_count") or 0)
                if tc:
                    meta_bits.append(f"{tc} kata")
                if kc:
                    meta_bits.append(f"{kc} kanji")
                if not meta_bits:
                    meta_bits.append("kosong")
                meta_lbl = QLabel(" · ".join(meta_bits))
                meta_lbl.setObjectName("mlSetHint")
                left.addWidget(name_lbl)
                left.addWidget(meta_lbl)
                rl.addLayout(left, 1)
                del_btn = QPushButton("Hapus")
                del_btn.setObjectName("mlSetDanger")
                del_btn.setAutoDefault(False)
                del_btn.setDefault(False)
                del_btn.setMinimumWidth(64)
                del_btn.setMinimumHeight(38)
                try:
                    del_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
                except Exception:
                    pass
                did = d.get("id")
                dtitle = str(d.get("title") or "Kamus")
                del_btn.clicked.connect(
                    lambda _checked=False, i=did, t=dtitle: self._delete_dictionary(i, t)
                )
                rl.addWidget(del_btn, 0)
                lay.addWidget(row_w)
        except Exception as e:
            log_error("refresh dict list: " + str(e))

    def _poll_dict_state(self):
        try:
            dict_mod = _get_dict_mod()
            if dict_mod is None:
                return
            st = dict_mod.get_import_state()
            running = bool(st.get("running"))
            if running:
                self._dict_was_running = True
                try:
                    self.dict_import_btn.setEnabled(False)
                except Exception:
                    pass
                self.dict_status.setText(str(st.get("msg") or "Mengimpor kamus..."))
                return
            if getattr(self, "_dict_was_running", False):
                self._dict_was_running = False
                try:
                    self.dict_import_btn.setEnabled(True)
                except Exception:
                    pass
                self._refresh_dict_list()
            msg = str(st.get("msg") or "")
            if msg:
                self.dict_status.setText(msg)
            else:
                try:
                    n = len(dict_mod.list_dictionaries(_dict_db_path()))
                    self.dict_status.setText(f"{n} kamus terpasang" if n else "Belum ada kamus terpasang")
                except Exception:
                    pass
            if st.get("error") and not msg:
                self.dict_status.setText("Gagal import: " + str(st.get("error")))
        except Exception:
            pass

    def _start_dict_import(self, path):
        try:
            if not path:
                return
            dict_mod = _get_dict_mod()
            if dict_mod is None:
                QMessageBox.warning(self, "Philia UI Mobile", "Modul kamus tidak tersedia.")
                return
            st = dict_mod.get_import_state()
            if st.get("running"):
                self.dict_status.setText("Import kamus masih berjalan...")
                return
            if not dict_mod.start_import(_dict_db_path(), path):
                self.dict_status.setText("Import kamus masih berjalan...")
                return
            self._dict_was_running = True
            try:
                self.dict_import_btn.setEnabled(False)
            except Exception:
                pass
            self.dict_status.setText("Membaca file kamus...")
            self._poll_dict_state()
        except Exception as e:
            show_error(self, "import kamus", e)

    def pick_dictionary_zip(self):
        try:
            dict_mod = _get_dict_mod()
            if dict_mod is None:
                QMessageBox.warning(self, "Philia UI Mobile", "Modul kamus tidak tersedia.")
                return
            st = dict_mod.get_import_state()
            if st.get("running"):
                self.dict_status.setText("Import kamus masih berjalan...")
                return
            if _is_ios_device():
                def _picked(path, err):
                    def _apply(p=path, e=err):
                        try:
                            if e:
                                self.dict_status.setText("Gagal pilih file: " + str(e))
                                try:
                                    QMessageBox.warning(
                                        self,
                                        "Philia UI Mobile",
                                        "Gagal mengambil file kamus: " + str(e),
                                    )
                                except Exception:
                                    pass
                                return
                            if not p:
                                return
                            self._start_dict_import(p)
                        except Exception as ex:
                            show_error(self, "import kamus", ex)
                    try:
                        _run_on_main(_apply)
                    except Exception:
                        _apply()
                try:
                    started = bool(_ios_pick_zip(_picked))
                except Exception as ex:
                    log_error("pick zip ios: " + str(ex))
                    started = False
                if started:
                    self.dict_status.setText("Pilih file ZIP kamus dari Files...")
                    return
            path, _ = QFileDialog.getOpenFileName(
                self,
                "Import kamus Yomitan/Yomichan",
                os.path.expanduser("~"),
                "Kamus Yomitan/Yomichan (*.zip);;Semua File (*)",
            )
            if not path:
                return
            self._start_dict_import(path)
        except Exception as e:
            show_error(self, "import kamus", e)

    def _delete_dictionary(self, did, title):
        try:
            dict_mod = _get_dict_mod()
            if dict_mod is None:
                return
            if not _confirm_remove_photo(
                self,
                f"Kamus '{title}' akan dihapus dari perangkat.",
                "Hapus kamus ini?",
            ):
                return
            dict_mod.delete_dictionary(_dict_db_path(), did)
            try:
                dict_mod.reset_import_state()
            except Exception:
                pass
            self._refresh_dict_list()
            self._poll_dict_state()
        except Exception as e:
            log_error("hapus kamus: " + str(e))

    def save_and_close(self):
        try:
            self.conf["dim"] = int(self.dim_slider.value())
            self.conf["blur"] = int(self.blur_slider.value())
            self.conf["opacity"] = int(self.opacity_slider.value())
            self.conf["wallpaper_slideshow"] = bool(self.slideshow_cb.isChecked())
            try:
                self.conf["update_notify"] = bool(self.update_notify_cb.isChecked())
            except Exception:
                pass
            try:
                unit = int(getattr(self, "_interval_unit", 1) or 1)
                val = int(self.slideshow_slider.value())
                self.conf["wallpaper_interval"] = max(1, min(86400, val * unit))
            except Exception:
                self.conf["wallpaper_interval"] = 60
            slots = self._wp_slots()
            self.conf["wallpaper_slots"] = slots
            home = slots.get("home") or {}
            self.conf["wallpaper"] = home.get("active") or ""
            self.conf["wallpaper_list"] = list(home.get("list") or [])
            photos = _slideshow_photo_list(self.conf)
            self.conf["wallpaper_slideshow_photos"] = photos
            act = self.conf.get("wallpaper_slideshow_active") or ""
            if photos and act not in photos:
                self.conf["wallpaper_slideshow_active"] = photos[0]
            elif not photos:
                self.conf["wallpaper_slideshow_active"] = ""
            save_conf(self.conf)
            # Hapus file yang di-reset hanya setelah user benar-benar Simpan,
            # dan hanya jika sudah tidak dipakai slot/foto lain.
            try:
                used_saved = set(_slideshow_photo_list(self.conf))
                slots_saved = _normalize_wallpaper_slots(self.conf)
                for k in _WALLPAPER_SLOTS:
                    for n in (slots_saved.get(k) or {}).get("list") or []:
                        used_saved.add(n)
                for n in set(getattr(self, "_pending_delete_files", None) or []):
                    if not n or n in used_saved:
                        continue
                    fp = os.path.join(WEB_DIR, n)
                    if os.path.isfile(fp):
                        os.remove(fp)
                self._pending_delete_files = []
            except Exception:
                pass
            self.accept()
        except Exception as e:
            show_error(self, "menyimpan pengaturan", e)


def open_settings():
    try:
        c0 = get_conf()
        before = (
            bool(c0.get("enabled", True)),
            _ui_style(c0),
            bool(c0.get("mobile_only", True)),
        )
        dlg = SettingsDialog(mw)
        try:
            scr = QApplication.primaryScreen()
            if scr is not None:
                g = scr.availableGeometry()
                if g.width() > 0 and g.height() > 0:
                    nw = min(520, max(300, g.width()))
                    nh = min(844, max(360, g.height()))
                    dlg.resize(nw, nh)
        except Exception:
            pass
        dlg.exec()
        c1 = get_conf()
        after = (
            bool(c1.get("enabled", True)),
            _ui_style(c1),
            bool(c1.get("mobile_only", True)),
        )
        if before != after:
            _apply_ui_style()
        else:
            refresh_ui()
    except Exception as e:
        show_error(mw, "membuka pengaturan", e)


def _fix_card_layout_splitter(clayout):
    try:
        area = getattr(clayout, "mainArea", None)
        if area is not None:
            try:
                area.setHandleWidth(0)
            except Exception:
                pass
            try:
                area.setStyleSheet(
                    "QSplitter::handle { background: transparent; border: none; width: 0px; height: 0px; }"
                )
            except Exception:
                pass
            try:
                h = area.handle(0)
                if h is not None:
                    h.hide()
            except Exception:
                pass
    except Exception:
        log_error("card layout hook")


def on_card_layout_will_show(clayout):
    if not _use_ios_ui():
        return
    _fix_card_layout_splitter(clayout)
    try:
        QTimer.singleShot(150, lambda: _fix_card_layout_splitter(clayout))
        QTimer.singleShot(600, lambda: _fix_card_layout_splitter(clayout))
    except Exception:
        pass


def _run_on_main(fn):
    try:
        mw.taskman.run_on_main(fn)
    except Exception:
        try:
            QTimer.singleShot(0, fn)
        except Exception:
            pass


def _fetch_bytes(url, timeout=6):
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "MobileLookUpdater",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        },
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def _installed_version_marker():
    try:
        with open(os.path.join(ADDON_DIR, "installed_version.txt"), "r", encoding="utf-8") as f:
            return int((f.read() or "0").strip() or 0)
    except Exception:
        return 0


def _write_installed_marker(ver):
    try:
        with open(os.path.join(ADDON_DIR, "installed_version.txt"), "w", encoding="utf-8") as f:
            f.write(str(int(ver)))
    except Exception:
        pass


def _clean_pycache():
    try:
        for root, dirs, files in os.walk(ADDON_DIR):
            for d in list(dirs):
                if d == "__pycache__":
                    shutil.rmtree(os.path.join(root, d), ignore_errors=True)
            for fn in files:
                if fn.endswith(".pyc"):
                    try:
                        os.remove(os.path.join(root, fn))
                    except Exception:
                        pass
    except Exception:
        pass


def _quit_app_for_update():
    # Tutup dengan rapi supaya Kioku tidak mengira app crash saat startup
    # berikutnya (os._exit membuat marker shutdown tidak terhapus).
    try:
        try:
            mw.close()
        except Exception:
            pass
        app = QApplication.instance()
        if app is not None:
            try:
                app.quit()
            except Exception:
                pass
    except Exception:
        pass


def _finish_update_message(ver=None):
    try:
        label = str(ver or f"v{DISPLAY_VERSION}")
        if not label.lower().startswith("v"):
            label = "v" + label
        msg = QMessageBox(mw)
        msg.setWindowTitle("Update Philia UI Mobile")
        msg.setIcon(QMessageBox.Icon.Information)
        msg.setText(f"Update {label} terpasang.")
        msg.setInformativeText(
            "Kioku akan ditutup otomatis. Buka lagi dari home screen untuk memuat versi baru."
        )
        msg.setStandardButtons(QMessageBox.StandardButton.Ok)
        if is_mobile_device():
            QTimer.singleShot(1800, _quit_app_for_update)
        msg.exec()
    except Exception:
        if is_mobile_device():
            _quit_app_for_update()


def _ask_update_dialog(remote_label):
    try:
        dlg = QDialog(mw)
        dlg.setWindowTitle("Update Philia UI Mobile")
        dlg.setModal(True)
        c = _qt_palette(effective_dark())
        dlg.setStyleSheet(_titlebar_qss(c) + f"""
QDialog {{ background: {c['bg']}; }}
QLabel#mlUpdText {{ color: {c['text']}; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif; font-size: 16px; font-weight: 500; background: transparent; }}
""")
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(12)
        lbl = QLabel(f"Update Philia UI Mobile {remote_label} tersedia.\n\nUpdate sekarang?")
        lbl.setObjectName("mlUpdText")
        lbl.setWordWrap(True)
        lay.addWidget(lbl)
        row = QHBoxLayout()
        row.setSpacing(10)
        btn_no = QPushButton("No")
        btn_yes = QPushButton("Yes")
        btn_no.setObjectName("mlUpdNo")
        btn_yes.setObjectName("mlUpdYes")
        _btn_base = (
            "QPushButton { border: none; border-radius: 12px; padding: 11px 16px; min-height: 44px; "
            "font-family: -apple-system, 'SF Pro Text', 'Helvetica Neue', sans-serif; font-size: 16px; font-weight: 600; } "
        )
        btn_no.setStyleSheet(_btn_base + f"QPushButton {{ background: {c['fill']}; color: {c['text']}; }} QPushButton:pressed {{ background: {c['blue']}; color: #ffffff; }}")
        btn_yes.setStyleSheet(_btn_base + f"QPushButton {{ background: {c['blue']}; color: #ffffff; }} QPushButton:pressed {{ background: {c['fill']}; color: {c['text']}; }}")
        btn_skip = QPushButton("Jangan ingatkan lagi")
        btn_skip.setObjectName("mlUpdSkip")
        btn_skip.setStyleSheet(
            "QPushButton { border: none; border-radius: 12px; padding: 10px 14px; min-height: 42px; "
            "font-family: -apple-system, 'SF Pro Text', 'Helvetica Neue', sans-serif; font-size: 14px; font-weight: 600; "
            f"background: transparent; color: {c['text']}; }} "
            f"QPushButton:pressed {{ background: {c['fill']}; color: {c['blue']}; }}"
        )
        for _b in (btn_no, btn_yes, btn_skip):
            try:
                _b.setAutoDefault(False)
                _b.setDefault(False)
            except Exception:
                pass
            _b.setMinimumHeight(44)
        try:
            btn_no.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn_yes.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            btn_skip.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn_yes.setDefault(True)
        except Exception:
            pass
        row.addWidget(btn_no, 1)
        row.addWidget(btn_yes, 1)
        lay.addLayout(row)
        lay.addWidget(btn_skip)
        btn_no.clicked.connect(dlg.reject)
        btn_yes.clicked.connect(dlg.accept)
        btn_skip.clicked.connect(lambda: dlg.done(2))
        dlg.setMinimumWidth(320)
        try:
            _clamp_mobile_dialog(dlg)
        except Exception:
            pass
        try:
            _popup_fade_in(dlg, 110)
        except Exception:
            pass
        try:
            QTimer.singleShot(0, btn_yes.setFocus)
        except Exception:
            pass
        res = dlg.exec()
        if res == QDialog.DialogCode.Accepted:
            return "yes"
        if res == 2:
            return "skip"
        return "no"
    except Exception:
        try:
            r = QMessageBox.question(
                mw,
                "Update Philia UI Mobile",
                f"Update Philia UI Mobile {remote_label} tersedia.\n\nUpdate sekarang?",
                QMessageBox.StandardButton.No | QMessageBox.StandardButton.Yes,
            )
            return "yes" if r == QMessageBox.StandardButton.Yes else "no"
        except Exception:
            return "no"


def _check_update_worker(manual=False, skip_version=0, notify=True):
    if not _update_lock.acquire(blocking=False):
        return
    prompted = False
    try:
        if not manual and not notify:
            return
        candidates = []
        for idx, base in enumerate(UPDATE_BASES):
            try:
                b = base.rstrip("/")
                raw = _fetch_bytes(b + "/version.json?t=" + str(int(time.time())), timeout=8)
                cand = json.loads(raw.decode("utf-8"))
                cand_ver = int(cand.get("version", 0))
                candidates.append((cand_ver, idx, b, cand))
            except Exception:
                continue
        if not candidates:
            if manual:
                _run_on_main(lambda: QMessageBox.information(mw, "Philia UI Mobile", "Gagal cek update (server update tidak terjangkau)."))
            return
        candidates.sort(key=lambda x: (-x[0], x[1]))
        remote_ver = int(candidates[0][0])
        info = candidates[0][3]
        _remote_disp = str(info.get("display_version") or "").strip()
        if not _remote_disp:
            _remote_disp = f"{remote_ver}"
        remote_label = _remote_disp if _remote_disp.lower().startswith("v") else ("v" + _remote_disp)
        current_ver = max(ADDON_VERSION, _installed_version_marker())
        if remote_ver <= current_ver:
            if manual:
                _run_on_main(lambda: QMessageBox.information(mw, "Philia UI Mobile", f"Sudah versi terbaru (v{DISPLAY_VERSION})."))
            return
        if not manual and skip_version and remote_ver <= skip_version:
            return
        # Tanya dulu ke user sebelum update (biar kelihatan, bukan diam-diam)
        if not manual:
            ans = {"ok": False}
            ev = threading.Event()

            def _ask():
                try:
                    choice = _ask_update_dialog(remote_label)
                    if choice == "skip":
                        try:
                            conf = get_conf()
                            conf["update_skip_version"] = int(remote_ver)
                            conf["update_notify"] = False
                            save_conf(conf)
                        except Exception:
                            pass
                    ans["ok"] = (choice == "yes")
                except Exception:
                    ans["ok"] = False
                finally:
                    ev.set()

            _run_on_main(_ask)
            ev.wait(180)
            if not ans["ok"]:
                return
            prompted = True

        files = info.get("files") or ["__init__.py", "web/mobile.js"]
        try:
            raw_hashes = info.get("sha256") or {}
            if not isinstance(raw_hashes, dict):
                raw_hashes = {}
        except Exception:
            raw_hashes = {}

        def _local_matches(rel, expected):
            if not expected:
                return False
            try:
                dst = os.path.join(ADDON_DIR, *rel.split("/"))
                if not os.path.isfile(dst):
                    return False
                h = hashlib.sha256()
                with open(dst, "rb") as f:
                    for chunk in iter(lambda: f.read(65536), b""):
                        h.update(chunk)
                return h.hexdigest() == str(expected).lower()
            except Exception:
                return False

        def _read_local_text(rel):
            try:
                with open(os.path.join(ADDON_DIR, *rel.split("/")), "r", encoding="utf-8", errors="ignore") as f:
                    return f.read()
            except Exception:
                return ""

        chosen = None
        chosen_unchanged = set()
        for cand_ver, _idx, base_used, cand in candidates:
            if cand_ver != remote_ver:
                continue
            try:
                cand_hashes = cand.get("sha256") or {}
                if not isinstance(cand_hashes, dict):
                    cand_hashes = {}
            except Exception:
                cand_hashes = {}
            hashes = {str(k).replace("\\", "/"): str(v).lower() for k, v in cand_hashes.items()} if cand_hashes else {}
            if not hashes:
                hashes = {str(k).replace("\\", "/"): str(v).lower() for k, v in raw_hashes.items()} if raw_hashes else {}
            staged = {}
            unchanged = set()
            ok = True
            for rel in files:
                rel = str(rel).replace("\\", "/").lstrip("/")
                if ".." in rel.split("/"):
                    continue
                exp = hashes.get(rel)
                if exp and _local_matches(rel, exp):
                    unchanged.add(rel)
                    continue
                url = base_used + "/" + rel + "?t=" + str(int(time.time())) + "&r=" + str(idx) + str(time.time_ns())
                data = None
                timeout = 35 if rel.endswith("philia_web.zip") else 15
                for attempt in range(3):
                    try:
                        data = _fetch_bytes(url, timeout=timeout)
                        break
                    except Exception:
                        time.sleep(0.35)
                if data is None:
                    ok = False
                    break
                if exp:
                    try:
                        if hashlib.sha256(data).hexdigest() != exp:
                            ok = False
                            break
                    except Exception:
                        pass
                staged[rel] = data
            if not ok:
                continue
            # Validasi isi file agar tidak pernah mencampur versi lama (cache CDN).
            try:
                init_txt = staged["__init__.py"].decode("utf-8", "ignore") if "__init__.py" in staged else _read_local_text("__init__.py")
                m = re.search(r"(?m)^ADDON_VERSION\s*=\s*(\d+)", init_txt)
                if not m or int(m.group(1)) != remote_ver:
                    continue
                js_txt = staged.get("web/mobile.js", b"").decode("utf-8", "ignore") if "web/mobile.js" in staged else _read_local_text("web/mobile.js")
                mj = re.search(r"ML_JS_VERSION\s*=\s*[\"'](\d+)[\"']", js_txt)
                if not mj or int(mj.group(1)) != remote_ver:
                    continue
                md = re.search(r'(?m)^DISPLAY_VERSION\s*=\s*"([^"]+)"', init_txt)
                if md and re.fullmatch(r"\d+\.\d+\.\d+", md.group(1)):
                    remote_label = "v" + md.group(1)
            except Exception:
                continue
            chosen = staged
            chosen_unchanged = unchanged
            break
        if chosen is None:
            raise Exception("semua server update menyajikan file lama/tidak cocok")
        failed = []
        for rel, data in chosen.items():
            rel = str(rel).replace("\\", "/").lstrip("/")
            if ".." in rel.split("/"):
                continue
            dst = os.path.join(ADDON_DIR, *rel.split("/"))
            try:
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                tmp = dst + ".new"
                with open(tmp, "wb") as f:
                    f.write(data)
            except Exception as e:
                failed.append(rel + ": " + str(e))
        for rel in chosen:
            rel = str(rel).replace("\\", "/").lstrip("/")
            if ".." in rel.split("/"):
                continue
            dst = os.path.join(ADDON_DIR, *rel.split("/"))
            try:
                os.replace(dst + ".new", dst)
            except Exception as e:
                failed.append(rel + ": " + str(e))
                try:
                    os.remove(dst + ".new")
                except Exception:
                    pass
        if failed:
            raise Exception("gagal menulis file (" + "; ".join(failed[:3]) + ")")
        # Pastikan file __init__.py di disk benar-benar sudah versi baru.
        try:
            _txt = _read_local_text("__init__.py")
            _m = re.search(r"(?m)^ADDON_VERSION\s*=\s*(\d+)", _txt)
            if not _m or int(_m.group(1)) != remote_ver:
                raise Exception("verifikasi versi __init__.py gagal")
        except Exception as e:
            if "verifikasi" in str(e):
                raise
            raise Exception("gagal verifikasi hasil update")
        _write_installed_marker(remote_ver)
        _clean_pycache()
        if is_mobile_device():
            _run_on_main(lambda v=remote_label: _finish_update_message(v))
        elif manual:
            _run_on_main(lambda: QMessageBox.information(mw, "Philia UI Mobile", f"Update {remote_label} terpasang. Tutup paksa Kioku lalu buka lagi."))
        else:
            _run_on_main(lambda: QMessageBox.information(
                mw,
                "Update Philia UI Mobile",
                f"Update {remote_label} terpasang.\n\nTutup paksa Kioku (swipe up dari app switcher) lalu buka lagi untuk menerapkan.",
            ))
    except Exception as e:
        log_error("auto update")
        msg = str(e) or "Gagal cek update."
        if len(msg) > 220:
            msg = msg[:220] + "..."
        if manual or prompted:
            _run_on_main(lambda m=msg: QMessageBox.information(
                mw,
                "Philia UI Mobile",
                "Update gagal: " + m + "\n\nCoba lagi sebentar lagi, atau cek koneksi lalu ulangi Tools → Philia UI Mobile: Cek Update.",
            ))
    finally:
        try:
            _update_lock.release()
        except Exception:
            pass


def check_for_updates(manual=False):
    skip_version = 0
    notify = True
    if not manual:
        try:
            conf = get_conf()
            skip_version = int(conf.get("update_skip_version", 0) or 0)
            notify = bool(conf.get("update_notify", True))
        except Exception:
            skip_version = 0
            notify = True
    t = threading.Thread(target=_check_update_worker, args=(manual, skip_version, notify), daemon=True)
    t.start()


# ---------- Discord Rich Presence (Ankicord-compatible, via PC bridge) ----------
PRESENCE_BASES = [
    "http://100.92.3.88:8092",
    "http://ibrauhuy-1.tailabb513.ts.net:8092",
    "http://192.168.1.5:8092",
]
_presence_mode = "menu"
_presence_start_ts = int(time.time())
_presence_payload = None
_presence_event = threading.Event()


def _presence_enabled():
    try:
        return bool(is_mobile_device() and _style_active() and get_conf().get("discord_presence", True))
    except Exception:
        return False


def _presence_due_count():
    try:
        col = getattr(mw, "col", None)
        if col is None:
            return 0
        node = col.sched.deck_due_tree()
        if node is None:
            return 0
        children = getattr(node, "children", None)
        if children:
            total = 0
            for ch in children:
                total += int(getattr(ch, "new_count", 0) or 0)
                total += int(getattr(ch, "learn_count", 0) or 0)
                total += int(getattr(ch, "review_count", 0) or 0)
            return total
        return (
            int(getattr(node, "new_count", 0) or 0)
            + int(getattr(node, "learn_count", 0) or 0)
            + int(getattr(node, "review_count", 0) or 0)
        )
    except Exception:
        return 0


def _presence_deck_name():
    try:
        card = getattr(getattr(mw, "reviewer", None), "card", None)
        if card is None:
            return ""
        d = mw.col.decks.get(card.did)
        if isinstance(d, dict):
            return str(d.get("name") or "")
    except Exception:
        pass
    return ""


def _presence_build_payload():
    mode = _presence_mode
    due = _presence_due_count()
    if mode == "review":
        details = "Daily reviews"
        name = _presence_deck_name()
        if name:
            details += " [" + name + "]"
    elif mode == "browse":
        details = "Browsing decks"
    elif mode == "edit":
        details = "Adding cards"
    else:
        details = "Feeling good" if due == 0 else "Slacking off"
    if due == 0:
        state_txt = "No cards left"
    elif due == 1:
        state_txt = "(1 card left)"
    else:
        state_txt = "(" + str(due) + " cards left)"
    return {
        "details": details,
        "state": state_txt,
        "start": int(_presence_start_ts),
        "large_image": "anki",
        "large_text": "Anki",
    }


def _presence_update():
    try:
        if not _presence_enabled() or not getattr(mw, "_ml_presence_started", False):
            return
        global _presence_payload
        _presence_payload = _presence_build_payload()
        _presence_event.set()
    except Exception:
        pass


def _presence_set_mode(mode):
    try:
        global _presence_mode
        _presence_mode = mode
        _presence_update()
    except Exception:
        pass


def _presence_worker():
    last_payload = None
    last_sent = 0.0
    while True:
        try:
            _presence_event.wait(5.0)
            _presence_event.clear()
            payload = _presence_payload
            if payload is None:
                continue
            if payload == last_payload and time.time() - last_sent < 5.0:
                continue
            data = json.dumps(payload).encode("utf-8")
            sent = False
            for base in PRESENCE_BASES:
                try:
                    req = urllib.request.Request(
                        base.rstrip("/") + "/presence",
                        data=data,
                        headers={
                            "Content-Type": "application/json",
                            "User-Agent": "MobileLookPresence",
                        },
                        method="POST",
                    )
                    with urllib.request.urlopen(req, timeout=1.5) as r:
                        if 200 <= getattr(r, "status", 200) < 300:
                            sent = True
                            break
                except Exception:
                    continue
            if sent:
                last_payload = payload
                last_sent = time.time()
        except Exception:
            time.sleep(1)


def _presence_start():
    try:
        if getattr(mw, "_ml_presence_started", False):
            return
        if not _presence_enabled():
            return
        global _presence_payload, _presence_start_ts
        mw._ml_presence_started = True
        _presence_start_ts = int(time.time())
        _presence_payload = _presence_build_payload()
        _presence_event.set()
        th = threading.Thread(target=_presence_worker, daemon=True)
        th.start()
        mw._ml_presence_thread = th
        timer = QTimer(mw)
        timer.setInterval(15000)
        timer.timeout.connect(_presence_update)
        timer.start()
        mw._ml_presence_timer = timer
    except Exception:
        pass


def _presence_on_state(new_state, old_state):
    try:
        if not is_mobile_device():
            return
        if new_state == "review":
            _presence_set_mode("review")
        elif new_state == "deckBrowser":
            _presence_set_mode("menu")
        elif new_state == "overview":
            _presence_set_mode("browse")
    except Exception:
        pass


def _presence_on_reviewer(*args, **kwargs):
    _presence_set_mode("review")


def _presence_on_browser(*args, **kwargs):
    _presence_set_mode("browse")


def _presence_on_editor(*args, **kwargs):
    _presence_set_mode("edit")


def add_menu():
    try:
        cfg = QAction("Philia UI Mobile: Pengaturan", mw)
        cfg.triggered.connect(lambda: QTimer.singleShot(0, open_settings))
        mw.form.menuTools.addAction(cfg)
        mw._mobilelook_settings_action = cfg
        upd = QAction("Philia UI Mobile: Cek Update", mw)
        upd.triggered.connect(lambda: check_for_updates(manual=True))
        mw.form.menuTools.addAction(upd)
        mw._mobilelook_update_action = upd
    except Exception as e:
        print("MobileLook menu error:", e)


def _leaderboard_qss(c):
    return _titlebar_qss(c) + f"""
QWidget#mlLbWindow {{ background: {c['bg']} !important; color: {c['text']} !important; }}
QDialog {{ background: {c['bg']} !important; color: {c['text']} !important; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif; }}
QLabel {{ color: {c['text']} !important; font-size: 14px; background: transparent; }}
QTabWidget::pane {{ border: none !important; background: transparent !important; }}
QTabWidget::tab-bar {{ left: 0; }}
QTabBar {{ background: transparent !important; }}
QTabBar::tab {{
  background: {c['fill']}; color: {c['text']}; padding: 8px 12px; margin: 3px 5px 3px 0;
  border-radius: 10px; min-height: 32px; font-size: 13px; font-weight: 600; border: none;
}}
QTabBar::tab:selected {{ background: {c['blue']}; color: #ffffff; }}
QTabBar::tab:hover {{ color: {c['text']}; }}
QPushButton {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 10px;
  padding: 8px 12px; min-height: 34px; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
  font-size: 13px; font-weight: 600;
}}
QPushButton:pressed {{ background: {c['blue']}; color: #ffffff; }}
QComboBox, QLineEdit, QSpinBox, QDoubleSpinBox {{
  background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 10px;
  padding: 6px 10px; min-height: 34px; font-size: 13px;
}}
QComboBox::drop-down {{ border: none; background: transparent; width: 24px; }}
QComboBox::down-arrow {{ image: none; width: 0; height: 0; }}
QComboBox QAbstractItemView {{
  background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 10px;
  selection-background-color: {c['blue']}; selection-color: #ffffff; outline: 0;
}}
QTableWidget, QTableView {{
  background: {c['card']}; alternate-background-color: {c['card2']}; color: {c['text']};
  border: none; border-radius: 12px; gridline-color: {c['sep']}; outline: 0;
  font-size: 12.5px; selection-background-color: rgba(10, 132, 255, .30); selection-color: {c['text']};
}}
QTableWidget::item, QTableView::item {{ padding: 6px 4px; border-bottom: 0.5px solid {c['sep']}; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{
  background: {c['bar']}; color: {c['muted']}; border: none;
  border-bottom: 0.5px solid {c['sep']}; padding: 8px 4px; font-size: 11px; font-weight: 700;
}}
QCheckBox {{ color: {c['text']}; font-size: 13px; spacing: 6px; background: transparent; }}
QScrollBar:vertical, QScrollBar:horizontal {{ width: 0; height: 0; background: transparent; }}
QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; padding: 5px 8px; }}
"""


def _style_leaderboard_window(w):
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        if w is mw:
            return
        title = (w.windowTitle() or "").lower()
        cls = type(w).__name__.lower()
        if "leaderboard" not in title and "leaderboard" not in cls and "achievement" not in title:
            return
        dark = effective_dark()
        c = _qt_palette(dark)
        sig = (dark,)
        if not w.objectName() or w.objectName() != "mlLbWindow":
            try:
                w.setObjectName("mlLbWindow")
            except Exception:
                pass
        qss = _leaderboard_qss(c)
        if getattr(w, "_ml_lb_sig", None) != sig or w.styleSheet() != qss:
            w._ml_lb_sig = sig
            try:
                w.setMinimumSize(0, 0)
                w.setMaximumSize(16777215, 16777215)
            except Exception:
                pass
            w.setStyleSheet(qss)
            w._ml_window_kind = "leaderboard"
        elif getattr(w, "_ml_lb_done", False):
            return
        w._ml_lb_done = True
        try:
            from aqt.qt import QTableWidget, QTabWidget
            for tbl in w.findChildren(QTableWidget):
                try:
                    if not getattr(tbl, "_ml_lb_tbl", False):
                        tbl._ml_lb_tbl = True
                        tbl.setShowGrid(False)
                        tbl.setAlternatingRowColors(False)
                        tbl.verticalHeader().hide()
                        tbl.verticalHeader().setDefaultSectionSize(38)
                        tbl.horizontalHeader().setMinimumSectionSize(36)
                        tbl.setHorizontalScrollMode(tbl.scrollMode().__class__.ScrollPerPixel)
                        tbl.setVerticalScrollMode(tbl.scrollMode().__class__.ScrollPerPixel)
                except Exception:
                    pass
            for tw in w.findChildren(QTabWidget):
                try:
                    if not getattr(tw, "_ml_lb_tab", False):
                        tw._ml_lb_tab = True
                        tw.setDocumentMode(True)
                        tw.tabBar().setExpanding(False)
                        tw.tabBar().setElideMode(Qt.TextElideMode.ElideNone)
                except Exception:
                    pass
        except Exception:
            pass
    except Exception:
        log_error("leaderboard window style")


def _clamp_scroll_range(sb):
    try:
        if sb is not None and (sb.minimum() != 0 or sb.maximum() != 0):
            sb.setRange(0, 0)
    except Exception:
        pass


def _style_memory_forest_window(w):
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        if w is mw:
            return
        title = (w.windowTitle() or "").lower()
        cls = type(w).__name__.lower()
        if "memory forest" not in title and "settingsdialog" not in cls:
            return
        try:
            _pw = int(mw.width()) if mw is not None else 0
            _scr0 = QApplication.primaryScreen()
            _aw0 = int(_scr0.availableGeometry().width()) if _scr0 is not None else 430
            if 300 <= _pw < 600:
                _tw0 = max(300, min(_pw, _aw0 if _aw0 > 0 else _pw))
            else:
                _tw0 = min(max(320, _aw0 if _aw0 > 0 else 430), 560)
            _mfsig = (effective_dark(), _tw0)
            if getattr(w, "_ml_mf_sig", None) == _mfsig:
                return
        except Exception:
            _mfsig = None
        try:
            w.setMinimumWidth(0)
            w.setMinimumHeight(0)
        except Exception:
            pass
        from aqt.qt import (
            QScrollArea, QWidget, QSizePolicy, QCheckBox, QLineEdit, QLabel,
            QFormLayout, QHBoxLayout, QVBoxLayout, QBoxLayout, QAbstractButton,
            QGridLayout, QSize,
        )

        try:
            _scr = QApplication.primaryScreen()
            avail_w = int(_scr.availableGeometry().width()) if _scr is not None else 430
            avail_h = int(_scr.availableGeometry().height()) if _scr is not None else 800
            try:
                parent_w = int(mw.width()) if mw is not None else 0
            except Exception:
                parent_w = 0
            if 300 <= parent_w < 600:
                target_w = max(300, min(parent_w, avail_w if avail_w > 0 else parent_w))
            else:
                target_w = min(max(320, avail_w if avail_w > 0 else 430), 560)
        except Exception:
            target_w = 390
            avail_h = 800

        try:
            for _fl in w.findChildren(QFormLayout):
                try:
                    _fl.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
                    _fl.setLabelAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                except Exception:
                    pass
        except Exception:
            pass

        def _grid_choice(choice, cols):
            try:
                old = choice.layout()
                if not isinstance(old, QHBoxLayout):
                    return False
                buts = []
                while old.count():
                    it = old.takeAt(0)
                    ww = it.widget()
                    if ww is not None and isinstance(ww, QAbstractButton):
                        buts.append(ww)
                if len(buts) < 2:
                    return False
                holder = QWidget(choice)
                grid = QGridLayout(holder)
                grid.setContentsMargins(0, 0, 0, 0)
                grid.setHorizontalSpacing(8)
                grid.setVerticalSpacing(8)
                for idx, b in enumerate(buts):
                    grid.addWidget(b, idx // cols, idx % cols,
                                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                old.addWidget(holder, 0, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                holder.show()
                return True
            except Exception:
                return False

        def _regrid(grid, cols):
            try:
                items = []
                for i in range(grid.count()):
                    it = grid.itemAt(i)
                    ww = it.widget()
                    if ww is not None:
                        items.append(ww)
                if len(items) < 2:
                    return False
                while grid.count():
                    grid.takeAt(0)
                for idx, ww in enumerate(items):
                    grid.addWidget(ww, idx // cols, idx % cols)
                for c in range(grid.columnCount() + 2):
                    grid.setColumnStretch(c, 1 if c < cols else 0)
                return True
            except Exception:
                return False

        # Susun ulang pilihan tombol yang terlalu lebar menjadi grid 2-3 kolom.
        try:
            for _cw in w.findChildren(QWidget):
                try:
                    if getattr(_cw, "_ml_mf_grid", False):
                        continue
                    if not hasattr(_cw, "buttons") or not isinstance(getattr(_cw, "buttons"), dict):
                        continue
                    lay0 = _cw.layout()
                    if not isinstance(lay0, QHBoxLayout):
                        continue
                    buts = list(_cw.buttons.values())
                    if len(buts) < 2:
                        continue
                    widths = [max(b.minimumWidth(), b.minimumSizeHint().width()) for b in buts]
                    maxw = max(widths, default=60)
                    total = sum(widths) + 6 * (len(buts) - 1)
                    avail_btns = max(160, target_w - 58)
                    if total > avail_btns or type(_cw).__name__ in ("NatureTiles", "LayoutChoice"):
                        cols = max(1, min(len(buts), int(avail_btns // max(46, maxw + 8))))
                        if cols >= len(buts) and total > avail_btns:
                            cols = max(2, len(buts) // 2)
                        if _grid_choice(_cw, cols):
                            _cw._ml_mf_grid = True
                except Exception:
                    pass
        except Exception:
            pass

        def _fix_customize(obj):
            try:
                if getattr(obj, "_ml_mf_cust", False):
                    return
                for grid in obj.findChildren(QGridLayout):
                    try:
                        if grid.count() < 4:
                            continue
                        entries = []
                        for i in range(grid.count()):
                            it = grid.itemAt(i)
                            if it is None:
                                continue
                            pos = grid.getItemPosition(i)
                            entries.append((pos[0], pos[1], it))
                        entries.sort(key=lambda e: (e[0], e[1]))
                        pairs = []
                        pending = None
                        for _r, _c, it in entries:
                            ww = it.widget()
                            if isinstance(ww, QLabel):
                                pending = ww
                            elif it.layout() is not None and pending is not None:
                                pairs.append((pending, it.layout()))
                                pending = None
                        if not pairs:
                            continue
                        while grid.count():
                            grid.takeAt(0)
                        for c in range(max(4, grid.columnCount())):
                            grid.setColumnStretch(c, 0)
                        for idx, (lbl, lay) in enumerate(pairs):
                            grid.addWidget(lbl, idx, 0)
                            grid.addLayout(lay, idx, 1)
                        grid.setColumnStretch(1, 1)
                    except Exception:
                        pass
                obj._ml_mf_cust = True
            except Exception:
                pass

        def _all_layouts(layout, out):
            if layout is None:
                return
            out.append(layout)
            for _i in range(layout.count()):
                try:
                    sub = layout.itemAt(_i).layout()
                    if sub is not None:
                        _all_layouts(sub, out)
                except Exception:
                    pass

        def _stack_row_with(tab, widget):
            try:
                lays = []
                try:
                    lays.extend(tab.findChildren(QHBoxLayout))
                except Exception:
                    pass
                if tab.layout() is not None:
                    _all_layouts(tab.layout(), lays)
                seen = set()
                for lay in lays:
                    try:
                        key = id(lay)
                        if key in seen:
                            continue
                        seen.add(key)
                        if isinstance(lay, QHBoxLayout) and lay.direction() == QBoxLayout.Direction.LeftToRight:
                            for _i in range(lay.count()):
                                if lay.itemAt(_i).widget() is widget:
                                    lay.setDirection(QBoxLayout.Direction.TopToBottom)
                                    try:
                                        lay.setAlignment(Qt.AlignmentFlag.AlignLeft)
                                    except Exception:
                                        pass
                                    return True
                    except Exception:
                        pass
            except Exception:
                pass
            return False

        # Semua area scroll: hanya boleh geser vertikal, tidak boleh geser kiri-kanan.
        for sa in w.findChildren(QScrollArea):
            try:
                if sa.objectName() == "kiokuTabStrip":
                    continue
                if not getattr(sa, "_ml_mf_fixed", False):
                    sa._ml_mf_fixed = True
                    sa.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
                    sa.setWidgetResizable(True)
                    sb = sa.horizontalScrollBar()
                    if sb is not None:
                        sb.rangeChanged.connect(lambda _mn, _mx, bar=sb: _clamp_scroll_range(bar))
                    inner = sa.widget()
                    if inner is not None:
                        inner.setMinimumWidth(0)
                        try:
                            inner.setSizePolicy(QSizePolicy.Policy.Expanding, inner.sizePolicy().verticalPolicy())
                        except Exception:
                            pass
                sb = sa.horizontalScrollBar()
                if sb is not None and (sb.minimum() != 0 or sb.maximum() != 0):
                    sb.setRange(0, 0)
            except Exception:
                pass
        # Sesuaikan komponen Memory Forest agar muat di lebar HP.
        for obj in w.findChildren(QWidget):
            try:
                cn = type(obj).__name__
                try:
                    if isinstance(obj, QLabel):
                        txt = (obj.text() or "").strip()
                        if txt:
                            if len(txt) > 18 and not obj.wordWrap():
                                obj.setWordWrap(True)
                            obj.setMinimumWidth(0)
                            obj.setMaximumWidth(16777215)
                    elif isinstance(obj, QPushButton):
                        txt = obj.text() or ""
                        if len(txt) > 24:
                            obj.setMinimumWidth(0)
                            obj.setMaximumWidth(16777215)
                            obj.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                            if not getattr(obj, "_ml_mf_btn", False):
                                obj._ml_mf_btn = True
                                try:
                                    obj.setIconSize(QSize(22, 22))
                                except Exception:
                                    pass
                                try:
                                    base = obj.styleSheet() or ""
                                    obj.setStyleSheet(base + "\nQPushButton { font-size: 12px; padding: 5px 6px; }")
                                except Exception:
                                    pass
                    elif isinstance(obj, QLineEdit):
                        kw = getattr(obj, "_ml_mf_keep_w", None)
                        if kw:
                            if obj.minimumWidth() != kw or obj.maximumWidth() != kw:
                                obj.setFixedWidth(int(kw))
                        else:
                            if obj.minimumWidth() > 0:
                                obj.setMinimumWidth(0)
                            if obj.maximumWidth() != 16777215:
                                obj.setMaximumWidth(16777215)
                            obj.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                    elif type(obj).__name__ == "QComboBox":
                        obj.setMinimumWidth(0)
                        try:
                            obj.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
                            obj.setMinimumContentsLength(6)
                        except Exception:
                            pass
                except Exception:
                    pass
                if cn == "SceneryPicker":
                    obj.setMinimumWidth(0)
                    obj.setMaximumWidth(16777215)
                    obj.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
                    if not getattr(obj, "_ml_mf_picker", False):
                        obj._ml_mf_picker = True
                        sr = getattr(obj, "search", None)
                        if sr is not None:
                            sr._ml_mf_keep_w = 180
                            try:
                                sr.setFixedWidth(180)
                            except Exception:
                                pass
                        for _sa in obj.findChildren(QScrollArea):
                            try:
                                inner = _sa.widget()
                                if inner is not None:
                                    inner.setMinimumWidth(0)
                                    inner.setSizePolicy(QSizePolicy.Policy.Expanding, inner.sizePolicy().verticalPolicy())
                            except Exception:
                                pass
                    if hasattr(obj, "_layout"):
                        try:
                            curw = int(obj.width())
                            if getattr(obj, "_ml_mf_lastw", None) != curw:
                                obj._ml_mf_lastw = curw
                                QTimer.singleShot(0, obj._layout)
                        except Exception:
                            pass
                elif cn == "SceneryTab":
                    city = getattr(obj, "city", None)
                    if city is not None:
                        try:
                            city.setMinimumWidth(0)
                            city.setMaximumWidth(16777215)
                            city.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
                        except Exception:
                            pass
                    cb = getattr(obj, "real_sky", None)
                    if cb is not None:
                        if not getattr(obj, "_ml_mf_cb", False):
                            cb._ml_mf_cb = True
                            try:
                                cb.setStyleSheet("QCheckBox { font-size: 12px; }")
                            except Exception:
                                pass
                        if not getattr(obj, "_ml_mf_sky", False):
                            obj._ml_mf_sky = True
                            _stack_row_with(obj, cb)
                    _stack = getattr(obj, "stack", None)
                    if _stack is not None:
                        try:
                            _stack.setMinimumWidth(0)
                            _stack.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
                            for _si in range(_stack.count()):
                                _pg = _stack.widget(_si)
                                if _pg is not None:
                                    _pg.setMinimumWidth(0)
                        except Exception:
                            pass
                elif cn == "SurprisePage":
                    if not getattr(obj, "_ml_mf_sk", False):
                        obj._ml_mf_sk = True
                        _hdr = getattr(obj, "title", None) or getattr(obj, "note", None)
                        if _hdr is not None:
                            _stack_row_with(obj, _hdr)
                        _nt = getattr(obj, "note", None)
                        if _nt is not None:
                            _stack_row_with(obj, _nt)
                        _pk = getattr(obj, "picker", None)
                        if _pk is not None:
                            try:
                                _pk.setMinimumWidth(0)
                            except Exception:
                                pass
                elif cn == "Customize":
                    _fix_customize(obj)
                elif cn == "ForestTab":
                    if not getattr(obj, "_ml_mf_fixed", False):
                        obj._ml_mf_fixed = True
                        tab_lays = []
                        _all_layouts(obj.layout(), tab_lays)
                        for lay in tab_lays:
                            if isinstance(lay, QFormLayout):
                                try:
                                    lay.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
                                except Exception:
                                    pass
                        for attr in ("nature", "deck_mode", "animations", "finished", "planting"):
                            ww = getattr(obj, attr, None)
                            if ww is not None:
                                _stack_row_with(obj, ww)
                        try:
                            lp = getattr(obj, "layout_pick", None)
                            if lp is not None:
                                for attr in ("side", "order", "heat"):
                                    ww = getattr(lp, attr, None)
                                    if ww is not None:
                                        _stack_row_with(lp.box, ww) if lp.box is not None else None
                        except Exception:
                            pass
                        for lb in obj.findChildren(QLabel):
                            try:
                                if len(lb.text() or "") > 36:
                                    lb.setWordWrap(True)
                            except Exception:
                                pass

                elif cn == "HeatmapTab":
                    if not getattr(obj, "_ml_mf_fixed", False):
                        obj._ml_mf_fixed = True
                        tab_lays = []
                        _all_layouts(obj.layout(), tab_lays)
                        for lay in tab_lays:
                            if isinstance(lay, QFormLayout):
                                try:
                                    lay.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
                                except Exception:
                                    pass
                        for attr in ("calendar_main", "heat_width", "streak_from", "week"):
                            ww = getattr(obj, attr, None)
                            if ww is not None:
                                _stack_row_with(obj, ww)
                        try:
                            wr = getattr(obj, "width_row", None)
                            if isinstance(wr, QHBoxLayout) and wr.direction() == QBoxLayout.Direction.LeftToRight:
                                wr.setDirection(QBoxLayout.Direction.TopToBottom)
                                try:
                                    wr.setAlignment(Qt.AlignmentFlag.AlignLeft)
                                except Exception:
                                    pass
                        except Exception:
                            pass
                        for lb in obj.findChildren(QLabel):
                            try:
                                if lb.minimumWidth() > 60 and lb.minimumWidth() == lb.maximumWidth():
                                    lb.setMinimumWidth(0)
                                    lb.setMaximumWidth(16777215)
                            except Exception:
                                pass

                    try:
                        look = getattr(obj, "look", None)
                        if look is not None:
                            for gname in ("ready_grid", "tiles_grid"):
                                grid = getattr(look, gname, None)
                                if grid is not None:
                                    need = False
                                    for _gi in range(grid.count()):
                                        pos = grid.getItemPosition(_gi)
                                        if pos[1] >= 2:
                                            need = True
                                            break
                                    if need:
                                        _regrid(grid, 2)
                            yy = getattr(look, "yours", None)
                            if yy is not None:
                                _stack_row_with(obj, yy)
                    except Exception:
                        pass
                elif cn == "SettingsDialog":
                    pass
            except Exception:
                pass
        # Pastikan halaman tab tidak lebih lebar dari viewport.
        try:
            from aqt.qt import QTabWidget
            for tw in w.findChildren(QTabWidget):
                try:
                    tw.setMinimumWidth(0)
                    tw.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
                except Exception:
                    pass
                for i in range(tw.count()):
                    page = tw.widget(i)
                    if page is None:
                        continue
                    try:
                        page.setMinimumWidth(0)
                        page.setSizePolicy(QSizePolicy.Policy.Ignored, page.sizePolicy().verticalPolicy())
                        if isinstance(page, QScrollArea):
                            inner = page.widget()
                            if inner is not None:
                                inner.setMinimumWidth(0)
                                inner.setSizePolicy(QSizePolicy.Policy.Ignored, inner.sizePolicy().verticalPolicy())
                                try:
                                    inner.updateGeometry()
                                except Exception:
                                    pass
                        else:
                            try:
                                page.updateGeometry()
                            except Exception:
                                pass
                    except Exception:
                        pass
        except Exception:
            pass
        # Kunci lebar dialog ke ukuran layar HP (hindari jendela lebih lebar dari layar).
        try:
            w.setMaximumWidth(16777215)
            w.setMinimumWidth(0)
            if target_w and abs(int(w.width()) - int(target_w)) > 2:
                _h = int(w.height())
                if _h < 420:
                    _h = min(max(560, _h), max(420, avail_h - 40))
                w.resize(int(target_w), int(_h))
                try:
                    if w.layout() is not None:
                        w.layout().activate()
                except Exception:
                    pass
                QTimer.singleShot(0, lambda ww=w: _style_memory_forest_window(ww))
        except Exception:
            pass
        try:
            if _mfsig is not None:
                w._ml_mf_sig = _mfsig
        except Exception:
            pass
    except Exception:
        log_error("memory forest window style")


def _style_studydeck_window(w):
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        if w is mw:
            return
        cls = type(w).__name__
        form = getattr(w, "form", None)
        if cls != "StudyDeck" and not (form is not None and hasattr(form, "list") and hasattr(form, "filter")):
            return
        from aqt.qt import QListWidget, QListView, QLineEdit, QVBoxLayout, QHBoxLayout, QPushButton, QSizePolicy, QSize, QAbstractItemView
        dark = effective_dark()
        c = _qt_palette(dark)
        try:
            w.setMinimumWidth(0)
            w.setMinimumHeight(0)
            w.setMaximumWidth(16777215)
        except Exception:
            pass
        # Jangan langsung fokus ke Filter supaya keyboard iOS tidak otomatis
        # menutupi separuh daftar saat dialog dibuka.
        if not getattr(w, "_ml_sd_nofocus", False):
            w._ml_sd_nofocus = True
            try:
                flt0 = getattr(form, "filter", None) if form is not None else None
                if flt0 is not None:
                    flt0.clearFocus()
                w.setFocus()
                QApplication.inputMethod().hide()
            except Exception:
                pass
        # target width (sama seperti dialog Memory Forest)
        try:
            scr = QApplication.primaryScreen()
            avail_w = int(scr.availableGeometry().width()) if scr is not None else 430
            avail_h = int(scr.availableGeometry().height()) if scr is not None else 800
            try:
                parent_w = int(mw.width()) if mw is not None else 0
            except Exception:
                parent_w = 0
            if 300 <= parent_w < 600:
                target_w = max(300, min(parent_w, avail_w if avail_w > 0 else parent_w))
            else:
                target_w = min(max(320, avail_w if avail_w > 0 else 430), 560)
        except Exception:
            target_w = 390
            avail_h = 800
        lst = getattr(form, "list", None) if form is not None else None
        if lst is None:
            try:
                lst = w.findChild(QListWidget)
            except Exception:
                lst = None
        if lst is not None:
            if not getattr(lst, "_ml_sd_init", False):
                lst._ml_sd_init = True
                try:
                    lst.setWordWrap(True)
                    lst.setTextElideMode(Qt.TextElideMode.ElideNone)
                    lst.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
                    lst.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
                    lst.setUniformItemSizes(False)
                    lst.setResizeMode(QListView.ResizeMode.Adjust)
                    lst.setMinimumWidth(0)
                    lst.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Expanding)
                except Exception:
                    pass
                try:
                    lst.doItemsLayout()
                    lst.scheduleDelayedItemsLayout()
                    lst.viewport().update()
                except Exception:
                    pass
                def _keep_sel(l=lst):
                    try:
                        cur = l.currentItem()
                        if cur is not None:
                            l.scrollToItem(cur, QAbstractItemView.ScrollHint.PositionAtCenter)
                    except Exception:
                        pass
                QTimer.singleShot(0, _keep_sel)
                QTimer.singleShot(80, _keep_sel)
            if not getattr(lst, "_ml_scroller", False):
                try:
                    if lst.isVisible() and lst.viewport() is not None and lst.viewport().isVisible():
                        lst._ml_scroller = True
                        try:
                            from aqt.qt import QScroller
                            QScroller.ungrabGesture(lst.viewport())
                        except Exception:
                            pass
                        _install_drag_scroll(lst)
                except Exception:
                    pass
        # Filter line edit mengisi sisa lebar; tombol tidak melebar aneh
        try:
            if form is not None:
                flt = getattr(form, "filter", None)
                if flt is not None:
                    flt.setMinimumWidth(0)
                    flt.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        except Exception:
            pass
        qss = _titlebar_qss(c) + f"""
QDialog {{ background: {c['bg']} !important; color: {c['text']} !important; }}
QLabel {{ color: {c['text']} !important; font-size: 14px; background: transparent; }}
QLineEdit {{
  background: {c['card']} !important; color: {c['text']} !important;
  border: 1px solid {c['sep']} !important; border-radius: 10px;
  padding: 7px 10px; min-height: 34px; font-size: 14px;
  selection-background-color: {c['blue']}; selection-color: #ffffff;
}}
QListWidget {{
  background: {c['card']} !important; color: {c['text']} !important;
  border: none !important; border-radius: 12px; outline: 0;
  font-size: 14px; padding: 2px 0;
}}
QListWidget::item {{
  color: {c['text']} !important;
  padding: 9px 10px;
  border-bottom: 0.5px solid {c['sep']};
}}
QListWidget::item:selected {{
  background: rgba(10, 132, 255, .34) !important;
  color: {c['text']} !important;
}}
QPushButton {{
  background: {c['fill']} !important; color: {c['text']} !important;
  border: none; border-radius: 10px; padding: 7px 12px;
  min-height: 36px; font-size: 14px; font-weight: 600;
}}
QPushButton:pressed {{ opacity: .7; }}
QPushButton:default {{ background: {c['blue']} !important; color: #ffffff !important; }}
QScrollBar:vertical {{ width: 6px; background: transparent; margin: 2px 0; }}
QScrollBar::handle:vertical {{ background: {c['sep']}; border-radius: 3px; min-height: 28px; }}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
QScrollBar:horizontal {{ height: 0; }}
"""
        if getattr(w, "_ml_sd_sig", None) != dark or w.styleSheet() != qss:
            w._ml_sd_sig = dark
            w.setStyleSheet(qss)
        try:
            if target_w:
                _h = int(w.height())
                if _h < 420:
                    _h = min(max(560, _h), max(420, avail_h - 80))
                if abs(int(w.width()) - int(target_w)) > 2 or abs(int(w.height()) - int(_h)) > 2:
                    w.resize(int(target_w), int(_h))
                    try:
                        if w.layout() is not None:
                            w.layout().activate()
                    except Exception:
                        pass
        except Exception:
            pass
    except Exception:
        log_error("studydeck window style")


def _style_external_mobile_windows():
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        for w in QApplication.topLevelWidgets():
            try:
                if not w.isVisible() or w is mw:
                    continue
                if getattr(w, "_ml_window_kind", None) in ("stats", "browser"):
                    continue
                _style_studydeck_window(w)
                _style_memory_forest_window(w)
                _style_leaderboard_window(w)
            except Exception:
                pass
    except Exception:
        pass


_ml_web_bg_paused = None


def _sync_web_bg_pause(force=False):
    """Pause animasi latar di webview saat ada dialog Qt yang terbuka di
    atasnya. Animasi add-on (mis. Memory Forest) tetap berjalan di belakang
    dialog dan membuat scroll dialog Qt patah-patah di iPhone."""
    global _ml_web_bg_paused
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        paused = False
        try:
            for w in QApplication.topLevelWidgets():
                try:
                    if w is mw or not w.isVisible():
                        continue
                    if isinstance(w, QDialog):
                        paused = True
                        break
                    if type(w).__name__ in (
                        "Browser",
                        "AddCards",
                        "NewDeckStats",
                        "StudyDeck",
                        "FilteredDeckConfigDialog",
                        "AddonsDialog",
                        "SettingsDialog",
                        "Preferences",
                        "DeckOptionsDialog",
                        "Leaderboard",
                    ):
                        paused = True
                        break
                except Exception:
                    pass
        except Exception:
            pass
        if not force and paused is _ml_web_bg_paused:
            return
        _ml_web_bg_paused = paused
        js = "window.__mlPauseBg && window.__mlPauseBg(%s);" % ("true" if paused else "false")
        for attr in ("web", "bottomWeb", "toolbarWeb"):
            ww = getattr(mw, attr, None)
            if ww is not None:
                try:
                    ww.eval(js)
                except Exception:
                    pass
    except Exception:
        pass


def _apply_web_page_backgrounds():
    """Samakan warna latar webview dengan tema supaya tidak ada kilatan
    putih/terang sesaat ketika pindah halaman (Beranda/Overview/Review)."""
    try:
        if not is_mobile_device():
            return
        from aqt.qt import QColor
        c = _qt_palette(effective_dark())
        col = QColor(c["bg"])
        for attr in ("web", "bottomWeb", "toolbarWeb"):
            ww = getattr(mw, attr, None)
            if ww is None:
                continue
            try:
                pg = ww.page() if hasattr(ww, "page") else None
                if pg is not None and hasattr(pg, "setBackgroundColor"):
                    pg.setBackgroundColor(col)
            except Exception:
                pass
            try:
                if hasattr(ww, "setBackgroundColor"):
                    ww.setBackgroundColor(col)
            except Exception:
                pass
    except Exception:
        pass


def _restore_native_toolbar():
    try:
        tb = getattr(mw, "toolbarWeb", None)
        if tb is None:
            return
        _teardown_topbar_overlay()
        try:
            tb.hidden = False
        except Exception:
            pass
        try:
            tb.setMinimumHeight(0)
            tb.setMaximumHeight(16777215)
            tb.setVisible(True)
            tb.show()
        except Exception:
            pass
        try:
            tb.adjustHeightToFit()
        except Exception:
            pass
    except Exception:
        pass


def _clear_transition_overlay():
    try:
        anim = getattr(mw, "_ml_trans_anim", None)
        if anim is not None:
            try:
                anim.stop()
            except Exception:
                pass
        ov = getattr(mw, "_ml_trans_ov", None)
        if ov is not None:
            try:
                ov.hide()
            except Exception:
                pass
        mw._ml_trans_active = False
        mw._ml_trans_out = False
        mw._ml_trans_anim = None
    except Exception:
        pass


def _clear_ios_qt_styles():
    try:
        app = QApplication.instance()
        if app is not None and app.styleSheet():
            app.setStyleSheet("")
    except Exception:
        pass
    try:
        for w in QApplication.topLevelWidgets():
            try:
                if w is mw:
                    continue
                is_ml = (
                    getattr(w, "_ml_generic_qss", None) is not None
                    or getattr(w, "_ml_window_kind", None) is not None
                )
                if is_ml:
                    try:
                        w.setStyleSheet("")
                    except Exception:
                        pass
                    for attr in (
                        "_ml_generic_qss",
                        "_ml_bqss",
                        "_ml_pref_qss",
                        "_ml_addons_qss",
                        "_ml_lb_sig",
                        "_ml_mf_sig",
                        "_ml_stats_qss",
                        "_ml_window_kind",
                    ):
                        try:
                            setattr(w, attr, None)
                        except Exception:
                            pass
                    try:
                        w.setWindowOpacity(1.0)
                    except Exception:
                        pass
            except Exception:
                pass
    except Exception:
        pass


def _apply_ui_style():
    try:
        _clear_transition_overlay()
        try:
            mw._ml_global_qss_dark = None
            mw._mobilelook_safe_key = None
        except Exception:
            pass
        ios = _use_ios_ui()
        style_menubar()
        if ios:
            try:
                _apply_global_qt_theme(force=True)
            except Exception:
                pass
        else:
            _clear_ios_qt_styles()
        try:
            if getattr(mw, "toolbar", None) is not None:
                mw.toolbar.draw()
        except Exception:
            pass
        if ios:
            try:
                _ensure_topbar_overlay()
            except Exception:
                pass
            try:
                _update_topbar_for_state()
            except Exception:
                pass
            try:
                _hide_all_splitters()
            except Exception:
                pass
        else:
            _restore_native_toolbar()
        try:
            mw.moveToState("deckBrowser")
        except Exception:
            pass
        try:
            bw = getattr(mw, "bottomWeb", None)
            if bw is not None:
                try:
                    bw.adjustHeightToFit()
                except Exception:
                    pass
        except Exception:
            pass
        try:
            _publish_safe_vars(True)
        except Exception:
            pass
    except Exception:
        log_error("apply ui style")


def _topbar_overlay_ready():
    try:
        if not is_mobile_device() or not _style_active():
            return False
        tb = getattr(mw, "toolbarWeb", None)
        cw = mw.centralWidget() if hasattr(mw, "centralWidget") else None
        return tb is not None and cw is not None
    except Exception:
        return False


def _position_topbar_overlay():
    try:
        tb = getattr(mw, "toolbarWeb", None)
        if tb is None or not getattr(tb, "_ml_overlay", False):
            return
        cw = mw.centralWidget()
        if cw is None:
            return
        try:
            h = int(tb.height())
        except Exception:
            h = 0
        if h > 1:
            tb._ml_overlay_height = h
        else:
            h = int(getattr(tb, "_ml_overlay_height", 0) or 0)
        if h <= 1:
            h = 101
        geo = (0, 0, int(cw.width()), int(h))
        changed = getattr(tb, "_ml_overlay_geo", None) != geo
        if changed:
            tb._ml_overlay_geo = geo
            tb.setGeometry(*geo)
        if tb.isVisible() and (changed or getattr(tb, "_ml_overlay_need_raise", False)):
            try:
                tb.raise_()
            except Exception:
                pass
            tb._ml_overlay_need_raise = False
    except Exception:
        pass


def _ensure_topbar_overlay():
    try:
        if not _topbar_overlay_ready():
            return
        tb = mw.toolbarWeb
        cw = mw.centralWidget()
        lay = cw.layout() if cw is not None else None
        if lay is None:
            return
        try:
            idx = lay.indexOf(tb)
        except Exception:
            idx = -1
        if not getattr(tb, "_ml_overlay", False) or idx >= 0:
            if idx >= 0:
                try:
                    lay.removeWidget(tb)
                except Exception:
                    pass
            try:
                if tb.parent() is not cw:
                    tb.setParent(cw)
            except Exception:
                pass
            tb._ml_overlay = True
            try:
                tb._ml_overlay_height = int(tb.height()) if tb.height() > 1 else 101
            except Exception:
                pass
        try:
            from aqt.qt import QObject, QEvent
            if getattr(mw, "_ml_topbar_geom_filter", None) is None:
                class _MLTopbarGeomFilter(QObject):
                    def eventFilter(self, obj, ev):
                        try:
                            if ev.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.LayoutRequest):
                                _position_topbar_overlay()
                        except Exception:
                            pass
                        return False
                flt = _MLTopbarGeomFilter(mw)
                cw.installEventFilter(flt)
                mw._ml_topbar_geom_filter = flt
        except Exception:
            pass
        _position_topbar_overlay()
    except Exception:
        pass


def _teardown_topbar_overlay():
    try:
        tb = getattr(mw, "toolbarWeb", None)
        if tb is None or not getattr(tb, "_ml_overlay", False):
            return
        cw = mw.centralWidget() if hasattr(mw, "centralWidget") else None
        lay = cw.layout() if cw is not None else None
        if lay is not None and lay.indexOf(tb) < 0:
            lay.insertWidget(0, tb)
        tb._ml_overlay = False
        try:
            tb.setMinimumHeight(0)
            tb.setMaximumHeight(16777215)
        except Exception:
            pass
    except Exception:
        pass


def _update_topbar_for_state(state=None):
    try:
        if not is_mobile_device():
            return
        tb = getattr(mw, "toolbarWeb", None)
        if tb is None:
            return
        if not _style_active():
            return
        _ensure_topbar_overlay()
        overlay = bool(getattr(tb, "_ml_overlay", False))
        if state is None:
            state = getattr(mw, "state", "")
        show = (state == "deckBrowser")
        if show:
            try:
                mw._ml_topbar_hold_until = 0
            except Exception:
                pass
        else:
            try:
                hold = float(getattr(mw, "_ml_topbar_hold_until", 0) or 0)
            except Exception:
                hold = 0
            if hold and time.time() < hold:
                return
        if show:
            try:
                if not tb.isVisible() or getattr(tb, "hidden", False):
                    try:
                        tb.show()
                    except Exception:
                        pass
                    try:
                        tb.setVisible(True)
                    except Exception:
                        pass
                    if not overlay:
                        try:
                            tb.setMaximumHeight(16777215)
                            tb.setMinimumHeight(0)
                        except Exception:
                            pass
                    try:
                        tb.adjustHeightToFit()
                    except Exception:
                        pass
                    if overlay:
                        try:
                            tb._ml_overlay_need_raise = True
                        except Exception:
                            pass
            except Exception:
                pass
        else:
            try:
                if tb.isVisible() or tb.maximumHeight() != 0:
                    if overlay:
                        try:
                            h = int(tb.height())
                            if h > 1:
                                tb._ml_overlay_height = h
                        except Exception:
                            pass
                        try:
                            tb.hide()
                        except Exception:
                            pass
                        try:
                            tb.setVisible(False)
                        except Exception:
                            pass
                        try:
                            tb._ml_overlay_need_raise = False
                        except Exception:
                            pass
                    else:
                        try:
                            tb.hide()
                        except Exception:
                            pass
                        try:
                            tb.setVisible(False)
                        except Exception:
                            pass
                        try:
                            tb.setFixedHeight(0)
                        except Exception:
                            pass
            except Exception:
                pass
        if overlay:
            _position_topbar_overlay()
    except Exception:
        pass


def _wallpaper_overlay_pixmap():
    try:
        conf = get_conf()
        if not conf.get("wallpaper_enabled", True):
            return None
        name = conf.get("wallpaper") or ""
        if not name:
            return None
        use = name
        blur = int(conf.get("blur", 0) or 0)
        if blur > 0:
            bn = _ensure_wallpaper_blur(name, blur)
            if bn:
                use = bn
        path = os.path.join(WEB_DIR, use)
        if not os.path.isfile(path):
            return None
        from aqt.qt import QPixmap
        pm = QPixmap(path)
        if pm.isNull():
            return None
        return pm
    except Exception:
        return None


def _ml_transition_overlay():
    try:
        ov = getattr(mw, "_ml_trans_ov", None)
        if ov is None:
            from aqt.qt import QWidget, QGraphicsOpacityEffect, QPainter, QColor, QPixmap
            class _MLPageOverlay(QWidget):
                def __init__(self, parent=None):
                    super().__init__(parent)
                    self._src = None
                    self._scaled = None
                    self._key = None
                    self._dim = 0.25
                    self._bgc = "#000000"
                def set_overlay(self, pix, dim, bgc):
                    self._bgc = bgc
                    self._dim = float(dim)
                    self._src = pix
                    self._frame = None
                    self._key = None
                    self.update()
                def _build_frame(self):
                    try:
                        key = (self.width(), self.height(), id(self._src), self._dim, self._bgc)
                        if self._key == key and self._frame is not None:
                            return
                        pm = QPixmap(max(1, self.width()), max(1, self.height()))
                        pm.fill(QColor(self._bgc))
                        if self._src is not None and not self._src.isNull() and self.width() > 1 and self.height() > 1:
                            scaled = self._src.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
                            p = QPainter(pm)
                            x = (self.width() - scaled.width()) // 2
                            y = (self.height() - scaled.height()) // 2
                            p.drawPixmap(x, y, scaled)
                            if self._dim > 0.001:
                                p.fillRect(pm.rect(), QColor(0, 0, 0, int(max(0.0, min(1.0, self._dim)) * 255)))
                            p.end()
                        self._frame = pm
                        self._key = key
                    except Exception:
                        self._frame = None
                def paintEvent(self, ev):
                    try:
                        if self._frame is None:
                            self._build_frame()
                        if self._frame is not None:
                            p = QPainter(self)
                            p.drawPixmap(0, 0, self._frame)
                    except Exception:
                        pass
            ov = _MLPageOverlay(mw)
            ov.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            eff = QGraphicsOpacityEffect(ov)
            ov.setGraphicsEffect(eff)
            ov.hide()
            mw._ml_trans_ov = ov
            mw._ml_trans_eff = eff
        return ov
    except Exception:
        return None


def _ml_mode_overlay():
    try:
        ov = getattr(mw, "_ml_mode_ov", None)
        if ov is None:
            from aqt.qt import QWidget, QGraphicsOpacityEffect
            class _MLModeFade(QWidget):
                def __init__(self, parent=None):
                    super().__init__(parent)
                    self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
                    self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
                    eff = QGraphicsOpacityEffect(self)
                    self.setGraphicsEffect(eff)
                    self._eff = eff
            ov = _MLModeFade(mw)
            ov.hide()
            mw._ml_mode_ov = ov
        return ov
    except Exception:
        return None


def _finish_mode_switch():
    try:
        if not getattr(mw, "_ml_mode_active", False) or getattr(mw, "_ml_mode_out", False):
            return
        mw._ml_mode_out = True
        ov = getattr(mw, "_ml_mode_ov", None)
        if ov is None:
            mw._ml_mode_active = False
            mw._ml_mode_out = False
            return
        eff = ov.graphicsEffect()
        from aqt.qt import QPropertyAnimation, QEasingCurve
        old = getattr(mw, "_ml_mode_anim", None)
        if old is not None:
            try:
                old.stop()
            except Exception:
                pass
        anim = QPropertyAnimation(eff, b"opacity", ov)
        anim.setDuration(180)
        try:
            anim.setStartValue(float(eff.opacity()))
        except Exception:
            anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        def _done():
            try:
                ov.hide()
                mw._ml_mode_active = False
                mw._ml_mode_out = False
                mw._ml_mode_anim = None
            except Exception:
                pass
        anim.finished.connect(_done)
        anim.start()
        mw._ml_mode_anim = anim
    except Exception:
        try:
            ov = getattr(mw, "_ml_mode_ov", None)
            if ov is not None:
                ov.hide()
            mw._ml_mode_active = False
            mw._ml_mode_out = False
        except Exception:
            pass


def _animate_style_switch():
    try:
        if getattr(mw, "_ml_mode_active", False):
            return
        conf = get_conf()
        new_style = "classic" if _ui_style(conf) == "ios" else "ios"
        ov = _ml_mode_overlay()
        if ov is None:
            conf["ui_style"] = new_style
            save_conf(conf)
            _apply_ui_style()
            return
        c = _qt_palette(effective_dark())
        ov.setStyleSheet("background: %s;" % c["bg"])
        ov.setGeometry(mw.rect())
        ov.raise_()
        eff = ov.graphicsEffect()
        eff.setOpacity(0.0)
        ov.show()
        mw._ml_mode_active = True
        mw._ml_mode_out = False
        from aqt.qt import QPropertyAnimation, QEasingCurve
        old = getattr(mw, "_ml_mode_anim", None)
        if old is not None:
            try:
                old.stop()
            except Exception:
                pass
        anim = QPropertyAnimation(eff, b"opacity", ov)
        anim.setDuration(110)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        def _switched():
            try:
                conf2 = get_conf()
                conf2["ui_style"] = new_style
                save_conf(conf2)
                _apply_ui_style()
                QTimer.singleShot(1400, _finish_mode_switch)
            except Exception:
                log_error("toggle ui style")
                _finish_mode_switch()
        anim.finished.connect(_switched)
        anim.start()
        mw._ml_mode_anim = anim
    except Exception:
        log_error("animate style switch")


def _start_page_transition():
    # Overlay transisi halaman dinonaktifkan: dengan wallpaper, overlay
    # menutup daftar deck dengan wallpaper kosong ~0.7 dtk (terasa lag/blink).
    return
    try:
        if not is_mobile_device():
            return
        conf = get_conf()
        if not _use_ios_ui(conf):
            return
        ov = _ml_transition_overlay()
        if ov is None:
            return
        if getattr(mw, "_ml_trans_active", False) and not getattr(mw, "_ml_trans_out", False) and ov.isVisible():
            try:
                ov.setGeometry(mw.rect())
                ov.raise_()
            except Exception:
                pass
            return
        c = _qt_palette(effective_dark())
        try:
            dim = max(0, min(90, int(conf.get("dim", 35)))) / 100.0
        except Exception:
            dim = 0.35
        pm = _wallpaper_overlay_pixmap()
        ov.set_overlay(pm, dim, c["bg"])
        ov.setGeometry(mw.rect())
        ov.raise_()
        ov.show()
        old_anim = getattr(mw, "_ml_trans_anim", None)
        if old_anim is not None:
            try:
                old_anim.stop()
            except Exception:
                pass
        from aqt.qt import QPropertyAnimation, QEasingCurve
        eff = mw._ml_trans_eff
        anim = QPropertyAnimation(eff, b"opacity", ov)
        anim.setDuration(55)
        anim.setStartValue(0.86)
        anim.setEndValue(1.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        anim.start()
        mw._ml_trans_anim = anim
        mw._ml_trans_active = True
        mw._ml_trans_out = False
        QTimer.singleShot(700, _finish_page_transition)
    except Exception:
        pass


def _finish_page_transition():
    try:
        if not getattr(mw, "_ml_trans_active", False) or getattr(mw, "_ml_trans_out", False):
            return
        mw._ml_trans_out = True
        ov = getattr(mw, "_ml_trans_ov", None)
        eff = getattr(mw, "_ml_trans_eff", None)
        if ov is None or eff is None:
            mw._ml_trans_active = False
            return
        from aqt.qt import QPropertyAnimation, QEasingCurve
        old_anim = getattr(mw, "_ml_trans_anim", None)
        if old_anim is not None:
            try:
                old_anim.stop()
            except Exception:
                pass
        anim = QPropertyAnimation(eff, b"opacity", ov)
        anim.setDuration(135)
        try:
            anim.setStartValue(float(eff.opacity()))
        except Exception:
            anim.setStartValue(1.0)
        anim.setEndValue(0.0)
        anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        def _done():
            try:
                ov.hide()
                mw._ml_trans_active = False
                mw._ml_trans_out = False
                mw._ml_trans_anim = None
            except Exception:
                pass
        anim.finished.connect(_done)
        anim.start()
        mw._ml_trans_anim = anim
    except Exception:
        try:
            ov = getattr(mw, "_ml_trans_ov", None)
            if ov is not None:
                ov.hide()
            mw._ml_trans_active = False
        except Exception:
            pass


def _on_main_web_loaded(ok=True):
    try:
        if not _use_ios_ui():
            return
        if getattr(mw, "_ml_trans_active", False) and not getattr(mw, "_ml_trans_out", False):
            QTimer.singleShot(15, _finish_page_transition)
    except Exception:
        pass


def on_state_will_change(new_state, old_state):
    try:
        if not is_mobile_device() or not _style_active():
            return
        if _use_ios_ui():
            if old_state == "deckBrowser" and new_state != "deckBrowser":
                # Jangan tahan topbar lama menutupi halaman baru (penyebab
                # tampilan congrats/overview bertumpuk & berkedip).
                try:
                    mw._ml_topbar_hold_until = 0
                except Exception:
                    pass
                _update_topbar_for_state(new_state)
                for _hd in (0, 60, 180):
                    QTimer.singleShot(_hd, lambda st=new_state: _update_topbar_for_state(st))
            elif new_state == "deckBrowser":
                try:
                    mw._ml_topbar_hold_until = 0
                except Exception:
                    pass
                _update_topbar_for_state("deckBrowser")
            else:
                try:
                    mw._ml_topbar_hold_until = 0
                except Exception:
                    pass
                _update_topbar_for_state(new_state)
    except Exception:
        pass


def on_state_did_change(new_state, old_state):
    try:
        if not is_mobile_device() or not _style_active():
            return
        if _use_ios_ui() and new_state in ("overview", "deckBrowser", "review") and old_state in ("overview", "deckBrowser", "review") and new_state != old_state:
            _start_page_transition()
        _update_topbar_for_state()
        QTimer.singleShot(0, _update_topbar_for_state)
        QTimer.singleShot(120, _update_topbar_for_state)
        QTimer.singleShot(350, _update_topbar_for_state)
        for _d in (120, 350, 700):
            QTimer.singleShot(_d, lambda: _publish_safe_vars(True))
        if new_state == "review":
            _ensure_review_bottom_bar()
            for _rd in (40, 140, 320, 650):
                QTimer.singleShot(_rd, _ensure_review_bottom_bar)
            for _rd in (80, 220, 500):
                QTimer.singleShot(_rd, _refit_bottom_bar)
    except Exception:
        pass


def _mobile_ui_tick():
    try:
        if not _style_active():
            return
        if _use_ios_ui():
            try:
                ov = getattr(mw, "_ml_trans_ov", None)
                if ov is not None and ov.isVisible():
                    ov.setGeometry(mw.rect())
                    ov.raise_()
                mov = getattr(mw, "_ml_mode_ov", None)
                if mov is not None and mov.isVisible():
                    mov.setGeometry(mw.rect())
                    mov.raise_()
            except Exception:
                pass
            _style_external_mobile_windows()
            _relax_mobile_main_widths()
            _update_topbar_for_state()
            _sync_web_bg_pause()
            if getattr(mw, "state", "") == "review":
                try:
                    bw = getattr(mw, "bottomWeb", None)
                    if bw is not None and (getattr(bw, "hidden", False) or int(bw.height()) <= 1):
                        _ensure_review_bottom_bar()
                except Exception:
                    pass
            _elide_addcards_deck_buttons()
            try:
                if getattr(mw, "_ml_global_qss_dark", None) != effective_dark():
                    _apply_global_qt_theme()
            except Exception:
                pass
        _publish_safe_vars()
    except Exception:
        pass


def _hide_splitters_in(root):
    try:
        if not is_mobile_device() or not _use_ios_ui() or root is None:
            return
        splitters = [root] if isinstance(root, QSplitter) else []
        try:
            splitters.extend(root.findChildren(QSplitter))
        except Exception:
            pass
        for w in splitters:
            if getattr(w, "_ml_splitter_clean", False):
                continue
            try:
                w._ml_splitter_clean = True
                w.setHandleWidth(0)
                w.setStyleSheet("QSplitter::handle { background: transparent !important; border: none !important; width: 0px !important; height: 0px !important; image: none !important; }")
                for i in range(w.count()):
                    h = w.handle(i)
                    if h is not None:
                        h.setFixedWidth(0)
                        h.setFixedHeight(0)
                        h.hide()
            except Exception:
                pass
    except Exception:
        pass


def _hide_all_splitters():
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        _hide_splitters_in(getattr(mw, "centralWidget", lambda: None)())
    except Exception:
        pass


def _relax_mobile_main_widths():
    """Lepaskan minimum width 400px bawaan Anki agar layar iPhone 390/393/375
    tidak memotong sisi kanan deck browser / bottom bar / topbar."""
    try:
        if not is_mobile_device():
            return
        try:
            mw.setMinimumWidth(0)
        except Exception:
            pass
        cw = getattr(mw, "centralWidget", lambda: None)()
        if cw is not None:
            try:
                cw.setMinimumSize(0, 0)
                cw.setMinimumWidth(0)
            except Exception:
                pass
        seen = set()
        candidates = [
            getattr(mw, "web", None),
            getattr(getattr(mw, "deckBrowser", None), "web", None),
            getattr(mw, "bottomWeb", None),
            getattr(mw, "toolbarWeb", None),
        ]
        for obj in candidates:
            if obj is None or id(obj) in seen:
                continue
            seen.add(id(obj))
            try:
                obj.setMinimumWidth(0)
            except Exception:
                pass
    except Exception:
        pass


def _elide_addcards_deck_buttons():
    try:
        if not is_mobile_device():
            return
        from aqt.qt import QPushButton
        for win in QApplication.topLevelWidgets():
            try:
                if not win.isVisible() or type(win).__name__ != "AddCards":
                    continue
                area = win.findChild(QWidget, "deckArea")
                if area is None:
                    continue
                for btn in area.findChildren(QPushButton):
                    try:
                        if not btn.isVisible():
                            continue
                        cur = btn.text() or ""
                        full = getattr(btn, "_ml_full_text", None)
                        elided = getattr(btn, "_ml_elided_text", None)
                        if full is None or (cur != elided and cur != full):
                            full = cur
                        if not full:
                            continue
                        avail = max(24, int(btn.width()) - 36)
                        elided_new = btn.fontMetrics().elidedText(
                            full, Qt.TextElideMode.ElideRight, avail
                        )
                        if elided_new.endswith("…"):
                            base = elided_new[:-1].rstrip(" .,;:-")
                            elided_new = base + "…"
                        btn._ml_full_text = full
                        btn._ml_elided_text = elided_new
                        if cur != elided_new:
                            btn.setText(elided_new)
                        btn.setToolTip(full)
                    except Exception:
                        pass
            except Exception:
                pass
    except Exception:
        pass


# ---------- Philia Tracker lokal (dibungkus di add-on) ----------
PHILIA_ZIP = os.path.join(ADDON_DIR, "philia_web.zip")
_philia_server = None
_philia_port = 5180


def start_philia_server():
    global _philia_server, _philia_port
    try:
        if _philia_server is not None:
            return _philia_port
        if not os.path.isfile(PHILIA_ZIP):
            return None
        zf_probe = zipfile.ZipFile(PHILIA_ZIP, "r")
        names = set(zf_probe.namelist())
        zf_probe.close()

        class PhiliaHandler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def _resolve(self):
                path = urllib.parse.urlparse(self.path).path
                rel = urllib.parse.unquote(path.lstrip("/"))
                if not rel:
                    rel = "index.html"
                if rel not in names:
                    if "." in rel.split("/")[-1]:
                        return None
                    rel = "index.html"
                return rel

            def _send(self, body=True):
                rel = self._resolve()
                if rel is None:
                    data = b"Not found"
                    self.send_response(404)
                    self.send_header("Content-Type", "text/plain")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    if body:
                        self.wfile.write(data)
                    return
                try:
                    with zipfile.ZipFile(PHILIA_ZIP, "r") as zf:
                        data = zf.read(rel)
                except Exception:
                    data = b"Not found"
                    self.send_response(404)
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    if body:
                        self.wfile.write(data)
                    return
                ctype = mimetypes.guess_type(rel)[0] or "application/octet-stream"
                if rel.endswith(".js"):
                    ctype = "application/javascript; charset=utf-8"
                elif rel.endswith(".css"):
                    ctype = "text/css; charset=utf-8"
                elif rel.endswith(".html"):
                    ctype = "text/html; charset=utf-8"
                elif rel.endswith(".json"):
                    ctype = "application/json; charset=utf-8"
                elif rel.endswith(".svg"):
                    ctype = "image/svg+xml"
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                if rel == "index.html":
                    self.send_header("Cache-Control", "no-store")
                else:
                    self.send_header("Cache-Control", "public, max-age=3600")
                self.end_headers()
                if body:
                    self.wfile.write(data)

            def do_GET(self):
                try:
                    self._send(True)
                except Exception:
                    pass

            def do_HEAD(self):
                try:
                    self._send(False)
                except Exception:
                    pass

        class ThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
            daemon_threads = True
            allow_reuse_address = True

        last_err = None
        for port in range(5180, 5186):
            try:
                srv = ThreadingServer(("127.0.0.1", port), PhiliaHandler)
                _philia_port = port
                _philia_server = srv
                t = threading.Thread(target=srv.serve_forever, daemon=True)
                t.start()
                return port
            except Exception as e:
                last_err = e
                continue
        if last_err:
            log_error("philia local server")
        return None
    except Exception:
        log_error("philia local server")
        return None


def _philia_platform():
    try:
        envp = (os.environ.get("MOBILELOOK_FORCE_PLATFORM") or "").strip().lower()
        if envp in ("ios", "android"):
            return envp
        sp = str(getattr(sys, "platform", "") or "").lower()
        if sp in ("ios", "iphoneos", "ipados"):
            return "ios"
        if sp == "android":
            return "android"
        ps = str(platform.system() or "").lower()
        if ps == "ios":
            return "ios"
        if ps == "android":
            return "android"
        home = os.path.expanduser("~").replace("\\", "/").lower()
        if "/var/mobile" in home or "/containers/data/application" in home:
            return "ios"
        if "/data/user/" in home or "/storage/emulated/" in home:
            return "android"
        blob = (sys.executable + " " + " ".join(sys.argv) + " " + home).lower()
        if "android" in blob:
            return "android"
        if "kioku" in blob and ("ios" in blob or "iphone" in blob or "ipad" in blob):
            return "ios"
    except Exception:
        pass
    return "other"


def _philia_url():
    try:
        if _philia_platform() == "android":
            return "https://philiatracker.my.id/"
        port = start_philia_server() or _philia_port
        return f"http://127.0.0.1:{port}/"
    except Exception:
        return "https://philiatracker.my.id/"


def open_philia_tracker():
    try:
        QDesktopServices.openUrl(QUrl(_philia_url()))
    except Exception:
        log_error("open philia")


def _ensure_ui_icons():
    try:
        icons = {
            "ml_check_white.svg": "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><path d='M5 12.5l4.2 4.2L19 7' fill='none' stroke='#ffffff' stroke-width='3' stroke-linecap='round' stroke-linejoin='round'/></svg>",
            "ml_chev_dark.svg": "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><path d='M6 9l6 6 6-6' fill='none' stroke='#ffffff' stroke-width='2.4' stroke-linecap='round' stroke-linejoin='round'/></svg>",
            "ml_chev_light.svg": "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'><path d='M6 9l6 6 6-6' fill='none' stroke='#8e8e93' stroke-width='2.4' stroke-linecap='round' stroke-linejoin='round'/></svg>",
        }
        for fn, data in icons.items():
            fp = os.path.join(WEB_DIR, fn)
            if not os.path.isfile(fp):
                with open(fp, "w", encoding="utf-8") as f:
                    f.write(data)
    except Exception:
        pass


def _global_ios_qss(dark):
    c = _qt_palette(dark)
    _ensure_ui_icons()
    check_path = os.path.join(WEB_DIR, "ml_check_white.svg").replace("\\", "/")
    chev_path = os.path.join(WEB_DIR, "ml_chev_dark.svg" if dark else "ml_chev_light.svg").replace("\\", "/")
    return _titlebar_qss(c) + f"""
QDialog, QMainWindow, QMessageBox, QFileDialog {{
  background: {c['bg']}; color: {c['text']};
  font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
}}
QWidget#centralwidget {{ background: {c['bg']}; }}
QLabel {{ color: {c['text']}; font-size: 14px; background: transparent; }}
QLabel:disabled {{ color: {c['muted']}; }}
QGroupBox {{
  background: {c['card']}; border: 1px solid {c['sep']}; border-radius: 16px;
  margin-top: 16px; padding: 20px 12px 12px 12px; font-size: 13px; font-weight: 700; color: {c['muted']};
}}
QGroupBox::title {{
  subcontrol-origin: margin; subcontrol-position: top left; left: 12px; top: 4px;
  padding: 0 4px; color: {c['muted']}; background: transparent;
}}
QPushButton {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 12px;
  padding: 8px 14px; min-height: 36px; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
  font-size: 14px; font-weight: 600;
}}
QPushButton:pressed {{ background: {c['blue']}; color: #ffffff; }}
QPushButton:disabled {{ color: {c['muted']}; background: transparent; }}
QPushButton:default {{ background: {c['blue']}; color: #ffffff; }}
QToolButton {{
  background: transparent; color: {c['text']}; border: none; border-radius: 9px; padding: 5px;
}}
QToolButton:pressed {{ background: {c['fill']}; }}
QComboBox, QLineEdit, QTextEdit, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QDateEdit, QTimeEdit, QDateTimeEdit {{
  background: {c['card2']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 10px;
  padding: 6px 10px; min-height: 24px; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
  font-size: 14px; selection-background-color: {c['blue']}; selection-color: #ffffff;
}}
QComboBox:focus, QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
  border-color: {c['blue']};
}}
QComboBox::drop-down {{ border: none; background: transparent; width: 26px; }}
QComboBox::down-arrow {{ image: url({chev_path}); width: 11px; height: 11px; }}
QComboBox QAbstractItemView {{
  background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 12px;
  selection-background-color: {c['blue']}; selection-color: #ffffff; outline: 0; padding: 4px;
}}
QCheckBox, QRadioButton {{
  color: {c['text']}; font-size: 14px; spacing: 8px; background: transparent; padding: 2px 0;
}}
QCheckBox::indicator {{
  width: 20px; height: 20px; border: 1.5px solid {c['sep']}; border-radius: 6px; background: {c['card2']};
}}
QCheckBox::indicator:checked {{
  background: {c['blue']}; border-color: {c['blue']}; image: url({check_path});
}}
QCheckBox::indicator:disabled {{ background: {c['fill']}; border-color: {c['sep']}; }}
QRadioButton::indicator {{
  width: 20px; height: 20px; border: 1.5px solid {c['sep']}; border-radius: 10px; background: {c['card2']};
}}
QRadioButton::indicator:checked {{ background: #ffffff; border: 5px solid {c['blue']}; }}
QTabWidget::pane {{ border: none; background: transparent; }}
QTabWidget::tab-bar {{ left: 0; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{
  background: {c['fill']}; color: {c['text']}; padding: 8px 12px; margin: 3px 4px 6px 0;
  border-radius: 10px; min-height: 28px; font-size: 13px; font-weight: 600; border: none;
}}
QTabBar::tab:selected {{ background: {c['blue']}; color: #ffffff; }}
QListWidget, QListView, QTreeView, QTreeWidget, QTableWidget, QTableView {{
  background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 14px;
  outline: 0; font-size: 14px; alternate-background-color: {c['card']};
}}
QListWidget::item, QListView::item {{ padding: 8px 8px; border-bottom: 0.5px solid {c['sep']}; }}
QListWidget::item:selected, QListView::item:selected, QTreeView::item:selected, QTableWidget::item:selected, QTableView::item:selected {{
  background: rgba(10, 132, 255, .26); color: {c['text']};
}}
QTreeView::item, QTableWidget::item, QTableView::item {{ padding: 5px 4px; }}
QHeaderView {{ background: transparent; }}
QHeaderView::section {{
  background: {c['bar']}; color: {c['muted']}; border: none; border-bottom: 0.5px solid {c['sep']};
  padding: 7px 4px; font-size: 11px; font-weight: 700;
}}
QScrollArea {{ border: none; background: transparent; }}
QAbstractScrollArea::corner {{ background: transparent; border: none; }}
QScrollBar:vertical {{ width: 5px; background: transparent; margin: 2px 0; }}
QScrollBar::handle:vertical {{ background: {c['sep']}; border-radius: 2px; min-height: 24px; }}
QScrollBar:horizontal {{ height: 5px; background: transparent; margin: 0 2px; }}
QScrollBar::handle:horizontal {{ background: {c['sep']}; border-radius: 2px; min-width: 24px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; background: transparent; }}
QPushButton#mlSetStep {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 12px;
  padding: 0; min-width: 44px; max-width: 44px; min-height: 44px; max-height: 44px;
  font-size: 22px; font-weight: 500;
}}
QPushButton#mlSetStep:pressed {{ background: {c['blue']}; color: #ffffff; }}
QSlider {{ min-height: 36px; }}
QSlider::groove:horizontal {{ height: 6px; background: {c['sep']}; border-radius: 3px; }}
QSlider::sub-page:horizontal {{ background: {c['blue']}; border-radius: 3px; }}
QSlider::handle:horizontal {{
  background: #ffffff; border: 1px solid rgba(0, 0, 0, .18); width: 26px; height: 26px; margin: -10px 0; border-radius: 13px;
}}
QSlider::handle:horizontal:pressed {{ background: #f2f2f7; border-color: {c['blue']}; }}
QProgressBar {{
  background: {c['fill']}; border: none; border-radius: 6px; height: 8px; text-align: center; color: transparent;
}}
QProgressBar::chunk {{ background: {c['blue']}; border-radius: 6px; }}
QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; padding: 5px 8px; }}
QSplitter::handle {{ background: transparent; width: 4px; height: 4px; }}
QStatusBar {{ background: {c['bar']}; color: {c['muted']}; }}
QMenuBar {{
  background: {c['bar']}; color: {c['blue']}; font-size: 14px; padding: 3px 6px; border-bottom: 0.5px solid {c['sep']};
}}
QMenuBar::item {{ padding: 5px 8px; border-radius: 8px; background: transparent; }}
QMenuBar::item:selected {{ background: {c['fill']}; }}
QMenu {{
  background-color: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']};
  border-radius: 14px; padding: 6px; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
  font-size: 15px; outline: 0;
}}
QMenu::item {{ padding: 9px 28px 9px 12px; margin: 1px 2px; border-radius: 9px; background: transparent; color: {c['text']}; }}
QMenu::item:selected {{ background: {c['blue']}; color: #ffffff; }}
QMenu::item:disabled {{ color: {c['muted']}; }}
QMenu::separator {{ height: 1px; background: {c['sep']}; margin: 5px 8px; }}
QMenu::indicator {{ width: 0px; height: 0px; }}
QDockWidget {{ color: {c['text']}; font-size: 14px; }}
QDockWidget::title {{ background: {c['bar']}; padding: 6px; }}
"""


_GENERIC_SKIP_CLASSES = ("Browser", "NewDeckStats", "StudyDeck", "SettingsDialog", "Preferences", "AddonsDialog", "Leaderboard", "DeckOptionsDialog", "FilteredDeckConfigDialog")


def _clamp_mobile_dialog(w, max_w=620, max_h=900):
    """Batasi dialog mobile agar tidak lebih lebar/tinggi dari layar ponsel.

    Di iOS/Kioku window manager biasanya sudah mengatur; ini fallback untuk
    Android/desktop mobile_only atau dialog yang belum diatur manager.
    """
    try:
        if w is None or not is_mobile_device():
            return
        scr = QApplication.primaryScreen()
        if scr is None:
            return
        g = scr.availableGeometry()
        if g.width() <= 0 or g.height() <= 0:
            return
        # Hanya clamp di layar ponsel/tab kecil; layar desktop lebar dibiarkan.
        if g.width() > max_w and g.height() > max_h:
            return
        try:
            if int(w.width()) <= 50 or int(w.height()) <= 50:
                return
        except Exception:
            return
        nw = min(int(w.width()), int(g.width()))
        nh = min(int(w.height()), int(g.height()))
        if nw < 280 and g.width() >= 280:
            nw = min(280, int(g.width()))
        if nh < 240 and g.height() >= 240:
            nh = min(240, int(g.height()))
        if (nw, nh) != (int(w.width()), int(w.height())):
            try:
                w.resize(nw, nh)
            except Exception:
                pass
        fr = w.frameGeometry()
        if fr.width() > g.width() + 2 or fr.height() > g.height() + 2 or fr.x() < g.x() - 20 or fr.y() < g.y() - 20:
            try:
                w.move(g.x(), g.y())
            except Exception:
                pass
    except Exception:
        pass


def _schedule_clamp_mobile(w):
    for _cd in (0, 120, 350):
        QTimer.singleShot(_cd, lambda ww=w: _clamp_mobile_dialog(ww))


def _style_generic_window(w):
    try:
        if w is None or w is mw or not is_mobile_device() or not _use_ios_ui():
            return
        if type(w).__name__ == "QMenu":
            _style_popup_menu(w)
            return
        kind = getattr(w, "_ml_window_kind", None)
        if kind in ("stats", "browser", "preferences", "addons", "leaderboard"):
            return
        if type(w).__name__ in _GENERIC_SKIP_CLASSES:
            return
        dark = effective_dark()
        qss = _global_ios_qss(dark)
        if getattr(w, "_ml_generic_qss", None) != qss:
            w._ml_generic_qss = qss
            w.setStyleSheet(qss)
        _schedule_clamp_mobile(w)
    except Exception:
        pass


def _apply_global_qt_theme(force=False):
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        dark = effective_dark()
        if not force and getattr(mw, "_ml_global_qss_dark", None) == dark:
            return
        mw._ml_global_qss_dark = dark
        try:
            _apply_web_page_backgrounds()
        except Exception:
            pass
        app = QApplication.instance()
        if app is not None:
            try:
                if app.styleSheet():
                    app.setStyleSheet("")
            except Exception:
                pass
        for w in QApplication.topLevelWidgets():
            try:
                if w.isVisible():
                    _style_generic_window(w)
            except Exception:
                pass
    except Exception:
        log_error("global qt theme")


def _menu_qss(c):
    return f"""
QMenu {{
  background-color: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']};
  border-radius: 14px; padding: 5px; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
  font-size: 14px; outline: 0;
}}
QMenu::item {{
  padding: 5px 24px 5px 10px; margin: 1px 2px; border-radius: 8px; background: transparent; color: {c['text']};
}}
QMenu::item:selected {{ background: {c['blue']}; color: #ffffff; }}
QMenu::item:disabled {{ color: {c['muted']}; }}
QMenu::separator {{ height: 1px; background: {c['sep']}; margin: 4px 8px; }}
QMenu::indicator {{ width: 0px; height: 0px; }}
QMenu::icon {{ padding-left: 8px; }}
"""


def _style_popup_menu(menu):
    try:
        if menu is None or not _use_ios_ui():
            return
        c = _qt_palette(effective_dark())
        qss = _menu_qss(c)
        if menu.styleSheet() != qss:
            menu.setStyleSheet(qss)
        try:
            menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        except Exception:
            pass
    except Exception:
        pass


def _preferences_qss(c, compact=False):
    fs = "13px" if compact else "14px"
    gpad = "6px" if compact else "8px"
    try:
        _ensure_ui_icons()
    except Exception:
        pass
    check_path = os.path.join(WEB_DIR, "ml_check_white.svg").replace("\\", "/")
    chev_path = os.path.join(
        WEB_DIR, "ml_chev_dark.svg" if effective_dark() else "ml_chev_light.svg"
    ).replace("\\", "/")
    return _titlebar_qss(c) + f"""
QDialog {{ background: {c['bg']} !important; color: {c['text']} !important; }}
QWidget {{ color: {c['text']}; }}
QTabWidget::pane {{ border: none; background: transparent; }}
QTabWidget::tab-bar {{ left: 0; }}
QTabBar {{ background: transparent; }}
QTabBar::tab {{
  background: {c['fill']}; color: {c['text']}; padding: 8px 12px; margin: 3px 4px 6px 0;
  border-radius: 10px; min-height: 30px; font-size: 13px; font-weight: 600; border: none;
}}
QTabBar::tab:selected {{ background: {c['blue']}; color: #ffffff; }}
QTabBar::scroller {{ width: 56px; }}
QTabBar QToolButton {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 8px;
  min-width: 24px; max-width: 24px; min-height: 30px; max-height: 30px;
  margin: 3px 2px 6px 2px; padding: 0; font-size: 13px; font-weight: 700;
}}
QTabBar QToolButton:pressed {{ background: {c['blue']}; color: #ffffff; }}
QGroupBox {{
  background: {c['card']}; border: 1px solid {c['sep']}; border-radius: 16px;
  margin-top: 16px; padding: 20px {gpad} 12px {gpad}; font-size: 13px; font-weight: 700; color: {c['muted']};
}}
QGroupBox::title {{
  subcontrol-origin: margin; subcontrol-position: top left; left: 12px; top: 4px;
  padding: 0 6px; color: {c['muted']}; background: {c['card']};
}}
QLabel {{ color: {c['text']}; font-size: {fs}; background: transparent; }}
QCheckBox, QRadioButton {{ color: {c['text']}; font-size: {fs}; spacing: 8px; background: transparent; padding: 3px 0; }}
QCheckBox::indicator {{
  width: 20px; height: 20px; border: 1.5px solid {c['sep']}; border-radius: 6px; background: {c['card2']};
}}
QCheckBox::indicator:checked {{
  background: {c['blue']}; border-color: {c['blue']}; image: url({check_path});
}}
QCheckBox::indicator:disabled {{ background: {c['fill']}; border-color: {c['sep']}; }}
QRadioButton::indicator {{
  width: 20px; height: 20px; border: 1.5px solid {c['sep']}; border-radius: 10px; background: {c['card2']};
}}
QRadioButton::indicator:checked {{ background: #ffffff; border: 5px solid {c['blue']}; }}
QComboBox {{
  background: {c['card2']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 10px;
  padding: 6px 12px; min-height: 26px; font-size: 14px;
}}
QComboBox::drop-down {{ border: none; width: 26px; background: transparent; }}
QComboBox::down-arrow {{ image: url({chev_path}); width: 11px; height: 11px; }}
QComboBox QAbstractItemView {{
  background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 12px;
  selection-background-color: {c['blue']}; selection-color: #ffffff; outline: 0; padding: 4px;
}}
QSpinBox, QDoubleSpinBox, QLineEdit {{
  background: {c['card2']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 10px;
  padding: 6px 10px; min-height: 24px; font-size: 14px;
}}
QSpinBox::up-button, QSpinBox::down-button {{ width: 22px; background: transparent; border: none; }}
QPushButton {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 12px;
  padding: 9px 14px; min-height: 38px; font-size: {fs}; font-weight: 600;
}}
QPushButton:pressed {{ background: {c['blue']}; color: #ffffff; }}
QPushButton:disabled {{ color: {c['muted']}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollArea > QWidget > QWidget {{ background: transparent; }}
QWidget#mlPrefContent {{ background: transparent; }}
QScrollBar:vertical {{ width: 4px; background: transparent; }}
QScrollBar::handle:vertical {{ background: {c['sep']}; border-radius: 2px; min-height: 24px; }}
QScrollBar:horizontal {{ height: 4px; background: transparent; }}
QScrollBar::handle:horizontal {{ background: {c['sep']}; border-radius: 2px; min-width: 24px; }}
QDialogButtonBox QPushButton {{ min-width: 74px; }}
QPushButton#mlPrefFieldBtn {{
  background: {c['fill']}; color: {c['blue']}; border: none; border-radius: 9px;
  padding: 0 4px; min-height: 34px; max-height: 34px; min-width: 56px; max-width: 56px;
  font-size: 12px; font-weight: 700;
}}
QPushButton#mlPrefFieldBtn:pressed {{ background: {c['blue']}; color: #ffffff; }}
QPushButton#mlPrefFieldBtn:disabled {{ color: {c['muted']}; }}
"""


def _kioku_windows_mod():
    try:
        import kioku.windows as kw
        return kw
    except Exception:
        return None


def _patch_kioku_for_preferences():
    kw = _kioku_windows_mod()
    if kw is None or getattr(kw, "_ml_pref_patched", False):
        return kw
    try:
        orig_is_small = getattr(kw, "_is_small_dialog", None)
        if orig_is_small is not None:
            def _is_small_pref(w, avail):
                try:
                    if type(w).__name__ == "Preferences":
                        return False
                except Exception:
                    pass
                return orig_is_small(w, avail)
            kw._is_small_dialog = _is_small_pref
    except Exception:
        pass
    try:
        WM = getattr(kw, "WindowManager", None)
        if WM is not None:
            orig_add = getattr(WM, "_add_border", None)
            if orig_add is not None:
                def _add_border_pref(self, w):
                    try:
                        if type(w).__name__ == "Preferences":
                            b = self._border(w)
                            if b is not None:
                                try:
                                    b.setParent(None)
                                    b.deleteLater()
                                except Exception:
                                    pass
                            return
                    except Exception:
                        pass
                    return orig_add(self, w)
                WM._add_border = _add_border_pref
    except Exception:
        pass
    try:
        kw._ml_pref_patched = True
    except Exception:
        pass
    return kw


def _pref_target_rect(w=None):
    try:
        screen = None
        if w is not None:
            try:
                screen = w.screen()
            except Exception:
                screen = None
        if screen is None:
            screen = QGuiApplication.primaryScreen()
        if screen is None:
            return None
        return screen.availableGeometry()
    except Exception:
        return None


def _pref_remove_border(w):
    try:
        for b in w.findChildren(QWidget, "kiokuPopupBorder"):
            try:
                b.setParent(None)
                b.deleteLater()
            except Exception:
                pass
    except Exception:
        pass


def _pref_scroll_focus(w):
    try:
        from aqt.qt import QScrollArea
        fw = QApplication.focusWidget()
        if fw is None or fw is w or not w.isAncestorOf(fw):
            return
        target = fw
        try:
            par0 = fw.parentWidget()
            if isinstance(par0, _PrefFieldRow):
                target = par0
        except Exception:
            target = fw
        p = fw.parentWidget()
        while p is not None and p is not w:
            if isinstance(p, QScrollArea):
                try:
                    p.ensureWidgetVisible(target, 24, 24)
                except Exception:
                    pass
                try:
                    QTimer.singleShot(0, _ios_refresh_input_cursor)
                    QTimer.singleShot(120, _ios_refresh_input_cursor)
                except Exception:
                    pass
                break
            p = p.parentWidget()
    except Exception:
        pass


def _pref_restore_geometry(w, force=False):
    try:
        if w is None or not w.isVisible():
            return
        if getattr(w, "_ml_pref_geo_guard", False):
            return
        rect = _pref_target_rect(w)
        if rect is None or rect.isEmpty():
            return
        kw = _kioku_windows_mod()
        if kw is None:
            return
        mgr = getattr(kw, "_manager", None)
        if mgr is None:
            return
        w._ml_pref_geo_guard = True
        try:
            if w.geometry() != rect:
                w.setGeometry(rect)
            try:
                own = getattr(kw, "OWN_MARGINS", "kiokuMargins")
                if w.property(own) is None:
                    w.setProperty(own, (0, 0, 0, 0))
                mgr._layout(w)
            except Exception:
                pass
        finally:
            w._ml_pref_geo_guard = False
    except Exception:
        pass


class _PrefKeyboardGuard(QObject):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self._pending = False

    def _schedule(self, delay=0):
        if self._pending:
            return
        w = self.w
        try:
            if getattr(w, "_ml_pref_geo_fail", 0) >= 3:
                return
            now = time.time()
            if now - getattr(w, "_ml_pref_last_sched", 0.0) < 0.12:
                return
            w._ml_pref_last_sched = now
        except Exception:
            pass
        self._pending = True

        def run():
            self._pending = False
            _pref_restore_geometry(w)
            try:
                if _pref_keyboard_active():
                    _ios_reset_root_scroll()
            except Exception:
                pass
            _pref_scroll_focus(w)
            try:
                rect = _pref_target_rect(w)
                if rect is not None and w.isVisible() and w.geometry() != rect:
                    w._ml_pref_geo_fail = getattr(w, "_ml_pref_geo_fail", 0) + 1
                else:
                    w._ml_pref_geo_fail = 0
            except Exception:
                pass

        try:
            QTimer.singleShot(int(delay), run)
        except Exception:
            run()

    def eventFilter(self, obj, ev):
        try:
            if obj is self.w and ev is not None:
                if getattr(self.w, "_ml_pref_geo_guard", False):
                    return False
                t = ev.type()
                if t in (
                    QEvent.Type.Move,
                    QEvent.Type.Resize,
                    QEvent.Type.Show,
                    QEvent.Type.WindowStateChange,
                ):
                    rect = _pref_target_rect(self.w)
                    if rect is not None and self.w.isVisible() and self.w.geometry() != rect:
                        self._schedule(0)
        except Exception:
            pass
        return False


def _is_ios_runtime():
    try:
        if _philia_platform() == "ios":
            return True
    except Exception:
        pass
    try:
        if str(getattr(sys, "platform", "") or "").lower() in ("ios", "iphoneos", "ipados"):
            return True
    except Exception:
        pass
    try:
        if str(platform.system() or "").lower() == "ios":
            return True
    except Exception:
        pass
    try:
        import kioku_platform
        if hasattr(kioku_platform, "keyboard_frame") or hasattr(kioku_platform, "watch_keyboard"):
            return True
    except Exception:
        pass
    return False


def _pref_keyboard_active():
    try:
        import kioku_platform
        frame = getattr(kioku_platform, "keyboard_frame", None)
        if frame is not None and frame() is not None:
            return True
    except Exception:
        pass
    try:
        im = QGuiApplication.inputMethod()
        if im is not None:
            if im.isVisible():
                return True
            try:
                if not im.keyboardRectangle().isEmpty():
                    return True
            except Exception:
                pass
    except Exception:
        pass
    return False


_ios_scroll_reset_err_logged = False


def _ios_reset_root_scroll():
    """Qt iOS scrolls the whole app's root view up to reveal a focused native
    text field (QIOSInputContext::scrollToCursor), while Kioku already keeps
    the window's contents above the keyboard (windows.keyboard_overlap).
    That double shift pushed dialogs off the top of the screen and left
    selection handles floating in the wrong place. Undo Qt's root-view
    transform and window-level raising here."""
    global _ios_scroll_reset_err_logged
    try:
        if not _is_ios_runtime():
            return
        from rubicon.objc import ObjCClass
        from rubicon.objc.api import ObjCBoundMethod
        from rubicon.objc.runtime import load_library
        try:
            load_library("UIKit")
        except Exception:
            pass
        try:
            load_library("QuartzCore")
        except Exception:
            pass

        def _p(obj, name):
            v = getattr(obj, name)
            if isinstance(v, ObjCBoundMethod):
                v = v()
            return v

        app = _p(ObjCClass("UIApplication"), "sharedApplication")
        if app is None:
            return
        wins = []
        try:
            arr = _p(app, "windows")
            if arr is not None:
                for i in range(int(_p(arr, "count"))):
                    w2 = arr.objectAtIndex_(i)
                    if w2 is not None:
                        wins.append(w2)
        except Exception:
            pass
        try:
            scenes = _p(app, "connectedScenes")
            if scenes is not None:
                sarr = _p(scenes, "allObjects")
                if sarr is not None:
                    for i in range(int(_p(sarr, "count"))):
                        sc = sarr.objectAtIndex_(i)
                        if sc is None:
                            continue
                        sw = _p(sc, "windows")
                        if sw is not None:
                            for j in range(int(_p(sw, "count"))):
                                w2 = sw.objectAtIndex_(j)
                                if w2 is not None:
                                    wins.append(w2)
        except Exception:
            pass
        try:
            kw = _p(app, "keyWindow")
            if kw is not None:
                wins.append(kw)
        except Exception:
            pass
        if not wins:
            return
        CATransaction = None
        try:
            CATransaction = ObjCClass("CATransaction")
        except Exception:
            CATransaction = None
        tx = False
        if CATransaction is not None:
            try:
                _p(CATransaction, "begin")
                tx = True
                try:
                    CATransaction.setDisableActions_(True)
                except Exception:
                    pass
            except Exception:
                tx = False
        try:
            for win in wins:
                try:
                    # Jangan sentuh window sistem (keyboard, text effects,
                    # menu copy/paste/context menu). Mengubah level/transform
                    # window tersebut membuat keyboard/menu salin-tempel
                    # hilang atau tidak bisa dipakai.
                    wl = 0.0
                    try:
                        wl = float(_p(win, "windowLevel"))
                    except Exception:
                        wl = 0.0
                    desc = ""
                    try:
                        desc = str(_p(win, "description") or "")
                    except Exception:
                        desc = ""
                    cls_name = ""
                    if desc.startswith("<"):
                        cls_name = desc[1:].split(":", 1)[0].strip()
                    low_name = (cls_name or "").lower()
                    if not low_name:
                        low_name = desc.lower()
                    # Jangan skip berdasarkan windowLevel: jendela dialog
                    # Kioku/Preferences bisa berada di level > 500 dan tetap
                    # perlu direset transform-nya. Cukup lewati kelas window
                    # sistem (keyboard, menu salin/tempel, context menu).
                    # Cocokkan hanya nama kelas, bukan seluruh description
                    # (description UIWindow bisa menyebut rootViewController).
                    if any(
                        k in low_name
                        for k in (
                            "uitexteffectswindow",
                            "uiremotewindow",
                            "uiinputwindow",
                            "uieditinginteraction",
                            "uimenucontroller",
                            "contextmenu",
                            "popupmenu",
                            "keyboardwindow",
                        )
                    ):
                        continue
                    vc = _p(win, "rootViewController")
                    view = None
                    if vc is not None:
                        view = _p(vc, "view")
                    if view is None:
                        try:
                            subs = _p(win, "subviews")
                            if subs is not None and int(_p(subs, "count")) > 0:
                                view = subs.objectAtIndex_(0)
                        except Exception:
                            view = None
                    if view is None:
                        continue
                    layer = _p(view, "layer")
                    if layer is not None:
                        ident = (
                            1.0, 0.0, 0.0, 0.0,
                            0.0, 1.0, 0.0, 0.0,
                            0.0, 0.0, 1.0, 0.0,
                            0.0, 0.0, 0.0, 1.0,
                        )
                        anim = None
                        try:
                            anim = layer.animationForKey_("AnimateSubLayerTransform")
                        except Exception:
                            anim = None
                        is_ident = False
                        try:
                            cur = _p(layer, "sublayerTransform")
                            fields = [f[0] for f in type(cur)._fields_]
                            vals = tuple(float(getattr(cur, n)) for n in fields)
                            is_ident = vals == ident
                        except Exception:
                            is_ident = False
                        if anim is not None or not is_ident:
                            if anim is not None:
                                try:
                                    layer.removeAnimationForKey_("AnimateSubLayerTransform")
                                except Exception:
                                    pass
                            try:
                                layer.setSublayerTransform_(ident)
                            except Exception:
                                try:
                                    import ctypes
                                    from rubicon.objc.runtime import send_message

                                    class _T3D(ctypes.Structure):
                                        _fields_ = [("m%d" % k, ctypes.c_double) for k in range(16)]

                                    t = _T3D(*ident)
                                    send_message(
                                        layer,
                                        "setSublayerTransform:",
                                        t,
                                        restype=None,
                                        argtypes=[_T3D],
                                    )
                                except Exception:
                                    pass
                except Exception:
                    pass
        finally:
            if tx:
                try:
                    _p(CATransaction, "commit")
                except Exception:
                    pass
    except Exception:
        if not _ios_scroll_reset_err_logged:
            _ios_scroll_reset_err_logged = True
            try:
                log_error("ios root scroll reset")
            except Exception:
                pass


_ios_bounce_attempts = 0
_ios_bounce_done = False


def _ios_disable_webview_bounce():
    """Matikan rubber-band bounce UIScrollView milik WKWebView di iOS supaya
    daftar deck tidak goyang/pantul berlebihan saat ditarik di ujung atas atau
    bawah. Hanya menyentuh scrollView milik WKWebView, bukan scroll lain."""
    global _ios_bounce_attempts, _ios_bounce_done
    try:
        if not _is_ios_runtime():
            return
        _ios_bounce_attempts += 1
        from rubicon.objc import ObjCClass
        from rubicon.objc.api import ObjCBoundMethod
        from rubicon.objc.runtime import load_library
        try:
            load_library("UIKit")
        except Exception:
            pass
        try:
            load_library("WebKit")
        except Exception:
            pass

        def _p(obj, name):
            v = getattr(obj, name)
            if isinstance(v, ObjCBoundMethod):
                v = v()
            return v

        WKWebView = None
        try:
            WKWebView = ObjCClass("WKWebView")
        except Exception:
            WKWebView = None
        app = _p(ObjCClass("UIApplication"), "sharedApplication")
        if app is None:
            return
        roots = []
        try:
            arr = _p(app, "windows")
            if arr is not None:
                for i in range(int(_p(arr, "count"))):
                    w2 = arr.objectAtIndex_(i)
                    if w2 is not None:
                        roots.append(w2)
        except Exception:
            pass
        try:
            scenes = _p(app, "connectedScenes")
            if scenes is not None:
                sarr = _p(scenes, "allObjects")
                if sarr is not None:
                    for i in range(int(_p(sarr, "count"))):
                        sc = sarr.objectAtIndex_(i)
                        if sc is None:
                            continue
                        sw = _p(sc, "windows")
                        if sw is not None:
                            for j in range(int(_p(sw, "count"))):
                                w2 = sw.objectAtIndex_(j)
                                if w2 is not None:
                                    roots.append(w2)
        except Exception:
            pass
        found = [0]
        visited = [0]

        def _kill_bounce(sv):
            try:
                sv.setBounces_(False)
                sv.setAlwaysBounceVertical_(False)
                sv.setAlwaysBounceHorizontal_(False)
                found[0] += 1
            except Exception:
                pass

        def _walk(v, depth=0):
            if v is None or depth > 18 or visited[0] > 3000 or found[0] > 4:
                return
            visited[0] += 1
            low = ""
            try:
                low = str(_p(v, "description") or "").lower()
            except Exception:
                low = ""
            try:
                if WKWebView is not None and bool(v.isKindOfClass_(WKWebView)):
                    sv = _p(v, "scrollView")
                    if sv is not None:
                        _kill_bounce(sv)
                    return
            except Exception:
                pass
            if "wkwebview" in low:
                try:
                    sv = _p(v, "scrollView")
                    if sv is not None:
                        _kill_bounce(sv)
                    return
                except Exception:
                    pass
            if "wkscrollview" in low:
                _kill_bounce(v)
                return
            try:
                subs = _p(v, "subviews")
                if subs is not None:
                    n = int(_p(subs, "count"))
                    for i in range(n):
                        ch = subs.objectAtIndex_(i)
                        if ch is not None:
                            _walk(ch, depth + 1)
            except Exception:
                pass

        for r in roots:
            try:
                _walk(r, 0)
            except Exception:
                pass
        if found[0] > 0:
            _ios_bounce_done = True
    except Exception:
        pass


_ios_kbd_guard_timer = None
_ios_focus_hooked = False
_pref_scroll_gesture_enabled = True


def _pref_set_scroll_gesture_enabled(enabled):
    """Saat keyboard iOS terbuka, lepas QScroller dari halaman Preferences
    supaya long-press / seleksi / menu salin-tempel pada QLineEdit tidak
    direbut gesture scroll. Saat keyboard ditutup, pasang lagi."""
    global _pref_scroll_gesture_enabled
    try:
        enabled = bool(enabled)
        if _pref_scroll_gesture_enabled == enabled:
            return
        _pref_scroll_gesture_enabled = enabled
        from aqt.qt import QScrollArea, QScroller
        for w in QApplication.topLevelWidgets():
            try:
                if type(w).__name__ != "Preferences" or not w.isVisible():
                    continue
                for sc in w.findChildren(QScrollArea):
                    try:
                        if sc.objectName() == "kiokuTabStrip":
                            continue
                        vp = sc.viewport()
                        if enabled:
                            _grab_scroll_gesture(sc)
                        else:
                            QScroller.ungrabGesture(vp)
                    except Exception:
                        pass
            except Exception:
                pass
    except Exception:
        pass


def _ios_refresh_input_cursor():
    """Minta Qt/platform iOS menghitung ulang posisi kursor/seleksi setelah
    scroll atau geser window, supaya selection handle biru tidak nyangkut di
    posisi lama (di bawah field)."""
    try:
        if not _is_ios_runtime():
            return
        im = QGuiApplication.inputMethod()
        if im is None:
            return
        try:
            from aqt.qt import Qt as _Qt
            q = getattr(_Qt.InputMethodQuery, "ImQueryAll", None)
            if q is not None:
                im.update(q)
            else:
                im.update()
        except Exception:
            try:
                im.update()
            except Exception:
                pass
    except Exception:
        pass


def _ios_keyboard_scroll_tick():
    try:
        need_reset = False
        prefs_visible = []
        try:
            for w in QApplication.topLevelWidgets():
                if type(w).__name__ == "Preferences" and w.isVisible():
                    prefs_visible.append(w)
        except Exception:
            pass
        native_focus = False
        try:
            from aqt.qt import (
                QLineEdit,
                QTextEdit,
                QPlainTextEdit,
                QAbstractSpinBox,
                QComboBox,
            )
            fw = QApplication.focusWidget()
            if fw is not None and isinstance(
                fw, (QLineEdit, QTextEdit, QPlainTextEdit, QAbstractSpinBox, QComboBox)
            ):
                win = fw.window()
                if win is not None and win is not mw:
                    native_focus = True
        except Exception:
            pass
        # Cepat keluar kalau tidak ada Preferences/text-field aktif. Timer ini
        # jalan 20x/detik di iOS; jangan panggil bridge keyboard/platform saat
        # user cuma scroll dialog Pengaturan/Stats (bikin frame drop).
        if not prefs_visible and not native_focus:
            try:
                if not _pref_scroll_gesture_enabled:
                    _pref_set_scroll_gesture_enabled(True)
            except Exception:
                pass
            return
        kb = _pref_keyboard_active()
        try:
            if prefs_visible:
                # Lepas gesture scroll bukan cuma saat keyboard terdeteksi,
                # tapi juga saat field di Preferences sedang fokus; supaya
                # tap tombol Salin/Tempel & seleksi teks tidak direbut.
                _pref_set_scroll_gesture_enabled(not (kb or native_focus))
            else:
                _pref_set_scroll_gesture_enabled(True)
        except Exception:
            pass
        if prefs_visible and (native_focus or kb):
            need_reset = True
            for w in prefs_visible:
                _pref_restore_geometry(w)
        if native_focus:
            need_reset = True
        if need_reset:
            _ios_reset_root_scroll()
    except Exception:
        pass


def _pref_scroll_focus_all():
    try:
        for w in QApplication.topLevelWidgets():
            if type(w).__name__ == "Preferences" and w.isVisible():
                _pref_scroll_focus(w)
    except Exception:
        pass


def _on_ios_kbd_event(*_a):
    try:
        for delay in (0, 20, 50, 100, 180, 320, 550, 800):
            QTimer.singleShot(delay, _ios_keyboard_scroll_tick)
        for delay in (80, 200, 400):
            QTimer.singleShot(delay, _pref_scroll_focus_all)
    except Exception:
        pass


def _on_ios_focus_changed(*_a):
    try:
        for delay in (0, 20, 50, 100, 180, 320):
            QTimer.singleShot(delay, _ios_keyboard_scroll_tick)
        for delay in (80, 200):
            QTimer.singleShot(delay, _pref_scroll_focus_all)
    except Exception:
        pass


def _ensure_ios_keyboard_scroll_guard():
    global _ios_kbd_guard_timer, _ios_focus_hooked
    try:
        if not _is_ios_runtime():
            return
        if _ios_kbd_guard_timer is None:
            t = QTimer(mw)
            t.setInterval(50)
            t.timeout.connect(_ios_keyboard_scroll_tick)
            t.start()
            _ios_kbd_guard_timer = t
        if not _ios_focus_hooked:
            _ios_focus_hooked = True
            try:
                app = QGuiApplication.instance()
                sig = getattr(app, "focusObjectChanged", None)
                if sig is not None:
                    sig.connect(_on_ios_focus_changed)
            except Exception:
                pass
            try:
                im = QGuiApplication.inputMethod()
                if im is not None:
                    for name in ("visibleChanged", "keyboardRectangleChanged"):
                        sig = getattr(im, name, None)
                        if sig is not None:
                            sig.connect(_on_ios_kbd_event)
            except Exception:
                pass
            try:
                _pref_watch_keyboard()
            except Exception:
                pass
    except Exception:
        pass


_pref_kbd_watching = False


def _pref_watch_keyboard():
    global _pref_kbd_watching
    if _pref_kbd_watching:
        return
    try:
        import kioku_platform
        watch = getattr(kioku_platform, "watch_keyboard", None)
        if watch is None:
            return

        def _on_kbd():
            try:
                for delay in (0, 40, 100, 200, 320):
                    QTimer.singleShot(delay, _on_kbd_tick)
            except Exception:
                pass

        def _on_kbd_tick():
            try:
                _ios_reset_root_scroll()
                for w in QApplication.topLevelWidgets():
                    if type(w).__name__ != "Preferences" or not w.isVisible():
                        continue
                    _pref_restore_geometry(w)
                    _pref_scroll_focus(w)
                _ios_refresh_input_cursor()
            except Exception:
                pass

        watch(_on_kbd)
        _pref_kbd_watching = True
    except Exception:
        pass


def _pref_stack_hbox_groups(content):
    try:
        from aqt.qt import QGroupBox
        lay = content.layout()
        if lay is None:
            return False
        changed = False
        i = 0
        while i < lay.count():
            it = lay.itemAt(i)
            sub = it.layout() if it is not None else None
            if isinstance(sub, QHBoxLayout):
                groups = []
                others = 0
                for k in range(sub.count()):
                    ww = sub.itemAt(k).widget()
                    if isinstance(ww, QGroupBox):
                        groups.append(ww)
                    elif ww is not None:
                        others += 1
                if len(groups) >= 2 and others == 0:
                    idx = i
                    for g in groups:
                        sub.removeWidget(g)
                    lay.removeItem(sub)
                    try:
                        sub.setParent(None)
                        sub.deleteLater()
                    except Exception:
                        pass
                    for j, g in enumerate(groups):
                        lay.insertWidget(idx + j, g)
                    changed = True
                    i = idx + len(groups)
                    continue
            i += 1
        return changed
    except Exception:
        return False


def _pref_stack_scheduler_rows(content):
    try:
        from aqt.qt import QGroupBox, QGridLayout, QSpinBox
        groups = [g for g in content.findChildren(QGroupBox) if g.objectName() == "schedulerGroup"]
        if not groups:
            for g in content.findChildren(QGroupBox):
                if g.findChildren(QSpinBox):
                    groups.append(g)
                    break
        for g in groups:
            if getattr(g, "_ml_rows_stacked", False):
                continue
            gl = g.layout()
            if gl is None:
                continue
            grid = None
            grid_idx = -1
            for j in range(gl.count()):
                it = gl.itemAt(j)
                if isinstance(it.layout(), QGridLayout):
                    grid = it.layout()
                    grid_idx = j
                    break
            if grid is None:
                continue
            items = []
            for j in range(grid.count()):
                it = grid.itemAt(j)
                ww = it.widget() if it is not None else None
                if ww is not None:
                    r, c, _rs, _cs = grid.getItemPosition(j)
                    items.append((r, c, ww))
            if not items:
                continue
            rows = {}
            for r, c, ww in items:
                rows.setdefault(r, []).append((c, ww))
            gl.removeItem(grid)
            try:
                grid.setParent(None)
                grid.deleteLater()
            except Exception:
                pass
            newv = QVBoxLayout()
            newv.setContentsMargins(0, 0, 0, 0)
            newv.setSpacing(6)
            for r in sorted(rows):
                row = QVBoxLayout()
                row.setContentsMargins(0, 0, 0, 0)
                row.setSpacing(2)
                for c, ww in sorted(rows[r]):
                    try:
                        ww.setParent(g)
                    except Exception:
                        pass
                    row.addWidget(ww)
                newv.addLayout(row)
            gl.insertLayout(grid_idx if grid_idx >= 0 else gl.count(), newv)
            g._ml_rows_stacked = True
    except Exception:
        pass


def _pref_stack_responsive_fields(content):
    """Ubah baris grid/hbox berisi input di Preferences menjadi susunan
    vertikal supaya muat di layar 320-390px."""
    try:
        from aqt.qt import (
            QGridLayout,
            QHBoxLayout,
            QBoxLayout,
            QComboBox,
            QSpinBox,
            QDoubleSpinBox,
            QLineEdit,
            QVBoxLayout,
        )
        if content is None:
            return
        # hbox: label + combo/spin/lineedit -> tumpuk vertikal
        for hb in content.findChildren(QHBoxLayout):
            try:
                if getattr(hb, "_ml_stacked_fields", False):
                    continue
                has_input = False
                nwidgets = 0
                for i in range(hb.count()):
                    it = hb.itemAt(i)
                    ww = it.widget() if it is not None else None
                    if ww is not None:
                        nwidgets += 1
                        if isinstance(ww, (QComboBox, QSpinBox, QDoubleSpinBox, QLineEdit)):
                            has_input = True
                if has_input and nwidgets >= 2:
                    hb.setDirection(QBoxLayout.Direction.TopToBottom)
                    hb.setSpacing(3)
                    hb._ml_stacked_fields = True
            except Exception:
                pass

        # grid di dalam groupbox / halaman: ubah menjadi baris-baris vbox
        for grid in list(content.findChildren(QGridLayout)):
            try:
                if getattr(grid, "_ml_rows_stacked", False) or getattr(grid, "_ml_grid_stacked", False):
                    continue
                entries = []
                for j in range(grid.count()):
                    sj = grid.itemAt(j)
                    if sj is None:
                        continue
                    ww = sj.widget()
                    if ww is None:
                        continue
                    r, c, _rs, _cs = grid.getItemPosition(j)
                    entries.append((r, c, ww))
                if not entries:
                    continue
                rows = {}
                for r, c, ww in entries:
                    rows.setdefault(r, []).append((c, ww))
                gm = grid.contentsMargins()
                while grid.count():
                    grid.takeAt(0)
                try:
                    grid.setContentsMargins(0, 0, 0, 0)
                    grid.setHorizontalSpacing(0)
                    grid.setVerticalSpacing(0)
                except Exception:
                    pass
                newv = QVBoxLayout()
                newv.setContentsMargins(gm.left(), gm.top(), gm.right(), gm.bottom())
                newv.setSpacing(9)
                for r in sorted(rows):
                    rowl = QVBoxLayout()
                    rowl.setContentsMargins(0, 0, 0, 0)
                    rowl.setSpacing(3)
                    for c, ww in sorted(rows[r]):
                        rowl.addWidget(ww)
                    newv.addLayout(rowl)
                grid.addLayout(newv, 0, 0)
                try:
                    for c in range(grid.columnCount()):
                        grid.setColumnStretch(c, 1 if c == 0 else 0)
                    for r in range(grid.rowCount()):
                        grid.setRowStretch(r, 1 if r == 0 else 0)
                except Exception:
                    pass
                grid._ml_grid_stacked = True
            except Exception:
                pass
    except Exception:
        pass


def _pref_style_footer(w):
    try:
        if w is None:
            return
        for lab in w.findChildren(QLabel):
            try:
                if lab.parent() is not w:
                    continue
                txt = lab.text() or ""
                if not txt:
                    continue
                lab.setWordWrap(True)
                lab.setAlignment(
                    Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
                )
                lab.setStyleSheet("font-size: 12px; color: palette(mid);")
                if lab.minimumHeight() < 32:
                    lab.setMinimumHeight(32)
            except Exception:
                pass
    except Exception:
        pass


class _PrefLayoutGuard(QObject):
    def __init__(self, w):
        super().__init__(w)
        self.w = w
        self._pending = False

    def eventFilter(self, obj, ev):
        try:
            if ev.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.LayoutRequest):
                if not self._pending:
                    self._pending = True
                    def _run(ww=self.w):
                        try:
                            self._pending = False
                            _pref_fix_wrapped_labels(ww)
                            _pref_style_footer(ww)
                        except Exception:
                            pass
                    QTimer.singleShot(50, _run)
        except Exception:
            pass
        return False


_PREF_LABEL_SHORT = {
    "Hide top bar during review": "Hide top bar in review",
    "Hide bottom bar during review": "Hide bottom bar in review",
    "Show play buttons on cards with audio": "Show audio play buttons",
    "Interrupt current audio when answering": "Interrupt audio on answer",
    "Show next review time above answer buttons": "Show next review time",
    "Spacebar (or enter) also answers card": "Spacebar/Enter answers card",
    "Generate LaTeX images (security risk)": "Generate LaTeX images",
    "Paste without shift key strips formatting": "Paste strips formatting",
    "Automatically sync on profile open/close": "Auto sync on profile open/close",
    "On next sync, force changes in one direction": "Force one-way sync next time",
    "Create/update this deck even if empty": "Create deck even if empty",
    "Reschedule cards based on my answers in this deck": "Reschedule based on my answers",
}


def _pref_page_content(page):
    try:
        if page is None:
            return None
        sc = getattr(page, "_ml_pref_scroll", None)
        if sc is not None:
            try:
                return sc.widget()
            except Exception:
                return None
        from aqt.qt import QScrollArea
        if isinstance(page, QScrollArea):
            return page.widget()
        return page
    except Exception:
        return page


def _pref_wrap_page_scroll(page):
    """Bungkus halaman tab Qt biasa (Anki 26) dengan QScrollArea vertikal.

    Di iOS/Kioku lama halaman sudah berupa QScrollArea, jadi fungsi ini
    idempotent dan langsung mengembalikan scroll yang ada.
    """
    try:
        if page is None:
            return None
        from aqt.qt import QScrollArea, QFrame, QAbstractScrollArea
        if isinstance(page, QScrollArea):
            page._ml_pref_scroll = page
            return page
        existing = getattr(page, "_ml_pref_scroll", None)
        if existing is not None:
            return existing
        old = page.layout()
        if old is None:
            return None
        # Halaman berisi webview (Experiments) jangan dibungkus; webview
        # mengatur scroll internalnya sendiri.
        try:
            for ch in page.findChildren(QWidget):
                if "WebView" in type(ch).__name__:
                    return None
        except Exception:
            pass
        # Kalau layout sudah hanya berisi satu QScrollArea, pakai itu.
        try:
            if old.count() == 1:
                only = old.itemAt(0).widget() if old.itemAt(0) is not None else None
                if isinstance(only, QScrollArea):
                    page._ml_pref_scroll = only
                    return only
        except Exception:
            pass
        scroll = QScrollArea(page)
        scroll.setObjectName("mlPrefScroll")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        try:
            scroll.viewport().setAutoFillBackground(False)
            scroll.setAutoFillBackground(False)
            scroll.setVerticalScrollMode(QAbstractScrollArea.ScrollMode.ScrollPerPixel)
        except Exception:
            pass
        content = QWidget(scroll)
        content.setObjectName("mlPrefContent")
        content.setAutoFillBackground(False)
        new_lay = QVBoxLayout(content)
        m = old.contentsMargins()
        new_lay.setContentsMargins(m.left(), m.top(), m.right(), m.bottom())
        try:
            sp = old.spacing()
            new_lay.setSpacing(sp if sp is not None else 6)
        except Exception:
            new_lay.setSpacing(6)

        def _reparent_widgets(lay):
            try:
                for ii in range(lay.count()):
                    it2 = lay.itemAt(ii)
                    if it2 is None:
                        continue
                    w2 = it2.widget()
                    if w2 is not None:
                        try:
                            w2.setParent(content)
                        except Exception:
                            pass
                    else:
                        sub2 = it2.layout()
                        if sub2 is not None:
                            _reparent_widgets(sub2)
            except Exception:
                pass

        while old.count():
            it = old.takeAt(0)
            if it is None:
                continue
            ww = it.widget()
            if ww is not None:
                new_lay.addWidget(ww)
                continue
            sub = it.layout()
            if sub is not None:
                _reparent_widgets(sub)
                new_lay.addLayout(sub)
                continue
            sp = it.spacerItem()
            if sp is not None:
                new_lay.addItem(sp)
        try:
            old.setContentsMargins(0, 0, 0, 0)
            old.setSpacing(0)
        except Exception:
            pass
        scroll.setWidget(content)
        old.addWidget(scroll)
        page._ml_pref_scroll = scroll
        try:
            _grab_scroll_gesture(scroll)
        except Exception:
            pass
        return scroll
    except Exception:
        return None


def _pref_find_layout_with(lay, widget, _depth=0):
    try:
        if lay is None or widget is None or _depth > 14:
            return None, -1
        for i in range(lay.count()):
            it = lay.itemAt(i)
            if it is None:
                continue
            ww = it.widget()
            if ww is widget:
                return lay, i
            if ww is not None:
                subw = ww.layout()
                if subw is not None:
                    found, idx = _pref_find_layout_with(subw, widget, _depth + 1)
                    if found is not None:
                        return found, idx
            sub = it.layout()
            if sub is not None:
                found, idx = _pref_find_layout_with(sub, widget, _depth + 1)
                if found is not None:
                    return found, idx
    except Exception:
        pass
    return None, -1


class _PrefFieldSelGuard(QObject):
    """Simpan seleksi QLineEdit tepat sebelum focus pindah (mis. saat tombol
    Salin ditekan). Di iOS/Qt, klik tombol di QScrollArea bisa membuat
    QLineEdit kehilangan fokus dan menghapus seleksinya sebelum handler
    tombol membaca selectedText()."""

    def __init__(self, le):
        super().__init__(le)
        self.le = le

    def eventFilter(self, obj, ev):
        try:
            if obj is self.le:
                t = ev.type()
                if t == QEvent.Type.FocusOut:
                    try:
                        if self.le.hasSelectedText() and self.le.selectionLength() > 0:
                            self.le._ml_saved_sel = (
                                int(self.le.selectionStart()),
                                int(self.le.selectionLength()),
                                time.time(),
                            )
                        else:
                            self.le._ml_saved_sel = None
                    except Exception:
                        self.le._ml_saved_sel = None
                elif t == QEvent.Type.FocusIn:
                    try:
                        self.le._ml_saved_sel = None
                    except Exception:
                        pass
        except Exception:
            pass
        return False


class _PrefFieldRow(QWidget):
    """Baris input + tombol Salin/Tempel yang menyesuaikan lebar layar."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("mlPrefFieldRow")
        self.setStyleSheet("QWidget#mlPrefFieldRow { background: transparent; }")
        from aqt.qt import QGridLayout, QSizePolicy
        try:
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        except Exception:
            pass
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setHorizontalSpacing(6)
        self._grid.setVerticalSpacing(6)
        try:
            # Jangan diubah oleh penata grid Preferences global.
            self._grid._ml_rows_stacked = True
            self._grid._ml_grid_stacked = True
        except Exception:
            pass
        self._ml_narrow = None
        self._ml_reflowing = False
        self._le = None
        self._btn_copy = None
        self._btn_paste = None

    def set_widgets(self, le, btn_copy, btn_paste):
        self._le = le
        self._btn_copy = btn_copy
        self._btn_paste = btn_paste
        self._apply_layout(force=True)

    def _apply_layout(self, force=False):
        if self._ml_reflowing or self._le is None:
            return
        try:
            w = int(self.width())
            # Di bawah ~292px tombol diletakkan di bawah field supaya
            # kolom input (mis. Answer Keys) tidak tersisa sempit.
            narrow = w > 0 and w < 292
            if not force and narrow == self._ml_narrow:
                return
            self._ml_narrow = narrow
            self._ml_reflowing = True
            g = self._grid
            for ww in (self._le, self._btn_copy, self._btn_paste):
                if ww is not None:
                    g.removeWidget(ww)
            if narrow:
                g.addWidget(self._le, 0, 0, 1, 3)
                g.addWidget(self._btn_copy, 1, 1)
                g.addWidget(self._btn_paste, 1, 2)
            else:
                g.addWidget(self._le, 0, 0)
                g.addWidget(self._btn_copy, 0, 1)
                g.addWidget(self._btn_paste, 0, 2)
            try:
                g.setColumnStretch(0, 1)
                g.setColumnStretch(1, 0)
                g.setColumnStretch(2, 0)
            except Exception:
                pass
            self.updateGeometry()
        except Exception:
            pass
        finally:
            self._ml_reflowing = False

    def resizeEvent(self, ev):
        try:
            super().resizeEvent(ev)
            self._apply_layout(force=False)
        except Exception:
            pass


def _pref_add_field_buttons(le, content=None):
    try:
        if le is None:
            return
        if getattr(le, "_ml_field_wrapped", False):
            return
        from aqt.qt import QAbstractSpinBox, QComboBox, QBoxLayout, QFormLayout
        par = le.parentWidget()
        if isinstance(par, (QAbstractSpinBox, QComboBox)):
            return
        if le.objectName() in ("qt_spinbox_lineedit",):
            return
        if le.isReadOnly():
            return
        if content is not None and hasattr(content, "layout"):
            root = content.layout()
        else:
            root = par.layout() if par is not None else None
        if root is None:
            return
        # Kalau line edit sudah berada di dalam row buatan kita, tandai saja.
        tmp = par
        for _ in range(4):
            if isinstance(tmp, _PrefFieldRow):
                le._ml_field_wrapped = True
                return
            tmp = tmp.parentWidget() if tmp is not None else None
        lay, idx = _pref_find_layout_with(root, le)
        if lay is None or idx < 0:
            return
        is_box = isinstance(lay, QBoxLayout)
        is_form = isinstance(lay, QFormLayout)
        pos = None
        if is_box:
            lay.removeWidget(le)
        elif is_form:
            try:
                pos = lay.getWidgetPosition(le)
            except Exception:
                pos = None
            lay.removeWidget(le)
        else:
            try:
                pos = lay.getItemPosition(idx)
            except Exception:
                pos = (0, 0, 1, 1)
            lay.removeWidget(le)
        row = _PrefFieldRow(par if par is not None else le)
        btn_copy = QPushButton("Salin", row)
        btn_paste = QPushButton("Tempel", row)
        for b in (btn_copy, btn_paste):
            b.setObjectName("mlPrefFieldBtn")
            b.setFixedSize(56, 34)
            try:
                b.setAutoDefault(False)
                b.setDefault(False)
                b.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            except Exception:
                pass

        def _copy(_checked=False, le=le):
            try:
                txt = le.selectedText()
                saved = getattr(le, "_ml_saved_sel", None)
                if not txt and saved:
                    try:
                        st, ln, ts = saved
                        if time.time() - float(ts) < 1.2:
                            cur = le.text() or ""
                            if ln > 0 and 0 <= st < len(cur):
                                txt = cur[st : st + ln]
                    except Exception:
                        pass
                    try:
                        le._ml_saved_sel = None
                    except Exception:
                        pass
                if not txt:
                    txt = le.text() or ""
                if txt:
                    QApplication.clipboard().setText(txt)
            except Exception:
                pass

        def _paste(_checked=False, le=le):
            try:
                cb = QApplication.clipboard()
                txt = cb.text() if cb is not None else ""
                txt = txt.strip()
                if not txt:
                    return
                le.setFocus()
                try:
                    sel = le.selectedText()
                    if sel:
                        # Ada seleksi: ganti hanya bagian yang dipilih.
                        # (Qt paste memakai teks clipboard asli; kalau ada
                        # newline di ujung, pangkas dulu via setText.)
                        cur = le.text() or ""
                        st = int(le.selectionStart())
                        ln = int(le.selectionLength())
                        new = cur[:st] + txt + cur[st + ln :]
                        le.setText(new)
                        le.setCursorPosition(st + len(txt))
                    else:
                        # Jangan panggil selectAll(): di iOS itu memunculkan
                        # seleksi biru + handle native yang posisinya bisa
                        # nyasar. Ganti isi field langsung tanpa seleksi.
                        le.setText(txt)
                        le.setCursorPosition(len(txt))
                    le._ml_saved_sel = None
                except Exception:
                    try:
                        le.setText(txt)
                        le.setCursorPosition(len(txt))
                    except Exception:
                        pass
            except Exception:
                pass

        btn_copy.clicked.connect(_copy)
        btn_paste.clicked.connect(_paste)
        try:
            if getattr(le, "_ml_sel_guard", None) is None:
                le._ml_sel_guard = _PrefFieldSelGuard(le)
                le.installEventFilter(le._ml_sel_guard)
        except Exception:
            pass
        row.set_widgets(le, btn_copy, btn_paste)
        if is_box:
            try:
                lay.insertWidget(idx, row)
            except Exception:
                pass
        elif is_form:
            try:
                if pos is not None and pos[0] >= 0:
                    lay.setWidget(int(pos[0]), pos[1], row)
                else:
                    lay.addRow(row)
            except Exception:
                try:
                    lay.addRow(row)
                except Exception:
                    pass
        else:
            r, c, rs, cs = pos if pos is not None else (0, 0, 1, 1)
            try:
                lay.addWidget(row, r, c, rs, cs)
            except Exception:
                pass
        le._ml_field_wrapped = True
        le._ml_field_btns = [btn_copy, btn_paste]
        try:
            le.setMinimumWidth(0)
        except Exception:
            pass
    except Exception:
        pass


def _pref_tune_responsive(content):
    try:
        if content is None:
            return
        from aqt.qt import QComboBox, QCheckBox, QLabel, QSizePolicy, QLineEdit
        for le in content.findChildren(QLineEdit):
            try:
                _pref_add_field_buttons(le, content)
            except Exception:
                pass
        try:
            lay_c = content.layout()
            if lay_c is not None:
                m = lay_c.contentsMargins()
                nl = min(6, max(0, m.left()))
                nr = min(6, max(0, m.right()))
                if nl != m.left() or nr != m.right():
                    lay_c.setContentsMargins(nl, m.top(), nr, m.bottom())
        except Exception:
            pass
        for cb in content.findChildren(QComboBox):
            try:
                cb.setSizeAdjustPolicy(
                    QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon
                )
                cb.setMinimumContentsLength(6)
                cb.setMinimumWidth(48)
                pol = cb.sizePolicy()
                # Ignored membuat layout boleh menyusutkan combo di layar
                # sempit; tetap melebar mengisi kolom yang tersedia.
                cb.setSizePolicy(QSizePolicy.Policy.Ignored, pol.verticalPolicy())
            except Exception:
                pass
        for chk in content.findChildren(QCheckBox):
            try:
                txt = chk.text() or ""
                short = _PREF_LABEL_SHORT.get(txt)
                if short is not None:
                    chk._ml_pref_full_text = txt
                    chk.setToolTip(txt)
                    chk.setText(short)
                elif hasattr(chk, "_ml_pref_full_text"):
                    full = chk._ml_pref_full_text
                    if txt not in (full, _PREF_LABEL_SHORT.get(full)):
                        chk._ml_pref_full_text = txt
                        chk.setToolTip(txt)
            except Exception:
                pass
        for lab in content.findChildren(QLabel):
            try:
                txt = lab.text() or ""
                if not txt or lab.wordWrap():
                    continue
                if len(txt) > 45:
                    lab.setWordWrap(True)
                    pol = lab.sizePolicy()
                    lab.setSizePolicy(
                        pol.horizontalPolicy(), QSizePolicy.Policy.MinimumExpanding
                    )
            except Exception:
                pass
    except Exception:
        pass


def _pref_clamp_to_screen(w):
    try:
        if w is None or not w.isVisible():
            return
        kw = _kioku_windows_mod()
        if kw is not None and getattr(kw, "_manager", None) is not None:
            return
        g = _pref_target_rect(w)
        if g is None or g.isEmpty():
            return
        nw = min(int(w.width()), int(g.width()))
        nh = min(int(w.height()), int(g.height()))
        if nw > 200 and nh > 200 and (nw, nh) != (w.width(), w.height()):
            w.resize(nw, nh)
    except Exception:
        pass


def _pref_lock_horizontal(scroll):
    try:
        from aqt.qt import QScrollArea
        if not isinstance(scroll, QScrollArea):
            return
        try:
            if scroll.objectName() == "kiokuTabStrip":
                return
        except Exception:
            pass
        try:
            scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        except Exception:
            pass
        sb = scroll.horizontalScrollBar()
        if not getattr(scroll, "_ml_hlock", False):
            scroll._ml_hlock = True

            def _zero_val(v, sb=sb):
                try:
                    if sb.value() != 0:
                        sb.setValue(0)
                except Exception:
                    pass

            def _zero_range(mn, mx, sb=sb):
                try:
                    if mn != 0 or mx != 0:
                        sb.setRange(0, 0)
                except Exception:
                    pass

            sb.valueChanged.connect(_zero_val)
            sb.rangeChanged.connect(_zero_range)
        if sb.minimum() != 0 or sb.maximum() != 0:
            sb.setRange(0, 0)
        if sb.value() != 0:
            sb.setValue(0)
    except Exception:
        pass


def _pref_fix_wrapped_labels(w):
    try:
        from aqt.qt import QTabWidget, QScrollArea, QLabel, QSizePolicy
        tw = w.findChild(QTabWidget)
        if tw is None:
            return
        for i in range(tw.count()):
            try:
                page = tw.widget(i)
                if page is None:
                    continue
                scroll = _pref_wrap_page_scroll(page)
                content = _pref_page_content(page)
                if content is None:
                    continue
                try:
                    lay = content.layout()
                    if lay is not None:
                        lay.activate()
                except Exception:
                    pass
                for lab in content.findChildren(QLabel):
                    try:
                        txt = lab.text() or ""
                        if not txt or not lab.wordWrap():
                            continue
                        # Halaman tab yang belum aktif punya lebar layout
                        # lama; hitung ulang saat benar-benar tampil supaya
                        # tinggi tidak kurang dan teks tidak terpotong.
                        if not lab.isVisible():
                            continue
                        width = int(lab.width())
                        if width < 30:
                            width = max(120, int(content.width()) - 20)
                        fm = lab.fontMetrics()
                        br = fm.boundingRect(
                            0,
                            0,
                            max(20, width - 4),
                            10000,
                            int(Qt.TextFlag.TextWordWrap.value),
                            txt,
                        )
                        # Beri cadangan 1 baris supaya perbedaan metrik font
                        # iOS vs Qt tidak memotong baris terakhir.
                        need = max(
                            int(fm.height()) + 8,
                            int(br.height()) + int(fm.lineSpacing()) + 8,
                        )
                        # Qt6 kadang mengembalikan heightForWidth/sizeHint
                        # yang terlalu tinggi untuk QLabel wordWrap ber-style;
                        # kunci tingginya ke hasil hitungan font metrics.
                        try:
                            if lab.alignment() != (Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop):
                                lab.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
                        except Exception:
                            pass
                        if lab.minimumHeight() != need:
                            lab.setMinimumHeight(need)
                        if lab.maximumHeight() != need:
                            lab.setMaximumHeight(need)
                    except Exception:
                        pass
                try:
                    content.updateGeometry()
                    if content.layout() is not None:
                        content.layout().invalidate()
                except Exception:
                    pass
            except Exception:
                pass
    except Exception:
        pass


def _pref_wrap_all_fields(w):
    try:
        from aqt.qt import QTabWidget, QLineEdit
        if w is None:
            return
        tw = w.findChild(QTabWidget)
        if tw is None:
            return
        for i in range(tw.count()):
            page = tw.widget(i)
            content = _pref_page_content(page)
            if content is None:
                continue
            for le in content.findChildren(QLineEdit):
                try:
                    _pref_add_field_buttons(le, content)
                except Exception:
                    pass
        # Field yang dibuat khusus di luar QTabWidget (jika ada)
        for le in w.findChildren(QLineEdit):
            if getattr(le, "_ml_field_wrapped", False):
                continue
            try:
                _pref_add_field_buttons(le, w)
            except Exception:
                pass
    except Exception:
        pass


def _fix_preferences_layout(w):
    try:
        from aqt.qt import QTabWidget, QScrollArea, QGroupBox, QLineEdit
        tw = w.findChild(QTabWidget)
        if tw is None:
            return
        for i in range(tw.count()):
            try:
                page = tw.widget(i)
                if page is None:
                    continue
                scroll = _pref_wrap_page_scroll(page)
                if scroll is None and isinstance(page, QScrollArea):
                    scroll = page
                content = _pref_page_content(page)
                if content is None:
                    content = page
                _pref_stack_hbox_groups(content)
                _pref_stack_scheduler_rows(content)
                _pref_stack_responsive_fields(content)
                _pref_tune_responsive(content)
                for le in content.findChildren(QLineEdit):
                    try:
                        _pref_add_field_buttons(le, content)
                    except Exception:
                        pass
                for gb in content.findChildren(QGroupBox):
                    try:
                        gl = gb.layout()
                        if gl is not None:
                            m = gl.contentsMargins()
                            if m.left() > 4 or m.right() > 4:
                                gl.setContentsMargins(4, m.top(), 4, m.bottom())
                            if gb.objectName() == "preferences_answer_keys":
                                try:
                                    from aqt.qt import QFormLayout
                                    if isinstance(gl, QFormLayout):
                                        gl.setFieldGrowthPolicy(
                                            QFormLayout.FieldGrowthPolicy.FieldsExpand
                                        )
                                except Exception:
                                    pass
                    except Exception:
                        pass
                try:
                    content.updateGeometry()
                    if content.layout() is not None:
                        content.layout().invalidate()
                except Exception:
                    pass
                if scroll is not None:
                    _pref_lock_horizontal(scroll)
                    try:
                        _grab_scroll_gesture(scroll)
                    except Exception:
                        pass
            except Exception:
                pass
        for sc in w.findChildren(QScrollArea):
            try:
                if sc.objectName() == "kiokuTabStrip":
                    continue
                _pref_lock_horizontal(sc)
            except Exception:
                pass
        _pref_fix_wrapped_labels(w)
        try:
            if tw is not None and not getattr(tw, "_ml_pref_tab_hooked", False):
                tw._ml_pref_tab_hooked = True
                def _pref_tab_changed(_idx, ww=w):
                    for _td in (0, 60, 140, 280, 500):
                        QTimer.singleShot(
                            _td, lambda w2=ww: (_pref_wrap_all_fields(w2), _pref_fix_wrapped_labels(w2))
                        )
                tw.currentChanged.connect(_pref_tab_changed)
        except Exception:
            pass
    except Exception:
        pass


def _style_preferences_window(w):
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        if w is mw:
            return
        w._ml_window_kind = "preferences"
        try:
            w.setMinimumWidth(0)
            w.setMinimumHeight(0)
        except Exception:
            pass
        _patch_kioku_for_preferences()
        _pref_remove_border(w)
        compact = False
        try:
            rect = _pref_target_rect(w)
            compact = bool(rect is not None and rect.width() < 380)
        except Exception:
            compact = False
        qss = _preferences_qss(_qt_palette(effective_dark()), compact=compact)
        if getattr(w, "_ml_pref_qss", None) != qss:
            w._ml_pref_qss = qss
            w.setStyleSheet(qss)
        _fix_preferences_layout(w)
        _pref_style_footer(w)
        try:
            _pref_watch_keyboard()
            _ensure_ios_keyboard_scroll_guard()
        except Exception:
            pass
        try:
            if getattr(w, "_ml_pref_layout_guard", None) is None:
                w._ml_pref_layout_guard = _PrefLayoutGuard(w)
                w.installEventFilter(w._ml_pref_layout_guard)
            _guard = getattr(w, "_ml_pref_layout_guard", None)
            if _guard is not None:
                for _sc in w.findChildren(QScrollArea):
                    try:
                        if _sc.objectName() == "kiokuTabStrip":
                            continue
                        _sc.viewport().installEventFilter(_guard)
                    except Exception:
                        pass
        except Exception:
            pass
        kw = _kioku_windows_mod()
        if kw is not None and getattr(kw, "_manager", None) is not None:
            try:
                if getattr(w, "_ml_pref_guard", None) is None:
                    w._ml_pref_guard = _PrefKeyboardGuard(w)
                    w.installEventFilter(w._ml_pref_guard)
            except Exception:
                pass
            try:
                own = getattr(kw, "OWN_MARGINS", "kiokuMargins")
                if w.property(own) is None:
                    mgr = getattr(kw, "_manager", None)
                    if mgr is not None and w.isVisible():
                        mgr._adopt(w)
            except Exception:
                pass
            QTimer.singleShot(0, lambda w=w: _pref_restore_geometry(w))
            QTimer.singleShot(120, lambda w=w: _pref_restore_geometry(w))
        QTimer.singleShot(0, lambda w=w: _fix_preferences_layout(w))
        QTimer.singleShot(120, lambda w=w: _fix_preferences_layout(w))
        QTimer.singleShot(260, lambda w=w: _pref_fix_wrapped_labels(w))
        for _cd in (0, 180, 400):
            QTimer.singleShot(_cd, lambda w=w: _pref_clamp_to_screen(w))
        for _cd in (0, 120, 300):
            QTimer.singleShot(_cd, lambda w=w: _pref_style_footer(w))
    except Exception:
        pass


def _addons_qss(c):
    return _titlebar_qss(c) + f"""
QDialog {{ background: {c['bg']} !important; color: {c['text']} !important; }}
QLabel {{ color: {c['muted']}; font-size: 12px; background: transparent; }}
QListWidget {{
  background: {c['card']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 14px;
  padding: 4px; outline: 0; font-size: 14px;
}}
QListWidget::item {{ padding: 10px 8px; margin: 1px 0; border-bottom: 0.5px solid {c['sep']}; }}
QListWidget::item:selected {{ background: rgba(10, 132, 255, .28); color: {c['text']}; }}
QPushButton {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 12px;
  padding: 8px 10px; min-height: 38px; font-size: 14px; font-weight: 600;
}}
QPushButton:pressed {{ background: {c['blue']}; color: #ffffff; }}
QPushButton:disabled {{ color: {c['muted']}; }}
QPushButton#getAddons {{ background: {c['blue']}; color: #ffffff; }}
QPushButton#delete_2 {{ color: {c['muted']}; }}
QScrollBar:vertical {{ width: 4px; background: transparent; }}
QScrollBar::handle:vertical {{ background: {c['sep']}; border-radius: 2px; min-height: 24px; }}
QScrollBar:horizontal {{ height: 0px; background: transparent; }}
"""


def _style_addons_window(w):
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
        if w is mw:
            return
        w._ml_window_kind = "addons"
        try:
            w.setMinimumWidth(0)
            w.setMinimumHeight(0)
        except Exception:
            pass
        qss = _addons_qss(_qt_palette(effective_dark()))
        changed = getattr(w, "_ml_addons_qss", None) != qss
        if changed:
            w._ml_addons_qss = qss
            w.setStyleSheet(qss)
        form = getattr(w, "form", None)
        lst = getattr(form, "addonList", None) if form is not None else None
        if lst is not None and not getattr(lst, "_ml_addons_init", False):
            lst._ml_addons_init = True
            try:
                lst.setWordWrap(True)
                lst.setTextElideMode(Qt.TextElideMode.ElideNone)
                lst.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
                lst.setVerticalScrollMode(lst.verticalScrollMode().__class__.ScrollPerPixel)
                lst.setUniformItemSizes(False)
                lst.setResizeMode(lst.ResizeMode.Adjust)
                lst.setMinimumWidth(0)
                try:
                    lst.setSelectionMode(lst.SelectionMode.SingleSelection)
                except Exception:
                    pass
                _install_drag_scroll(lst)
                try:
                    lst.doItemsLayout()
                    lst.scheduleDelayedItemsLayout()
                except Exception:
                    pass
            except Exception:
                pass
    except Exception:
        pass


def _ml_deck_render_content(deck_browser, content):
    try:
        if not is_mobile_device() or not _style_active():
            return
        rd = getattr(deck_browser, "_render_data", None)
        if rd is None:
            return
        tree = getattr(rd, "tree", None)
        if tree is None:
            return
        import copy as _copy
        meta = {}
        collapsed_ids = []
        def walk(node, depth, anc_collapsed):
            try:
                did = int(node.deck_id)
            except Exception:
                return
            col = bool(getattr(node, "collapsed", False))
            if col:
                collapsed_ids.append(did)
            meta[did] = (depth, col, bool(anc_collapsed))
            for ch in getattr(node, "children", []) or []:
                walk(ch, depth + 1, bool(anc_collapsed) or col)
        try:
            for ch in getattr(tree, "children", []) or []:
                walk(ch, 0, False)
        except Exception:
            return
        if not meta:
            return
        exp = _copy.deepcopy(tree)
        def expand_all(node):
            try:
                node.collapsed = False
            except Exception:
                pass
            for ch in getattr(node, "children", []) or []:
                expand_all(ch)
        expand_all(exp)
        try:
            html = deck_browser._renderDeckTree(exp)
        except Exception:
            return
        def _repl(m):
            try:
                did = int(m.group(1))
                info = meta.get(did)
                if not info:
                    return m.group(0)
                depth, col, hid = info
                return (
                    m.group(0)[:-1]
                    + f" data-ml-depth='{depth}' data-ml-collapsed='{1 if col else 0}' data-ml-hidden='{1 if hid else 0}'>"
                )
            except Exception:
                return m.group(0)
        html = re.sub(r"<tr\b[^>]*\bid=['\"](\d+)['\"][^>]*>", _repl, html)
        content.tree = html
        try:
            content.stats = (content.stats or "") + (
                '<div id="ml-collapsed-state" data-ids="'
                + ",".join(str(x) for x in collapsed_ids)
                + '" style="display:none"></div>'
            )
        except Exception:
            pass
    except Exception:
        log_error("deck render content")


def on_main_window_ready():
    add_menu()
    style_menubar()
    try:
        if is_mobile_device() and not getattr(mw, "_ml_load_hooked", False):
            mw._ml_load_hooked = True
            mw.web.loadFinished.connect(_on_main_web_loaded)
    except Exception:
        pass
    try:
        _apply_global_qt_theme(force=True)
    except Exception:
        pass
    try:
        if is_mobile_device() and not getattr(mw, "_ml_early_filter", None):
            from aqt.qt import QObject, QEvent
            class _MLEarlyFilter(QObject):
                def eventFilter(self, obj, ev):
                    try:
                        et = ev.type()
                        if not isinstance(obj, QWidget) or not obj.isWindow():
                            return False
                        if et in (QEvent.Type.Hide, QEvent.Type.Close, QEvent.Type.Destroy):
                            if obj is not mw:
                                QTimer.singleShot(0, _sync_web_bg_pause)
                                QTimer.singleShot(120, _sync_web_bg_pause)
                                QTimer.singleShot(320, _sync_web_bg_pause)
                            return False
                        if et != QEvent.Type.Show:
                            return False
                        if not _use_ios_ui() and type(obj).__name__ != "DeckOptionsDialog":
                            return False
                        if isinstance(obj, QDialog):
                            QTimer.singleShot(0, _sync_web_bg_pause)
                            QTimer.singleShot(120, _sync_web_bg_pause)
                        if True:
                            _hide_splitters_in(obj)
                            cls = type(obj).__name__
                            if cls == "StudyDeck":
                                _style_studydeck_window(obj)
                                QTimer.singleShot(0, lambda w=obj: _style_studydeck_window(w))
                                QTimer.singleShot(60, lambda w=obj: _style_studydeck_window(w))
                                QTimer.singleShot(0, lambda w=obj: _popup_fade_in(w, 110))
                            elif cls == "NewDeckStats":
                                _style_stats_dialog(obj)
                                QTimer.singleShot(0, lambda w=obj: _popup_fade_in(w, 110))
                            elif cls == "Preferences":
                                _style_preferences_window(obj)
                                QTimer.singleShot(0, lambda w=obj: _style_preferences_window(w))
                                QTimer.singleShot(80, lambda w=obj: _style_preferences_window(w))
                                QTimer.singleShot(0, lambda w=obj: _popup_fade_in(w, 110))
                            elif cls == "AddonsDialog":
                                _style_addons_window(obj)
                                QTimer.singleShot(0, lambda w=obj: _style_addons_window(w))
                                QTimer.singleShot(100, lambda w=obj: _style_addons_window(w))
                                QTimer.singleShot(0, lambda w=obj: _popup_fade_in(w, 110))
                            elif cls == "SettingsDialog":
                                _schedule_clamp_mobile(obj)
                                QTimer.singleShot(0, lambda w=obj: _popup_fade_in(w, 110))
                            elif cls == "DeckOptionsDialog":
                                _style_deck_options_dialog(obj)
                                QTimer.singleShot(0, lambda w=obj: _style_deck_options_dialog(w))
                            elif cls == "AddCards":
                                _style_generic_window(obj)
                                _elide_addcards_deck_buttons()
                                _schedule_clamp_mobile(obj)
                                for _ad in (0, 120, 350):
                                    QTimer.singleShot(_ad, _elide_addcards_deck_buttons)
                            else:
                                _style_generic_window(obj)
                                if isinstance(obj, QDialog):
                                    QTimer.singleShot(0, lambda w=obj: _popup_fade_in(w, 100))
                    except Exception:
                        pass
                    return False
            flt = _MLEarlyFilter(mw)
            QApplication.instance().installEventFilter(flt)
            mw._ml_early_filter = flt
    except Exception:
        pass
    try:
        if is_mobile_device() and _philia_platform() != "android":
            start_philia_server()
    except Exception:
        pass
    try:
        # simpan config yang sudah dibersihkan/dipaksa agar menimpa config lama di meta
        save_conf(get_conf())
    except Exception:
        pass
    try:
        if is_mobile_device():
            _relax_mobile_main_widths()
            _mobile_ui_tick()
            for _bgd in (0, 220, 700, 1500):
                QTimer.singleShot(_bgd, _apply_web_page_backgrounds)
            _ensure_topbar_overlay()
            _update_topbar_for_state()
            _hide_all_splitters()
            try:
                _pref_watch_keyboard()
                _ensure_ios_keyboard_scroll_guard()
                for _bd in (0, 600, 1600):
                    QTimer.singleShot(_bd, _ios_disable_webview_bounce)
            except Exception:
                pass
            try:
                _ensure_wallpaper_slideshow()
            except Exception:
                pass
            t = QTimer(mw)
            t.setInterval(900)
            t.timeout.connect(_mobile_ui_tick)
            t.start()
            mw._mobilelook_splitter_timer = t
        if is_mobile_device() and get_conf().get("discord_presence", True):
            _presence_start()
    except Exception:
        pass
    try:
        QTimer.singleShot(2500, lambda: check_for_updates(manual=False))
    except Exception:
        pass
    try:
        QTimer.singleShot(1500, lambda: set_ankiconnect_enabled(True, save=False) if get_conf().get("ankiconnect", False) else None)
    except Exception:
        pass


gui_hooks.webview_will_set_content.append(on_webview_will_set_content)
gui_hooks.main_window_did_init.append(on_main_window_ready)
gui_hooks.card_layout_will_show.append(on_card_layout_will_show)
gui_hooks.webview_did_receive_js_message.append(on_js_message)
gui_hooks.webview_did_inject_style_into_page.append(on_webview_did_inject_style_into_page)
gui_hooks.stats_dialog_will_show.append(on_stats_dialog_will_show)
try:
    gui_hooks.deck_browser_will_render_content.append(_ml_deck_render_content)
except Exception:
    pass
gui_hooks.browser_will_show.append(on_browser_will_show)
gui_hooks.browser_did_change_row.append(on_browser_did_change_row)
try:
    gui_hooks.state_will_change.append(on_state_will_change)
except Exception:
    pass
try:
    gui_hooks.state_did_change.append(on_state_did_change)
except Exception:
    pass
try:
    gui_hooks.state_did_change.append(_presence_on_state)
except Exception:
    pass
try:
    gui_hooks.reviewer_did_show_answer.append(_presence_on_reviewer)
except Exception:
    pass
try:
    gui_hooks.reviewer_did_show_question.append(_presence_on_reviewer)
except Exception:
    pass
try:
    gui_hooks.browser_will_show.append(_presence_on_browser)
except Exception:
    pass
try:
    gui_hooks.browser_menus_did_init.append(_presence_on_browser)
except Exception:
    pass
try:
    gui_hooks.editor_did_init_shortcuts.append(_presence_on_editor)
except Exception:
    pass
