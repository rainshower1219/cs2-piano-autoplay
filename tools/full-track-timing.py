"""Per-track note coverage/timing for a grid composite (streaming, no full-frame buffer)."""
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "control"))
import config  # noqa: E402
config.ensure_pylibs()
import numpy as np  # noqa: E402
import MidiMusicPlayer as mmp  # noqa: E402

FF = config.FFMPEG
VIDEO, MIDI = sys.argv[1], sys.argv[2]
FPS = float(sys.argv[3]) if len(sys.argv) > 3 else 60.0
COLS, ROWS = (int(sys.argv[7]), int(sys.argv[8])) if len(sys.argv) > 8 else (4, 3)
W = COLS * (1280 // COLS)
H = ROWS * (720 // ROWS)
THRESH = int(sys.argv[4]) if len(sys.argv) > 4 else 400
START = int(sys.argv[5]) if len(sys.argv) > 5 else 0
END = int(sys.argv[6]) if len(sys.argv) > 6 else 10 ** 9
TOL = 0.200
tw, th = W // COLS, H // ROWS

cmd = [FF, "-v", "error", "-i", VIDEO, "-an", "-vf", f"scale={W}:{H}",
       "-pix_fmt", "gray", "-f", "rawvideo", "-"]
p = subprocess.Popen(cmd, stdout=subprocess.PIPE, bufsize=W * H * 4)
prev = None
series = []
n = 0
while True:
    buf = p.stdout.read(W * H)
    if len(buf) < W * H:
        break
    fr = np.frombuffer(buf, dtype=np.uint8).reshape(H, W).astype(np.float32)
    if prev is not None:
        d = np.abs(fr - prev).reshape(ROWS, th, COLS, tw).mean(axis=(1, 3))
        series.append(d.ravel())
    prev = fr
    n += 1
p.stdout.close()
p.wait()
series = np.array(series)
print(f"frames {n} ({n/FPS:.1f}s)")

player = mmp.MidiMusicPlayer()
player.play_midi(MIDI, 400)
tracks = player.split_tracks_to_disjoint(player.parse_midi_file(MIDI), THRESH)

# cell -> track mapping (compact composites write cell_mapping.json next to the video)
import json as _json
_mapping_path = os.path.join(os.path.dirname(os.path.abspath(VIDEO)), "cell_mapping.json")
if os.path.exists(_mapping_path):
    _m = {int(k): int(v) for k, v in _json.load(open(_mapping_path)).items()}
    pairs = [(cell, tr) for cell, tr in sorted(_m.items()) if tr < len(tracks)]
    print("using cell_mapping.json:", len(pairs), "cells")
else:
    pairs = [(k, k) for k in range(min(ROWS * COLS, len(tracks)))]

cell_shots = {}
cell_notes = {}
for k, tr in pairs:
    s = series[:, k]
    med = float(np.median(s))
    mad = float(np.median(np.abs(s - med))) + 1e-6
    thr = max(5.0, med + 15 * mad)
    i = 0
    shots = []
    while i < len(s):
        if s[i] > thr:
            j = i
            while j < len(s) and s[j] > thr:
                j += 1
            shots.append((i + int(np.argmax(s[i:j]))) / FPS)
            i = j
        else:
            i += 1
    merged = []
    for t in shots:
        if not merged or t - merged[-1] >= 0.06:
            merged.append(t)
    shots = np.array(merged)
    notes = np.array([(e["time"] - START) / 1000.0 for e in tracks[tr] if START <= e["time"] < END])
    if not len(shots) or not len(notes):
        continue
    errs = []
    hit = 0
    for t in notes:
        if len(shots) == 0:
            break
        d = np.abs(shots - t)
        j = int(np.argmin(d))
        if d[j] <= TOL:
            hit += 1
            errs.append(shots[j] - t)
    cell_shots[k] = shots
    cell_notes[k] = notes

# global offset: best match over +-400 ms
best = (-1, 0.0)
for off in np.arange(0.0, 0.001, 0.005):
    m = 0
    for k in cell_notes:
        for t in cell_notes[k]:
            if len(cell_shots[k]) and np.min(np.abs(cell_shots[k] - (t + off))) <= TOL:
                m += 1
    if m > best[0]:
        best = (m, off)
off = best[1]
print(f"global offset {off*1000:+.0f} ms")

tot_notes = tot_match = 0
all_err = []
for k in cell_notes:
    errs, hit = [], 0
    for t in cell_notes[k]:
        d = np.abs(cell_shots[k] - (t + off))
        j = int(np.argmin(d))
        if d[j] <= TOL:
            hit += 1
            errs.append(cell_shots[k][j] - (t + off))
    tot_notes += len(cell_notes[k])
    tot_match += hit
    all_err.extend(errs)
    a = np.array(errs) * 1000 if errs else np.array([0.0])
    print(f"track {k}: notes {len(cell_notes[k])} matched {hit} ({hit/len(cell_notes[k])*100:.0f}%) "
          f"sd {a.std():.0f}")

arr = np.array(all_err) * 1000
print(f"TOTAL: notes {tot_notes}, matched {tot_match} ({tot_match/max(1,tot_notes)*100:.1f}%), "
      f"mean {arr.mean():+.1f} ms, sd {arr.std():.1f} ms, max {np.abs(arr).max():.0f} ms")

# drift check: mean error per quarter of the window
all_pairs = []
for k in cell_notes:
    for t in cell_notes[k]:
        d = np.abs(cell_shots[k] - (t + off))
        j = int(np.argmin(d))
        if d[j] <= TOL:
            all_pairs.append((t, cell_shots[k][j] - (t + off)))
if all_pairs:
    ts = np.array([x[0] for x in all_pairs])
    es = np.array([x[1] for x in all_pairs]) * 1000
    span = ts.max() - ts.min() + 1e-9
    print("drift by quarter (mean ms, n):")
    for q in range(4):
        lo = ts.min() + span * q / 4
        hi = ts.min() + span * (q + 1) / 4
        m = (ts >= lo) & (ts < hi)
        if m.sum():
            print(f"  q{q+1} {lo:6.1f}-{hi:6.1f}s: {es[m].mean():+7.1f} ms (n={int(m.sum())})")
