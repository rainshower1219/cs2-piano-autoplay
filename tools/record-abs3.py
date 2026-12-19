"""Sparse per-track recording: each take covers only [first_note - 1s, last_note + 0.6s].

Usage: record-abs3.py <midi> <start_ms> <end_ms> <thresh> [budget_min] [tracks_csv]
Writes seg<N>.mkv and meta.json (track -> t0_ms) into the output dir.
"""
import glob
import json
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "control"))
import config  # noqa: E402
config.ensure_pylibs()

import requests  # noqa: E402
import MidiMusicPlayer as m  # noqa: E402
from obs_controller import OBSRecorder  # noqa: E402
import Clipper  # noqa: E402

TABLE = os.path.join(ROOT, "tools", "key-table-88.json")
table = json.load(open(TABLE, encoding="utf-8"))
by_midi = {int(v["midi"]): v for v in table.values() if v["midi"]}
NOTE_KEYS = ["KEYPAD_1", "KEYPAD_2", "KEYPAD_3", "KEYPAD_4", "KEYPAD_5", "KEYPAD_6",
             "KEYPAD_7", "KEYPAD_8", "KEYPAD_9", "KEYPAD_0", "KEYPAD_MULTIPLY", "KEYPAD_SUBTRACT"]
STATION_KEYS = ["KEYPAD_DIVIDE", "KEYPAD_ADD", "KEYPAD_ENTER"]

MIDI = sys.argv[1]
START = int(sys.argv[2])
END = int(sys.argv[3])
THRESH = int(sys.argv[4]) if len(sys.argv) > 4 else 400
BUDGET = float(sys.argv[5]) if len(sys.argv) > 5 else 55.0
_only_arg = sys.argv[6] if len(sys.argv) > 6 and sys.argv[6] and not sys.argv[6].startswith("--") else ""
ONLY = {int(x) for x in _only_arg.split(",") if x.strip().isdigit()} if _only_arg else None

LEAD_MS = 1000
TAIL_MS = 600
FFPROBE = config.FFPROBE
MIN_DUR_TOL_S = 3.0      # recorded clip may be at most 3 s shorter than the score says
MAX_DUR_TOL_S = 20.0     # ...and at most 20 s longer (head/tail overhead is ~1.5 s)
MAX_ATTEMPTS = 3
FULL = "--full" in sys.argv
OUT = os.path.join(config.WORK_DIR, "output", f"full_{START}_{END}_t{THRESH}_sparse")
if FULL:
    OUT = os.path.join(config.WORK_DIR, "output", f"fullsong_{START}_{END}_t{THRESH}")
os.makedirs(OUT, exist_ok=True)
META = os.path.join(OUT, "meta.json")

player = m.MidiMusicPlayer()
player.play_midi(MIDI, 400)
tracks = player.split_tracks_to_disjoint(player.parse_midi_file(MIDI), THRESH)


def post(data, timeout=900):
    return requests.post(config.ESP32_URL, data=data, timeout=timeout)


def probe_duration(path, tries=20):
    """Duration of a media file in seconds (0.0 when unreadable)."""
    for _ in range(tries):
        try:
            out = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration",
                                  "-of", "default=nw=1:nk=1", path],
                                 capture_output=True, text=True, timeout=30)
            val = out.stdout.strip()
            if val:
                return float(val)
        except Exception:
            pass
        time.sleep(0.5)
    return 0.0


