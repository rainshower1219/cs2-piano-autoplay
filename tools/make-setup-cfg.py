"""Generate CS2 cfg files from key-table-88.json.

Writes page0.cfg .. page7.cfg, piano.cfg and setup.cfg into the CS2 cfg
directory. The station coordinates are map-specific calibration values for
the GRAND PIANO workshop map; re-measure them for another map or resolution.

Usage:
    python tools/make-setup-cfg.py <path-to-csgo/cfg>
or set CS2_CFG_DIR and run without arguments.
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLE = os.path.join(ROOT, "tools", "key-table-88.json")
CFG_DIR = sys.argv[1] if len(sys.argv) > 1 else os.environ.get("CS2_CFG_DIR")
if not CFG_DIR:
    raise SystemExit("usage: make-setup-cfg.py <path-to-csgo/cfg>  (or set CS2_CFG_DIR)")
os.makedirs(CFG_DIR, exist_ok=True)

NOTE_KEYS = ["KP_1", "KP_2", "KP_3", "KP_4", "KP_5", "KP_6",
             "KP_7", "KP_8", "KP_9", "KP_0", "KP_MULTIPLY", "KP_MINUS"]
# F8 is OBS StopRecording by default and F9 is StartRecording. Page 7 is
# therefore bound to F12 instead. Keep OBS hotkeys or this binding in sync.
PAGE_KEYS = ["F1", "F2", "F3", "F4", "F5", "F6", "F7", "F12"]
STATIONS = [
    ("KP_DIVIDE", "-33.0 51.0 66.0", "48.81 -0.572 0.0"),   # low
    ("KP_PLUS", "-33.0 10.0 66.0", "49.552 -0.662 0.0"),    # mid
    ("KP_ENTER", "-33.0 -29.0 66.0", "48.21 0.23 0.0"),     # high
]

with open(TABLE, encoding="utf-8") as f:
    table = json.load(f)
by_midi = {int(v["midi"]): v for v in table.values() if v.get("midi")}

# One octave page per 12 semitones (MIDI 21..108 -> pages 0..7).
for page in range(8):
    start = 21 + 12 * page
    lines = [f"// page {page}: MIDI {start}..{start + 11}"]
    for j, key in enumerate(NOTE_KEYS):
        note = start + j
        e = by_midi.get(note)
        if not e or e.get("pitch") is None:
            continue
        lines.append(f'bind {key} "setang {e["pitch"]:.3f} {e["yaw"]:.3f} 0"')
    open(os.path.join(CFG_DIR, f"page{page}.cfg"), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")

# setup.cfg: station teleport + octave page loader in a single exec.
lines = ["// generated: station teleports + octave page loads"]
for key, pos, ang in STATIONS:
    lines.append(f'bind {key} "setpos {pos};setang {ang}"')
for page, key in enumerate(PAGE_KEYS):
    lines.append(f'bind {key} "exec page{page}.cfg"')
open(os.path.join(CFG_DIR, "setup.cfg"), "w", encoding="utf-8", newline="\n").write("\n".join(lines) + "\n")

# Standalone loader (optional; setup.cfg is what the recorder uses).
loader = ["// F1-F7/F12 load the octave pages"]
for page, key in enumerate(PAGE_KEYS):
    loader.append(f'bind {key} "exec page{page}.cfg"')
open(os.path.join(CFG_DIR, "piano.cfg"), "w", encoding="utf-8", newline="\n").write("\n".join(loader) + "\n")

print("wrote page0..page7.cfg, piano.cfg and setup.cfg to", CFG_DIR)
