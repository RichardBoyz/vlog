"""SRT utilities for multi-language YouTube Vlog subtitles.

Usage:
  python srt_tools.py validate subtitles/zh-TW.srt [--reference subtitles/zh-TW.srt]
  python srt_tools.py fix-overlap subtitles/zh-TW.srt
  python srt_tools.py extract subtitles/zh-TW.srt subtitles/_zh-TW.json
  python srt_tools.py apply subtitles/zh-TW.srt subtitles/_en.json subtitles/en.srt
"""
import argparse
import json
import re
import sys
from pathlib import Path

TS_RE = re.compile(
    r"^\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*-->\s*(\d{2}):(\d{2}):(\d{2})[,.](\d{3})\s*$"
)


def to_ms(h: str, m: str, s: str, ms: str) -> int:
    return ((int(h) * 60 + int(m)) * 60 + int(s)) * 1000 + int(ms)


def fmt_ms(total_ms: int) -> str:
    if total_ms < 0:
        total_ms = 0
    s, ms = divmod(total_ms, 1000)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def parse_srt(path: Path) -> list[dict]:
    raw = path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").strip()
    if not raw:
        return []
    blocks = re.split(r"\n\s*\n", raw)
    cues = []
    for idx, block in enumerate(blocks, start=1):
        lines = [line.rstrip() for line in block.split("\n")]
        if len(lines) < 3:
            raise ValueError(f"Block #{idx} has fewer than 3 lines: {lines!r}")
        m = TS_RE.match(lines[1])
        if not m:
            raise ValueError(f"Block #{idx} has invalid timestamp: {lines[1]!r}")
        start_ms = to_ms(*m.groups()[:4])
        end_ms = to_ms(*m.groups()[4:])
        text = "\n".join(lines[2:]).strip()
        cues.append({
            "id": idx,
            "start_ms": start_ms,
            "end_ms": end_ms,
            "start": fmt_ms(start_ms),
            "end": fmt_ms(end_ms),
            "text": text,
        })
    return cues


def write_srt(path: Path, cues: list[dict]) -> None:
    parts = []
    for i, c in enumerate(cues, start=1):
        parts.append(f"{i}\n{fmt_ms(c['start_ms'])} --> {fmt_ms(c['end_ms'])}\n{c['text']}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n\n".join(parts) + "\n", encoding="utf-8")


def cmd_validate(srt_path: Path, ref_path: Path | None) -> None:
    cues = parse_srt(srt_path)
    if not cues:
        sys.exit(f"ERROR: {srt_path} has no cues")

    errors = []
    warnings = []
    prev_end = -1
    for c in cues:
        if not c["text"]:
            errors.append(f"cue #{c['id']}: empty text")
        if c["end_ms"] <= c["start_ms"]:
            errors.append(f"cue #{c['id']}: end ({c['end']}) <= start ({c['start']})")
        if c["start_ms"] < prev_end:
            errors.append(f"cue #{c['id']}: overlaps previous cue ({c['start']} < {fmt_ms(prev_end)})")
        if 0 < (c["end_ms"] - c["start_ms"]) < 400:
            warnings.append(f"cue #{c['id']}: very short duration ({c['end_ms'] - c['start_ms']} ms)")
        prev_end = c["end_ms"]

    if ref_path:
        ref = parse_srt(ref_path)
        if len(cues) != len(ref):
            errors.append(f"cue count mismatch vs {ref_path.name}: {len(cues)} != {len(ref)}")
        else:
            for c, r in zip(cues, ref):
                if c["start_ms"] != r["start_ms"] or c["end_ms"] != r["end_ms"]:
                    errors.append(
                        f"cue #{c['id']}: timestamp mismatch ({c['start']}-->{c['end']} vs {r['start']}-->{r['end']})"
                    )

    for w in warnings[:10]:
        print(f"WARN: {w}", file=sys.stderr)
    if len(warnings) > 10:
        print(f"WARN: ... and {len(warnings) - 10} more warnings", file=sys.stderr)

    if errors:
        for e in errors[:20]:
            print(f"ERROR: {e}", file=sys.stderr)
        sys.exit(f"Validation failed with {len(errors)} error(s).")

    print(f"OK: {srt_path} ({len(cues)} cues, last end {cues[-1]['end']})")


def cmd_fix_overlap(srt_path: Path) -> None:
    cues = parse_srt(srt_path)
    fixed = 0
    for cur, nxt in zip(cues, cues[1:]):
        if cur["end_ms"] > nxt["start_ms"]:
            cur["end_ms"] = max(cur["start_ms"] + 100, nxt["start_ms"])
            fixed += 1
    write_srt(srt_path, cues)
    print(f"Fixed {fixed} overlap(s) and normalized {len(cues)} cues -> {srt_path}")


def cmd_extract(srt_path: Path, out_json: Path) -> None:
    cues = parse_srt(srt_path)
    payload = [{"id": c["id"], "start": c["start"], "end": c["end"], "text": c["text"]} for c in cues]
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Extracted {len(payload)} cues -> {out_json}")


def cmd_apply(ref_srt: Path, trans_json: Path, out_srt: Path) -> None:
    ref = parse_srt(ref_srt)
    data = json.loads(trans_json.read_text(encoding="utf-8-sig"))
    if isinstance(data, list):
        mapping = {int(item["id"]): str(item["text"]).strip() for item in data}
    elif isinstance(data, dict):
        mapping = {int(k): str(v).strip() for k, v in data.items()}
    else:
        sys.exit("ERROR: translated JSON must be a list of {id, text} or a dict of {id: text}")

    out_cues = []
    missing = []
    for c in ref:
        txt = mapping.get(c["id"], "")
        if not txt:
            missing.append(c["id"])
        out_cues.append({**c, "text": txt})

    if missing:
        sys.exit(f"ERROR: missing or empty translations for cue id(s): {missing[:15]}")

    write_srt(out_srt, out_cues)
    print(f"Applied {len(out_cues)} translated cues -> {out_srt}")


def main() -> None:
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate")
    v.add_argument("srt", type=Path)
    v.add_argument("--reference", type=Path)

    f = sub.add_parser("fix-overlap")
    f.add_argument("srt", type=Path)

    e = sub.add_parser("extract")
    e.add_argument("srt", type=Path)
    e.add_argument("out_json", type=Path)

    a = sub.add_parser("apply")
    a.add_argument("ref_srt", type=Path)
    a.add_argument("trans_json", type=Path)
    a.add_argument("out_srt", type=Path)

    args = p.parse_args()
    if args.cmd == "validate":
        cmd_validate(args.srt, args.reference)
    elif args.cmd == "fix-overlap":
        cmd_fix_overlap(args.srt)
    elif args.cmd == "extract":
        cmd_extract(args.srt, args.out_json)
    elif args.cmd == "apply":
        cmd_apply(args.ref_srt, args.trans_json, args.out_srt)


if __name__ == "__main__":
    main()