def build_script(events, t0_ms):
    keys = ",".join("HID_KEY_" + k for k in NOTE_KEYS)
    # pages 0..6 -> F1..F7; page 7 -> F12.  F8 is OBS's StopRecording hotkey and
    # F9 is StartRecording, so pressing F8 (notes 105..108) silently stops the
    # OBS recording mid-take -> "Stopping recording due to hotkey" (2026-12-15).
    pages = ",".join([f"HID_KEY_F{i + 1}" for i in range(7)] + ["HID_KEY_F12"])
    # encode each note as 6-digit time(ms) + 1-digit page + 2-digit key = 9 chars
    buf = []
    for ev in events:
        page = (ev["note"] - 21) // 12
        j = (ev["note"] - 21) % 12
        rel_ms = max(0, ev["time"] - t0_ms - 120)
        buf.append(f"{rel_ms:06d}{page + 1}{j + 1:02d}")
    data = "".join(buf)
    lines = [
        "local base = now()",
        "local K={" + keys + "}",
        "local G={" + pages + "}",
        # IMPORTANT: on this board now() is a SIGNED 32-BIT microsecond counter
        # and Lua integers are 32-bit, so a period of 4294.97 s exists; absolute
        # "base + rel" targets overflow whenever base is near +2^31, making every
        # wait skip instantly (notes bunched, still replies OK). Work in the
        # elapsed-time domain instead: now()-base wraps back to the true elapsed
        # microseconds (< 271 s per take), so it never overflows.
        # The guard also turns a real clock jump into a loud error instead of a
        # silently broken take.
        "local function el() return now()-base end",
        # tolerance 0.5 s: a legit take can be up to ~0.3 s "late" before its
        # first note (the head key presses happen after base is captured), and
        # tracks whose first note is at t≈0 would otherwise trip the guard
        # immediately. A real clock jump is seconds/minutes off, so 0.5 s is
        # still a very tight detector.
        "local function w(rel,tol) if rel<0 then rel=0 end"
        " while el()<rel-15000 do delay(1) end"
        " if el()>rel+(tol or 500000) then error('WAIT_LATE') end while el()<rel do end end",
        "local function p(rel,k) w(rel) keyPressed({K[k]}) delay(40) keyReleased() delay(80)"
        " mouseClick(1) delay(60) mouseClick(0) end",
        "local sb=string.sub",
        'local s="' + data + '"',
        "local i=1 local n=#s local last=0",
        "while i<=n do",
        " local t=tonumber(sb(s,i,i+5)) local pg=tonumber(sb(s,i+6,i+6)) local k=tonumber(sb(s,i+7,i+8))",
        " if pg~=last then w(t*1000-180000,500000) keyPressed({G[pg]}) delay(40) keyReleased() delay(60) last=pg end",
        " p(t*1000,k)",
        " i=i+9",
        "end",
    ]
    lines.append("delay(400)")
    return "\n".join(lines)


# one-time setup (console opened once, cleared with many backspaces)
_open = ["keyPressed({HID_KEY_V})", "delay(250)", "keyReleased()", "delay(300)"]
for _ in range(30):
    _open += ["keyPressed({HID_KEY_BACKSPACE})", "delay(30)", "keyReleased()", "delay(15)"]
_open += ['delay(200)', 'keyInput("exec setup.cfg\\n")', "delay(700)",
          "keyPressed({HID_KEY_ESCAPE})", "delay(200)", "keyReleased()", "delay(500)"]
r = post("\n".join(_open))
print("setup.cfg load ->", r.status_code, r.text[:40], flush=True)

obs = OBSRecorder()
assert obs.connect()
try:
    if getattr(obs.get_recording_status(), "output_active", False):
        obs.stop_recording()
        time.sleep(2)
except Exception:
    pass
clipper = Clipper.RemoteWindowsController()

meta = json.load(open(META)) if os.path.exists(META) else {}
saved, spent = [], 0.0

