#!/usr/bin/env python3
"""Get an episode ready to be watched with its subtitles, on this computer and on a phone, while noting changes.

Usage: uv run .claude/skills/vlog-edit/scripts/preview_page.py episodes/<episode>

Makes a 1080p copy for the phone. 開啟預覽.cmd in the project folder starts preview_server.py, which serves page() for every episode.
"""
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "vlog-subtitles" / "scripts"))
from srt_tools import parse_srt  # noqa: E402

PAGE = Path(__file__).resolve().parents[1] / "preview" / "page.html"  # built from preview/src, see docs/manual.md


def phone_film(ep):
    """The 1080p copy, or None when it is missing or older than the film."""
    film, small = ep / "final.mp4", ep / "_phone" / "final.mp4"
    return small if film.exists() and small.exists() and small.stat().st_mtime >= film.stat().st_mtime else None


def make_phone_film(ep):
    out = ep / "_phone"
    out.mkdir(exist_ok=True)
    part = out / "part.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-stats", "-y", "-hwaccel", "auto", "-i", ep / "final.mp4",
                    "-vf", "scale=1920:1080,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    "-maxrate", "8M", "-bufsize", "16M", "-g", "120", "-c:a", "aac", "-b:a", "160k",
                    "-movflags", "+faststart", part], check=True)
    part.replace(out / "final.mp4")


def episodes(root):
    """Every episode folder, newest first."""
    return sorted((ep for ep in root.iterdir() if ep.is_dir() and ep.name[0] not in "_."), reverse=True)


def choices(root):
    """What the page's menu shows; "missing" says why an episode cannot be watched."""
    options = []
    for ep in episodes(root):
        try:
            title = str(json.loads((ep / "metadata.json").read_text(encoding="utf-8"))["title"])
        except (OSError, ValueError, KeyError):  # an episode still being made does not stop the others
            title = ep.name
        missing = "" if phone_film(ep) else "還沒準備好" if (ep / "final.mp4").exists() else "沒有成片"
        options.append({"name": ep.name, "title": title, "missing": missing, "cover": (ep / "thumbnail.jpg").exists()})
    return options


def page(ep):
    meta = json.loads((ep / "metadata.json").read_text(encoding="utf-8"))
    plan = json.loads((ep / "edit.json").read_text(encoding="utf-8"))["chapters"]
    clocks = [line.split(" ", 1)[0] for line in (ep / "chapters.txt").read_text(encoding="utf-8").splitlines() if line.strip()]
    chapters = []
    for i, (chapter, clock) in enumerate(zip(plan, clocks, strict=True)):
        start = 0
        for part in clock.split(":"):
            start = start * 60 + int(part)
        # a title card after the opening starts a new day
        day = next((cut["title"][0] for cut in chapter["cuts"] if i and "title" in cut), None)
        chapters.append({"day": day, "start": start, "clock": clock, "zh": chapter["title"], "en": chapter["title_en"]})
    subtitles = {lang: [[c["start_ms"] / 1000, c["end_ms"] / 1000, c["text"]]
                        for c in parse_srt(ep / "subtitles" / f"{lang}.srt")] for lang in ("zh-TW", "en")}
    # one track for both, because the browser decides the order of two tracks itself
    subtitles["both"] = [[*zh[:2], f"{zh[2]}\n{en[2]}"] for zh, en in zip(subtitles["zh-TW"], subtitles["en"], strict=True)]
    changed = (ep / "final.mp4").stat().st_mtime
    data = {"episode": ep.name, "title": meta["title"], "description": meta["description"],
            "made": datetime.fromtimestamp(changed).strftime("%Y-%m-%d %H:%M"),
            "version": int(changed),  # in the film's address, so a new cut is not played from the cache
            "subtitles": subtitles, "chapters": chapters, "episodes": choices(ep.parent)}
    head, tail = PAGE.read_text(encoding="utf-8").split("@DATA@")
    return head + json.dumps(data, ensure_ascii=False).replace("<", "\\u003c") + tail


if __name__ == "__main__":
    ep = Path(sys.argv[1]).resolve()
    if not (ep / "final.mp4").exists():
        sys.exit(f"找不到 {ep / 'final.mp4'}，先跑 make_vlog.py")
    page(ep)  # stops here if something the page needs is missing
    if not phone_film(ep):
        make_phone_film(ep)
    print("OK 點兩下專案資料夾的 開啟預覽.cmd；已經開著就重新整理頁面")
