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


def _meta() -> dict:
    return trace.load().get("meta", {})


def axis() -> np.ndarray:
    """Eixo do vale (Avenida Cardoso) em coordenadas de mundo.

    O traçado novo carrega o próprio eixo no JSON (a avenida vetorizada da
    captura); a lista ``AXIS_PX`` fica como reserva do traçado antigo.
    """
    m = _meta()
    if m.get("eixo"):
        return np.asarray(m["eixo"], dtype=np.float64)
    return np.asarray([_to_world(x, y) for x, y in AXIS_PX], dtype=np.float64)


def axis_from(roads: list[Road]) -> np.ndarray:
    """Eixo do vale a partir das vias já reparadas (a Cardoso inteira).

    A captura corta a avenida em trechos nos cruzamentos; juntar todos os
    trechos com o nome dela dá uma linha que atravessa o mapa, que é o que o
    campo de relevo precisa.
    """
    base = axis()
    alvo = [r for r in roads if r.name == "Avenida Cardoso de Menezes"]
    if not alvo:
        return base
    d = base[-1] - base[0]
    n = float(np.hypot(*d))
    d = d / n if n > 1e-6 else np.array([1.0, 0.0])
    pts = np.vstack([r.pts for r in alvo] + [base])
    t = (pts - base.mean(axis=0)) @ d
    order = np.argsort(t)
    pts = pts[order]
    # reduz a uma linha por faixa de 25 m ao longo do eixo (mediana do lado)
    nb = max(2, int((t.max() - t.min()) / 25.0) + 1)
    bins = np.linspace(t.min(), t.max() + 1e-6, nb + 1)
    idx = np.clip(np.digitize(t[order], bins) - 1, 0, nb - 1)
    perp = np.array([-d[1], d[0]])
    u = (pts - base.mean(axis=0)) @ perp
    out = []
    for b in range(nb):
        m = idx == b
        if m.sum() < 2:
            continue
        tb = float(np.median(t[order][m]))
        ub = float(np.median(u[m]))
        out.append(base.mean(axis=0) + d * tb + perp * ub)
    out = np.asarray(out)
    # estende as pontas para o eixo cobrir o mapa todo
    if len(out) >= 2:
        v = out[-1] - out[0]
        v = v / max(float(np.hypot(*v)), 1e-6)
        out = np.vstack([out[0] - v * 260.0, out, out[-1] + v * 260.0])
    return out if len(out) >= 2 else base


def pin() -> tuple[float, float]:
    """Ponto da casa nº 608 (o símbolo de "Casa" do Maps)."""
    m = _meta()
    if m.get("casa_608"):
        return float(m["casa_608"][0]), float(m["casa_608"][1])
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
    """Todas as vias tracadas viram objetos `Road` prontos para o carve.

    A geometria passa antes pelo `netfix`, que costura os fragmentos num grafo
    conexo (interseccoes cortadas, vaos fechados, cadeias por rua).  Sem isso a
    malha fica em pedacos soltos: o jogo nao acha caminho para o GPS e as ruas
    "nao se ligam".
    """
    from . import netfix
    from . import snap14

    roads: list[Road] = []
    unnamed = 0
    half = C.WORLD / 2.0 - 14.0
    for item in snap14.aplicar(netfix.rede()):
        name = item.get("name")
        if not name:
            unnamed += 1
            name = f"Rua s/n {unnamed}"
        kind = item.get("kind", "rua")
        hw = float(item.get("hw", 3.25))
        pts = np.asarray(item["pts"], dtype=np.float64)
        for piece in _clip(pts, half):
            r = Road(name, hw, kind, [], world=piece)
            r.sample(step=1.0)
            if r.length < 6.0:
                continue
            roads.append(r)
    _stitch_tips(roads)
    _extend_through_mask(roads)
    _weld_junctions(roads)
    return roads


_MASK_CACHE: dict[str, object] = {}


def _road_mask_lazy():
    """Máscara das vias da captura, no mesmo sistema de pixels do mundo."""
    if "m" in _MASK_CACHE:
        return _MASK_CACHE["m"]
    from pathlib import Path

    from PIL import Image

    from . import refmap12 as R12

    path = Path(__file__).with_name("data") / "base_maps.jpg"
    m = None
    if path.exists():
        m = R12.road_mask(np.asarray(Image.open(path).convert("RGB")))
    _MASK_CACHE["m"] = m
    return m


