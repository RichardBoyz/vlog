"""uv run test_preview_server.py"""
import http.client
import json
import os
import tempfile
import threading
from pathlib import Path

import preview_server as s
from preview_page import choices, prepare

note = {"id": "a", "at": 9.5, "clock": "00:09.5", "where": "海", "film": "v1", "text": "小聲一點", "added": 1, "changed": 5}
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    ep, older, gone_film = root / "2026-02-01-海", root / "2026-01-01-old", root / "2026-03-01-no-film"
    for x in (ep, older):
        (x / "_phone").mkdir(parents=True)
        (x / "final.mp4").write_bytes(b"computer")
        (x / "_phone/final.mp4").write_bytes(b"0123456789")
    gone_film.mkdir()
    (root / "_template").mkdir()
    (root / "secret.txt").write_text("x")
    server = s.Server(root, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    here, phone = f"localhost:{server.server_port}", "pc.tail1.ts.net"

    def ask(method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        c.request(method, path if path.startswith("/") else f"/{s.quote(ep.name)}/{path}", body, headers)
        r = c.getresponse()
        return r.status, r.read(), r.headers.get("Content-Range") or r.headers.get("Location")

    def send(notes, host=here, origin=None, path="notes"):
        status, body, _ = ask("POST", path, json.dumps(notes), Host=host, Origin=origin or f"http://{host}")
        return json.loads(body) if status == 200 else status

    # the bare address opens the newest episode that can be watched; the list marks the ones that cannot
    assert ask("GET", "/", Host=phone)[::2] == (302, f"/{s.quote(ep.name)}/") == ask("GET", f"/{s.quote(ep.name)}", Host=here)[::2]
    assert [(x["name"], x["missing"]) for x in choices(root)] == [(gone_film.name, "沒有成片"), (ep.name, ""), (older.name, "")]
    for path in ("/_template/", "/../secret.txt", "/%2e%2e/secret.txt", f"/{older.name}/../../secret.txt", "/nope/final.mp4", f"/{gone_film.name}/final.mp4"):
        assert ask("GET", path, Host=here)[0] == 404, path

    # until the next cut and its phone copy are finished, both devices keep the previous film with its own words
    cue = "1\n00:00:00,000 --> 00:00:02,000\n%s\n"
    def words(text, titles):
        (ep / "subtitles").mkdir(exist_ok=True)
        for lang in ("zh-TW", "en"):
            (ep / "subtitles" / f"{lang}.srt").write_text(cue % text, encoding="utf-8")
        (ep / "metadata.json").write_text(json.dumps({"title": text, "description": ""}), encoding="utf-8")
        (ep / "edit.json").write_text(json.dumps({"chapters": [{"title": t, "title_en": t, "cuts": []} for t in titles]}), encoding="utf-8")
    words("第一版字幕", ["第一章"])
    (ep / "chapters.txt").write_text("00:00 第一章", encoding="utf-8")
    prepare(ep)
    words("第二版字幕", ["第一章", "第二章"])
    small = ep / "_phone/final.mp4"
    for made in (None, (1, 1)):  # the new film is still being made; it is in place but its phone copy is not
        os.utime(small, made)
        status, shown, _ = ask("GET", "", Host=here)
        shown = shown.decode()
        assert status == 200 and "第一版字幕" in shown and "第二章" not in shown
    assert ask("GET", "final.mp4", Host=here)[1] == b"0123456789" and ask("GET", "/", Host=here)[0] == 302
    os.utime(small)

    # the computer gets the original, the phone the small copy, both in parts
    assert ask("GET", "final.mp4", Host=here)[:2] == (200, b"computer")
    assert ask("GET", "final.mp4?v=1", Host=phone, Range="bytes=2-4") == (206, b"234", "bytes 2-4/10")
    assert ask("GET", "final.mp4", Host=phone, Range="bytes=7-")[:2] == (206, b"789")
    assert ask("GET", "final.mp4", Host=phone, Range="bytes=-2")[:2] == (206, b"89")
    assert ask("GET", "final.mp4", Host=phone, Range="bytes=10-")[0] == 416
    assert ask("GET", "edit.json", Host=here)[0] == 404 == ask("GET", "thumbnail.jpg", Host=here)[0]

    # the latest change wins whichever device it comes from, and a deletion reaches the other one
    assert send([note]) == [note]
    assert send([{**note, "text": "舊的", "changed": 4}], phone) == [note]
    newer = {**note, "text": "大聲一點", "changed": 6}
    assert send([newer], phone) == [newer] == json.loads((ep / "意見.json").read_text(encoding="utf-8"))
    gone = {**note, "text": "", "changed": 7, "deleted": True}
    assert send([gone]) == [gone] == send([newer], phone)

    # the kind of a note is kept, an unknown one is dropped
    kind = {**note, "id": "k", "kind": "add"}
    assert kind in send([kind]) and "kind" not in send([{**kind, "kind": "x", "changed": 9}])[-1]
    cut = {**note, "id": "c", "kind": "cut", "text": ""}  # says enough without words
    assert cut in send([cut])
    assert send([{**kind, "text": "", "changed": 10, "deleted": True}])
    (ep / "意見.json").write_text(json.dumps([gone]), encoding="utf-8")

    # each episode keeps its own notes
    assert send([note], path=f"/{older.name}/notes") == [note] and send([]) == [gone]
    assert send([note], path="/nope/notes") == 404

    # other websites can neither read nor write, and a bad request or a damaged file changes nothing
    assert send([note], origin="https://evil.example") == 403 == send([note], host="evil.example")
    assert ask("GET", "/", Host="evil.example")[0] == 403
    assert ask("GET", "/", Host="192.168.1.20:8765")[0] == 403  # an address this server does not listen on
    assert send([{"id": "b"}]) == 400 == send({"id": "b"})
    assert send([]) == [gone]
    (ep / "意見.json").write_text("{broken", encoding="utf-8")
    assert send([note]) == 400 and (ep / "意見.json").read_text(encoding="utf-8") == "{broken"

    # a paused player does not stop a new cut from taking the film's place
    (ep / "final.mp4").write_bytes(bytes(80_000_000))
    os.utime(small)
    c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    c.request("GET", f"/{s.quote(ep.name)}/final.mp4", headers={"Host": here})
    c.getresponse().read(10)
    s.time.sleep(.5)
    (ep / "part.mp4").write_bytes(b"new")
    os.replace(ep / "part.mp4", ep / "final.mp4")
    os.utime(small)
    c.close()
    assert ask("GET", "final.mp4", Host=here)[1] == b"new"
    server.shutdown()

    # over the home Wi-Fi: its own address is accepted and gets the small copy, notes land in the same file
    (older / "意見.json").unlink()
    server = s.Server(root, 0, "127.0.0.2")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    home = f"127.0.0.2:{server.server_port}"
    c = http.client.HTTPConnection("127.0.0.2", server.server_port, timeout=5)
    c.request("GET", f"/{s.quote(older.name)}/final.mp4", headers={"Host": home})
    assert c.getresponse().read() == b"0123456789"
    c.request("POST", f"/{s.quote(older.name)}/notes", json.dumps([note]), {"Host": home, "Origin": f"http://{home}"})
    assert json.loads(c.getresponse().read()) == [note] == json.loads((older / "意見.json").read_text(encoding="utf-8"))
    c.request("GET", "/", headers={"Host": "evil.example"})
    assert c.getresponse().status == 403
    server.shutdown()
print("ok")
