"""Render a map plate from the archived Kalpi surface model, in its native orientation."""
from pathlib import Path

import numpy as np
from PIL import Image

here = Path(__file__).resolve().parent
elevation = Image.open(here.parent / "regional/kalpi-elevation.tif")
height = np.asarray(elevation.resize((1340, 900), Image.Resampling.BICUBIC))
dy, dx = np.gradient(height)
light = np.clip(0.46 + 0.32 * (dx + dy) + (height - 110) / 110, 0, 1)
low, high = np.array([17, 49, 63]), np.array([136, 177, 167])
rgb = low + light[..., None] * (high - low)
bands = np.floor(height / 5)
edge = np.zeros(height.shape, dtype=bool)
edge[1:] |= bands[1:] != bands[:-1]
edge[:, 1:] |= bands[:, 1:] != bands[:, :-1]
rgb[edge] = .68 * rgb[edge] + .32 * np.array([211, 228, 202])
Image.fromarray(rgb.astype("uint8")).save(here / "assets/kalpi-relief.jpg", quality=92)
