"""Imagens de divulgação: relevo sombreado + malha viária + SVG das ruas."""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from . import config as C
from .roads import Road

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def font(size: int, bold: bool = True) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(FONT if bold else FONT_R, size)


def hillshade(heights: np.ndarray, az: float = 315.0, alt: float = 33.0) -> np.ndarray:
    gy, gx = np.gradient(heights, C.SQ)
    sl = np.pi / 2.0 - np.arctan(np.hypot(gx, gy))
    aspect = np.arctan2(-gx, gy)
    az_r = math.radians(360.0 - az + 90.0)
    alt_r = math.radians(alt)
    hs = (np.sin(alt_r) * np.sin(sl) +
          np.cos(alt_r) * np.cos(sl) * np.cos(az_r - aspect))
    return np.clip(hs, 0.0, 1.0)


def render(heights: np.ndarray, materials: np.ndarray,
           houses: list[dict], trees: list[tuple[float, float]],
           size: int = 1024) -> Image.Image:
    hs = hillshade(heights, az=318.0, alt=27.0)

    # rampa hipsom\u00e9trica: baixada verde-escura -> encosta oliva -> topo bege
    lo = float(np.percentile(heights, 2.0))
    hi = float(np.percentile(heights, 99.5))
    hz = np.clip((heights - lo) / max(hi - lo, 1e-3), 0.0, 1.0)[..., None]
    c_low = np.array([0.27, 0.36, 0.21], dtype=np.float32)
    c_mid = np.array([0.42, 0.46, 0.25], dtype=np.float32)
    c_high = np.array([0.66, 0.60, 0.42], dtype=np.float32)
    rgb = np.where(hz < 0.5, c_low + (c_mid - c_low) * (hz * 2.0),
                   c_mid + (c_high - c_mid) * ((hz - 0.5) * 2.0))

    # materiais de superf\u00edcie por cima
    over = {
        C.MAT_ASFALTO: (0.15, 0.16, 0.18),
        C.MAT_CALCADA: (0.56, 0.54, 0.50),
        C.MAT_TERRA: (0.42, 0.31, 0.21),
        C.MAT_ROCHA: (0.47, 0.45, 0.43),
    }
    for idx, col in over.items():
        m = materials == idx
        rgb[m] = col

    shade = (0.45 + 0.95 * hs)[..., None]
    rgb = np.clip(rgb * shade, 0, 1)
    img = Image.fromarray((rgb[::-1] * 255).astype(np.uint8))
    img = img.resize((size, size), Image.LANCZOS)

    d = ImageDraw.Draw(img)
    s = size / C.WORLD

    def to_px(x: float, y: float) -> tuple[float, float]:
        return (x + C.WORLD / 2) * s, (C.WORLD / 2 - y) * s

    for h in houses:
        w = max(2.4, h["w"] * s)
        dpt = max(2.4, h["d"] * s)
        px, py = to_px(h["x"], h["y"])
        d.rectangle([px - w / 2, py - dpt / 2, px + w / 2, py + dpt / 2],
                    fill=(214, 200, 184), outline=(120, 108, 96))
    for x, y in trees:
        px, py = to_px(x, y)
        d.ellipse([px - 1.3, py - 1.3, px + 1.3, py + 1.3], fill=(28, 48, 22))
    return img


def _label(draw: ImageDraw.ImageDraw, xy: tuple[float, float], text: str,
           fnt: ImageFont.FreeTypeFont, fill=(255, 255, 255),
           halo=(24, 30, 38), anchor: str = "mm") -> None:
    x, y = xy
    for dx in (-1, 0, 1):
        for dy in (-1, 0, 1):
            draw.text((x + dx, y + dy), text, font=fnt, fill=halo, anchor=anchor)
    draw.text((x, y), text, font=fnt, fill=fill, anchor=anchor)


