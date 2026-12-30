#!/usr/bin/env python3
"""Serve the previews of all episodes to this computer and to the owner's phone, over the home Wi-Fi or Tailscale.

Usage: uv run .claude/skills/vlog-edit/scripts/preview_server.py   (開啟預覽.cmd does this)
Each episode is at /<folder>/ and keeps its notes in its own 意見.json.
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
from urllib.parse import quote, unquote

from preview_page import KINDS, episodes, page, phone_film, up_to_date

EPISODES = Path(__file__).resolve().parents[4] / "episodes"
PORT = 8765  # fixed: the browser keeps unsent notes per address
NOTHING = "還沒有可以看的集數。剪好影片後，先跑 preview_page.py。"
TAILSCALE = Path(os.environ.get("ProgramFiles", "")) / "Tailscale"
FIELDS = {"id": str, "at": (int, float), "clock": str, "where": str, "film": str, "text": str,
          "added": (int, float), "changed": (int, float)}
LOCK = threading.Lock()
LOCAL = ("localhost", "127.0.0.1")


def clean(note):
    if not isinstance(note, dict) or not all(isinstance(note.get(k), kind) for k, kind in FIELDS.items()):
        raise ValueError("not a note")
    extra = {"deleted": True} if note.get("deleted") else {}
    if note.get("kind") in KINDS:
        extra["kind"] = note["kind"]
    return {k: note[k] for k in FIELDS} | extra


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
        ours = name in (*LOCAL, self.server.server_address[0], socket.gethostname().lower()) or name.endswith(".ts.net")
        return name if ours else None

    def where(self):
        """(episode or None, "/" or "", file); only names of real episode folders are accepted."""
        name, slash, file = unquote(self.path.split("?")[0])[1:].partition("/")
        return next((ep for ep in episodes(self.server.root) if ep.name == name), None), slash, file

    def say(self, status, text):
        self.reply(status, text.encode(), "text/plain; charset=utf-8")

    def do_GET(self):
        host, (ep, slash, file) = self.host(), self.where()
        if not host:
            return self.reply(403)
        if self.path == "/":  # the address on the phone's home screen: the newest episode
            newest = next(filter(phone_film, episodes(self.server.root)), None)
            return self.reply(302, Location=f"/{quote(newest.name)}/") if newest else self.say(404, NOTHING)
        if not ep:
            return self.reply(404)
        if not slash:
            return self.reply(302, Location=f"/{quote(ep.name)}/")
        film = ep / "final.mp4" if host in LOCAL and up_to_date(ep) else phone_film(ep)
        if not file:
            if not phone_film(ep):
                return self.say(404, "這一集還沒有可以看的影片。")
            try:
                body = page(ep).encode()
            except (OSError, ValueError, KeyError) as error:
                return self.say(500, f"這一集打不開：{error}")
            self.reply(200, body, "text/html; charset=utf-8")
        elif file == "thumbnail.jpg" and (ep / file).exists():
            self.reply(200, (ep / file).read_bytes(), "image/jpeg")
        elif file == "final.mp4" and film and film.exists():
            self.film(film)
        else:
            self.reply(404)

    def film(self, path):
        made, size = path.stat().st_mtime_ns, path.stat().st_size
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
        while start <= end:
            # closed between blocks: Windows refuses to put a new cut in place of an open file, and a paused player waits here
            with path.open("rb") as file:
                if os.fstat(file.fileno()).st_mtime_ns != made:
                    self.close_connection = True
                    return
                file.seek(start)
                block = file.read(min(end - start + 1, 1 << 20))
            self.wfile.write(block)
            start += len(block)

    def do_POST(self):
        size = self.headers.get("Content-Length", "")
        if not size.isdigit() or int(size) > 5_000_000:
            self.close_connection = True  # the body stays unread
            return self.reply(400)
        body = self.rfile.read(int(size))
        # only the page itself may write: a browser always says which site a POST comes from
        if not self.host() or self.headers.get("Origin", "").split("://")[-1] != self.headers["Host"]:
            return self.reply(403)
        ep, _, file = self.where()
        if not ep or file != "notes":
            return self.reply(404)
        try:
            sent = json.loads(body)
            notes = merge(ep / "意見.json", sent if isinstance(sent, list) else [None])
        except ValueError as error:  # also a damaged 意見.json: refuse, never overwrite it
            print(f"意見沒有存進去：{error}")
            return self.reply(400)
        self.reply(200, json.dumps(notes, ensure_ascii=False).encode(), "application/json")


class Server(ThreadingHTTPServer):
    allow_reuse_address = False  # on Windows reuse would let two servers share the port
    daemon_threads = True

    def __init__(self, root, port=PORT, address="127.0.0.1"):
        self.root = root
        super().__init__((address, port), Handler)

    def handle_error(self, request, client_address):
        # the player drops a request on every jump, and a phone on every change of network
        if not isinstance(sys.exception(), ConnectionError):
            super().handle_error(request, client_address)


def home_address():
    """This computer's address on a network Windows calls private, None on any other: the preview has no password."""
    ask = "(Get-NetIPConfiguration | ? { $_.IPv4DefaultGateway -and $_.NetProfile.NetworkCategory -eq 'Private' }).IPv4Address.IPAddress"
    found = subprocess.run(["powershell", "-NoProfile", "-Command", ask], capture_output=True, text=True).stdout.split()
    return found[0] if found else None


def share_at_home():
    """Listens on the home address only, so on another network the same window is not reachable."""
    address = home_address()
    if not address:
        return print("家裡 Wi-Fi：沒有開放，因為 Windows 把現在的網路當成公用網路。在家的話，請把它改成「私人網路」再重開這個視窗。\n")
    try:
        server = Server(EPISODES, address=address)
    except OSError as error:
        return print(f"家裡 Wi-Fi：沒有開成功（{error}）。\n")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"手機在家裡 Wi-Fi：http://{address}:{PORT}/\n")


def share():
    """Runs until the window closes: without --bg Tailscale stops sharing by itself."""
    exe = TAILSCALE / "tailscale.exe"
    if not exe.exists():
        return print("這台電腦沒有安裝 Tailscale，手機在外面看不到。")
    connected = lambda: subprocess.run([exe, "status"], capture_output=True).returncode == 0
    if not connected():
        print("正在連上 Tailscale…")
        subprocess.Popen([TAILSCALE / "tailscale-ipn.exe"])
        for _ in range(20):
            time.sleep(1)
            if connected():
                break
        else:
            return print("連不上 Tailscale，手機在外面看不到。請打開 Tailscale 確認有登入，再重開這個視窗。")
    print("手機在外面：開著 Tailscale，用瀏覽器打開下面的網址：\n", flush=True)
    subprocess.run([exe, "serve", "--http=80", f"http://127.0.0.1:{PORT}"])
    print("\n手機分享沒有開成功或已停止。如果還開著舊的「手機分享」視窗，請先關掉它，再重開這個視窗。")


if __name__ == "__main__":
    if not any(map(phone_film, episodes(EPISODES))):
        sys.exit(NOTHING)
    try:
        server = Server(EPISODES)
    except OSError:
        sys.exit("預覽已經開著了。請用原本的視窗，或先關掉它。")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    print(f"電腦：http://localhost:{PORT}/\n看完把這個視窗關掉，電腦和手機的預覽都會停止。\n")
    webbrowser.open(f"http://localhost:{PORT}/")
    try:
        share_at_home()
        share()
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
