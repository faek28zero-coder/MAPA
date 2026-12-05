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
    "guia": (198, 196, 190),
    "muro": (204, 197, 182),
    "poste": (146, 144, 140),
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
        self.skipped = {"muro": 0, "poste": 0, "casa": 0}

    def ground(self, x: float, y: float) -> float:
        return elevation_at(x, y, self.h)

    # ------------------------------------------------------------------ casa
    def house(self, cx: float, cy: float, ang: float, w: float, d: float,
              floors: int, wall_mat: str, roof: str = "gable",
              shape: str = "rect", detail: bool = True) -> list[tuple[float, float]]:
        """Casa fiel em planta: retangular, em L ou em T, dentro do lote w×d.

        roof: 'gable' (2 águas), 'hip' (4 águas) ou 'flat' (laje).  Todos os
        blocos ficam DENTRO do retângulo w×d (o que _lot_clear checou), e o
        piso acompanha a cota da frente do lote (lado da rua).
        """
        u = (math.cos(ang), math.sin(ang))
        v = (-math.sin(ang), math.cos(ang))
        hw, hd = w / 2.0, d / 2.0

        zs = [self.ground(*_p((cx, cy), u, v, su * hw, sv * hd, 0)[:2])
              for su in (-1, 1) for sv in (-1, 1)]
        zmin = min(zs)
        # piso pela FRENTE do lote (lado da rua, sv = -1): a casa acompanha a
        # cota da rua/calçada. A v9 usava o canto mais BAIXO como referência
        # -- na encosta a frente ficava até 3 m dentro do morro.
        z_front = 0.5 * (zs[0] + zs[2])
        base = zmin - 0.6
        top = z_front + 2.9 * floors + 0.35

        if shape == "L":
            da = max(3.0, d * 0.52)
            aw = max(2.0, w * 0.38)
            su = 1.0 if self.rng.random() < 0.5 else -1.0
            blocks = [(0.0, -(d - da) / 2.0, w, da),
                      (-su * aw / 2.0, (d - da) / 2.0, w - aw, d - da)]
        elif shape == "T":
            da = max(2.6, d * 0.42)
            blocks = [(0.0, (d - da) / 2.0, w, d - da),
                      (0.0, -(d - da) / 2.0, w * 0.55, da)]
        else:
            blocks = [(0.0, 0.0, w, d)]

        centers = []
        for i, (bdu, bdv, bw, bd) in enumerate(blocks):
            bx = cx + u[0] * bdu + v[0] * bdv
            by = cy + u[1] * bdu + v[1] * bdv
            roof_b = roof if i == 0 else ("flat" if roof == "flat" else "gable")
            self._block(bx, by, ang, bw, bd, floors, wall_mat, roof_b,
                        base, top, detail=detail and i == 0,
                        front_block=(i == 0), z_front=z_front)
            centers.append((bx, by))

        self.houses.append({"x": cx, "y": cy, "w": w, "d": d, "top": top,
                            "ang": ang, "floors": floors, "wall": wall_mat})
        return centers

    def _block(self, cx: float, cy: float, ang: float, w: float, d: float,
               floors: int, wall_mat: str, roof: str,
               base: float, top: float, detail: bool, front_block: bool,
               z_front: float) -> None:
        u = (math.cos(ang), math.sin(ang))
        v = (-math.sin(ang), math.cos(ang))
        hw, hd = w / 2.0, d / 2.0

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
        if detail and front_block:
            self._opening((cx, cy), u, v, hw, hd, 0.0, 0.95, 2.10, z_front, "casa_esquadria")
            for su in (-0.32, 0.32):
                self._opening((cx, cy), u, v, hw, hd, su * w, 0.85, 0.95,
                              z_front + 1.30, "casa_esquadria")

        if roof == "flat":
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
        elif roof == "hip":
            mat = "casa_telha"
            rise = max(0.9, hd * 0.45)
            rl = max(0.12, hw - hd * 0.85)
            r0 = _p((cx, cy), u, v, -rl, 0.0, top + rise)
            r1 = _p((cx, cy), u, v, rl, 0.0, top + rise)
            e0 = _p((cx, cy), u, v, -hw - 0.4, -hd - 0.4, top)
            e1 = _p((cx, cy), u, v, hw + 0.4, -hd - 0.4, top)
            f0 = _p((cx, cy), u, v, -hw - 0.4, hd + 0.4, top)
            f1 = _p((cx, cy), u, v, hw + 0.4, hd + 0.4, top)
            _quad_out(self.mesh, mat, e0, e1, r1, r0, (0.0, 0.0, 1.0))
            _quad_out(self.mesh, mat, f1, f0, r0, r1, (0.0, 0.0, 1.0))
            _tri_out(self.mesh, mat, e0, r0, f0, (-u[0], -u[1], 0.0))
            _tri_out(self.mesh, mat, f1, r1, e1, (u[0], u[1], 0.0))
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


    # ------------------------------------------------------- mobiliário urbano
    def street_furniture(self, roads: list[Road], centre: tuple[float, float],
                         radius: float = 650.0, step: float = 4.0,
                         gap_fn=None) -> None:
        """Guia + calçada, muro de lote e postes nas ruas perto do spawn.

        ``gap_fn(x, y, own)`` devolve a folga até o asfalto de OUTRA via: onde
        outro trecho de rua cruza, o muro/poste/calçada NÃO nasce (na v9 o muro
        atravessava a rua vizinha -- 348 segmentos caíam dentro de outra via).
        """
        cx0, cy0 = centre
        for own, road in enumerate(roads):
            if road.kind in ("rodovia", "praca"):
                continue
            seg = np.hypot(*np.diff(road.pts, axis=0).T)
            cum = np.concatenate([[0.0], np.cumsum(seg)])
            s_total = float(cum[-1])
            s = 2.0
            while s < s_total - step:
                p0, t0 = _point_at(road, s)
                p1, t1 = _point_at(road, min(s + step, s_total))
                if ((p0[0] - cx0) ** 2 + (p0[1] - cy0) ** 2 > radius ** 2 and
                        (p1[0] - cx0) ** 2 + (p1[1] - cy0) ** 2 > radius ** 2):
                    s += step
                    continue
                n0, n1 = (-t0[1], t0[0]), (-t1[1], t1[0])
                hw = road.half_width
                z0 = float(road.z[int(np.clip(np.searchsorted(cum, s) - 1, 0, len(cum) - 2))])
                z1 = float(road.z[int(np.clip(np.searchsorted(cum, s + step) - 1, 0, len(cum) - 2))])
                k = int(s // step)

                def at(p, n, d, z):
                    return (p[0] + n[0] * d, p[1] + n[1] * d, z)

                def blocked(x: float, y: float) -> bool:
                    return gap_fn is not None and gap_fn(x, y, own) < 0.8

                for side, tag in ((1.0, 0), (-1.0, 1)):
                    nn0 = (n0[0] * side, n0[1] * side)
                    nn1 = (n1[0] * side, n1[1] * side)
                    # meio-fio: face vertical de 13 cm olhando para a rua
                    a0 = at(p0, nn0, hw + 0.05, z0)
                    a1 = at(p1, nn1, hw + 0.05, z1)
                    edge_mid = ((a0[0] + a1[0]) / 2, (a0[1] + a1[1]) / 2)
                    if blocked(*edge_mid):
                        continue
                    _quad_out(self.mesh, "guia", a0, a1,
                              (a1[0], a1[1], z1 + 0.14), (a0[0], a0[1], z0 + 0.14),
                              (-nn0[0], -nn0[1], 0.0))
                    # piso da calçada
                    b0 = at(p0, nn0, hw + 1.30, z0 + 0.14)
                    b1 = at(p1, nn1, hw + 1.30, z1 + 0.14)
                    _quad_out(self.mesh, "guia", (a0[0], a0[1], z0 + 0.14),
                              (a1[0], a1[1], z1 + 0.14), b1, b0, (0.0, 0.0, 1.0))
                    # muro de lote (vão de portão a cada ~14 passos)
                    if (k + tag) % 14 >= 12:
                        continue
                    w0 = at(p0, nn0, hw + 1.62, 0.0)
                    w1 = at(p1, nn1, hw + 1.62, 0.0)
                    # nenhuma parede pode entrar em FAIXA DE ROLAMENTO nenhum:
                    # 5 amostras do segmento contra as OUTRAS vias (gap_fn) e
                    # contra a PRÓPRIA via (a corda do muro corta curva fechada)
                    ownpts = road.pts
                    own_ok = True
                    for tt in (0.0, 0.25, 0.5, 0.75, 1.0):
                        sx = w0[0] + (w1[0] - w0[0]) * tt
                        sy = w0[1] + (w1[1] - w0[1]) * tt
                        if blocked(sx, sy):
                            own_ok = False
                            break
                        d2 = ((ownpts[:, 0] - sx) ** 2 + (ownpts[:, 1] - sy) ** 2).min()
                        if d2 < (hw + 0.7) ** 2:
                            own_ok = False
                            break
                    if not own_ok:
                        self.skipped["muro"] += 1
                        continue
                    g0 = self.ground(w0[0], w0[1]) - 0.30
                    g1 = self.ground(w1[0], w1[1]) - 0.30
                    hgt = 2.0
                    o0 = at(p0, nn0, hw + 1.78, 0.0)
                    o1 = at(p1, nn1, hw + 1.78, 0.0)
                    # face da rua
                    _quad_out(self.mesh, "muro", (w0[0], w0[1], g0), (w1[0], w1[1], g1),
                              (w1[0], w1[1], g1 + hgt), (w0[0], w0[1], g0 + hgt),
                              (-nn0[0], -nn0[1], 0.0))
                    # face do lote
                    _quad_out(self.mesh, "muro", (o0[0], o0[1], g0), (o1[0], o1[1], g1),
                              (o1[0], o1[1], g1 + hgt), (o0[0], o0[1], g0 + hgt),
                              (nn0[0], nn0[1], 0.0))
                    # topo
                    _quad_out(self.mesh, "muro", (w0[0], w0[1], g0 + hgt),
                              (w1[0], w1[1], g1 + hgt),
                              (o1[0], o1[1], g1 + hgt), (o0[0], o0[1], g0 + hgt),
                              (0.0, 0.0, 1.0))

                # poste de 36 em 36 m, alternando os lados
                if int(s) % 36 < step:
                    side = 1.0 if (int(s) // 36) % 2 == 0 else -1.0
                    lx = p0[0] + n0[0] * side * (hw + 1.15)
                    ly = p0[1] + n0[1] * side * (hw + 1.15)
                    if blocked(lx, ly):
                        self.skipped["poste"] += 1
                    else:
                        self.pole(lx, ly, 7.4)
                s += step

    def pole(self, x: float, y: float, h: float) -> None:
        """Poste: fuste quadrado + braço na ponta."""
        z = self.ground(x, y) - 0.2
        r = 0.12
        ring = [(x + math.cos(a) * r, y + math.sin(a) * r)
                for a in (0.0, math.pi / 2, math.pi, 1.5 * math.pi)]
        for i in range(4):
            a0, a1 = ring[i], ring[(i + 1) % 4]
            out = (a0[0] - x, a0[1] - y, 0.0)
            _quad_out(self.mesh, "poste", (a0[0], a0[1], z), (a1[0], a1[1], z),
                      (a1[0], a1[1], z + h), (a0[0], a0[1], z + h), out)
        _quad_out(self.mesh, "poste",
                  (x - 0.05, y - 0.05, z + h - 0.35), (x + 0.05, y - 0.05, z + h - 0.35),
                  (x + 0.05, y + 0.65, z + h - 0.35), (x - 0.05, y + 0.65, z + h - 0.35),
                  (0.0, 0.0, 1.0))

    def _lot_clear(self, px: float, py: float, ang: float, w: float, d: float,
                   idx: "RoadIndex") -> bool:
        """Nenhum canto da casa pode cair na pista de NENHUMA via."""
        u = (math.cos(ang), math.sin(ang))
        v = (-math.sin(ang), math.cos(ang))
        for su in (-1, 1):
            for sv in (-1, 1):
                cx = px + u[0] * su * w / 2 + v[0] * sv * d / 2
                cy = py + u[1] * su * w / 2 + v[1] * sv * d / 2
                if idx.clearance(cx, cy) < 0.8:
                    return False
        return True

    # ------------------------------------------------------------------ rede
    def run(self, roads: list[Road], casa: tuple[float, float, float],
            total_cap: int = 5600, trees: int = 2600) -> None:
        idx = RoadIndex(roads)
        cell = 10.0
        placed: dict[tuple[int, int], list[tuple[float, float]]] = {}

        # folga até o asfalto de OUTRA via (KD-tree dos eixos amostrados)
        from scipy.spatial import cKDTree

        all_pts = np.concatenate([r.pts for r in roads])
        all_id = np.concatenate([np.full(len(r.pts), k) for k, r in enumerate(roads)])
        hws = np.array([r.half_width for r in roads])
        tree = cKDTree(all_pts)

        def gap_fn(x: float, y: float, own: int) -> float:
            d, kk = tree.query((x, y), k=4)
            best = 1e9
            for dd, j in zip(np.atleast_1d(d), np.atleast_1d(kk)):
                o = int(all_id[j])
                if o == own:
                    continue
                best = min(best, float(dd) - hws[o])
            return best

        def far_from_house(x: float, y: float, gap: float = 5.6) -> bool:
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
        for bx, by in self.house(hx, hy, ang, 9.0, 8.0, 2, "casa_parede_creme",
                                 "gable"):
            add(bx, by)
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
            per_road = min(160, max(8, int(s_total / 5.2)))
            while s < s_total - 8.0 and put < per_road:
                s += float(self.rng.uniform(7.2, 10.2))
                p, tan = _point_at(road, s)
                n = (-tan[1], tan[0])
                for side in (-1.0, 1.0):
                    w = float(self.rng.uniform(5.0, 7.6))
                    dd = float(self.rng.uniform(7.0, 11.0))
                    base_off = road.half_width + 1.8 + dd / 2.0 + float(self.rng.uniform(0.2, 1.6))
                    # recuo medido do eixo da via; se algum canto cair na pista
                    # de outra via, a casa recua (ou desliza ao longo da rua)
                    # em vez de nascer no asfalto
                    px = py = 0.0
                    rot = 0.0
                    ok = False
                    for extra_off, lat in ((0.0, 0.0), (1.7, 0.0), (3.4, 0.0), (5.2, 0.0),
                                           (0.0, 7.0), (0.0, -7.0),
                                           (1.7, 7.0), (1.7, -7.0)):
                        s2 = max(6.0, min(s_total - 6.0, s + lat))
                        p2, t2 = _point_at(road, s2)
                        n2 = (-t2[1], t2[0])
                        off = base_off + extra_off
                        px = p2[0] + n2[0] * off * side
                        py = p2[1] + n2[1] * off * side
                        rot = math.atan2(t2[1], t2[0]) + (0.0 if side > 0 else math.pi)
                        if (self._lot_clear(px, py, rot, w, dd, idx)
                                and far_from_house(px, py)
                                and (px - hx) ** 2 + (py - hy) ** 2 >= 13 ** 2):
                            ok = True
                            break
                    if not ok:
                        self.skipped["casa"] += 1
                        continue
                    ix = int(np.clip((px + C.WORLD / 2) / C.SQ, 0, C.RES - 1))
                    iy = int(np.clip((py + C.WORLD / 2) / C.SQ, 0, C.RES - 1))
                    if self.slope[iy, ix] > 2.4:
                        continue
                    wall_mat = WALL_MATS[int(self.rng.integers(0, len(WALL_MATS)))][0]
                    floors = 1 if self.rng.random() < 0.45 else 2
                    # telhado fiel: laje ~30 %, 4 águas ~38 %, 2 águas ~32 %;
                    # planta: retangular ~50 %, em L ~30 %, em T ~20 %
                    r1 = self.rng.random()
                    roof = "flat" if r1 < 0.30 else (
                        "hip" if self.rng.random() < 0.55 else "gable")
                    rsh = self.rng.random()
                    shape = "rect" if rsh < 0.50 else ("L" if rsh < 0.80 else "T")
                    near = (px - hx) ** 2 + (py - hy) ** 2 < 520 ** 2
                    centers = self.house(px, py, rot, w, dd, floors, wall_mat,
                                         roof, shape, detail=near)
                    for bx, by in centers:
                        add(bx, by)
                    put += 1
                    if len(self.houses) >= total_cap:
                        break
                if len(self.houses) >= total_cap:
                    break

        # calçada, muro e poste perto do spawn (detalhe onde o jogador anda)
        self.street_furniture(roads, (hx, hy), radius=650.0, gap_fn=gap_fn)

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
