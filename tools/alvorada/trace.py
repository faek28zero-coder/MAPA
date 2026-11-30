"""Tra\u00e7ado real das ruas a partir de uma captura do Google Maps.

O m\u00f3dulo l\u00ea uma imagem do mapa (estilo padr\u00e3o do Google, com as ruas
em cinza-azulado sobre fundo creme/branco), separa a malha vi\u00e1ria por cor,
esqueletoniza, converte o esqueleto em polilinhas e grava tudo em
coordenadas de mundo (metros).

O resultado \u00e9 versionado em ``data/ruas_tracejadas.json``; assim o build do
level n\u00e3o precisa da imagem. Para refazer o tra\u00e7ado a partir de outra
captura::

    python -m alvorada.trace --image ~/mapa.png --out tools/alvorada/data/ruas_tracejadas.json

Escala: 1 pixel = 1,55 m. Calibrada pelo espa\u00e7amento t\u00edpico de quadra da
malha (Florestal \u2194 Guara\u00e7iaba e demais vias paralelas, ~60-70 m), que no
mapa ficam a ~40-45 px. Erro esperado: \u00b110 %.
"""
from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np

from . import config as C

# --- calibra\u00e7\u00e3o ----------------------------------------------------------
PX_M = 1.55                      # metros por pixel da captura
CROP = (430, 60, 1650, 880)      # janela usada (x0, y0, x1, y1) em px

# cores do estilo do Google Maps: (rgb, toler\u00e2ncia)
ROAD_COLORS = [((206, 217, 225), 10),   # leito das vias
               ((215, 224, 229), 6),    # contorno (casing)
               ((138, 164, 190), 14)]   # rodovia / arterial em azul

PRUNE_PX = 22        # tamanho m\u00e1ximo de espor\u00e3o removido (px)
RDP_EPS = 2.0        # toler\u00e2ncia de simplifica\u00e7\u00e3o (px)
MIN_CHAIN = 12       # polilinha m\u00ednima (px)

NB = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]


# --------------------------------------------------------------------------
# 1. segmenta\u00e7\u00e3o
# --------------------------------------------------------------------------
def road_mask(img: np.ndarray) -> np.ndarray:
    from skimage.morphology import closing, disk, remove_small_objects

    a = img.astype(int)
    m = np.zeros(a.shape[:2], dtype=bool)
    for (r, g, b), tol in ROAD_COLORS:
        m |= ((np.abs(a[:, :, 0] - r) <= tol) &
              (np.abs(a[:, :, 1] - g) <= tol) &
              (np.abs(a[:, :, 2] - b) <= tol))
    m[int(a.shape[0] * 0.9):, :130] = False        # widget "Camadas"
    m = closing(m, disk(3))                        # fecha buracos de r\u00f3tulo
    return remove_small_objects(m, max_size=500)


# --------------------------------------------------------------------------
# 2. esqueleto -> grafo -> polilinhas
# --------------------------------------------------------------------------
def _neighbours(sk: np.ndarray, y: int, x: int):
    h, w = sk.shape
    return [(y + dy, x + dx) for dy, dx in NB
            if 0 <= y + dy < h and 0 <= x + dx < w and sk[y + dy, x + dx]]


def _chains(sk: np.ndarray) -> list[list[tuple[int, int]]]:
    deg = np.zeros(sk.shape, dtype=np.uint8)
    ys, xs = np.nonzero(sk)
    for y, x in zip(ys, xs):
        deg[y, x] = len(_neighbours(sk, y, x))
    nodes = {(int(y), int(x)) for y, x in zip(ys, xs) if deg[y, x] != 2}
    out: list[list[tuple[int, int]]] = []
    used: set[tuple] = set()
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


def _prune(chains, minlen: int = PRUNE_PX, rounds: int = 6):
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


def _rdp(pts: list[tuple[float, float]], eps: float):
    if len(pts) < 3:
        return pts
    p = np.asarray(pts, float)
    a, b = p[0], p[-1]
    ab = b - a
    n = float(np.hypot(*ab))
    if n < 1e-9:
        d = np.hypot(*(p - a).T)
    else:
        d = np.abs((p[:, 0] - a[0]) * ab[1] - (p[:, 1] - a[1]) * ab[0]) / n
    i = int(np.argmax(d))
    if d[i] <= eps:
        return [pts[0], pts[-1]]
    return _rdp(pts[:i + 1], eps)[:-1] + _rdp(pts[i:], eps)


def trace_image(path: str | Path) -> list[dict]:
    """Captura -> lista de polilinhas em pixels ``{'pts','w','len'}``."""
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
        if _plen(c) < MIN_CHAIN:
            continue
        w = float(np.mean([dist[y, x] for y, x in c])) * 2.0
        pts = _rdp([(float(x), float(y)) for y, x in c], RDP_EPS)
        out.append({"pts": pts, "w": w, "len": float(_plen(c))})
    return out


