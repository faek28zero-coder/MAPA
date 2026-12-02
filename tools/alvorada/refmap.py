"""Traçado das ruas a partir da captura do Google Maps (vista de mapa).

A captura de referência é a imagem ``image-10`` do usuário: o estilo padrão do
Google Maps com as vias em cinza-azulado (216,224,231) sobre fundo creme, os
nomes escritos ao longo das ruas e os símbolos de "Casa" (a 608) no meio.

O módulo faz o caminho completo:

1. separa a malha viária por cor e fecha os buracos deixados pelos rótulos;
2. esqueletoniza e converte o esqueleto em polilinhas (poda + Douglas-Peucker);
3. associa os nomes aos traços (o rótulo fica em cima da própria via);
4. converte para metros com a escala calibrada pelo espaçamento de quadra.

Escala: 1 px = 0,70 m.  O mapa tem quadras de ~45 m (mesma referência usada na
calibração anterior): na captura elas medem ~64 px de eixo a eixo.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from . import config as C

PX_M = 0.70                  # metros por pixel da captura de referência

ROAD_RGB = np.array([216, 224, 231])
ROAD_TOL = 30                # soma |ΔRGB| aceita
TEXT_VMAX = 130              # texto dos rótulos é cinza escuro
TEXT_AREA = 120              # px² mínimos para um rótulo

PRUNE_PX = 25
RDP_EPS = 2.0
MIN_CHAIN_PX = 40

# rótulos lidos na captura (posições aproximadas; o código encaixa no bloco de
# texto mais próximo, então ±20 px não atrapalha)
LABELS: list[tuple[str, tuple[float, float]]] = [
    ("Rua Coronel Veríssimo", (200, 55)),
    ("Rodovia MG-05", (295, 105)),
    ("Rua Carlos Chagas", (420, 128)),
    ("Rua Carlos Chagas", (690, 82)),
    ("Rua Carlos Chagas", (165, 285)),
    ("Rua Nanã Kubitscheck Soares", (255, 330)),
    ("Rua Baldim", (580, 195)),
    ("Rua Campanhã", (755, 180)),
    ("Rua Guaraçiaba", (855, 45)),
    ("Avenida Cardoso de Menezes", (890, 380)),
    ("Rua Açucena", (505, 400)),
    ("Rua Glicério Alves Pinto", (100, 545)),
    ("Avenida Cardoso de Menezes", (270, 730)),
    ("Rua Elói Mendes", (600, 715)),
    ("Avenida Amália", (590, 800)),
    ("Rua Florestal", (700, 830)),
    ("Rua Jaboticatubas", (790, 935)),
    ("Rua Ibirité", (235, 1030)),
    ("Rua Florestal", (350, 1010)),
    ("Rua Elói Mendes", (1065, 340)),
    ("Rua Campanhã", (975, 470)),
    ("Rua Jaboticatubas", (1345, 480)),
    ("Rua Faria Pereira", (1500, 500)),
    ("Rua Florestal", (990, 655)),
    ("Rua Jaboticatubas", (1150, 790)),
    ("Rua Faria Pereira", (1275, 890)),
    ("Rua Florestal", (1200, 480)),
]

# casa nº 608: o símbolo de "Casa" do Google Maps, em cima da Rua Florestal
CASA608_PX = (1200, 480)

# rótulo que ancora a avenida do fundo do vale (para nivelar a rotação)
AXIS_LABEL = "Avenida Cardoso de Menezes"

NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


# --------------------------------------------------------------------------
# 1. máscara das vias
# --------------------------------------------------------------------------
def text_mask(img: np.ndarray) -> np.ndarray:
    """Pixels de texto/símbolo escuro (nomes de rua, setas de sentido, ícones)."""
    a = img.astype(int)
    dark = (a.max(2) < TEXT_VMAX) & (a.max(2) - a.min(2) < 45)
    return dark


def road_mask(img: np.ndarray) -> np.ndarray:
    """Malha viária: cor das vias, com o texto por cima reconstruído."""
    from scipy import ndimage as ndi
    from skimage.morphology import binary_closing, binary_dilation, disk, remove_small_objects

    a = img.astype(int)
    h, w = a.shape[:2]
    road = np.abs(a - ROAD_RGB).sum(2) <= ROAD_TOL

    # o texto é escuro e cai em cima da via: entra como "provável via" e o
    # fechamento reconstrói a faixa; a dilatação limita isso à beira das vias
    txt = ndi.binary_dilation(text_mask(img), disk(1))
    near = binary_dilation(road, disk(14))
    m = binary_closing(road | (txt & near), disk(5))

    # widgets do Google Maps
    m[int(h * 0.86):, :int(w * 0.10)] = False          # "Camadas"
    m[int(h * 0.85):, int(w * 0.76):] = False          # "Relevo"
    m[int(h * 0.965):, :] = False                      # rodapé
    m[:int(h * 0.05), :] = False                        # barra de busca
    return remove_small_objects(m, max_size=400)


# --------------------------------------------------------------------------
# 2. esqueleto -> polilinhas
# --------------------------------------------------------------------------
def _neighbours(sk, y, x):
    h, w = sk.shape
    return [(y + dy, x + dx) for dy, dx in NB
            if 0 <= y + dy < h and 0 <= x + dx < w and sk[y + dy, x + dx]]


def _chains(sk):
    deg = np.zeros(sk.shape, dtype=np.uint8)
    ys, xs = np.nonzero(sk)
    for y, x in zip(ys, xs):
        deg[y, x] = len(_neighbours(sk, y, x))
    nodes = {(int(y), int(x)) for y, x in zip(ys, xs) if deg[y, x] != 2}
    out, used = [], set()
    for n in sorted(nodes):
        for nb in _neighbours(sk, *n):
            if (n, nb) in used:
                continue
            path = [n, nb]
            used.add((n, nb))
            used.add((nb, n))
            cur, prev = nb, n
            while cur not in nodes:
                nxt = [p for p in _neighbours(sk, *cur) if p != prev]
                if not nxt:
                    break
                path.append(nxt[0])
                used.add((cur, nxt[0]))
                used.add((nxt[0], cur))
                prev, cur = cur, nxt[0]
            out.append(path)
    return out


def _plen(p) -> float:
    return sum(math.hypot(p[i + 1][0] - p[i][0], p[i + 1][1] - p[i][1])
               for i in range(len(p) - 1))


def _prune(chains, minlen=PRUNE_PX, rounds=8):
    from collections import Counter
    for _ in range(rounds):
        cnt = Counter()
        for c in chains:
            cnt[c[0]] += 1
            cnt[c[-1]] += 1
        keep = [c for c in chains
                if not ((cnt[c[0]] == 1 or cnt[c[-1]] == 1) and _plen(c) < minlen)]
        if len(keep) == len(chains):
            break
        chains = keep
    return chains


def _rdp(pts, eps):
    if len(pts) < 3:
        return pts
    p = np.asarray(pts, float)
    a, b = p[0], p[-1]
    ab = b - a
    n = float(np.hypot(*ab))
    d = np.hypot(*(p - a).T) if n < 1e-9 else \
        np.abs((p[:, 0] - a[0]) * ab[1] - (p[:, 1] - a[1]) * ab[0]) / n
    i = int(np.argmax(d))
    if d[i] <= eps:
        return [pts[0], pts[-1]]
    return _rdp(pts[:i + 1], eps)[:-1] + _rdp(pts[i:], eps)


def trace_image(path: str | Path) -> list[dict]:
    """Captura -> polilinhas em pixels (com a largura média medida)."""
    from PIL import Image
    from scipy import ndimage as ndi
    from skimage.morphology import skeletonize

    img = np.asarray(Image.open(path).convert("RGB"))
    mask = road_mask(img)
    dist = ndi.distance_transform_edt(mask)
    sk = skeletonize(mask)
    chains = _prune(_chains(sk))

    out = []
    for c in chains:
        L = _plen(c)
        if L < MIN_CHAIN_PX:
            continue
        pts = np.asarray(_rdp([(float(x), float(y)) for y, x in c], RDP_EPS), float)
        closed = np.hypot(*(pts[0] - pts[-1])) < 12.0 and L < 90.0
        if closed:                     # laço pequeno = seta de sentido, não via
            continue
        out.append({
            "pts": pts,
            "w_px": float(np.mean([dist[y, x] for y, x in c])) * 2.0,
            "len_px": L,
        })
    return out


# --------------------------------------------------------------------------
# 3. rótulos -> nomes das vias
# --------------------------------------------------------------------------
def text_blobs(img: np.ndarray) -> np.ndarray:
    """Centroides dos blocos de texto escuro (os nomes das ruas)."""
    from scipy import ndimage as ndi

    a = img.astype(int)
    dark = (a.max(2) < TEXT_VMAX) & (a.max(2) - a.min(2) < 40)
    dark = ndi.binary_dilation(dark, np.ones((3, 3)), iterations=3)
    lab, n = ndi.label(dark)
    if n == 0:
        return np.zeros((0, 2))
    idx = np.arange(1, n + 1)
    area = ndi.sum(dark, lab, idx)
    cy, cx = np.array(ndi.center_of_mass(dark, lab, idx)).T
    keep = area > TEXT_AREA
    return np.column_stack([cx[keep], cy[keep]])


def label_points(img: np.ndarray, labels=LABELS,
                 max_shift: float = 60.0) -> list[tuple[str, np.ndarray]]:
    """Encaixa cada rótulo lido no bloco de texto mais próximo da captura."""
    from scipy.spatial import cKDTree

    blobs = text_blobs(img)
    if not len(blobs):
        return [(n, np.asarray(p, float)) for n, p in labels]
    tree = cKDTree(blobs)
    out = []
    for name, p in labels:
        d, i = tree.query(np.asarray(p, float))
        out.append((name, blobs[i] if d <= max_shift else np.asarray(p, float)))
    return out


def assign_names(items: list[dict], names: list[tuple[str, np.ndarray]],
                 reach: float = 26.0) -> None:
    """Dá nome à polilinha em cima da qual o rótulo está escrito."""
    for it in items:
        it["name"] = None
    for name, p in names:
        best = None
        for it in items:
            pts = it["pts"]
            a, b = pts[:-1], pts[1:]
            ab = b - a
            ap = p - a
            den = (ab * ab).sum(1)
            den[den < 1e-9] = 1e-9
            t = np.clip((ap * ab).sum(1) / den, 0, 1)
            d = np.hypot(*(a + ab * t[:, None] - p).T).min()
            if d <= reach and (best is None or d < best[0]):
                best = (d, it)
        if best is not None:
            it = best[1]
            if it["name"] is None:
                it["name"] = name
            elif len(it["pts"]) and it["name"] != name:
                # rótulo de outra rua caiu perto: mantém o primeiro
                pass


# --------------------------------------------------------------------------
# 4. pixels -> metros (com rotação para o eixo viário ficar nivelado)
# --------------------------------------------------------------------------
def classify(w_px: float, median_w: float = 25.0) -> tuple[str, float]:
    """Largura do traço (relativa à mediana da captura) -> (tipo, meia-largura)."""
    if w_px >= median_w * 1.30:
        return "rodovia", 8.0
    if w_px >= median_w * 1.08:
        return "avenida", 5.0
    return "rua", 3.25


def to_world(items: list[dict], theta: float, origin: tuple[float, float],
             px_m: float = PX_M, median_w: float = 25.0) -> list[dict]:
    """Aplica escala + rotação + translação (origem = centro em px)."""
    R = np.array([[math.cos(theta), -math.sin(theta)],
                  [math.sin(theta), math.cos(theta)]])
    ox, oy = origin
    out = []
    for it in items:
        p = np.asarray(it["pts"], float)
        p = p - np.array([ox, oy])
        # y da imagem cresce para baixo; o mundo é +Y = norte
        q = np.column_stack([p[:, 0], -p[:, 1]]) * px_m
        q = q @ R.T
        kind, hw = classify(it["w_px"], median_w)
        L = float(np.sum(np.hypot(*np.diff(q, axis=0).T))) if len(q) > 1 else 0.0
        if L < 8.0:
            continue
        out.append({"pts": q, "name": it.get("name"), "kind": kind,
                    "half_width": hw, "len": L})
    return out


# --------------------------------------------------------------------------
# 5. da captura ao JSON do mundo
# --------------------------------------------------------------------------
def _north_up_rotation(axis_pts: np.ndarray) -> float:
    """Rotação que deixa a avenida do vale na horizontal, sem virar o mapa."""
    v = axis_pts[-1] - axis_pts[0]
    a = math.atan2(-v[1], v[0])                 # direção em coordenadas de mundo
    th = -(a + math.pi)                         # deixa horizontal
    while th > math.pi / 2:
        th -= math.pi
    while th < -math.pi / 2:
        th += math.pi
    return th


def build_world(image: str | Path, out_json: str | Path,
                px_m: float = PX_M) -> dict:
    """Captura -> ``data/ruas_tracejadas.json`` em metros (+Y = norte)."""
    import json

    from PIL import Image

    img = np.asarray(Image.open(image).convert("RGB"))
    items = trace_image(image)
    if not items:
        raise SystemExit("nenhuma via encontrada na captura")
    assign_names(items, label_points(img))

    widths = np.array([i["w_px"] for i in items])
    median_w = float(np.median(widths))

    cardoso = [i for i in items if i["name"] == AXIS_LABEL]
    cardoso.sort(key=lambda i: -i["len_px"])
    axis_item = cardoso[0] if cardoso else max(items, key=lambda i: i["len_px"])
    theta = _north_up_rotation(np.asarray(axis_item["pts"], float))

    h, w = img.shape[:2]
    origin = (w / 2.0, h / 2.0)
    world = to_world(items, theta, origin, px_m=px_m, median_w=median_w)

    # centra a malha na origem do mundo
    xs = np.concatenate([r["pts"][:, 0] for r in world])
    ys = np.concatenate([r["pts"][:, 1] for r in world])
    cx, cy = (xs.min() + xs.max()) / 2.0, (ys.min() + ys.max()) / 2.0

    R = np.array([[math.cos(theta), -math.sin(theta)],
                  [math.sin(theta), math.cos(theta)]])

    def to_m(px: float, py: float) -> list[float]:
        p = (np.array([px, py], float) - np.array(origin)) * np.array([1.0, -1.0]) * px_m
        q = p @ R.T
        return [float(q[0] - cx), float(q[1] - cy)]

    roads = []
    for r in world:
        pts = r["pts"] - np.array([cx, cy])
        roads.append({
            "pts": [[round(float(a), 2), round(float(b), 2)] for a, b in pts],
            "w_px": round(float(r.get("w_px", median_w)), 2),
            "len": round(float(np.sum(np.hypot(*np.diff(pts, axis=0).T))), 1),
            "kind": r["kind"],
            "half_width": r["half_width"],
            **({"name": r["name"]} if r.get("name") else {}),
        })

    axis_pts = [to_m(*p) for p in np.asarray(axis_item["pts"], float)]
    casinha = to_m(*CASA608_PX)

    data = {
        "meta": {
            "fonte": "captura do Google Maps (vista de mapa) enviada pelo usuário",
            "sistema": "metros, origem no centro da malha, +Y = norte",
            "escala_m_por_px": px_m,
            "rotacao_deg": round(math.degrees(theta), 2),
            "janela_px": [0, 0, w, h],
            "largura_mediana_px": round(median_w, 2),
            "centro_m": [round(float(cx), 2), round(float(cy), 2)],
            "casa_608": [round(casinha[0], 2), round(casinha[1], 2)],
            "eixo": [[round(a, 2), round(b, 2)] for a, b in axis_pts],
            "aviso": "geometria vetorizada da captura; escala calibrada pelo "
                     "espaçamento de quadra (±10 %)",
        },
        "roads": roads,
    }
    Path(out_json).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def main() -> None:
    import argparse
    from pathlib import Path

    ap = argparse.ArgumentParser(description="captura do Maps -> JSON do mundo")
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", default=str(Path(__file__).with_name("data") / "ruas_tracejadas.json"))
    ap.add_argument("--px-m", type=float, default=PX_M)
    a = ap.parse_args()
    d = build_world(a.image, a.out, px_m=a.px_m)
    roads = d["roads"]
    km = sum(r["len"] for r in roads) / 1000
    print(f"{len(roads)} vias, {km:.1f} km, {sum(1 for r in roads if r.get('name'))} nomeadas")
    print("casa 608:", d["meta"]["casa_608"], "| rotação", d["meta"]["rotacao_deg"], "graus")


if __name__ == "__main__":
    main()
