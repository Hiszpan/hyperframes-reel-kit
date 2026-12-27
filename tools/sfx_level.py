"""Even out the loudness of pop-in sound effects, whatever file they come from.

Speech is always normalised to the same level (-12 LUFS), so one fixed target keeps every effect
under the voice and equally loud next to the others.

  volume = TARGET_DB - loudest 50 ms RMS of the part that is played
           limited so that peak + gain <= PEAK_DB and volume <= 3.98 (+12 dB, HyperFrames maximum)

A 50 ms window is used because LUFS is not meaningful for sounds as short as a pop.
Used by build_stickers.py, build_titles.py, build_sfx.py and place_extras.py. Needs ffmpeg and numpy.

Check a file by hand:  python -I tools/sfx_level.py assets/audio/sfx-pop-1.wav [...]
"""
import os
import subprocess
import sys

import numpy as np

TARGET_DB = -17.0    # loudest 50 ms of every effect after gain (dBFS)
PEAK_DB = -6.0       # peak ceiling after gain (dBFS)
MAX_VOL = 3.98
RATE = 48000
WIN = int(RATE * 0.05)
REPORTED = set()


def missing(path):
    """True, with a "!" line, if a sound is not there: the kit is shared without its sound files."""
    if os.path.exists(path):
        return False
    if path not in REPORTED:
        REPORTED.add(path)
        print(f"! missing sound {path}, effect skipped - download one (assets/audio/README.md in the kit)")
    return True


def measure(path, start=0.0, dur=None):
    """(loudest 50 ms RMS, peak) in dBFS for the played part of a file."""
    cmd = ["ffmpeg", "-v", "error", "-ss", str(start)]
    if dur:
        cmd += ["-t", str(dur)]
    ch = int(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels",
                             "-of", "csv=p=0", path], capture_output=True, text=True, check=True).stdout.strip() or 1)
    cmd += ["-i", path, "-ar", str(RATE), "-f", "f32le", "-"]   # native channels, no up/downmix gain
    raw = subprocess.run(cmd, capture_output=True, check=True).stdout
    st = np.frombuffer(raw, np.float32).astype(float)
    st = st[:len(st) // ch * ch].reshape(-1, ch)
    if not len(st) or not np.abs(st).max():
        raise ValueError(f"no sound in {path} (start {start}, dur {dur})")
    # mean channel energy and sample peak; no -ac (ffmpeg up/downmix adds ±3 dB: L+R at 0.707)
    e = np.pad((st * st).mean(axis=1), (0, max(0, WIN - len(st))))
    c = np.concatenate([[0.0], np.cumsum(e)])
    rms = np.sqrt(((c[WIN:] - c[:-WIN]) / WIN).max())
    return 20 * np.log10(rms), 20 * np.log10(np.abs(st).max())


def volume(path, start=0.0, dur=None, trim_db=0.0):
    """data-volume for one effect. trim_db: optional deliberate offset (e.g. +3)."""
    rms, peak = measure(path, start, dur)
    gain = min(TARGET_DB - rms, PEAK_DB - peak) + trim_db
    return round(min(MAX_VOL, 10 ** (gain / 20)), 3)


if __name__ == "__main__":
    for p in sys.argv[1:]:
        r, k = measure(p)
        print(f"{p}: rms50 {r:.1f} dB, peak {k:.1f} dB -> volume {volume(p)}")