def _extend_through_mask(roads: list[Road], max_m: float = 70.0) -> None:
    """Continua a rua quando a captura mostra que ela segue além da ponta.

    A vetorização corta o traçado onde o rótulo ou a moldura atrapalham.  Se a
    máscara das vias ainda tem rua à frente da ponta, a rua é esticada até o fim
    daquele trecho (ou até encostar em outra via) -- é o que fecha os becos que
    não existem no mapa real.
    """
    from . import refmap12 as R12

    mask = _road_mask_lazy()
    if mask is None:
        return
    h, w = mask.shape

    def is_road(x: float, y: float) -> bool:
        px = int(round(R12.ORIGIN[0] + x / R12.PX_M))
        py = int(round(R12.ORIGIN[1] - y / R12.PX_M))
        if not (2 <= px < w - 2 and 2 <= py < h - 2):
            return False
        return bool(mask[py - 2:py + 3, px - 2:px + 3].mean() > 0.35)

    def nearest_road(p, skip):
        best = (1e9, None)
        for o in roads:
            if o is skip:
                continue
            a, b = o.pts[:-1], o.pts[1:]
            ab = b - a
            ap = p - a
            den = np.maximum((ab * ab).sum(1), 1e-9)
            t = np.clip((ap * ab).sum(1) / den, 0.0, 1.0)
            proj = a + ab * t[:, None]
            d = np.hypot(*(proj - p).T)
            k = int(np.argmin(d))
            if d[k] < best[0]:
                best = (float(d[k]), proj[k])
        return best

    novos: list[Road] = []
    for r in roads:
        for end in (0, -1):
            p = r.pts[end]
            if nearest_road(p, r)[0] < 1.0:
                continue
            d = r.pts[1] - p if end == 0 else r.pts[-2] - p
            n = float(np.hypot(*d))
            if n < 1e-6:
                continue
            u = d / n
            if not is_road(p[0] + u[0] * 6.0, p[1] + u[1] * 6.0):
                continue
            ext = [p]
            step = 2.0
            s = 0.0
            while s < max_m:
                s += step
                q = p + u * s
                if not is_road(q[0], q[1]):
                    break
                ext.append(q)
            if len(ext) < 4:
                continue
            alvo = nearest_road(np.asarray(ext[-1]), r)
            if alvo[0] <= 20.0 and alvo[1] is not None:
                ext.append(np.asarray(alvo[1]))
            novo = Road(r.name, r.half_width, r.kind, [],
                        world=np.asarray(ext, dtype=np.float64))
            novo.sample()
            if novo.length > 4.0:
                novos.append(novo)
    roads.extend(novos)


def _nearest_on(pts: np.ndarray, p: np.ndarray):
    """(dist, ponto, índice do segmento, t) do ponto de `pts` mais perto de `p`."""
    a, b = pts[:-1], pts[1:]
    ab = b - a
    ap = p - a
    den = np.maximum((ab * ab).sum(1), 1e-9)
    t = np.clip((ap * ab).sum(1) / den, 0.0, 1.0)
    proj = a + ab * t[:, None]
    d = np.hypot(*(proj - p).T)
    k = int(np.argmin(d))
    return float(d[k]), proj[k], k, float(t[k])


def _weld_junctions(roads: list[Road], tol: float = 10.0) -> None:
    """Faz os cruzamentos coincidirem **exatamente**.

    O BeamNG só liga dois DecalRoads quando o nó de um cai em cima do outro (é
    disso que sai o grafo de navegação do mapa e do GPS).  As pontas do traçado
    ficam a alguns metros do eixo da via vizinha, e no mapa do jogo isso aparece
    como rua cortada.  Aqui cada ponta é puxada para o ponto exato da outra via
    e esse ponto entra como vértice dela; o decal depois põe um nó em cada
    vértice, então os dois nós ficam na mesma coordenada.
    """
    ins: dict[int, list] = {}
    moves: list[tuple[Road, int, np.ndarray]] = []
    for r in roads:
        for e in (0, -1):
            p = r.pts[e]
            best = None
            for o in roads:
                if o is r:
                    continue
                d, q, k, t = _nearest_on(o.pts, p)
                if best is None or d < best[0]:
                    best = (d, q, o)
            if best is None or best[0] > tol:
                continue
            d, q, o = best
            moves.append((r, e, q))
            ins.setdefault(id(o), []).append((o, q))

    for lst in ins.values():
        o = lst[0][0]
        pts = o.pts
        for _, q in sorted(lst, key=lambda it: -_nearest_on(o.pts, it[1])[2]):
            d, proj, k, t = _nearest_on(pts, q)
            if d > 0.2:
                pts = np.insert(pts, k + 1, proj, axis=0)
        o.world = pts
        o.sample()
    for r, e, q in moves:
        r.pts[e] = q


def _stitch_tips(roads: list[Road], max_gap: float = 35.0) -> None:
    """Fecha as pontas de rua que morrem a poucos metros de outra via.

    O traçado vem de imagem: onde o rótulo do Maps cobre a esquina, a rua
    termina antes do cruzamento.  Aí entra um trecho curto ligando as duas,
    para a malha (e o GPS) ficarem contínuos.
    """
    novos: list[Road] = []
    for r in roads:
        for end in (0, -1):
            p = r.pts[end]
            best = None
            for o in roads:
                if o is r:
                    continue
                a, b = o.pts[:-1], o.pts[1:]
                ab = b - a
                ap = p - a
                den = np.maximum((ab * ab).sum(1), 1e-9)
                t = np.clip((ap * ab).sum(1) / den, 0.0, 1.0)
                proj = a + ab * t[:, None]
                d = np.hypot(*(proj - p).T)
                k = int(np.argmin(d))
                if best is None or d[k] < best[0]:
                    best = (float(d[k]), proj[k])
            if best is None:
                continue
            d, q = best
            if not (3.0 < d <= max_gap):
                continue
            # já existe ligação nesse ponto?
            if any(np.hypot(*(o.pts[i] - p)) < 6.0
                   for o in roads + novos if o is not r for i in (0, -1)):
                continue
            link = Road(r.name, max(2.5, r.half_width * 0.9), r.kind, [],
                        world=np.vstack([p, q]))
            link.sample()
            if link.length > 2.5:
                novos.append(link)
    roads.extend(novos)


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
