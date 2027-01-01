# /// script
# requires-python = ">=3.12,<3.14"  # onnxruntime-directml has no build for 3.14 yet
# dependencies = ["opencv-python-headless>=4.10", "numpy", "onnx>=1.17; sys_platform == 'win32'", "onnxruntime-directml>=1.24; sys_platform == 'win32'"]
# ///
"""Cut one vlog episode from its edit.json: 4K60 SDR, faces blurred, original music, zh-TW and en SRT.

  uv run make_vlog.py episodes/<ep>              # everything; unchanged cuts are reused
  uv run make_vlog.py episodes/<ep> --subs       # only rewrite the subtitles and chapter list
  uv run make_vlog.py episodes/<ep> --only 0094  # only render the cuts of these clips, to check them
"""
import argparse
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import wave
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from functools import cache
from pathlib import Path
from statistics import median

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bgm
import faces
import yunet

FPS = 60000 / 1001
RATE = 48000
AMBIENT, MUSIC, FINAL = -24, -21, -14  # LUFS
JOIN = RATE * 3 // 10  # the sound of a cut runs on under the start of the next one, so it never drops out between them
# holds back voices, announcements and clatter that jump out; the usual background sound stays under the threshold
EVEN = "acompressor=threshold=-22dB:ratio=8:attack=5:release=250:detection=rms,alimiter=limit=0.25:level=0"
ROOT = Path(__file__).resolve().parents[4]  # own music files are named from here
END_CARD = Path(__file__).resolve().parents[1] / "endcard" / "endcard.mp4"
RENDER_VERSION = 2  # raise it when the picture filters change, so cached cuts are rendered again


def run(cmd, **kw):
    p = subprocess.run([str(c) for c in cmd], capture_output=True, **kw)
    if p.returncode:
        sys.exit(f"failed: {' '.join(str(c) for c in cmd)[:400]}\n{p.stderr.decode('utf-8', 'replace')[-1500:]}")
    return p


@cache
def gpu():
    """The Vulkan device that converts the colours: an NVIDIA card if there is one, else the default device."""
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        sys.exit("ffmpeg or ffprobe not found: install ffmpeg and open a new terminal")
    if b"libplacebo" not in run(["ffmpeg", "-hide_banner", "-filters"]).stdout:
        sys.exit("this ffmpeg has no libplacebo filter: install a full build")
    for device in ("vulkan=vk:NVIDIA", "vulkan=vk"):
        if not subprocess.run(["ffmpeg", "-v", "error", "-init_hw_device", device, "-f", "lavfi", "-i", "nullsrc=s=64x64:d=0.1",
                               "-f", "null", "-"], capture_output=True).returncode:
            return device
    sys.exit("no Vulkan graphics device: update the graphics driver")


def find_clip(src, clip, date=""):
    """A DJI clip by its four-digit number, any other video by its file name without the extension,
    and a made one, such as an animation, by its path from the project folder."""
    if "/" in clip:
        return [p for p in [ROOT / clip] if p.is_file()]
    return list(src.glob(f"DJI_{date}*_{clip}_*.MP4")) or [
        p for p in src.glob("*") if p.stem == clip and p.suffix.lower() in (".mp4", ".mov", ".mkv", ".m4v")]