# --------------------------------------------------------------------------
# 3. pixels -> mundo
# --------------------------------------------------------------------------
def _centre() -> tuple[float, float]:
    x0, y0, x1, y1 = CROP
    return (x0 + x1) / 2.0, (y0 + y1) / 2.0


def to_world(items: list[dict], px_m: float = PX_M) -> list[dict]:
    cx, cy = _centre()
    out = []
    for it in items:
        pts = [((x - cx) * px_m, (cy - y) * px_m) for x, y in it["pts"]]
        L = sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
                for i in range(len(pts) - 1))
        if L < 12.0:
            continue
        out.append({"pts": pts, "w_px": it["w"], "len": L})
    return out


def classify(w_px: float) -> tuple[str, float]:
    """Largura do tra\u00e7o -> (tipo, meia-largura em metros)."""
    if w_px >= 11.0:
        return "rodovia", 8.0
    if w_px >= 7.4:
        return "avenida", 5.0
    if w_px >= 6.3:
        return "rua_larga", 4.0
    return "rua", 3.25


# --------------------------------------------------------------------------
# 4. nomes: um ponto do r\u00f3tulo no mapa basta para achar a via
# --------------------------------------------------------------------------
# (nome, ponto do r\u00f3tulo em px na captura de refer\u00eancia)
NAMES: list[tuple[str, tuple[float, float]]] = [
    ("Avenida Cardoso de Menezes", (700, 300)),
    ("Rua Florestal", (1310, 290)),
    ("Rua Guara\u00e7iaba", (1436, 258)),
    ("Rua Jaboticatubas", (1400, 350)),
    ("Rua El\u00f3i Mendes", (1300, 236)),
    ("Rua Glic\u00e9rio Alves Pinto", (1180, 210)),
    ("Rua Faria Pereira", (1230, 445)),
    ("Rua Baldim", (1090, 120)),
    ("Rua Saracura", (890, 360)),
    ("Rua Ibirit\u00e9", (1010, 450)),
    ("Avenida Am\u00e2lia", (1420, 610)),
    ("Rua Alagoas", (1290, 600)),
    ("Rua Alta", (1150, 640)),
    ("Rua Almeida", (1250, 660)),
    ("Rua Alegre", (1300, 640)),
    ("Rua Andiraí", (1050, 590)),
    ("Rua Americanas", (1070, 640)),
    ("Rua Dom Silv\u00e9rio", (900, 620)),
    ("Rua Hermes", (700, 530)),
    ("Rua Monsenhor Horta", (640, 560)),
    ("Rua Contagem", (330, 570)),
    ("Rua Cassiterita", (230, 490)),
    ("Rua Centralina", (215, 610)),
    ("Rua Materl\u00e2ndia", (170, 560)),
    ("Rua Corn\u00e9lio Proc\u00f3pio", (560, 640)),
    ("Rua Manuel Barbosa", (760, 550)),
    ("Rua Lunds Ferreira", (900, 700)),
    ("Rua P\u00f4rto Seguro", (900, 750)),
    ("Rua Padre Guilherme", (880, 800)),
    ("Rua S\u00e3o Fid\u00e9lis", (1080, 840)),
    ("Rua Mantiqueira", (450, 860)),
    ("Rua Camboat\u00e3", (320, 800)),
    ("Rua Carna\u00faba", (300, 730)),
    ("Rua Demeter", (640, 340)),
    ("Rua Olimpus", (520, 260)),
    ("Rua Netuno", (505, 225)),
    ("Rua Marte", (450, 210)),
    ("Rua Cloris", (600, 210)),
    ("Rua Merc\u00fario", (430, 190)),
    ("Rua Nanaque", (1050, 40)),
    ("Rua Liberdade", (980, 60)),
    ("Rua Penha", (60, 130)),
    ("Rua S\u00f4nia", (30, 175)),
    ("Rua Dem\u00e9trio", (60, 300)),
    ("Rodovia MG-05", (600, 100)),
]


def _angle_at(pts: list[tuple[float, float]], which: int) -> float:
    if len(pts) < 2:
        return 0.0
    a, b = (pts[0], pts[1]) if which == 0 else (pts[-2], pts[-1])
    return math.atan2(b[1] - a[1], b[0] - a[0])


def _turn(a0: float, a1: float) -> float:
    d = abs((a0 - a1 + math.pi) % (2 * math.pi) - math.pi)
    return math.pi - d if d > math.pi / 2 else d


def _pt_seg(px: float, py: float, a, b) -> float:
    ax, ay = a
    bx, by = b
    dx, dy = bx - ax, by - ay
    ll = dx * dx + dy * dy
    if ll < 1e-9:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / ll))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


