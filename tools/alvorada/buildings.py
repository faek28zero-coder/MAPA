"""Casas, árvores e a casa nº 608 da Rua Florestal."""
from __future__ import annotations

import math

import numpy as np

from . import config as C
from .collada import MeshBuilder, Vec3
from .roads import Road
from .terrain import elevation_at, slope

WALL_MATS = [
    ("casa_parede_branca", (232, 228, 218)),
    ("casa_parede_creme", (226, 208, 170)),
    ("casa_parede_rosa", (216, 168, 160)),
    ("casa_parede_azul", (168, 196, 210)),
    ("casa_parede_verde", (176, 196, 168)),
    ("casa_parede_amarela", (226, 206, 130)),
    ("casa_parede_terracota", (188, 126, 96)),
    ("casa_parede_cinza", (196, 194, 190)),
]
OTHER_MATS = {
    "casa_telha": (176, 92, 66),
    "casa_laje": (188, 186, 180),
    "casa_esquadria": (96, 72, 56),
    "arvore_copa": (62, 92, 46),
    "arvore_tronco": (86, 68, 52),
}
MATERIAL_COLORS = dict(WALL_MATS) | OTHER_MATS


def _quad_out(mesh: MeshBuilder, mat: str, a: Vec3, b: Vec3, c: Vec3, d: Vec3,
              out: Vec3) -> None:
    ax, ay, az = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    bx, by, bz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx
    if nx * out[0] + ny * out[1] + nz * out[2] < 0:
        mesh.quad(mat, d, c, b, a)
    else:
        mesh.quad(mat, a, b, c, d)


def _tri_out(mesh: MeshBuilder, mat: str, a: Vec3, b: Vec3, c: Vec3, out: Vec3) -> None:
    ax, ay, az = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    bx, by, bz = c[0] - a[0], c[1] - a[1], c[2] - a[2]
    nx, ny, nz = ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx
    if nx * out[0] + ny * out[1] + nz * out[2] < 0:
        mesh.tri(mat, a, c, b)
    else:
        mesh.tri(mat, a, b, c)


def _p(base: tuple[float, float], u: tuple[float, float], v: tuple[float, float],
       su: float, sv: float, z: float) -> Vec3:
    return (base[0] + u[0] * su + v[0] * sv,
            base[1] + u[1] * su + v[1] * sv,
            z)


