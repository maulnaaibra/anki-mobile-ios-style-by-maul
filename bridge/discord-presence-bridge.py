#!/usr/bin/env python3
"""Discord Rich Presence bridge for MobileLook (Anki on phone).

The phone cannot reach Discord's local IPC socket, so the add-on sends the
current Anki state over HTTP to this small server running on the PC. This
server forwards it to the local Discord desktop client via Discord IPC.

Requires Discord desktop to be running on the PC. Listens on 0.0.0.0:8092.
"""

import glob
import json
import logging
import os
import socket
import struct
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PRESENCE_BRIDGE_PORT", "8092"))
CLIENT_ID = os.environ.get("DISCORD_CLIENT_ID", "745326655395856514")
IDLE_TIMEOUT = float(os.environ.get("PRESENCE_IDLE_TIMEOUT", "75"))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(message)s",
)
log = logging.getLogger("presence-bridge")


class DiscordIPC:
    def __init__(self):
        self.sock = None
        self.lock = threading.Lock()
        self.connected = False

    def _socket_paths(self):
        dirs = []
        for d in (
            os.environ.get("XDG_RUNTIME_DIR"),
            "/run/user/%d" % os.getuid(),
            "/tmp",
            "/var/run/user/%d" % os.getuid(),
        ):
            if d and d not in dirs:
                dirs.append(d)
        for d in dirs:
            for i in range(10):
                p = os.path.join(d, "discord-ipc-%d" % i)
                if os.path.exists(p):
                    yield p
        # Flatpak Discord exposes its IPC socket inside its app runtime dir.
        for d in dirs:
            for pat in (
                "app/*/discord-ipc-*",
                ".flatpak/*/xdg-run/discord-ipc-*",
                "*/xdg-run/discord-ipc-*",
            ):
                for p in sorted(glob.glob(os.path.join(d, pat))):
                    if os.path.exists(p):
                        yield p

    def _send_frame(self, op, payload):
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self.sock.sendall(struct.pack("<II", op, len(raw)) + raw)

    def _recv_exact(self, n):
        buf = b""
        while len(buf) < n:
            chunk = self.sock.recv(n - len(buf))
            if not chunk:
                raise ConnectionError("Discord IPC closed")
            buf += chunk
        return buf

    def _read_frame(self, timeout=2.0):
        self.sock.settimeout(timeout)
        op, length = struct.unpack("<II", self._recv_exact(8))
        raw = self._recv_exact(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except Exception:
            data = {}
        return op, data

    def close(self):
        self.connected = False
        if self.sock is not None:
            try:
                self.sock.close()
            except Exception:
                pass
            self.sock = None

    def connect(self):
        self.close()
        for path in self._socket_paths():
            s = None
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.settimeout(2.0)
                s.connect(path)
                self.sock = s
                self._send_frame(0, {"v": 1, "client_id": CLIENT_ID})
                _op, msg = self._read_frame(2.0)
                if isinstance(msg, dict) and "code" in msg:
                    raise RuntimeError("handshake rejected: %s" % msg)
                self.connected = True
                log.info("Connected to Discord IPC at %s", path)
                return True
            except Exception as e:
                log.debug("Discord IPC connect failed at %s: %s", path, e)
                if s is not None:
                    try:
                        s.close()
                    except Exception:
                        pass
                self.sock = None
        return False

    def set_activity(self, activity):
        with self.lock:
            for _attempt in range(2):
                try:
                    if self.sock is None and not self.connect():
                        return False
                    payload = {
                        "cmd": "SET_ACTIVITY",
                        "args": {"pid": os.getpid(), "activity": activity},
                        "nonce": str(uuid.uuid4()),
                    }
                    self._send_frame(1, payload)
                    deadline = time.time() + 2.0
                    while time.time() < deadline:
                        try:
                            op, msg = self._read_frame(max(0.05, deadline - time.time()))
                        except socket.timeout:
                            break
                        if op == 3:
                            try:
                                self._send_frame(4, msg)
                            except Exception:
                                pass
                            continue
                        if isinstance(msg, dict) and msg.get("evt") == "ERROR":
                            log.warning("Discord IPC error: %s", msg.get("data"))
                            return False
                        break
                    return True
                except Exception as e:
                    log.warning("Discord IPC send failed: %s", e)
                    self.close()
            return False


ipc = DiscordIPC()
state_lock = threading.Lock()
state = {"activity": None, "last_seen": 0.0}


def apply_presence(data):
    if not isinstance(data, dict):
        return False
    if data.get("clear"):
        with state_lock:
            state["activity"] = None
            state["last_seen"] = 0.0
        ok = ipc.set_activity(None)
        log.info("Presence cleared (ok=%s)", ok)
        return ok

    activity = {}
    if data.get("details"):
        activity["details"] = str(data["details"])[:128]
    if data.get("state"):
        activity["state"] = str(data["state"])[:128]
    ts = {}
    if data.get("start"):
        try:
            ts["start"] = int(data["start"])
        except Exception:
            pass
    if data.get("end"):
        try:
            ts["end"] = int(data["end"])
        except Exception:
            pass
    if ts:
        activity["timestamps"] = ts
    assets = {}
    for key in ("large_image", "large_text", "small_image", "small_text"):
        if data.get(key):
            assets[key] = str(data[key])[:128]
    if assets:
        activity["assets"] = assets
    activity["instance"] = True

    with state_lock:
        state["activity"] = activity
        state["last_seen"] = time.time()
    ok = ipc.set_activity(activity)
    log.info(
        "Presence update ok=%s details=%r state=%r",
        ok,
        activity.get("details"),
        activity.get("state"),
    )
    return ok


def watchdog():
    while True:
        time.sleep(4.0)
        with state_lock:
            activity = state["activity"]
            seen = state["last_seen"]
        if activity is None:
            continue
        if time.time() - seen > IDLE_TIMEOUT:
            with state_lock:
                state["activity"] = None
                state["last_seen"] = 0.0
            ok = ipc.set_activity(None)
            log.info("Presence idle timeout -> cleared (ok=%s)", ok)
        elif not ipc.connected:
            if ipc.set_activity(activity):
                log.info("Presence re-applied after Discord connected")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, obj):
        raw = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path.split("?")[0] in ("/health", "/status"):
            with state_lock:
                activity = state["activity"]
                seen = state["last_seen"]
            self._send(
                200,
                {
                    "ok": True,
                    "connected": bool(ipc.connected),
                    "has_activity": activity is not None,
                    "age": round(time.time() - seen, 1) if activity else None,
                },
            )
        else:
            self._send(404, {"ok": False})

    def do_POST(self):
        if self.path.split("?")[0] != "/presence":
            self._send(404, {"ok": False})
            return
        try:
            length = int(self.headers.get("Content-Length", "0") or 0)
            raw = self.rfile.read(min(length, 65536))
            data = json.loads(raw.decode("utf-8")) if raw else {}
            ok = apply_presence(data)
            self._send(200, {"ok": True, "discord": bool(ok)})
        except Exception as e:
            log.exception("POST failed")
            self._send(400, {"ok": False, "error": str(e)})


def main():
    threading.Thread(target=watchdog, daemon=True).start()
    server = ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    log.info("Discord presence bridge listening on 0.0.0.0:%d", PORT)
    server.serve_forever()


if __name__ == "__main__":
    main()
