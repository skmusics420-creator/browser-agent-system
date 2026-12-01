#!/usr/bin/env python3
"""Browser engine: drives the Google Chrome already installed on this
machine, talking to it over the Chrome DevTools Protocol (CDP).

Why not Playwright? Playwright downloads its own Chromium build, and
current builds refuse to run on older systems (e.g. macOS 11 Big Sur:
dyld "built for Mac OS X 13.5" errors). The Chrome a person already
has installed always runs on their machine — so this engine launches
that Chrome with a remote-debugging port and drives it directly.
Standard library only: nothing to download, nothing to install.

A task is a list of steps (JSON). Each step is a dict with an "action":
  goto        {url}
  click       {selector} or {text}
  type        {selector, text}
  press       {key}                      e.g. "Enter"
  wait        {ms} or {selector}
  scroll      {pixels}                   default 600
  screenshot  {name}                     saved into the run folder
  download    {url} or {selector, name?} saves a picture/file into the run folder
  extract     {selector?}                captures title, url, visible text
  reload      {}
  back        {}

run_task() returns a result dict and writes log.json + screenshots
into runs/<run_id>/.

Chrome notes:
- A dedicated profile folder (chrome-profile/ next to this project)
  is used, so the agent never touches your everyday Chrome profile
  and never fights a Chrome window you already have open. Sites will
  ask for fresh logins inside the agent's profile — that's expected.
- Set CHROME_PATH to override which Chrome/Chromium binary is used.
"""
import base64
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import sys
import time
import traceback
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import urlparse

BASE = Path(__file__).resolve().parent.parent
RUNS = BASE / "runs"
PROFILE = BASE / "chrome-profile"


# ---------------------------------------------------------------------------
# Minimal WebSocket client (RFC 6455) — just enough for CDP.
# ---------------------------------------------------------------------------

