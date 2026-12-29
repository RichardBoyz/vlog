#!/usr/bin/env python3
"""Get an episode ready to be watched with its subtitles, on this computer and on a phone, while noting changes.

Usage: uv run .claude/skills/vlog-edit/scripts/preview_page.py episodes/<episode>

Makes a 1080p copy for the phone and 開啟預覽.cmd, which starts preview_server.py. That one serves page().
"""
import html
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "vlog-subtitles" / "scripts"))
from srt_tools import parse_srt  # noqa: E402

PAGE = """<!DOCTYPE html>
<html lang="zh-Hant-TW">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>預覽：@TITLE@</title>
<style>
:root {
  color-scheme: light dark;
  --page: light-dark(#f1f5f8, #10222d);
  --ink: light-dark(#13303f, #e4edf2);
  --quiet: light-dark(#4a6270, #a3b7c2);
  --line: light-dark(#c9d5dc, #2c4555);
  --hover: light-dark(#e0e9ee, #1b3341);
  --now: light-dark(#b8141b, #ff8a80);  /* only marks what is playing or chosen */
}
* { box-sizing: border-box; margin: 0; }
body { background: var(--page); color: var(--ink); font: 1rem/1.6 "Noto Sans TC", "Microsoft JhengHei", "PingFang TC", sans-serif; }
.layout { display: grid; gap: 1.5rem; }
.film { display: grid; gap: .75rem; min-width: 0; align-content: start; }
.film fieldset, .about { padding-inline: 1rem; }
video { display: block; width: 100%; aspect-ratio: 16 / 9; max-height: calc(100vh - 4.5rem); background: #000; }
video::cue { font-family: "Noto Sans TC", "Microsoft JhengHei", sans-serif; background: rgb(8 8 8 / .75); color: #fff; }
.about { display: grid; gap: 1.25rem; align-content: start; padding-bottom: 2rem; }
fieldset { border: 0; padding-block: 0; display: flex; flex-wrap: wrap; align-items: center; gap: .25rem 1.25rem; }
legend { float: left; font-weight: 700; }
label { display: flex; align-items: center; gap: .5rem; min-height: 44px; cursor: pointer; }
input { accent-color: var(--now); width: 1.1rem; height: 1.1rem; }
h1 { font: 900 clamp(1.35rem, 2.2vw, 1.9rem)/1.4 "Noto Serif TC", "PMingLiU", serif; word-break: keep-all; overflow-wrap: anywhere; }
.description { white-space: pre-wrap; overflow-wrap: anywhere; max-width: 72ch; }
aside { padding: 0 1rem 1rem; }
h2, h3 { font: 900 1.1rem/1.4 "Noto Serif TC", "PMingLiU", serif; }
h3 { font-size: 1rem; padding: 1rem .5rem .35rem; }
ol { list-style: none; padding: 0; }
button { font: inherit; color: inherit; background: none; border: 0; min-height: 44px; cursor: pointer; transition: background-color .15s; }
button:hover { background: var(--hover); }
time { font-variant-numeric: tabular-nums; }

.notes { display: grid; gap: .75rem; padding-bottom: 1.5rem; }
.add { position: sticky; top: 0; z-index: 1; background: var(--page); padding-block: 1rem .25rem; display: grid; }
.add button { background: var(--ink); color: var(--page); font-weight: 700; }
.add button:hover { background: var(--quiet); }
.hint, #unsaved { font-size: .9rem; }
.hint { color: var(--quiet); }
#notes { display: grid; gap: .75rem; }
#notes li { display: grid; grid-template-columns: 1fr auto; border: 1px solid var(--line); }
#notes button { padding-inline: .75rem; text-align: start; }
#notes time { font-weight: 700; }
#notes .remove { color: var(--quiet); }
textarea { grid-column: 1 / -1; font: inherit; color: inherit; background: light-dark(#fff, #0b1a23); border: 0; border-top: 1px solid var(--line);
  padding: .6rem .75rem; min-height: 4.5rem; resize: vertical; field-sizing: content; }
.export { display: flex; flex-wrap: wrap; gap: .5rem; }
.export button { border: 1px solid var(--quiet); padding-inline: .9rem; }
[hidden] { display: none !important; }

nav button { display: grid; grid-template-columns: 3.25rem 1fr; gap: .5rem; align-items: baseline; text-align: start;
  width: 100%; padding: .4rem .5rem; border-top: 1px solid var(--line); }
nav time, nav small { color: var(--quiet); }
nav small { display: block; font-size: .85rem; line-height: 1.35; }
nav b { font-weight: 500; }
nav [aria-current] :is(time, b) { color: var(--now); }
nav [aria-current] b { font-weight: 700; }
:focus-visible { outline: 3px solid var(--now); outline-offset: -3px; }
#problem, #unsaved { color: var(--now); font-weight: 700; }
@media (min-width: 1100px) {
  .layout { grid-template: "film side" auto "about side" 1fr / minmax(0, 1fr) 24rem; }
  .film { grid-area: film; }
  .about { grid-area: about; }
  aside { grid-area: side; align-self: start; position: sticky; top: 0; max-height: 100vh; overflow-y: auto; scrollbar-width: thin; }
}
@media (prefers-reduced-motion: reduce) { * { transition: none !important; } }
</style>
</head>
<body>
<main class="layout">
  <div class="film">
    <video controls playsinline preload="metadata" src="final.mp4?v=@VERSION@" poster="thumbnail.jpg"></video>
    <p id="problem" role="alert" hidden>影片打不開。請確認電腦上的預覽視窗還開著，再重新整理這一頁。</p>
    <fieldset>
      <legend>字幕</legend>
      <label><input type="radio" name="subs" value="zh-TW" checked>中文</label>
      <label><input type="radio" name="subs" value="en">English</label>
      <label><input type="radio" name="subs" value="both">中英一起</label>
      <label><input type="radio" name="subs" value="">關閉</label>
    </fieldset>
  </div>
  <aside>
    <section class="notes" aria-label="意見">
      <div class="add"><button type="button" id="add">在 <time>00:00</time> 加意見</button></div>
      <p class="hint">也可以按鍵盤 N。影片會暫停，寫完直接按播放，或按 Ctrl+Enter。</p>
      <p id="unsaved" role="alert" hidden>這個瀏覽器沒辦法暫存意見，看到「已存到電腦」之前先不要關掉頁面。</p>
      <p id="saved" class="hint" role="status"></p>
      <ol id="notes"></ol>
      <div class="export" hidden>
        <button type="button" id="copy">複製全部</button>
        <button type="button" id="clear">全部刪除</button>
      </div>
      <p id="done" class="hint" role="status"></p>
    </section>
    <nav aria-labelledby="chapters"><h2 id="chapters">章節</h2></nav>
  </aside>
  <section class="about" aria-label="標題和說明">
    <h1>@TITLE@</h1>
    <p class="description">@DESCRIPTION@</p>
  </section>
</main>
<script>
const { subtitles, chapters, episode, title, made } = @DATA@;
const video = document.querySelector("video"), nav = document.querySelector("nav");

// The cues are in the page because browsers refuse <track> files on pages opened from disk.
const tracks = Object.entries(subtitles).map(([lang, cues]) => {
  const track = video.addTextTrack("subtitles", { "zh-TW": "中文", en: "English", both: "中英一起" }[lang], lang === "both" ? "zh-TW" : lang);
  for (const [start, end, text] of cues) track.addCue(new VTTCue(start, end, text.replaceAll("&", "&amp;").replaceAll("<", "&lt;")));
  return { lang, track };
});
const subs = document.querySelectorAll("[name=subs]");
const showSubs = () => {
  const chosen = document.querySelector("[name=subs]:checked").value;
  for (const { lang, track } of tracks) track.mode = lang === chosen ? "showing" : "disabled";
};
subs.forEach(input => input.addEventListener("change", showSubs));
showSubs();

let list;
const buttons = chapters.map(({ day, start, clock, zh, en }) => {
  if (day || !list) {
    if (day) nav.append(Object.assign(document.createElement("h3"), { textContent: day }));
    nav.append(list = document.createElement("ol"));
  }
  const button = document.createElement("button"), name = document.createElement("span");
  name.append(Object.assign(document.createElement("b"), { textContent: zh }), Object.assign(document.createElement("small"), { textContent: en, lang: "en" }));
  button.append(Object.assign(document.createElement("time"), { textContent: clock }), name);
  button.addEventListener("click", () => { video.currentTime = start; video.play(); });
  const item = document.createElement("li");
  item.append(button);
  list.append(item);
  return button;
});
const chapterAt = seconds => chapters.findLastIndex(({ start }) => start <= seconds + .05);
const markChapter = () => {
  const now = chapterAt(video.currentTime);
  buttons.forEach((button, i) => i === now ? button.setAttribute("aria-current", "true") : button.removeAttribute("aria-current"));
};
video.addEventListener("timeupdate", markChapter);
video.addEventListener("seeking", markChapter);
markChapter();
// Without this the phone keeps the keyboard's focus in the note and scrolls back to it.
video.addEventListener("play", () => { if (document.activeElement.matches("textarea")) document.activeElement.blur(); });
video.addEventListener("error", () => { document.querySelector("#problem").hidden = false; });

// Notes: kept in this browser on every keystroke, and merged with the file on the computer by sync().
const key = `vlog-notes:${episode}`, $ = id => document.getElementById(id), exports = document.querySelector(".export");
const clock = seconds => `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
const newNote = (at, text = "", added = Date.now()) => {
  const cue = subtitles["zh-TW"].find(([start, end]) => start <= at && at < end);
  return { id: `${added}-${Math.random().toString(36).slice(2)}`, at, clock: `${clock(at)}.${Math.floor(at * 10) % 10}`,
    where: chapters[chapterAt(at)].zh + (cue ? `，字幕「${cue[2]}」` : ""), film: made, text, added, changed: added };
};
const notes = new Map();
try {
  // notes from before syncing have only a time and a text
  (JSON.parse(localStorage.getItem(key)) ?? []).map((note, i) => note.id ? note : newNote(note.at, note.text, Date.now() + i))
    .forEach(note => notes.set(note.id, note));
} catch { $("unsaved").hidden = false; }
const store = () => { try { localStorage.setItem(key, JSON.stringify([...notes.values()])); } catch { $("unsaved").hidden = false; } };
const shown = () => [...notes.values()].filter(note => !note.deleted).sort((a, b) => b.added - a.added);

const items = new Map();
const noteItem = ({ id, at }) => {
  const item = document.createElement("li"), time = document.createElement("button"), remove = document.createElement("button"), text = document.createElement("textarea");
  time.type = remove.type = "button";
  time.append(Object.assign(document.createElement("time"), { textContent: clock(at) }), ` ${chapters[chapterAt(at)].zh}`);
  time.addEventListener("click", () => { video.currentTime = at; });
  remove.className = "remove";
  remove.textContent = "刪除";
  remove.addEventListener("click", () => {
    if (!text.value.trim() || confirm("刪除這則意見？")) edit([id], { text: "", deleted: true });
  });
  text.placeholder = "這裡要怎麼改？";
  text.setAttribute("aria-label", `${clock(at)} 的意見`);
  text.addEventListener("input", () => edit([id], { text: text.value }));
  text.addEventListener("keydown", event => {
    if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) video.play();
  });
  item.append(time, remove, text);
  return item;
};
// Touches only what differs, so a sync does not disturb the note being written.
const showNotes = () => {
  const list = shown(), ids = new Set(list.map(({ id }) => id));
  for (const [id, item] of items) if (!ids.has(id)) { item.remove(); items.delete(id); }
  list.forEach((note, i) => {
    if (!items.has(note.id)) items.set(note.id, noteItem(note));
    const item = items.get(note.id), text = item.querySelector("textarea");
    if ($("notes").children[i] !== item) $("notes").insertBefore(item, $("notes").children[i] ?? null);
    if (text.value !== note.text) text.value = note.text;
  });
  exports.hidden = !list.length;
};

let unsent = true, timer;
const later = ms => { clearTimeout(timer); timer = setTimeout(sync, ms); };
const sync = async () => {
  unsent = false;
  try {
    const reply = await fetch("notes", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify([...notes.values()]), signal: AbortSignal.timeout(8000) });
    if (!reply.ok) throw new Error(reply.status);
    for (const note of await reply.json()) if (!(notes.get(note.id)?.changed >= note.changed)) notes.set(note.id, note);
    store();
    showNotes();
    if (!unsent) $("saved").textContent = "已存到電腦，手機和電腦會自動同步。";
  } catch {
    unsent = true;
    $("saved").textContent = "連不到電腦，意見先存在這台裝置，連上後會自動補存。";
  }
  later(unsent ? 1000 : 5000);
};
const edit = (ids, fields) => {
  for (const id of ids) {
    const note = notes.get(id);
    notes.set(id, { ...note, ...fields, changed: Math.max(Date.now(), note.changed + 1) });
  }
  store();
  showNotes();
  unsent = true;
  $("saved").textContent = "儲存中…";
  $("done").textContent = "";
  later(400);
};
document.addEventListener("visibilitychange", sync);

const addNote = async () => {
  video.pause();
  if (document.fullscreenElement) await document.exitFullscreen();
  const note = newNote(video.currentTime);
  notes.set(note.id, note);
  edit([note.id], {});
  items.get(note.id).querySelector("textarea").focus();
};
$("add").addEventListener("click", addNote);
document.addEventListener("keydown", event => {
  if (event.code !== "KeyN" || event.ctrlKey || event.metaKey || event.altKey || event.repeat || event.target.matches("textarea")) return;
  event.preventDefault();
  addNote();
});
const markTime = () => { $("add").querySelector("time").textContent = clock(video.currentTime); };
video.addEventListener("timeupdate", markTime);
video.addEventListener("seeking", markTime);

const written = () => shown().filter(({ text }) => text.trim()).sort((a, b) => a.at - b.at);
const asText = () => [`# 修改意見：${title}`, "", `集數：episodes/${episode}`, "",
  ...written().map(({ clock, where, text }) => `- ${clock}（${where}）：${text.trim().replaceAll("\\n", "\\n  ")}`), ""].join("\\n");
const copyText = async text => {
  if (navigator.clipboard) return navigator.clipboard.writeText(text);
  // browsers hide navigator.clipboard on plain http, e.g. when a phone opens the page over Tailscale
  const box = Object.assign(document.createElement("textarea"), { value: text, readOnly: true });
  document.body.append(box);
  box.select();
  const copied = document.execCommand("copy");
  box.remove();
  if (!copied) throw new Error("copy refused");
};
$("copy").addEventListener("click", async () => {
  const count = written().length;
  try {
    if (count) await copyText(asText());
    $("done").textContent = count ? `已複製 ${count} 則意見，可以直接貼上。` : "還沒有寫內容的意見。";
  } catch { $("done").textContent = "瀏覽器不讓頁面複製。"; }
});
$("clear").addEventListener("click", () => {
  const ids = shown().map(({ id }) => id);
  if (confirm(`刪除全部 ${ids.length} 則意見？手機和電腦都會刪掉，不能復原。`)) edit(ids, { text: "", deleted: true });
});
showNotes();
sync();
</script>
</body>
</html>
"""


