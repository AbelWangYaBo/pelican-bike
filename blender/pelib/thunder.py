"""Thunder synthesized from shaped noise. No recordings anywhere in the pipeline.

A clap of thunder is built as low-passed noise that swells and rolls away (the rumble) plus,
for close strikes, a handful of short high-passed noise bursts (the crack). The four variants
cover near, overhead, medium and far. Pure numpy, so this runs outside a Blender scene too.
"""
import numpy as np

SR = 44100
VARIANTS = (
    # seconds, crack strength, rumble low-pass (Hz), rumble decay (s), second roll onset (s)
    {"seconds": 3.2, "crack": 0.8, "cutoff": 260.0, "decay": 0.9, "echo": 0.45},  # 0 near: crack, then a long roll
    {"seconds": 2.6, "crack": 1.0, "cutoff": 420.0, "decay": 0.6, "echo": None},  # 1 overhead: sharp crack
    {"seconds": 3.8, "crack": 0.5, "cutoff": 220.0, "decay": 1.1, "echo": 0.70},  # 2 medium: double roll
    {"seconds": 4.6, "crack": 0.0, "cutoff": 120.0, "decay": 1.5, "echo": 0.90},  # 3 far: dull roll only
)


def shaped(rng, count, low, high):
    """Unit-peak noise band-limited to low..high Hz with soft 4th-order edges."""
    spec = np.fft.rfft(rng.standard_normal(count))
    freqs = np.maximum(np.fft.rfftfreq(count, 1.0 / SR), 1.0)
    gain = 1.0 / (1.0 + (low / freqs) ** 4) / (1.0 + (freqs / high) ** 4)
    out = np.fft.irfft(spec * gain, count)
    return out / (np.abs(out).max() + 1e-9)


def rumble(rng, count, cutoff, decay, attack, onset):
    noise = shaped(rng, count, 22.0, cutoff)
    t = np.arange(count) / SR - onset
    envelope = np.where(t > 0, (1.0 - np.exp(-np.maximum(t, 0) / attack)) * np.exp(-np.maximum(t, 0) / decay), 0.0)
    swell = 0.65 + 0.7 * np.abs(shaped(rng, count, 0.4, 3.0))        # slow bumps make it "roll"
    return noise * envelope * swell


def crack(rng, count):
    out = np.zeros(count)
    t = np.arange(count) / SR
    for delay, gain in ((0.0, 1.0), (0.021, 0.55), (0.049, 0.4), (0.083, 0.25)):   # the crack stutters
        local = t - delay
        out += gain * shaped(rng, count, 1300.0, 7500.0) * np.where(local > 0, np.exp(-np.maximum(local, 0) / 0.035), 0.0)
    out += 0.8 * shaped(rng, count, 2500.0, 9000.0) * np.exp(-t / 0.008)            # the initial snap
    return out / (np.abs(out).max() + 1e-9)


def thunder(variant, seed=0):
    """One stereo thunderclap as a float array of shape (samples, 2), peak just under full scale."""
    spec = VARIANTS[variant]
    count = int(spec["seconds"] * SR)

    def voice(offset):
        rng = np.random.default_rng(seed * 10 + variant * 100 + offset)
        attack = 0.05 if spec["crack"] > 0 else 0.18
        body = rumble(rng, count, spec["cutoff"], spec["decay"], attack, 0.0)
        if spec["echo"]:
            body += 0.8 * rumble(rng, count, spec["cutoff"] * 0.8, spec["decay"], 0.12, spec["echo"])
        body = body / (np.abs(body).max() + 1e-9)
        return body + spec["crack"] * crack(rng, count)

    common, side = voice(0), voice(1) * 0.45                      # one source, a little width around it
    stereo = np.stack([common + side, common - side], axis=1)
    fade = np.ones(count)                                           # clean ending: last 0.7 s fade out
    tail = int(0.7 * SR)
    fade[-tail:] = 0.5 + 0.5 * np.cos(np.linspace(0.0, np.pi, tail))
    stereo = np.tanh(1.6 * stereo / (np.abs(stereo).max() + 1e-9)) * fade[:, None]
    return stereo / (np.abs(stereo).max() + 1e-9) * 0.891         # -1 dBFS


def to_pcm16(stereo):
    return np.clip(np.round(stereo * 32767.0), -32768, 32767).astype("<i2")
