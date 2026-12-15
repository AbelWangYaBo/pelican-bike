"""Write the four thunder variants to public/audio/thunder_{0..3}.wav.

    pnpm audio          (then: node scripts/blender.mjs check_thunder.py)

The web app plays these files and the Blender edit lays them on the film, so both hear the
same thunder. Seeds are fixed: rebuilding gives identical audio.
"""
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

from pelib import thunder  # noqa: E402

AUDIO = ROOT / "public" / "audio"


def main():
    AUDIO.mkdir(parents=True, exist_ok=True)
    for variant in range(len(thunder.VARIANTS)):
        path = AUDIO / f"thunder_{variant}.wav"
        with wave.open(str(path), "wb") as wav:
            wav.setnchannels(2)
            wav.setsampwidth(2)
            wav.setframerate(thunder.SR)
            wav.writeframes(thunder.to_pcm16(thunder.thunder(variant, seed=1000 + 77 * variant)).tobytes())
        print(f"AUDIO {path.relative_to(ROOT)} {path.stat().st_size // 1024} KB")


main()
