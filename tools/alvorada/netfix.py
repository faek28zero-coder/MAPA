"""Reparo da malha viaria: costura os trechos vetorizados numa rede conexa.

O tracado vem de uma captura do Maps vetorizada: ~900 fragmentos curtos, com
vaos de 2 a 15 m onde a rua encosta na vizinha.  Esta etapa transforma isso num
grafo planar de verdade: funde nos coincidentes, corta as vias nas
interseccoes, fecha os vaos (T-juncao), descarta cisco e junta os fragmentos
numa cadeia por rua -- que e o que o BeamNG precisa para desenhar a via, montar
o grafo de AI e rotear no GPS.

Uso:
    from .netfix import rede
    vias = rede()          # [{'pts': (N,2), 'name': ..., 'kind': ..., 'hw': ...}]
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy.spatial import cKDTree

from . import trace

TOL = 2.2          # raio de fusao de nos coincidentes (m)
SNAP_T = 4.0       # ate aqui a ponta solta "gruda" na outra via (m)
GAP_MAX = 45.0     # ate aqui o vao vira ligacao nova (m)
MIN_DEAD = 6.0     # aresta sem saida menor que isso e cisco (m)
MIN_COMP = 60.0    # componentes menores que isso saem do mapa (m)
CELL = 24.0        # celula da grade de pares candidatos (m)
KEY = 50           # chave de no: 1/50 m = 2 cm

# v14: auditoria -- registra TODA geometria que o costurador INVENTA
# (ligacoes novas, snaps, trims), para conferencia contra a captura do Maps.
AUDIT: list[dict] = []


# --------------------------------------------------------------------------
# utilidades geometricas
# --------------------------------------------------------------------------
def _length(pts: np.ndarray) -> float:
    return float(np.sum(np.hypot(*np.diff(pts, axis=0).T))) if len(pts) > 1 else 0.0


def _simplify(pts: np.ndarray, tol: float = 0.3) -> np.ndarray:
    """Remove vertices quase-colineares (mantem as pontas)."""
    if len(pts) <= 2:
        return pts
    keep = [pts[0]]
    for i in range(1, len(pts) - 1):
        a, b, c = keep[-1], pts[i], pts[i + 1]
        ac = c - a
        n = np.hypot(*ac)
        if n < 1e-9:
            continue
        d = abs((b[0] - a[0]) * ac[1] - (b[1] - a[1]) * ac[0]) / n
        if d > tol:
            keep.append(b)
    keep.append(pts[-1])
    return np.asarray(keep, dtype=np.float64)


def _seg_intersections(p1, p2, q1, q2):
    r = p2 - p1
    s = q2 - q1
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-12:
        return None
    d = q1 - p1
    t = (d[0] * s[1] - d[1] * s[0]) / den
    u = (d[0] * r[1] - d[1] * r[0]) / den
    if 1e-6 < t < 1 - 1e-6 and 1e-6 < u < 1 - 1e-6:
        return float(t), float(u)
    return None


def _closest_on_polyline(p: np.ndarray, pts: np.ndarray):
    """(dist, ponto, indice do segmento, t) do ponto mais proximo."""
    a = pts[:-1]
    b = pts[1:]
    ab = b - a
    ap = p - a
    den = (ab * ab).sum(1)
    den[den < 1e-12] = 1e-12
    t = np.clip((ap * ab).sum(1) / den, 0.0, 1.0)
    proj = a + ab * t[:, None]
    d = np.hypot(*(proj - p).T)
    i = int(np.argmin(d))
    return float(d[i]), proj[i], i, float(t[i])


def _insert(pts: np.ndarray, p: np.ndarray) -> tuple[np.ndarray, int]:
    """Insere `p` (projetado) na polilinha; devolve (pts, indice de p)."""
    d, proj, i, _ = _closest_on_polyline(p, pts)
    for j in (i, i + 1):
        if np.hypot(*(pts[j] - proj)) < 0.15:
            return pts, j
    return np.insert(pts, i + 1, proj, axis=0), i + 1


@dataclass
class Frag:
    a: int
    b: int
    pts: np.ndarray
    name: str | None = None
    kind: str = "rua"
    hw: float = 3.25
    len: float = 0.0

    def __post_init__(self):
        self.pts = np.asarray(self.pts, dtype=np.float64)
        self.len = _length(self.pts)


# --------------------------------------------------------------------------
# 1. leitura e divisao nas interseccoes
# --------------------------------------------------------------------------
def _load() -> list[dict]:
    data = trace.load()
    out = []
    for item in data["roads"]:
        pts = np.asarray(item["pts"], dtype=np.float64)
        if len(pts) < 2:
            continue
        out.append({
            "pts": _simplify(pts),
            "name": item.get("name") or None,
            "kind": item.get("kind", "rua"),
            "hw": float(item.get("half_width", 3.25)),
        })
    return out


def _split_at_intersections(items: list[dict]) -> list[dict]:
    cuts: list[list[float]] = [[] for _ in items]
    cell: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for i, it in enumerate(items):
        pts = it["pts"]
        for j in range(len(pts) - 1):
            a, b = pts[j], pts[j + 1]
            x0, x1 = sorted((a[0], b[0]))
            y0, y1 = sorted((a[1], b[1]))
            for cx in range(int(np.floor(x0 / CELL)), int(np.floor(x1 / CELL)) + 1):
                for cy in range(int(np.floor(y0 / CELL)), int(np.floor(y1 / CELL)) + 1):
                    cell.setdefault((cx, cy), []).append((i, j))

    seen: set[tuple[int, int, int, int]] = set()
    for bucket in cell.values():
        for m in range(len(bucket)):
            i, j = bucket[m]
            for k in range(m + 1, len(bucket)):
                l, o = bucket[k]
                if i == l:
                    continue
                key = (i, j, l, o)
                if key in seen:
                    continue
                seen.add(key)
                pi, pj = items[i]["pts"], items[l]["pts"]
                hit = _seg_intersections(pi[j], pi[j + 1], pj[o], pj[o + 1])
                if hit is None:
                    continue
                t, u = hit
                cuts[i].append((j + t) / (len(pi) - 1))
                cuts[l].append((o + u) / (len(pj) - 1))

    out: list[dict] = []
    for i, it in enumerate(items):
        pts = it["pts"]
        c = sorted(set(cuts[i]))
        if not c:
            out.append(it)
            continue
        cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
        total = cum[-1]
        if total <= 0:
            out.append(it)
            continue
        ts = sorted({0.0, 1.0, *[min(max(v, 0.0), 1.0) for v in c]})
        for a, b in zip(ts[:-1], ts[1:]):
            pa, pb = a * total, b * total
            if pb - pa < 0.6:
                continue
            piece = [np.array([np.interp(pa, cum, pts[:, 0]), np.interp(pa, cum, pts[:, 1])])]
            piece += list(pts[(cum > pa + 1e-9) & (cum < pb - 1e-9)])
            piece.append(np.array([np.interp(pb, cum, pts[:, 0]),
                                   np.interp(pb, cum, pts[:, 1])]))
            out.append({**it, "pts": np.asarray(piece)})
    return out


# --------------------------------------------------------------------------
# 2. grafo
# --------------------------------------------------------------------------
class Graph:
    def __init__(self) -> None:
        self.nodes: list[np.ndarray] = []
        self.frags: list[Frag] = []

    def node(self, p: np.ndarray) -> int:
        self.nodes.append(np.asarray(p, dtype=np.float64))
        return len(self.nodes) - 1

    def reindex(self) -> None:
        """Reatribui os ids de no pela coordenada (2 cm): pontas iguais = no igual."""
        keys: dict[tuple[int, int], int] = {}
        self.nodes = []
        for f in self.frags:
            for side in (0, -1):
                p = f.pts[side]
                k = (int(round(p[0] * KEY)), int(round(p[1] * KEY)))
                if k not in keys:
                    keys[k] = self.node(p)
                if side == 0:
                    f.a = keys[k]
                else:
                    f.b = keys[k]
                f.len = _length(f.pts)

    def adjacency(self) -> dict[int, list[int]]:
        adj: dict[int, list[int]] = {}
        for k, f in enumerate(self.frags):
            adj.setdefault(f.a, []).append(k)
            adj.setdefault(f.b, []).append(k)
        return adj


def _build_graph(items: list[dict]) -> Graph:
    g = Graph()
    keys: dict[tuple[int, int], int] = {}

    def node_of(p: np.ndarray) -> int:
        k = (int(round(p[0] * KEY)), int(round(p[1] * KEY)))
        if k not in keys:
            keys[k] = g.node(p)
        return keys[k]

    for it in items:
        pts = it["pts"]
        a = node_of(pts[0])
        b = node_of(pts[-1])
        if a == b and len(pts) < 4:
            continue
        g.frags.append(Frag(a, b, pts, it["name"], it["kind"], it["hw"]))
    return g


def _merge_close_nodes(g: Graph) -> None:
    """Funde nos a menos de TOL um do outro (vaos de vetorizacao)."""
    P = np.array([g.nodes[i] for i in range(len(g.nodes))])
    pairs = cKDTree(P).query_pairs(TOL, output_type="ndarray")
    if not len(pairs):
        return
    parent = list(range(len(P)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for a, b in pairs:
        ra, rb = find(int(a)), find(int(b))
        if ra != rb:
            parent[rb] = ra
    groups: dict[int, list[int]] = {}
    for i in range(len(P)):
        groups.setdefault(find(i), []).append(i)
    for members in groups.values():
        if len(members) > 1:
            cen = P[members].mean(axis=0)
            for m in members:
                P[m] = cen
    for i in range(len(P)):
        g.nodes[i] = P[find(i)]
    for f in g.frags:
        f.pts = f.pts.copy()
        f.pts[0] = g.nodes[find(f.a)]
        f.pts[-1] = g.nodes[find(f.b)]
    g.reindex()


def _split_frag(g: Graph, k: int, p: np.ndarray) -> None:
    """Divide a aresta k no ponto p (que passa a ser um no)."""
    f = g.frags[k]
    pts, idx = _insert(f.pts, p)
    if idx <= 0 or idx >= len(pts) - 1:
        return
    left, right = pts[:idx + 1], pts[idx:]
    g.frags[k] = Frag(f.a, -1, left, f.name, f.kind, f.hw)
    g.frags.append(Frag(-1, f.b, right, f.name, f.kind, f.hw))


def _seg_grid(g: Graph) -> dict[tuple[int, int], list[tuple[int, int]]]:
    """Grade: celula -> [(aresta, segmento)] para achar vizinhos rapido."""
    grid: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for k, f in enumerate(g.frags):
        pts = f.pts
        for j in range(len(pts) - 1):
            a, b = pts[j], pts[j + 1]
            x0, x1 = sorted((a[0], b[0]))
            y0, y1 = sorted((a[1], b[1]))
            for cx in range(int(np.floor(x0 / CELL)), int(np.floor(x1 / CELL)) + 1):
                for cy in range(int(np.floor(y0 / CELL)), int(np.floor(y1 / CELL)) + 1):
                    grid.setdefault((cx, cy), []).append((k, j))
    return grid


def _dist_to_seg(p: np.ndarray, a: np.ndarray, b: np.ndarray):
    ab = b - a
    den = float(ab @ ab)
    t = 0.0 if den < 1e-12 else float(np.clip((p - a) @ ab / den, 0.0, 1.0))
    q = a + ab * t
    return float(np.hypot(*(q - p))), q, t


def _close_gaps(g: Graph, max_gap: float = GAP_MAX, strict: bool = True) -> None:
    """Cada ponta solta procura a via mais proxima e se liga a ela."""
    adj = g.adjacency()
    tips: list[tuple[int, int]] = []
    for k, f in enumerate(g.frags):
        if len(adj.get(f.a, [])) == 1:
            tips.append((k, 0))
        if len(adj.get(f.b, [])) == 1:
            tips.append((k, 1))
    if not tips:
        return

    grid = _seg_grid(g)
    reach = int(np.ceil(max_gap / CELL))
    moves: list[tuple[int, int, np.ndarray]] = []
    links: list[tuple[np.ndarray, np.ndarray, Frag]] = []
    splits: list[tuple[int, np.ndarray]] = []
    trims: list[tuple[int, int, np.ndarray]] = []

    for k, end in tips:
        f = g.frags[k]
        tip = f.pts[0] if end == 0 else f.pts[-1]
        cx, cy = int(np.floor(tip[0] / CELL)), int(np.floor(tip[1] / CELL))
        best = None
        seen: set[int] = set()
        for gx in range(cx - reach, cx + reach + 1):
            for gy in range(cy - reach, cy + reach + 1):
                for k2, j in grid.get((gx, gy), []):
                    if k2 == k or k2 in seen:
                        continue
                    d, q, t = _dist_to_seg(tip, g.frags[k2].pts[j], g.frags[k2].pts[j + 1])
                    if d < 0.25:
                        seen.add(k2)
                        continue
                    if best is None or d < best[0]:
                        best = (d, q, k2)
                        seen.add(k2)
        if best is None or best[0] > max_gap:
            continue
        d, q, k2 = best
        # nao ligar quando a ponta ja "mira" na outra via (mesma direcao)
        if strict and d < 4.0:
            u = q - tip
            nu = float(np.hypot(*u))
            v = f.pts[1] - tip if end == 0 else f.pts[-2] - tip
            nv = float(np.hypot(*v))
            if nu > 1e-9 and nv > 1e-9 and abs(float(np.dot(u / nu, v / nv))) > 0.94:
                continue
        u = q - tip
        nu = float(np.hypot(*u))
        v = f.pts[1] - tip if end == 0 else f.pts[-2] - tip
        nv = float(np.hypot(*v))
        dot = float(np.dot(u / nu, v / nv)) if nu > 1e-9 and nv > 1e-9 else 0.0
        if strict and d > SNAP_T:
            if dot < -0.5:
                # a ponta passa da outra via (a mascara do rotulo estica o
                # esqueleto): corta o excesso e fecha em cima do cruzamento
                trims.append((k, end, q))
                splits.append((k2, q))
                AUDIT.append({"op": "trim", "tip": [float(tip[0]), float(tip[1])],
                              "q": [float(q[0]), float(q[1])], "d": float(d),
                              "strict": strict})
                continue
            # vao longo: liga se a ponta aponta para a outra via, ou se o vao
            # e curto o bastante para ser a travessa que faltou na vetorizacao
            if dot < 0.45 and not (d <= 30.0 and dot > -0.2):
                continue
        if d <= SNAP_T:
            moves.append((k, end, q))
            AUDIT.append({"op": "move", "tip": [float(tip[0]), float(tip[1])],
                          "q": [float(q[0]), float(q[1])], "d": float(d),
                          "strict": strict})
        else:
            links.append((tip, q, Frag(-1, -1, np.array([tip, q]), f.name, f.kind,
                                       max(2.5, f.hw * 0.9))))
            AUDIT.append({"op": "link", "tip": [float(tip[0]), float(tip[1])],
                          "q": [float(q[0]), float(q[1])], "d": float(d),
                          "strict": strict})
        splits.append((k2, q))

    for k2, p in splits:
        pts, idx = _insert(g.frags[k2].pts, p)
        if 0 < idx < len(pts) - 1:
            g.frags[k2].pts = pts
            _split_frag(g, k2, pts[idx])
    for k, end, p in moves:
        f = g.frags[k]
        f.pts = f.pts.copy()
        f.pts[0 if end == 0 else -1] = p
    for k, end, p in trims:
        f = g.frags[k]
        pts = f.pts.copy()
        if end == 0:
            i = int(np.argmin(np.hypot(*(pts - p).T)))
            pts = np.vstack([p, pts[i + 1:]]) if i + 1 < len(pts) else np.vstack([p, pts[-1]])
        else:
            i = int(np.argmin(np.hypot(*(pts - p).T)))
            pts = np.vstack([pts[:i], p]) if i >= 1 else np.vstack([pts[0], p])
        if len(pts) >= 2 and _length(pts) > 1.0:
            f.pts = pts
            f.len = _length(pts)
    for _tip, _q, frag in links:
        g.frags.append(frag)
    g.reindex()


def _prune(g: Graph) -> None:
    for _ in range(8):
        adj = g.adjacency()
        drop = {k for k, f in enumerate(g.frags)
                if (len(adj.get(f.a, [])) == 1 or len(adj.get(f.b, [])) == 1)
                and f.len < MIN_DEAD}
        if not drop:
            break
        g.frags = [f for k, f in enumerate(g.frags) if k not in drop]

    adj = g.adjacency()
    seen: set[int] = set()
    keep: set[int] = set()
    for k in range(len(g.frags)):
        if k in seen:
            continue
        stack, comp = [k], []
        seen.add(k)
        while stack:
            c = stack.pop()
            comp.append(c)
            f = g.frags[c]
            for e in (f.a, f.b):
                for nb in adj.get(e, []):
                    if nb not in seen:
                        seen.add(nb)
                        stack.append(nb)
        if sum(g.frags[c].len for c in comp) >= MIN_COMP:
            keep.update(comp)
    g.frags = [f for k, f in enumerate(g.frags) if k in keep]
    g.reindex()


# --------------------------------------------------------------------------
# 3. cadeias por rua + suavizacao
# --------------------------------------------------------------------------
def _same_name(a: Frag, b: Frag) -> bool:
    if a.name and b.name and a.name != b.name:
        return False
    return a.kind == b.kind


def _chains(g: Graph) -> list[dict]:
    where: dict[int, list[tuple[int, int]]] = {}
    for k, f in enumerate(g.frags):
        where.setdefault(f.a, []).append((k, 0))
        where.setdefault(f.b, []).append((k, 1))

    used: set[int] = set()
    chains: list[dict] = []

    def walk(start: int) -> None:
        used.add(start)
        f0 = g.frags[start]
        pts = [p for p in f0.pts]
        names = [f0.name]
        for side in (0, 1):
            cur, at = f0, side
            while True:
                node = cur.b if at == 0 else cur.a
                if len(where.get(node, [])) != 2:
                    break
                nxt = [(k, s) for k, s in where[node] if k not in used]
                if len(nxt) != 1:
                    break
                k2, s2 = nxt[0]
                f2 = g.frags[k2]
                if not _same_name(cur, f2):
                    break
                used.add(k2)
                seg = f2.pts if s2 == 0 else f2.pts[::-1]
                if at == 0:
                    pts.extend(list(seg[1:]))
                else:
                    pts = list(seg[:-1]) + pts
                names.append(f2.name)
                cur, at = f2, 0
        named = [n for n in names if n]
        chains.append({
            "pts": np.asarray(pts, dtype=np.float64),
            "name": max(set(named), key=named.count) if named else None,
            "kind": f0.kind,
            "hw": f0.hw,
        })

    starts = [k for k in range(len(g.frags))
              if len(where.get(g.frags[k].a, [])) != 2
              or len(where.get(g.frags[k].b, [])) != 2]
    for k in starts:
        if k not in used:
            walk(k)
    for k in range(len(g.frags)):
        if k not in used:
            walk(k)
    return chains


def _dedup(chains: list[dict], tol: float = 1.3) -> list[dict]:
    """Descarta via que e copia de outra (a vetorizacao traca a mesma rua 2x).

    Sem isso sobram pares de decal exatamente sobrepostos: o asfalto pisca e o
    grafo de AI ganha arestas redundantes.
    """
    order = sorted(range(len(chains)), key=lambda i: -_length(chains[i]["pts"]))
    kept: list[tuple[int, "cKDTree"]] = []
    out: list[dict] = []
    for i in order:
        c = chains[i]
        pts = c["pts"]
        length = _length(pts)
        if length <= 3.0:
            continue
        sample = _resample(pts, step=2.0)
        dup = False
        for j, tree in kept:
            other = chains[j]
            lo = _length(other["pts"])
            if length < 0.5 * lo or length > 2.0 * lo:
                continue
            d, _ = tree.query(sample)
            if float(np.percentile(d, 80)) < tol:
                dup = True
                break
        if dup:
            continue
        kept.append((i, cKDTree(_resample(pts, step=1.0))))
        out.append(c)
    return out


def _smooth(pts: np.ndarray, passes: int = 2) -> np.ndarray:
    if len(pts) < 3:
        return pts
    p = pts.copy()
    for _ in range(passes):
        q = p.copy()
        q[1:-1] = 0.25 * p[:-2] + 0.5 * p[1:-1] + 0.25 * p[2:]
        p = q
    return p


def _resample(pts: np.ndarray, step: float = 2.0) -> np.ndarray:
    seg = np.hypot(*np.diff(pts, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    if cum[-1] < step:
        return pts
    s = np.arange(0.0, cum[-1], step)
    if s[-1] < cum[-1] - 0.01:
        s = np.append(s, cum[-1])
    return np.column_stack([np.interp(s, cum, pts[:, 0]), np.interp(s, cum, pts[:, 1])])


# --------------------------------------------------------------------------
# API
# --------------------------------------------------------------------------
def rede(verbose: bool = True) -> list[dict]:
    items = _load()
    n0 = len(items)
    l0 = sum(_length(i["pts"]) for i in items)
    items = _split_at_intersections(items)
    g = _build_graph(items)
    _merge_close_nodes(g)
    for _ in range(3):        # cada passe fecha o que o anterior revelou
        _close_gaps(g, GAP_MAX)
        _merge_close_nodes(g)
    # passe final sem regra de direcao: ponta de rua a menos de 35 m de outra
    # via vira travessa (era o que faltava na planta: rua terminando no nada)
    _close_gaps(g, 35.0, strict=False)
    _merge_close_nodes(g)
    _prune(g)
    chains = _dedup(_chains(g))

    out = []
    for c in chains:
        pts = _resample(_smooth(c["pts"]), step=2.0)
        if _length(pts) < 10.0:
            continue
        # v12: nenhuma ALCA/TRIANGULO -- cadeia curta (< 70 m) cujo inicio e
        # o fim se encontram (mesma ponta soldada) e uma corda falsa do
        # costurador: fechava quarteirao triangular (Penha, Carlos Chagas,
        # Jaboticatubas). No Alvorada real nenhuma rua faz laco curto.
        if (_length(pts) < 70.0
                and float(np.hypot(*(pts[0] - pts[-1]))) < 8.0):
            if verbose:
                print(f"    alca removida: {c.get('name') or '(sem nome)'} "
                      f"{_length(pts):.0f} m em ({pts[0][0]:.0f},{pts[0][1]:.0f})")
            continue
        out.append({"pts": pts, "name": c["name"], "kind": c["kind"], "hw": c["hw"]})

    if verbose:
        deg: dict[int, int] = {}
        for f in g.frags:
            deg[f.a] = deg.get(f.a, 0) + 1
            deg[f.b] = deg.get(f.b, 0) + 1
        cruz = sum(1 for d in deg.values() if d >= 3)
        pontas = sum(1 for d in deg.values() if d == 1)
        total = sum(_length(c["pts"]) for c in out)
        print(f"    rede: {n0} trechos / {l0 / 1000:.1f} km  ->  "
              f"{len(g.frags)} arestas, {len(out)} vias, {total / 1000:.1f} km")
        print(f"    nos: {len(deg)} ({cruz} cruzamentos, {pontas} pontas soltas)")
    return out


if __name__ == "__main__":
    rede()
