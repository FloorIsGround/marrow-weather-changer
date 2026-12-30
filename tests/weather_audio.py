#!/usr/bin/env python3
"""Check an OpenAL Soft float recording from the optional isolated subtitles test."""
import argparse
from array import array
from math import isfinite, sqrt
from pathlib import Path
import struct
import sys

from assertions import require, verify_client


def measure(audio, frames):
    # mc-driver closes the wave file when the game ends. Use original local
    # timestamps. A copy made without preserving mtimes cannot be aligned.
    stat = audio.stat()
    with audio.open("rb") as stream:
        header = stream.read(68)
        require(header[:4] == b"RIFF" and header[8:16] == b"WAVEfmt " and header[60:64] == b"data",
                "Expected the original OpenAL Soft wave output")
        fmt, channels, rate, byterate, width, bits = struct.unpack_from("<HHIIHH", header, 20)
        require(fmt == 65534 and bits == 32 and header[44:48] == b"\x03\0\0\0"
                and channels == 2 and width == 8 and byterate == rate * width and rate in (44100, 48000),
                "Expected stereo floating-point audio")
        length, = struct.unpack_from("<I", header, 64)
        require(length == stat.st_size - 68, "Incomplete recording")
        start = stat.st_mtime - length / byterate
        levels = {}
        for name in ("dry", "rain", "thunder", "quiet", "vanilla", "silenced"):
            end = (frames / (name + ".png")).stat().st_mtime - start
            require(2 <= end <= length / byterate, "Screenshot outside the original recording")
            # Measure the settled sound just before the frame, away from UI events.
            stream.seek(68 + int((end - 2) * rate) * width)
            data = array("f")
            data.fromfile(stream, int(rate * 1.75) * channels)
            if sys.byteorder != "little":
                data.byteswap()
            levels[name] = sqrt(sum(x*x for x in data) / len(data))
            require(isfinite(levels[name]), "Invalid audio samples")
    return levels


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("frames", type=Path, help="Original mc-driver output folder")
    parser.add_argument("audio", type=Path, help="Original --audio-wav file")
    parser.add_argument("--muted", action="store_true", help="Expect the weather slider at zero")
    args = parser.parse_args()
    print(verify_client(args.frames))
    levels = measure(args.audio, args.frames)
    print({name: round(x, 6) for name, x in levels.items()})
    if args.muted:
        require(max(levels.values()) < 0.0001, "Weather should be inaudible")
        return
    reference = levels["vanilla"]
    require(reference > 0.001, "No server rain audio")
    for name in ("rain", "thunder"):
        require(reference / 3 < levels[name] < reference * 3, f"Unexpected level for {name}")
    for name in ("dry", "quiet", "silenced"):
        require(levels[name] < reference / 20, f"Unexpected rain audio in {name}")


if __name__ == "__main__":
    main()