@cache
def probe(path):
    """(seconds of the picture, has sound): the sound can run a little longer, and slow motion has none."""
    streams = json.loads(run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration", "-of", "json", path]).stdout)["streams"]
    return (float(next(s for s in streams if s["codec_type"] == "video")["duration"]),
            any(s["codec_type"] == "audio" for s in streams))


def load(ep):
    """edit.json as a flat list of cuts, each with its chapter, frame count and position on the timeline."""
    edit = json.loads((ep / "edit.json").read_text(encoding="utf-8-sig"))
    src, cuts, errors, at, last = Path(edit["source"]), [], [], 0, {}
    if not src.is_dir():
        sys.exit(f"edit.json: source folder not found: {src}")
    for c, chapter in enumerate(edit["chapters"]):
        music = chapter["bgm"]
        if music != "none" and music not in bgm.STYLES and not (ROOT / music).is_file():
            errors.append(f"chapter {c + 1}: bgm {music!r} is not a style ({', '.join(bgm.STYLES)}), a music file or none")
        first = next((i for i, x in enumerate(chapter["cuts"]) if not x.get("title")), None)  # a title card keeps the label off
        for i, cut in enumerate(chapter["cuts"]):
            if cut.get("end_card"):  # only the animation is seen; the clip before it stands in for the picture and a silent sound
                cut = {**{k: last[k] for k in ("clip", "sound") if k in last}, "in": 0, "out": 7, "volume": -60, "not_faces": [[0, 0, 1, 1]], **cut}
            last, clip = cut, cut["clip"]
            where = f"chapter {c + 1} cut {i + 1} ({cut['clip']})"
            clips = find_clip(src, clip, edit.get("date", ""))
            if len(clips) != 1:
                errors.append(f"{where}: {len(clips)} files match")
                continue
            frames = round((cut["out"] - cut["in"]) * FPS)
            if frames < 20 or cut["in"] < 0 or not cut.get("end_card") and cut["out"] > probe(clips[0])[0]:
                errors.append(f"{where}: {cut['in']}-{cut['out']} is not inside the clip")
            if cut.get("sound"):
                other, t = cut["sound"]
                found = find_clip(src, other, edit.get("date", ""))
                if len(found) != 1 or not probe(found[0])[1] or not 0 <= t < probe(found[0])[0] - 1:
                    errors.append(f"{where}: no sound to take from {other} at {t}")
                    continue
                cut = {**cut, "sound": [found[0], t]}
            elif not probe(clips[0])[1]:
                errors.append(f'{where}: has no sound, take it from another clip with "sound": ["0001", 0]')
            if bool(cut.get("zh")) != bool(cut.get("en")):
                errors.append(f"{where}: needs both zh and en")
            label = [chapter["title"], chapter["title_en"]] if i == first and chapter.get("label", True) else None
            if cut.get("end_card"):  # in the cache key, so a new animation is picked up
                cut["end_card"] = hashlib.sha1(END_CARD.read_bytes()).hexdigest()[:12]
            cuts.append({**cut, "path": clips[0], "chapter": c, "frames": frames, "start": at, "label": label})
            at += frames
    if errors:
        sys.exit("\n".join(errors))
    cuts[0]["fade_in"] = cuts[-1]["fade_out"] = True
    for before, cut, after in zip([{}, *cuts], cuts, [*cuts[1:], {}]):
        if cut.get("note"):  # it stays up over neighbouring cuts with the same note, so it only fades at the ends
            cut["note_fade"] = [400 * (x.get("note") != cut["note"]) for x in (before, after)]
    return edit, cuts


def subtitles(cuts):
    """[(start, end, zh, en)] in seconds; a line may stay over several cuts with "span"."""
    subs, errors = [], []
    for i, cut in enumerate(cuts):
        if not cut.get("zh"):
            continue
        last = cuts[min(i + cut.get("span", 1), len(cuts)) - 1]
        start = cut["start"] / FPS + 0.2
        end = min((last["start"] + last["frames"]) / FPS - 0.1, start + 7)
        zh, en, secs = cut["zh"], cut["en"], end - start
        if subs and start < subs[-1][1]:
            errors.append(f"{cut['clip']}: overlaps the line before it")
        if secs < 1.2 or len(re.sub(r"\s", "", zh)) / secs > 9 or len(en) / secs > 18:
            errors.append(f"{cut['clip']}: {secs:.1f}s is too short to read")
        if len(zh.replace("\n", "")) > 22 or max(map(len, en.split("\n"))) > 42 or en.count("\n") > 1:
            errors.append(f"{cut['clip']}: line too long")
        subs.append((start, end, zh, en))
    if errors:
        sys.exit("subtitles:\n" + "\n".join(errors))
    return subs


def stamp(t, sep=","):
    ms = round(t * 1000)
    return f"{ms // 3600000:02}:{ms // 60000 % 60:02}:{ms // 1000 % 60:02}{sep}{ms % 1000:03}"


def write_subs(ep, edit, cuts):
    subs = subtitles(cuts)
    (ep / "subtitles").mkdir(exist_ok=True)
    for lang, k in (("zh-TW", 2), ("en", 3)):
        text = "\n\n".join(f"{i}\n{stamp(s[0])} --> {stamp(s[1])}\n{s[k]}" for i, s in enumerate(subs, 1))
        (ep / "subtitles" / f"{lang}.srt").write_text(text + "\n", encoding="utf-8")
    lines = []
    for c, chapter in enumerate(edit["chapters"]):
        t = int(next(x["start"] for x in cuts if x["chapter"] == c) / FPS)
        lines.append(f"{t // 60:02}:{t % 60:02} {chapter['title']} {chapter['title_en']}")
    (ep / "chapters.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{len(subs)} subtitle lines, {len(lines)} chapters")


def ass(cut):
    """Burned-in place label (lower left) or episode title (centre)."""
    def clock(t):
        return f"0:00:{t:05.2f}"
    secs = cut["frames"] / FPS
    rows = []
    if cut.get("title"):
        big, *small = cut["title"]  # the small line is optional
        small = "".join(f"\\N{{\\fs110\\b0\\fsp14}}{x}" for x in small)
        rows.append(f"Dialogue: 0,{clock(0.2)},{clock(secs - 0.1)},Title,,0,0,0,,{{\\fad(400,300)}}{big}{small}")
    elif cut["label"]:
        zh, en = cut["label"]
        rows.append(f"Dialogue: 0,{clock(0.3)},{clock(min(secs - 0.1, 4.2))},Label,,0,0,0,,{{\\fad(350,350)}}{zh}\\N{{\\fs56\\b0\\fsp4}}{en}")
    if cut.get("note"):
        (zh, en), (fade_in, fade_out) = cut["note"], cut["note_fade"]
        rows.append(f"Dialogue: 0,{clock(0)},{clock(secs + 0.1)},Note,,0,0,0,,{{\\fad({fade_in},{fade_out + 100 * bool(fade_out)})}}{zh}\\N{{\\fs84\\b0\\fsp3}}{en}")
    if not rows:
        return None
    return "\n".join([
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 3840", "PlayResY: 2160", "[V4+ Styles]",
        "Format: Name,Fontname,Fontsize,PrimaryColour,OutlineColour,BackColour,Bold,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Spacing,Encoding",
        "Style: Title,Microsoft JhengHei,320,&H00FFFFFF,&H64000000,&H64000000,1,1,4,5,5,100,100,0,24,1",
        "Style: Label,Microsoft JhengHei,108,&H00FFFFFF,&H64000000,&H64000000,1,1,3,4,1,170,100,170,8,1",
        "Style: Note,Microsoft JhengHei,120,&H00FFFFFF,&H64000000,&H70000000,1,4,2,36,2,100,100,190,6,1",
        "[Events]", "Format: Layer,Start,End,Style,Name,MarginL,MarginR,MarginV,Effect,Text", *rows]) + "\n"


def name(cut):
    return re.sub(r"\W", "_", cut["clip"])  # safe inside ffmpeg filters and lists


def key(cut, *extra):
    keep = {k: v for k, v in cut.items() if k not in ("start", "chapter", "zh", "en", "span")}
    return hashlib.sha1(json.dumps([keep, extra], sort_keys=True, default=str).encode()).hexdigest()[:12]


def find_faces(args):
    cut, work = args
    out = work / f"faces{faces.VERSION}_{name(cut)}_{cut['in']}_{cut['frames']}.json"
    if not out.exists():
        out.write_text(json.dumps(faces.detect(cut["path"], cut["in"], cut["frames"])))
    return out


def in_box(box, area, t):
    x, y, w, h, *when = area
    t0, t1 = when or (0, 1e9)
    return x <= box[0] <= x + w and y <= box[1] <= y + h and t0 <= t <= t1


def blurred(cut, work):
    """{frame: [(cx, cy, w, h, level)]} to blur in this cut."""
    by_frame = faces.tracks(json.loads(find_faces((cut, work)).read_text()), cut["frames"])
    # "not_faces": areas (x, y, w, h in 0..1) of false alarms such as statues; "blur": areas always blurred;
    # both take an optional from/to, in seconds within the cut
    by_frame = {n: [b for b in boxes if not any(in_box(b, a, n / FPS) for a in cut.get("not_faces", []))]
                for n, boxes in by_frame.items()}
    for x, y, w, h, *when in cut.get("blur", []):
        t0, t1 = when or (0, 1e9)
        for n in range(cut["frames"]):
            if t0 <= n / FPS <= t1:
                by_frame.setdefault(n, []).append((x + w / 2, y + h / 2, w, h, faces.level(w)))
    # "blur_path": [w, h, [seconds, centre x, centre y], ...], an area that moves in a straight line between the points
    for w, h, *points in cut.get("blur_path", []):
        for (t0, x0, y0), (t1, x1, y1) in zip(points, points[1:]):
            for n in range(math.ceil(t0 * FPS), min(math.ceil(t1 * FPS), cut["frames"])):
                k = (n / FPS - t0) / (t1 - t0)
                by_frame.setdefault(n, []).append((x0 + (x1 - x0) * k, y0 + (y1 - y0) * k, w, h, faces.level(w)))
    return by_frame


def render(cut, work):
    """One cut as a finished 4K60 SDR clip. Returns its path."""
    by_frame = blurred(cut, work)
    out = work / f"cut_{name(cut)}_{key(cut, RENDER_VERSION, sorted(by_frame.items()))}.mp4"
    if out.exists():
        return out
    used = sorted({b[4] for boxes in by_frame.values() for b in boxes})
    blur = bool(used)
    graph = (f"[0:v]fps={faces.FPS},trim=end_frame={cut['frames']},"
             "libplacebo=w=3840:h=2160:colorspace=bt709:color_primaries=bt709:color_trc=bt709:range=tv:"
             "tonemapping=bt.2390:format=yuv420p,setsar=1[v]")
    if blur:
        k = len(used)
        graph += f";[v]split={k + 1}[pic0]" + "".join(f"[p{i}]" for i in range(k))
        graph += f";[1:v]split={k}" + "".join(f"[s{i}]" for i in range(k))
        for i, lv in enumerate(used):
            _, small, sigma = faces.LEVELS[lv]
            graph += (f";[p{i}]scale={small}:flags=area,gblur=sigma={sigma},scale=3840:2160:flags=bicubic,format=yuva420p[soft{i}]"
                      f";[s{i}]crop={faces.MASK_W}:{faces.MASK_H}:0:{lv * faces.MASK_H},scale=3840:2160:flags=bilinear,format=gray[m{i}]"
                      f";[soft{i}][m{i}]alphamerge[fog{i}];[pic{i}][fog{i}]overlay=shortest=1:format=yuv420[pic{i + 1}]")
        graph += f";[pic{k}]null[v]"
    tail = []
    text = ass(cut)
    if text:
        (work / f"{out.stem}.ass").write_text(text, encoding="utf-8")
        tail.append(f"ass={out.stem}.ass")
    if cut.get("fade_in"):
        tail.append("fade=in:0:30")
    if cut.get("fade_out") and not cut.get("end_card"):  # the animation fades out by itself
        tail.append(f"fade=out:{cut['frames'] - 75}:75")
    graph += f";[v]{','.join(tail + ['format=yuv420p'])}[out]"
    part = work / f"{out.stem}.part.mp4"
    cmd = ["ffmpeg", "-v", "error", "-y", "-init_hw_device", gpu(), "-filter_hw_device", "vk",
           *(["-hwaccel", "cuda"] if faces.yunet.nvidia()[0] else []),
           *(["-i", str(END_CARD)] if cut.get("end_card") else ["-ss", f"{cut['in']:.4f}", "-i", str(cut["path"])])]
    if blur:
        cmd += ["-f", "rawvideo", "-pix_fmt", "gray", "-s", f"{faces.MASK_W}x{faces.MASK_H * len(faces.LEVELS)}", "-r", faces.FPS, "-i", "-"]
    cmd += ["-filter_complex", graph, "-map", "[out]", "-frames:v", str(cut["frames"]), "-an",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-maxrate", "110M", "-bufsize", "160M",
            "-profile:v", "high", "-g", "60", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
            "-color_range", "tv", "-video_track_timescale", "60000", part.name]
    log = work / f"{out.stem}.log"
    with log.open("wb") as err:
        proc = subprocess.Popen(cmd, cwd=work, stdin=subprocess.PIPE, stderr=err)
        try:
            if blur:
                for n in range(cut["frames"]):
                    proc.stdin.write(faces.mask(by_frame.get(n, [])))
            proc.stdin.close()
        except OSError:
            pass  # ffmpeg stopped early; its exit code and log say why
        code = proc.wait()
    got = 0 if code else count_frames(part)
    if got != cut["frames"]:
        raise RuntimeError(f"{cut['clip']}: {got}/{cut['frames']} frames\n{log.read_text('utf-8', 'replace')[-1200:]}")
    log.unlink()
    part.replace(out)
    print(f"  {cut['clip']} {cut['frames'] / FPS:.1f}s{' faces' if blur else ''}", flush=True)
    return out


def count_frames(path):
    return int(run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries",
                    "stream=nb_read_packets", "-of", "csv=p=0", path]).stdout)


