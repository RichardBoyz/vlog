import { useSyncExternalStore } from "react";

import { chapterAt, clock, data } from "./data";

export type Note = {
  id: string;
  at: number;
  clock: string;
  where: string;
  film: string;
  text: string;
  added: number;
  changed: number;
  deleted?: boolean;
  kind?: Kind;
};
export type Kind = "add" | "edit" | "cut" | "trim";
export const KINDS: Record<Kind | "other", { label: string; ask: string }> = {
  add: { label: "加字幕", ask: "要加的字幕" },
  edit: { label: "改字幕", ask: "改成什麼？" },
  cut: { label: "刪整段", ask: "整段刪掉，可以不寫" },
  trim: { label: "刪部分", ask: "要刪哪一部分？" },
  other: { label: "其他", ask: "這裡要怎麼改？" },
};
/** What the running preview window can save. */
export const KIND_LIST = Object.entries(KINDS).filter(([kind]) => kind === "other" || data.kinds?.includes(kind));
export const kindOf = (kind: string) => (kind === "other" ? undefined : (kind as Kind));
/** The subtitle that was showing when the note was made. */
export const subtitleOf = ({ where }: Note) => where.match(/字幕「([\s\S]*)」$/)?.[1];
type Status = "saving" | "saved" | "offline";

// Notes are kept in this browser on every keystroke, and merged with the file on the computer by sync().
const key = `vlog-notes:${data.episode}`;
const notes = new Map<string, Note>();
let status: Status = "saving";
let stored = true;
let shown: Note[] = [];
let state: { notes: Note[]; status: Status; stored: boolean } = { notes: shown, status, stored };

const listeners = new Set<() => void>();
const publish = () => {
  shown = [...notes.values()].filter((note) => !note.deleted).sort((a, b) => b.added - a.added);
  state = { notes: shown, status, stored };
  listeners.forEach((listener) => listener());
};
export const useNotes = () =>
  useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => state,
  );

const newNote = (at: number, text = "", added = Date.now()): Note => {
  const cue = data.subtitles["zh-TW"].find(([start, end]) => start <= at && at < end);
  return {
    id: `${added}-${Math.random().toString(36).slice(2)}`,
    at,
    clock: `${clock(at)}.${Math.floor(at * 10) % 10}`,
    where: data.chapters[chapterAt(at)].zh + (cue ? `，字幕「${cue[2]}」` : ""),
    film: data.made,
    text,
    added,
    changed: added,
  };
};

try {
  // Notes from before syncing have only a time and a text. The time names them, so a copy that already is
  // on the computer is not added twice, and it wins because it changed later.
  (JSON.parse(localStorage.getItem(key) ?? "[]") as Note[])
    .map((note, i) => (note.id ? note : { ...newNote(note.at, note.text, Date.now() + i), id: `old-${Math.floor(note.at * 10)}`, changed: 1 }))
    .forEach((note) => notes.set(note.id, note));
} catch {
  stored = false;
}
const store = () => {
  try {
    localStorage.setItem(key, JSON.stringify([...notes.values()]));
  } catch {
    stored = false;
  }
};

let unsent = true;
let timer: ReturnType<typeof setTimeout>;
const later = (ms: number) => {
  clearTimeout(timer);
  timer = setTimeout(sync, ms);
};
export const sync = async () => {
  unsent = false;
  try {
    const reply = await fetch("notes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify([...notes.values()]),
      signal: AbortSignal.timeout?.(8000),
    });
    if (!reply.ok) throw new Error(String(reply.status));
    for (const note of (await reply.json()) as Note[]) {
      const mine = notes.get(note.id);
      if (!mine || note.changed > mine.changed) notes.set(note.id, note);
    }
    store();
    if (!unsent) status = "saved";
  } catch {
    unsent = true;
    status = "offline";
  }
  publish();
  later(unsent ? 1000 : 5000);
};

export const edit = (ids: string[], fields: Partial<Note>) => {
  for (const id of ids) {
    const note = notes.get(id)!;
    notes.set(id, { ...note, ...fields, changed: Math.max(Date.now(), note.changed + 1) });
  }
  store();
  unsent = true;
  status = "saving";
  publish();
  later(400);
};
export const remove = (ids: string[]) => edit(ids, { text: "", deleted: true });
export const add = (at: number, kind?: Kind) => {
  const note = { ...newNote(at), kind };
  notes.set(note.id, note);
  edit([note.id], {});
  return note.id;
};

document.addEventListener("visibilitychange", sync);
publish();
sync();

const written = () => shown.filter(({ text, kind }) => text.trim() || kind === "cut").sort((a, b) => a.at - b.at);
const asText = () =>
  [
    `# 修改意見：${data.title}`,
    "",
    `集數：episodes/${data.episode}`,
    "",
    ...written().map(({ clock, where, text, kind }) => `- ${clock}（${where}）${kind ? `【${KINDS[kind].label}】` : ""}${text.trim() && `：${text.trim().replaceAll("\n", "\n  ")}`}`),
    "",
  ].join("\n");
/** Returns how many notes were copied. */
export const copyAll = async () => {
  const count = written().length;
  if (!count) return 0;
  if (navigator.clipboard) await navigator.clipboard.writeText(asText());
  else {
    // browsers hide navigator.clipboard on plain http, e.g. when a phone opens the page over Tailscale
    const box = Object.assign(document.createElement("textarea"), { value: asText(), readOnly: true });
    document.body.append(box);
    box.select();
    const copied = document.execCommand("copy");
    box.remove();
    if (!copied) throw new Error("copy refused");
  }
  return count;
};
