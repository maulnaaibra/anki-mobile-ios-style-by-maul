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

DEFAULTS = {"enabled": True, "mobile_only": True, "wallpaper": "", "wallpaper_enabled": True, "dim": 35, "blur": 0, "opacity": 100, "ankiconnect": False, "discord_presence": True, "deck_order": {}, "webBindPort": 8765, "theme_mode": "system", "ui_style": "ios"}
_PICKER_REF = {}

# Auto-update: add-on ambil kode terbaru dari GitHub / PC lewat Tailscale
ADDON_VERSION = 123
DISPLAY_VERSION = "1.0.55"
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
    cache_name = f"wallpaper_blur3_{blur}.jpg"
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
            try:
                for f in os.listdir(WEB_DIR):
                    if f.startswith("wallpaper_blur") and f != cache_name:
                        try:
                            os.remove(os.path.join(WEB_DIR, f))
                        except Exception:
                            pass
            except Exception:
                pass
            return cache_name
    except Exception:
        pass
    return ""


def wallpaper_url(conf):
    if not conf.get("wallpaper_enabled", True):
        return ""
    name = conf.get("wallpaper") or ""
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
  background: var(--ios-card) !important;
  border: 1px solid var(--ios-sep) !important;
  box-shadow: 0 18px 50px rgba(0, 0, 0, .5) !important;
  overflow: hidden !important;
  box-sizing: border-box !important;
  animation: mlDeckIn .18s ease-out both !important;
}
#ml-sheet .ml-sheet-title {
  padding: 14px 16px 8px !important;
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
  padding: 15px 16px !important;
  margin: 0 !important;
  border: none !important;
  border-top: 0.5px solid var(--ios-sep) !important;
  background: transparent !important;
  color: var(--ios-blue) !important;
  font-family: var(--ios-font) !important;
  font-size: 18px !important;
  font-weight: 500 !important;
  text-align: center !important;
  cursor: pointer !important;
  box-sizing: border-box !important;
}
#ml-sheet .ml-sheet-btn:active { background: rgba(120, 120, 128, .18) !important; }
#ml-sheet .ml-sheet-btn.ml-danger { color: var(--ios-red) !important; }
#ml-sheet .ml-sheet-cancel {
  margin-top: 8px !important;
  border-radius: 14px !important;
  border: none !important;
  border-top: 1px solid var(--ios-sep) !important;
  background: var(--ios-card) !important;
  font-weight: 700 !important;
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
  width: 24px !important;
  height: 24px !important;
  min-width: 24px !important;
  max-width: 24px !important;
  min-height: 24px !important;
  max-height: 24px !important;
  border-radius: 50% !important;
  object-fit: cover !important;
  flex: 0 0 auto !important;
  border: 1.5px solid rgba(255, 255, 255, .32) !important;
  background: #2f80f7 !important;
  box-shadow: none !important;
  box-sizing: border-box !important;
}
html:not(.ml-dark) #ml-floating-bar img.ml-float-philia-logo { border-color: rgba(0, 0, 0, .14) !important; }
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
  top: 0 !important;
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
  box-shadow: 0 4px 14px rgba(0, 0, 0, .22) !important;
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
@media (max-width: 600px) {
  html body { padding: 8px 10px 12px !important; }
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
#middle td.ml-hide-ease { display: none !important; }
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
#ml-overview-nav {
  position: sticky !important;
  top: 4px !important;
  z-index: 9997 !important;
}
#ml-review-topbar-wrap { animation: mlPageIn .16s ease-out both; }
#ml-review-topbar { position: static !important; }
@keyframes mlPageIn {
  from { opacity: 0; }
  to { opacity: 1; }
}
body > center { animation: mlPageIn .16s ease-out both; }
#ml-review-topbar { animation: mlPageIn .16s ease-out both; }
@media (prefers-reduced-motion: reduce) {
  body > center, #ml-review-topbar { animation: none !important; }
}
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
  background: var(--ios-card) !important;
  border: 1px solid var(--ios-sep) !important;
  box-shadow: 0 18px 50px rgba(0, 0, 0, .5) !important;
  overflow: hidden !important;
  box-sizing: border-box !important;
  animation: mlDeckIn .18s ease-out both !important;
}
#ml-sheet .ml-sheet-title {
  padding: 14px 16px 8px !important;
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
  padding: 15px 16px !important;
  margin: 0 !important;
  border: none !important;
  border-top: 0.5px solid var(--ios-sep) !important;
  background: transparent !important;
  color: var(--ios-blue) !important;
  font-family: var(--ios-font) !important;
  font-size: 18px !important;
  font-weight: 500 !important;
  text-align: center !important;
  cursor: pointer !important;
  box-sizing: border-box !important;
}
#ml-sheet .ml-sheet-btn:active { background: rgba(120, 120, 128, .18) !important; }
#ml-sheet .ml-sheet-btn.ml-danger { color: var(--ios-red) !important; }
#ml-sheet .ml-sheet-cancel {
  margin-top: 8px !important;
  border-radius: 14px !important;
  border: none !important;
  border-top: 1px solid var(--ios-sep) !important;
  background: var(--ios-card) !important;
  font-weight: 700 !important;
}