class WebSocket:
    def __init__(self, url, timeout=30):
        u = urlparse(url)
        self.sock = socket.create_connection((u.hostname, u.port), timeout=timeout)
        self.sock.settimeout(timeout)
        self._buf = b""
        key = base64.b64encode(os.urandom(16)).decode()
        path = u.path + ("?" + u.query if u.query else "")
        req = (
            f"GET {path} HTTP/1.1\r\n"
            f"Host: {u.hostname}:{u.port}\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Key: {key}\r\n"
            "Sec-WebSocket-Version: 13\r\n\r\n"
        )
        self.sock.sendall(req.encode())
        resp = self._read_until(b"\r\n\r\n")
        if b"101" not in resp.split(b"\r\n", 1)[0]:
            raise ConnectionError(f"WebSocket handshake failed: {resp[:120]!r}")

    def _read_until(self, marker):
        while marker not in self._buf:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("socket closed during handshake")
            self._buf += chunk
        head, self._buf = self._buf.split(marker, 1)
        return head + marker

    def _read_exact(self, n):
        while len(self._buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("socket closed")
            self._buf += chunk
        out, self._buf = self._buf[:n], self._buf[n:]
        return out

    def send_text(self, text):
        data = text.encode()
        mask = os.urandom(4)
        header = bytearray([0x81])  # FIN + text opcode
        n = len(data)
        if n < 126:
            header.append(0x80 | n)
        elif n < 65536:
            header.append(0x80 | 126)
            header += struct.pack(">H", n)
        else:
            header.append(0x80 | 127)
            header += struct.pack(">Q", n)
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.sock.sendall(bytes(header) + mask + masked)

    def _send_frame(self, opcode, data=b""):
        mask = os.urandom(4)
        header = bytearray([0x80 | opcode])
        header.append(0x80 | len(data))
        masked = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
        self.sock.sendall(bytes(header) + mask + masked)

    def recv_msg(self):
        """Return one complete text message (str), handling fragmentation
        and answering pings."""
        payload = b""
        while True:
            h = self._read_exact(2)
            fin = h[0] & 0x80
            opcode = h[0] & 0x0F
            masked = h[1] & 0x80
            n = h[1] & 0x7F
            if n == 126:
                n = struct.unpack(">H", self._read_exact(2))[0]
            elif n == 127:
                n = struct.unpack(">Q", self._read_exact(8))[0]
            mask = self._read_exact(4) if masked else None
            data = self._read_exact(n) if n else b""
            if mask:
                data = bytes(b ^ mask[i % 4] for i, b in enumerate(data))
            if opcode == 0x9:  # ping -> pong
                self._send_frame(0xA, data)
                continue
            if opcode == 0x8:  # close
                raise ConnectionError("WebSocket closed by Chrome")
            payload += data
            if fin:
                return payload.decode("utf-8", "replace")

    def close(self):
        try:
            self._send_frame(0x8)
        except Exception:
            pass
        try:
            self.sock.close()
        except Exception:
            pass


# ---------------------------------------------------------------------------
# CDP session
# ---------------------------------------------------------------------------

class CDP:
    def __init__(self, ws):
        self.ws = ws
        self._id = 0
        self.events = {}  # method -> count of times seen

    def call(self, method, params=None, timeout=30):
        self._id += 1
        mid = self._id
        self.ws.sock.settimeout(timeout)
        self.ws.send_text(json.dumps({"id": mid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(self.ws.recv_msg())
            if "method" in msg:
                self.events[msg["method"]] = self.events.get(msg["method"], 0) + 1
                continue
            if msg.get("id") == mid:
                if "error" in msg:
                    raise RuntimeError(f"{method}: {msg['error'].get('message')}")
                return msg.get("result", {})

    def wait_event(self, method, timeout=15):
        """Wait until an event arrives (or was already seen)."""
        if self.events.get(method):
            return True
        deadline = time.time() + timeout
        self.ws.sock.settimeout(max(1, timeout))
        while time.time() < deadline:
            try:
                msg = json.loads(self.ws.recv_msg())
            except (socket.timeout, TimeoutError):
                break
            if "method" in msg:
                self.events[msg["method"]] = self.events.get(msg["method"], 0) + 1
                if msg["method"] == method:
                    return True
        return False

    def evaluate(self, expression, timeout=30):
        r = self.call(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True, "awaitPromise": True},
            timeout=timeout,
        )
        res = r.get("result", {})
        if res.get("subtype") == "error" or "exceptionDetails" in r:
            desc = res.get("description") or str(r.get("exceptionDetails"))[:300]
            raise RuntimeError(f"page script error: {desc}")
        return res.get("value")


# ---------------------------------------------------------------------------
# Finding and launching the installed Chrome
# ---------------------------------------------------------------------------

def find_chrome():
    env = os.environ.get("CHROME_PATH", "").strip()
    if env:
        return env
    candidates = []
    if sys.platform == "darwin":
        candidates += [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            str(Path.home() / "Applications/Google Chrome.app/Contents/MacOS/Google Chrome"),
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
        ]
    elif sys.platform.startswith("win"):
        for root in (os.environ.get("PROGRAMFILES", ""), os.environ.get("PROGRAMFILES(X86)", ""),
                     os.environ.get("LOCALAPPDATA", "")):
            if root:
                candidates.append(str(Path(root) / "Google/Chrome/Application/chrome.exe"))
    for name in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome"):
        p = shutil.which(name)
        if p:
            candidates.append(p)
    # Playwright's cache, if a previous install left one behind (dev machines).
    cache = Path.home() / ".cache" / "ms-playwright"
    if cache.exists():
        for pat in ("chromium-*/chrome-linux/chrome", "chromium-*/chrome-linux64/chrome",
                    "chromium_headless_shell-*/chrome-linux/headless_shell",
                    "chromium_headless_shell-*/chrome-headless-shell-linux64/chrome-headless-shell"):
            candidates += [str(p) for p in sorted(cache.glob(pat))]
    for c in candidates:
        if c and Path(c).exists():
            return c
    raise FileNotFoundError(
        "Google Chrome was not found on this machine. Install Google Chrome "
        "(free, from google.com/chrome) or set CHROME_PATH to the browser binary."
    )


def _free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def _http_json(port, path, method="GET", timeout=5):
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode())


def _env_proxy_args():
    raw = (
        os.environ.get("HTTPS_PROXY") or os.environ.get("https_proxy")
        or os.environ.get("HTTP_PROXY") or os.environ.get("http_proxy") or ""
    ).strip()
    if not raw:
        return []
    u = urlparse(raw)
    server = f"{u.scheme}://{u.hostname}:{u.port or 80}"
    args = [f"--proxy-server={server}"]
    bypass = os.environ.get("NO_PROXY") or os.environ.get("no_proxy") or ""
    if bypass:
        args.append("--proxy-bypass-list=" + bypass.replace("[", "").replace("]", ""))
    return args


class Chrome:
    """One launched Chrome instance + one CDP page session."""

    def __init__(self, headless=True):
        self.proc = None
        self.cdp = None
        self.port = _free_port()
        chrome = find_chrome()
        args = [
            chrome,
            f"--remote-debugging-port={self.port}",
            "--remote-debugging-address=127.0.0.1",
            f"--user-data-dir={PROFILE}",
            "--no-first-run",
            "--no-default-browser-check",
            "--window-size=1280,860",
        ]
        if headless:
            args.append("--headless=new")
        if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
            args.append("--no-sandbox")  # Chrome refuses to run as root otherwise (servers)
        args += _env_proxy_args()
        PROFILE.mkdir(parents=True, exist_ok=True)
        self.proc = subprocess.Popen(
            args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL
        )
        try:
            self._wait_ready()
            target = None
            for method in ("PUT", "GET"):
                try:
                    target = _http_json(self.port, "/json/new?about:blank", method=method)
                    break
                except Exception:
                    continue
            if not target or "webSocketDebuggerUrl" not in target:
                raise RuntimeError("Chrome did not hand back a page target")
            self.cdp = CDP(WebSocket(target["webSocketDebuggerUrl"]))
            self.cdp.call("Page.enable")
            self.cdp.call("Runtime.enable")
            self.cdp.call(
                "Emulation.setDeviceMetricsOverride",
                {"width": 1280, "height": 800, "deviceScaleFactor": 1, "mobile": False},
            )
        except Exception:
            self.close()
            raise

    def _wait_ready(self, timeout=30):
        deadline = time.time() + timeout
        while time.time() < deadline:
            if self.proc.poll() is not None:
                raise RuntimeError(f"Chrome exited immediately (code {self.proc.returncode})")
            try:
                _http_json(self.port, "/json/version", timeout=2)
                return
            except Exception:
                time.sleep(0.3)
        raise RuntimeError("Chrome did not open its debugging port in time")

    def close(self):
        if self.cdp:
            try:
                self.cdp.call("Browser.close", timeout=5)
            except Exception:
                pass
            try:
                self.cdp.ws.close()
            except Exception:
                pass
            self.cdp = None
        if self.proc:
            try:
                self.proc.wait(timeout=5)
            except Exception:
                self.proc.terminate()
                try:
                    self.proc.wait(timeout=3)
                except Exception:
                    self.proc.kill()
            self.proc = None


# ---------------------------------------------------------------------------
# Steps
# ---------------------------------------------------------------------------

def _mouse_click(cdp, x, y):
    for typ, extra in (("mouseMoved", {}), ("mousePressed", {"button": "left", "clickCount": 1}),
                       ("mouseReleased", {"button": "left", "clickCount": 1})):
        cdp.call("Input.dispatchMouseEvent", {"type": typ, "x": x, "y": y, **extra})


def _point_for_selector(cdp, selector):
    rect = cdp.evaluate(
        "(() => { const el = document.querySelector(%s); if (!el) return null;"
        " el.scrollIntoView({block:'center', inline:'center'});"
        " const r = el.getBoundingClientRect();"
        " return {x: r.left + r.width/2, y: r.top + r.height/2, w: r.width, h: r.height}; })()"
        % json.dumps(selector)
    )
    if rect is None:
        raise RuntimeError(f"no element matches selector: {selector}")
    return rect


def _click_selector(cdp, selector):
    rect = _point_for_selector(cdp, selector)
    if rect["w"] and rect["h"]:
        _mouse_click(cdp, rect["x"], rect["y"])
    else:  # hidden / zero-size: fall back to a script click
        cdp.evaluate("document.querySelector(%s).click()" % json.dumps(selector))
    time.sleep(0.3)


def _click_text(cdp, text):
    rect = cdp.evaluate(
        "(() => { const t = %s;"
        " const els = Array.from(document.querySelectorAll("
        "   'a,button,[role=\"button\"],input[type=\"submit\"],input[type=\"button\"],li,span,div'));"
        " let best = null, bestLen = 1e9;"
        " for (const el of els) { const txt = (el.innerText || el.value || '').trim();"
        "   if (txt && (txt === t || txt.includes(t)) && txt.length < bestLen) {"
        "     const r = el.getBoundingClientRect();"
        "     if (r.width && r.height) { best = el; bestLen = txt.length; } } }"
        " if (!best) return null;"
        " best.scrollIntoView({block:'center'});"
        " const r = best.getBoundingClientRect();"
        " return {x: r.left + r.width/2, y: r.top + r.height/2}; })()" % json.dumps(text)
    )
    if rect is None:
        raise RuntimeError(f"no visible element with text: {text!r}")
    _mouse_click(cdp, rect["x"], rect["y"])
    time.sleep(0.3)


_KEYMAP = {
    "Enter": ("Enter", "Enter", 13), "Tab": ("Tab", "Tab", 9),
    "Escape": ("Escape", "Escape", 27), "Backspace": ("Backspace", "Backspace", 8),
    "Delete": ("Delete", "Delete", 46), " ": (" ", "Space", 32), "Space": (" ", "Space", 32),
    "ArrowDown": ("ArrowDown", "ArrowDown", 40), "ArrowUp": ("ArrowUp", "ArrowUp", 38),
    "ArrowLeft": ("ArrowLeft", "ArrowLeft", 37), "ArrowRight": ("ArrowRight", "ArrowRight", 39),
    "Home": ("Home", "Home", 36), "End": ("End", "End", 35),
    "PageDown": ("PageDown", "PageDown", 34), "PageUp": ("PageUp", "PageUp", 33),
}


def _press_key(cdp, key):
    if len(key) == 1 and key not in _KEYMAP:
        spec = (key, "Key" + key.upper() if key.isalpha() else "", ord(key))
        text = key
    else:
        spec = _KEYMAP.get(key, (key, key, 0))
        text = spec[0] if len(spec[0]) == 1 else None
    k, code, vk = spec
    down = {"type": "keyDown", "key": k, "code": code, "windowsVirtualKeyCode": vk,
            "nativeVirtualKeyCode": vk}
    if text:
        down["text"] = text
    cdp.call("Input.dispatchKeyEvent", down)
    up = dict(down)
    up["type"] = "keyUp"
    up.pop("text", None)
    cdp.call("Input.dispatchKeyEvent", up)


def _wait_load(cdp, timeout=45):
    cdp.events.pop("Page.loadEventFired", None)
    return cdp.wait_event("Page.loadEventFired", timeout=timeout)


def _step(cdp, step, run_dir, log):
    action = step.get("action")
    entry = {"action": action, "ok": True}

    if action == "goto":
        cdp.events.pop("Page.loadEventFired", None)
        r = cdp.call("Page.navigate", {"url": step["url"]}, timeout=20)
        if r.get("errorText"):
            raise RuntimeError(f"navigation failed: {r['errorText']}")
        _wait_load(cdp, timeout=45)
        entry["url"] = cdp.evaluate("location.href")
    elif action == "click":
        if step.get("selector"):
            _click_selector(cdp, step["selector"])
        else:
            _click_text(cdp, step["text"])
    elif action == "type":
        _click_selector(cdp, step["selector"])
        cdp.evaluate(
            "(() => { const el = document.querySelector(%s); if (el) { el.focus();"
            " if (el.select) el.select(); } })()" % json.dumps(step["selector"])
        )
        _press_key(cdp, "Backspace")
        cdp.call("Input.insertText", {"text": step["text"]})
        time.sleep(0.2)
    elif action == "press":
        _press_key(cdp, step.get("key", "Enter"))
    elif action == "wait":
        if step.get("selector"):
            deadline = time.time() + 20
            found = False
            while time.time() < deadline:
                if cdp.evaluate("!!document.querySelector(%s)" % json.dumps(step["selector"])):
                    found = True
                    break
                time.sleep(0.25)
            if not found:
                raise RuntimeError(f"selector never appeared: {step['selector']}")
        else:
            time.sleep(int(step.get("ms", 1000)) / 1000)
    elif action == "scroll":
        cdp.evaluate("window.scrollBy(0, %d)" % int(step.get("pixels", 600)))
        time.sleep(0.4)
    elif action == "screenshot":
        name = step.get("name", f"shot-{len(log)}.png")
        r = cdp.call("Page.captureScreenshot", {"format": "png", "fromSurface": True}, timeout=30)
        (run_dir / name).write_bytes(base64.b64decode(r["data"]))
        entry["screenshot"] = name
    elif action == "download":
        if step.get("selector"):
            src = cdp.evaluate(
                "(() => { const el = document.querySelector(%s); if (!el) return null;"
                " return el.currentSrc || el.src || el.href || null; })()"
                % json.dumps(step["selector"])
            )
            if not src:
                raise RuntimeError(f"no downloadable file at selector: {step['selector']}")
        else:
            src = step["url"]
        data = cdp.evaluate(
            "(async () => { const resp = await fetch(%s);"
            " if (!resp.ok) throw new Error('HTTP ' + resp.status);"
            " const buf = await resp.arrayBuffer(); const bytes = new Uint8Array(buf);"
            " let bin = ''; const CH = 0x8000;"
            " for (let i = 0; i < bytes.length; i += CH)"
            "   bin += String.fromCharCode.apply(null, bytes.subarray(i, i + CH));"
            " return {b64: btoa(bin), type: resp.headers.get('content-type') || ''}; })()"
            % json.dumps(src),
            timeout=60,
        )
        raw = base64.b64decode(data["b64"])
        name = step.get("name")
        if not name:
            name = Path(urlparse(src).path).name or "download"
            if "." not in name:
                ext = {"image/png": ".png", "image/jpeg": ".jpg", "image/gif": ".gif",
                       "image/webp": ".webp", "application/pdf": ".pdf"}.get(data.get("type", ""), ".bin")
                name += ext
        name = Path(name).name  # never let a step write outside the run folder
        (run_dir / name).write_bytes(raw)
        entry["download"] = name
        entry["bytes"] = len(raw)
        entry["source"] = src
    elif action == "extract":
        data = {
            "title": cdp.evaluate("document.title"),
            "url": cdp.evaluate("location.href"),
        }
        sel = json.dumps(step["selector"]) if step.get("selector") else "null"
        data["text"] = (cdp.evaluate(
            "(() => { const s = %s; const el = s ? document.querySelector(s) : document.body;"
            " return el ? (el.innerText || '') : ''; })()" % sel
        ) or "")[:8000]
        entry["extract"] = data
    elif action == "reload":
        cdp.events.pop("Page.loadEventFired", None)
        cdp.call("Page.reload", {})
        _wait_load(cdp, timeout=45)
    elif action == "back":
        cdp.events.pop("Page.loadEventFired", None)
        cdp.evaluate("history.back()")
        _wait_load(cdp, timeout=20)
    else:
        raise ValueError(f"Unknown action: {action}")

    log.append(entry)
    return entry


def run_task(task, run_id=None, headless=True):
    run_id = run_id or time.strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    run_dir = RUNS / run_id
    run_dir.mkdir(parents=True, exist_ok=True)

    result = {
        "run_id": run_id,
        "name": task.get("name", "unnamed task"),
        "goal": task.get("goal", ""),
        "status": "running",
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "log": [],
    }

    chrome = None
    try:
        chrome = Chrome(headless=headless)
        cdp = chrome.cdp
        for step in task.get("steps", []):
            try:
                _step(cdp, step, run_dir, result["log"])
            except Exception as e:
                result["log"].append(
                    {"action": step.get("action"), "ok": False, "error": str(e)}
                )
                result["status"] = "failed"
                break
        else:
            result["status"] = "done"
        try:
            r = cdp.call("Page.captureScreenshot", {"format": "png", "fromSurface": True}, timeout=15)
            (run_dir / "final.png").write_bytes(base64.b64decode(r["data"]))
            result["final_screenshot"] = "final.png"
        except Exception:
            pass
    except Exception:
        result["status"] = "failed"
        result["error"] = traceback.format_exc()
    finally:
        if chrome:
            chrome.close()

    result["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    (run_dir / "log.json").write_text(json.dumps(result, indent=2))
    return result


if __name__ == "__main__":
    task_file = Path(sys.argv[1])
    task = json.loads(task_file.read_text())
    print(json.dumps(run_task(task), indent=2))
