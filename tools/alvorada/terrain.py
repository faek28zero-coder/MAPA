"""Relevo do bairro: encosta calibrada pela topografia real de Alvorada.

Referências usadas para as cotas (ver README, seção "Relevo"):

* **Avenida Cardoso de Menezes** — via mais baixa do bairro, adotada como
  datum 0 m (o ``z`` do level é relativo a ela).
* **Rua Florestal, nº 584 e 620** — a URL do Google Street View carrega a
  altitude da câmera (``811a`` e ``808a``): a rua está a ~810 m de altitude.
* **Mapa de relevo do Maps** — curvas de 800 m no morro florestado a leste
  do bairro, que é o ponto alto da área mapeada.

O campo de altura é construído a partir do eixo do vale (a própria Avenida
Cardoso traçada do mapa): a cota cresce com a distância até esse eixo, mais
rápido do lado do morro (norte/leste, onde está a Florestal) que do lado
oposto. A constante de escala é fixada para que a casa nº 608 fique ~40 m
acima da avenida, coerente com os 810 m das imagens de rua.
"""
from __future__ import annotations

import math

import numpy as np

from . import config as C
from .noise import fbm, ridged

# altitude absoluta adotada para a Avenida Cardoso (datum local 0 m).
# A Rua Florestal, nº 584/620, está a 808-811 m (altitude de câmera do
# Street View); com esta base a rua em frente à casa 608 cai em 808 m.
AVE_ALTITUDE = 770.0


def axis() -> np.ndarray:
    i = np.arange(C.RES, dtype=np.float32)
    return i * C.SQ - C.WORLD / 2.0


def coords() -> tuple[np.ndarray, np.ndarray]:
    a = axis()
    return np.meshgrid(a, a)


