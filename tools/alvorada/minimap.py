"""Imagem do mapa do level (fundo do GPS e do minimapa).

O BeamNG mostra, no GPS do carro e no mapa do menu, a imagem apontada por
``minimapImage`` do TerrainBlock (e por ``minimap`` no info.json).  Sem ela o
fundo e branco e so aparecem as vias que o grafo de navegacao desenha.

Aqui a imagem e gerada do proprio terreno: hipsometria + sombreamento, casas,
arvores e as ruas em faixas com contorno -- a mesma planta do bairro que vai
em docs/mapa_alvorada.png, mas norte-para-cima e sem textos.
"""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw

from . import config as C
from . import preview


def render(heights: np.ndarray, materials: np.ndarray, roads, houses,
           trees, size: int = 2048) -> Image.Image:
    """Mapa norte-para-cima, 1 px ~ 1 m, pronto para o GPS."""
    img = preview.render(heights, materials, [], [], size=size).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")
    s = size / C.WORLD

    def px(x: float, y: float) -> tuple[float, float]:
        return (x + C.WORLD / 2.0) * s, (C.WORLD / 2.0 - y) * s

    # casas e quintais: mancha clara para o tecido urbano aparecer no mapa
    block = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(block)
    for h in houses:
        w = max(2.2, h["w"] * s)
        dp = max(2.2, h["d"] * s)
        x, y = px(h["x"], h["y"])
        bd.rectangle([x - w / 2, y - dp / 2, x + w / 2, y + dp / 2],
                     fill=(226, 214, 198, 235), outline=(120, 108, 96, 255))
    img = Image.alpha_composite(img.convert("RGBA"), block).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")

    for x, y in trees:
        cx, cy = px(x, y)
        d.ellipse([cx - 1.6, cy - 1.6, cx + 1.6, cy + 1.6], fill=(36, 62, 30, 210))

    # ruas: contorno escuro + faixa de asfalto (avenidas mais largas e claras)
    order = sorted(roads, key=lambda r: (r.kind in ("avenida", "rodovia"), r.half_width))
    for road in order:
        pts = [px(float(x), float(y)) for x, y in road.pts]
        if len(pts) < 2:
            continue
        big = road.kind in ("avenida", "rodovia")
        w = max(2.0, road.half_width * 2.0 * s)
        d.line(pts, fill=(28, 30, 34, 255), width=int(round(w + 2.4)), joint="curve")
        fill = (196, 190, 176, 255) if big else (150, 148, 144, 255)
        d.line(pts, fill=fill, width=int(round(w)), joint="curve")

    # avenidas ganham eixo claro (leitura rapida no GPS)
    for road in order:
        if road.kind not in ("avenida", "rodovia"):
            continue
        pts = [px(float(x), float(y)) for x, y in road.pts]
        if len(pts) < 2:
            continue
        d.line(pts, fill=(236, 226, 190, 255), width=1)
    return img


def write(path, heights, materials, roads, houses, trees, size: int = 2048) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    render(heights, materials, roads, houses, trees, size=size).save(
        path, format="PNG", optimize=True)