def meter(path, *before):
    return run(["ffmpeg", "-hide_banner", *before, "-i", path, "-map", "0:a:0", "-af", "ebur128", "-f", "null", "-"]
               ).stderr.decode("utf-8", "replace")


def loudness(path):
    return float(re.findall(r"I:\s+(-?[\d.]+|-inf) LUFS", meter(path))[-1])


def usual(path, *before):
    """The middle loudness, which one loud moment does not move; -70 for silence."""
    return median([float(x) for x in re.findall(r"M:\s*(-?[\d.]+)", meter(path, *before)) if float(x) > -70] or [-70])


def sample(frame):
    return round(frame * RATE / FPS)


def ambient(cut, work):
    """The cut's own sound, brought near one level without sudden loud moments, JOIN samples longer than its picture."""
    n = sample(cut["start"] + cut["frames"]) - sample(cut["start"])
    path, start = cut.get("sound") or (cut["path"], cut["in"])
    out = work / f"amb_{name(cut)}_{key(cut, n, AMBIENT, EVEN, JOIN)}.wav"
    if not out.exists():
        level = usual(path, "-ss", f"{start:.4f}", "-t", f"{n / RATE:.4f}")
        gain = max(-20, min(10, AMBIENT - level))
        run(["ffmpeg", "-v", "error", "-y", "-ss", f"{start:.4f}", "-i", path, "-map", "0:a:0", "-af",
             f"highpass=f=90,volume={gain:.1f}dB,{EVEN},volume={cut.get('volume', 0)}dB,alimiter=limit=0.7:level=0,aresample={RATE},atrim=end_sample={n + JOIN}",
             "-ac", "2", "-ar", RATE, "-c:a", "pcm_s16le", out])
    return out