START = r"""@echo off
uv run "%~dp0..\..\.claude\skills\vlog-edit\scripts\preview_server.py" "%~dp0."
if errorlevel 1 pause
"""


def phone_film(ep):
    """The 1080p copy, or None when it is missing or older than the film."""
    film, small = ep / "final.mp4", ep / "_phone" / "final.mp4"
    return small if small.exists() and small.stat().st_mtime >= film.stat().st_mtime else None


def make_phone_film(ep):
    out = ep / "_phone"
    out.mkdir(exist_ok=True)
    part = out / "part.mp4"
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-stats", "-y", "-hwaccel", "auto", "-i", ep / "final.mp4",
                    "-vf", "scale=1920:1080,format=yuv420p", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                    "-maxrate", "8M", "-bufsize", "16M", "-g", "120", "-c:a", "aac", "-b:a", "160k",
                    "-movflags", "+faststart", part], check=True)
    part.replace(out / "final.mp4")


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
    made = datetime.fromtimestamp((ep / "final.mp4").stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    data = json.dumps({"subtitles": subtitles, "chapters": chapters, "episode": ep.name, "title": meta["title"], "made": made}, ensure_ascii=False).replace("<", "\\u003c")
    head, tail = PAGE.split("@DATA@")
    head = head.replace("@VERSION@", str(int((ep / "final.mp4").stat().st_mtime)))  # a new cut is not played from the cache
    for key in ("title", "description"):
        head = head.replace(f"@{key.upper()}@", html.escape(meta[key]))
    return head + data + tail


if __name__ == "__main__":
    ep = Path(sys.argv[1]).resolve()
    if not (ep / "final.mp4").exists():
        sys.exit(f"找不到 {ep / 'final.mp4'}，先跑 make_vlog.py")
    page(ep)  # stops here if something the page needs is missing
    if not phone_film(ep):
        make_phone_film(ep)
    start = ep / "開啟預覽.cmd"
    start.write_text(START, encoding="ascii", newline="\r\n")
    print(start)
