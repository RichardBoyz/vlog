export type Chapter = { day: string | null; start: number; clock: string; zh: string; en: string };
export type Episode = { name: string; title: string; missing: string; cover: boolean };
type Cue = [start: number, end: number, text: string];

/** Written into the page by preview_page.py. */
export const data: {
  episode: string;
  title: string;
  description: string;
  made: string;
  version: number;
  subtitles: Record<"zh-TW" | "en" | "both", Cue[]>;
  chapters: Chapter[];
  episodes: Episode[];
  kinds?: string[]; // missing when the preview window was opened before this page was updated
} = JSON.parse(document.getElementById("data")!.textContent!);

const two = (n: number) => String(Math.floor(n)).padStart(2, "0");
export const clock = (seconds: number) => `${two(seconds / 60)}:${two(seconds % 60)}`;
export const chapterAt = (seconds: number) => Math.max(0, data.chapters.findLastIndex(({ start }) => start <= seconds + 0.05));