"""

# ---------- Deck overview ----------
OVERVIEW_CSS = """
html { background-color: var(--ios-bg) !important; }
html body {
  margin: 0 !important;
  padding: 14px 16px calc(104px + var(--ml-safe-bottom, var(--kioku-safe-bottom, env(safe-area-inset-bottom, 0px)))) 16px !important;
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
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 1px;
  flex: 0 0 auto;
  min-width: 0;
  padding-left: 0;
  text-align: center;
}
.ml-menu-brand {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-family: var(--ios-font) !important;
  font-size: 11px !important;
  font-weight: 800 !important;
  color: var(--ios-muted) !important;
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
  width: 16px;
  height: 16px;
  min-width: 16px;
  max-width: 16px;
  min-height: 16px;
  max-height: 16px;
  border-radius: 4px;
  object-fit: cover;
  flex: 0 0 auto;
}
.ml-discord-link {
  appearance: none !important;
  -webkit-appearance: none !important;
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin: 0 !important;
  padding: 0 !important;
  border: none !important;
  background: transparent !important;
  color: var(--ios-muted) !important;
  font-family: var(--ios-font) !important;
  font-size: 8.5px !important;
  font-weight: 600 !important;
  line-height: 1.1;
  white-space: nowrap !important;
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
}
.ml-discord-link svg {
  width: 11px;
  height: 11px;
  display: block;
  flex: 0 0 auto;
}
.ml-discord-link:active { opacity: .6 !important; }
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
  grid-template-columns: 1fr auto 1fr !important;
  align-items: center !important;
  gap: 8px !important;
  padding: 2px 14px 6px !important;
  min-height: 48px !important;
  box-sizing: border-box !important;
}
.toolbar .ml-toolbar-left, .toolbar .ml-toolbar-right {
  display: flex !important;
  align-items: center !important;
  gap: 10px !important;
  min-width: 0;
}
.toolbar .ml-toolbar-left { justify-content: flex-start !important; }
.toolbar .ml-toolbar-right { justify-content: flex-end !important; }
.toolbar .hitem.ml-nav-btn {
  width: 40px !important;
  height: 40px !important;
  min-width: 40px !important;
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
  width: 20px !important;
  height: 20px !important;
  display: block !important;
  pointer-events: none;
}
.toolbar .hitem.ml-nav-btn #sync-spinner { display: none !important; }
.toolbar .hitem.ml-nav-title {
  grid-column: 2;
  justify-self: center;
  font-family: var(--ios-font) !important;
  font-size: 18px !important;
  font-weight: 700 !important;
  color: var(--ios-text) !important;
  padding: 6px 12px !important;
  margin: 0 !important;
  background: transparent !important;
  text-decoration: none !important;
  white-space: nowrap !important;
  letter-spacing: -.2px;
}
/* menu bar + switch bar tampil rapi di atas navbar */
.ml-menu-bar { padding: 4px 10px 0 8px !important; }
.ml-ac-bar { padding: 1px 10px 2px 8px !important; }
html.ml-topbar-collapsed #ml-menu-bar,
html.ml-topbar-collapsed .ml-ac-bar { display: none !important; }
html.ml-topbar-collapsed .toolbar { padding-top: 4px !important; }
.toolbar .hitem.ml-nav-btn.ml-topbar-toggle {
  width: 34px !important;
  height: 34px !important;
  min-width: 34px !important;
  opacity: .9;
}
.toolbar .hitem.ml-nav-btn.ml-topbar-toggle svg { width: 18px !important; height: 18px !important; }
@media (max-width: 380px) {
  .ml-discord-link { font-size: 7.5px !important; }
  .ml-discord-link svg { width: 10px; height: 10px; }
  .toolbar { padding: 2px 10px 6px !important; }
  .toolbar .hitem.ml-nav-btn { width: 36px !important; height: 36px !important; min-width: 36px !important; }
  .toolbar .ml-toolbar-left, .toolbar .ml-toolbar-right { gap: 7px !important; }
  .toolbar .hitem.ml-nav-title { font-size: 17px !important; }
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
  width: 24px !important;
  height: 24px !important;
  min-width: 24px !important;
  max-width: 24px !important;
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
  background: var(--ios-card) !important;
  border: 1px solid var(--ios-sep) !important;
  box-shadow: 0 18px 50px rgba(0, 0, 0, .5) !important;
  overflow: hidden !important;
  box-sizing: border-box !important;
  animation: mlDeckIn .18s ease-out both !important;
}
#ml-sheet .ml-sheet-title {
  padding: 14px 16px 8px !important;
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
  padding: 15px 16px !important;
  margin: 0 !important;
  border: none !important;
  border-top: 0.5px solid var(--ios-sep) !important;
  background: transparent !important;
  color: var(--ios-blue) !important;
  font-family: var(--ios-font) !important;
  font-size: 18px !important;
  font-weight: 500 !important;
  text-align: center !important;
  cursor: pointer !important;
  box-sizing: border-box !important;
}
#ml-sheet .ml-sheet-btn:active { background: rgba(120, 120, 128, .18) !important; }
#ml-sheet .ml-sheet-btn.ml-danger { color: var(--ios-red) !important; }
#ml-sheet .ml-sheet-cancel {
  margin-top: 8px !important;
  border-radius: 14px !important;
  border: none !important;
  border-top: 1px solid var(--ios-sep) !important;
  background: var(--ios-card) !important;
  font-weight: 700 !important;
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
tr.deck { position: relative !important; }
tr.deck.ml-touch::before, tr.deck:active::before {
  content: "" !important;
  position: absolute !important;
  left: 0 !important;
  top: 0 !important;
  bottom: 0 !important;
  width: 4px !important;
  background: var(--ios-blue) !important;
  border-radius: 12px 0 0 12px !important;
  pointer-events: none !important;
  z-index: 2 !important;
}
tr.deck.ml-subdeck.ml-touch::before, tr.deck.ml-subdeck:active::before {
  border-radius: 10px 0 0 10px !important;
}
tr.deck.ml-touch a.collapse, tr.deck:active a.collapse {
  color: var(--ios-blue) !important;
}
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
    wu = wallpaper_url(conf)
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
  order: 0 !important;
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
          var ref = null;
          var kids = rb.children;
          for (var i = 0; i < kids.length; i++) {
            var c = kids[i];
            if (c.id === 'statisticsSearchText' || c.classList.contains('ml-deck-row')) continue;
            if (c.tagName === 'DIV' && !c.classList.contains('spin')) {
              ref = c.nextSibling;
              break;
            }
          }
          if (ref) rb.insertBefore(row, ref); else rb.insertBefore(row, rb.firstChild);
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
                if "/deck-options/" in path or (ios and (path.rstrip("/").endswith("/graphs") or path.rstrip("/").endswith("/editor") or "legacyPageData" in path)):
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
    except Exception:
        log_error("stats dialog style")


