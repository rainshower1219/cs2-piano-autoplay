"""Composite compactly: active tracks fill cells 0..N-1 (no black holes)."""
import glob
import json
import os
import re
import shutil
import subprocess
import sys

FF = os.environ.get("CS2_FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"
DIR = sys.argv[1]
COLS, ROWS = int(sys.argv[2]), int(sys.argv[3])
DUR = float(sys.argv[4]) if len(sys.argv) > 4 else 15.0
W, H = 1280, 720
CW, CH = W // COLS, H // ROWS
cells = COLS * ROWS

files = sorted(glob.glob(os.path.join(DIR, "seg*_aligned.mkv")),
               key=lambda p: int(re.search(r"seg(\d+)_aligned", p).group(1)))
files = files[:cells]
n = len(files)
print(f"active tracks {n}, cells {cells}")

args = []
for f in files:
    args += ["-i", f]
for _ in range(cells - n):
    args += ["-f", "lavfi", "-i", f"color=black:s={CW}x{CH}:r=30:d={DUR}"]

filters = []
for i in range(cells):
    filters.append(f"[{i}:v]fps=30,scale={CW}:{CH},setsar=1[v{i}]")
layout = "|".join(f"{c*CW}_{r*CH}" for r in range(ROWS) for c in range(COLS))
vin = "".join(f"[v{i}]" for i in range(cells))
filters.append(f"{vin}xstack=inputs={cells}:layout={layout}:fill=black[vout]")

ain = "".join(f"[{i}:a]" for i in range(n))
filters.append(f"{ain}amix=inputs={n}:duration=longest:dropout_transition=0:normalize=0,loudnorm=I=-19:TP=-3:LRA=11[aout]")

out = os.path.join(DIR, f"grid_c{COLS}x{ROWS}.mp4")
args += ["-filter_complex", ";".join(filters), "-map", "[vout]", "-map", "[aout]", "-t", str(DUR),
         "-c:v", "libx264", "-crf", "20", "-preset", "veryfast", "-r", "30",
         "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-b:a", "160k", "-y", out]
subprocess.run([FF] + args, check=True)

mapping = {i: int(re.search(r"seg(\d+)_aligned", f).group(1)) for i, f in enumerate(files)}
json.dump(mapping, open(os.path.join(DIR, "cell_mapping.json"), "w"), indent=1)
print("composited:", out, os.path.getsize(out), "mapping saved")
