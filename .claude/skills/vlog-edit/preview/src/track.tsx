import type { MouseEvent } from "react";

import { chapterAt, clock, data, type Chapter } from "./data";
import type { Note } from "./notes";

type Segment = Chapter & { index: number; end: number };

/** The trip as a strip: every chapter as long as it lasts, grouped by day, with the notes pinned on it.
 *  Hidden from screen readers and the keyboard, because the chapter and note lists do the same. */
export function Track({
  duration,
  time,
  notes,
  selected,
  seek,
  open,
}: {
  duration: number;
  time: number;
  notes: Note[];
  selected: string;
  seek: (at: number) => void;
  open: (note: Note) => void;
}) {
  const now = chapterAt(time);
  const days: Segment[][] = [];
  data.chapters.forEach((chapter, index) => {
    if (chapter.day || !days.length) days.push([]);
    days.at(-1)!.push({ ...chapter, index, end: data.chapters[index + 1]?.start ?? duration });
  });
  const within = ({ start, end }: Segment, at: number) => `${Math.min(100, Math.max(0, ((at - start) / (end - start)) * 100))}%`;

  // The pins are small and often overlap, so the nearest one is taken, and the next one of a pile on every further click.
  const pick = (event: MouseEvent<HTMLElement>) => {
    const pins = [...event.currentTarget.querySelectorAll<HTMLElement>("[data-note]")]
      .map((pin) => {
        const { left, width, bottom } = pin.getBoundingClientRect();
        return { note: notes.find(({ id }) => id === pin.dataset.note)!, away: Math.abs(event.clientX - left - width / 2), below: event.clientY - bottom };
      })
      .filter(({ away, below }) => away <= 16 && below <= 4)
      .sort((a, b) => a.away - b.away);
    if (!pins.length) return;
    event.stopPropagation();
    const pile = pins.filter(({ away }) => away <= 8).sort((a, b) => a.note.at - b.note.at);
    const current = pile.findIndex(({ note }) => note.id === selected);
    open(current < 0 ? pins[0].note : pile[(current + 1) % pile.length].note);
  };

  return (
    <div aria-hidden className="isolate flex gap-2 px-4 lg:px-0" onClickCapture={pick}>
      {duration > 0 &&
        days.map((segments) => (
          <div key={segments[0].index} className="grid min-w-0 gap-0.5" style={{ flex: `${segments.at(-1)!.end - segments[0].start} 1 0` }}>
            <div className="flex gap-0.5">
              {segments.map((segment) => (
                <div
                  key={segment.index}
                  title={`${segment.clock} ${segment.zh}`}
                  className="group relative flex h-11 min-w-0 cursor-pointer items-center"
                  style={{ flex: `${segment.end - segment.start} 1 0` }}
                  onClick={(event) => {
                    const box = event.currentTarget.getBoundingClientRect();
                    seek(segment.start + ((event.clientX - box.left) / box.width) * (segment.end - segment.start));
                  }}
                >
                  <div className={`w-full overflow-hidden bg-foreground/25 group-hover:bg-foreground/40 ${segment.index === now ? "h-5" : "h-2"}`}>
                    <div className="h-full bg-foreground" style={{ width: within(segment, time) }} />
                  </div>
                  {notes
                    .filter(({ at }) => at >= segment.start && at < segment.end)
                    .map((note) => (
                      <span
                        key={note.id}
                        data-note={note.id}
                        title={`${clock(note.at)} ${note.text}`}
                        className={`absolute top-0.5 -translate-x-1/2 rounded-full border-2 border-foreground bg-primary ${note.id === selected ? "z-10 size-4 outline-2 outline-foreground" : "size-3"}`}
                        style={{ left: within(segment, note.at) }}
                      />
                    ))}
                </div>
              ))}
            </div>
            <span className="truncate font-title text-sm font-bold">{segments[0].day}</span>
          </div>
        ))}
    </div>
  );
}