def _road_dist(px: float, py: float, pts) -> float:
    return min(_pt_seg(px, py, pts[i], pts[i + 1]) for i in range(len(pts) - 1))


def _end(pts, which):
    return pts[0] if which == 0 else pts[-1]


def _outside(pts, which) -> float:
    """Dire\u00e7\u00e3o (rad) que aponta para fora da via na extremidade `which`."""
    if len(pts) < 2:
        return 0.0
    a, b = (pts[1], pts[0]) if which == 0 else (pts[-2], pts[-1])
    return math.atan2(b[1] - a[1], b[0] - a[0])


def walk_street(roads: list[dict], seed: int, max_turn: float = 0.75,
                max_len: float = 3000.0, eps: float = 4.5) -> list[int]:
    """Segue a mesma via a partir de `seed` (nos dois sentidos).

    Em cada cruzamento escolhe a continua\u00e7\u00e3o com menor \u00e2ngulo de curva,
    at\u00e9 a curva passar de ~43\u00b0 ou o comprimento de `max_len` metros.
    """
    order = [seed]
    total = roads[seed]["len"]
    for start_end in (0, 1):
        cur, which = seed, start_end
        seen = {seed}
        while total < max_len:
            p = _end(roads[cur]["pts"], which)
            out = _outside(roads[cur]["pts"], which)
            best, best_turn, best_end = None, max_turn, None
            for j, r in enumerate(roads):
                if j in seen:
                    continue
                for e in (0, 1):
                    q = _end(r["pts"], e)
                    if math.hypot(p[0] - q[0], p[1] - q[1]) > eps:
                        continue
                    # entra na candidata: a sa\u00edda dela \u00e9 oposta \u00e0 nossa
                    t = _turn(out, _outside(r["pts"], e) + math.pi)
                    if t < best_turn:
                        best, best_turn, best_end = j, t, e
            if best is None:
                break
            seen.add(best)
            order.append(best)
            total += roads[best]["len"]
            cur, which = best, 1 - best_end
    return order


def street_points(roads: list[dict], order: list[int]) -> list[tuple[float, float]]:
    """Costura as polilinhas de `order` numa linha cont\u00ednua, na melhor ordem."""
    if not order:
        return []
    left: list[int] = list(order[1:])
    line = list(roads[order[0]]["pts"])
    for _ in range(len(order) * 2 + 2):
        if not left:
            break
        for at_start in (False, True):
            tip = line[0] if at_start else line[-1]
            best, bd, bend = None, 1e9, 0
            for j in left:
                for e in (0, 1):
                    q = _end(roads[j]["pts"], e)
                    d = math.hypot(tip[0] - q[0], tip[1] - q[1])
                    if d < bd:
                        best, bd, bend = j, d, e
            if best is None or bd > 8.0:
                continue
            pts = list(roads[best]["pts"])
            if (bend == 0) == at_start:
                pts = pts[::-1]
            line = pts + line if at_start else line + pts
            left.remove(best)
            break
        else:
            break
    return line


