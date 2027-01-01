# /// script
# requires-python = ">=3.12,<3.14"  # onnxruntime-directml has no build for 3.14 yet
# dependencies = ["opencv-python-headless>=4.10", "numpy", "onnx>=1.17; sys_platform == 'win32'", "onnxruntime-directml>=1.24; sys_platform == 'win32'"]
# ///
"""uv run test_make_vlog.py"""
import json
import tempfile
import wave
from pathlib import Path

import numpy as np

import cv2

import make_vlog as m
import faces
import yunet

# a face missed for a few frames stays covered, and is covered before it is first and after it is last seen
seen = [(n, 0.1 + n / 1000, 0.5, 0.02, 0.03, 0.9) for n in (20, 22, 24, 40, 42)]
t = faces.tracks(seen, 100)
assert sorted(t) == list(range(2, 62)) and all(len(b) == 1 for b in t.values())
assert abs(t[32][0][0] - (0.11 + 0.032)) < 1e-6
# a weak one-off detection is dropped, two people stay two people
assert faces.tracks([(4, 0.5, 0.5, 0.02, 0.03, 0.7)], 50) == {}
# a large one needs a better score than a small one: food and trees reach 0.88
assert not faces.tracks([(n, 0.5, 0.5, 0.2, 0.3, 0.88) for n in (0, 2, 4)], 6)
assert faces.tracks([(n, 0.5, 0.5, 0.2, 0.3, 0.9) for n in (0, 2, 4)], 6)
two = faces.tracks([(n, x, 0.5, 0.02, 0.03, 0.9) for n in (0, 2, 4) for x in (0.2, 0.7)], 6)
assert len(two[3]) == 2
# the mask is solid on the face, soft at the edge, empty elsewhere
px = faces.mask([(0.5, 0.5, 0.1, 0.15, 2)])
assert [faces.level(w / 3840) for w in (20, 100, 400)] == [0, 1, 2]
assert len(px) == 3 * 960 * 540 and not any(px[:2 * 960 * 540])
row = px[(2 * 540 + 270) * 960:(2 * 540 + 271) * 960]
assert row[480] == 255 and row[100] == 0 and any(0 < v < 255 for v in row)

# a manual blur path moves in a straight line between its points and stops at the last one
m.find_faces = lambda job: type("Empty", (), {"read_text": lambda self: "[]"})()
path = m.blurred({"frames": 600, "blur_path": [[0.02, 0.05, [1, 0.2, 0.4], [2, 0.4, 0.4], [3, 0.4, 0.8]]]}, None)
assert min(path) == 60 and max(path) == 179 and all(len(b) == 1 for b in path.values())
assert abs(path[90][0][0] - 0.3) < 1e-3 and abs(path[150][0][1] - 0.6) < 2e-3

# audio length follows the picture with no drift: the cuts' samples add up to the whole
cuts, at = [], 0
for frames in (77, 301, 45):
    cuts.append({"clip": "0001", "frames": frames, "start": at})
    at += frames
assert sum(m.sample(c["start"] + c["frames"]) - m.sample(c["start"]) for c in cuts) == m.sample(at)

# subtitles: a span covers the next cut; an unreadable line is refused
cuts[0] |= {"zh": "測試字幕", "en": "Test line", "span": 2}
(start, end, *_), = m.subtitles(cuts)
assert abs(start - 0.2) < 1e-6 and abs(end - (378 / m.FPS - 0.1)) < 1e-6
cuts[2] |= {"zh": "這一句很長但是畫面只有不到一秒", "en": "Far too much to read in this time"}
try:
    m.subtitles(cuts)
except SystemExit:
    pass
else:
    raise AssertionError("unreadable subtitle accepted")
assert m.stamp(3661.5) == "01:01:01,500"

# a note runs on over neighbouring cuts: only the first fades in and only the last fades out
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    for n in range(1, 5):
        (d / f"DJI_20260101000000_000{n}_D.MP4").touch()
    card, note = {"title": ["A", "B"]}, {"note": ["中", "en"]}
    cut = lambda n, **k: {"clip": f"000{n}", "in": 0, "out": 2, **k}
    (d / "edit.json").write_text(json.dumps({"source": str(d), "chapters": [
        {"title": "t", "title_en": "t", "bgm": "none", "cuts": [cut(1, **card), cut(2, **note), cut(3, **note), cut(4)]}]}), encoding="utf-8")
    m.probe = lambda path: (10, True)
    _, got = m.load(d)
assert [c.get("note_fade") for c in got] == [None, [400, 0], [0, 400], None]
assert [bool(c["label"]) for c in got] == [False, True, False, False]  # the title card passes the label on
assert "}A\\N{" in m.ass(got[0]) and m.ass({**got[0], "title": ["A"]}).rstrip().endswith("}A")  # the small line is optional

# a slow-motion clip has no sound: it must name another clip's, and an end card after it takes the same
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    for n in (1, 2):
        (d / f"DJI_20260101000000_000{n}_D.MP4").touch()
    m.probe = lambda path: (10, "_0001_" in path.name)
    def load(**k):
        (d / "edit.json").write_text(json.dumps({"source": str(d), "chapters": [
            {"title": "t", "title_en": "t", "bgm": "none", "cuts": [{"clip": "0002", "in": 0, "out": 2, **k}, {"end_card": True}]}]}), encoding="utf-8")
        return m.load(d)[1]
    assert [(c["sound"][0].name, c["sound"][1]) for c in load(sound=["0001", 3])] == [("DJI_20260101000000_0001_D.MP4", 3)] * 2
    for bad in ({}, {"sound": ["0002", 0]}, {"sound": ["0001", 9.5]}):
        try:
            load(**bad)
        except SystemExit as e:
            assert "sound" in str(e)
        else:
            raise AssertionError(f"accepted {bad}")

