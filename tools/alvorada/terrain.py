"""Relevo do bairro: vale encaixado da Avenida Cardoso cercado de morros."""
from __future__ import annotations

import numpy as np

from . import config as C
from .noise import fbm, ridged


def axis() -> np.ndarray:
    i = np.arange(C.RES, dtype=np.float32)
    return i * C.SQ - C.WORLD / 2.0


def coords() -> tuple[np.ndarray, np.ndarray]:
    a = axis()
    return np.meshgrid(a, a)


def valley_x(y: np.ndarray | float) -> np.ndarray:
    """Eixo do vale (Avenida Cardoso)."""
    y = np.asarray(y, dtype=np.float32)
    return (74.0 * np.sin(y / 380.0) +
            92.0 * np.sin(y / 1400.0 + 1.1) + 16.0)


def _seg_dist(X, Y, p0, p1):
    ax, ay = p0
    bx, by = p1
    dx, dy = bx - ax, by - ay
    ll = dx * dx + dy * dy
    t = np.clip(((X - ax) * dx + (Y - ay) * dy) / ll, 0.0, 1.0)
    return np.hypot(X - (ax + t * dx), Y - (ay + t * dy))


def smoothstep(e0: float, e1: float, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


# (x, y, amplitude, sigma_x, sigma_y): morros que fecham o bairro
HILLS = [
    (700.0, -560.0, 26.0, 240.0, 220.0),
    (780.0, 420.0, 22.0, 250.0, 260.0),
    (330.0, 900.0, 18.0, 240.0, 200.0),
    (-620.0, -480.0, 28.0, 230.0, 240.0),
    (-680.0, 430.0, 24.0, 250.0, 250.0),
    (-300.0, -900.0, 16.0, 220.0, 190.0),
]

# (p0, p1, profundidade, largura): grotas que cortam as encostas
RAVINES = [
    ((700.0, -560.0), (150.0, -650.0), 14.0, 150.0),
    ((780.0, 420.0), (70.0, 330.0), 12.0, 160.0),
    ((-620.0, -480.0), (30.0, -390.0), 13.0, 150.0),
    ((-680.0, 430.0), (20.0, 540.0), 11.0, 160.0),
    ((330.0, 900.0), (90.0, 780.0), 9.0, 140.0),
]


def base_height(X: np.ndarray, Y: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    d = np.abs(X - valley_x(Y))

    # encosta íngreme saindo da várzea + ombreiras que seguem subindo
    s1 = smoothstep(0.0, 520.0, d)
    s2 = smoothstep(520.0, 1050.0, d)
    h = 104.0 * s1 ** 1.08 + 34.0 * s2 ** 1.3

    for cx, cy, amp, sx, sy in HILLS:
        h += amp * np.exp(-(((X - cx) / sx) ** 2 + ((Y - cy) / sy) ** 2))

    for p0, p1, depth, wid in RAVINES:
        h -= depth * (1.0 - smoothstep(30.0, wid, _seg_dist(X, Y, p0, p1))) \
            * smoothstep(50.0, 220.0, d)

    # detalhe do terreno (suave nas ruas, mais forte nas encostas)
    t = np.clip(d / 700.0, 0.0, 1.0)
    h += (fbm(C.RES, rng, octaves=3, base_cell=340) - 0.5) * (4.0 + 6.0 * t)
    h += (ridged(C.RES, rng, octaves=3, base_cell=480) - 0.55) * (4.0 + 8.0 * t)

    # várzea aplainada junto ao córrego
    floor = 1.0 - smoothstep(0.0, 70.0, d)
    h = h * (1.0 - 0.85 * floor) + 0.85 * floor * 2.0

    return np.clip(h, 0.0, C.MAX_HEIGHT - 20.0)


def elevation_at(x: float, y: float, h: np.ndarray) -> float:
    ix = int(np.clip(round((x + C.WORLD / 2.0) / C.SQ), 0, C.RES - 1))
    iy = int(np.clip(round((y + C.WORLD / 2.0) / C.SQ), 0, C.RES - 1))
    return float(h[iy, ix])


def slope(h: np.ndarray) -> np.ndarray:
    gx, gy = np.gradient(h, C.SQ)
    return np.hypot(gx, gy)
