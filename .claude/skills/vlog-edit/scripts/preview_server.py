#!/usr/bin/env python3
"""Serve an episode's preview to this computer and, over Tailscale, to the owner's phone, and keep the notes in 意見.json.

Usage: uv run .claude/skills/vlog-edit/scripts/preview_server.py episodes/<episode>
Everything stops when the window is closed.
"""
import json
import os
import re
import socket
import subprocess
import sys
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from preview_page import page, phone_film

PORT = 8765  # fixed: the browser keeps unsent notes per address
TAILSCALE = Path(os.environ.get("ProgramFiles", "")) / "Tailscale"
FIELDS = {"id": str, "at": (int, float), "clock": str, "where": str, "film": str, "text": str,
          "added": (int, float), "changed": (int, float)}
LOCK = threading.Lock()


def clean(note):
    if not isinstance(note, dict) or not all(isinstance(note.get(k), kind) for k, kind in FIELDS.items()):
        raise ValueError("not a note")
    return {k: note[k] for k in FIELDS} | ({"deleted": True} if note.get("deleted") else {})


def merge(path, sent):
    """Put the sent notes into the file, the latest change of each note wins, and return all of them."""
    sent = [clean(note) for note in sent]
    with LOCK:
        saved = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
        notes = {note["id"]: note for note in saved}
        for note in sent:
            if note["id"] not in notes or note["changed"] > notes[note["id"]]["changed"]:
                notes[note["id"]] = note
        merged = sorted(notes.values(), key=lambda note: note["at"])
        if merged != saved:
            part = path.with_suffix(".part")
            part.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
            part.replace(path)
    return merged


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def reply(self, status, body=b"", kind="text/plain", **headers):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", len(body))
        self.send_header("Cache-Control", "no-store")
        for name, value in headers.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(body)

    def host(self):
        """Name the page was opened with, None for a name that is not ours: another website may point its own name here."""
        name = self.headers.get("Host", "").rsplit(":", 1)[0].lower()
        ours = name in ("localhost", "127.0.0.1", socket.gethostname().lower()) or name.endswith(".ts.net")
        return name if ours else None

    def do_GET(self):
        host, path, ep = self.host(), self.path.split("?")[0], self.server.ep
        if not host:
            return self.reply(403)
        if path == "/":
            self.reply(200, page(ep).encode(), "text/html; charset=utf-8")
        elif path == "/thumbnail.jpg" and (ep / "thumbnail.jpg").exists():
            self.reply(200, (ep / "thumbnail.jpg").read_bytes(), "image/jpeg")
        elif path == "/final.mp4":
            self.film(ep / "final.mp4" if host in ("localhost", "127.0.0.1") else self.server.small)
        else:
            self.reply(404)

    def film(self, path):
        with path.open("rb") as file:
            size = os.fstat(file.fileno()).st_size
            start, end = 0, size - 1
            wanted = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
            partial = bool(wanted and any(wanted.groups()))
            if partial:
                first, last = wanted.groups()
                start = int(first) if first else max(size - int(last), 0)
                end = min(int(last), end) if first and last else end
                if start > end:
                    return self.reply(416, Content_Range=f"bytes */{size}")
            self.send_response(206 if partial else 200)
            self.send_header("Content-Type", "video/mp4")
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", end - start + 1)
            self.send_header("Cache-Control", "private, max-age=86400")
            if partial:
                self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
            self.end_headers()
            file.seek(start)
            left = end - start + 1
            while left:
                block = file.read(min(left, 1 << 20))
                self.wfile.write(block)
                left -= len(block)

    def do_POST(self):
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or int(size) > 5_000_000:
            self.close_connection = True  # the body stays unread
            return self.reply(400)
        body = self.rfile.read(int(size))
        # only the page itself may write: a browser always says which site a POST comes from
        if not self.host() or self.headers.get("Origin", "").split("://")[-1] != self.headers["Host"]:
            return self.reply(403)
        if self.path != "/notes":
            return self.reply(404)
        try:
            sent = json.loads(body)
            notes = merge(self.server.ep / "意見.json", sent if isinstance(sent, list) else [None])
        except ValueError as error:  # also a damaged 意見.json: refuse, never overwrite it
            print(f"意見沒有存進去：{error}")
            return self.reply(400)
        self.reply(200, json.dumps(notes, ensure_ascii=False).encode(), "application/json")


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows reuse would let two servers share the port
    daemon_threads = True

    def __init__(self, ep, port=PORT):
        self.ep, self.small = ep, phone_film(ep)
        super().__init__(("127.0.0.1", port), Handler)

    def handle_error(self, request, client_address):
        # the player drops a request on every jump, and a phone on every change of network
        if not isinstance(sys.exception(), ConnectionError):
            super().handle_error(request, client_address)


def share():
    """Runs until the window closes: without --bg Tailscale stops sharing by itself."""
    exe = TAILSCALE / "tailscale.exe"
    if not exe.exists():
        return print("這台電腦沒有安裝 Tailscale，只能在電腦上看。")
    connected = lambda: subprocess.run([exe, "status"], capture_output=True).returncode == 0
    if not connected():
        print("正在連上 Tailscale…")
        subprocess.Popen([TAILSCALE / "tailscale-ipn.exe"])
        for _ in range(20):
            time.sleep(1)
            if connected():
                break
        else:
            return print("連不上 Tailscale，手機看不到。請打開 Tailscale 確認有登入，再重開這個視窗。")
    print("手機開著 Tailscale，用瀏覽器打開下面的網址：\n", flush=True)
    subprocess.run([exe, "serve", "--http=80", f"http://127.0.0.1:{PORT}"])
    print("\n手機分享沒有開成功或已停止。如果還開著舊的「手機分享」視窗，請先關掉它，再重開這個視窗。")


if __name__ == "__main__":
    ep = Path(sys.argv[1]).resolve()
    if not phone_film(ep):
        sys.exit("手機版影片還沒做，或比成片舊。請先跑 preview_page.py。")
    try:
        server = Server(ep)
    except OSError:
        sys.exit("預覽已經開著了。請用原本的視窗，或先關掉它。")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"電腦：http://localhost:{PORT}/\n看完把這個視窗關掉，電腦和手機的預覽都會停止。\n")
    webbrowser.open(f"http://localhost:{PORT}/")
    try:
        share()
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
