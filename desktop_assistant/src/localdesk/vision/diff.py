"""Fast perceptual-hash and pixel-delta screen change detection."""

from __future__ import annotations

import hashlib

import numpy as np
from PIL import Image


def average_hash(image: Image.Image, hash_size: int = 8) -> str:
    """Compute a compact average perceptual hash hex string."""
    gray = image.convert("L").resize((hash_size, hash_size), Image.Resampling.BILINEAR)
    arr = np.asarray(gray, dtype=np.float32)
    mean = float(arr.mean())
    bits = (arr >= mean).flatten()
    byte_arr = np.packbits(bits)
    return byte_arr.tobytes().hex()


def exact_frame_hash(image: Image.Image) -> str:
    thumb = image.convert("RGB").resize((128, 72), Image.Resampling.BILINEAR)
    return hashlib.sha256(thumb.tobytes()).hexdigest()


def mean_pixel_delta(before: Image.Image, after: Image.Image) -> float:
    """Return normalized mean absolute pixel difference in [0.0, 1.0]."""
    size = (160, 90)
    a = np.asarray(before.convert("L").resize(size, Image.Resampling.BILINEAR), dtype=np.float32)
    b = np.asarray(after.convert("L").resize(size, Image.Resampling.BILINEAR), dtype=np.float32)
    return float(np.mean(np.abs(a - b)) / 255.0)


def frames_differ(before: Image.Image, after: Image.Image, threshold: float = 0.005) -> bool:
    """True when meaningful visual change exceeds noise/cursor-blink threshold."""
    return mean_pixel_delta(before, after) >= threshold
