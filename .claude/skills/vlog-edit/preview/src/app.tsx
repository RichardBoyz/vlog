import { Film, MessageSquarePlus } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";

import { Button } from "@/components/ui/button";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { ToggleGroup, ToggleGroupItem } from "@/components/ui/toggle-group";

import { chapterAt, clock, data, type Episode } from "./data";
import { NoteList } from "./note-list";
import { add, sync, useNotes } from "./notes";
import { Track } from "./track";

const SUBTITLES = { "zh-TW": "中文", en: "English", both: "雙語", off: "關閉" };
const PANELS = { notes: "意見", chapters: "章節", about: "標題說明" };

const shortTitle = ({ title }: { title: string }) => title.split(/[｜|]/)[0].trim();

function EpisodeSelect({ pause }: { pause: () => void }) {
  const [chosen, setChosen] = useState(data.episode);
  useEffect(() => {
    const reset = () => setChosen(data.episode); // "back" would keep the other choice
    window.addEventListener("pageshow", reset);
    return () => window.removeEventListener("pageshow", reset);
  }, []);
  const open = async (name: string) => {
    setChosen(name);
    pause();
    await sync(); // the last words typed reach the computer before the page goes away
    location.href = `../${encodeURIComponent(name)}/`;
  };
  const row = (episode: Episode) => (
    <>
      <span className="grid aspect-video w-20 shrink-0 place-items-center bg-muted">
        {episode.cover ? (
          <img src={`../${encodeURIComponent(episode.name)}/thumbnail.jpg`} alt="" className="size-full object-cover" />
        ) : (
          <Film className="text-muted-foreground" />
        )}
      </span>
      <span className="grid min-w-0 text-left">
        <span className="truncate font-title text-base font-bold">{shortTitle(episode)}</span>
        <span className="text-sm text-muted-foreground">
          <time>{episode.name.slice(0, 10)}</time> {episode.missing}
        </span>
      </span>
    </>
  );
  return (
    <Select value={chosen} onValueChange={open}>
      <SelectTrigger aria-label="切換集數" className="max-w-full min-w-0 gap-3 border-transparent px-2 text-lg hover:border-input data-[size=default]:h-11 dark:bg-transparent">
        <SelectValue>
          <span className="truncate font-title font-black">{shortTitle(data.episodes.find(({ name }) => name === chosen)!)}</span>
        </SelectValue>
      </SelectTrigger>
      <SelectContent position="popper" align="start" className="w-md max-w-[calc(100vw-1rem)]">
        {data.episodes.map((episode) => (
          <SelectItem
            key={episode.name}
            value={episode.name}
            disabled={!!episode.missing && episode.name !== data.episode}
            textValue={shortTitle(episode)}
            className="min-h-14 gap-3 py-2 *:[span]:last:min-w-0 *:[span]:last:gap-3"
          >
            {row(episode)}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

function Chapters({ time, seek }: { time: number; seek: (at: number) => void }) {
  const now = chapterAt(time);
  return (
    <ol className="grid">
      {data.chapters.map((chapter, i) => (
        <li key={chapter.start} className="grid">
          {chapter.day && <h3 className="px-3 pt-5 pb-2 font-title text-lg font-black">{chapter.day}</h3>}
          <button
            type="button"
            aria-current={i === now || undefined}
            onClick={() => seek(chapter.start)}
            className="grid min-h-11 cursor-pointer grid-cols-[3.5rem_1fr] items-baseline border-t px-3 py-2 text-left outline-none hover:bg-accent focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-inset aria-[current]:bg-foreground aria-[current]:text-background"
          >
            <time className="text-sm">{chapter.clock}</time>
            <span className="grid">
              <span className="text-base font-medium">{chapter.zh}</span>
              <span lang="en" className="text-sm opacity-75">
                {chapter.en}
              </span>
            </span>
          </button>
        </li>
      ))}
    </ol>
  );
}

export function App() {
  const video = useRef<HTMLVideoElement>(null);
  const tracks = useRef<Record<string, TextTrack>>({});
  const [subtitles, setSubtitles] = useState("zh-TW");
  const [panel, setPanel] = useState("notes");
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [broken, setBroken] = useState(false);
  const { notes } = useNotes();

  useEffect(() => {
    for (const [lang, cues] of Object.entries(data.subtitles)) {
      const track = video.current!.addTextTrack("subtitles", SUBTITLES[lang as keyof typeof SUBTITLES], lang === "both" ? "zh-TW" : lang);
      for (const [start, end, text] of cues) track.addCue(new VTTCue(start, end, text.replaceAll("&", "&amp;").replaceAll("<", "&lt;")));
      tracks.current[lang] = track;
    }
  }, []);
  useEffect(() => {
    for (const [lang, track] of Object.entries(tracks.current)) track.mode = lang === subtitles ? "showing" : "disabled";
  }, [subtitles]);

  const seek = (at: number) => {
    video.current!.currentTime = at;
  };
  const play = () => void video.current!.play();
  const addNote = useCallback(async () => {
    video.current!.pause();
    if (document.fullscreenElement) await document.exitFullscreen();
    let id = "";
    flushSync(() => {
      setPanel("notes");
      id = add(video.current!.currentTime);
    });
    document.getElementById(id)?.focus();
  }, []);
  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      if (event.code !== "KeyN" || event.ctrlKey || event.metaKey || event.altKey || event.repeat) return;
      if ((event.target as Element).closest("textarea, [role=listbox], [role=alertdialog]")) return;
      event.preventDefault();
      addNote();
    };
    document.addEventListener("keydown", press);
    return () => document.removeEventListener("keydown", press);
  }, [addNote]);

  const now = data.chapters[chapterAt(time)];
  return (
    <div className="lg:grid lg:h-dvh lg:grid-cols-[minmax(0,1fr)_26rem] lg:grid-rows-[auto_minmax(0,1fr)]">
      <h1 className="sr-only">預覽：{data.title}</h1>
      <header className="flex min-w-0 px-2 py-1.5 lg:col-span-2">
        <EpisodeSelect pause={() => video.current!.pause()} />
      </header>

      {/* on a phone the pieces sit directly in the page, so the film can stay on top while the rest scrolls */}
      <div className="contents lg:grid lg:min-h-0 lg:content-start lg:gap-3 lg:overflow-y-auto lg:pb-4 lg:pl-4">
        <video
          ref={video}
          controls
          playsInline
          preload="metadata"
          src={`final.mp4?v=${data.version}`}
          poster="thumbnail.jpg"
          className="sticky top-0 z-10 aspect-video w-full bg-black lg:static lg:max-h-[calc(100dvh-15rem)]"
          onLoadedMetadata={(event) => setDuration(event.currentTarget.duration)}
          onTimeUpdate={(event) => setTime(event.currentTarget.currentTime)}
          onSeeking={(event) => setTime(event.currentTarget.currentTime)}
          // Without this the phone keeps the keyboard's focus in the note and scrolls back to it.
          onPlay={() => document.activeElement?.matches("textarea") && (document.activeElement as HTMLElement).blur()}
          onError={() => setBroken(true)}
        />
        <div className="grid gap-3 py-3 lg:py-0">
          {broken && (
            <p role="alert" className="px-4 font-bold text-destructive lg:px-0">
              影片打不開。請確認電腦上的預覽視窗還開著，再重新整理這一頁。
            </p>
          )}
          <div className="flex flex-wrap items-center justify-between gap-3 px-4 lg:px-0">
            <p className="flex min-w-0 items-baseline gap-3">
              <time className="text-muted-foreground">{clock(time)}</time>
              <span className="truncate font-title text-xl font-black">{now.zh}</span>
              <span lang="en" className="truncate text-sm text-muted-foreground max-sm:hidden">
                {now.en}
              </span>
            </p>
            <Button className="h-11 gap-2 px-5 text-base font-bold max-lg:w-full" onClick={addNote} aria-keyshortcuts="N">
              <MessageSquarePlus className="size-5" />
              <span>
                在 <time>{clock(time)}</time> 加意見
              </span>
              <kbd className="border border-current px-1.5 font-sans text-xs font-medium max-lg:hidden">N</kbd>
            </Button>
          </div>
          <Track duration={duration} time={time} notes={notes} seek={seek} />
          <div className="flex items-center gap-3 px-4 lg:px-0">
            <span id="subtitles" className="shrink-0 text-sm font-bold">
              字幕
            </span>
            <ToggleGroup type="single" variant="outline" spacing={0} aria-labelledby="subtitles" value={subtitles} onValueChange={(value) => value && setSubtitles(value)}>
              {Object.entries(SUBTITLES).map(([value, label]) => (
                <ToggleGroupItem key={value} value={value} className="h-11 min-w-14 data-[state=on]:bg-foreground data-[state=on]:text-background">
                  {label}
                </ToggleGroupItem>
              ))}
            </ToggleGroup>
          </div>
        </div>
      </div>

      <Tabs value={panel} onValueChange={setPanel} className="min-h-0 gap-0 lg:pr-4 lg:pl-6">
        <TabsList variant="line" className="w-full justify-start border-b px-4 p-0 group-data-horizontal/tabs:h-12 lg:px-0">
          {Object.entries(PANELS).map(([value, label]) => (
            <TabsTrigger key={value} value={value} className="h-full flex-none px-3 text-base group-data-horizontal/tabs:after:-bottom-px">
              {label}
              {value === "notes" && notes.length > 0 && <span className="bg-primary px-1.5 text-sm text-primary-foreground tabular-nums">{notes.length}</span>}
            </TabsTrigger>
          ))}
        </TabsList>
        <TabsContent value="notes" className="overflow-y-auto px-4 py-4 lg:px-0">
          <NoteList seek={seek} play={play} />
        </TabsContent>
        <TabsContent value="chapters" className="overflow-y-auto pb-6">
          <Chapters
            time={time}
            seek={(at) => {
              seek(at);
              play();
            }}
          />
        </TabsContent>
        <TabsContent value="about" className="overflow-y-auto px-4 py-4 text-base lg:px-0">
          <h2 className="font-title text-xl/normal font-black">{data.title}</h2>
          <p className="pt-3 break-words whitespace-pre-wrap">{data.description}</p>
        </TabsContent>
      </Tabs>
    </div>
  );
}
