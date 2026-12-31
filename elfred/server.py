"""Elfred's front door: the sweater page, a small JSON API and the Box webhook."""
import base64
import hmac
import secrets
import binascii
import json
import os
import re
import threading
import time
import urllib.parse
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import config, snowglobe
from .reader import ext_of

STATIC = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static")
PUBLIC_ITEM = ("file_id", "name", "list", "title", "summary", "amount", "due_date", "action", "verdict", "kind",
               "reminder", "copy_name", "related", "steps", "brain", "filed_at")


def internal_key():
    """A random key on the Sprite's disk that only local automations read."""
    p = os.path.join(config.DATA_DIR, "internal.key")
    if not os.path.exists(p):
        os.makedirs(config.DATA_DIR, exist_ok=True)
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_hex(24))
    with open(p) as f:
        return f.read().strip()


class Shelf:
    """Caches the snow-globe list; the CLI call is not free."""

    def __init__(self):
        self.rows, self.at = [], 0

    def get(self):
        if time.time() - self.at > 30:
            self.rows, self.at = snowglobe.shelf(), time.time()
        return self.rows


def make_handler(ws):
    shelf = Shelf()

    class Handler(BaseHTTPRequestHandler):
        server_version = "Elfred/1.0"

        def log_message(self, *a):
            pass

        def send(self, code, body, ctype="application/json", extra=None):
            if isinstance(body, (dict, list)):
                body = json.dumps(body)
            b = body.encode() if isinstance(body, str) else body
            self.send_response(code)
            self.send_header("Content-Type", ctype + ("; charset=utf-8" if ctype.startswith(("text", "application/json")) else ""))
            self.send_header("Content-Length", str(len(b)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in (extra or {}).items():
                self.send_header(k, v)
            if ctype.startswith(("application/json", "text/html")):
                self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b)

        def body_json(self, limit):
            n = int(self.headers.get("Content-Length") or 0)
            if n > limit:
                raise ValueError("too big")
            return json.loads(self.rfile.read(n) or b"{}")

        def client(self):
            return (self.headers.get("Fly-Client-IP") or self.headers.get("X-Forwarded-For", "").split(",")[0]
                    or self.client_address[0]).strip()

        # ---------------------------------------------------------------- GET
        def do_GET(self):
            path = urllib.parse.urlparse(self.path).path
            if path in ("/", "/index.html"):
                with open(os.path.join(STATIC, "index.html"), "rb") as f:
                    return self.send(200, f.read(), "text/html")
            if path == "/api/state":
                if time.time() - (ws.store.get("last_sweep") or 0) > config.AUTO_SWEEP_AGE:
                    ws.sweep_async("someone opened the page")
                return self.send(200, self.state())
            if path == "/api/events":
                q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                after = int((q.get("after") or ["0"])[0] or 0)
                return self.send(200, {"events": ws.store.events(after), "busy": ws.busy})
            m = re.fullmatch(r"/media/([\w.-]+\.(mp3|jpg))", path)
            if m:
                p = os.path.join(ws.media_dir, m.group(1))
                if os.path.isfile(p):
                    with open(p, "rb") as f:
                        return self.send(200, f.read(), "audio/mpeg" if m.group(2) == "mp3" else "image/jpeg",
                                         {"Cache-Control": "public, max-age=86400"})
            if path == "/healthz":
                return self.send(200, {"ok": True})
            return self.send(404, {"error": "not found"})

        def state(self):
            items = [{k: i.get(k) for k in PUBLIC_ITEM} for i in ws.store.items(200)]
            rep = ws.store.latest_report()
            report = None
            if rep:
                report = {"at": rep["at"], "script": rep["script"],
                          "audio": "/media/" + os.path.basename(rep["audio_path"]) if rep["audio_path"] else None,
                          "image": "/media/" + os.path.basename(rep["image_path"]) if rep["image_path"] else None}
            return {"items": items, "events": ws.store.events(0, 40), "busy": ws.busy, "report": report,
                    "counts": {k: sum(i["list"] == k for i in items) for k in config.LISTS},
                    "snowglobes": shelf.get(), "last_sweep": ws.store.get("last_sweep"),
                    "models": {"agent": config.AGENT_MODEL, "writer": config.WRITER_MODEL,
                               "voice": config.VOICE_MODEL, "ears": config.EAR_MODEL,
                               "knitting": config.KNITTING_MODEL, "memory": config.EMBED_MODEL}}

        # --------------------------------------------------------------- POST
        def do_POST(self):
            path = urllib.parse.urlparse(self.path).path
            try:
                if path in ("/internal/sweep", "/internal/report"):
                    # Only the Sprite itself (its automations) may call these; they run synchronously
                    # so the automation keeps the Sprite awake until the work is done.
                    local = self.client_address[0] in ("127.0.0.1", "::1") and not (
                        self.headers.get("Fly-Client-IP") or self.headers.get("X-Forwarded-For")) and \
                        hmac.compare_digest(self.headers.get("X-Elfred-Key", ""), internal_key())
                    if not local:
                        return self.send(404, {"error": "not found"})
                    if path == "/internal/sweep":
                        return self.send(200, {"filed": ws.sweep("Sprite automation")})
                    ws.sweep("morning report")
                    r = ws.report() or {}
                    return self.send(200, {"script": r.get("script")})
                if path in ("/hooks/box", "/hooks/wake"):
                    # Box webhook = a wake-up ping. The payload is not trusted; Elfred just re-lists the inbox.
                    n = int(self.headers.get("Content-Length") or 0)
                    self.rfile.read(min(n, 65536))
                    if ws.store.allow("hook", config.HOOKS_PER_MIN, 60):
                        ws.store.event("hook", "\U0001F514 Someone rang the doorbell (webhook): the Sprite woke up")
                        ws.sweep_async("webhook")
                    return self.send(200, {"ok": True})
                if path == "/api/wake":
                    if time.time() - (ws.store.get("last_sweep") or 0) < config.SWEEP_COOLDOWN:
                        return self.send(200, {"started": False, "note": "Elfred just checked. Sip of cocoa first."})
                    ws.sweep_async("wake button")
                    return self.send(200, {"started": True})
                if path == "/api/ask":
                    q = str(self.body_json(4000).get("q", "")).strip()[:300]
                    if not q:
                        return self.send(400, {"error": "Ask Elfred something!"})
                    if not ws.store.allow("ask", config.ASKS_PER_HOUR, 3600):
                        return self.send(429, {"error": "Elfred's voice is hoarse. Try again in a bit."})
                    try:
                        return self.send(200, {"answer": ws.ask(q)})
                    except Exception:
                        return self.send(503, {"error": "Elfred's AI elves are asleep until their daily free quota resets (00:00 UTC). Ask again then. Tip: he answers questions about the letters in your North Pole Inbox."})
                if path == "/api/letter":
                    d = self.body_json(config.MAX_UPLOAD_BYTES * 2)
                    name = re.sub(r"[^\w .()\-]", "_", str(d.get("name", "")))[:80].strip(" .") or "letter.txt"
                    if ext_of(name) not in config.UPLOAD_EXT:
                        return self.send(400, {"error": "Elfred reads notes, PDFs, Word files, photos and voice memos."})
                    content = base64.b64decode(str(d.get("b64", "")), validate=True)
                    if not content or len(content) > config.MAX_UPLOAD_BYTES:
                        return self.send(400, {"error": "Letters must be under 3 MB."})
                    if not ws.store.allow("upload", config.UPLOADS_PER_DAY, 86400):
                        return self.send(429, {"error": "The North Pole mailbag is full for today."})
                    lay = ws.layout()
                    existing = {f["name"] for f in ws.box.list_files(lay["root"])}
                    if name in existing:
                        stem, dot, ext = name.rpartition(".")
                        name = f"{stem} {uuid.uuid4().hex[:4]}.{ext}"
                    ws.box.upload(name, content, lay["root"])
                    ws.store.event("letter", f"\U0001F4EE Posted \u201c{name}\u201d into the Box North Pole Inbox")
                    ws.sweep_async("new letter")
                    return self.send(200, {"ok": True, "name": name})
                if path == "/api/report":
                    if not ws.store.allow("report", config.REPORTS_PER_DAY, 86400):
                        return self.send(429, {"error": "Elf Radio is off air until tomorrow."})
                    threading.Thread(target=ws.report, daemon=True).start()
                    return self.send(200, {"started": True})
            except (ValueError, binascii.Error):
                return self.send(400, {"error": "Elfred could not read that."})
            return self.send(404, {"error": "not found"})

    return Handler


def serve(ws):
    internal_key()
    try:
        ws.layout()
        ws.ensure_webhook()
    except Exception as e:  # keep the front door open; the next sweep retries
        print("setup failed:", e, flush=True)
    ws.sweep_async("boot")
    print(f"Elfred listening on :{config.PORT}", flush=True)
    ThreadingHTTPServer(("0.0.0.0", config.PORT), make_handler(ws)).serve_forever()
