"""Render sparse window clips into DUR-second per-cell videos, aligned to a global window.

For each segN.mkv: expected onset timeline is (event.time - START)/1000.
align-sparse.py measured lag = actual_onset_in_clip - (event.time - t0)/1000.
So the source clip should be placed at offset = (t0 - START)/1000 - lag (may be negative:
then trim the start of the source instead). Writes segN_aligned.mkv (cell sized, padded to DUR).
"""
import concurrent.futures, json, os, shutil, subprocess, sys

FF = os.environ.get("CS2_FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"
DIR = sys.argv[1]
DUR = float(sys.argv[2])
CW = int(sys.argv[3])
CH = int(sys.argv[4])
START_MS = float(sys.argv[5]) if len(sys.argv) > 5 else 0.0
JOBS = int(sys.argv[6]) if len(sys.argv) > 6 else 4
META = os.path.join(DIR, "meta.json")
meta = json.load(open(META))

def render(key):
    tr = int(key)
    v = meta[key]
    src = os.path.join(DIR, f"seg{tr}.mkv")
    dst = os.path.join(DIR, f"seg{tr}_aligned.mkv")
    if not os.path.exists(src):
        return tr, "missing source"
    lag_s = float(v["lag_ms"])
    offset_ms = (float(v["t0_ms"]) - START_MS) - lag_s * 1000.0
    # The raw take also contains the ~0.9 s head-key pre-roll (station/page key).
    # Drop everything before the first real note (minus a 60 ms safety lead) so
    # sparse tracks start from black/silence until they actually play.
    first_src_s = (float(v["first_ms"]) - float(v["t0_ms"])) / 1000.0 + lag_s
    trim_s = max(0.0, -offset_ms / 1000.0, first_src_s - 0.06)
    pos_ms = max(0.0, trim_s * 1000.0 + offset_ms)
    pos_s = pos_ms / 1000.0
    # keep a little overlap after the last score note via DUR; output is cut at DUR.
    fc = (
        f"[2:v]trim=start={trim_s:.4f},setpts=PTS-STARTPTS,scale={CW}:{CH},setsar=1,fps=30,"
        f"setpts=PTS+{pos_s:.4f}/TB[v1];"
        f"[0:v][v1]overlay=eof_action=pass:shortest=0[v];"
        f"[2:a]atrim=start={trim_s:.4f},asetpts=PTS-STARTPTS,aresample=48000,"
        f"adelay={int(round(pos_ms))}:all=1,apad[a1];"
        f"[1:a][a1]amix=inputs=2:normalize=0:duration=first[a]"
    )
    cmd = [FF, "-y",
           "-f", "lavfi", "-i", f"color=c=black:s={CW}x{CH}:r=30:d={DUR}",
           "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo",
           "-i", src,
           "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-t", f"{DUR}",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-pix_fmt", "yuv420p",
           "-c:a", "aac", "-ar", "48000", "-b:a", "160k", dst]
    r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True)
    if r.returncode != 0:
        return tr, "ffmpeg fail: " + r.stderr[-500:]
    return tr, f"offset {pos_ms:+.0f}ms trim {trim_s:.3f}s -> {os.path.getsize(dst)//1024} KiB"

with concurrent.futures.ThreadPoolExecutor(max_workers=JOBS) as ex:
    for tr, msg in ex.map(render, sorted(meta, key=int)):
        print(f"tr{tr}: {msg}", flush=True)
print("done")
