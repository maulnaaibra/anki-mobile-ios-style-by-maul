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
import zipfile
import mimetypes

from aqt import mw, gui_hooks
from aqt.qt import (
    QAction,
    QApplication,
    QCheckBox,
    QDesktopServices,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QGuiApplication,
    QHBoxLayout,
    QImage,
    QLabel,
    QMenu,
    QMessageBox,
    QPoint,
    QPushButton,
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

DEFAULTS = {"enabled": True, "mobile_only": True, "wallpaper": "", "wallpaper_enabled": True, "dim": 35, "blur": 0, "opacity": 100, "ankiconnect": False, "webBindPort": 8765, "theme_mode": "system"}
_PICKER_REF = {}

# Auto-update: add-on ambil kode terbaru dari GitHub / PC lewat Tailscale
ADDON_VERSION = 44
UPDATE_BASES = [
    "https://cdn.jsdelivr.net/gh/maulnaaibra/anki-mobile-ios-style-by-maul@main",
    "https://raw.githubusercontent.com/maulnaaibra/anki-mobile-ios-style-by-maul/main",
    "http://100.92.3.88:8090",
    "http://ibrauhuy-1.tailabb513.ts.net:8090",
]
_update_lock = threading.Lock()


def is_mobile_device():
    try:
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


def wallpaper_url(conf):
    if not conf.get("wallpaper_enabled", True):
        return ""
    name = conf.get("wallpaper") or ""
    if not name:
        return ""
    path = os.path.join(WEB_DIR, name)
    if not os.path.isfile(path):
        return ""
    try:
        v = int(os.path.getmtime(path))
    except Exception:
        v = 1
    return f"/_addons/{PKG}/web/{name}?v={v}"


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
  -webkit-tap-highlight-color: transparent !important;
  -webkit-overflow-scrolling: touch !important;
  scroll-behavior: smooth !important;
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
"""


def wallpaper_layer_css(conf, wu):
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
    try:
        photo_op = max(20, min(100, int(conf.get("opacity", 100)))) / 100.0
    except Exception:
        photo_op = 1.0
    if blur > 0:
        inset = "-30px"
        transform = "scale(1.05) translateZ(0)"
        filt = f"blur({blur}px)"
    else:
        inset = "0"
        transform = "translateZ(0)"
        filt = "none"
    return f"""
html::before {{
  content: "";
  position: fixed !important;
  top: {inset} !important;
  left: {inset} !important;
  right: {inset} !important;
  bottom: {inset} !important;
  width: auto !important;
  height: auto !important;
  z-index: -2 !important;
  background-image: url("{wu}") !important;
  background-size: cover !important;
  background-position: center center !important;
  background-repeat: no-repeat !important;
  filter: {filt} !important;
  transform: {transform} !important;
  opacity: {photo_op};
  pointer-events: none !important;
  will-change: transform;
  backface-visibility: hidden;
  -webkit-backface-visibility: hidden;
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
  animation: mlCardIn .22s ease-out both !important;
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
  height: calc(144px + env(safe-area-inset-bottom, 0px)) !important;
  padding: 6px 12px calc(28px + env(safe-area-inset-bottom, 0px)) !important;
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
  box-shadow: none !important;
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
  animation: mlFadeIn .16s ease-out both !important;
}
#middle button[data-ease="2"], #middle button[data-ease="4"] { display: none !important; }
#middle td.ml-hide-ease { display: none !important; }
#middle button[data-ease="1"] { background: #c9342b !important; }
#middle button[data-ease="3"] { background: #1a9e00 !important; }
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
  animation: mlFadeIn .16s ease-out both !important;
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
  color: var(--ios-muted) !important;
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

# ---------- Deck list ----------
DECKBROWSER_CSS = """
html { background-color: var(--ios-bg) !important; }
html body {
  margin: 0 !important;
  padding: 12px 16px 20px !important;
  min-height: 100vh;
  box-sizing: border-box;
  color: var(--ios-text) !important;
  background-color: transparent !important;
  background-image: none !important;
  font-family: var(--ios-font) !important;
}
table {
  display: block !important;
  width: 100% !important;
  max-width: 720px;
  margin: 0 auto !important;
  padding: 0 !important;
  border: none !important;
  box-shadow: none !important;
  background: transparent !important;
}
table > tbody { display: block !important; width: 100% !important; }
table > tbody > tr:not(.deck) { display: none !important; }
tr.deck {
  display: grid !important;
  grid-template-columns: 1fr auto auto;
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
  cursor: pointer;
  -webkit-user-drag: none !important;
  transition: background-color .14s ease !important;
  animation: mlDeckIn .22s ease-out both !important;
}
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
tr.deck.ml-touch, tr.deck:active { background: #cfe3ff !important; }
tr.deck.ml-subdeck.ml-touch, tr.deck.ml-subdeck:active { background: #cfe3ff !important; }
html.ml-dark tr.deck.ml-touch, html.ml-dark tr.deck:active {
  background: #1e3a5f !important;
}
html.ml-dark tr.deck.ml-subdeck.ml-touch, html.ml-dark tr.deck.ml-subdeck:active {
  background: #1e3a5f !important;
}
tr.deck td, tr.deck a, tr.deck span {
  transform: none !important;
  translate: none !important;
  scale: none !important;
  transition: none !important;
}
tr.deck.current { background: #dbeafe !important; }
tr.deck.ml-subdeck.current { background: #dbeafe !important; }
tr.deck.ml-subdeck[data-depth="2"].current { background: #dbeafe !important; }
html.ml-dark tr.deck.current, html.ml-dark tr.deck.ml-subdeck.current,
html.ml-dark tr.deck.ml-subdeck[data-depth="2"].current {
  background: #1e3a5f !important;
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
  width: 18px;
  height: 18px;
  margin-right: 4px;
  background: transparent;
  color: var(--ios-muted) !important;
  text-decoration: none !important;
  font-size: 14px;
  line-height: 1;
  vertical-align: middle;
}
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
tr.deck td.opts {
  grid-column: 3;
  grid-row: 1 / span 3;
  display: flex !important;
  align-items: center;
  justify-content: center;
  width: 44px;
  height: 44px;
  margin-left: 2px;
  border-radius: 50%;
  background: rgba(255, 255, 255, .06) !important;
}
tr.deck .gears {
  visibility: visible !important;
  opacity: .65;
  width: 20px !important;
  height: 20px !important;
  padding: 0 !important;
  filter: none !important;
  pointer-events: none;
}
html.ml-dark tr.deck .gears { filter: invert(1) !important; opacity: .45; }
#studiedToday {
  display: block !important;  max-width: 720px;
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
  html body { padding: 10px 14px 16px !important; }
  tr.deck { padding: 9px 13px !important; }
}
tr.deck.ml-selected {
  background: #dbeafe !important;
  box-shadow: 0 0 0 2px var(--ios-blue) inset, var(--ios-shadow) !important;
}
html.ml-dark tr.deck.ml-selected {
  background: #173a63 !important;
  box-shadow: 0 0 0 2px var(--ios-blue) inset, var(--ios-shadow) !important;
}
#ml-select-bar {
  position: fixed !important;
  left: 12px !important;
  right: 12px !important;
  bottom: calc(12px + env(safe-area-inset-bottom, 0px)) !important;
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
#ml-sheet-overlay {
  position: fixed !important;
  inset: 0 !important;
  z-index: 99999 !important;
  background: rgba(0, 0, 0, .48) !important;
  display: flex !important;
  align-items: flex-end !important;
  justify-content: center !important;
  padding: 0 8px calc(10px + env(safe-area-inset-bottom, 0px)) 8px !important;
  box-sizing: border-box !important;
  -webkit-backdrop-filter: blur(2px);
  backdrop-filter: blur(2px);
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
  padding: 14px 16px 20px !important;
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
  animation: mlDeckIn .24s ease-out both !important;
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
  justify-content: flex-end;
  align-items: center;
  gap: 8px;
  width: 100%;
  box-sizing: border-box;
  padding: 3px 8px 0 8px;
  font-family: var(--ios-font) !important;
  font-size: 10.5px !important;
  font-weight: 600;
  color: var(--ios-muted) !important;
  line-height: 1;
}
.ml-ac-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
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
.ml-menu-btn {
  appearance: none;
  -webkit-appearance: none;
  border: none;
  background: transparent;
  color: var(--ios-blue) !important;
  font-family: var(--ios-font) !important;
  font-size: 12.5px !important;
  font-weight: 500 !important;
  padding: 5px 3px !important;
  margin: 0 !important;
  border-radius: 7px !important;
  line-height: 1.1;
  white-space: nowrap !important;
  flex: 1 1 0 !important;
  min-width: 0 !important;
  text-align: center !important;
}
.ml-menu-btn:active { background: rgba(120, 120, 128, .22) !important; }
.ml-menu-brand {
  font-family: var(--ios-font) !important;
  font-size: 8px !important;
  font-weight: 800 !important;
  color: var(--ios-muted) !important;
  white-space: nowrap !important;
  overflow: hidden;
  text-overflow: ellipsis;
  padding-left: 4px;
  flex: 0 0 auto;
  text-align: right;
  max-width: 92px;
}
.ml-switch {
  position: relative;
  display: inline-block;
  width: 30px;
  height: 16px;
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
  height: 12px;
  width: 12px;
  left: 2px;
  top: 2px;
  background: #fff;
  border-radius: 50%;
  transition: none !important;
}
.ml-switch input:checked + .ml-slider { background: var(--ios-green); }
.ml-switch input:checked + .ml-slider:before { transform: translateX(14px); }
.ml-theme-btn {
  appearance: none;
  -webkit-appearance: none;
  border: 1px solid var(--ios-sep);
  background: rgba(120, 120, 128, .16);
  color: var(--ios-text) !important;
  font-family: var(--ios-font) !important;
  font-size: 10px !important;
  font-weight: 700 !important;
  padding: 4px 6px !important;
  margin: 0 !important;
  border-radius: 999px !important;
  white-space: nowrap !important;
  line-height: 1;
}
@media (max-width: 380px) {
  .toolbar .hitem { font-size: 16px !important; padding: 10px 5px !important; }
}
"""

# ---------- Deck list bottom bar ----------
DECKBOTTOM_CSS = """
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
  padding: 0 12px calc(24px + env(safe-area-inset-bottom, 0px)) !important;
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


PREVIEW_CSS = """
html, body {
  overflow-x: hidden !important;
  max-width: 100% !important;
}
::-webkit-scrollbar { width: 0 !important; height: 0 !important; display: none !important; }
"""


def css_for_context(context):
    name = type(context).__name__
    conf = get_conf()
    if not conf.get("enabled", True):
        return ""
    if conf.get("mobile_only", True) and not is_mobile_device():
        return ""

    wu = wallpaper_url(conf)
    base = IOS_VARS + NO_DRAG_CSS
    extra = {
        "Reviewer": REVIEWER_CSS,
        "ReviewerBottomBar": REVIEWER_BOTTOM_CSS,
        "DeckBrowser": DECKBROWSER_CSS,
        "DeckBrowserBottomBar": DECKBOTTOM_CSS,
        "Overview": OVERVIEW_CSS,
        "TopToolbar": TOOLBAR_CSS,
        "CardLayout": PREVIEW_CSS,
        "Previewer": PREVIEW_CSS,
        "MultiCardPreviewer": PREVIEW_CSS,
        "AddCards": PREVIEW_CSS,
    }.get(name, "")
    if not extra:
        # tetap suntik CSS dasar (hide scrollbar, anti seleksi) untuk webview lain di HP
        if conf.get("mobile_only", True) and not is_mobile_device():
            return ""
        return IOS_VARS + NO_DRAG_CSS

    layers = ""
    if wu and name in ("Reviewer", "DeckBrowser", "Overview"):
        layers = wallpaper_layer_css(conf, wu)

    # Untuk reviewer: kalau wallpaper dipasang, body dibuat transparan supaya foto di belakang terlihat.
    if name == "Reviewer" and wu:
        extra += """
html { background-color: #000 !important; }
html body {
  background-color: transparent !important;
  background-image: none !important;
}
"""
    return base + layers + extra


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


def style_menubar():
    try:
        if not is_mobile_device():
            return
        bars = []
        mb = getattr(mw, "menuBar", lambda: None)()
        if mb is not None:
            bars.append(mb)
        try:
            fmb = getattr(getattr(mw, "form", None), "menubar", None)
            if fmb is not None and fmb not in bars:
                bars.append(fmb)
        except Exception:
            pass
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
    except Exception:
        log_error("theme mode")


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
        menu.popup(pos)
    except Exception:
        log_error("theme menu")


def _popup_menu_by_name(name):
    try:
        mb = getattr(mw, "menuBar", lambda: None)()
        if mb is None:
            return
        target = None
        for act in mb.actions():
            txt = (act.text() or "").replace("&", "").strip().lower()
            if txt == name.lower():
                target = act
                break
        if target is None:
            return
        menu = target.menu()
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
        menu.popup(pos)
    except Exception:
        log_error("popup menu")


def on_js_message(handled, message, context):
    try:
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
        if isinstance(message, str) and message == "ml_back":
            try:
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
                    try:
                        from aqt.filtered_deck import FilteredDeckConfigDialog
                        dlg = FilteredDeckConfigDialog(mw, 0, search=search)
                        mw._mobilelook_filtered_dlg = dlg
                        dlg.exec()
                    except Exception:
                        log_error("open filtered deck dialog")
                QTimer.singleShot(0, _open_filtered)
            return (True, None)
    except Exception:
        log_error("js message")
    return handled


def on_webview_will_set_content(web_content, context):
    try:
        name = type(context).__name__
        if name == "TopToolbar":
            try:
                conf = get_conf()
                enabled = bool(conf.get("ankiconnect", False))
                bg_supported = _bg_supported()
                bg_enabled = _bg_enabled()
                wp_enabled = bool(conf.get("wallpaper_enabled", True))
                web_content.head += (
                    f"\n<script>window.__ML_AC_ENABLED = {'true' if enabled else 'false'};"
                    f"window.__ML_BG_SUPPORTED = {'true' if bg_supported else 'false'};"
                    f"window.__ML_BG_ENABLED = {'true' if bg_enabled else 'false'};"
                    f"window.__ML_WP_ENABLED = {'true' if wp_enabled else 'false'};"
                    f"window.__ML_IS_TOPBAR = true;</script>\n"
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
                    '<span class="ml-menu-brand">✦ iOS STYLE BY MAUL</span>'
                    '</div>'
                )
                if "ml-menu-bar" not in (getattr(web_content, "body", "") or ""):
                    web_content.body = menu_html + (getattr(web_content, "body", "") or "")
            except Exception:
                pass
        css = css_for_context(context)
        if not css:
            return
        mode = get_conf().get("theme_mode", "system")
        if mode not in ("system", "light", "dark"):
            mode = "system"
        dark_default = "true" if system_is_dark() else "false"
        theme_js = (
            "<script>(function(){try{"
            "window.__ML_THEME_MODE=" + json.dumps(mode) + ";"
            "var mq=window.matchMedia&&window.matchMedia('(prefers-color-scheme: dark)');"
            "window.__mlApplyTheme=function(){var m=window.__ML_THEME_MODE||'system';"
            "var d=m==='dark'?true:m==='light'?false:(mq?mq.matches:" + dark_default + ");"
            "document.documentElement.classList.toggle('ml-dark',!!d);};"
            "window.__mlApplyTheme();if(mq){if(mq.addEventListener)mq.addEventListener('change',function(){window.__mlApplyTheme();});"
            "else if(mq.addListener)mq.addListener(function(){window.__mlApplyTheme();});}}catch(e){}})();</script>\n"
        )
        web_content.head += theme_js + f"\n<style id='mobile-look-style'>\n{css}\n</style>\n"
        try:
            web_content.js.append(f"/_addons/{PKG}/web/mobile.js")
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


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Mobile Look - Wallpaper")
        self.setMinimumWidth(340)
        self.conf = get_conf()

        layout = QVBoxLayout(self)
        self.enabled_cb = QCheckBox("Aktifkan tampilan mobile + wallpaper")
        self.enabled_cb.setChecked(bool(self.conf.get("enabled", True)))
        layout.addWidget(self.enabled_cb)
        self.mobile_only_cb = QCheckBox("Hanya aktif di HP/Kioku (desktop tetap tampilan Anki biasa)")
        self.mobile_only_cb.setChecked(bool(self.conf.get("mobile_only", True)))
        layout.addWidget(self.mobile_only_cb)
        if not is_mobile_device():
            note = QLabel("Perangkat ini terdeteksi desktop/laptop, jadi tampilan mobile tidak akan aktif di sini.")
            note.setWordWrap(True)
            layout.addWidget(note)

        layout.addWidget(QLabel("Wallpaper:"))
        self.wall_label = QLabel(self.conf.get("wallpaper") or "(belum ada - pakai background iOS bawaan)")
        self.wall_label.setWordWrap(True)
        layout.addWidget(self.wall_label)

        row = QHBoxLayout()
        pick_btn = QPushButton("Pilih Gambar (Files)...")
        pick_btn.clicked.connect(self.pick_wallpaper)
        row.addWidget(pick_btn)
        if is_mobile_device():
            photos_btn = QPushButton("Galeri Foto")
            photos_btn.clicked.connect(self.pick_photos)
            row.addWidget(photos_btn)
        layout.addLayout(row)
        row2 = QHBoxLayout()
        clear_btn = QPushButton("Hapus Wallpaper")
        clear_btn.clicked.connect(self.clear_wallpaper)
        row2.addWidget(clear_btn)
        layout.addLayout(row2)

        for label_text, attr, lo, hi, default, suffix in [
            ("Blur wallpaper:", "blur_slider", 0, 30, int(self.conf.get("blur", 0)), "px"),
            ("Opacity foto:", "opacity_slider", 20, 100, int(self.conf.get("opacity", 100)), "%"),
            ("Gelap overlay:", "dim_slider", 0, 90, int(self.conf.get("dim", 35)), "%"),
        ]:
            dim_row = QHBoxLayout()
            dim_row.addWidget(QLabel(label_text))
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(lo, hi)
            slider.setValue(max(lo, min(hi, default)))
            slider.setTickInterval(5)
            slider.setTickPosition(QSlider.TickPosition.TicksBelow)
            dim_row.addWidget(slider, 1)
            val_lbl = QLabel(f"{slider.value()}{suffix}")
            slider.valueChanged.connect(lambda v, l=val_lbl, s=suffix: l.setText(f"{v}{s}"))
            dim_row.addWidget(val_lbl)
            layout.addLayout(dim_row)
            setattr(self, attr, slider)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Close
        )
        buttons.accepted.connect(self.save_and_close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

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
                if f.startswith("wallpaper."):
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
                if f.startswith("wallpaper."):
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
        dlg = SettingsDialog(mw)
        dlg.exec()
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
    req = urllib.request.Request(url, headers={"User-Agent": "MobileLookUpdater"})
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


def _check_update_worker(manual=False):
    if not _update_lock.acquire(blocking=False):
        return
    try:
        info = None
        base_used = None
        best_ver = -1
        for base in UPDATE_BASES:
            try:
                raw = _fetch_bytes(base.rstrip("/") + "/version.json?t=" + str(int(time.time())))
                cand = json.loads(raw.decode("utf-8"))
                cand_ver = int(cand.get("version", 0))
                if cand_ver > best_ver:
                    best_ver = cand_ver
                    info = cand
                    base_used = base.rstrip("/")
            except Exception:
                continue
        if not info:
            if manual:
                _run_on_main(lambda: QMessageBox.information(mw, "Mobile Look", "Gagal cek update (PC/Tailscale tidak terjangkau)."))
            return
        remote_ver = int(info.get("version", 0))
        current_ver = max(ADDON_VERSION, _installed_version_marker())
        if remote_ver <= current_ver:
            if manual:
                _run_on_main(lambda: QMessageBox.information(mw, "Mobile Look", f"Sudah versi terbaru (v{ADDON_VERSION})."))
            return
        # Tanya dulu ke user sebelum update (biar kelihatan, bukan diam-diam)
        if not manual:
            ans = {"ok": False}
            ev = threading.Event()

            def _ask():
                try:
                    r = QMessageBox.question(
                        mw,
                        "Update Mobile Look",
                        f"Update Mobile Look v{remote_ver} tersedia (terpasang v{ADDON_VERSION}).\n\nUpdate sekarang?",
                        QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                    )
                    ans["ok"] = (r == QMessageBox.StandardButton.Yes)
                except Exception:
                    ans["ok"] = False
                finally:
                    ev.set()

            _run_on_main(_ask)
            ev.wait(180)
            if not ans["ok"]:
                return
        files = info.get("files") or ["__init__.py", "web/mobile.js"]
        for rel in files:
            rel = str(rel).replace("\\", "/").lstrip("/")
            if ".." in rel.split("/"):
                continue
            url = base_used + "/" + rel + "?t=" + str(int(time.time()))
            data = None
            last_err = None
            for attempt in range(3):
                try:
                    data = _fetch_bytes(url)
                    break
                except Exception as e:
                    last_err = e
                    time.sleep(0.4)
            if data is None:
                raise last_err or Exception("download failed: " + rel)
            dst = os.path.join(ADDON_DIR, *rel.split("/"))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            tmp = dst + ".new"
            with open(tmp, "wb") as f:
                f.write(data)
            os.replace(tmp, dst)
        _write_installed_marker(remote_ver)
        _clean_pycache()
        if manual:
            _run_on_main(lambda: QMessageBox.information(mw, "Mobile Look", f"Update v{remote_ver} terpasang. Tutup paksa Kioku lalu buka lagi."))
        else:
            _run_on_main(lambda: QMessageBox.information(
                mw,
                "Update Mobile Look",
                f"Update v{remote_ver} terpasang.\n\nTutup paksa Kioku (swipe up dari app switcher) lalu buka lagi untuk menerapkan.",
            ))
    except Exception:
        log_error("auto update")
        if manual:
            _run_on_main(lambda: QMessageBox.information(mw, "Mobile Look", "Gagal cek update."))
    finally:
        try:
            _update_lock.release()
        except Exception:
            pass


def check_for_updates(manual=False):
    t = threading.Thread(target=_check_update_worker, args=(manual,), daemon=True)
    t.start()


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
        ph = QAction("Mobile Look: Buka Philia Tracker", mw)
        ph.triggered.connect(open_philia_tracker)
        mw.form.menuTools.addAction(ph)
        mw._mobilelook_philia_action = ph
    except Exception as e:
        print("MobileLook menu error:", e)


def _hide_all_splitters():
    try:
        if not is_mobile_device():
            return
        for w in QApplication.allWidgets():
            if isinstance(w, QSplitter):
                try:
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


def open_philia_tracker():
    try:
        port = start_philia_server() or _philia_port
        QDesktopServices.openUrl(QUrl(f"http://127.0.0.1:{port}/"))
    except Exception:
        log_error("open philia")


def on_main_window_ready():
    add_menu()
    style_menubar()
    try:
        if is_mobile_device():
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
            _hide_all_splitters()
            t = QTimer(mw)
            t.setInterval(700)
            t.timeout.connect(_hide_all_splitters)
            t.start()
            mw._mobilelook_splitter_timer = t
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
