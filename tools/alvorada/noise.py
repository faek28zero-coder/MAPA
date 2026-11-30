"""Ruído procedural (value noise) em numpy/pillow.

Usado para dar rugosidade ao relevo sem depender de ruído externo.
"""
from __future__ import annotations

import numpy as np
from PIL import Image


def _random_grid(n: int, cell: int, rng: np.random.Generator) -> np.ndarray:
    g = max(2, n // max(1, cell) + 2)
    return rng.random((g, g)).astype(np.float32)


def value_noise(n: int, cell: int, rng: np.random.Generator) -> np.ndarray:
    """Ruído suave em [0,1] de tamanho n x n, com ~`cell` pixels por célula."""
    grid = _random_grid(n, cell, rng)
    img = Image.fromarray(grid, mode="F")
    img = img.resize((n, n), Image.BICUBIC)
    return np.asarray(img, dtype=np.float32)


def fbm(n: int, rng: np.random.Generator, octaves: int = 5,
        base_cell: int = 96, gain: float = 0.5) -> np.ndarray:
    """Soma de oitavas de value noise, normalizada para [0,1]."""
    total = np.zeros((n, n), dtype=np.float32)
    amp, norm, cell = 1.0, 0.0, base_cell
    for _ in range(octaves):
        total += amp * value_noise(n, cell, rng)
        norm += amp
        amp *= gain
        cell = max(2, cell // 2)
    return total / norm


def ridged(n: int, rng: np.random.Generator, octaves: int = 4,
           base_cell: int = 128) -> np.ndarray:
    """Ruído "ridged": cristas de morro, em [0,1]."""
    f = fbm(n, rng, octaves=octaves, base_cell=base_cell)
    r = np.clip(1.0 - np.abs(2.0 * f - 1.0), 0.0, 1.0)
    return r ** 1.8