def joined(cuts, parts):
    """The cuts' sounds in a row, each blended into the next, as blocks as long as the pictures."""
    up = np.linspace(0, 1, JOIN)[:, None]
    tail, before = np.zeros((JOIN, 2)), None
    for cut, part in zip(cuts, parts, strict=True):
        n = sample(cut["start"] + cut["frames"]) - sample(cut["start"])
        with wave.open(str(part)) as r:
            x = np.frombuffer(r.readframes(r.getnframes()), "<i2").reshape(-1, 2).astype(float)
        if len(x) < n + JOIN:  # the clip ends here: its last moment backwards fills the rest
            x = np.pad(x, ((0, n + JOIN - len(x)), (0, 0)), "symmetric")
        same = before and before["path"] == cut["path"] and abs(before["in"] + before["frames"] / FPS - cut["in"]) < 2 / FPS
        # equal power for two different sounds, a plain blend where one take simply goes on
        x[:JOIN] = x[:JOIN] * up + tail * (1 - up) if same else x[:JOIN] * np.sin(up * np.pi / 2) + tail * np.cos(up * np.pi / 2)
        if cut is cuts[-1]:
            x[:n][-JOIN:] *= 1 - up[-min(n, JOIN):]
        yield np.clip(x[:n], -32768, 32767).astype("<i2").tobytes()
        tail, before = x[n:], cut


