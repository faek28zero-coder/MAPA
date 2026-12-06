"""v14: reconstrução do traçado contra a captura do Google Maps — ZERO ruas inventadas.

O costurador (netfix) fecha vãos de vetorização e pode criar ligações que
NÃO existem no Maps (o teste do Fernando: "continuam existindo ruas que não
existem no Google Maps"). Este módulo audita a rede final CONTRA A CAPTURA:

1. Todo ponto da rede a mais de ~3,5 m da máscara de vias da captura fica
   marcado; trechos com mais de 8 m seguidos fora da máscara são
   reconstruídos pelo ESQUELETO da máscara (caminho real dentro das ruas
   do Maps, Dijkstra) — ou, se não houver rua real ligando as pontas,
   REMOVIDOS (a via é dividida; cisco < 25 m solto no fim é descartado).
2. As pontas dos trechos são mantidas EXATAS: cruzamento soldado não se
   desarma (topologia da rede não muda).

Determinístico: só depende da captura (base_maps.jpg). Quem chama:
alvorada/layout.network() -> netfix.rede() -> snap14.aplicar().
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra
from scipy.spatial import cKDTree
from skimage.morphology import skeletonize

from . import refmap12

DATA = Path(__file__).with_name("data")
S = 0.7                 # m por px da captura
OX, OY = 1003.5, 527.0  # canto px (0,0) em metros do mundo
ON_ROAD_PX = 5          # ponto "na rua" se EDT <= 5 px (~3,5 m)
MIN_RUN = 8.0           # trecho fora da máscara menor que isso é tolerado
BBOX_MARGIN_M = 60.0    # área de busca do caminho real ao redor do trecho
MAX_DETOUR = 3.0        # caminho real até 3x o trecho reto (esquina arredondada)
ALIGN_COS = 0.55        # re-rota só se o caminho CONTINUA a via (cos > 0.55
                        # com a direção de chegada; senão o trecho terminava
                        # numa junção e a continuação era inventada)
CORRIDOR_P80 = 18.0     # 80 % dos pontos do caminho a <= 18 m da corda
                        # (esquina real desvia pouco; atalho por OUTRA rua
                        # desvia dezenas de metros)
STUB_DROP = 25.0        # pedaço órfão menor que isso, com ponta livre, cai

_MASK_CACHE: dict[str, tuple] = {}


def _mask() -> tuple:
    """(máscara para amostragem on-road, esqueleto para caminhos reais).

    Amostragem: road_mask() original (pega rua azul-cinza + rótulos + casings
    — cobre TODAS as ruas, inclusive as brancas MG-05/Cardoso).
    Caminhos: road_mask_strict() — SEM as bordas de prédio (formavam rede
    falsa ao longo dos lotes e o esqueleto "achava rua" na quadra). Avenidas
    largas de asfalto branco (MG-05) não entram no esqueleto — para elas a
    AMOSTRAGEM usa raio maior (ver _runs_offmask), o corredor inteiro conta
    como rua e nenhum corte acontece dentro da avenida.
    """
    if "m" in _MASK_CACHE:
        return _MASK_CACHE["m"]
    bm = np.asarray(Image.open(DATA / "base_maps.jpg").convert("RGB"))
    m = refmap12.road_mask(bm)
    edt = ndi.distance_transform_edt(~m)
    ms = refmap12.road_mask_strict(bm)
    skel = skeletonize(ms)
    pts = np.column_stack(np.nonzero(skel)).astype(np.float64)   # (row, col)
    cache = (m, edt, skel, pts, cKDTree(pts))
    _MASK_CACHE["m"] = cache
    return cache


def _to_px(x: float, y: float) -> tuple[float, float]:
    return (OY - y / S, OX + x / S)          # (row, col)


def _to_world(row: float, col: float) -> tuple[float, float]:
    return ((col - OX) * S, (OY - row) * S)


def _on_road(xs: np.ndarray, ys: np.ndarray, radius_px: int = ON_ROAD_PX) -> np.ndarray:
    _, edt, *_ = _mask()
    h, w = edt.shape
    rows = np.round(OY - ys / S).astype(int)
    cols = np.round(OX + xs / S).astype(int)
    ok = (rows >= 0) & (rows < h) & (cols >= 0) & (cols < w)
    out = np.zeros(len(xs), bool)
    out[ok] = edt[rows[ok], cols[ok]] <= radius_px
    return out


def _on_px(v: dict) -> int:
    """Raio de 'está na rua' para a via: avenidas largas (MG-05, Cardoso,
    asfalto branco com casings distantes) contam o corredor inteiro."""
    hw = float(v.get("hw", 3.25) or 3.25)
    if hw >= 4.5:
        return int(hw / S) + 14          # ~10 px extras: cobre o corredor
    return ON_ROAD_PX


def _area(p0, p1, p2) -> float:
    return 0.5 * abs(p0[0] * (p1[1] - p2[1]) + p1[0] * (p2[1] - p0[1])
                     + p2[0] * (p0[1] - p1[1]))


def _cov_via(v: dict, radius_px: int = 2) -> float:
    """Fração da via sobre a máscara (raio estreito — decide quem corta
    quadra num ciclo falso)."""
    pts = np.asarray(v["pts"], float)
    seg = np.hypot(*np.diff(pts, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    ss = np.arange(0.0, cum[-1], 1.0)
    if not len(ss):
        return 0.0
    xs = np.interp(ss, cum, pts[:, 0])
    ys = np.interp(ss, cum, pts[:, 1])
    return float(_on_road(xs, ys, radius_px).mean())


def _fechar_duplicados(vias: list[dict], verbose: bool = True) -> list[dict]:
    """Vias do MESMO NOME cujo traçado se sobrepõe são cópias do mesmo
    corredor (o vetorizador traçou a rua 2x, com ~5 m de diferença — fora da
    tolerância do dedup do netfix). Sai a menor; uma rua paralela real não
    se sobrepõe (p90 da distância fica alto) e não é afetada."""
    from itertools import combinations

    by_name: dict[str | None, list[int]] = {}
    for k, v in enumerate(vias):
        by_name.setdefault(v.get("name"), []).append(k)
    kill: set[int] = set()
    for name, ks in by_name.items():
        if not name or len(ks) < 2:
            continue
        for i, j in combinations(ks, 2):
            if i in kill or j in kill:
                continue
            A = np.asarray(vias[i]["pts"], float)
            B = np.asarray(vias[j]["pts"], float)
            LA, LB = _length(A), _length(B)
            if LA < 15 or LB < 15:
                continue
            short, lng = (A, B) if LA <= LB else (B, A)
            if _length(lng) / max(_length(short), 1.0) > 4.0:
                continue          # tamanhos muito distintos: não é cópia
            tree = cKDTree(lng)
            d, _ = tree.query(short)
            if float(np.percentile(d, 90)) < 6.0:
                k_out = i if LA <= LB else j
                kill.add(k_out)
                if verbose:
                    print(f"    v14: corredor duplicado {name!r}: "
                          f"removida via de {min(LA, LB):.0f} m "
                          f"(cópia da de {max(LA, LB):.0f} m)")
    if not kill:
        return vias
    return [v for k, v in enumerate(vias) if k not in kill]


def _fechar_triangulos(vias: list[dict], verbose: bool = True) -> list[dict]:
    """Remove a aresta FALSA de ciclos de 3 vias (quarteirão triangular).

    O Maps não tem quarteirão triangular no bairro. Dois padrões aparecem
    quando o vetorizador traça o mesmo corredor 2x ou o costurador fecha um
    vão com corda:
    * ciclo QUASE-COLINEAR (área < 300 m²): é o MESMO corredor duplicado —
      sai a aresta com menos vértices (a corda reta do fechador de vãos);
    * ciclo de área real: o interior é QUADRA — sai a aresta com MENOR
      cobertura da máscara (a que corta quadra).
    Só remove quando as TRÊS arestas têm o mesmo nome (mesmo corredor real
    compartilhado); ciclos de ruas DIFERENTES podem existir no real.
    """
    from itertools import combinations

    tips = np.asarray([np.asarray(v["pts"], float)[0] for v in vias]
                      + [np.asarray(v["pts"], float)[-1] for v in vias])
    tree = cKDTree(tips)
    parent = list(range(len(tips)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in tree.query_pairs(3.0, output_type="ndarray"):
        ra, rb = find(int(a)), find(int(b))
        if ra != rb:
            parent[rb] = ra
    edges: dict[tuple[int, int], list[int]] = {}
    for k, v in enumerate(vias):
        p = np.asarray(v["pts"], float)
        a, b = find(2 * k), find(2 * k + 1)
        edges.setdefault((min(a, b), max(a, b)), []).append(k)
    tri_vias: set[int] = set()
    nodes_deg: dict[int, int] = {}
    for (a, b) in edges:
        nodes_deg[a] = nodes_deg.get(a, 0) + 1
        nodes_deg[b] = nodes_deg.get(b, 0) + 1
    for a, b, c in combinations([n for n, d in nodes_deg.items() if d >= 2], 3):
        e1 = edges.get((min(a, b), max(a, b)))
        e2 = edges.get((min(b, c), max(b, c)))
        e3 = edges.get((min(a, c), max(a, c)))
        if not (e1 and e2 and e3):
            continue
        ks = e1 + e2 + e3
        if len({vias[k].get("name") for k in ks}) != 1:
            continue
        P = {a: tips[a], b: tips[b], c: tips[c]}
        area = _area(P[a], P[b], P[c])
        if area < 300.0:
            # mesmo corredor duplicado: sai a aresta com menos vértices
            k_out = min(ks, key=lambda k: len(np.asarray(vias[k]["pts"])))
        else:
            # interior é quadra: sai a aresta que menos anda em rua real
            k_out = min(ks, key=lambda k: _cov_via(vias[k]))
        tri_vias.add(k_out)
        if verbose:
            print(f"    v14: triângulo {area:.0f} m² em "
                  f"({P[a][0]:.0f},{P[a][1]:.0f})/({P[b][0]:.0f},{P[b][1]:.0f})/"
                  f"({P[c][0]:.0f},{P[c][1]:.0f}) -> removida "
                  f"{vias[k_out].get('name') or '?'} "
                  f"{_length(np.asarray(vias[k_out]['pts'], float)):.0f} m "
                  f"(cov {_cov_via(vias[k_out])*100:.0f}%)")
    if not tri_vias:
        return vias
    return [v for k, v in enumerate(vias) if k not in tri_vias]


def _skel_path(p0, p1) -> np.ndarray | None:
    """Caminho REAL pelo esqueleto das vias entre dois pontos do mundo."""
    _, _, _, sk_pts, tree = _mask()
    r0, c0 = _to_px(*p0)
    r1, c1 = _to_px(*p1)
    d0, i0 = tree.query([r0, c0])
    d1, i1 = tree.query([r1, c1])
    # área de busca: bbox dos dois pontos + margem, em px do esqueleto
    lo_r = int(min(sk_pts[i0][0], sk_pts[i1][0]) - BBOX_MARGIN_M / S)
    hi_r = int(max(sk_pts[i0][0], sk_pts[i1][0]) + BBOX_MARGIN_M / S)
    lo_c = int(min(sk_pts[i0][1], sk_pts[i1][1]) - BBOX_MARGIN_M / S)
    hi_c = int(max(sk_pts[i0][1], sk_pts[i1][1]) + BBOX_MARGIN_M / S)
    sel = ((sk_pts[:, 0] >= lo_r) & (sk_pts[:, 0] <= hi_r)
           & (sk_pts[:, 1] >= lo_c) & (sk_pts[:, 1] <= hi_c))
    idx = np.nonzero(sel)[0]
    if len(idx) < 2:
        return None
    P = sk_pts[idx].astype(np.int64)
    # remapeia i0/i1 para o subconjunto
    sub0 = int(np.argmin(np.hypot(P[:, 0] - sk_pts[i0][0], P[:, 1] - sk_pts[i0][1])))
    sub1 = int(np.argmin(np.hypot(P[:, 0] - sk_pts[i1][0], P[:, 1] - sk_pts[i1][1])))
    # grid local -> índice compacto (P é único por pixel)
    h = hi_r - lo_r + 1
    w = hi_c - lo_c + 1
    gid = (P[:, 0] - lo_r) * w + (P[:, 1] - lo_c)
    pos: dict[int, int] = {int(k): j for j, k in enumerate(gid)}
    n = len(P)
    A, B, W = [], [], []
    for k in range(n):
        r_k, c_k = int(P[k][0]), int(P[k][1])
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                if dr == 0 and dc == 0:
                    continue
                j = pos.get((r_k + dr - lo_r) * w + (c_k + dc - lo_c))
                if j is None:
                    continue
                A.append(k); B.append(j)
                W.append(float(np.hypot(dr, dc)))
    if not A:
        return None
    g = csr_matrix((np.asarray(W), (np.asarray(A), np.asarray(B))), shape=(n, n))
    d, pred = dijkstra(g, directed=False, indices=sub1, return_predecessors=True)
    if not np.isfinite(d[sub0]):
        return None
    # reconstrói o caminho sub0 -> sub1
    path = [sub0]
    cur = sub0
    for _ in range(20000):
        cur = pred[cur]
        if cur < 0:
            return None
        if cur == sub1:
            break
        path.append(int(cur))
    if len(path) < 2:
        return None
    pts_px = P[np.asarray(path)].astype(float)
    world = np.asarray([_to_world(r, c) for r, c in pts_px])
    return world


def _runs_offmask(pts: np.ndarray, step: float = 1.0,
                  radius_px: int = ON_ROAD_PX):
    """Amostra a polilinha a cada `step` m e devolve [(ia, ib, xs, ys)]
    dos trechos com mais de MIN_RUN m FORA da máscara (índices de amostra).
    Avenidas largas (asfalto branco, casings distantes) usam raio maior."""
    seg = np.hypot(*np.diff(pts, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    if cum[-1] < step:
        return []
    ss = np.arange(0.0, cum[-1], step)
    if ss[-1] < cum[-1] - 1e-6:
        ss = np.append(ss, cum[-1])
    xs = np.interp(ss, cum, pts[:, 0])
    ys = np.interp(ss, cum, pts[:, 1])
    ok = _on_road(xs, ys, radius_px)
    out = []
    start = None
    for i, b in enumerate(list(ok) + [True]):
        if not b and start is None:
            start = i
        if b and start is not None:
            j = min(i, len(xs) - 1)          # índice da última amostra do run
            end_s = ss[-1] if i >= len(ss) else ss[i]
            if end_s - ss[start] >= MIN_RUN:
                out.append((start, j, xs[start:j + 1], ys[start:j + 1]))
            start = None
    return out


def _simplify(pts: np.ndarray, tol: float = 0.5) -> np.ndarray:
    if len(pts) <= 2:
        return pts
    keep = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b, c = keep[-1], pts[i], pts[i + 1]
        ac = c - a
        n = np.hypot(*ac)
        if n < 1e-9:
            continue
        if abs((b[0] - a[0]) * ac[1] - (b[1] - a[1]) * ac[0]) / n > tol:
            keep.append(b)
    keep.append(pts[-1])
    return np.asarray(keep, dtype=np.float64)


def _resample(pts: np.ndarray, step: float = 2.0) -> np.ndarray:
    seg = np.hypot(*np.diff(pts, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    if cum[-1] < step:
        return pts
    s = np.arange(0.0, cum[-1], step)
    if s[-1] < cum[-1] - 0.01:
        s = np.append(s, cum[-1])
    return np.column_stack([np.interp(s, cum, pts[:, 0]),
                            np.interp(s, cum, pts[:, 1])])


def _length(pts) -> float:
    pts = np.asarray(pts, float)
    if len(pts) < 2:
        return 0.0
    return float(np.sum(np.hypot(*np.diff(pts, axis=0).T)))


REMOVIDOS: list[dict] = []
REROTEADOS: list[dict] = []


def _arc_at(pts: np.ndarray, p: np.ndarray) -> float:
    """Distância ao longo da polilinha até o ponto mais próximo de p."""
    d = np.hypot(*(pts - p).T)
    i = int(np.argmin(d))
    seg = np.hypot(*np.diff(pts[:i + 1], axis=0).T)
    return float(seg.sum()) if i > 0 else 0.0

def _at_arc(pts: np.ndarray, s: float) -> np.ndarray:
    seg = np.hypot(*np.diff(pts, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    s = float(np.clip(s, 0.0, cum[-1]))
    return np.array([np.interp(s, cum, pts[:, 0]), np.interp(s, cum, pts[:, 1])])

def _span(pts: np.ndarray, s0: float, s1: float) -> np.ndarray:
    """Amostras da polilinha entre os comprimentos s0..s1 (inclusive pontas)."""
    seg = np.hypot(*np.diff(pts, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    s0 = float(np.clip(s0, 0.0, cum[-1]))
    s1 = float(np.clip(s1, 0.0, cum[-1]))
    if s1 - s0 < 0.3:
        return np.asarray([_at_arc(pts, s0)])
    ss = np.arange(s0, s1, 2.0)
    if ss[-1] < s1 - 0.01:
        ss = np.append(ss, s1)
    return np.column_stack([np.interp(ss, cum, pts[:, 0]),
                            np.interp(ss, cum, pts[:, 1])])

def aplicar(vias: list[dict], verbose: bool = True) -> list[dict]:
    """Audita e corrige a rede contra a captura (ver docstring do módulo).

    v14b: as vias SEM correção passam INTACTAS (re-simplificar a rede do
    netfix amassava as curvas e a via "fugia" da rua real — regressão).
    Nos trechos corrigidos, o caminho do esqueleto é suavizado leve e os
    spans ENTRE correções são preservados.
    """
    out: list[dict] = []
    for v in vias:
        pts = np.asarray(v["pts"], float)
        if len(pts) < 2:
            continue
        runs = _runs_offmask(pts, radius_px=_on_px(v))
        if not runs:
            out.append(v)          # intocada — nada a fazer
            continue
        seg = np.hypot(*np.diff(pts, axis=0).T)
        cum = np.concatenate([[0.0], np.cumsum(seg)])
        total = float(cum[-1])
        segs: list[list[np.ndarray]] = []
        cur: list[np.ndarray] = []
        s_prev = 0.0
        for ia, ib, xs, ys in runs:
            p_a = np.array([xs[0], ys[0]])
            p_b = np.array([xs[-1], ys[-1]])
            s_a = _arc_at(pts, p_a)
            s_b = _arc_at(pts, p_b)
            # span DE RUA entre a última correção e este trecho ruim
            span = _span(pts, s_prev, s_a)
            if len(span):
                if cur:
                    a_ = cur[-1]; b_ = span[0]
                    if float(np.hypot(*(b_ - a_))) > 1.5:
                        cur.append(b_)
                else:
                    cur.extend(list(span))
            straight = float(np.hypot(*(p_b - p_a)))
            s_a2 = _arc_at(pts, p_a)
            look = cum < s_a2 - 0.3
            idxs = np.nonzero(look)[0]
            if len(idxs) >= 2:
                vin = pts[idxs[max(0, len(idxs) - 9)]] - pts[idxs[0]]
            else:
                vin = np.array([1.0, 0.0])
            vin = vin / max(float(np.hypot(*vin)), 1e-9)
            path = _skel_path(p_a, p_b)
            aligned = corridor = False
            if path is not None and len(path) >= 3:
                vout = path[2] - path[0]
                vout = vout / max(float(np.hypot(*vout)), 1e-9)
                aligned = float(np.dot(vin, vout)) > ALIGN_COS
                if aligned:
                    ab = p_b - p_a
                    L_ab = max(float(np.hypot(*ab)), 1e-9)
                    u = ab / L_ab
                    dd = np.abs((path - p_a) @ np.array([-u[1], u[0]]))
                    corridor = float(np.percentile(dd, 80)) <= max(
                        CORRIDOR_P80, 0.5 * straight)
            if path is not None and len(path) >= 2 and aligned and corridor \
                    and _length(path) <= MAX_DETOUR * max(straight, 1.0):
                piece = np.vstack([p_a, path, p_b])
                d0 = np.hypot(*(piece - p_a).T)
                d1 = np.hypot(*(piece - p_b).T)
                piece = piece[(d0 > 0.8) & (d1 > 0.8)]
                # suaviza o caminho pixelado do esqueleto (leve)
                for _ in range(3):
                    piece[1:-1] = (0.25 * piece[:-2] + 0.5 * piece[1:-1]
                                   + 0.25 * piece[2:])
                if cur:
                    a_ = cur[-1]
                    d_first = float(np.hypot(*(piece[0] - a_)))
                    if d_first > 1.5:
                        cur.append(piece[0])
                    cur.extend(list(piece[1:]))
                else:
                    cur.extend(list(piece))
                REROTEADOS.append({
                    "via": v.get("name") or "?",
                    "de": [round(float(p_a[0]), 1), round(float(p_a[1]), 1)],
                    "para": [round(float(p_b[0]), 1), round(float(p_b[1]), 1)],
                    "fora_m": round(straight, 1),
                    "caminho_m": round(_length(piece), 1),
                })
            else:
                # NÃO existe rua real: CORTA a via aqui (nada conecta os dois
                # lados — ligar de volta recriaria a rua inventada como reta)
                if len(cur) >= 2:
                    segs.append(cur)
                cur = []
                REMOVIDOS.append({
                    "via": v.get("name") or "?",
                    "trecho": [round(float(p_a[0]), 1), round(float(p_a[1]), 1),
                               round(float(p_b[0]), 1), round(float(p_b[1]), 1)],
                    "comprimento_m": round(straight, 1),
                })
            s_prev = s_b
        tail = _span(pts, s_prev, total)
        if len(tail):
            if cur and float(np.hypot(*(tail[0] - cur[-1]))) > 1.5:
                cur.append(tail[0])
            cur.extend(list(tail[1:] if len(tail) > 1 else []))
        if len(cur) >= 2:
            segs.append(cur)
        for s in segs:
            arr = np.asarray(s, float)
            if _length(arr) < 1.0:
                continue
            out.append({**v, "pts": arr})
    # descarta cisco: pedaço curto com as duas pontas livres (não encosta em
    # nenhuma outra via) — resto de remoção que não é rua útil
    tips = np.asarray([np.asarray(v["pts"], float)[0] for v in out]
                      + [np.asarray(v["pts"], float)[-1] for v in out])
    tip_names = [v.get("name") or "?" for v in out for _ in (0, 1)]
    tree = cKDTree(tips)
    keep = []
    for v in out:
        p = np.asarray(v["pts"], float)
        L = _length(p)
        free0 = float(tree.query(p[0])[0])
        free1 = float(tree.query(p[-1])[0])
        # as próprias pontas estão a 0 de si mesmas: consulta exclui via própria
        # por isso exige que a distância venha de OUTRA via — aproximação:
        # ponta livre se a segunda menor distância global > 3 m
        n0 = len(tree.query_ball_point(p[0], 3.0))
        n1 = len(tree.query_ball_point(p[-1], 3.0))
        if L < STUB_DROP and n0 <= 1 and n1 <= 1:
            REMOVIDOS.append({"via": v.get("name") or "?",
                              "trecho": "cisco <25 m solto",
                              "comprimento_m": round(L, 1)})
            continue
        keep.append(v)
    if verbose:
        if REROTEADOS:
            print(f"    v14: {len(REROTEADOS)} trechos re-alignados pela rua real do Maps:")
            for r in REROTEADOS:
                print(f"      {r['via']}: ({r['de'][0]:.0f},{r['de'][1]:.0f})->"
                      f"({r['para'][0]:.0f},{r['para'][1]:.0f}) "
                      f"{r['caminho_m']:.0f} m pela rua (fora {r['fora_m']:.0f} m)")
        if REMOVIDOS:
            print(f"    v14: {len(REMOVIDOS)} trechos REMOVIDOS (não existem no Maps):")
            for r in REMOVIDOS:
                if r["trecho"] == "cisco <25 m solto":
                    print(f"      {r['via']}: cisco {r['comprimento_m']:.0f} m")
                else:
                    print(f"      {r['via']}: ({r['trecho'][0]:.0f},{r['trecho'][1]:.0f})->"
                          f"({r['trecho'][2]:.0f},{r['trecho'][3]:.0f}) "
                          f"{r['comprimento_m']:.0f} m")
    return _fechar_triangulos(_fechar_duplicados(keep, verbose=verbose),
                              verbose=verbose)