def on_stats_dialog_will_show(dialog):
    try:
        if not is_mobile_device() or not _use_ios_ui():
            return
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
            try:
                self.vp.setAttribute(Qt.WidgetAttribute.WA_AcceptTouchEvents, True)
            except Exception:
                pass
            self.vp.installEventFilter(self)

        def _begin(self, pos):
            self.pressed = True
            self.dragging = False
            self.last_pos = QPoint(pos)
            self.sy = int(pos.y())
            try:
                sb = self.view.verticalScrollBar()
                self.start_val = sb.value() if sb is not None else 0
            except Exception:
                self.start_val = 0

        def _move(self, pos):
            self.last_pos = QPoint(pos)
            if not self.pressed:
                return False
            dy = self.sy - int(pos.y())
            if not self.dragging and abs(dy) >= 6:
                self.dragging = True
            if self.dragging:
                try:
                    sb = self.view.verticalScrollBar()
                    if sb is not None:
                        sb.setValue(int(self.start_val + dy))
                except Exception:
                    pass
            return True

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
                    it = self.view.itemAt(pos)
                    if it is not None:
                        self.view.setCurrentItem(it)
                        it.setSelected(True)
            except Exception:
                pass

        def _end(self, pos):
            was_drag = self.dragging
            self.pressed = False
            self.dragging = False
            if was_drag:
                return True
            self._tap(self.last_pos if pos is None else pos)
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
                        self._end(self.last_pos)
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
        if bv is not None and bv.isVisible() and not getattr(bv, "hidden", False):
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


