"""Malha viária real de Alvorada, carregada do traçado vetorizado do Maps.

A geometria vem de ``data/ruas_tracejadas.json`` (ver ``alvorada.trace``):
eixo das vias em metros, origem no centro da janela mapeada, +Y = norte.
"""
from __future__ import annotations

import math

import numpy as np

from . import config as C
from . import trace
from .roads import Road

# --- pontos-chave no sistema de pixels da captura de referência ------------
# Eixo do vale: Avenida Cardoso de Menezes, seguindo o traçado real e
# prolongado para além das pontas para o campo de encosta não fechar em cone.
AXIS_PX = [(-360, 356), (0, 330), (200, 316), (380, 300), (560, 288), (700, 278),
           (800, 290), (880, 302), (960, 290), (1030, 268), (1105, 250)]

# Casa nº 608 — pino do Google Maps na Rua Florestal.
PIN_PX = (1235, 200)


def _to_world(px: float, py: float) -> tuple[float, float]:
    cx, cy = trace._centre()
    return (px - cx) * trace.PX_M, (cy - py) * trace.PX_M


def axis() -> np.ndarray:
    """Eixo do vale (Avenida Cardoso) em coordenadas de mundo."""
    return np.asarray([_to_world(x, y) for x, y in AXIS_PX], dtype=np.float64)


def pin() -> tuple[float, float]:
    return _to_world(*PIN_PX)


def _clip(pts: np.ndarray, half: float) -> list[np.ndarray]:
    """Corta a polilinha na caixa [-half, half] (Liang-Barsky por segmento)."""
    out: list[np.ndarray] = []
    run: list[tuple[float, float]] = []

    def lin(p, q, t0, t1):
        if p == 0:
            return t0, t1, q >= 0
        r = q / p
        if p < 0:
            if r > t1:
                return t0, t1, False
            t0 = max(t0, r)
        else:
            if r < t0:
                return t0, t1, False
            t1 = min(t1, r)
        return t0, t1, True

    for a, b in zip(pts[:-1], pts[1:]):
        dx, dy = b[0] - a[0], b[1] - a[1]
        t0, t1 = 0.0, 1.0
        ok = True
        for p, q in ((-dx, a[0] + half), (dx, half - a[0]),
                     (-dy, a[1] + half), (dy, half - a[1])):
            t0, t1, ok = lin(p, q, t0, t1)
            if not ok:
                break
        if not ok:
            if len(run) > 1:
                out.append(np.asarray(run))
            run = []
            continue
        p0 = (a[0] + dx * t0, a[1] + dy * t0)
        p1 = (a[0] + dx * t1, a[1] + dy * t1)
        if run and np.hypot(run[-1][0] - p0[0], run[-1][1] - p0[1]) < 0.01:
            run.append(p1)
        else:
            if len(run) > 1:
                out.append(np.asarray(run))
            run = [p0, p1]
    if len(run) > 1:
        out.append(np.asarray(run))
    return out


# --------------------------------------------------------------------------
def network() -> list[Road]:
    """Todas as vias traçadas viram objetos `Road` prontos para o carve."""
    data = trace.load()
    roads: list[Road] = []
    unnamed = 0
    half = C.WORLD / 2.0 - 14.0
    for item in data["roads"]:
        name = item.get("name")
        if not name:
            unnamed += 1
            name = f"Rua s/n {unnamed}"
        kind = item.get("kind", "rua")
        hw = float(item.get("half_width", 3.25))
        pts = np.asarray(item["pts"], dtype=np.float64)
        for piece in _clip(pts, half):
            r = Road(name, hw, kind, [], world=piece)
            r.sample()
            if r.length < 6.0:
                continue
            roads.append(r)
    return roads


def casa_608(roads: list[Road]) -> tuple[float, float, float]:
    """Posição da casa nº 608: sobre a Rua Florestal, no pino do mapa."""
    px, py = pin()
    florestal = [r for r in roads if r.name == "Rua Florestal"]
    if not florestal:
        florestal = roads
    best = None
    for r in florestal:
        d = np.hypot(r.pts[:, 0] - px, r.pts[:, 1] - py)
        i = int(np.argmin(d))
        if best is None or d[i] < best[0]:
            best = (float(d[i]), r, i)
    _, road, i = best
    i = max(1, min(len(road.pts) - 2, i))
    p = road.pts[i]
    q = road.pts[min(len(road.pts) - 1, i + 6)]
    ang = math.atan2(q[1] - p[1], q[0] - p[0])
    side = road.half_width + 1.9 + 4.4
    return (float(p[0] - math.sin(ang) * side),
            float(p[1] + math.cos(ang) * side), ang)


def spawn(roads: list[Road]) -> tuple[float, float, float, Road, int, float]:
    """Ponto de nascimento: na pista da Florestal, de frente para o vale."""
    px, py = pin()
    florestal = [r for r in roads if r.name == "Rua Florestal"] or roads
    best = None
    for r in florestal:
        d = np.hypot(r.pts[:, 0] - px, r.pts[:, 1] - py)
        i = int(np.argmin(d))
        if best is None or d[i] < best[0]:
            best = (float(d[i]), r, i)
    _, road, i = best
    i = max(2, min(len(road.pts) - 2, i))
    z = float(road.z[i]) + 1.7 if road.z is not None else 0.0
    # rumo: subindo a rua (para o lado da casa 608)
    j = min(len(road.pts) - 1, i + 8)
    d = np.hypot(road.pts[j][0] - road.pts[i][0], road.pts[j][1] - road.pts[i][1])
    if d < 4.0:
        j = max(0, i - 8)
    yaw = math.atan2(float(road.pts[j][1] - road.pts[i][1]),
                     float(road.pts[j][0] - road.pts[i][0]))
    return float(road.pts[i][0]), float(road.pts[i][1]), z, road, i, yaw
