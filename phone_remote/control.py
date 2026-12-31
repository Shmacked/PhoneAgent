"""Local control page. Bound to 127.0.0.1 and requires the startup token."""
from __future__ import annotations

import json
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import cv2

from .frames import FrameSource
from .paths import REMOTE, load_config
from .pointer import mark_pointer, pointer_mark, pointer_note
from .session import clear_session, write_session

PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>PhoneAgent</title>
<style>
  :root {
    --bg: #090b10;
    --panel: #121722;
    --panel-2: #1a2130;
    --line: #2c3648;
    --text: #f3f6fb;
    --muted: #93a0b5;
    --accent: #e0a15a;
    --accent-2: #f3c98d;
    --good: #7dcea0;
    --shadow: 0 22px 60px rgba(0,0,0,.45);
  }
  * { box-sizing: border-box; }
  html, body { height: 100%; }
  body {
    margin: 0;
    display: flex;
    flex-direction: column;
    overflow: hidden;
    color: var(--text);
    font: 14px/1.45 "Segoe UI", "Avenir Next", sans-serif;
    background:
      radial-gradient(900px 420px at 8% -20%, rgba(224,161,90,.16), transparent 58%),
      radial-gradient(700px 380px at 100% 0%, rgba(88,132,214,.12), transparent 52%),
      var(--bg);
  }
  header {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 16px;
    padding: 14px 18px 10px;
    flex: 0 0 auto;
  }
  .brand { display: flex; align-items: center; gap: 12px; }
  .mark {
    width: 12px;
    height: 12px;
    border-radius: 50%;
    background: var(--accent);
    box-shadow: 0 0 0 7px rgba(224,161,90,.16);
  }
  .brand strong { display: block; font-size: 18px; letter-spacing: .01em; }
  .brand span { color: var(--muted); font-size: 12px; }
  .pills { display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
  .pill {
    padding: 5px 10px;
    border-radius: 999px;
    border: 1px solid var(--line);
    background: rgba(18,23,34,.8);
    color: var(--muted);
    font-size: 12px;
  }
  .pill.on { color: var(--good); border-color: #2f5a45; }
  main {
    flex: 1;
    min-height: 0;
    display: grid;
    grid-template-columns: minmax(0, 1fr) 268px;
    gap: 14px;
    padding: 0 16px 16px;
  }
  .stage {
    min-width: 0;
    min-height: 0;
    display: grid;
    grid-template-columns: 1fr;
    gap: 14px;
  }
  .view-toggle {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 6px;
    width: min(280px, 100%);
  }
  .view-toggle button {
    width: auto;
    margin-top: 0;
    padding: 6px 10px;
    font-size: 12.5px;
  }
  .view-toggle button.on {
    background: #2a3346;
    border-color: #5b6b86;
    color: var(--text);
  }
  .feed {
    min-width: 0;
    min-height: 0;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 8px;
  }
  .feed span {
    color: var(--muted);
    font-size: 11px;
    letter-spacing: .06em;
    text-transform: uppercase;
  }
  .bezel {
    flex: 1;
    min-width: 0;
    min-height: 0;
    width: fit-content;
    max-width: 100%;
    max-height: 100%;
    padding: 9px;
    border-radius: 32px;
    background:
      linear-gradient(180deg, #3a4356, #171c27 42%, #10141c);
    box-shadow: var(--shadow), inset 0 1px 0 rgba(255,255,255,.12);
    border: 1px solid #465066;
    display: flex;
    align-items: center;
    justify-content: center;
  }
  .bezel.landscape {
    flex: 0 1 auto;
    width: 100%;
    height: fit-content;
  }
  img {
    height: 100%;
    width: auto;
    max-width: 100%;
    max-height: 100%;
    aspect-ratio: 498 / 1080;
    object-fit: contain;
    background: #000;
    display: block;
    border-radius: 24px;
    -webkit-user-drag: none;
    user-select: none;
  }
  img.landscape {
    width: 100%;
    height: auto;
  }
  #frame { cursor: crosshair; touch-action: none; }
  #frame:hover { outline: 2px solid var(--accent); outline-offset: 4px; }
  aside {
    min-height: 0;
    overflow: auto;
    padding: 12px;
    border-radius: 20px;
    background: color-mix(in srgb, var(--panel) 90%, white 3%);
    border: 1px solid var(--line);
    box-shadow: var(--shadow);
  }
  .group { margin-top: 10px; }
  .group h2 {
    margin: 0 0 8px;
    color: var(--muted);
    font-size: 11px;
    font-weight: 650;
    letter-spacing: .08em;
    text-transform: uppercase;
  }
  button, textarea, input {
    width: 100%;
    margin-top: 8px;
    border: 1px solid var(--line);
    border-radius: 10px;
    background: var(--panel-2);
    color: var(--text);
    font: inherit;
  }
  textarea, input { padding: 9px 10px; }
  textarea { height: 58px; resize: vertical; }
  button {
    padding: 8px 10px;
    cursor: pointer;
    transition: background .15s ease, border-color .15s ease, transform .05s ease;
  }
  button:hover { background: #252d3d; border-color: #3d4a61; }
  button:active { transform: translateY(1px); }
  #go {
    background: linear-gradient(180deg, var(--accent-2), var(--accent));
    color: #1b140c;
    border-color: #c9893f;
    font-weight: 650;
  }
  #go:hover { filter: brightness(1.05); }
  #mute { border-color: #4a3b2a; }
  #status {
    white-space: pre-wrap;
    color: var(--muted);
    font: 11.5px/1.45 ui-monospace, "Cascadia Mono", Consolas, monospace;
    padding: 10px;
    border-radius: 12px;
    background: #0d1118;
    border: 1px solid var(--line);
    max-height: 78px;
    overflow: auto;
  }
  .row { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
  .row button { margin-top: 8px; }
  .keys { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }
  .keys button { margin-top: 0; font-size: 12.5px; padding: 7px 8px; }
  @media (max-width: 860px) {
    body { overflow: auto; }
    main {
      grid-template-columns: 1fr;
      height: auto;
    }
    .stage { min-height: 58vh; }
    aside { overflow: visible; }
  }
</style>
</head>
<body>
<header>
  <div class="brand">
    <div class="mark" aria-hidden="true"></div>
    <div>
      <strong>PhoneAgent</strong>
      <span>Live iPhone control</span>
    </div>
  </div>
  <div class="pills">
    <span class="pill" id="pill-mouse">mouse</span>
    <span class="pill" id="pill-audio">audio</span>
    <span class="pill" id="pill-frame">picture</span>
  </div>
</header>
<main>
  <section class="stage">
    <div class="feed">
      <div class="view-toggle" role="tablist" aria-label="Phone view">
        <button type="button" id="view-phone" class="on" role="tab" aria-selected="true">Phone</button>
        <button type="button" id="view-model" role="tab" aria-selected="false">Model</button>
      </div>
      <span id="feed-caption">Phone — click, hold, then type</span>
      <div class="bezel">
        <img id="frame" alt="phone" draggable="false" tabindex="0">
      </div>
    </div>
  </section>
  <aside>
    <div id="status">starting</div>
    <div class="group">
      <h2>Model</h2>
      <textarea id="task" placeholder="Tell the model what to do"></textarea>
      <button id="go">Run task</button>
    </div>
    <div class="group">
      <h2>Phone</h2>
      <div class="row">
        <button id="leave">Leave app</button>
        <button id="home">Home pointer</button>
      </div>
      <button id="mute">Mute audio</button>
      <input id="app" placeholder="Open app, e.g. Settings">
      <button id="open">Open app</button>
      <input id="typed" placeholder="Type on the phone">
      <button id="sendtype">Type</button>
    </div>
    <div class="group">
      <h2>Shortcuts</h2>
      <div class="keys">
        <button data-key="spotlight">Spotlight</button>
        <button data-key="switcher">App switcher</button>
        <button data-key="escape">Escape</button>
        <button data-key="enter">Enter</button>
        <button data-key="copy">Copy</button>
        <button data-key="paste">Paste</button>
        <button data-key="select-all">Select all</button>
        <button data-key="undo">Undo</button>
        <button data-key="find">Find</button>
        <button data-key="reload">Reload</button>
      </div>
    </div>
  </aside>
</main>
<script>
const token = new URLSearchParams(location.search).get("token") || "";
const frame = document.getElementById("frame");
const status = document.getElementById("status");
const feedCaption = document.getElementById("feed-caption");
let showingModel = false;
const query = "?token=" + encodeURIComponent(token);
function headers() { return {"X-PhoneAgent-Token": token, "Content-Type": "application/json"}; }
function syncFeedShape() {
  const w = frame.naturalWidth;
  const h = frame.naturalHeight;
  if (!w || !h) return;
  const ratio = w + " / " + h;
  const landscape = w > h;
  frame.style.aspectRatio = ratio;
  frame.classList.toggle("landscape", landscape);
  frame.parentElement.classList.toggle("landscape", landscape);
}
function startStream(path) {
  frame.src = path + query;
  frame.onload = syncFeedShape;
  frame.onerror = () => {
    status.textContent = "waiting for the phone picture";
    setTimeout(() => { frame.src = path + query + "&t=" + Date.now(); }, 500);
  };
}
function showView(model) {
  model = !!model;
  if (showingModel === model && frame.getAttribute("src")) return;
  showingModel = model;
  document.getElementById("view-phone").classList.toggle("on", !showingModel);
  document.getElementById("view-model").classList.toggle("on", showingModel);
  document.getElementById("view-phone").setAttribute("aria-selected", showingModel ? "false" : "true");
  document.getElementById("view-model").setAttribute("aria-selected", showingModel ? "true" : "false");
  feedCaption.textContent = showingModel ? "Model — pointer ring" : "Phone — click, hold, then type";
  frame.alt = showingModel ? "model view" : "phone";
  startStream(showingModel ? "/llm.mjpg" : "/frame.mjpg");
}
async function refreshStatus() {
  try {
    const res = await fetch("/status" + query);
    status.textContent = res.ok ? await res.text() : "unauthorized";
    const mute = document.getElementById("mute");
    if (status.textContent.includes("audio: muted")) mute.textContent = "Unmute audio";
    else if (status.textContent.includes("audio: on")) mute.textContent = "Mute audio";
    const mousePill = document.getElementById("pill-mouse");
    const audioPill = document.getElementById("pill-audio");
    const framePill = document.getElementById("pill-frame");
    mousePill.textContent = status.textContent.includes("mouse: connected") ? "mouse connected" : "mouse waiting";
    mousePill.classList.toggle("on", status.textContent.includes("mouse: connected"));
    audioPill.textContent = status.textContent.includes("audio: muted") ? "audio muted" : status.textContent.includes("audio: on") ? "audio on" : "audio waiting";
    audioPill.classList.toggle("on", status.textContent.includes("audio: on"));
    framePill.textContent = status.textContent.includes("frame: memory") ? "picture live" : "picture waiting";
    framePill.classList.toggle("on", status.textContent.includes("frame: memory"));
    syncFeedShape();
  } catch (err) {
    status.textContent = "waiting for the phone picture";
  }
}
function pointOnPhone(ev) {
  const box = frame.getBoundingClientRect();
  return {
    x: Math.min(1, Math.max(0, (ev.clientX - box.left) / box.width)),
    y: Math.min(1, Math.max(0, (ev.clientY - box.top) / box.height)),
  };
}
let gesture = null;
let holdTimer = null;
let phoneQueue = Promise.resolve();
function sendPhone(path, body) {
  const run = phoneQueue.then(() => fetch(path, {method: "POST", headers: headers(), body: JSON.stringify(body)}));
  phoneQueue = run.catch(() => {});
  return run;
}
const SPECIAL_KEYS = {
  Enter: "enter",
  Backspace: "backspace",
  Escape: "escape",
  Tab: "tab",
  Delete: "delete",
  ArrowLeft: "left",
  ArrowRight: "right",
  ArrowUp: "up",
  ArrowDown: "down",
};
function phoneHasKeyboard() {
  const active = document.activeElement;
  if (active && (active.tagName === "INPUT" || active.tagName === "TEXTAREA")) return false;
  return active === frame;
}
function chordName(ev) {
  const parts = [];
  if (ev.ctrlKey || ev.metaKey) parts.push("command");
  if (ev.altKey) parts.push("option");
  const special = SPECIAL_KEYS[ev.key];
  if (special) {
    if (ev.shiftKey) parts.push("shift");
    parts.push(special);
    return parts.join("-");
  }
  if (ev.key.length === 1) {
    if (!parts.length) return null;
    if (ev.shiftKey) parts.push("shift");
    parts.push(ev.key === " " ? "space" : ev.key.toLowerCase());
    return parts.join("-");
  }
  return undefined;
}
frame.addEventListener("dragstart", (ev) => ev.preventDefault());
document.getElementById("view-phone").onclick = () => showView(false);
document.getElementById("view-model").onclick = () => showView(true);
let phoneHovered = false;
function sendFocus(on) {
  fetch("/focus", {method: "POST", headers: headers(), body: JSON.stringify({on: !!on})}).catch(() => {});
}
function setPhoneHovered(on) {
  on = !!on;
  if (on === phoneHovered) return;
  phoneHovered = on;
  sendFocus(on);
}
function syncPhoneHover() {
  setPhoneHovered(frame.matches(":hover"));
}
frame.addEventListener("pointerenter", () => setPhoneHovered(true));
frame.addEventListener("pointerleave", () => setPhoneHovered(false));
frame.addEventListener("pointermove", syncPhoneHover);
window.addEventListener("blur", () => setPhoneHovered(false));
document.addEventListener("visibilitychange", () => {
  if (document.hidden) setPhoneHovered(false);
  else syncPhoneHover();
});
syncPhoneHover();
frame.addEventListener("pointerdown", (ev) => {
  if (ev.button !== 0) return;
  ev.preventDefault();
  frame.focus();
  frame.setPointerCapture(ev.pointerId);
  const p = pointOnPhone(ev);
  gesture = {x0: p.x, y0: p.y, x1: p.x, y1: p.y, t0: performance.now(), moved: false};
  sendPhone("/touch", {x: p.x, y: p.y, tip: 1});
  if (holdTimer) clearInterval(holdTimer);
  holdTimer = setInterval(() => {
    if (!gesture) return;
    sendPhone("/touch", {x: gesture.x1, y: gesture.y1, tip: 1});
  }, 80);
});
let hoverPoint = null;
let hoverBusy = false;
function sendHover() {
  if (hoverBusy || !hoverPoint || gesture) return;
  const p = hoverPoint;
  hoverPoint = null;
  hoverBusy = true;
  fetch("/hover", {method: "POST", headers: headers(), body: JSON.stringify(p)})
    .catch(() => {})
    .finally(() => {
      hoverBusy = false;
      if (hoverPoint) sendHover();
    });
}
frame.addEventListener("pointermove", (ev) => {
  const p = pointOnPhone(ev);
  if (!gesture) {
    hoverPoint = p;
    sendHover();
    return;
  }
  gesture.x1 = p.x;
  gesture.y1 = p.y;
  if (Math.hypot(gesture.x1 - gesture.x0, gesture.y1 - gesture.y0) > 0.02) gesture.moved = true;
  if (gesture.moved) sendPhone("/touch", {x: p.x, y: p.y, tip: 1});
});
async function finishGesture() {
  if (holdTimer) {
    clearInterval(holdTimer);
    holdTimer = null;
  }
  if (!gesture) return;
  gesture = null;
  await sendPhone("/lift", {});
}
document.addEventListener("keydown", (ev) => {
  if (!phoneHasKeyboard() || ev.isComposing) return;
  if (ev.key === "Shift" || ev.key === "Control" || ev.key === "Alt" || ev.key === "Meta") return;
  const chord = chordName(ev);
  if (chord === undefined) return;
  ev.preventDefault();
  if (chord === null) sendPhone("/type", {text: ev.key});
  else sendPhone("/key", {name: chord});
});
frame.addEventListener("pointerup", finishGesture);
frame.addEventListener("pointercancel", finishGesture);
document.getElementById("go").onclick = async () => {
  const instruction = document.getElementById("task").value;
  await fetch("/do", {method: "POST", headers: headers(), body: JSON.stringify({instruction})});
};
document.getElementById("leave").onclick = async () => {
  await fetch("/leave", {method: "POST", headers: headers(), body: "{}"});
};
document.getElementById("home").onclick = async () => {
  await fetch("/home", {method: "POST", headers: headers(), body: "{}"});
};
document.getElementById("mute").onclick = async () => {
  const res = await fetch("/mute", {method: "POST", headers: headers(), body: "{}"});
  const text = await res.text();
  if (!res.ok) return;
  document.getElementById("mute").textContent = text === "muted" ? "Unmute audio" : "Mute audio";
};
document.getElementById("open").onclick = async () => {
  const name = document.getElementById("app").value;
  await fetch("/open", {method: "POST", headers: headers(), body: JSON.stringify({name})});
};
document.getElementById("sendtype").onclick = async () => {
  const text = document.getElementById("typed").value;
  await fetch("/type", {method: "POST", headers: headers(), body: JSON.stringify({text})});
};
document.querySelectorAll("[data-key]").forEach((btn) => {
  btn.onclick = async () => {
    await fetch("/key", {method: "POST", headers: headers(), body: JSON.stringify({name: btn.dataset.key})});
  };
});
showView(false);
refreshStatus();
setInterval(refreshStatus, 500);
setInterval(syncFeedShape, 200);
</script>
</body>
</html>
"""


class ControlServer:
    def __init__(self, agent, frames: FrameSource, port: int | None = None):
        cfg = load_config()
        self.agent = agent
        self.frames = frames
        self._publish_url = port is None
        self.port = int(port or cfg.get("control_port") or 8765)
        self.token = secrets.token_urlsafe(18)
        self.httpd: ThreadingHTTPServer | None = None
        self.task_note = ""
        self._busy = threading.Lock()
        self._jpeg_lock = threading.Lock()
        self._jpeg: dict[tuple, bytes] = {}
        self._settle_gen = 0
        self.phone_focused = False

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/?token={self.token}"

    def start(self) -> None:
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def _token_ok(self) -> bool:
                query = parse_qs(urlparse(self.path).query)
                got = self.headers.get("X-PhoneAgent-Token") or (query.get("token") or [""])[0]
                return secrets.compare_digest(got, server.token)

            def _send(self, code: int, body: bytes, content_type: str) -> None:
                self.send_response(code)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                path = urlparse(self.path).path
                if not self._token_ok():
                    self._send(401, b"unauthorized", "text/plain")
                    return
                if path == "/":
                    self._send(200, PAGE.encode("utf-8"), "text/html; charset=utf-8")
                    return
                if path in ("/frame.jpg", "/llm.jpg"):
                    jpg = server.jpeg_bytes(path == "/llm.jpg")
                    if jpg is None:
                        self._send(503, b"no frame", "text/plain")
                        return
                    self._send(200, jpg, "image/jpeg")
                    return
                if path in ("/frame.mjpg", "/llm.mjpg"):
                    self._stream_mjpeg(path == "/llm.mjpg")
                    return
                if path == "/status":
                    self._send(200, server.status_text().encode("utf-8"), "text/plain; charset=utf-8")
                    return
                if path in ("/shot.png", "/shot.jpg"):
                    shot = server.shot_bytes(path.endswith(".png"))
                    if shot is None:
                        self._send(503, b"no frame", "text/plain")
                        return
                    self._send(200, shot, "image/png" if path.endswith(".png") else "image/jpeg")
                    return
                self._send(404, b"missing", "text/plain")

            def _stream_mjpeg(self, marked: bool) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=phoneagent")
                self.send_header("Cache-Control", "no-store, no-cache")
                self.send_header("Pragma", "no-cache")
                self.end_headers()
                last = None
                try:
                    while True:
                        frame = server.frames.latest()
                        show_ring = marked and server.phone_focused
                        mark = pointer_mark(server.agent.mouse) if show_ring else None
                        key = None if frame is None else (frame.number, mark, show_ring)
                        if key is None or key == last:
                            time.sleep(0.008)
                            continue
                        jpg = server.jpeg_bytes(marked)
                        if jpg is None:
                            time.sleep(0.008)
                            continue
                        self.wfile.write(
                            b"--phoneagent\r\n"
                            b"Content-Type: image/jpeg\r\n"
                            b"Content-Length: " + str(len(jpg)).encode("ascii") + b"\r\n\r\n"
                        )
                        self.wfile.write(jpg)
                        self.wfile.write(b"\r\n")
                        self.wfile.flush()
                        last = key
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, TimeoutError):
                    return

            def do_POST(self):
                path = urlparse(self.path).path
                if not self._token_ok():
                    self._send(401, b"unauthorized", "text/plain")
                    return
                length = int(self.headers.get("Content-Length") or 0)
                raw = self.rfile.read(length) if length else b"{}"
                try:
                    data = json.loads(raw.decode("utf-8") or "{}")
                except json.JSONDecodeError:
                    self._send(400, b"bad json", "text/plain")
                    return
                try:
                    message = server.handle_post(path, data)
                except Exception as e:
                    self._send(500, str(e).encode("utf-8"), "text/plain")
                    return
                self._send(200, message.encode("utf-8"), "text/plain; charset=utf-8")

        self.httpd = ThreadingHTTPServer(("127.0.0.1", self.port), Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        if self._publish_url:
            REMOTE.mkdir(parents=True, exist_ok=True)
            (REMOTE / "control.url").write_text(self.url + "\n", encoding="utf-8")
            write_session(self.url)

    def stop(self) -> None:
        if self.httpd:
            self.httpd.shutdown()
        if self._publish_url:
            clear_session()

    def jpeg_bytes(self, marked: bool) -> bytes | None:
        """Encode the latest frame once, and reuse it until the picture or ring changes."""
        frame = self.frames.latest()
        if frame is None:
            return None
        show_ring = marked and self.phone_focused
        mark = pointer_mark(self.agent.mouse) if show_ring else None
        key = ("llm" if marked else "phone", frame.number, mark, show_ring)
        with self._jpeg_lock:
            cached = self._jpeg.get(key)
            if cached is not None:
                return cached
        image = mark_pointer(frame.image, mark) if show_ring else frame.image
        ok, buf = cv2.imencode(".jpg", image, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        if not ok:
            return None
        data = buf.tobytes()
        with self._jpeg_lock:
            self._jpeg[key] = data
            if len(self._jpeg) > 16:
                for old in list(self._jpeg)[:-8]:
                    self._jpeg.pop(old, None)
        return data

    def status_text(self) -> str:
        frame = self.frames.latest()
        cfg = load_config()
        llm = cfg.get("llm") or {}
        lines = [
            f"mouse: {self.agent.mouse.status()}",
            f"problem: {self.agent.mouse.problem() or 'none'}",
            f"frame: {frame.source + ' #' + str(frame.number) if frame else 'none'}",
            f"model: {llm.get('base_url') or ''}",
            pointer_note(pointer_mark(self.agent.mouse)),
            self._audio_line(),
        ]
        if llm.get("allow_remote"):
            lines.append("remote model: pictures leave this PC")
        if self.task_note:
            lines.append(self.task_note)
        return "\n".join(lines)

    def _audio_line(self) -> str:
        from .audio import AudioError, muted

        try:
            return "audio: muted" if muted() else "audio: on"
        except AudioError:
            return "audio: none"

    def shot_bytes(self, png: bool) -> bytes | None:
        frame = self.frames.latest()
        if frame is None:
            return None
        ext = ".png" if png else ".jpg"
        params = [] if png else [int(cv2.IMWRITE_JPEG_QUALITY), 85]
        ok, buf = cv2.imencode(ext, frame.image, params)
        return None if not ok else buf.tobytes()

    def _schedule_settle(self, x: float, y: float) -> None:
        """After the preview cursor pauses, keep the ring on the crosshair."""
        self._settle_gen += 1
        gen = self._settle_gen

        def run() -> None:
            time.sleep(0.18)
            if gen != self._settle_gen:
                return
            lock = getattr(self.agent, "action_lock", None)
            mouse = self.agent.mouse
            try:
                if lock is None:
                    mouse.settle_crosshair(x, y)
                else:
                    with lock:
                        if gen != self._settle_gen:
                            return
                        mouse.settle_crosshair(x, y)
            except Exception:
                return

        threading.Thread(target=run, daemon=True).start()

    def handle_post(self, path: str, data: dict) -> str:
        if path == "/focus":
            self.phone_focused = bool(data.get("on"))
            with self._jpeg_lock:
                self._jpeg.clear()
            return "focused" if self.phone_focused else "unfocused"
        if path == "/mute":
            from .audio import toggle

            return "muted" if toggle() else "unmuted"
        if path == "/do":
            instruction = str(data.get("instruction") or "").strip()
            if not instruction:
                raise ValueError("instruction is empty")
            if not self._busy.acquire(blocking=False):
                raise RuntimeError("a task is already running")
            threading.Thread(target=self._run_task, args=(instruction,), daemon=True).start()
            return "started"
        lock = getattr(self.agent, "action_lock", None)
        if lock is None:
            return self._act(path, data)
        with lock:
            return self._act(path, data)

    def _act(self, path: str, data: dict) -> str:
        mouse = self.agent.mouse
        if path == "/tap":
            hold = float(data.get("hold") or 0.08)
            mouse.tap(float(data["x"]), float(data["y"]), hold=max(0.05, min(2.5, hold)))
            return "held" if hold >= 0.45 else "tapped"
        if path == "/touch":
            mouse.touch(float(data["x"]), float(data["y"]), bool(int(data.get("tip", 1))))
            return "touching"
        if path == "/lift":
            mouse.lift()
            return "lifted"
        if path == "/move":
            mouse.goto(float(data["x"]), float(data["y"]))
            return "moved"
        if path == "/hover":
            mouse.aim_mark(float(data["x"]), float(data["y"]))
            return "hovered"
        if path == "/drag":
            secs = float(data.get("secs") or 0.5)
            mouse.drag(
                float(data["x0"]), float(data["y0"]), float(data["x1"]), float(data["y1"]),
                secs=max(0.2, min(2.0, secs)),
            )
            return "dragged"
        if path in ("/scroll", "/wheel"):
            return "scroll is off"
        if path == "/home":
            mouse.home()
            return "home"
        if path == "/leave":
            mouse.leave()
            return "left the app"
        if path == "/type":
            text = str(data.get("text") or "")
            if not text:
                raise ValueError("type needs text")
            mouse.type_text(text)
            return "typed"
        if path == "/key":
            name = str(data.get("name") or "").strip()
            if not name:
                raise ValueError("key needs a name")
            mouse.key(name)
            return "pressed " + name
        if path == "/open":
            name = str(data.get("name") or "").strip()
            mouse.open_app(name)
            return "opened " + name
        if path == "/reacquire":
            grab = getattr(self.agent, "_grab", None)
            seen = mouse.reacquire(grab if callable(grab) else None)
            if seen is None:
                raise RuntimeError("pointer not found")
            return f"pointer {seen[0]:.3f} {seen[1]:.3f}"
        raise ValueError("unknown action")

    def _run_task(self, instruction: str) -> None:
        from .llm import run_task

        lock = getattr(self.agent, "action_lock", None)
        held = False
        try:
            self.task_note = "task running"
            if lock is not None:
                lock.acquire()
                held = True
            self.task_note = run_task(
                instruction,
                self.agent.mouse,
                self.frames.grab,
                settle=self.frames.wait_settled,
            )
        except Exception as e:
            self.task_note = f"task error: {e}"
        finally:
            if held:
                lock.release()
            self._busy.release()