def bridge_gaps(roads: list[dict], max_gap: float = 46.0,
                max_turn: float = 0.40, max_new: int = 400) -> int:
    """Fecha v\u00e3os deixados por r\u00f3tulos e \u00edcones do mapa.

    R\u00f3tulos de texto e o pino do Maps cobrem o leito da via na captura e o
    esqueleto fica com um buraco. Aqui ligamos extremidades pr\u00f3ximas e
    quase colineares com um trecho reto, para a rua ficar cont\u00ednua.
    """
    ends = []
    for i, r in enumerate(roads):
        for e in (0, 1):
            ends.append((i, e, _end(r["pts"], e), _outside(r["pts"], e)))
    # hash espacial simples
    cell = max_gap
    grid: dict[tuple[int, int], list[int]] = {}
    for k, (_, _, p, _) in enumerate(ends):
        grid.setdefault((int(p[0] // cell), int(p[1] // cell)), []).append(k)

    made = 0
    used: set[tuple[int, int]] = set()
    for k, (i, e, p, out) in enumerate(ends):
        if made >= max_new:
            break
        cx, cy = int(p[0] // cell), int(p[1] // cell)
        best = None
        for gx in (cx - 1, cx, cx + 1):
            for gy in (cy - 1, cy, cy + 1):
                for k2 in grid.get((gx, gy), ()):
                    j, e2, q, out2 = ends[k2]
                    if j == i or (j, e2) in used or (i, e) in used:
                        continue
                    d = math.hypot(p[0] - q[0], p[1] - q[1])
                    if d < 2.0 or d > max_gap:
                        continue
                    # colinear: a sa\u00edda de uma aponta para a outra
                    ang = math.atan2(q[1] - p[1], q[0] - p[0])
                    if _turn(out, ang) > max_turn or _turn(out2, ang) > max_turn:
                        continue
                    if best is None or d < best[0]:
                        best = (d, j, e2, q, out2)
        if best is None:
            continue
        d, j, e2, q, out2 = best
        used.add((i, e))
        used.add((j, e2))
        kind = roads[i].get("kind", "rua")
        roads.append({"pts": [list(p), list(q)], "w_px": roads[i].get("w_px", 6.0),
                      "len": d, "kind": kind,
                      "half_width": roads[i].get("half_width", 3.25),
                      "ponte": True})
        made += 1
    return made


def assign_names(roads: list[dict], names=NAMES, radius: float = 30.0) -> None:
    """Cada r\u00f3tulo nomeia a via inteira (caminhada pelo grafo)."""
    cx, cy = _centre()
    for name, (px, py) in names:
        wx, wy = (px - cx) * PX_M, (cy - py) * PX_M
        seed, seedd = None, 1e9
        for i, r in enumerate(roads):
            d = _road_dist(wx, wy, r["pts"])
            if d < seedd:
                seed, seedd = i, d
        if seed is None or seedd > radius * PX_M:
            continue
        for j in walk_street(roads, seed):
            roads[j].setdefault("name", name)

    # a casa n\u00ba 608 fica sob o pino do mapa: nomeia a via que passa ali
    for name, (px, py) in (("Rua Florestal", (1235, 200)),):
        wx, wy = (px - cx) * PX_M, (cy - py) * PX_M
        seed = min(range(len(roads)), key=lambda i: _road_dist(wx, wy, roads[i]["pts"]))
        for j in walk_street(roads, seed):
            roads[j].setdefault("name", name)


def valley_axis(roads: list[dict], label_px=(740, 296), max_len: float = 2600.0):
    """Eixo do vale: a via que passa pelo r\u00f3tulo da Avenida Cardoso."""
    cx, cy = _centre()
    wx, wy = (label_px[0] - cx) * PX_M, (cy - label_px[1]) * PX_M
    seed = min(range(len(roads)), key=lambda i: _road_dist(wx, wy, roads[i]["pts"]))
    return street_points(roads, walk_street(roads, seed, max_len=max_len))


# --------------------------------------------------------------------------
# 5. pipeline
# --------------------------------------------------------------------------
def build(image: str | Path) -> dict:
    items = to_world(trace_image(image))
    for r in items:
        r["kind"], r["half_width"] = classify(r["w_px"])
    bridges = bridge_gaps(items)
    assign_names(items)
    x0, y0, x1, y1 = CROP
    meta = {
        "trechos_de_ponte": bridges,
        "fonte": "captura do Google Maps (tra\u00e7ado vetorizado)",
        "escala_m_por_px": PX_M,
        "janela_px": [x0, y0, x1, y1],
        "sistema": "metros, origem no centro da janela, +Y = norte",
        "aviso": "geometria aproximada (vetoriza\u00e7\u00e3o de imagem, \u00b110 %)",
    }
    return {"meta": meta, "roads": items}


def load(path: str | Path | None = None) -> dict:
    p = Path(path) if path else Path(__file__).with_name("data") / "ruas_tracejadas.json"
    return json.loads(p.read_text(encoding="utf-8"))


def main() -> None:
    ap = argparse.ArgumentParser(description="vetoriza a malha vi\u00e1ria de uma captura do Maps")
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", default=str(Path(__file__).with_name("data") / "ruas_tracejadas.json"))
    ap.add_argument("--debug", default="")
    a = ap.parse_args()

    data = build(a.image)
    roads = data["roads"]
    out = Path(a.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    total = sum(r["len"] for r in roads)
    named = sum(1 for r in roads if "name" in r)
    kinds = Counter(r["kind"] for r in roads)
    print(f"{len(roads)} trechos, {total / 1000:.1f} km, {named} nomeados, {dict(kinds)}")
    print(f"-> {out} ({out.stat().st_size / 1e6:.2f} MB)")

    if a.debug:
        from PIL import Image, ImageDraw
        cx, cy = _centre()
        im = Image.open(a.image).convert("RGB")
        d = ImageDraw.Draw(im)
        for r in roads:
            pts = [(x / PX_M + cx, cy - y / PX_M) for x, y in r["pts"]]
            col = {"rodovia": (200, 0, 0), "avenida": (255, 120, 0),
                   "rua_larga": (0, 100, 220)}.get(r["kind"], (0, 160, 60))
            d.line(pts, fill=col, width=2)
            if "name" in r:
                mx, my = pts[len(pts) // 2]
                d.text((mx, my - 10), r["name"], fill=(0, 0, 0))
        im.save(a.debug)


if __name__ == "__main__":
    main()
