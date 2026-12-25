# /// script
# requires-python = ">=3.12"
# dependencies = ["pillow"]
# ///
"""Scan one day of footage: sort by capture time, emit raw_index.json + contact sheets (_preview/sheet_*.jpg).

Usage:
  uv run inspect_raw.py episodes/2026-01-01-tainan --source D:/footage/2026-01-01 --date 20260101
  uv run inspect_raw.py episodes/2026-01-01-tainan      # footage in the episode's own raw/ folder
"""
import argparse
import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image

VID_EXT = {".mp4", ".mov", ".mkv", ".m4v", ".webm", ".avi"}


def probe_media(path: Path) -> dict:
    cmd = [
        "ffprobe", "-v", "error",
        "-print_format", "json",
        "-show_format", "-show_streams",
        str(path),
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or f"ffprobe failed on {path.name}")
    data = json.loads(proc.stdout)
    fmt = data.get("format", {})
    tags = {k.lower(): v for k, v in (fmt.get("tags") or {}).items()}
    v_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), {})
    a_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    v_tags = {k.lower(): v for k, v in (v_stream.get("tags") or {}).items()}

    creation = tags.get("creation_time") or v_tags.get("creation_time")
    if not creation:
        creation = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat()

    duration = float(fmt.get("duration") or v_stream.get("duration") or 0.0)
    fps = 0.0
    rate = v_stream.get("avg_frame_rate") or v_stream.get("r_frame_rate") or "0/1"
    if "/" in rate:
        num, den = rate.split("/", 1)
        if float(den) > 0:
            fps = round(float(num) / float(den), 2)

    rotation = 0
    for sd in v_stream.get("side_data_list", []):
        if "rotation" in sd:
            rotation = int(sd["rotation"])
            break

    w = int(v_stream.get("width") or 0)
    h = int(v_stream.get("height") or 0)
    if abs(rotation) in (90, 270):
        w, h = h, w

    return {
        "file": path.name,
        "creation_time": creation,
        "duration": round(duration, 2),
        "width": w,
        "height": h,
        "fps": fps,
        "has_audio": a_stream is not None,
        "size_mb": round(path.stat().st_size / (1024 * 1024), 1),
    }


def make_preview(src: Path, work: Path) -> list[Path]:
    """About one small labelled frame per second (key frames only, so 4K stays fast)."""
    num = clip_no(src)
    label = (f"drawtext=fontfile='C\\:/Windows/Fonts/arialbd.ttf':text='{num} %{{pts\\:flt}}'"
             ":fontsize=18:fontcolor=yellow:borderw=2:x=3:y=3")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-skip_frame", "nokey", "-i", str(src), "-map", "0:v:0",
                    "-fps_mode", "passthrough", "-vf",
                    f"select='isnan(prev_selected_t)+gte(t-prev_selected_t\\,0.95)',scale=256:144,{label}",
                    "-q:v", "4", str(work / f"{src.stem}_%03d.jpg")], check=True)
    return sorted(work.glob(f"{src.stem}_*.jpg"))


def make_sheets(strips: list[list[Path]], out: Path) -> int:
    rows = [frames[i:i + 8] for frames in strips for i in range(0, len(frames), 8)]
    for old in out.glob("sheet_*.jpg"):
        old.unlink()
    for k in range(0, len(rows), 14):
        page = Image.new("RGB", (1600, 113 * 14), "#333")
        for y, row in enumerate(rows[k:k + 14]):
            for x, frame in enumerate(row):
                page.paste(Image.open(frame).resize((200, 112)), (x * 200, y * 113))
        page.save(out / f"sheet_{k // 14:02}.jpg", quality=80)
    return -(-len(rows) // 14)


def clip_no(path: Path) -> str:
    m = re.match(r"DJI_\d{14}_(\d{4})_", path.name)
    return m.group(1) if m else path.stem


def fmt_time(sec: float) -> str:
    m, s = divmod(int(round(sec)), 60)
    return f"{m:02d}:{s:02d}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Inspect raw Vlog clips and generate preview strips.")
    parser.add_argument("episode", help="Path to episode folder (e.g. episodes/2026-01-01-tainan)")
    parser.add_argument("--source", type=Path, help="Footage folder, read only (default: <episode>/raw)")
    parser.add_argument("--date", default="", help="Only clips whose file name has this date, e.g. 20260101")
    args = parser.parse_args()

    ep = Path(args.episode).resolve()
    raw = args.source or ep / "raw"
    files = sorted(p for p in raw.glob("*") if p.suffix.lower() in VID_EXT and args.date in p.name)
    if not files:
        sys.exit(f"no video files found in {raw}")
    out = ep / "_preview"
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp, ThreadPoolExecutor(6) as pool:
        items = list(pool.map(probe_media, files))
        order = sorted(range(len(files)), key=lambda i: (items[i]["creation_time"], files[i].name))
        strips = list(pool.map(lambda i: make_preview(files[i], Path(tmp)), order))
        sheets = make_sheets(strips, out)
    items = [{"clip": clip_no(files[i]), **items[i]} for i in order]
    total = sum(x["duration"] for x in items)
    (ep / "raw_index.json").write_text(json.dumps(
        {"source": str(raw), "clip_count": len(items), "total_video_seconds": round(total, 1), "clips": items},
        ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"{len(items)} clips, {fmt_time(total)} total, {sheets} sheets in {out}")
    for x in items:
        print(f"  {x['clip']} | {fmt_time(x['duration'])} | {x['width']}x{x['height']} | {x['fps']}fps | {x['file']}")


if __name__ == "__main__":
    main()