class RoadIndex:
    CELL = 14.0

    def __init__(self, roads: list[Road]) -> None:
        self.cells: dict[tuple[int, int], list[tuple[float, float, float]]] = {}
        for r in roads:
            for x, y in r.pts:
                key = (int(x // self.CELL), int(y // self.CELL))
                self.cells.setdefault(key, []).append((float(x), float(y), r.half_width))

    def clearance(self, x: float, y: float) -> float:
        cx, cy = int(x // self.CELL), int(y // self.CELL)
        best = 1e9
        for i in range(cx - 1, cx + 2):
            for j in range(cy - 1, cy + 2):
                for px, py, hw in self.cells.get((i, j), ()):
                    d = math.hypot(px - x, py - y) - hw
                    if d < best:
                        best = d
        return best


class Builder:
    def __init__(self, heights: np.ndarray, rng: np.random.Generator) -> None:
        self.h = heights
        self.slope = slope(heights)
        self.rng = rng
        self.mesh = MeshBuilder()
        self.houses: list[dict] = []
        self.trees: list[tuple[float, float]] = []
        self.casa: tuple[float, float, float] | None = None

    def ground(self, x: float, y: float) -> float:
        return elevation_at(x, y, self.h)

    # ------------------------------------------------------------------ casa
    def house(self, cx: float, cy: float, ang: float, w: float, d: float,
              floors: int, wall_mat: str, flat_roof: bool,
              detail: bool = True) -> None:
        u = (math.cos(ang), math.sin(ang))
        v = (-math.sin(ang), math.cos(ang))
        hw, hd = w / 2.0, d / 2.0

        zs = [self.ground(*_p((cx, cy), u, v, su * hw, sv * hd, 0)[:2])
              for su in (-1, 1) for sv in (-1, 1)]
        zmin = min(zs)
        base = zmin - 3.4
        top = zmin + 2.9 * floors + 0.35

        fl = _p((cx, cy), u, v, -hw, -hd, 0.0)
        fr = _p((cx, cy), u, v, hw, -hd, 0.0)
        br = _p((cx, cy), u, v, hw, hd, 0.0)
        bl = _p((cx, cy), u, v, -hw, hd, 0.0)

        def wall(a: Vec3, b: Vec3, out: Vec3) -> None:
            _quad_out(self.mesh, wall_mat,
                      (a[0], a[1], base), (b[0], b[1], base),
                      (b[0], b[1], top), (a[0], a[1], top), out)

        wall(fl, fr, (v[0], v[1], 0.0))
        wall(fr, br, (u[0], u[1], 0.0))
        wall(br, bl, (-v[0], -v[1], 0.0))
        wall(bl, fl, (-u[0], -u[1], 0.0))

        # esquadrias na fachada (só perto do ponto de spawn — LOD)
        if detail:
            self._opening((cx, cy), u, v, hw, hd, 0.0, 0.95, 2.10, zmin, "casa_esquadria")
            for su in (-0.32, 0.32):
                self._opening((cx, cy), u, v, hw, hd, su * w, 0.85, 0.95,
                              zmin + 1.30, "casa_esquadria")

        if flat_roof:
            mat = "casa_laje"
            z1 = top + 0.30
            a = _p((cx, cy), u, v, -hw - 0.15, -hd - 0.15, z1)
            b = _p((cx, cy), u, v, hw + 0.15, -hd - 0.15, z1)
            c = _p((cx, cy), u, v, hw + 0.15, hd + 0.15, z1)
            dd = _p((cx, cy), u, v, -hw - 0.15, hd + 0.15, z1)
            _quad_out(self.mesh, mat, a, b, c, dd, (0.0, 0.0, 1.0))
            for p0, p1, out in ((a, b, (v[0], v[1], 0.0)), (b, c, (u[0], u[1], 0.0)),
                                (c, dd, (-v[0], -v[1], 0.0)),
                                (dd, a, (-u[0], -u[1], 0.0))):
                _quad_out(self.mesh, mat,
                          (p0[0], p0[1], top), (p1[0], p1[1], top),
                          (p1[0], p1[1], z1), (p0[0], p0[1], z1), out)
        else:
            mat = "casa_telha"
            rise = max(0.9, hd * 0.45)
            r0 = _p((cx, cy), u, v, -hw - 0.4, 0.0, top + rise)
            r1 = _p((cx, cy), u, v, hw + 0.4, 0.0, top + rise)
            e0 = _p((cx, cy), u, v, -hw - 0.4, -hd - 0.4, top)
            e1 = _p((cx, cy), u, v, hw + 0.4, -hd - 0.4, top)
            f0 = _p((cx, cy), u, v, -hw - 0.4, hd + 0.4, top)
            f1 = _p((cx, cy), u, v, hw + 0.4, hd + 0.4, top)
            _quad_out(self.mesh, mat, e0, e1, r1, r0, (0.0, 0.0, 1.0))
            _quad_out(self.mesh, mat, f1, f0, r0, r1, (0.0, 0.0, 1.0))
            _tri_out(self.mesh, mat, e0, r0, f0, (-u[0], -u[1], 0.0))
            _tri_out(self.mesh, mat, f1, r1, e1, (u[0], u[1], 0.0))

        self.houses.append({"x": cx, "y": cy, "w": w, "d": d, "top": top,
                            "ang": ang, "floors": floors, "wall": wall_mat})

    def _opening(self, center: tuple[float, float], u, v,
                 hw: float, hd: float, su: float, ow: float, oh: float,
                 z0: float, mat: str) -> None:
        """Porta/janela na fachada frontal (plano v = -hd, normal -v)."""
        off = -(hd + 0.07)
        base = (center[0] + v[0] * off, center[1] + v[1] * off)
        a = _p(base, u, v, su - ow / 2, 0.0, z0)
        b = _p(base, u, v, su + ow / 2, 0.0, z0)
        _quad_out(self.mesh, mat, a, b,
                  (b[0], b[1], z0 + oh), (a[0], a[1], z0 + oh),
                  (-v[0], -v[1], 0.0))

    # ---------------------------------------------------------------- árvore
    def tree(self, x: float, y: float) -> None:
        z = self.ground(x, y) - 0.2
        h = float(self.rng.uniform(3.8, 6.8))
        r = float(self.rng.uniform(1.4, 2.4))
        trunk_top = z + h * 0.45
        for i in range(4):
            a0, a1 = i * math.pi / 2, (i + 1) * math.pi / 2
            p0 = (x + math.cos(a0) * 0.32, y + math.sin(a0) * 0.32, z)
            p1 = (x + math.cos(a1) * 0.32, y + math.sin(a1) * 0.32, z)
            out = (math.cos(a0 + math.pi / 4), math.sin(a0 + math.pi / 4), 0.0)
            _quad_out(self.mesh, "arvore_tronco", p0, p1,
                      (p1[0], p1[1], trunk_top), (p0[0], p0[1], trunk_top), out)
        apex = (x, y, z + h)
        n = 6
        ring = [(x + math.cos(2 * math.pi * i / n) * r,
                 y + math.sin(2 * math.pi * i / n) * r,
                 trunk_top - h * 0.18) for i in range(n + 1)]
        for i in range(n):
            a, b = ring[i], ring[i + 1]
            mid = (a[0] + b[0] - 2 * x, a[1] + b[1] - 2 * y, 0.0)
            _tri_out(self.mesh, "arvore_copa", a, b, apex, mid)
        self.trees.append((x, y))

    # ------------------------------------------------------------------ rede
    def run(self, roads: list[Road], casa: tuple[float, float, float],
            total_cap: int = 5600, trees: int = 2600) -> None:
        idx = RoadIndex(roads)
        cell = 10.0
        placed: dict[tuple[int, int], list[tuple[float, float]]] = {}

        def far_from_house(x: float, y: float, gap: float = 8.5) -> bool:
            cx, cy = int(x // cell), int(y // cell)
            g2 = gap * gap
            for i in range(cx - 1, cx + 2):
                for j in range(cy - 1, cy + 2):
                    for px, py in placed.get((i, j), ()):
                        if (px - x) ** 2 + (py - y) ** 2 < g2:
                            return False
            return True

        def add(x: float, y: float) -> None:
            placed.setdefault((int(x // cell), int(y // cell)), []).append((x, y))

        # Casa nº 608: marco do mapa, no alto da Rua Florestal.
        cx, cy, ang = casa
        u = (math.cos(ang), math.sin(ang))
        v = (-math.sin(ang), math.cos(ang))
        hx = cx + u[0] * 1.0 + v[0] * 1.0
        hy = cy + u[1] * 1.0 + v[1] * 1.0
        self.house(hx, hy, ang, 9.0, 8.0, 2, "casa_parede_creme", False)
        add(hx, hy)
        self.casa = (hx, hy, ang)

        for road in roads:
            if len(self.houses) >= total_cap:
                break
            if road.kind in ("rodovia", "praca"):
                continue
            seg = np.hypot(*np.diff(road.pts, axis=0).T)
            s_total = float(seg.sum())
            s = 8.0
            put = 0
            per_road = min(60, max(4, int(s_total / 12.0)))
            while s < s_total - 8.0 and put < per_road:
                s += float(self.rng.uniform(10.0, 15.0))
                p, tan = _point_at(road, s)
                n = (-tan[1], tan[0])
                for side in (-1.0, 1.0):
                    off = road.half_width + float(self.rng.uniform(3.2, 5.0))
                    px = p[0] + n[0] * off * side
                    py = p[1] + n[1] * off * side
                    if idx.clearance(px, py) < 0.6:
                        continue
                    if not far_from_house(px, py):
                        continue
                    if (px - hx) ** 2 + (py - hy) ** 2 < 13 ** 2:
                        continue
                    ix = int(np.clip((px + C.WORLD / 2) / C.SQ, 0, C.RES - 1))
                    iy = int(np.clip((py + C.WORLD / 2) / C.SQ, 0, C.RES - 1))
                    if self.slope[iy, ix] > 1.9:
                        continue
                    wall_mat = WALL_MATS[int(self.rng.integers(0, len(WALL_MATS)))][0]
                    w = float(self.rng.uniform(6.0, 10.5))
                    dd = float(self.rng.uniform(6.0, 9.0))
                    floors = 1 if self.rng.random() < 0.45 else 2
                    flat = self.rng.random() < 0.5
                    rot = math.atan2(tan[1], tan[0]) + (0.0 if side > 0 else math.pi)
                    near = (px - hx) ** 2 + (py - hy) ** 2 < 520 ** 2
                    self.house(px, py, rot, w, dd, floors, wall_mat, flat, detail=near)
                    add(px, py)
                    put += 1
                    if len(self.houses) >= total_cap:
                        break
                if len(self.houses) >= total_cap:
                    break

        tries = 0
        while len(self.trees) < trees and tries < 260000:
            tries += 1
            x = float(self.rng.uniform(-C.WORLD / 2 + 18, C.WORLD / 2 - 18))
            y = float(self.rng.uniform(-C.WORLD / 2 + 18, C.WORLD / 2 - 18))
            if idx.clearance(x, y) < 3.5:
                continue
            if not far_from_house(x, y, 7.0):
                continue
            ix = int(np.clip((x + C.WORLD / 2) / C.SQ, 0, C.RES - 1))
            iy = int(np.clip((y + C.WORLD / 2) / C.SQ, 0, C.RES - 1))
            if self.slope[iy, ix] > 1.7:
                continue
            self.tree(x, y)


def _point_at(road: Road, s: float):
    """Ponto e tangente a `s` metros do in\u00edcio da via."""
    seg = np.hypot(*np.diff(road.pts, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    i = int(np.clip(np.searchsorted(cum, s) - 1, 0, len(road.pts) - 2))
    t = (s - cum[i]) / max(seg[i], 1e-6)
    p0, p1 = road.pts[i], road.pts[i + 1]
    p = (p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t)
    tan = (p1[0] - p0[0], p1[1] - p0[1])
    ln = math.hypot(*tan) or 1.0
    return p, (tan[0] / ln, tan[1] / ln)
