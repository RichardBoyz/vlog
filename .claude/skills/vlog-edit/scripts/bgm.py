"""Original background loop, no third-party material."""
import math
import random
import subprocess
from array import array

HZ = 22050
BARS = 16
MAJOR, MINOR = (0, 2, 4, 5, 7, 9, 11), (0, 2, 3, 5, 7, 8, 10)
# tempo, scale, chord roots (scale steps, one per bar), plucks per beat, drums, overtones of the pluck
STYLES = {
    "calm": (76, MAJOR, (0, 5, 3, 4), 1, False, (1, 0.25)),
    "bright": (112, MAJOR, (0, 4, 5, 3), 2, True, (1, 0.5, 0.2)),
    "curious": (96, MINOR, (0, 3, 6, 2), 2, True, (1, 0, 0.4)),
    "lofi": (84, MAJOR, (1, 4, 0, 5), 1, True, (1, 0.3, 0.1)),
    "driving": (120, MINOR, (0, 5, 2, 6), 2, True, (1, 0.6, 0.35, 0.2)),
    "dreamy": (88, MINOR, (5, 2, 6, 0), 2, False, (1, 0.1, 0.25)),
}


def tone(freq, secs, overtones, attack, decay):
    out = array("f", bytes(4 * int(secs * HZ)))
    for k, amp in enumerate(overtones, 1):
        if amp:
            step = 2 * math.pi * freq * k / HZ
            for i in range(len(out)):
                out[i] += amp * math.sin(step * i)
    for i in range(len(out)):
        t = i / HZ
        out[i] *= min(1, t / attack) * math.exp(-t * decay) * min(1, (secs - t) / 0.03)
    return out


def compose(name, style):
    """One seamless loop as float samples: notes ringing past the end wrap round to the start."""
    bpm, scale, roots, per_beat, drums, overtones = STYLES[style]
    rng = random.Random(name)
    key = rng.randrange(45, 57)  # MIDI note of the home key
    pitch = lambda step: 440 * 2 ** ((key + 12 * (step // 7) + scale[step % 7] - 69) / 12)
    beat = 60 / bpm
    mix = array("f", bytes(4 * round(BARS * 4 * beat * HZ)))
    cache = {}

    def play(at, gain, *note):
        if note not in cache:
            cache[note] = tone(*note)
        start = int(at * HZ)
        for i, v in enumerate(cache[note], start):
            mix[i % len(mix)] += gain * v

    hat = [rng.uniform(-1, 1) * math.exp(-i / 250) for i in range(1200)]
    tunes = [[rng.choice((0, 2, 4, 7, 9, None)) for _ in range(4 * per_beat)] for _ in range(2)]
    for bar in range(BARS):
        root, start = roots[bar % 4], bar * 4 * beat
        for step in (0, 2, 4):
            play(start, 0.10, pitch(root + step), 4 * beat + 0.4, (1, 0.2), 0.35, 0.15)
        for half in (0, 2):
            play(start + half * beat, 0.28, pitch(root - 7), 1.8 * beat, (1, 0.3), 0.02, 1.5)
        for n, step in enumerate(tunes[bar // 2 % 2]):
            if step is not None:
                play(start + n * beat / per_beat, 0.16, pitch(root + step + 7), 1.2, overtones, 0.005, 4)
        if drums and bar >= 4:
            for b in range(4):
                if b % 2 == 0:
                    play(start + b * beat, 0.35, 55.0, 0.25, (1,), 0.004, 14)
                at = int((start + (b + 0.5) * beat) * HZ)
                for i, v in enumerate(hat, at):
                    mix[i % len(mix)] += 0.06 * v
    return mix


def write_loop(out, name, style):
    """One loop as a wav. The same name and style always give the same music."""
    mix = compose(name, style)
    peak = max(map(abs, mix))
    pcm = array("h", (int(v / peak * 28000) for v in mix)).tobytes()
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(HZ), "-ac", "1", "-i", "pipe:0",
                    "-ar", "48000", "-ac", "2", str(out)], input=pcm, check=True)