def _open_add_sheet():
    try:
        web = getattr(mw, "web", None)
        if web is None:
            web = getattr(getattr(mw, "deckBrowser", None), "web", None)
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
        grid.setHorizontalSpacing(6)
        grid.setVerticalSpacing(6)
        try:
            grid.setContentsMargins(10, 10, 10, 10)
        except Exception:
            pass
        if search is not None:
            grid.addWidget(search, 1, 0, 1, 5)
        if btn is not None:
            try:
                btn.setFixedWidth(76)
            except Exception:
                pass
            grid.addWidget(btn, 1, 5, 1, 1)
        if label_limit is not None:
            grid.addWidget(label_limit, 2, 0, 1, 1)
        if spin is not None:
            try:
                spin.setFixedWidth(62)
            except Exception:
                pass
            grid.addWidget(spin, 2, 1, 1, 1)
        if label_order is not None:
            grid.addWidget(label_order, 2, 2, 1, 1)
        if combo is not None:
            try:
                from aqt.qt import QSizePolicy
                combo.setMinimumWidth(72)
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
        cl = QVBoxLayout(content)
        cl.setContentsMargins(10, 4, 10, 6)
        cl.setSpacing(8)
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
            QScroller.grabGesture(scroll.viewport(), QScroller.ScrollerGestureType.TouchGesture)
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
            QScroller.grabGesture(popup.viewport(), QScroller.ScrollerGestureType.TouchGesture)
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
            if sw and sw <= 600:
                dlg.setMinimumWidth(0)
                dlg.setMinimumHeight(0)
                dlg.setMaximumWidth(sw)
                try:
                    dlg.resize(sw, min(620, max(380, sh - 140)))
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
                elif action == "delete":
                    fn = getattr(db, "_delete", None)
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
                    f"window.__ML_IS_TOPBAR = true;</script>\n"
                )
                _discord_svg = (
                    '<svg viewBox="0 0 127.14 96.36" aria-hidden="true" focusable="false">'
                    '<path fill="#5865F2" d="M107.7 8.07A105.15 105.15 0 0 0 81.47 0a72.06 72.06 0 0 0-3.36 6.83 97.68 97.68 0 0 0-29.11 0A72.37 72.37 0 0 0 45.64 0a105.89 105.89 0 0 0-26.25 8.09C2.79 32.65-1.71 56.6.54 80.21a105.73 105.73 0 0 0 32.17 16.15 77.7 77.7 0 0 0 6.89-11.11 68.42 68.42 0 0 1-10.85-5.18c.91-.66 1.8-1.34 2.66-2a75.57 75.57 0 0 0 64.32 0c.87.71 1.76 1.39 2.66 2a68.68 68.68 0 0 1-10.87 5.19 77 77 0 0 0 6.89 11.1 105.25 105.25 0 0 0 32.19-16.14c2.64-27.38-4.51-51.11-18.9-72.15ZM42.45 65.69C36.18 65.69 31 60 31 53s5-12.74 11.43-12.74S54 46 53.89 53s-5.05 12.69-11.44 12.69Zm42.24 0C78.41 65.69 73.25 60 73.25 53s5-12.74 11.44-12.74S96.23 46 96.12 53s-5.04 12.69-11.43 12.69Z"/>'
                    '</svg>'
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
                    '<span class="ml-menu-brand"><img class="ml-anki-logo" alt="Philia" src="data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA1MTIgNTEyIiByb2xlPSJpbWciIGFyaWEtbGFiZWw9IlBoaWxpYSBUcmFja2VyIj4KICA8ZGVmcz4KICAgIDxsaW5lYXJHcmFkaWVudCBpZD0icGhpbGlhU2t5IiB4MT0iMCIgeTE9IjAiIHgyPSIxIiB5Mj0iMC4zNSI+CiAgICAgIDxzdG9wIG9mZnNldD0iMCIgc3RvcC1jb2xvcj0iIzJmODBmNyIvPgogICAgICA8c3RvcCBvZmZzZXQ9IjAuNTUiIHN0b3AtY29sb3I9IiM0ZmM5ZjQiLz4KICAgICAgPHN0b3Agb2Zmc2V0PSIxIiBzdG9wLWNvbG9yPSIjN2ZmMGY1Ii8+CiAgICA8L2xpbmVhckdyYWRpZW50PgogICAgPGZpbHRlciBpZD0icGhpbGlhR2xvdyIgeD0iLTQwJSIgeT0iLTQwJSIgd2lkdGg9IjE4MCUiIGhlaWdodD0iMTgwJSI+CiAgICAgIDxmZUdhdXNzaWFuQmx1ciBzdGREZXZpYXRpb249IjMuMiIgcmVzdWx0PSJiIi8+CiAgICAgIDxmZU1lcmdlPgogICAgICAgIDxmZU1lcmdlTm9kZSBpbj0iYiIvPgogICAgICAgIDxmZU1lcmdlTm9kZSBpbj0iU291cmNlR3JhcGhpYyIvPgogICAgICA8L2ZlTWVyZ2U+CiAgICA8L2ZpbHRlcj4KICAgIDxjbGlwUGF0aCBpZD0icGhpbGlhQ2xpcCI+CiAgICAgIDxyZWN0IHdpZHRoPSI1MTIiIGhlaWdodD0iNTEyIiByeD0iNTYiLz4KICAgIDwvY2xpcFBhdGg+CiAgPC9kZWZzPgoKICA8ZyBjbGlwLXBhdGg9InVybCgjcGhpbGlhQ2xpcCkiPgogICAgPHJlY3Qgd2lkdGg9IjUxMiIgaGVpZ2h0PSI1MTIiIGZpbGw9InVybCgjcGhpbGlhU2t5KSIvPgoKICAgIDwhLS0gZ2Vsb21iYW5nIGtpcmkgYXRhcyAtLT4KICAgIDxnIGZpbGw9Im5vbmUiIHN0cm9rZT0iI2ZmZmZmZiIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBvcGFjaXR5PSIwLjg1Ij4KICAgICAgPHBhdGggZD0iTS0zMCAxNTAgQyA2MCAxMzAsIDEyMCA4MCwgMTY1IDIwIiBzdHJva2Utd2lkdGg9IjIuNiIvPgogICAgICA8cGF0aCBkPSJNLTMwIDEyMCBDIDcwIDEwMCwgMTQwIDU1LCAxOTUgLTEwIiBzdHJva2Utd2lkdGg9IjIuNiIvPgogICAgICA8cGF0aCBkPSJNLTMwIDkyIEMgODAgNzIsIDE2MCAyOCwgMjI4IC0zMCIgc3Ryb2tlLXdpZHRoPSIyLjYiLz4KICAgICAgPHBhdGggZD0iTS0zMCAyMDUgQyA5MCAxODUsIDE2NSAxMzAsIDIxNSA2MCIgc3Ryb2tlLXdpZHRoPSIyLjYiIG9wYWNpdHk9IjAuNyIvPgogICAgPC9nPgoKICAgIDwhLS0gZ2Vsb21iYW5nIGthbmFuIGJhd2FoIC0tPgogICAgPGcgZmlsbD0ibm9uZSIgc3Ryb2tlPSIjZmZmZmZmIiBzdHJva2UtbGluZWNhcD0icm91bmQiIG9wYWNpdHk9IjAuODUiPgogICAgICA8cGF0aCBkPSJNNTQyIDMzMCBDIDQ3MCAzNjAsIDQxMCA0MjAsIDM2MCA1MTIiIHN0cm9rZS13aWR0aD0iMi42Ii8+CiAgICAgIDxwYXRoIGQ9Ik01NDIgMzcwIEMgNDYwIDQwMCwgMzkwIDQ2NSwgMzQwIDU0MiIgc3Ryb2tlLXdpZHRoPSIyLjYiLz4KICAgICAgPHBhdGggZD0iTTU0MiA0MTIgQyA0NTAgNDQyLCAzNzIgNTA1LCAzMTggNTQyIiBzdHJva2Utd2lkdGg9IjIuNiIvPgogICAgICA8cGF0aCBkPSJNNTQyIDQ1NSBDIDQ0MCA0ODIsIDM2MCA1MzAsIDMwMCA1NDIiIHN0cm9rZS13aWR0aD0iMi42IiBvcGFjaXR5PSIwLjciLz4KICAgIDwvZz4KCiAgICA8IS0tIGthcmFrdGVyIHV0YW1hIC0tPgogICAgPGcgZmlsbD0iI2ZmZmZmZiIgZm9udC1mYW1pbHk9IidZdSBNaW5jaG8nLCAnTVMgTWluY2hvJywgJ0hpcmFnaW5vIE1pbmNobyBQcm9OJywgR2VvcmdpYSwgc2VyaWYiIHRleHQtYW5jaG9yPSJtaWRkbGUiIGZpbHRlcj0idXJsKCNwaGlsaWFHbG93KSI+CiAgICAgIDx0ZXh0IHg9IjI1OCIgeT0iMjcyIiBmb250LXNpemU9IjE5NiI+5oSbPC90ZXh0PgogICAgICA8dGV4dCB4PSIyNTgiIHk9IjQzMCIgZm9udC1zaXplPSIxODIiPuWVjzwvdGV4dD4KICAgIDwvZz4KCiAgICA8IS0tIHNwYXJrbGUgLS0+CiAgICA8ZyBmaWxsPSIjZmZmZmZmIiBmaWx0ZXI9InVybCgjcGhpbGlhR2xvdykiPgogICAgICA8cGF0aCBkPSJNMzkyIDE2OCBDMzk0IDE5MCAzOTkgMTk1IDQyMSAxOTcgQzM5OSAxOTkgMzk0IDIwNCAzOTIgMjI2IEMzOTAgMjA0IDM4NSAxOTkgMzYzIDE5NyBDMzg1IDE5NSAzOTAgMTkwIDM5MiAxNjggWiIvPgogICAgICA8cGF0aCBkPSJNMzM4IDIzOCBDMzM5LjUgMjUyIDM0Mi41IDI1NSAzNTYgMjU2LjUgQzM0Mi41IDI1OCAzMzkuNSAyNjEgMzM4IDI3NSBDMzM2LjUgMjYxIDMzMy41IDI1OCAzMjAgMjU2LjUgQzMzMy41IDI1NSAzMzYuNSAyNTIgMzM4IDIzOCBaIiBvcGFjaXR5PSIwLjk1Ii8+CiAgICAgIDxwYXRoIGQ9Ik0xNDAgMjgyIEMxNDIgMzAyIDE0Ni41IDMwNi41IDE2NiAzMDguNSBDMTQ2LjUgMzEwLjUgMTQyIDMxNSAxNDAgMzM1IEMxMzggMzE1IDEzMy41IDMxMC41IDExNCAzMDguNSBDMTMzLjUgMzA2LjUgMTM4IDMwMiAxNDAgMjgyIFoiLz4KICAgICAgPHBhdGggZD0iTTE2NiAzMTggQzE2NyAzMjggMTY5IDMzMCAxNzkgMzMxIEMxNjkgMzMyIDE2NyAzMzQgMTY2IDM0NCBDMTY1IDMzNCAxNjMgMzMyIDE1MyAzMzEgQzE2MyAzMzAgMTY1IDMyOCAxNjYgMzE4IFoiIG9wYWNpdHk9IjAuOSIvPgogICAgICA8cGF0aCBkPSJNMTIyIDM4NCBDMTIzLjUgMzk4IDEyNi41IDQwMSAxNDAgNDAyLjUgQzEyNi41IDQwNCAxMjMuNSA0MDcgMTIyIDQyMSBDMTIwLjUgNDA3IDExNy41IDQwNCAxMDQgNDAyLjUgQzExNy41IDQwMSAxMjAuNSAzOTggMTIyIDM4NCBaIiBvcGFjaXR5PSIwLjg1Ii8+CiAgICAgIDxwYXRoIGQ9Ik0xMDAgNDEyIEMxMDEgNDI0IDEwMyA0MjYgMTE1IDQyNyBDMTAzIDQyOCAxMDEgNDMwIDEwMCA0NDIgQzk5IDQzMCA5NyA0MjggODUgNDI3IEM5NyA0MjYgOTkgNDI0IDEwMCA0MTIgWiIgb3BhY2l0eT0iMC44Ii8+CiAgICAgIDxwYXRoIGQ9Ik03NiAzODYgQzc3IDM5NiA3OSAzOTggODkgMzk5IEM3OSA0MDAgNzcgNDAyIDc2IDQxMiBDNzUgNDAyIDczIDQwMCA2MyAzOTkgQzczIDM5OCA3NSAzOTYgNzYgMzg2IFoiIG9wYWNpdHk9IjAuNzUiLz4KICAgIDwvZz4KICA8L2c+Cjwvc3ZnPgo=">Philia Space</span>'
                    '<button type="button" class="ml-discord-link" id="ml-discord-link" aria-label="Chat with us on Discord">'
                    + _discord_svg +
                    '<span>Chat with us on Discord</span></button>'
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
        theme_js = (
            "<script>(function(){try{"
            "window.__ML_THEME_MODE=" + json.dumps(mode) + ";"
            "window.__ML_PY_VERSION=" + json.dumps(str(ADDON_VERSION)) + ";"
            "window.__ML_UI_STYLE=" + json.dumps(style) + ";"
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
        QMessageBox.warning(parent, "Mobile Look", f"Gagal {where}: {err}")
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


def _settings_dialog_qss(c):
    return _titlebar_qss(c) + f"""
QDialog {{ background: {c['bg']} !important; color: {c['text']} !important; }}
QWidget#mlSetCard {{
  background: {c['card']} !important; border: 1px solid {c['sep']} !important; border-radius: 16px !important;
}}
QLabel {{ color: {c['text']}; font-size: 14px; background: transparent; }}
QLabel#mlSetSection {{ color: {c['muted']}; font-size: 11px; font-weight: 800; letter-spacing: .6px; }}
QLabel#mlSetValue {{ color: {c['text']}; font-size: 15px; font-weight: 600; }}
QLabel#mlSetHint {{ color: {c['muted']}; font-size: 12px; }}
QCheckBox {{ color: {c['text']}; font-size: 14px; spacing: 8px; background: transparent; padding: 3px 0; }}
QPushButton {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 12px;
  padding: 8px 10px; min-height: 38px; font-size: 14px; font-weight: 600;
}}
QPushButton:pressed {{ background: {c['blue']}; color: #ffffff; }}
QPushButton#mlSetSave {{ background: {c['blue']}; color: #ffffff; }}
QPushButton#mlSetDanger {{ color: {c['red']}; }}
QPushButton#mlSetSeg {{
  background: {c['fill']}; color: {c['text']}; border: none; border-radius: 10px;
  padding: 9px 10px; min-height: 36px; font-size: 14px; font-weight: 600;
}}
QPushButton#mlSetSeg:checked {{ background: {c['blue']}; color: #ffffff; }}
QSlider::groove:horizontal {{ height: 4px; background: {c['sep']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c['blue']}; border-radius: 2px; }}
QSlider::handle:horizontal {{
  background: #ffffff; border: 1px solid rgba(0, 0, 0, .18); width: 20px; margin: -9px 0; border-radius: 10px;
}}
QScrollArea {{ border: none; background: transparent; }}
"""


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(f"Mobile Look v{DISPLAY_VERSION} - Pengaturan")
        self.setMinimumWidth(320)
        self.conf = get_conf()
        c = _qt_palette(effective_dark())

        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 12, 14, 14)
        layout.setSpacing(12)

        def make_card():
            card = QWidget(self)
            card.setObjectName("mlSetCard")
            v = QVBoxLayout(card)
            v.setContentsMargins(14, 12, 14, 12)
            v.setSpacing(10)
            return card, v

        # Card 1: aktif/nonaktif
        card1, v1 = make_card()
        self.enabled_cb = QCheckBox("Aktifkan tampilan mobile + wallpaper")
        self.enabled_cb.setChecked(bool(self.conf.get("enabled", True)))
        v1.addWidget(self.enabled_cb)
        self.mobile_only_cb = QCheckBox("Hanya aktif di HP/Kioku")
        self.mobile_only_cb.setToolTip("Desktop/laptop tetap memakai tampilan Anki biasa")
        self.mobile_only_cb.setChecked(bool(self.conf.get("mobile_only", True)))
        v1.addWidget(self.mobile_only_cb)
        if not is_mobile_device():
            note = QLabel("Perangkat ini terdeteksi desktop/laptop, jadi tampilan mobile tidak akan aktif di sini.")
            note.setWordWrap(True)
            note.setObjectName("mlSetHint")
            v1.addWidget(note)
        layout.addWidget(card1)

        # Card 2: wallpaper
        card2, v2 = make_card()
        sec = QLabel("WALLPAPER")
        sec.setObjectName("mlSetSection")
        v2.addWidget(sec)
        self.wall_label = QLabel(self.conf.get("wallpaper") or "(belum ada - pakai background iOS bawaan)")
        self.wall_label.setWordWrap(True)
        self.wall_label.setObjectName("mlSetValue")
        v2.addWidget(self.wall_label)
        row = QHBoxLayout()
        row.setSpacing(8)
        pick_btn = QPushButton("Pilih Gambar")
        pick_btn.clicked.connect(self.pick_wallpaper)
        row.addWidget(pick_btn, 1)
        if is_mobile_device():
            photos_btn = QPushButton("Galeri Foto")
            photos_btn.clicked.connect(self.pick_photos)
            row.addWidget(photos_btn, 1)
        v2.addLayout(row)
        clear_btn = QPushButton("Hapus Wallpaper")
        clear_btn.setObjectName("mlSetDanger")
        clear_btn.clicked.connect(self.clear_wallpaper)
        v2.addWidget(clear_btn)
        layout.addWidget(card2)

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
            slider.valueChanged.connect(lambda v, l=val_lbl, s=suffix: l.setText(f"{v}{s}"))
            v3.addWidget(slider)
            setattr(self, attr, slider)
        layout.addWidget(card3)
        layout.addStretch(1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Close
        )
        buttons.accepted.connect(self.save_and_close)
        buttons.rejected.connect(self.reject)
        try:
            save_b = buttons.button(QDialogButtonBox.StandardButton.Save)
            if save_b is not None:
                save_b.setObjectName("mlSetSave")
                save_b.setText("Simpan")
            close_b = buttons.button(QDialogButtonBox.StandardButton.Close)
            if close_b is not None:
                close_b.setText("Tutup")
        except Exception:
            pass
        layout.addWidget(buttons)

        self.setStyleSheet(_settings_dialog_qss(c))
        QTimer.singleShot(0, lambda: _popup_fade_in(self, 110))

    def _apply_image(self, img):
        try:
            if img is None or img.isNull():
                QMessageBox.warning(
                    self,
                    "Mobile Look",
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
            for f in os.listdir(WEB_DIR):
                if f.startswith("wallpaper.") or f.startswith("wallpaper_blur"):
                    try:
                        os.remove(os.path.join(WEB_DIR, f))
                    except Exception:
                        pass
            dst_name = "wallpaper.jpg"
            dst = os.path.join(WEB_DIR, dst_name)
            ok = img.save(dst, "JPEG", 92)
            if not ok:
                dst_name = "wallpaper.png"
                dst = os.path.join(WEB_DIR, dst_name)
                ok = img.save(dst, "PNG")
            if not ok:
                QMessageBox.warning(self, "Mobile Look", "Gagal menyimpan wallpaper.")
                return False
            self.conf["wallpaper"] = dst_name
            self.wall_label.setText(dst_name)
            return True
        except Exception as e:
            show_error(self, "menyimpan wallpaper", e)
            return False

    def pick_wallpaper(self):
        try:
            path, _ = QFileDialog.getOpenFileName(
                self,
                "Pilih wallpaper",
                os.path.expanduser("~"),
                "Gambar (*.png *.jpg *.jpeg *.webp *.gif *.bmp *.heic *.heif)",
            )
            if not path:
                return
            img = _load_wallpaper_image(path)
            self._apply_image(img)
        except Exception as e:
            show_error(self, "memilih wallpaper", e)

    def pick_photos(self):
        def done(data, err):
            try:
                if err:
                    QMessageBox.warning(self, "Mobile Look", f"Gagal ambil foto: {err}")
                    return
                if data is None:
                    return
                img = QImage()
                ok = img.loadFromData(data)
                if not ok or img.isNull():
                    QMessageBox.warning(self, "Mobile Look", "Foto tidak bisa dibaca.")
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

    def clear_wallpaper(self):
        try:
            for f in os.listdir(WEB_DIR):
                if f.startswith("wallpaper.") or f.startswith("wallpaper_blur"):
                    try:
                        os.remove(os.path.join(WEB_DIR, f))
                    except Exception:
                        pass
            self.conf["wallpaper"] = ""
            self.wall_label.setText("(belum ada - pakai background iOS bawaan)")
        except Exception as e:
            show_error(self, "menghapus wallpaper", e)

    def save_and_close(self):
        try:
            self.conf["enabled"] = bool(self.enabled_cb.isChecked())
            self.conf["mobile_only"] = bool(self.mobile_only_cb.isChecked())
            self.conf["dim"] = int(self.dim_slider.value())
            self.conf["blur"] = int(self.blur_slider.value())
            self.conf["opacity"] = int(self.opacity_slider.value())
            save_conf(self.conf)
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
    try:
        time.sleep(0.05)
    except Exception:
        pass
    try:
        os._exit(0)
    except Exception:
        pass


def _finish_update_message(ver=None):
    try:
        label = str(ver or f"v{DISPLAY_VERSION}")
        if not label.lower().startswith("v"):
            label = "v" + label
        msg = QMessageBox(mw)
        msg.setWindowTitle("Update Mobile Look")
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
        dlg.setWindowTitle("Update Mobile Look")
        dlg.setModal(True)
        c = _qt_palette(effective_dark())
        dlg.setStyleSheet(_titlebar_qss(c) + f"""
QDialog {{ background: {c['bg']}; }}
QLabel#mlUpdText {{ color: {c['text']}; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif; font-size: 16px; font-weight: 500; background: transparent; }}
""")
        lay = QVBoxLayout(dlg)
        lay.setContentsMargins(20, 18, 20, 16)
        lay.setSpacing(16)
        lbl = QLabel(f"Update Mobile Look {remote_label} tersedia.\n\nUpdate sekarang?")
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
        for _b in (btn_no, btn_yes):
            try:
                _b.setAutoDefault(False)
                _b.setDefault(False)
            except Exception:
                pass
            _b.setMinimumHeight(44)
        try:
            btn_no.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            btn_yes.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
            btn_yes.setDefault(True)
        except Exception:
            pass
        row.addWidget(btn_no, 1)
        row.addWidget(btn_yes, 1)
        lay.addLayout(row)
        btn_no.clicked.connect(dlg.reject)
        btn_yes.clicked.connect(dlg.accept)
        dlg.setMinimumWidth(320)
        try:
            _popup_fade_in(dlg, 110)
        except Exception:
            pass
        try:
            QTimer.singleShot(0, btn_yes.setFocus)
        except Exception:
            pass
        return dlg.exec() == QDialog.DialogCode.Accepted
    except Exception:
        try:
            r = QMessageBox.question(
                mw,
                "Update Mobile Look",
                f"Update Mobile Look {remote_label} tersedia.\n\nUpdate sekarang?",
                QMessageBox.StandardButton.No | QMessageBox.StandardButton.Yes,
            )
            return r == QMessageBox.StandardButton.Yes
        except Exception:
            return False


def _check_update_worker(manual=False):
    if not _update_lock.acquire(blocking=False):
        return
    prompted = False
    try:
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
                _run_on_main(lambda: QMessageBox.information(mw, "Mobile Look", "Gagal cek update (server update tidak terjangkau)."))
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
                _run_on_main(lambda: QMessageBox.information(mw, "Mobile Look", f"Sudah versi terbaru (v{DISPLAY_VERSION})."))
            return
        # Tanya dulu ke user sebelum update (biar kelihatan, bukan diam-diam)
        if not manual:
            ans = {"ok": False}
            ev = threading.Event()

            def _ask():
                try:
                    ans["ok"] = bool(_ask_update_dialog(remote_label))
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
            _run_on_main(lambda: QMessageBox.information(mw, "Mobile Look", f"Update {remote_label} terpasang. Tutup paksa Kioku lalu buka lagi."))
        else:
            _run_on_main(lambda: QMessageBox.information(
                mw,
                "Update Mobile Look",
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
                "Mobile Look",
                "Update gagal: " + m + "\n\nCoba lagi sebentar lagi, atau cek koneksi lalu ulangi Tools → Mobile Look: Cek Update.",
            ))
    finally:
        try:
            _update_lock.release()
        except Exception:
            pass


def check_for_updates(manual=False):
    t = threading.Thread(target=_check_update_worker, args=(manual,), daemon=True)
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
        action = QAction("Mobile Look / Ganti Wallpaper...", mw)
        action.triggered.connect(open_settings)
        mw.form.menuTools.addAction(action)
        mw._mobilelook_action = action
        upd = QAction("Mobile Look: Cek Update", mw)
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
                try:
                    mw._ml_topbar_hold_until = time.time() + 2.0
                except Exception:
                    pass
            elif new_state == "deckBrowser":
                try:
                    mw._ml_topbar_hold_until = 0
                except Exception:
                    pass
                _update_topbar_for_state("deckBrowser")
            else:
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
            _update_topbar_for_state()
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
QSlider::groove:horizontal {{ height: 4px; background: {c['sep']}; border-radius: 2px; }}
QSlider::sub-page:horizontal {{ background: {c['blue']}; border-radius: 2px; }}
QSlider::handle:horizontal {{
  background: #ffffff; border: 1px solid rgba(0, 0, 0, .18); width: 20px; margin: -9px 0; border-radius: 10px;
}}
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
  border-radius: 14px; padding: 6px; font-family: -apple-system, "SF Pro Text", "Helvetica Neue", sans-serif;
  font-size: 15px; outline: 0;
}}
QMenu::item {{
  padding: 9px 28px 9px 12px; margin: 1px 2px; border-radius: 9px; background: transparent; color: {c['text']};
}}
QMenu::item:selected {{ background: {c['blue']}; color: #ffffff; }}
QMenu::item:disabled {{ color: {c['muted']}; }}
QMenu::separator {{ height: 1px; background: {c['sep']}; margin: 5px 8px; }}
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


def _preferences_qss(c):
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
QGroupBox {{
  background: {c['card']}; border: 1px solid {c['sep']}; border-radius: 16px;
  margin-top: 16px; padding: 20px 12px 12px 12px; font-size: 13px; font-weight: 700; color: {c['muted']};
}}
QGroupBox::title {{
  subcontrol-origin: margin; subcontrol-position: top left; left: 12px; top: 4px;
  padding: 0 4px; color: {c['muted']}; background: transparent;
}}
QLabel {{ color: {c['text']}; font-size: 14px; background: transparent; }}
QCheckBox {{ color: {c['text']}; font-size: 14px; spacing: 8px; background: transparent; padding: 3px 0; }}
QComboBox {{
  background: {c['card2']}; color: {c['text']}; border: 1px solid {c['sep']}; border-radius: 10px;
  padding: 6px 12px; min-height: 26px; font-size: 14px;
}}
QComboBox::drop-down {{ border: none; width: 26px; background: transparent; }}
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
  padding: 9px 14px; min-height: 38px; font-size: 14px; font-weight: 600;
}}
QPushButton:pressed {{ background: {c['blue']}; color: #ffffff; }}
QPushButton:disabled {{ color: {c['muted']}; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ width: 4px; background: transparent; }}
QScrollBar::handle:vertical {{ background: {c['sep']}; border-radius: 2px; min-height: 24px; }}
QScrollBar:horizontal {{ height: 4px; background: transparent; }}
QScrollBar::handle:horizontal {{ background: {c['sep']}; border-radius: 2px; min-width: 24px; }}
QDialogButtonBox QPushButton {{ min-width: 74px; }}
"""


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
        qss = _preferences_qss(_qt_palette(effective_dark()))
        if getattr(w, "_ml_pref_qss", None) != qss:
            w._ml_pref_qss = qss
            w.setStyleSheet(qss)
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
                        if ev.type() != QEvent.Type.Show or not isinstance(obj, QWidget) or not obj.isWindow():
                            return False
                        if not _use_ios_ui() and type(obj).__name__ != "DeckOptionsDialog":
                            return False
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
                                QTimer.singleShot(0, lambda w=obj: _popup_fade_in(w, 110))
                            elif cls == "DeckOptionsDialog":
                                _style_deck_options_dialog(obj)
                                QTimer.singleShot(0, lambda w=obj: _style_deck_options_dialog(w))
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
            _mobile_ui_tick()
            _ensure_topbar_overlay()
            _update_topbar_for_state()
            _hide_all_splitters()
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
