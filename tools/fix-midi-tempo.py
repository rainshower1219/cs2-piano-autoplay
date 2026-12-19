"""Normalize a type-1 MIDI whose tempo map lives on a non-zero track.

pretty_midi (used by the recorder/analyzer) only reads set_tempo events from
track 0 and silently falls back to 120 BPM when the tempo map lives elsewhere.
This writes a copy where all set_tempo events are collected into a new track 0,
and also strips the set_tempo events from the other tracks. Event timing is
preserved (absolute ticks).

Usage: fix-midi-tempo.py <in.mid> <out.mid>
"""
import sys

import mido


def absolute_events(track):
    """Yield (abs_tick, msg) for every event in a track."""
    t = 0
    for msg in track:
        t += msg.time
        yield t, msg


def main():
    src, dst = sys.argv[1], sys.argv[2]
    mid = mido.MidiFile(src)
    tempos = []
    for ti, tr in enumerate(mid.tracks):
        for tick, msg in absolute_events(tr):
            if msg.type == "set_tempo":
                tempos.append((tick, msg.tempo, msg))
    tempos.sort(key=lambda x: x[0])
    print(f"set_tempo events: {len(tempos)} -> collected into new track 0")

    new_mid = mido.MidiFile(type=1, ticks_per_beat=mid.ticks_per_beat)
    # tempo track: tempo events only, at their absolute ticks
    tr0 = mido.MidiTrack()
    last = 0
    for tick, tempo, _ in tempos:
        delta = tick - last
        last = tick
        tr0.append(mido.MetaMessage("set_tempo", tempo=tempo, time=delta))
    tr0.append(mido.MetaMessage("end_of_track", time=0))
    new_mid.tracks.append(tr0)

    for tr in mid.tracks:
        out = mido.MidiTrack()
        last = 0
        for tick, msg in absolute_events(tr):
            if msg.type == "set_tempo":
                continue
            delta = tick - last
            last = tick
            out.append(msg.copy(time=delta))
        out.append(mido.MetaMessage("end_of_track", time=0))
        new_mid.tracks.append(out)

    new_mid.save(dst)
    print(f"wrote {dst}")


if __name__ == "__main__":
    main()