for seg, all_events in enumerate(tracks):
    if ONLY is not None and seg not in ONLY:
        continue
    events = [e for e in all_events if START <= e["time"] < END and by_midi.get(e["note"], {}).get("pitch") is not None]
    if not events:
        continue
    if os.path.exists(os.path.join(OUT, f"seg{seg}.mkv")) and str(seg) in meta:
        print(f"seg {seg}: already recorded, skip", flush=True)
        continue
    if spent >= BUDGET * 60:
        print(f"BUDGET reached ({spent/60:.1f} min), stopping. remaining: "
              f"{[s for s in range(len(tracks)) if s not in saved and any(START <= e['time'] < END for e in tracks[s])]}", flush=True)
        break

    t0 = 0 if FULL else events[0]["time"] - LEAD_MS
    body = build_script(events, t0)
    first = events[0]["note"]
    cat = 0 if first <= 51 else 1 if first <= 80 else 2
    head = (f"delay(80)\nkeyPressed({{HID_KEY_{STATION_KEYS[cat]}}})\ndelay(60)\nkeyReleased()\ndelay(400)\n"
            f"keyPressed({{HID_KEY_F{(first - 21) // 12 + 1}}})\ndelay(60)\nkeyReleased()\ndelay(250)\n")

    expected_dur = (events[-1]["time"] - t0) / 1000.0 + TAIL_MS / 1000.0
    ok = False
    for attempt in range(1, MAX_ATTEMPTS + 1):
        rec_dir = clipper.current_dir
        # Drop any leftovers from earlier takes so we can never pick a stale file.
        for f in glob.glob(os.path.join(rec_dir, "tmp*.mkv")):
            try:
                os.remove(f)
            except OSError:
                pass
        take_start = time.time() - 0.5
        obs.set_filename("tmp")
        obs.start_recording()
        time.sleep(0.4)
        t_start = time.time()
        r = post(head + body)
        dur = time.time() - t_start
        time.sleep(0.6)
        obs.stop_recording()
        time.sleep(2)
        reply_ok = (r.status_code == 200 and r.text.strip() == "OK")
        # Only accept files written by THIS take (mtime after the take started).
        tmps = [f for f in glob.glob(os.path.join(rec_dir, "tmp*.mkv"))
                if os.path.getmtime(f) >= take_start]
        tmps.sort(key=os.path.getmtime, reverse=True)
        measured = 0.0
        dst = os.path.join(OUT, f"seg{seg}.mkv")
        if tmps:
            newest = tmps[0]
            for f in tmps[1:]:
                try:
                    os.remove(f)
                except OSError:
                    pass
            target = os.path.join(rec_dir, "tmp.mkv")
            if os.path.abspath(newest) != os.path.abspath(target):
                try:
                    os.remove(target)
                except OSError:
                    pass
                os.replace(newest, target)
            clipper.ClipFixed(0.2)
            if os.path.exists(dst):
                os.remove(dst)
            os.replace(clipper._p("output.mkv"), dst)
            measured = probe_duration(dst)
        else:
            print(f"seg {seg}: no tmp file from this take!", flush=True)
        meas_ok = False
        if measured:
            meas_ok = (expected_dur - MIN_DUR_TOL_S) <= measured <= (expected_dur + MAX_DUR_TOL_S)
        wall_ok = dur >= expected_dur - MIN_DUR_TOL_S
        print(f"seg {seg}: {len(events)} notes, wall {dur:.1f}s, clip {measured:.1f}s "
              f"(expected ~{expected_dur:.1f}s), reply={r.text[:30]!r}, attempt {attempt}", flush=True)
        if reply_ok and meas_ok and wall_ok:
            ok = True
            meta[str(seg)] = {"t0_ms": t0, "first_ms": events[0]["time"],
                              "last_ms": events[-1]["time"], "notes": len(events)}
            json.dump(meta, open(META, "w"), indent=1)
            break
        reason = []
        if not reply_ok:
            reason.append("board reply not OK")
        if not meas_ok:
            reason.append("clip too short/long")
        if not wall_ok:
            reason.append("script ended early")
        print(f"seg {seg}: attempt {attempt} rejected ({', '.join(reason)}), re-recording", flush=True)
    if ok:
        saved.append(seg)
        spent += dur + 5
    else:
        print(f"seg {seg}: FAILED after {MAX_ATTEMPTS} attempts, meta left untouched", flush=True)

obs.disconnect()
print("saved:", saved)
print("spent %.1f min" % (spent / 60))
