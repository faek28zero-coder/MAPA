"""Malha viária: definição, perfil longitudinal, corte do terreno e materiais."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import config as C
from .terrain import elevation_at, slope


@dataclass
class Road:
    name: str
    half_width: float
    kind: str                              # avenida | rua | travessa | praca
    ctrl: list[tuple[float, float]]        # pontos de controle em (d, y)
    pts: np.ndarray | None = None          # (N,2) coordenadas do mundo
    z: np.ndarray | None = None            # (N,) altura do eixo
    world: np.ndarray | None = None        # polilinha já em coordenadas do mundo

    def sample(self, step: float = 1.5) -> np.ndarray:
        """Converte o traçado em coordenadas do mundo."""
        if self.world is not None:
            pts = np.asarray(self.world, dtype=np.float64)
            seg = np.hypot(*np.diff(pts, axis=0).T)
            cum = np.concatenate([[0.0], np.cumsum(seg)])
            n = max(2, int(cum[-1] / step))
            s = np.linspace(0.0, cum[-1], n)
            self.pts = np.column_stack([np.interp(s, cum, pts[:, 0]),
                                        np.interp(s, cum, pts[:, 1])])
            return self.pts

        raise ValueError(f"via {self.name!r} sem geometria (use world=...)")

    @property
    def length(self) -> float:
        if self.pts is None:
            return 0.0
        return float(np.sum(np.hypot(*np.diff(self.pts, axis=0).T)))


# --------------------------------------------------------------------------
# Perfil longitudinal
# --------------------------------------------------------------------------
def _smooth(z: np.ndarray, window_m: float = 40.0, step: float = 1.5) -> np.ndarray:
    n = max(3, int(window_m / step) | 1)
    k = np.hanning(n)
    k /= k.sum()
    pad = n // 2
    zp = np.pad(z, pad, mode="edge")
    return np.convolve(zp, k, mode="valid")


def _limit_grade(z: np.ndarray, pts: np.ndarray, max_grade: float = float(C.MAX_GRADE)) -> np.ndarray:
    seg = np.hypot(*np.diff(pts, axis=0).T)
    z = z.copy()
    for i in range(1, len(z)):
        lim = max_grade * max(seg[i - 1], 0.2)
        z[i] = min(max(z[i], z[i - 1] - lim), z[i - 1] + lim)
    for i in range(len(z) - 2, -1, -1):
        lim = max_grade * max(seg[i], 0.2)
        z[i] = min(max(z[i], z[i + 1] - lim), z[i + 1] + lim)
    return z


def compute_profiles(roads: list[Road], base: np.ndarray) -> None:
    """Amostra o terreno ao longo de cada rua, suaviza e limita a rampa."""
    for r in roads:
        if r.pts is None:
            r.sample()
        z = np.array([elevation_at(x, y, base) for x, y in r.pts], dtype=np.float64)
        z = _smooth(z)
        z = _limit_grade(z, r.pts)
        r.z = z

    # Consistência nos cruzamentos: pontos de ruas diferentes muito próximos
    # compartilham a mesma altura.
    buckets: dict[tuple[int, int], list[tuple[Road, int]]] = {}
    for r in roads:
        for i, (x, y) in enumerate(r.pts):
            buckets.setdefault((int(round(x)), int(round(y))), []).append((r, i))
    for key, items in buckets.items():
        if len(items) < 2:
            continue
        names = {id(r) for r, _ in items}
        if len(names) < 2:
            continue
        avg = float(np.mean([r.z[i] for r, i in items]))
        for r, i in items:
            r.z[i] = avg
    for r in roads:
        r.z = _smooth(r.z, window_m=22.0)


# --------------------------------------------------------------------------
# Corte do terreno (cut & fill) + mapa de materiais
# --------------------------------------------------------------------------
def carve(base: np.ndarray, roads: list[Road], hw_pad: float = 2.2,
          blend_m: float = 11.0) -> tuple[np.ndarray, np.ndarray]:
    """Devolve (alturas finais, índices de material)."""
    from scipy.ndimage import distance_transform_edt

    mask = np.zeros((C.RES, C.RES), dtype=bool)
    hw_grid = np.zeros((C.RES, C.RES), dtype=np.float32)
    z_grid = np.zeros((C.RES, C.RES), dtype=np.float32)
    kind_grid = np.zeros((C.RES, C.RES), dtype=np.uint8)

    half = C.WORLD / 2.0
    for r in roads:
        ix = np.clip(np.round((r.pts[:, 0] + half) / C.SQ).astype(int), 0, C.RES - 1)
        iy = np.clip(np.round((r.pts[:, 1] + half) / C.SQ).astype(int), 0, C.RES - 1)
        mask[iy, ix] = True
        hw_grid[iy, ix] = r.half_width
        z_grid[iy, ix] = r.z
        kind_grid[iy, ix] = 1 if r.kind == "praca" else 0

    dist, idx = distance_transform_edt(~mask, sampling=C.SQ, return_indices=True)
    nearest_hw = hw_grid[idx[0], idx[1]]
    nearest_z = z_grid[idx[0], idx[1]]
    nearest_kind = kind_grid[idx[0], idx[1]]

    shoulder = blend_m
    t = np.clip((dist - nearest_hw) / shoulder, 0.0, 1.0)
    w = t * t * (3.0 - 2.0 * t)             # 0 na rua, 1 fora
    heights = base * w + nearest_z * (1.0 - w)

    mat = np.full((C.RES, C.RES), C.MAT_GRAMA, dtype=np.uint8)
    sl = slope(base)
    mat[sl > 0.55] = C.MAT_TERRA
    mat[sl > 0.95] = C.MAT_ROCHA

    on_road = dist <= nearest_hw - 0.4
    mat[on_road & (nearest_kind == 0)] = C.MAT_ASFALTO
    mat[on_road & (nearest_kind == 1)] = C.MAT_CALCADA
    sidewalk = (dist > nearest_hw - 0.4) & (dist <= nearest_hw + hw_pad + 0.8)
    mat[sidewalk] = C.MAT_CALCADA
    # calçada no entorno das praças também
    mat[(nearest_kind == 1) & (dist <= nearest_hw + 4.0)] = C.MAT_CALCADA

    return heights.astype(np.float32), mat
