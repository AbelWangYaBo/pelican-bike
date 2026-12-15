"""Stage textures shared by both renderers, so the floor and the sky are the same in the
three.js scene and in the EEVEE film.

    node scripts/blender.mjs make_textures.py

public/textures/marble.png   4096^2, repeating every 19.2 m: near-black stone, thin gold veins,
                            joints every 1.2 m. sRGB.
public/textures/sky.png      2048x1024 equirectangular night sky. RGB = colour (sRGB),
                            alpha = cloud density (how much a lightning flash lights it up).
Pure numpy; bpy is only used to write the PNGs.
"""
import math
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public" / "textures"

MARBLE_SIZE = 4096
MARBLE_PERIOD = 19.2          # metres per repeat; 16 tile joints of 1.2 m
SKY_W, SKY_H = 2048, 1024
HORIZON = np.array([0.030, 0.016, 0.052], dtype=np.float32)
ZENITH = np.array([0.004, 0.003, 0.011], dtype=np.float32)
CLOUD = np.array([0.022, 0.020, 0.040], dtype=np.float32)


def hash21(x, y):
    px = np.mod(x * np.float32(123.34), 1.0).astype(np.float32)
    py = np.mod(y * np.float32(456.21), 1.0).astype(np.float32)
    total = px * (px + np.float32(45.32)) + py * (py + np.float32(45.32))
    return np.mod((px + total) * (py + total), 1.0).astype(np.float32)


def value_noise(x, y, period):
    """Value noise on a lattice that wraps every `period` cells, so the result tiles."""
    xi = np.floor(x)
    yi = np.floor(y)
    fx = (x - xi).astype(np.float32)
    fy = (y - yi).astype(np.float32)
    xi = xi.astype(np.int64)
    yi = yi.astype(np.int64)
    ux = fx * fx * (3 - 2 * fx)
    uy = fy * fy * (3 - 2 * fy)
    x0, x1 = np.mod(xi, period), np.mod(xi + 1, period)
    y0, y1 = np.mod(yi, period), np.mod(yi + 1, period)
    top = hash21(x0, y0) * (1 - ux) + hash21(x1, y0) * ux
    bottom = hash21(x0, y1) * (1 - ux) + hash21(x1, y1) * ux
    return (top * (1 - uy) + bottom * uy).astype(np.float32)


def fbm(x, y, cells, octaves=5):
    """x, y in metres over one tile; `cells` lattice cells per tile (doubles every octave)."""
    total = np.zeros_like(x, dtype=np.float32)
    amplitude = 0.5
    scale = cells / MARBLE_PERIOD
    period = cells
    for _ in range(octaves):
        total += amplitude * value_noise(x * scale + 3.7, y * scale + 1.3, period)
        scale *= 2
        period *= 2
        amplitude *= 0.5
    return total


def smoothstep(lo, hi, value):
    k = np.clip((value - lo) / (hi - lo), 0.0, 1.0)
    return (k * k * (3 - 2 * k)).astype(np.float32)


def to_srgb(linear, rng=None):
    """Linear light to sRGB. With `rng`, add half-a-step of noise: it hides 8-bit banding in
    smooth dark gradients (the sky) at the price of a much larger PNG, so textures that carry
    their own detail (the marble) skip it."""
    linear = np.maximum(linear, 0.0)
    srgb = np.where(linear <= 0.0031308, linear * 12.92, 1.055 * np.power(linear, 1 / 2.4) - 0.055)
    if rng is not None:
        srgb = srgb + (rng.random(srgb.shape, dtype=np.float32) - 0.5) / 255.0
    return np.clip(srgb, 0.0, 1.0).astype(np.float32)


def marble(rng):
    n = MARBLE_SIZE
    axis = (np.arange(n, dtype=np.float32) + 0.5) * (MARBLE_PERIOD / n)
    x, y = np.meshgrid(axis, axis)
    turn = 2 * math.pi / MARBLE_PERIOD
    turb = fbm(x, y, cells=12)
    vein1 = smoothstep(0.07, 0.0, np.abs(np.sin(x * (3 * turn) + y * turn + turb * 7.0)))
    vein2 = smoothstep(0.05, 0.0, np.abs(np.sin(x * (-4 * turn) + y * (10 * turn) + turb * 5.0 + 1.7)))
    tile = np.abs(np.mod(x / 1.2, 1.0) - 0.5), np.abs(np.mod(y / 1.2, 1.0) - 0.5)
    joint = smoothstep(0.4965, 0.5, np.maximum(tile[0], tile[1]))
    veins = np.maximum(vein1, vein2 * 0.8) * (0.3 + 0.7 * turb)
    base = np.stack([0.010, 0.009, 0.016], axis=-1) * (0.6 + 0.8 * turb)[..., None]
    gold = np.stack([0.95, 0.66, 0.22], axis=-1) * (veins * 0.4)[..., None]
    grout = 0.05 * joint * 0.45
    rgb = base + gold + grout[..., None]
    return to_srgb(rgb)


def sky(rng):
    cols = (np.arange(SKY_W, dtype=np.float32) + 0.5) / SKY_W
    rows = (np.arange(SKY_H, dtype=np.float32) + 0.5) / SKY_H
    u, v = np.meshgrid(cols, rows)
    longitude = (u - 0.5) * 2 * math.pi
    polar = v * math.pi                              # 0 at the zenith
    height = np.cos(polar)
    across = np.sin(polar)
    dx = across * np.sin(longitude)
    dz = across * np.cos(longitude)
    px = dx / np.maximum(height, 0.05) * 0.55        # the cloud plane seen from below
    py = dz / np.maximum(height, 0.05) * 0.55
    density = smoothstep(0.40, 0.78, fbm(px, py, cells=24)) * smoothstep(0.03, 0.25, height)
    base = HORIZON + (ZENITH - HORIZON) * smoothstep(0.0, 0.6, np.maximum(height, 0))[..., None]
    rgb = base + (CLOUD - base) * density[..., None]
    rgb = rgb * (height > 0)[..., None]               # nothing below the horizon
    return to_srgb(rgb, rng), density.astype(np.float32)


def write(name, rgb, alpha=None):
    height, width = rgb.shape[:2]
    image = bpy.data.images.new(name, width, height, alpha=alpha is not None)
    image.file_format = "PNG"
    opaque = np.ones((height, width, 1), np.float32)
    channels = alpha[..., None] if alpha is not None else opaque
    image.pixels.foreach_set(np.concatenate([rgb, channels], axis=-1).ravel())
    path = OUT / f"{name}.png"
    image.filepath_raw = str(path)
    image.save()
    print(f"TEXTURE {path.relative_to(ROOT)} {width}x{height} {path.stat().st_size // 1024} KB")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(20261215)
    write("marble", marble(rng))
    rgb, density = sky(rng)
    write("sky", rgb, density)


main()