def compose(img: Image.Image, roads: list[Road],
            casa: tuple[float, float, float],
            spawn: tuple[float, float], header: bool = True,
            labels: bool = True) -> Image.Image:
    size = img.size[0]
    s = size / C.WORLD
    d = ImageDraw.Draw(img)

    def to_px(x: float, y: float) -> tuple[float, float]:
        return (x + C.WORLD / 2) * s, (C.WORLD / 2 - y) * s

    # nomes das ruas (só as vias que têm nome real no mapa)
    label_pos: list[tuple[float, float]] = []
    used: set[str] = set()
    cand = [r for r in roads if not r.name.startswith("Rua s/n")]
    cand.sort(key=lambda r: (r.kind not in ("avenida", "rodovia"), -r.length))
    for road in cand:
        if not labels:
            break
        if road.name in used:
            continue
        pts = road.pts
        placed = False
        step = max(1, len(pts) // 5)
        for k in range(step, len(pts) - step + 1, step):
            px, py = to_px(*pts[k])
            if not (40 < px < size - 40 and 130 < py < size - 46):
                continue
            if any((px - lx) ** 2 + (py - ly) ** 2 < 92 ** 2 for lx, ly in label_pos):
                continue
            label_pos.append((px, py))
            big = road.kind in ("avenida", "rodovia")
            _label(d, (px, py), road.name.upper() if big else road.name,
                   font(19 if big else 13),
                   fill=(255, 236, 170) if big else (255, 255, 255))
            used.add(road.name)
            placed = True
            break
        if placed:
            continue

    px, py = to_px(casa[0], casa[1])
    d.ellipse([px - 7, py - 7, px + 7, py + 7], outline=(255, 90, 60), width=3)
    _label(d, (px, py - 20), "Casa n\u00ba 608", font(17), fill=(255, 190, 170))

    px, py = to_px(*spawn)
    d.polygon([(px, py - 12), (px - 9, py + 6), (px + 9, py + 6)], fill=(80, 220, 140))

    # cabeçalho
    if not header:
        return img
    d.rectangle([0, 0, size, 96], fill=(16, 20, 26))
    d.text((28, 22), "ALVORADA \u2014 SABAR\u00c1 / MG", font=font(38),
           fill=(255, 255, 255))
    d.text((30, 66), "tra\u00e7ado real do bairro \u00b7 Av. Cardoso \u00b7 Rua Florestal "
           "\u00b7 casa n\u00ba 608", font=font(17, False), fill=(170, 190, 205))

    # rosa dos ventos + escala
    bx, by = size - 74, 168
    d.polygon([(bx, by - 34), (bx - 12, by + 10), (bx, by + 2), (bx + 12, by + 10)],
              fill=(255, 255, 255))
    d.text((bx, by + 22), "N", font=font(20), fill=(255, 255, 255), anchor="mm")

    bar = 200
    x0, y0 = 30, size - 44
    d.rectangle([x0, y0, x0 + bar, y0 + 8], fill=(255, 255, 255))
    d.rectangle([x0, y0, x0 + bar // 2, y0 + 8], fill=(20, 20, 20))
    d.rectangle([x0, y0, x0 + bar, y0 + 8], outline=(255, 255, 255))
    d.text((x0 + bar + 12, y0 - 2), f"{bar / s:.0f} m", font=font(16, False),
           fill=(255, 255, 255))
    d.text((x0, y0 - 26), "PR\u00c9VIA \u2014 placa do bairro 2,05 km \u00d7 2,05 km",
           font=font(14, False), fill=(235, 235, 235))
    return img


def level_preview(img: Image.Image, spawn: tuple[float, float],
                  out=(1280, 720)) -> Image.Image:
    """Recorta a planta em 16:9, centrada no bairro, e assina a imagem."""
    w, h = out
    size = img.size[0]
    s = size / C.WORLD
    cx = (spawn[0] - 140.0 + C.WORLD / 2) * s
    cy = (C.WORLD / 2 - spawn[1] + 150.0) * s
    cw = size
    ch = int(cw * h / w)
    y0 = int(min(max(cy - ch / 2, 0), size - ch))
    crop = img.crop((0, y0, size, y0 + ch)).resize((w, h), Image.LANCZOS)

    d = ImageDraw.Draw(crop)
    band = 96
    d.rectangle([0, h - band, w, h], fill=(12, 15, 20))
    d.text((36, h - band + 16), "ALVORADA \u2014 SABAR\u00c1 / MG", font=font(40),
           fill=(255, 255, 255))
    d.text((38, h - band + 60),
           "tra\u00e7ado real do bairro \u00b7 Av. Cardoso no vale \u00b7 "
           "Rua Florestal sobe o morro at\u00e9 a casa n\u00ba 608",
           font=font(19, False), fill=(168, 188, 204))
    return crop


def write_svg(path: Path, roads: list[Road], houses: list[dict],
              casa: tuple[float, float, float], spawn: tuple[float, float],
              width: int = 1800) -> None:
    W = C.WORLD
    s = width / W

    def tr(x: float, y: float) -> tuple[float, float]:
        return (x + W / 2) * s, (W / 2 - y) * s

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{width + 90}" viewBox="0 0 {width} {width + 90}" '
        f'font-family="DejaVu Sans, Arial, sans-serif">',
        '<rect width="100%" height="100%" fill="#12161c"/>',
        f'<rect y="70" width="{width}" height="{width}" fill="#20261f"/>',
        f'<g transform="translate(0,70)">',
    ]
    for h in houses:
        x, y = tr(h["x"], h["y"])
        parts.append(
            f'<rect x="{x - h["w"] * s / 2:.1f}" y="{y - h["d"] * s / 2:.1f}" '
            f'width="{h["w"] * s:.1f}" height="{h["d"] * s:.1f}" fill="#8d8375" '
            f'transform="rotate({-math.degrees(h["ang"]):.1f} {x:.1f} {y:.1f})"/>')
    for r in roads:
        pts = " ".join(f"{tr(x, y)[0]:.1f},{tr(x, y)[1]:.1f}" for x, y in r.pts)
        w = 9 if r.kind == "avenida" else (26 if r.kind == "praca" else 5)
        col = "#c8a24a" if r.kind == "avenida" else ("#5f7a52" if r.kind == "praca" else "#cfd6dc")
        parts.append(f'<polyline points="{pts}" fill="none" stroke="{col}" '
                     f'stroke-width="{w}" stroke-linecap="round" opacity="0.95"/>')
    for r in roads:
        if r.kind == "praca":
            continue
        k = len(r.pts) // 2
        x, y = tr(*r.pts[k])
        size = 26 if r.kind == "avenida" else 17
        fill = "#ffe08a" if r.kind == "avenida" else "#e8eef2"
        parts.append(f'<text x="{x:.0f}" y="{y:.0f}" font-size="{size}" '
                     f'fill="{fill}" text-anchor="middle" '
                     f'paint-order="stroke" stroke="#12161c" stroke-width="4">'
                     f'{r.name}</text>')
    cx, cy = tr(casa[0], casa[1])
    sx, sy = tr(*spawn)
    parts.append(f'<circle cx="{cx:.0f}" cy="{cy:.0f}" r="11" fill="none" '
                 f'stroke="#ff5a3c" stroke-width="4"/>')
    parts.append(f'<text x="{cx:.0f}" y="{cy - 20:.0f}" font-size="20" fill="#ffb4a2" '
                 f'text-anchor="middle" paint-order="stroke" stroke="#12161c" '
                 f'stroke-width="4">Casa n\u00ba 608</text>')
    parts.append(f'<circle cx="{sx:.0f}" cy="{sy:.0f}" r="8" fill="#50dc8c"/>')
    parts.append("</g>")
    parts.append(f'<text x="24" y="46" font-size="34" fill="#ffffff">'
                 f'Alvorada \u2014 Sabar\u00e1 / MG</text>')
    parts.append(f'<text x="{width - 24}" y="46" font-size="18" fill="#9fb3c4" '
                 f'text-anchor="end">malha vi\u00e1ria \u00b7 {W:.0f} m \u00d7 {W:.0f} m</text>')
    parts.append("</svg>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(parts), encoding="utf-8")