def smoothstep(e0: float, e1: float, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


# --------------------------------------------------------------------------
# campo de distância até o eixo do vale
# --------------------------------------------------------------------------
def valley_field(poly: np.ndarray, pin: tuple[float, float],
                 chunk: int = 256) -> tuple[np.ndarray, np.ndarray]:
    """Devolve (distância ao eixo, distância assinada).

    Positivo = lado do morro (o lado em que fica a Rua Florestal / casa 608).
    """
    a = axis()
    n = C.RES
    D = np.empty((n, n), dtype=np.float32)
    SD = np.empty((n, n), dtype=np.float32)

    seg = np.diff(poly, axis=0)
    seglen = np.hypot(seg[:, 0], seg[:, 1])
    keep = seglen > 1e-6
    seg, seglen = seg[keep], seglen[keep]
    p0 = poly[:-1][keep]

    for i0 in range(0, n, chunk):
        i1 = min(n, i0 + chunk)
        X = a[None, :]
        Y = a[i0:i1, None]
        best = np.full((i1 - i0, n), np.inf, dtype=np.float32)
        sign = np.zeros((i1 - i0, n), dtype=np.float32)
        for (ax, ay), (dx, dy), L in zip(p0, seg, seglen):
            t = np.clip(((X - ax) * dx + (Y - ay) * dy) / (L * L), 0.0, 1.0)
            px = ax + t * dx
            py = ay + t * dy
            d = np.hypot(X - px, Y - py)
            cr = dx * (Y - py) - dy * (X - px)
            m = d < best
            best = np.where(m, d, best)
            sign = np.where(m, np.sign(cr), sign)
        D[i0:i1] = best
        SD[i0:i1] = sign * best

    # v13: trincheira do vale SE — polilinha X -> fundo -> SW (2 segmentos).
    # Piso: FLOOR ao longo do corredor (0 <= au <= HANDOFF); sobe 1:1 antes do
    # início (a NW do X o piso encontra a subida da Campanhã) e depois do
    # handoff (entrega para o campo antigo onde w -> 1).
    # Face: por lado de cada segmento —
    #   seg 0 (X->fundo), lado NW (Campanhã/bifurcação): 30..90 m (estreito:
    #   o morro chega perto do cruzamento, como nas vistas 3D);
    #   seg 0, lado SE (quadra entre as descidas): 60..160 m;
    #   seg 1 (fundo->SW), lado S (casas + morro): 60..160 m;
    #   seg 1, lado NE (vila + Jaboticatubas 68): piso alarga 60->150 m entre
    #   au 60..160 (a vila entre 66 e 68 é chão plano no real).
    tp = np.asarray(C.TRENCH_PTS, dtype=np.float64)
    for i0 in range(0, n, chunk):
        i1 = min(n, i0 + chunk)
        X = a[None, :]
        Y = a[i0:i1, None]
        vt_min = np.full((i1 - i0, n), np.inf, dtype=np.float64)
        for si in range(len(tp) - 1):
            ax_, ay_ = tp[si]
            dx_, dy_ = tp[si + 1] - tp[si]
            L2_ = dx_ * dx_ + dy_ * dy_
            L_ = math.sqrt(L2_)
            t_ = ((X - ax_) * dx_ + (Y - ay_) * dy_) / L2_
            au_ = t_ * L_
            tc_ = np.clip(t_, 0.0, 1.0)
            d2_ = np.hypot(X - (ax_ + tc_ * dx_), Y - (ay_ + tc_ * dy_))
            cr_ = dx_ * (Y - ay_) - dy_ * (X - ax_)
            if si == 0:
                # v13b: face por LADO. O lado NE (cr>0 — flanco da
                # bifurcação/morro E) é estreito (25..130 m): o morro sobe
                # logo ao lado da trincheira, como no real — a bifurcação
                # fica em ~805 m e a encosta desce forte até o fundo do vale.
                # A face larga 60..160 dos dois lados apagava esse flanco
                # (a bifurcação ia a 786 m, 25 m abaixo do real).
                # Lado SW (quadra entre as descidas): largo 60..160; a NW do
                # X (au<0) o vale fecha nos dois lados (40..110).
                ne = cr_ > 0.0
                inner = np.where(ne, 25.0,
                                 np.where(au_ < 0.0, 40.0, 60.0))
                outer = np.where(ne, 130.0,
                                 np.where(au_ < 0.0, 110.0, 160.0))
            else:
                # lado S (casas + morro): fundo 60..160 m
                inner = np.where(cr_ > 0, 60.0,
                                 np.where(au_ < 40.0, 45.0,
                                          60.0 + 60.0 * smoothstep(60.0, 160.0, au_)))
                # lado N do fundo (au<40): morro E chega perto (45..110);
                # lado NE (vila + Jaboticatubas 68): piso alarga 60->120 m
                outer = np.where(cr_ > 0, 160.0,
                                 np.where(au_ < 40.0, 110.0, 200.0))
            w_ = smoothstep(inner, outer, d2_)
            floor_ = (C.TRENCH_FLOOR
                      + np.maximum(0.0, -au_)
                      + np.maximum(0.0, au_ - C.TRENCH_HANDOFF))
            vt_ = floor_ + (D[i0:i1] - floor_) * w_
            # v13b: a trincheira MORRE pouco depois do fim de cada segmento.
            # Sem isso o disco de face do ponto-final continuava puxando D
            # para o piso 1:1 INFINITAMENTE além do fim do corredor (D é
            # distância ao eixo do vale, não cota!) e cavava um sulco na
            # serra SW — os degraus que o validador acusou junto às vias.
            f_ = 1.0 - smoothstep(L_, L_ + 60.0, au_)
            vt_ = D[i0:i1] + (vt_ - D[i0:i1]) * f_
            vt_min = np.minimum(vt_min, vt_)
        D[i0:i1] = np.minimum(D[i0:i1], vt_min.astype(np.float32))

    # orienta o sinal para o lado do morro
    ix = int(np.clip((pin[0] + C.WORLD / 2) / C.SQ, 0, n - 1))
    iy = int(np.clip((pin[1] + C.WORLD / 2) / C.SQ, 0, n - 1))
    if SD[iy, ix] < 0:
        SD = -SD
    return D, SD


# perfil da encosta em metros acima da avenida, por distância ao eixo do vale.
# Convexo: suave junto ao vale e mais forte no meio da encosta -- é o que faz
# as ruas que cruzam o morro medirem p50 ~4 % e p90 ~16 %, com teto de 20 %.
PROFILE_D = np.array([0, 25, 50, 80, 120, 165, 215, 285, 380, 500, 650, 900, 1200], dtype=np.float32)
PROFILE_H = np.array([0, 2, 5, 9, 14, 20, 27, 36, 45, 52, 57, 61, 62], dtype=np.float32)
DOWN = 0.60     # lado oposto ao morro sobe mais suave

# morros que dão caráter local: (x, y, amplitude m, sigma_x, sigma_y)
HILLS = [
    (620.0, 620.0, 13.0, 300.0, 240.0),     # morro florestado a NE
    (700.0, 60.0, 10.0, 260.0, 300.0),      # espigão a leste
    (-740.0, 520.0, 5.0, 280.0, 240.0),     # ombreira a noroeste
    (420.0, -560.0, 7.0, 320.0, 260.0),     # serra ao sul
]


# cota-alvo da RUA em frente à casa 608, acima da avenida.
# Street View na Florestal: 808-811 m -> rua a 808 m = Cardoso (770) + 38.
PIN_RISE = 38.0

# topo suave do morro: acima do joelho a altura se aproxima do teto por tanh.
# O clip reto da v9 (h <= 88) achataba 13,6 % do mapa num platô de 858 m e
# deixava escarpa na borda do platô -- exatamente o "degrau" que aparecia
# onde a rua sobe o morro.
CAP_KNEE = 74.0
CAP_RANGE = 14.0                      # teto = CAP_KNEE + CAP_RANGE = 88 m

# a encosta também sobe ao longo do vale: sem esse termo as ruas paralelas à
# avenida (a própria Rua Florestal) ficariam planas como curva de nível -- e a
# Florestal é morro.
TILT = 0.35        # sobe para leste (o morro florestado do bairro)
TILT_LEN = 600.0   # metros em que o fator varia por TILT
# teto do exponente: sem ele o fator explodia no fundo do mapa a leste e a
# meseta do teto do clip voltava (3,4 % do mapa achatado na v10-pre)
TILT_CAP = 0.50
_PROFILE_SCALE = 1.0


def _axis_dir(poly: np.ndarray) -> np.ndarray:
    v = poly[-1] - poly[0]
    n = float(np.hypot(*v))
    return v / n if n > 1e-6 else np.array([1.0, 0.0])


def along(poly: np.ndarray, X, Y):
    """Coordenada ao longo do eixo do vale, medida do meio dele."""
    d = _axis_dir(poly)
    mid = poly.mean(axis=0)
    return (X - mid[0]) * d[0] + (Y - mid[1]) * d[1]


def tilt_factor(poly: np.ndarray, X, Y):
    """Fator de cota ao longo do vale: 1 no meio, cresce para leste.

    Multiplicativo (e exponencial) de propósito: somar uma rampa e cortar em
    zero criava uma escarpa reta onde o corte acontecia. O expoente tem teto
    suave para o fundo de mapa a leste não explodir.
    """
    e = -TILT * along(poly, X, Y) / TILT_LEN
    e = np.where(e > TILT_CAP, TILT_CAP + (e - TILT_CAP) * 0.25, e)
    return np.exp(e)


def _dist_to_poly(poly: np.ndarray, p: tuple[float, float]) -> float:
    """Distância de um ponto à polilinha (mesma métrica do valley_field)."""
    seg = np.diff(poly, axis=0)
    L = np.hypot(seg[:, 0], seg[:, 1])
    keep = L > 1e-6
    seg, L = seg[keep], L[keep]
    p0 = poly[:-1][keep]
    ap = np.asarray(p, dtype=np.float64) - p0
    t = np.clip((ap[:, 0] * seg[:, 0] + ap[:, 1] * seg[:, 1]) / (L * L), 0.0, 1.0)
    proj = p0 + seg * t[:, None]
    return float(np.min(np.hypot(proj[:, 0] - p[0], proj[:, 1] - p[1])))


def _hills_at(p: tuple[float, float]) -> float:
    h = 0.0
    for cx, cy, amp, sx, sy in HILLS:
        h += amp * math.exp(-(((p[0] - cx) / sx) ** 2 + ((p[1] - cy) / sy) ** 2))
    return h


def calibrate_street(poly: np.ndarray, pin: tuple[float, float],
                     roads: list) -> tuple[float, np.ndarray]:
    """Ajusta a escala do perfil para a **rua** em frente à casa 608 ficar
    ``PIN_RISE`` m acima da avenida.

    A v9 calibrava no pino do Maps -- que está a ~143 m da rua -- e o ruído do
    relevo deslocava a cota da rua em ±4 m: o spawn nasceu a 815 m em vez dos
    808-811 m do Street View. Aqui o alvo é o ponto da própria Rua Florestal
    mais próximo do pino, e o ruído perto das vias é amortecido (ver
    ``base_height``).
    """
    global _PROFILE_SCALE
    flo = [r for r in roads if r.name == "Rua Florestal"] or list(roads)
    best = None
    for r in flo:
        d = np.hypot(r.pts[:, 0] - pin[0], r.pts[:, 1] - pin[1])
        i = int(np.argmin(d))
        if best is None or d[i] < best[0]:
            best = (float(d[i]), r, int(i))
    d_rua, road, i = best
    p = (float(road.pts[i, 0]), float(road.pts[i, 1]))
    d_axis = _dist_to_poly(poly, p)
    P = float(np.interp(d_axis, PROFILE_D, PROFILE_H)) * float(tilt_factor(poly, p[0], p[1]))
    H = _hills_at(p)
    _PROFILE_SCALE = max(0.2, (PIN_RISE - H) / max(P, 1e-6))
    return d_rua, p


def road_distance(roads: list) -> np.ndarray:
    """Distância (m) de cada célula do mapa até a via mais próxima."""
    from scipy.ndimage import distance_transform_edt

    mask = np.zeros((C.RES, C.RES), dtype=bool)
    half = C.WORLD / 2.0
    for r in roads:
        ix = np.clip(np.round((r.pts[:, 0] + half) / C.SQ).astype(int), 0, C.RES - 1)
        iy = np.clip(np.round((r.pts[:, 1] + half) / C.SQ).astype(int), 0, C.RES - 1)
        mask[iy, ix] = True
    return distance_transform_edt(~mask, sampling=C.SQ)


def base_height(X: np.ndarray, Y: np.ndarray, rng: np.random.Generator,
                poly: np.ndarray, pin: tuple[float, float],
                road_dist: np.ndarray | None = None) -> np.ndarray:
    D, SD = valley_field(poly, pin)

    g = np.interp(D, PROFILE_D, PROFILE_H) * _PROFILE_SCALE * tilt_factor(poly, X, Y)
    # lado oposto ao morro (sem a casa 608) sobe menos
    g = g * np.where(SD > 0, 1.0, DOWN)

    h = g.copy()

    for cx, cy, amp, sx, sy in HILLS:
        h = h + amp * np.exp(-(((X - cx) / sx) ** 2 + ((Y - cy) / sy) ** 2))

    # rugosidade de encosta SÓ longe das ruas: perto delas o perfil manda.
    # Na v9 o ruído deslocava a cota das ruas em até ±4 m e o corte/aterro do
    # carve virava degrau na beira da pista.
    if road_dist is None:
        damp = 1.0
    else:
        damp = 0.10 + 0.90 * smoothstep(25.0, 70.0, road_dist)

    # espigões e grotas: a encosta ganha relevo de detalhe longe do vale
    t = np.clip(D / 600.0, 0.0, 1.0)
    spur = fbm(C.RES, rng, octaves=3, base_cell=240) - 0.5
    h = h * (1.0 + 0.22 * spur * t * damp)
    h = h + (fbm(C.RES, rng, octaves=3, base_cell=300) - 0.5) * (2.0 + 4.0 * t) * damp
    h = h + (ridged(C.RES, rng, octaves=3, base_cell=520) - 0.55) * (2.5 + 7.0 * t) * damp

    # fundo de vale aplainado junto à avenida
    floor = 1.0 - smoothstep(0.0, 55.0, D)
    h = h * (1.0 - 0.9 * floor) + 0.9 * floor * 0.8

    # topo suave: acima do joelho o morro se aproxima do teto por tanh
    # (assintota em CAP_KNEE + CAP_RANGE = 88 m, sem platô nem borda de clip)
    over = h > CAP_KNEE
    h = np.where(over, CAP_KNEE + CAP_RANGE * np.tanh((h - CAP_KNEE) / CAP_RANGE), h)

    return np.clip(h, 0.0, min(C.MAX_HEIGHT - 20.0, CAP_KNEE + CAP_RANGE))


def elevation_at(x: float, y: float, h: np.ndarray) -> float:
    ix = int(np.clip(round((x + C.WORLD / 2.0) / C.SQ), 0, C.RES - 1))
    iy = int(np.clip(round((y + C.WORLD / 2.0) / C.SQ), 0, C.RES - 1))
    return float(h[iy, ix])


def slope(h: np.ndarray) -> np.ndarray:
    gx, gy = np.gradient(h, C.SQ)
    return np.hypot(gx, gy)