# music: neighbours with the same "bgm" share one piece, "none" leaves a gap, and a name that is no style or file is refused
cuts = [{"chapter": c, "start": c * 600, "frames": 600} for c in range(5)]
got = m.music_runs({"chapters": [{"bgm": b} for b in ("calm", "calm", "none", "a.mp3", "none")]}, cuts)
assert [(r[0], round(r[1]), round(r[2])) for r in got] == [("calm", 0, 20), ("a.mp3", 30, 40)]
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    (d / "edit.json").write_text(json.dumps({"source": str(d), "chapters": [{"bgm": "missing.mp3", "cuts": []}]}), encoding="utf-8")
    try:
        m.load(d)
    except SystemExit as e:
        assert "missing.mp3" in str(e)
    else:
        raise AssertionError("missing music accepted")

# a sudden loud second is held back, the quiet sound around it is not
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    noise = np.random.default_rng(1).normal(0, 0.02, (6 * m.RATE, 2))
    noise[3 * m.RATE:4 * m.RATE] *= 10  # 20 dB louder
    with wave.open(str(d / "in.wav"), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(m.RATE)
        w.writeframes((noise.clip(-1, 1) * 32767).astype("<i2").tobytes())
    with wave.open(str(m.ambient({"clip": "in", "path": d / "in.wav", "in": 0, "start": 0, "frames": 359}, d))) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2) / 32768
    rms = [20 * np.log10(np.sqrt((x[int(a * m.RATE):int(b * m.RATE)] ** 2).mean())) for a, b in ((1, 2.5), (3.2, 3.9))]
    assert 3 < rms[1] - rms[0] < 14, rms

# the sound goes on over a change of clip, also where a clip has nothing left, and is as long as the pictures
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    hiss = (np.random.default_rng(1).normal(0, 2000, (3 * m.RATE, 2))).astype("<i2")
    cuts, parts = [], []
    for i, (path, start, left) in enumerate((("a", 0, 1), ("b", 0, 0), ("c", 0, 1), ("c", 2, 1))):
        cuts.append({"path": path, "in": start, "start": round(i * 2 * m.FPS), "frames": round((i + 1) * 2 * m.FPS) - round(i * 2 * m.FPS)})
        n = m.sample(cuts[-1]["start"] + cuts[-1]["frames"]) - m.sample(cuts[-1]["start"])
        parts.append(d / f"{i}.wav")
        with wave.open(str(parts[-1]), "wb") as w:
            w.setnchannels(2), w.setsampwidth(2), w.setframerate(m.RATE)
            w.writeframes(np.roll(hiss, i * 7000, 0)[:n + left * m.JOIN].tobytes())
    x = np.frombuffer(b"".join(m.joined(cuts, parts)), "<i2").reshape(-1, 2) / 2000
    assert len(x) == m.sample(cuts[-1]["start"] + cuts[-1]["frames"])
    level = [np.sqrt((x[i:i + 960] ** 2).mean()) for i in range(m.JOIN, len(x) - m.JOIN - 960, 960)]
    assert .65 < min(level) and max(level) < 1.45, (min(level), max(level))
    assert abs(x[:20]).max() < .05 > abs(x[-20:]).max()

# the example that ships with the project loads, and its end card needs nothing but "end_card"
with tempfile.TemporaryDirectory() as d:
    d = Path(d)
    example = json.loads((Path(__file__).resolve().parents[4] / "episodes/_template/edit.json").read_text(encoding="utf-8"))
    for clip in {c["clip"] for ch in example["chapters"] for c in ch["cuts"] if "clip" in c}:
        (d / f"DJI_{example['date']}000000_{clip}_D.MP4").touch()
    (d / "edit.json").write_text(json.dumps({**example, "source": str(d)}), encoding="utf-8")
    m.probe = lambda path: (60, True)
    _, got = m.load(d)
    m.subtitles(got)
    assert got[-1]["end_card"] and got[-1]["frames"] == 420 and got[-1]["volume"] == -60
    # other cameras: a clip is named by its file name
    (d / "IMG 12.MOV").touch()
    assert [p.name for p in m.find_clip(d, "IMG 12")] == ["IMG 12.MOV"] and m.name({"clip": "IMG 12"}) == "IMG_12"
# a made video is named by its path from the project folder
end = m.END_CARD.relative_to(m.ROOT).as_posix()
assert m.find_clip(Path("."), end) == [m.END_CARD] and m.find_clip(Path("."), "episodes/none.mp4") == []
# an NVIDIA card finds the same as the processor. There is no photo in the project, so compare weak guesses in made-up blobs
if yunet.nvidia()[0]:
    img = cv2.resize(np.random.default_rng(1).integers(0, 256, (45, 80, 3), np.uint8), (1920, 1080), interpolation=cv2.INTER_CUBIC)
    for size in ((1920, 1080), (640, 360)):
        cpu = cv2.FaceDetectorYN.create(str(faces.MODEL), "", size, 0.02, 0.3, 5000).detect(cv2.resize(img, size))[1]
        card = yunet.detector(faces.MODEL, size, 0.02, 0.3, 5000).detect(cv2.resize(img, size))[1]
        assert len(cpu) == len(card) > 3, (len(cpu), len(card))
        assert np.abs(cpu[:, :4] - card[:, :4]).max() < 0.5 and np.abs(cpu[:, 14] - card[:, 14]).max() < 0.01
print("ok")