def music_runs(edit, cuts):
    """[[bgm, start, end, seed]]: neighbouring chapters with the same "bgm" share one piece, "none" is silence."""
    runs = []
    for c, chapter in enumerate(edit["chapters"]):
        mine = [x for x in cuts if x["chapter"] == c]
        end = (mine[-1]["start"] + mine[-1]["frames"]) / FPS
        if runs and runs[-1][0] == chapter["bgm"]:
            runs[-1][2] = end
        else:
            runs.append([chapter["bgm"], mine[0]["start"] / FPS, end, chapter.get("bgm_seed")])
    return [r for r in runs if r[0] != "none"]


def sound(ep, edit, cuts, work):
    with ThreadPoolExecutor(8) as pool:
        parts = list(pool.map(lambda c: ambient(c, work), cuts))
    amb = work / "ambient.wav"
    with wave.open(str(amb), "wb") as w:
        w.setnchannels(2), w.setsampwidth(2), w.setframerate(RATE)
        for block in joined(cuts, parts):
            w.writeframes(block)
    runs = music_runs(edit, cuts)
    cmd, graph, names = ["ffmpeg", "-v", "error", "-y", "-i", amb], [], "[0:a]"
    for i, (style, start, end, seed) in enumerate(runs, 1):
        own = style not in bgm.STYLES
        loop = ROOT / style if own else work / f"bgm_{i}_{style}.wav"
        if not own and not loop.exists():
            bgm.write_loop(loop, seed or f"{ep.name}-{i}", style)
        gain, secs = MUSIC - loudness(loop), end - start
        cmd += ["-stream_loop", "0" if own else "-1", "-i", loop]
        graph.append(f"[{i}:a]atrim=end={secs:.3f},volume={gain:.1f}dB,afade=t=in:d=1.2,"
                     f"afade=t=out:st={max(0, secs - 2.5):.3f}:d=2.5,adelay={round(start * 1000)}:all=1[m{i}]")
        names += f"[m{i}]"
    mix = work / "mix.wav"
    graph.append(f"{names}amix=inputs={len(runs) + 1}:duration=first:normalize=0[out]")
    run(cmd + ["-filter_complex", ";".join(graph), "-map", "[out]", "-ar", RATE, "-c:a", "pcm_s24le", mix])
    out = work / "sound.wav"
    run(["ffmpeg", "-v", "error", "-y", "-i", mix, "-af",
         f"volume={FINAL - loudness(mix):.2f}dB,alimiter=limit=0.84:level=0,aresample={RATE}", "-c:a", "pcm_s24le", out])
    return out


