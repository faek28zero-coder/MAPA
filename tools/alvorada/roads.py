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
    out = np.convolve(zp, k, mode="valid")
    # v13: preserva as PONTAS — o pad "edge" puxa o endpoint para o interior;
    # numa rua que desce até um nó o endpoint subia ~janela x rampa (até ~7 m
    # no X da Faria Pereira) e esse degrau propagava pelo avg de cruzamento.
    out[0], out[-1] = z[0], z[-1]
    return out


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


def _backlimit(z: np.ndarray, pts: np.ndarray, max_grade: float = float(C.MAX_GRADE)) -> np.ndarray:
    """Só o passe backward do _limit_grade (v13): contém a rampa de chegada
    aos nós sem re-arrastar as pontas (o passe forward levanta o endpoint
    até o interior suavizado e reabre o degrau do cruzamento)."""
    seg = np.hypot(*np.diff(pts, axis=0).T)
    z = z.copy()
    for i in range(len(z) - 2, -1, -1):
        lim = max_grade * max(seg[i], 0.2)
        z[i] = min(max(z[i], z[i + 1] - lim), z[i + 1] + lim)
    return z


def _anchor_limit(z: np.ndarray, pts: np.ndarray, max_grade: float,
                  z0: float, z1: float) -> np.ndarray:
    """Limita a rampa com as PONTAS FIXAS nas cotas-âncora dos nós (v13).

    O _limit_grade comum deixa o passe forward "desapegar" do terreno onde a
    rampa crua é mais íngreme que o teto: o envelope desce a cap por conta
    própria e chega ao nó flutuando (no X da Faria Pereira eram +16 m). Aqui
    as duas pontas são âncoras imutáveis e o interior é contido por ambos os
    lados, então a rua SEMPRE pousa na cota do cruzamento.
    """
    seg = np.hypot(*np.diff(pts, axis=0).T)
    z = z.copy()
    z[0], z[-1] = z0, z1
    for i in range(1, len(z) - 1):
        lim = max_grade * max(seg[i - 1], 0.2)
        z[i] = min(max(z[i], z[i - 1] - lim), z[i - 1] + lim)
    lim = max_grade * max(seg[-1], 0.2)
    z[-2] = min(max(z[-2], z[-1] - lim), z[-1] + lim)
    for i in range(len(z) - 2, 0, -1):
        lim = max_grade * max(seg[i], 0.2)
        z[i] = min(max(z[i], z[i + 1] - lim), z[i + 1] + lim)
    lim = max_grade * max(seg[0], 0.2)
    z[1] = min(max(z[1], z[0] - lim), z[0] + lim)
    return z


def compute_profiles(roads: list[Road], base: np.ndarray) -> None:
    """Amostra o terreno ao longo de cada rua, suaviza e limita a rampa.

    v13: as PONTAS das vias ficam ancoradas na cota média do nó (terreno
    cru) e o limite de rampa roda com pontas fixas (_anchor_limit) — assim a
    rua sempre pousa na cota do cruzamento, sem o float do envelope de cap.
    Janelas curtas (10/8 m): o ruído já nasce amortecido a 10 % junto às
    vias; janelas largas (40/22 m) arredondavam o fundo das rampas p/ cima.
    """
    for r in roads:
        if r.pts is None:
            r.sample()
        r.z = np.array([elevation_at(x, y, base) for x, y in r.pts],
                       dtype=np.float64)

    # v13: o teto de rampa efetivo jamais fica abaixo da MÉDIA real da via —
    # se ficasse, os envelopes de âncora (início/teto e fim/teto) se cruzam e
    # o perfil serrilha entre os dois limites (picos de ±260 % na v13-pre).
    _junction_avg(roads)
    anchors = {}
    for r in roads:
        anchors[(id(r), 0)] = float(r.z[0])
        anchors[(id(r), -1)] = float(r.z[-1])
    caps = {}
    for r in roads:
        seg = np.hypot(*np.diff(r.pts, axis=0).T)
        L = float(seg.sum())
        avg = abs(float(r.z[-1] - r.z[0])) / max(L, 1.0)
        cap = C.STEEP_ROADS.get(r.name, C.MAX_GRADE)
        caps[id(r)] = max(cap, avg * 1.05)
        if caps[id(r)] > cap + 1e-9:
            print(f"    cap elevado p/ média real: {r.name!r} "
                  f"{cap*100:.0f}% -> {caps[id(r)]*100:.1f}%")
    for window in (10.0, 10.0, 8.0):
        for r in roads:
            r.z = _smooth(r.z, window_m=window)
            r.z = _anchor_limit(r.z, r.pts, caps[id(r)],
                                anchors[(id(r), 0)], anchors[(id(r), -1)])
        _junction_avg(roads)
        # NOTA (v13): as âncoras NÃO são re-snapshoteadas aqui — elas ficam
        # fixas no terreno cru; re-snapshotear deixava o nó "inflacionar"
        # com os endpoints que estavam rodando os envelopes de cap (o X da
        # Faria subia 781 -> 792 rodada após rodada).
    # v13b: fecha com _anchor_limit — as pontas voltam EXATAMENTE às âncoras
    # (a _junction_avg pode tê-las movido pela média com pontos internos de
    # vias que cruzam o nó) e o cap vale até o último metro.
    for r in roads:
        r.z = _anchor_limit(r.z, r.pts, caps[id(r)],
                            anchors[(id(r), 0)], anchors[(id(r), -1)])


