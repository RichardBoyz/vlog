"""uv run test_preview_server.py"""
import http.client
import json
import tempfile
import threading
from pathlib import Path

import preview_server as s

note = {"id": "a", "at": 9.5, "clock": "00:09.5", "where": "海", "film": "v1", "text": "小聲一點", "added": 1, "changed": 5}
with tempfile.TemporaryDirectory() as tmp:
    ep = Path(tmp)
    (ep / "_phone").mkdir()
    (ep / "final.mp4").write_bytes(b"computer")
    (ep / "_phone/final.mp4").write_bytes(b"0123456789")
    server = s.Server(ep, 0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    here, phone = f"localhost:{server.server_port}", "pc.tail1.ts.net"

    def ask(method, path, body=None, **headers):
        c = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=5)
        c.request(method, path, body, headers)
        r = c.getresponse()
        return r.status, r.read(), r.headers.get("Content-Range")

    def send(notes, host=here, origin=None):
        status, body, _ = ask("POST", "/notes", json.dumps(notes), Host=host, Origin=origin or f"http://{host}")
        return json.loads(body) if status == 200 else status

    # the computer gets the original, the phone the small copy, both in parts
    assert ask("GET", "/final.mp4", Host=here)[:2] == (200, b"computer")
    assert ask("GET", "/final.mp4?v=1", Host=phone, Range="bytes=2-4") == (206, b"234", "bytes 2-4/10")
    assert ask("GET", "/final.mp4", Host=phone, Range="bytes=7-")[:2] == (206, b"789")
    assert ask("GET", "/final.mp4", Host=phone, Range="bytes=-2")[:2] == (206, b"89")
    assert ask("GET", "/final.mp4", Host=phone, Range="bytes=10-")[0] == 416
    assert ask("GET", "/edit.json", Host=here)[0] == 404 == ask("GET", "/thumbnail.jpg", Host=here)[0]

    # the latest change wins whichever device it comes from, and a deletion reaches the other one
    assert send([note]) == [note]
    assert send([{**note, "text": "舊的", "changed": 4}], phone) == [note]
    newer = {**note, "text": "大聲一點", "changed": 6}
    assert send([newer], phone) == [newer] == json.loads((ep / "意見.json").read_text(encoding="utf-8"))
    gone = {**note, "text": "", "changed": 7, "deleted": True}
    assert send([gone]) == [gone] == send([newer], phone)

    # other websites can neither read nor write, and a bad request or a damaged file changes nothing
    assert send([note], origin="https://evil.example") == 403 == send([note], host="evil.example")
    assert ask("GET", "/", Host="evil.example")[0] == 403
    assert send([{"id": "b"}]) == 400 == send({"id": "b"})
    assert send([]) == [gone]
    (ep / "意見.json").write_text("{broken", encoding="utf-8")
    assert send([note]) == 400 and (ep / "意見.json").read_text(encoding="utf-8") == "{broken"
    server.shutdown()
print("ok")