def check(final, cuts):
    want = sum(c["frames"] for c in cuts)
    info = json.loads(run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", final]).stdout)
    v, a = info["streams"][0], info["streams"][1]
    got = (v["width"], v["height"], v["avg_frame_rate"], v["color_transfer"], v["pix_fmt"], count_frames(final))
    assert got == (3840, 2160, faces.FPS, "bt709", "yuv420p", want), f"{got}, expected {want} frames"
    assert abs(float(v["duration"]) - float(a["duration"])) < 0.1, "sound and picture differ in length"
    level = loudness(final)
    assert abs(level - FINAL) < 1.5, f"loudness {level} LUFS"
    size = int(info["format"]["size"]) / 1e9
    print(f"OK {final.with_name('final.mp4')}: {want / FPS:.1f}s, 3840x2160 59.94 fps, {level} LUFS, {size:.2f} GB")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("episode", type=Path)
    p.add_argument("--subs", action="store_true")
    p.add_argument("--only", nargs="+")
    a = p.parse_args()
    ep = a.episode.resolve()
    if not (ep / "edit.json").exists():
        sys.exit(f"missing {ep / 'edit.json'}: copy episodes/_template/edit.json and fill it in")
    gpu()  # a missing tool shows now, not halfway through
    edit, cuts = load(ep)
    write_subs(ep, edit, cuts)
    if a.subs:
        return
    work = ep / "_work"
    work.mkdir(exist_ok=True)
    todo = [c for c in cuts if not a.only or c["clip"] in a.only]
    card = yunet.nvidia()[0]
    print(f"{len(todo)} cuts, {sum(c['frames'] for c in todo) / FPS:.0f}s; finding faces on {card or 'the processor'}", flush=True)
    with ProcessPoolExecutor(3 if card else 6) as pool:  # more than 3 fill the memory of an 8 GB card and stall
        list(pool.map(find_faces, [(c, work) for c in todo]))
    print("rendering", flush=True)
    with ThreadPoolExecutor(3) as pool:
        clips = list(pool.map(lambda c: render(c, work), todo))
    if a.only:
        print("\n".join(map(str, clips)))
        return
    track = sound(ep, edit, cuts, work)
    (work / "list.txt").write_text("".join(f"file '{c.name}'\n" for c in clips), encoding="utf-8")
    part = ep / "final.part.mp4"  # an interrupted run never leaves a broken final.mp4 behind
    run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-i", work / "list.txt", "-i", track, "-map", "0:v", "-map", "1:a",
         # joining rounds each cut's start to a microsecond; over hundreds of cuts that adds up, so put every frame back on the grid
         "-c:v", "copy", "-bsf:v", "setts=pts=round(PTS/1001)*1001:dts=round(DTS/1001)*1001:duration=1001", "-c:a", "aac", "-b:a", "320k", "-movflags", "+faststart", part])
    check(part, cuts)
    part.replace(ep / "final.mp4")


if __name__ == "__main__":
    main()
