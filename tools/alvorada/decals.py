"""DecalRoads e zonas de nome: o que faz o GPS, o trafego de AI e o mapa.

O relevo pintado com o material "asfalto" e so textura de terreno -- o BeamNG
nao sabe que ali passa uma rua.  Quem conta isso ao jogo e o DecalRoad (spline
projetada no terreno) com ``drivability`` > 0: dele o motor monta o grafo de
navegacao, que alimenta o GPS, o trafego de AI e o desenho das vias no mapa.

Referencia de campos: documentation.beamng.com/modding/levels/level_classes/
decalroad  (nodes = [x, y, z, largura], improvedSpline, autoLanes, autoJunction).
"""
from __future__ import annotations

import json
import re
import uuid

import numpy as np

from .roads import Road

DRIVE = {"rodovia": 1.0, "avenida": 0.98, "rua_larga": 0.94, "rua": 0.9, "praca": 0.9}
DECAL_STEP = 6.0          # m entre nos da spline (nos uniformes = curva limpa)
ASPHALT = "road_asphalt_2lane"
ZONE_CHUNK = 150.0        # m por zona de nome de rua
ZONE_SIDE = 1.5           # m para fora da pista
ZONE_CEIL = 5.0           # m acima do ponto mais alto da via
ZONE_FLOOR = 1.5          # m abaixo do ponto mais baixo


def _uuid() -> str:
    return str(uuid.uuid4())


# --------------------------------------------------------------------------
# v11: nomes de exibição (Google Maps) sem tocar no grafo da v9
# --------------------------------------------------------------------------
def display_roads(roads) -> list:
    """Cópias das vias divididas onde o nome oficial muda (para decals/zonas).

    O netfix costura as cadeias usando os nomes da captura; renomear na fonte
    mudaria a topologia (7 pontas soltas na 1ª tentativa).  Aqui a malha que
    vai para o terreno/carve continua a original; o que muda é só o nome que o
    GPS, o minimapa e as placas mostram: cada via é dividida nos pontos-chave
    (data/nomes_v11.json) e cada pedaço recebe o nome do rótulo mais próximo.
    Os pedaços compartilham o vértice exato da divisão (mesma geometria e
    mesma cota da via-mãe), então a continuidade dirigível se mantém.
    """
    from pathlib import Path

    from . import trace

    p = Path(__file__).with_name("data") / "nomes_v11.json"
    if not p.exists():
        return list(roads)
    keys = [(np.asarray(k["pt"], dtype=np.float64), k["nome"])
            for k in json.loads(p.read_text(encoding="utf-8"))]

    out = []
    for road in roads:
        pts = np.asarray(road.pts, dtype=np.float64)
        # chaves que caem sobre esta via (< 4 m do eixo) -> índice do vértice
        bounds: list[tuple[int, str]] = []
        for kp, nome in keys:
            d = np.hypot(pts[:, 0] - kp[0], pts[:, 1] - kp[1])
            i = int(np.argmin(d))
            if d[i] >= 4.0:
                continue
            bounds.append((i, nome))
        bounds.sort()
        if not bounds:
            out.append(road)
            continue
        # nome por pedaço: chave mais próxima do PONTO MÉDIO do pedaço
        idxs = [0] + [i for i, _ in bounds] + [len(pts) - 1]
        pieces = []
        for a, b in zip(idxs[:-1], idxs[1:]):
            if b <= a:
                continue
            mid = (a + b) // 2
            nome, best = road.name, 1e18
            for kp, kn in keys:
                dd = np.hypot(pts[mid, 0] - kp[0], pts[mid, 1] - kp[1])
                if dd < best:
                    best, nome = dd, kn
            pieces.append((a, b, nome))
        # funde pedaços consecutivos com o mesmo nome
        merged = [pieces[0]]
        for a, b, nm in pieces[1:]:
            if nm == merged[-1][2]:
                merged[-1] = (merged[-1][0], b, nm)
            else:
                merged.append((a, b, nm))
        for a, b, nm in merged:
            if b - a < 2:
                continue
            sub = Road(nm, road.half_width, road.kind, [])
            # recorte EXATO da via-mãe (vértices e cotas idênticos): os decals
            # divididos compartilham o vértice da fronteira -> a pista continua
            # contínua e na mesma altura
            sub.pts = pts[a:b + 1].copy()
            sub.z = np.asarray(road.z[a:b + 1], dtype=np.float64).copy()
            out.append(sub)
    return out


