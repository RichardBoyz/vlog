"""Find faces in one cut and turn them into soft mask frames (white = blur here)."""
import subprocess
from pathlib import Path

import cv2
import numpy as np

MODEL = Path(__file__).resolve().parents[1] / "models" / "face_detection_yunet_2023mar.onnx"
FPS = "60000/1001"
FULL_W, FULL_H = 3840, 2160
MID_W, MID_H = 2560, 1440
DET_W, DET_H = 1920, 1080
STEP = 2       # look at every 2nd output frame
FULL_STEP = 4  # and at every 4th in full size, for far faces 10 to 30 px wide, and in the middle size, for masks and caps
VERSION = 3    # raise it when detect() changes, so cached results are not used
MASK_W, MASK_H = 960, 540
# blur strength follows face size: too weak shows who it is, too strong turns a small face into a gray disc.
# (faces up to this many 4K pixels wide, size of the shrunken picture, blur there) = about 12, 35 and 90 px
LEVELS = ((60, "480:270", 1.5), (180, "240:135", 2.2), (1e9, "120:68", 2.8))
# best score a face needs, by its width in 4K pixels: large false alarms (food, trees, tickets) reach 0.88, large faces 0.9
KEEP = ((180, 0.6), (300, 0.78), (1e9, 0.89))
KEEP_SINGLE = 0.8  # a face seen only once needs at least this
GAP, TAIL = 30, 18         # output frames: longest gap filled, and how long a mask outlives its face


def detect(clip, start, frames):
    """[(frame, x, y, w, h, score)] in 0..1 picture units."""
    cv2.setNumThreads(4)
    cv2.utils.logging.setLogLevel(cv2.utils.logging.LOG_LEVEL_ERROR)  # it warns about each model it loads
    big = cv2.FaceDetectorYN.create(str(MODEL), "", (DET_W, DET_H), 0.5, 0.3, 5000)
    full = cv2.FaceDetectorYN.create(str(MODEL), "", (FULL_W, FULL_H), 0.5, 0.3, 5000)
    mid = cv2.FaceDetectorYN.create(str(MODEL), "", (MID_W, MID_H), 0.5, 0.3, 5000)
    # close-up faces are too large for the other passes, so look at a small copy as well
    small = cv2.FaceDetectorYN.create(str(MODEL), "", (640, 360), 0.6, 0.3, 5000)
    cmd = ["ffmpeg", "-v", "error", "-ss", f"{start:.4f}", "-i", str(clip), "-map", "0:v:0", "-vf",
           f"fps={FPS},trim=end_frame={frames},select=not(mod(n\\,{STEP})),scale={FULL_W}:{FULL_H}:flags=area,format=bgr24",
           "-fps_mode", "passthrough", "-f", "rawvideo", "-"]
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    found, n, size = [], 0, FULL_W * FULL_H * 3
    while len(buf := proc.stdout.read(size)) == size:
        img = np.frombuffer(buf, np.uint8).reshape(FULL_H, FULL_W, 3)
        for det, (w, h) in ((full, (FULL_W, FULL_H)), (mid, (MID_W, MID_H)), (big, (DET_W, DET_H)), (small, (640, 360))):
            if det in (full, mid) and n % FULL_STEP:
                continue
            res = det.detect(img if det is full else cv2.resize(img, (w, h), interpolation=cv2.INTER_AREA))[1]
            for r in res if res is not None else ():
                if det is small and r[2] < 60 or det is full and r[2] > 60 or det is mid and r[2] > 120:
                    continue
                found.append((n, r[0] / w, r[1] / h, r[2] / w, r[3] / h, float(r[14])))
        n += STEP
    if proc.wait() or not n:
        raise RuntimeError(f"could not read {clip}")
    return [tuple(float(v) if i else int(v) for i, v in enumerate(f)) for f in found]


def tracks(found, frames):
    """Join detections of the same face, fill the gaps, and return {frame: [(cx, cy, w, h, level)]}."""
    live, done = [], []
    by_frame = {}
    for f in found:
        by_frame.setdefault(f[0], []).append(f)
    for n in sorted(by_frame):
        done += [t for t in live if n - t[-1][0] > GAP]
        live = [t for t in live if n - t[-1][0] <= GAP]
        free = list(live)
        for _, x, y, w, h, score in sorted(by_frame[n], key=lambda f: -f[5]):
            cx, cy = x + w / 2, y + h / 2

            def far(t):
                m, tcx, tcy, tw, th, _ = t[-1]
                slack = 1 + (n - m) / 15  # the longer unseen, the further it may have moved
                if not 0.5 < w / tw < 2:
                    return 9
                return max(abs(cx - tcx) / max(w, tw), abs(cy - tcy) / max(h, th)) / slack

            best = min(free, key=far, default=None)
            if best is not None and far(best) < 1:
                best.append((n, cx, cy, w, h, score))
                free.remove(best)
            else:
                live.append([(n, cx, cy, w, h, score)])
    out = {}
    for t in done + live:
        widest = max(p[3] for p in t)
        need = next(score for upto, score in KEEP if widest * 3840 <= upto)
        if max(p[5] for p in t) < (max(need, KEEP_SINGLE) if len(t) == 1 else need):
            continue
        ns = [p[0] for p in t]
        span = np.arange(max(0, ns[0] - TAIL), min(frames, ns[-1] + STEP + TAIL))
        cols = [np.interp(span, ns, [p[i] for p in t]) for i in (1, 2, 3, 4)]
        lv = level(widest)  # one level per face, so the look does not jump
        for n, *box in zip(span, *cols):
            out.setdefault(int(n), []).append((*map(float, box), lv))
    return out


def level(w):
    return next(i for i, (widest, *_) in enumerate(LEVELS) if w * 3840 <= widest)


def mask(boxes):
    """One gray picture per level, stacked: solid over each face, fading to nothing around it."""
    stack = np.zeros((len(LEVELS), MASK_H, MASK_W), np.float32)
    for cx, cy, w, h, lv in boxes:
        m = stack[lv]
        cx, cy = cx * MASK_W, cy * MASK_H
        ax, ay = max(3.0, w * MASK_W * 0.72), max(3.5, h * MASK_H * 0.72)
        x0, x1 = max(0, int(cx - ax * 1.4) - 1), min(MASK_W, int(cx + ax * 1.4) + 2)
        y0, y1 = max(0, int(cy - ay * 1.4) - 1), min(MASK_H, int(cy + ay * 1.4) + 2)
        if x0 >= x1 or y0 >= y1:
            continue
        yy, xx = np.mgrid[y0:y1, x0:x1]
        d = np.sqrt(((xx - cx) / ax) ** 2 + ((yy - cy) / ay) ** 2)
        m[y0:y1, x0:x1] = np.maximum(m[y0:y1, x0:x1], np.clip((1.4 - d) / 0.4, 0, 1))
    return (stack * 255).astype(np.uint8).tobytes()
