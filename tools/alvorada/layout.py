"""Traçado do bairro: avenida de fundo de vale + malha de encosta."""
from __future__ import annotations

import math

import numpy as np

from . import contours
from .roads import Road

# Avenida Cardoso: acompanha o fundo do vale (a cota mais baixa do bairro).
AVE = Road("Avenida Cardoso", 7.5, "avenida",
           [(-2, -960), (10, -860), (-14, -660), (18, -470), (-20, -280),
            (22, -90), (-24, 110), (26, 320), (-18, 520), (14, 720),
            (-10, 900), (2, 960)])

# Rua Florestal: sobe em zigue-zague a partir da avenida até a casa nº 608.
FLORESTAL = Road("Rua Florestal", 4.5, "rua",
                 [(-12, -30), (-38, -128), (-78, -86), (-112, -196),
                  (-150, -140), (-172, -250), (-200, -206)])

# Campo de várzea / pracinha no fundo do vale.
PRACA = Road("Campo do Alvorada", 30.0, "praca", [(30, -630), (56, -630)])


def valley_grid() -> list[Road]:
    """Quadras planas da várzea, acompanhando a avenida."""
    roads: list[Road] = []
    for d, name in ((-62.0, "Rua do C\u00f3rrego"), (66.0, "Rua da V\u00e1rzea")):
        ctrl = [(d + 10.0 * math.sin(y / 280.0 + d), float(y))
                for y in range(-890, 891, 90)]
        roads.append(Road(name, 5.0, "rua", ctrl))
    for i, y0 in enumerate((-860, -600, -330, -60, 210, 480, 750)):
        yy = float(y0)
        ctrl = [(-108.0, yy), (-40.0, yy + 14.0), (40.0, yy - 10.0), (112.0, yy + 8.0)]
        roads.append(Road(f"Travessa da V\u00e1rzea {i + 1}", 4.0, "rua", ctrl))
    return roads


def network(base: np.ndarray) -> list[Road]:
    """Malha completa do bairro."""
    AVE.sample()
    FLORESTAL.sample()
    PRACA.sample()
    extra = valley_grid()
    for r in extra:
        r.sample()
    roads = contours.build_network(base, AVE, FLORESTAL, PRACA)
    roads.extend(extra)
    for r in roads:
        if r.pts is None:
            r.sample()
    return roads


def casa_608(florestal: Road = FLORESTAL) -> tuple[float, float, float]:
    """Posição da casa nº 608: (x, y, rumo em radianos)."""
    x, y = florestal.pts[-1]
    px, py = florestal.pts[-16]
    ang = math.atan2(y - py, x - px)
    side = florestal.half_width + 7.5
    return (float(x + math.sin(ang) * side), float(y - math.cos(ang) * side), ang)