def _junction_avg(roads: list[Road]) -> int:
    """Cota média nos pontos COINCIDENTES de vias diferentes (v13b).

    O agrupamento antigo por célula de 1 m tinha dois defeitos: dividia nós
    maiores que 1 m entre células (pontas do mesmo cruzamento ficavam com
    cotas diferentes) e arrastava pontos internos que só passavam a menos de
    1 m do nó (o último metro da via era reescrito com a média, abrindo
    degrau no cap). Aqui só coincidência real une pontos: pares de vias
    diferentes a < 1.2 m, via grid de 2 m + união-find.
    """
    pts: list[tuple[float, float, int, int]] = []   # x, y, via, índice
    for ri, r in enumerate(roads):
        for i, (x, y) in enumerate(r.pts):
            pts.append((float(x), float(y), ri, i))
    parent = list(range(len(pts)))

    def find(a: int) -> int:
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    cell: dict[tuple[int, int], list[int]] = {}
    for k, (x, y, _, _) in enumerate(pts):
        cell.setdefault((int(x // 2.0), int(y // 2.0)), []).append(k)
    for k, (x, y, ri, _) in enumerate(pts):
        cx, cy = int(x // 2.0), int(y // 2.0)
        for di in (-1, 0, 1):
            for dj in (-1, 0, 1):
                for j in cell.get((cx + di, cy + dj), ()):
                    if j <= k:
                        continue
                    xj, yj, rj, _ = pts[j]
                    if rj == ri:
                        continue
                    if (xj - x) ** 2 + (yj - y) ** 2 < 1.44:      # 1.2 m
                        ra, rb = find(k), find(j)
                        if ra != rb:
                            parent[ra] = rb
    groups: dict[int, list[int]] = {}
    for k in range(len(pts)):
        groups.setdefault(find(k), []).append(k)
    n_fix = 0
    for members in groups.values():
        if len(members) < 2:
            continue
        avg = float(np.mean([roads[pts[k][2]].z[pts[k][3]] for k in members]))
        for k in members:
            roads[pts[k][2]].z[pts[k][3]] = avg
            n_fix += 1
    return n_fix


# --------------------------------------------------------------------------
# Corte do terreno (cut & fill) + mapa de materiais
# --------------------------------------------------------------------------
def carve(base: np.ndarray, roads: list[Road], hw_pad: float = 2.2,
          blend_m: float = 11.0) -> tuple[np.ndarray, np.ndarray]:
    """Devolve (alturas finais, índices de material)."""
    from scipy.ndimage import distance_transform_edt, uniform_filter

    mask = np.zeros((C.RES, C.RES), dtype=bool)
    hw_grid = np.zeros((C.RES, C.RES), dtype=np.float32)
    z_grid = np.zeros((C.RES, C.RES), dtype=np.float32)
    kind_grid = np.zeros((C.RES, C.RES), dtype=np.uint8)

    half = C.WORLD / 2.0

    # pontas arredondadas (v12): onde a rua TERMINA sem continuação e o
    # terreno ao lado está em outra cota, o corte simples da via cria um
    # degrau seco na ponta. Aqui cada ponta solta recebe uma "saia" fantasma
    # que continua 14 m além do fim, com largura e cota afinando até o
    # terreno -- a transição de altura fica arredondada, como no real.
    ghost_roads: list[Road] = []
    if roads:
        cell: dict[tuple[int, int], list[int]] = {}
        for k, r in enumerate(roads):
            for x, y in r.pts:
                cell.setdefault((int(x // 6), int(y // 6)), []).append(k)
        for r in roads:
            for end in (0, -1):
                p = r.pts[end]
                cx, cy = int(p[0] // 6), int(p[1] // 6)
                near = False
                for i in (cx - 1, cx, cx + 1):
                    for j in (cy - 1, cy, cy + 1):
                        for k in cell.get((i, j), ()):
                            if k >= len(roads):
                                continue
                            o = roads[k]
                            if o is r:
                                continue
                            if np.hypot(o.pts[:, 0] - p[0], o.pts[:, 1] - p[1]).min() < 5.0:
                                near = True
                                break
                        if near:
                            break
                    if near:
                        break
                if near:
                    continue          # ponta soldada em outra via: não é degrau
                # tangente na ponta (apontando para FORA da via) e cota do
                # terreno adiante, para a saia deslizar até o terreno natural
                a = r.pts[end]
                ii = min(6, len(r.pts) - 1) if end == 0 else max(0, len(r.pts) - 1 - 6)
                b = r.pts[ii]
                tan = np.asarray([a[0] - b[0], a[1] - b[1]], float)
                n = float(np.hypot(*tan)) or 1.0
                tan /= n
                z_tip = float(r.z[end])
                g = []
                zz = [z_tip]
                for s in (3.0, 6.0, 9.0, 12.0, 14.0):
                    q = (a[0] + tan[0] * s, a[1] + tan[1] * s)
                    g.append(q)
                    giy = int(np.clip(round((q[1] + half) / C.SQ), 0, C.RES - 1))
                    gix = int(np.clip(round((q[0] + half) / C.SQ), 0, C.RES - 1))
                    zz.append(float(base[giy, gix]))
                pts_raw = np.vstack([[a], np.asarray(g)])
                zz_raw = np.asarray(zz, dtype=np.float64)
                seg = np.hypot(*np.diff(pts_raw, axis=0).T)
                cum = np.concatenate([[0.0], np.cumsum(seg)])
                s = np.linspace(0.0, cum[-1], 7)
                gr = Road(f"ghost_{r.name}", r.half_width, "ghost", [])
                gr.pts = np.column_stack([np.interp(s, cum, pts_raw[:, 0]),
                                          np.interp(s, cum, pts_raw[:, 1])])
                gr.z = np.interp(s, cum, zz_raw)
                ghost_roads.append(gr)

    for r in list(roads) + ghost_roads:
        ix = np.clip(np.round((r.pts[:, 0] + half) / C.SQ).astype(int), 0, C.RES - 1)
        iy = np.clip(np.round((r.pts[:, 1] + half) / C.SQ).astype(int), 0, C.RES - 1)
        mask[iy, ix] = True
        hw_grid[iy, ix] = r.half_width
        if r.kind == "ghost":          # saia afinando: largura -> 0 no fim
            hw_grid[iy, ix] = r.half_width * np.linspace(0.85, 0.15, len(r.pts))
        z_grid[iy, ix] = r.z
        kind_grid[iy, ix] = 1 if r.kind == "praca" else 0

    dist, idx = distance_transform_edt(~mask, sampling=C.SQ, return_indices=True)

    # campos suaves de cota e largura a partir das vias: as células das vias
    # ficam FIXAS e o resto relaxa por difusão (Laplace). O vizinho mais
    # próximo (v9) degrada na linha de Voronoi entre duas vias em cotas
    # diferentes -- o "degrau de muro" no meio da rua -- e o Delaunay cria
    # facetas nas junções. A difusão é suave por construção.
    z_f = z_grid.copy()
    hw_f = hw_grid.copy()
    z_f[~mask] = z_grid[idx[0], idx[1]][~mask]
    hw_f[~mask] = hw_grid[idx[0], idx[1]][~mask]
    for _ in range(110):
        zs = uniform_filter(z_f, size=5, mode="nearest")
        hs = uniform_filter(hw_f, size=5, mode="nearest")
        z_f[~mask] = zs[~mask]
        hw_f[~mask] = hs[~mask]
    nearest_z = z_f
    nearest_hw = hw_f
    nearest_kind = kind_grid[idx[0], idx[1]]

    shoulder = blend_m
    # terraplenagem adaptativa: onde a via está funda (corte/aterro grande),
    # o talo se espalha em vez de virar parede (a v9 usava faixa fixa de
    # 11 m -- desnível de 10 m virava talude de >100 %, um "muro de terra")
    dz = np.abs(base - nearest_z)
    shoulder_eff = np.maximum(shoulder, 2.5 * dz)
    t = np.clip((dist - nearest_hw) / shoulder_eff, 0.0, 1.0)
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
