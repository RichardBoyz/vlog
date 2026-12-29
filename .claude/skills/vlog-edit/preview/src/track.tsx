import { chapterAt, clock, data, type Chapter } from "./data";
import type { Note } from "./notes";

type Segment = Chapter & { index: number; end: number };

/** The trip as a strip: every chapter as long as it lasts, grouped by day, with the notes pinned on it.
 *  Hidden from screen readers and the keyboard, because the chapter and note lists do the same. */
export function Track({ duration, time, notes, seek }: { duration: number; time: number; notes: Note[]; seek: (at: number) => void }) {
  const now = chapterAt(time);
  const days: Segment[][] = [];
  data.chapters.forEach((chapter, index) => {
    if (chapter.day || !days.length) days.push([]);
    days.at(-1)!.push({ ...chapter, index, end: data.chapters[index + 1]?.start ?? duration });
  });
  const within = ({ start, end }: Segment, at: number) => `${Math.min(100, Math.max(0, ((at - start) / (end - start)) * 100))}%`;

  return (
    <div aria-hidden className="flex gap-2 px-4 lg:px-0">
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
                        title={`${clock(note.at)} ${note.text}`}
                        className="absolute top-0.5 size-3 -translate-x-1/2 rounded-full border-2 border-foreground bg-primary"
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
