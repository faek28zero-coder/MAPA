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

import numpy as np

from . import config as C
from .noise import fbm, ridged

# altitude absoluta adotada para a Avenida Cardoso (datum local 0 m).
# A Rua Florestal, nº 584/620, está a 808-811 m (altitude de câmera do
# Street View); com esta base ela cai em ~810 m, como nas imagens.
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

    # orienta o sinal para o lado do morro
    ix = int(np.clip((pin[0] + C.WORLD / 2) / C.SQ, 0, n - 1))
    iy = int(np.clip((pin[1] + C.WORLD / 2) / C.SQ, 0, n - 1))
    if SD[iy, ix] < 0:
        SD = -SD
    return D, SD


# perfil da encosta em metros acima da avenida, por distância ao eixo do vale
PROFILE_D = np.array([0, 25, 50, 80, 120, 165, 215, 285, 380, 500, 650, 900, 1200], dtype=np.float32)
PROFILE_H = np.array([0, 5, 10, 16, 24, 32, 40, 49, 57, 63, 67, 70, 71], dtype=np.float32)
DOWN = 0.60     # lado oposto ao morro sobe mais suave

# morros que dão caráter local: (x, y, amplitude m, sigma_x, sigma_y)
HILLS = [
    (620.0, 620.0, 10.0, 300.0, 240.0),     # morro florestado a NE
    (700.0, 60.0, 6.0, 260.0, 300.0),       # espigão a leste
    (-740.0, 520.0, 5.0, 280.0, 240.0),     # ombreira a noroeste
    (420.0, -560.0, 7.0, 320.0, 260.0),     # serra ao sul
]


# alvo de cota no pino da casa 608, acima da avenida (Street View: 808-811 m)
PIN_RISE = 40.0

# a encosta também sobe ao longo do vale: sem esse termo as ruas paralelas à
# avenida (a própria Rua Florestal) ficariam planas como curva de nível -- e a
# Florestal é morro.
TILT = 0.35        # sobe para leste (o morro florestado do bairro)
TILT_LEN = 600.0   # metros em que o fator varia por TILT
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
    zero criava uma escarpa reta onde o corte acontecia.
    """
    return np.exp(-TILT * along(poly, X, Y) / TILT_LEN)


def calibrate(poly: np.ndarray, pin: tuple[float, float]) -> float:
    """Ajusta a escala do perfil para a casa 608 ficar ``PIN_RISE`` m acima."""
    global _PROFILE_SCALE
    d = float(np.min(np.hypot(poly[:, 0] - pin[0], poly[:, 1] - pin[1])))
    # nunca comprime a encosta num muro: a casa precisa de pelo menos ~190 m
    # de barranco para subir os 40 m
    h = float(np.interp(max(d, 190.0), PROFILE_D, PROFILE_H))
    f = float(tilt_factor(poly, np.array(pin[0]), np.array(pin[1])))
    _PROFILE_SCALE = max(0.2, PIN_RISE / max(h * f, 1e-6))
    return d


def base_height(X: np.ndarray, Y: np.ndarray, rng: np.random.Generator,
                poly: np.ndarray, pin: tuple[float, float]) -> np.ndarray:
    D, SD = valley_field(poly, pin)

    g = np.interp(D, PROFILE_D, PROFILE_H) * _PROFILE_SCALE * tilt_factor(poly, X, Y)

    h = g.copy()

    for cx, cy, amp, sx, sy in HILLS:
        h = h + amp * np.exp(-(((X - cx) / sx) ** 2 + ((Y - cy) / sy) ** 2))

    # espigões e grotas: a encosta ganha relevo de detalhe longe do vale
    t = np.clip(D / 600.0, 0.0, 1.0)
    spur = fbm(C.RES, rng, octaves=3, base_cell=240) - 0.5
    h = h * (1.0 + 0.22 * spur * t)
    h = h + (fbm(C.RES, rng, octaves=3, base_cell=300) - 0.5) * (2.0 + 4.0 * t)
    h = h + (ridged(C.RES, rng, octaves=3, base_cell=520) - 0.55) * (2.5 + 7.0 * t)

    # fundo de vale aplainado junto à avenida
    floor = 1.0 - smoothstep(0.0, 55.0, D)
    h = h * (1.0 - 0.9 * floor) + 0.9 * floor * 0.8

    return np.clip(h, 0.0, min(C.MAX_HEIGHT - 20.0, 88.0))


def elevation_at(x: float, y: float, h: np.ndarray) -> float:
    ix = int(np.clip(round((x + C.WORLD / 2.0) / C.SQ), 0, C.RES - 1))
    iy = int(np.clip(round((y + C.WORLD / 2.0) / C.SQ), 0, C.RES - 1))
    return float(h[iy, ix])


def slope(h: np.ndarray) -> np.ndarray:
    gx, gy = np.gradient(h, C.SQ)
    return np.hypot(gx, gy)
