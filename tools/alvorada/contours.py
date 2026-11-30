"""Rede viária a partir das curvas de nível do relevo.

Ruas de encosta no Brasil seguem as curvas de nível (ruas "em anel") e são
ligadas por ladeiras radiais. É exatamente isso que este módulo extrai do
campo de alturas com marching squares.
"""
from __future__ import annotations

import numpy as np
from skimage import measure

from . import config as C
from .roads import Road
from .terrain import valley_x

RUA_NAMES = [
    "Alvorada", "Monte Verde", "Bela Vista", "S\u00e3o Judas Tadeu",
    "Vista Alegre", "Pedra Grande", "das Ac\u00e1cias", "dos Ip\u00eas",
    "da Serra", "Cachoeira", "Alto do Morro", "do Mirante",
    "Boa Esperan\u00e7a", "Santa Rita", "Nova Esperan\u00e7a", "S\u00e3o Vicente",
    "S\u00e3o Jos\u00e9", "das Flores", "do Campo", "da Escola",
    "da Bica", "do Cruzeiro", "dos Pinheiros", "do Loteamento",
    "do Cedro", "da Pedreira", "da Paz", "Santo Ant\u00f4nio",
    "do Ros\u00e1rio", "da Piedade", "Bom Jesus", "das Palmeiras",
    "dos Coqueiros", "do C\u00f3rrego", "do Retiro", "do Horto",
    "da Gruta", "dos Passarinhos", "das Oliveiras", "do Tanque",
    "da Vargem", "do Sossego", "S\u00e3o Sebasti\u00e3o", "da Ladeira",
]


def _resample(pts: np.ndarray, step: float) -> np.ndarray:
    seg = np.hypot(*np.diff(pts, axis=0).T)
    if seg.size == 0 or seg.sum() < step:
        return pts
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    n = max(2, int(cum[-1] / step))
    s = np.linspace(0.0, cum[-1], n)
    x = np.interp(s, cum, pts[:, 0])
    y = np.interp(s, cum, pts[:, 1])
    return np.column_stack([x, y])


def _smooth(pts: np.ndarray, window: int = 7) -> np.ndarray:
    if len(pts) < window + 2:
        return pts
    k = np.hanning(window)
    k /= k.sum()
    pad = window // 2
    out = np.empty_like(pts)
    for i in range(2):
        out[:, i] = np.convolve(np.pad(pts[:, i], pad, mode="edge"), k, mode="valid")
    return out


def _clip_edges(pts: np.ndarray, margin: float = 75.0) -> np.ndarray | None:
    """Corta a parte da polilinha que sai da área do mapa."""
    lim = C.WORLD / 2.0 - margin
    inside = (np.abs(pts[:, 0]) < lim) & (np.abs(pts[:, 1]) < lim)
    if not inside.any():
        return None
    best, start, cur = (0, 0), None, 0
    for i, ok in enumerate(inside):
        if ok and start is None:
            start = i
        if (not ok or i == len(inside) - 1) and start is not None:
            end = i if not ok else i + 1
            if end - start > best[1] - best[0]:
                best = (start, end)
            start = None
    seg = pts[best[0]:best[1]]
    return seg if len(seg) > 3 else None


def contour_lines(base: np.ndarray, step: float = 16.0, n_levels: int = 7,
                  band: float = 800.0, min_len: float = 150.0,
                  coarse: float = 8.0, max_per_level: int = 5) -> list[tuple[float, np.ndarray]]:
    k = max(1, int(round(coarse / C.SQ)))
    small = base[::k, ::k].astype(np.float64)
    floor_level = float(np.percentile(small, 2)) + 6.0

    found: list[tuple[float, np.ndarray]] = []
    for i in range(n_levels):
        level = floor_level + step * (i + 1)
        if level > float(small.max()) - 8.0:
            break
        loops: list[tuple[float, np.ndarray]] = []
        for c in measure.find_contours(small, level):
            x = c[:, 1] * coarse - C.WORLD / 2.0
            y = c[:, 0] * coarse - C.WORLD / 2.0
            pts = np.column_stack([x, y])
            pts = _clip_edges(pts)
            if pts is None:
                continue
            length = float(np.sum(np.hypot(*np.diff(pts, axis=0).T)))
            if length < min_len:
                continue
            if float(np.median(np.abs(pts[:, 0] - valley_x(pts[:, 1])))) > band:
                continue
            loops.append((length, pts))
        loops.sort(key=lambda t: -t[0])
        for length, pts in loops[:max_per_level]:
            pts = _smooth(pts, 9)
            found.append((level, _resample(pts, 3.0)))
    return found


def build_network(base: np.ndarray, ave: Road, florestal: Road, praca: Road,
                  step: float = 16.0, n_levels: int = 7) -> list[Road]:
    """Monta a malha completa: avenida + anéis + ladeiras + praca."""
    rings = contour_lines(base, step=step, n_levels=n_levels)
    rings.sort(key=lambda t: t[0])

    roads: list[Road] = [ave, florestal, praca]
    name_i = 0

    def next_name(prefix: str) -> str:
        nonlocal name_i
        base_name = RUA_NAMES[name_i % len(RUA_NAMES)]
        suffix = ""
        if name_i >= len(RUA_NAMES):
            suffix = " II" if name_i < 2 * len(RUA_NAMES) else " III"
        name_i += 1
        return f"{prefix} {base_name}{suffix}"

    ring_roads: list[tuple[float, Road]] = []
    for level, pts in rings:
        if len(pts) < 8:
            continue
        hw = 4.5 if level < 60 else 4.0
        r = Road(next_name("Rua"), hw, "rua", [], world=pts)
        r.sample()
        ring_roads.append((level, r))
        roads.append(r)

    # ladeiras ligando cada anel ao anel de baixo (ou à avenida)
    ends: list[tuple[float, float]] = []
    for level, r in ring_roads:
        lower: list[np.ndarray] = [ave.pts]
        for lv, rr in ring_roads:
            if lv < level - 1e-6:
                lower.append(rr.pts)
        if not lower:
            continue
        low_pts = np.vstack(lower)
        n = len(r.pts)
        for frac in (0.22, 0.5, 0.78):
            i = int(n * frac)
            i = min(max(i, 0), n - 1)
            p = r.pts[i]
            d2 = (low_pts[:, 0] - p[0]) ** 2 + (low_pts[:, 1] - p[1]) ** 2
            j = int(np.argmin(d2))
            q = low_pts[j]
            dist = float(np.sqrt(d2[j]))
            if not (22.0 < dist < 260.0):
                continue
            if any((q[0] - ex) ** 2 + (q[1] - ey) ** 2 < 45.0 ** 2 for ex, ey in ends):
                continue
            ends.append((float(q[0]), float(q[1])))
            mid = ((p[0] + q[0]) / 2 + (p[1] - q[1]) * 0.16,
                   (p[1] + q[1]) / 2 - (p[0] - q[0]) * 0.16)
            pts = np.array([q, mid, p], dtype=np.float64)
            pts = _resample(_smooth(_resample(pts, 4.0), 7), 3.0)
            lad = Road(next_name("Ladeira"), 3.5, "rua", [], world=pts)
            lad.sample()
            roads.append(lad)

    return roads
