"""Тоналізація: та сама формула, що й у roomScene.ts."""
import numpy as np, os
EXPOSURE = float(os.environ.get('EXPO', .72))
def look(x):
    x = np.maximum(x, 0) * EXPOSURE; a, b, c, d, e = 2.51, .03, 2.43, .59, .14; y = x * .62; y = np.clip(y * (a * y + b) / (y * (c * y + d) + e), 0, 1); l = y @ np.array([.2126, .7152, .0722]); y = np.clip(l[..., None] + (y - l[..., None]) * 1.04, 0, 1); return np.where(y <= .0031308, y * 12.92, 1.055 * np.maximum(y, 1e-9) ** (1 / 2.4) - .055)
