"""Verify aligned/padded sparse window clips against score onset times."""
import json, os, subprocess, sys, uuid, wave
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "control"))
import config  # noqa: E402
config.ensure_pylibs()
import numpy as np  # noqa: E402
import MidiMusicPlayer as mmp  # noqa: E402
FF = config.FFMPEG
DIR, MIDI = sys.argv[1], sys.argv[2]
START = int(sys.argv[3]); END = int(sys.argv[4]); THRESH = int(sys.argv[5])
meta = json.load(open(os.path.join(DIR, "meta.json")))
player = mmp.MidiMusicPlayer(); player.play_midi(MIDI, 400)
tracks = player.split_tracks_to_disjoint(player.parse_midi_file(MIDI), THRESH)

def onsets(path):
    wav = os.path.join(os.environ["TEMP"], uuid.uuid4().hex + ".wav")
    subprocess.run([FF, "-y", "-i", path, "-ac", "1", "-ar", "16000", wav], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    with wave.open(wav, "rb") as w:
        x = np.frombuffer(w.readframes(w.getnframes()), dtype="<i2").astype(np.float32) / 32768.0
    os.remove(wav)
    hop, n = int(0.002 * 16000), int(0.010 * 16000)
    e = np.array([np.sqrt(np.mean(x[i*hop:i*hop+n]**2) + 1e-12) for i in range(max(0, (len(x)-n)//hop))])
    thr = max(e.max() * 0.10, 1e-3)
    out, i = [], 1
    while i < len(e):
        if e[i] > thr and e[i-1] <= thr:
            out.append(i * 0.002); j = i
            while j < len(e) and e[j] > thr * 0.4: j += 1
            i = j
        else: i += 1
    return np.array(out)

errs = {}
for key in sorted(meta, key=int):
    tr = int(key)
    p = os.path.join(DIR, f"seg{tr}_aligned.mkv")
    if not os.path.exists(p): continue
    exp = np.array([(e["time"] - START) / 1000.0 for e in tracks[tr] if START <= e["time"] < END])
    ts = onsets(p)
    signed = []
    for t in exp:
        if len(ts) == 0: break
        k = int(np.argmin(np.abs(ts - t)))
        if abs(ts[k] - t) < 0.6: signed.append(ts[k] - t)
    med = float(np.median(signed)) if signed else None
    errs[tr] = med
    print(f"tr{tr}: onsets {len(ts)}, notes {len(exp)}, matched {len(signed)}, median err {('%.0f ms' % (med*1000)) if med is not None else 'n/a'}")
    if med is not None and abs(med) > 0.02:
        print("    exp:", [round(float(x), 3) for x in exp[:24]])
        print("    ts :", [round(float(x), 3) for x in ts[:24]])
vals = [v for v in errs.values() if v is not None]
print("overall median err: %+.0f ms (n=%d tracks)" % (float(np.median(vals))*1000, len(vals)))
print("range: %+.0f .. %+.0f ms" % (min(vals)*1000, max(vals)*1000))
