"""Align sparse clips: cross-correlate each clip's onsets with score times relative to t0.

Usage: align-sparse.py <dir> <midi> <thresh>
Updates meta.json with "lag_ms" per track; falls back to the session median for sparse tracks.
"""
import json
import os
import subprocess
import sys
import uuid
import wave

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "control"))
import config  # noqa: E402
config.ensure_pylibs()
import numpy as np  # noqa: E402
import MidiMusicPlayer as mmp  # noqa: E402

FF = config.FFMPEG
DIR = sys.argv[1]
MIDI = sys.argv[2]
THRESH = int(sys.argv[3]) if len(sys.argv) > 3 else 400
META = os.path.join(DIR, "meta.json")
SR = 16000


def onsets(path):
    wav = os.path.join(os.environ["TEMP"], uuid.uuid4().hex + ".wav")
    subprocess.run([FF, "-y", "-i", path, "-ac", "1", "-ar", str(SR), wav],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    with wave.open(wav, "rb") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
    os.remove(wav)
    hop = int(0.002 * SR)
    n = int(0.008 * SR)
    e = np.array([np.sqrt(np.mean(x[i * hop:i * hop + n] ** 2) + 1e-12) for i in range(max(0, (len(x) - n) // hop))])
    thr = max(e.max() * 0.06, 1e-4)
    out, i = [], 0
    while i < len(e):
        if e[i] > thr:
            j = i
            while j < len(e) and e[j] > thr:
                j += 1
            out.append((i + int(np.argmax(e[i:j]))) * 0.002)
            i = j
        else:
            i += 1
    merged = []
    for t in out:
        if not merged or t - merged[-1] > 0.05:
            merged.append(t)
    return np.array(merged)


meta = json.load(open(META))
player = mmp.MidiMusicPlayer()
player.play_midi(MIDI, 400)
tracks = player.split_tracks_to_disjoint(player.parse_midi_file(MIDI), THRESH)

lags = {}
for key in sorted(meta, key=int):
    tr = int(key)
    clip = os.path.join(DIR, f"seg{tr}.mkv")
    if not os.path.exists(clip):
        continue
    t0 = meta[key]["t0_ms"]
    expected = np.array([(e["time"] - t0) / 1000.0 for e in tracks[tr]
                         if meta[key]["first_ms"] <= e["time"] <= meta[key]["last_ms"]])
    ts = onsets(clip)
    if len(ts) == 0 or len(expected) == 0:
        continue
    dt = 0.01
    dur = max(expected.max(), ts.max()) + 3
    a = np.zeros(int(dur / dt) + 1)
    b = np.zeros(int(dur / dt) + 1)
    for t in ts:
        a[int(t / dt)] = 1
    for t in expected:
        b[int(t / dt)] = 1
    corr = np.correlate(a, b, mode="full")
    grid = np.arange(-len(b) + 1, len(a)) * dt
    sel = np.abs(grid) <= 4.0
    best = int(np.argmax(corr[sel]))
    lag = float(grid[sel][best])
    score = float(corr[sel][best])
    lags[key] = (lag, score, len(expected))
    print(f"tr{tr}: {len(ts)} onsets / {len(expected)} notes -> lag {lag*1000:+.0f} ms (score {score:.0f})")

good = [v[0] for v in lags.values() if v[1] >= 4 and v[2] >= 8]
median = float(np.median(good)) if good else 1.35
print("session median lag: %+.0f ms (from %d tracks)" % (median * 1000, len(good)))

for key, (lag, score, n) in lags.items():
    use = lag if (score >= 4 and n >= 8) else median
    meta[key]["lag_ms"] = use
    meta[key]["in_point_ms"] = meta[key]["t0_ms"] + use * 1000
for key in meta:
    if "in_point_ms" not in meta[key] and os.path.exists(os.path.join(DIR, f"seg{key}.mkv")):
        meta[key]["lag_ms"] = median
        meta[key]["in_point_ms"] = meta[key]["t0_ms"] + median * 1000
json.dump(meta, open(META, "w"), indent=1)
print("meta updated")