def _slug(text: str) -> str:
    s = re.sub(r"[áàâãä]", "a", text.lower())
    s = re.sub(r"[éèêë]", "e", s)
    s = re.sub(r"[íìîï]", "i", s)
    s = re.sub(r"[óòôõö]", "o", s)
    s = re.sub(r"[úùûü]", "u", s)
    s = re.sub(r"ç", "c", s)
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return s or "via"


def nodes(road, step: float = DECAL_STEP, lift: float = 0.06) -> list[list[float]]:
    """Nos da spline: [x, y, z, largura], espacados igualmente."""
    pts = np.asarray(road.pts, dtype=np.float64)
    z = np.asarray(road.z, dtype=np.float64)
    seg = np.hypot(*np.diff(pts, axis=0).T)
    cum = np.concatenate([[0.0], np.cumsum(seg)])
    total = float(cum[-1])
    if total < 1.0:
        return []
    n = max(2, int(round(total / step)) + 1)
    # grade uniforme + um nó exatamente em cada vértice da polilinha (é assim
    # que o cruzamento casa com o nó da rua vizinha -- sem isso o jogo não liga
    # as vias e o mapa aparece cortado)
    base = np.linspace(0.0, total, n)
    extra = [c for c in cum if not np.any(np.abs(base - c) < 0.8)]
    s = np.sort(np.concatenate([base, np.asarray(extra, dtype=np.float64)]))
    xs = np.interp(s, cum, pts[:, 0])
    ys = np.interp(s, cum, pts[:, 1])
    zs = np.interp(s, cum, z) + lift
    width = round(max(3.6, road.half_width * 2.0), 2)
    return [[round(float(a), 3), round(float(b), 3), round(float(c), 3), width]
            for a, b, c in zip(xs, ys, zs)]


def decals(roads, prefix: str = "via") -> list[dict]:
    """Um DecalRoad asfaltado e dirigivel por via (o GPS nasce daqui)."""
    out: list[dict] = []
    for i, road in enumerate(roads):
        nd = nodes(road)
        if len(nd) < 2:
            continue
        name = f"{prefix}_{i:04d}_{_slug(road.name or '')[:28]}"
        out.append({
            "class": "DecalRoad",
            "name": name,
            "persistentId": _uuid(),
            "__parent": "Decal_roads",
            "material": ASPHALT,
            "textureLength": 11,
            "renderPriority": 14,
            "improvedSpline": True,
            "detail": 0.5,
            "smoothness": 0.5,
            "autoLanes": True,
            "autoJunction": True,
            "useSubdivisions": True,
            "oneWay": False,
            "drivability": DRIVE.get(road.kind, 0.9),
            "hiddenInNavi": False,
            "gatedRoad": False,
            "nodes": nd,
        })
    return out


# --------------------------------------------------------------------------
# city.sites.json -- o rotulo do minimap e o nome da zona onde a camera esta
# --------------------------------------------------------------------------
def _outline(piece: np.ndarray, half: float) -> list[list[float]]:
    left, right = [], []
    for i in range(len(piece)):
        a = piece[max(0, i - 1)]
        b = piece[min(len(piece) - 1, i + 1)]
        n = float(np.hypot(b[0] - a[0], b[1] - a[1])) or 1.0
        nx, ny = -(b[1] - a[1]) / n, (b[0] - a[0]) / n
        x, y, z = piece[i]
        left.append([x + nx * half, y + ny * half, z])
        right.append([x - nx * half, y - ny * half, z])
    return left + right[::-1]


