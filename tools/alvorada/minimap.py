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
from scipy.ndimage import binary_fill_holes, binary_dilation, distance_transform_edt

from . import config as C
from . import preview

# captura do Google Maps usada como base do mapa (mesmo enquadramento do mundo)
CAPTURE = None            # caminho opcional; build.py aponta para data/base_maps.jpg


def _limpa_poi(src: Image.Image) -> Image.Image:
    """Apaga os símbolos/textos de POI do Google (azuis) da captura.

    O ícone de "casa" de um PONTO COMERCIAL (Romanelli Peças) vinha embutido
    no fundo do minimapa e era lido como a casa nº 608 -- que não é ali.
    Os nomes de rua (cinza) são preservados; o azul forte só existe em POI.
    """
    a = np.asarray(src.convert("RGB")).copy()
    r, g, b = a[..., 0].astype(int), a[..., 1].astype(int), a[..., 2].astype(int)
    # POI do Google = cor saturada (azul 66,133,244; roxo 183,102,255; etc.)
    # o mapa-base é todo acinzentado/creme (saturação < 60)
    sat = np.maximum(np.maximum(r, g), b) - np.minimum(np.minimum(r, g), b)
    m = sat > 70
    if not m.any():
        return src
    m = binary_fill_holes(binary_dilation(m, iterations=3))
    ind = distance_transform_edt(m, return_distances=False, return_indices=True)
    out = np.where(m[..., None], a[tuple(ind)], a)
    return Image.fromarray(out)


def _capture_layer(size: int) -> Image.Image | None:
    """Base do mapa: a própria captura do Google Maps, no lugar certo do mundo.

    Devolve RGBA com alfa só na área coberta pela captura (fora dela o mapa
    continua sendo o relevo modelado).
    """
    from pathlib import Path

    from PIL import ImageFilter

    from . import refmap12 as R12

    path = Path(CAPTURE) if CAPTURE else \
        Path(__file__).with_name("data") / "base_maps.jpg"
    if not path.exists():
        return None
    src = _limpa_poi(Image.open(path).convert("RGB"))
    # limpa os widgets do Google antes de reprojetar (miniatura e logotipo)
    from PIL import ImageDraw
    sw, sh = src.size
    wd = ImageDraw.Draw(src)
    wd.rectangle([0, int(sh * 0.92), int(sw * 0.075), sh], fill=(248, 244, 244))
    wd.rectangle([int(sw * 0.64), int(sh * 0.93), sw, sh], fill=(248, 244, 244))
    w = size / C.WORLD                  # px de tela por metro
    k = 1.0 / (w * R12.PX_M)            # tela -> px da captura
    cX, cY = R12.CENTRO
    ox, oy = R12.ORIGIN
    a = k
    c = ox + (cX - C.WORLD / 2.0) / R12.PX_M
    f = oy - (C.WORLD / 2.0 + cY) / R12.PX_M
    data = (a, 0.0, c, 0.0, a, f)

    img = src.transform((size, size), Image.AFFINE, data, resample=Image.BICUBIC)
    white = Image.new("L", src.size, 255)
    mask = white.transform((size, size), Image.AFFINE, data, resample=Image.BILINEAR)
    mask = mask.filter(ImageFilter.GaussianBlur(2))
    img.putalpha(mask)
    return img


def render(heights: np.ndarray, materials: np.ndarray, roads, houses,
           trees, size: int = 2048, base: bool = True,
           casa=None, spawn=None) -> Image.Image:
    """Mapa norte-para-cima, 1 px ~ 1 m, pronto para o GPS."""
    img = preview.render(heights, materials, [], [], size=size).convert("RGB")
    s = size / C.WORLD
    capt = _capture_layer(size) if base else None
    if capt is not None:
        # a captura cobre só o bairro; fora dela fica o relevo modelado
        img = Image.alpha_composite(img.convert("RGBA"), capt).convert("RGB")
    d = ImageDraw.Draw(img, "RGBA")

    def px(x: float, y: float) -> tuple[float, float]:
        return (x + C.WORLD / 2.0) * s, (C.WORLD / 2.0 - y) * s

    # casas e quintais: mancha clara para o tecido urbano aparecer no mapa
    # (com a captura do Google como base isso já está desenhado -- não repete)
    block = Image.new("RGBA", img.size, (0, 0, 0, 0))
    bd = ImageDraw.Draw(block)
    for h in houses:
        w = max(2.2, h["w"] * s)
        dp = max(2.2, h["d"] * s)
        x, y = px(h["x"], h["y"])
        bd.rectangle([x - w / 2, y - dp / 2, x + w / 2, y + dp / 2],
                     fill=(226, 214, 198, 235), outline=(120, 108, 96, 255))
    if capt is None:
        img = Image.alpha_composite(img.convert("RGBA"), block).convert("RGB")
        d = ImageDraw.Draw(img, "RGBA")
        for x, y in trees:
            cx, cy = px(x, y)
            d.ellipse([cx - 1.6, cy - 1.6, cx + 1.6, cy + 1.6], fill=(36, 62, 30, 210))
    else:
        # malha dirigível por cima da captura: linha fina, só para orientar
        for road in roads:
            pts = [px(float(x), float(y)) for x, y in road.pts]
            if len(pts) < 2:
                continue
            d.line(pts, fill=(214, 96, 40, 120), width=2, joint="curve")

    # v15: a casa nº 608 e o spawn marcados NO LUGAR CERTO (igual ao
    # preview) -- o símbolo de POI do Google não é a casa 608.
    if casa is not None:
        cx, cy = px(casa[0], casa[1])
        d.ellipse([cx - 14, cy - 14, cx + 14, cy + 14],
                  outline=(255, 90, 60, 255), width=5)
    if spawn is not None:
        cx, cy = px(spawn[0], spawn[1])
        d.polygon([(cx, cy - 20), (cx - 15, cy + 11), (cx + 15, cy + 11)],
                  fill=(80, 220, 140, 255), outline=(20, 60, 40, 255))
    return img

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


def write(path, heights, materials, roads, houses, trees, size: int = 2048,
          casa=None, spawn=None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    render(heights, materials, roads, houses, trees, size=size,
           casa=casa, spawn=spawn).save(
        path, format="PNG", optimize=True)
