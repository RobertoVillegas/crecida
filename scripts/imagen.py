# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy==2.4.*", "pillow==12.*"]
# ///
"""Dibuja la profundidad máxima que deja scripts/simular.ts: uv run scripts/imagen.py [10|25|50|100]"""

import sys
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
years = sys.argv[1] if len(sys.argv) > 1 else "10"
SIDE = 1024

relief = np.fromfile(ROOT / "public/terreno/relieve.bin", "<i2").reshape(SIDE, SIDE) / 100
depth = np.fromfile(ROOT / f".cache/maximo-{years}.f32", "<f4").reshape(256, 256)
depth = np.asarray(Image.fromarray(depth).resize((SIDE, SIDE), Image.Resampling.BILINEAR))
city = np.asarray(Image.open(ROOT / "public/terreno/mapa.webp").resize((SIDE, SIDE), Image.Resampling.BOX)) / 255

dy, dx = np.gradient(relief)
shade = np.clip(0.86 - dx * 0.16 + dy * 0.16, 0.45, 1.05)[..., None]
ground = np.array([0.93, 0.90, 0.84]) * shade
houses = city[..., 1:2] * 0.75
ground = ground * (1 - houses) + np.array([0.42, 0.36, 0.31]) * houses
t = np.clip(depth / 4, 0, 1)[..., None]
flood = np.array([0.55, 0.76, 0.90]) * (1 - t) + np.array([0.03, 0.20, 0.45]) * t
alpha = np.where(depth >= 0.25, 0.55 + 0.35 * t[..., 0], 0)[..., None]
river = city[..., 2:3]
picture = ground * (1 - alpha) + flood * alpha
picture = picture * (1 - river) + np.array([0.02, 0.13, 0.32]) * river
Image.fromarray((np.clip(picture, 0, 1) * 255).astype("u1")).save(ROOT / "docs/crecida.webp", quality=86)
