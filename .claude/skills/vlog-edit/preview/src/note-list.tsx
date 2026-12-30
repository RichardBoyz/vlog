import { Check, CloudOff, Copy, LoaderCircle, Trash2, X } from "lucide-react";
import { useState } from "react";

import {
  AlertDialog,
  AlertDialogAction,
  AlertDialogCancel,
  AlertDialogContent,
  AlertDialogDescription,
  AlertDialogFooter,
  AlertDialogHeader,
  AlertDialogTitle,
} from "@/components/ui/alert-dialog";
import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Textarea } from "@/components/ui/textarea";

import { chapterAt, clock, data } from "./data";
import { copyAll, edit, KIND_LIST, kindOf, KINDS, remove, subtitleOf, useNotes, type Note } from "./notes";

const STATUS = {
  saving: [LoaderCircle, "儲存中"],
  saved: [Check, "已存到電腦，手機和電腦會同步"],
  offline: [CloudOff, "連不到電腦，先存在這台裝置，連上後會補存"],
} as const;

export function NoteList({ selected, open, play }: { selected: string; open: (note: Note) => void; play: () => void }) {
  const { notes, status, stored } = useNotes();
  const [deleting, setDeleting] = useState<Note[]>([]);
  const [copied, setCopied] = useState("");
  const [Icon, message] = STATUS[status];
  const change = (id: string, text: string) => {
    setCopied("");
    edit([id], { text });
  };
  const copy = () =>
    copyAll().then(
      (count) => setCopied(count ? `已複製 ${count} 則意見，可以直接貼上` : "還沒有寫內容的意見"),
      () => setCopied("瀏覽器不讓頁面複製"),
    );

  return (
    <div className="grid gap-4">
      <p role="status" className="flex items-center gap-2 text-muted-foreground">
        <Icon aria-hidden className="size-4 shrink-0" />
        {message}
      </p>
      {!stored && (
        <p role="alert" className="font-bold text-destructive">
          這個瀏覽器沒辦法暫存意見，看到「已存到電腦」之前先不要關掉頁面。
        </p>
      )}
      {!notes.length && (
        <div className="grid gap-1 py-6 text-base">
          <p className="font-title text-lg font-bold">還沒有意見</p>
          <p className="text-muted-foreground">看到想改的地方就按一顆按鈕，影片會停在那一刻等你寫，寫完按播放繼續。「刪整段」按了就記好，不用寫。</p>
        </div>
      )}
      <ol className="grid gap-3 px-0.5">
        {notes.map((note) => (
          <li
            key={note.id}
            className={`grid scroll-my-3 grid-cols-[1fr_auto_auto] border-l-4 border-primary bg-card ${note.id === selected ? "outline-2 outline-foreground" : ""}`}
          >
            <Button variant="ghost" className="h-11 min-w-0 justify-start rounded-none px-3 text-base" onClick={() => open(note)}>
              <time className="font-bold">{clock(note.at)}</time>
              <span className="truncate font-normal text-muted-foreground">{data.chapters[chapterAt(note.at)].zh}</span>
            </Button>
            {data.kinds && (
              <Select value={note.kind ?? "other"} onValueChange={(kind) => edit([note.id], { kind: kindOf(kind) })}>
                <SelectTrigger
                  aria-label={`${clock(note.at)} 意見的類別`}
                  className="rounded-none border-transparent px-2 font-medium hover:bg-muted data-[size=default]:h-11 dark:bg-transparent"
                >
                  <SelectValue />
                </SelectTrigger>
                <SelectContent position="popper" align="end">
                  {KIND_LIST.map(([kind, { label }]) => (
                    <SelectItem key={kind} value={kind} className="min-h-11 text-base">
                      {label}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            )}
            <Button
              variant="ghost"
              className="size-11 rounded-none text-muted-foreground"
              aria-label={`刪除 ${clock(note.at)} 的意見`}
              onClick={() => (note.text.trim() ? setDeleting([note]) : remove([note.id]))}
            >
              <X />
            </Button>
            {note.kind === "edit" && (
              <p className="col-span-3 px-3 pb-2 whitespace-pre-line text-muted-foreground">
                {subtitleOf(note) ? `原本：${subtitleOf(note)}` : "這一刻沒有字幕，請寫要改哪一句"}
              </p>
            )}
            <Textarea
              id={note.id}
              value={note.text}
              placeholder={KINDS[note.kind ?? "other"].ask}
              aria-label={`${clock(note.at)} 的意見`}
              className={`col-span-3 ${note.kind === "cut" ? "min-h-11" : "min-h-20"} rounded-none border-0 bg-transparent px-3 pt-0 pb-3 text-base focus-visible:ring-2 focus-visible:ring-ring md:text-base dark:bg-transparent`}
              onChange={(event) => change(note.id, event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) play();
              }}
            />
          </li>
        ))}
      </ol>
      {notes.length > 0 && (
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" className="h-11 px-4" onClick={copy}>
            <Copy /> 複製全部
          </Button>
          <Button variant="ghost" className="h-11 px-4 text-muted-foreground" onClick={() => setDeleting(notes)}>
            <Trash2 /> 全部刪除
          </Button>
        </div>
      )}
      <p role="status" className="text-muted-foreground">
        {copied}
      </p>

      <AlertDialog open={deleting.length > 0} onOpenChange={(open) => !open && setDeleting([])}>
        <AlertDialogContent>
          <AlertDialogHeader>
            <AlertDialogTitle className="font-title text-lg font-bold">
              {deleting.length === 1 ? `刪除 ${clock(deleting[0].at)} 的意見？` : `刪除全部 ${deleting.length} 則意見？`}
            </AlertDialogTitle>
            <AlertDialogDescription>手機和電腦都會刪掉，不能復原。</AlertDialogDescription>
          </AlertDialogHeader>
          <AlertDialogFooter>
            <AlertDialogCancel className="h-11 px-4">取消</AlertDialogCancel>
            <AlertDialogAction variant="destructive" className="h-11 px-4" onClick={() => remove(deleting.map(({ id }) => id))}>
              刪除
            </AlertDialogAction>
          </AlertDialogFooter>
        </AlertDialogContent>
      </AlertDialog>
    </div>
  );
}