def zonas(roads) -> list[dict]:
    """Uma zona por trecho de ~150 m de cada via nomeada.

    v12: o rótulo do nome não pode nascer EM CIMA de um cruzamento (queixa do
    teste in-game: "Faria Pereira" aparecia antes da curva, no cruzamento em
    que a Campanhã termina). Cada pedaço é aparado dos dois lados para não
    alcançar nenhuma junção; pedaço menor que 25 m depois do aparo não recebe
    zona (o nome continua no pedaço vizinho).
    """
    # junções: pontas de via com OUTRA ponta a <= 3 m (soldadas pelo weld)
    from scipy.spatial import cKDTree as _KD

    ends = np.vstack([np.vstack([r.pts[0], r.pts[-1]]) for r in roads]) \
        if roads else np.zeros((0, 2))
    jp: list = []
    if len(ends):
        etree = _KD(ends)
        ded = set()
        for q, ball in zip(ends, etree.query_ball_point(ends, 3.0)):
            if len(ball) >= 2:                     # própria ponta + vizinha
                key = (int(q[0] // 10), int(q[1] // 10))
                if key not in ded:
                    ded.add(key)
                    jp.append(q)
        jp = np.asarray(jp) if jp else np.zeros((0, 2))
    jtree = _KD(jp) if len(jp) else None

    out: list[dict] = []
    for road in roads:
        if not road.name or road.name.startswith("Rua s/n") or road.z is None:
            continue
        pts = np.asarray(road.pts, dtype=np.float64)
        z = np.asarray(road.z, dtype=np.float64)
        p3 = np.column_stack([pts, z])
        # aparar pontas que caiam em junção (v12)
        i0, i1 = 0, len(p3) - 1
        if jtree is not None:
            while i0 < i1 and jtree.query(p3[i0][:2])[0] < 14.0:
                i0 += 1
            while i1 > i0 and jtree.query(p3[i1][:2])[0] < 14.0:
                i1 -= 1
        if i1 - i0 < 25.0 / max(1.0, road.length) * len(p3):
            i0, i1 = 0, len(p3) - 1        # via curta: mantém a zona única
        piece = [p3[i0]]
        acc = 0.0
        for i in range(i0 + 1, i1 + 1):
            acc += float(np.hypot(*(p3[i][:2] - p3[i - 1][:2])))
            piece.append(p3[i])
            if acc >= ZONE_CHUNK and i < i1:
                out.append(_zone(road.name, np.asarray(piece), road.half_width))
                piece = [p3[i]]
                acc = 0.0
        # contorno com menos de 6 vertices nao e aceito pelo jogo
        if len(piece) > 3:
            out.append(_zone(road.name, np.asarray(piece), road.half_width))
    for i, z in enumerate(out):
        z["oldId"] = i + 1
    return out


def _zone(label: str, piece: np.ndarray, hw: float) -> dict:
    zs = piece[:, 2]
    cx = float(piece[:, 0].mean())
    cy = float(piece[:, 1].mean())
    r = lambda v: round(float(v), 2)
    return {
        "name": label,
        "color": [1, 1, 1],
        "customFields": {"names": ["priority"], "types": {"priority": "number"},
                         "values": {"priority": 1}, "tags": []},
        "top": {"active": True, "normal": [0, 0, 1],
                "pos": [r(cx), r(cy), r(float(zs.max()) + ZONE_CEIL)]},
        "bot": {"active": True, "normal": [0, 0, -1],
                "pos": [r(cx), r(cy), r(float(zs.min()) - ZONE_FLOOR)]},
        "vertices": [[r(x), r(y), r(z)] for x, y, z in _outline(piece, hw + ZONE_SIDE)],
    }


def sites_json(roads) -> dict:
    return {
        "description": "Description of these Sites. Contains Locations and Zones.",
        "dir": "/levels/alvorada_sabara/",
        "filename": "city.sites.json",
        "locations": {},
        "name": "city.sites.json",
        "parkingSpots": [],
        "zones": zonas(roads),
    }
