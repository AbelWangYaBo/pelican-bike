"""Check the synthesized thunder (public/audio/thunder_*.wav).

    pnpm audio && node scripts/blender.mjs check_thunder.py

What "good thunder" means here, as things a machine can check:
  * four variants, 44.1 kHz stereo 16-bit, each with its intended length
  * a healthy peak level (just under full scale) and a real fade-out at the end
  * the far variant (3) is duller than the sharp one (1): lower spectral centroid
  * the sharp variant really has a crack: more energy above 1 kHz in its first 150 ms
"""
import sys
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
AUDIO = ROOT / "public" / "audio"
SR = 44100
DURATIONS = (3.2, 2.6, 3.8, 4.6)


def read(path):
    with wave.open(str(path), "rb") as w:
        assert (w.getframerate(), w.getnchannels(), w.getsampwidth()) == (SR, 2, 2), w.getparams()
        frames = w.readframes(w.getnframes())
    return np.frombuffer(frames, dtype="<i2").reshape(-1, 2).astype(np.float64) / 32768.0


def centroid(samples):
    spec = np.abs(np.fft.rfft(samples.mean(axis=1)))
    freqs = np.fft.rfftfreq(len(samples), 1 / SR)
    return float((spec * freqs).sum() / spec.sum())


def main():
    clips = []
    for variant, seconds in enumerate(DURATIONS):
        path = AUDIO / f"thunder_{variant}.wav"
        assert path.exists(), f"missing {path.relative_to(ROOT)} (run `pnpm audio`)"
        clip = read(path)
        length = len(clip) / SR
        assert abs(length - seconds) < 0.1, f"thunder_{variant}: {length:.2f} s, expected {seconds} s"
        assert np.isfinite(clip).all(), f"thunder_{variant}: NaN"
        peak = float(np.abs(clip).max())
        assert 0.85 <= peak <= 0.999, f"thunder_{variant}: peak {peak:.3f}"
        tail = float(np.sqrt((clip[-int(0.3 * SR):] ** 2).mean()))
        assert tail < 0.02, f"thunder_{variant}: tail rms {tail:.3f}"
        clips.append(clip)

    assert centroid(clips[3]) < centroid(clips[1]), "the far roll should be duller than the sharp crack"

    def high_share(clip, seconds):
        head = clip[: int(seconds * SR)].mean(axis=1)
        spec = np.abs(np.fft.rfft(head)) ** 2
        freqs = np.fft.rfftfreq(len(head), 1 / SR)
        return float(spec[freqs > 1000].sum() / spec.sum())

    assert high_share(clips[1], 0.15) > 4 * high_share(clips[3], 0.15), "variant 1 must open with a crack"
    print("THUNDER OK", ", ".join(f"v{i} {len(c) / SR:.1f}s peak {np.abs(c).max():.2f}" for i, c in enumerate(clips)))


main()
