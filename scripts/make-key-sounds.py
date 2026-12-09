"""Pack the store keys' sounds from Josh Comeau's button-sounds package with ffmpeg.

    python3 scripts/make-key-sounds.py

uhk-soft is a UHK60 v2 key with Silent Pink switches, pressed and released six
times. The package's sprite gives each press a 190 ms slot and each release a
790 ms slot, but no sample lasts longer than 140 ms. This keeps 150 ms of each,
in mono, and writes them to assets/sounds/uhk-soft.mp3 in 180 ms slots, each
sound starting 30 ms into its slot: press 1, release 1, press 2 and so on.

-- --source path/to/uhk-soft.mp3 uses a local copy of the package's file.
"""

import argparse
import io
import subprocess
import sys
import tarfile
import urllib.request
from array import array
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
PACKAGE = "https://registry.npmjs.org/button-sounds/-/button-sounds-1.0.2.tgz"
RATE = 48000
PAIRS = 6
SLOT = 0.18
LEAD = 0.03
LENGTH = 0.15
FADE = 0.02


def source_audio(path):
    if path:
        return path.read_bytes()
    with urllib.request.urlopen(PACKAGE) as response:
        package = tarfile.open(fileobj=io.BytesIO(response.read()), mode="r:gz")
    return package.extractfile("package/assets/uhk-soft.mp3").read()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path)
    parser.add_argument("--output", type=Path, default=PROJECT / "assets/sounds/uhk-soft.mp3")
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else [])
    decoded = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", "pipe:", "-ac", "1", "-ar", str(RATE), "-f", "s16le", "pipe:"],
        input=source_audio(args.source), capture_output=True, check=True,
    ).stdout
    samples = array("h", decoded)
    if sys.byteorder != "little":
        samples.byteswap()
    lead, length, fade = (round(seconds * RATE) for seconds in (LEAD, LENGTH, FADE))
    packed = array("h")
    for pair in range(1, PAIRS + 1):
        # In the package's sprite, press n starts at n seconds and its release 200 ms later.
        for start in (pair, pair + 0.2):
            first = round(start * RATE)
            sound = samples[first : first + length]
            for i in range(fade):
                sound[length - fade + i] = round(sound[length - fade + i] * (1 - (i + 1) / fade))
            packed.extend(samples[first - lead : first])
            packed.extend(sound)
    if sys.byteorder != "little":
        packed.byteswap()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-f", "s16le", "-ar", str(RATE), "-ac", "1", "-i", "pipe:",
         "-codec:a", "libmp3lame", "-b:a", "96k", "-map_metadata", "-1",
         "-metadata", "title=uhk-soft, trimmed for the Syphon store keys",
         "-metadata", "copyright=Copyright (c) 2026-present Josh Comeau. MIT License.",
         str(args.output)],
        input=packed.tobytes(), check=True,
    )
    print(f"Wrote {args.output} ({args.output.stat().st_size} bytes, {len(packed) / RATE:.2f} s)")


if __name__ == "__main__":
    main()
