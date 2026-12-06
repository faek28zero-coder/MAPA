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


# --- v15: rótulos que ACOMPANHAM o traçado da própria rua -----------------

_ABREV = {"Rua": "R.", "Avenida": "Av.", "Rodovia": "Rod."}


def _texto_rotulo(name: str) -> str:
    """Abrevia como o Google Maps faz ('R. Florestal', 'Av. Cardoso...')."""
    for inteira, abrev in _ABREV.items():
        if name.startswith(inteira + " "):
            return abrev + name[len(inteira):]
    return name


_MEAS_IMG = Image.new("RGB", (8, 8))
_MEAS = ImageDraw.Draw(_MEAS_IMG)


def _anchors_google() -> dict[str, list[np.ndarray]]:
    """Onde o Google Maps coloca cada rótulo (px da captura -> mundo).

    A captura traz o rótulo de cada rua DESENHADO SOBRE ELA; usando essas
    âncoras o nosso rótulo cai no mesmo lugar -- nunca atravessando outra
    rua (foi o erro apontado no teste da v14).
    """
    from . import refmap12 as R12

    out: dict[str, list[np.ndarray]] = {}
    for nm, (px, py) in R12.LABELS12:
        out.setdefault(nm, []).append(np.array(
            [(px - R12.ORIGIN[0]) * R12.PX_M,
             (R12.ORIGIN[1] - py) * R12.PX_M]))
    return out


def _arclen(pts: np.ndarray) -> np.ndarray:
    return np.concatenate([[0.0], np.cumsum(np.hypot(
        np.diff(pts[:, 0]), np.diff(pts[:, 1])))])


def _at_arc(pts: np.ndarray, cum: np.ndarray, s: float):
    i = int(np.clip(np.searchsorted(cum, s), 1, len(pts) - 1))
    t = (s - cum[i - 1]) / max(cum[i] - cum[i - 1], 1e-9)
    p = pts[i - 1] + (pts[i] - pts[i - 1]) * t
    tang = pts[i] - pts[i - 1]
    return p, math.atan2(tang[1], tang[0])


def _proj_arc(pts: np.ndarray, cum: np.ndarray, p: np.ndarray) -> float:
    """Arco s do ponto da via mais próximo de p."""
    best = (float("inf"), 0.0)
    for i in range(len(pts) - 1):
        a, b = pts[i], pts[i + 1]
        ab = b - a
        tt = float(np.clip(np.dot(p - a, ab) / max(np.dot(ab, ab), 1e-9), 0, 1))
        d = float(np.hypot(*(p - (a + tt * ab))))
        if d < best[0]:
            best = (d, float(cum[i] + tt * (cum[i + 1] - cum[i])))
    return best[1]


def plan_labels(label_roads, size: int) -> list[dict]:
    """Define onde cada nome de rua é escrito: AO LONGO da própria via.

    Cada segmento de exibição com nome recebe o rótulo na âncora que o
    Google Maps usa (mesmo nome, via mais próxima), com o texto ocupando
    o arco [s0, s1] (em metros ao longo da via).  Anti-colisão: se o arco
    de um rótulo encosta em outro, ele desliza pela rua.
    """
    anchors = _anchors_google()
    sc = size / C.WORLD
    cand: dict[str, list] = {}
    for r in label_roads:
        if not r.name or r.name.startswith("Rua s/n"):
            continue
        cand.setdefault(r.name, []).append(r)

    plans: list[dict] = []
    boxes: list[tuple[float, float, float, float]] = []

    def _corrente(rs) -> list[np.ndarray]:
        """Funde trechos consecutivos do mesmo nome (pontas encostadas)."""
        resto = [np.asarray(r.pts, float) for r in rs]
        correntes = []
        while resto:
            pts = resto.pop(0)
            cresceu = True
            while cresceu:
                cresceu = False
                for k, q in enumerate(resto):
                    if np.hypot(*(pts[-1] - q[0])) < 3.0:
                        pts = np.vstack([pts, q[1:]])
                    elif np.hypot(*(pts[0] - q[-1])) < 3.0:
                        pts = np.vstack([q[:-1], pts])
                    elif np.hypot(*(pts[-1] - q[-1])) < 3.0:
                        pts = np.vstack([pts, q[::-1][1:]])
                    elif np.hypot(*(pts[0] - q[0])) < 3.0:
                        pts = np.vstack([q[::-1][:-1], pts])
                    else:
                        continue
                    resto.pop(k)
                    cresceu = True
                    break
            correntes.append(pts)
        return correntes

    def _fit(pts, cum, s_mid, span, L):
        """Encosta o arco nas pontas e desliza se colidir com outro rótulo.

        s_mid = onde o CENTRO do texto deveria ficar; o texto ocupa
        [s0, s0+span] dentro de [6, L-6].
        """
        s0 = min(max(s_mid - span / 2, 6.0), max(L - span - 6.0, 6.0))
        melhor = s0
        for passo in (0.0, 15.0, -15.0, 30.0, -30.0, 60.0, -60.0):
            t0 = min(max(s0 + passo, 6.0), max(L - span - 6.0, 6.0))
            ps = [_at_arc(pts, cum, t0 + span * k)[0] for k in (0.0, 0.5, 1.0)]
            xs = [p[0] * sc for p in ps]
            ys = [p[1] * sc for p in ps]
            bx = (min(xs) - 30, min(ys) - 14, max(xs) + 30, max(ys) + 14)
            if not any(not (bx[2] < o[0] or bx[0] > o[2] or bx[3] < o[1]
                            or bx[1] > o[3]) for o in boxes):
                boxes.append(bx)
                return t0
        return melhor

    def _fonte_que_cabe(texto: str, L: float, big: bool):
        """Fonte cujo texto cabe no trecho (mín 8 px), como no Google."""
        base = 19 if big else 13
        for tam in range(base, 7, -1):
            fnt = font(tam)
            span = float(_MEAS.textlength(texto, font=fnt)) / sc
            if span <= 0.80 * L:
                return fnt, span
        return None, 0.0

    def _plan(pts, texto, big):
        cum = _arclen(pts)
        L = float(cum[-1])
        fnt, span = _fonte_que_cabe(texto, L, big)
        if fnt is None:
            return None
        return {"name": texto, "pts": pts, "cum": cum, "s0": 0.0,
                "s1": span, "big": big, "text": texto, "fnt": fnt,
                "fill": (255, 236, 170) if big else (255, 255, 255)}

    # nomes com âncora do Google: rótulo em cada âncora
    for nm, alist in anchors.items():
        rs = sorted(cand.get(nm, []), key=lambda r: -r.length)
        if not rs:
            continue
        big0 = rs[0].kind in ("avenida", "rodovia")
        texto = _texto_rotulo(nm).upper() if big0 else _texto_rotulo(nm)
        correntes = sorted(_corrente(rs), key=lambda p: -float(_arclen(p)[-1]))
        for a in alist:
            dists = [(float(np.hypot(p[:, 0] - a[0], p[:, 1] - a[1]).min()), i)
                     for i, p in enumerate(correntes)]
            _, i0 = min(dists)
            for k in [i0] + [j for j in range(len(correntes)) if j != i0]:
                p = _plan(correntes[k], texto, big0)
                if p is None:
                    continue
                s = _proj_arc(p["pts"], p["cum"], a)
                L = float(p["cum"][-1])
                span = p["s1"]
                s0 = _fit(p["pts"], p["cum"], s, span, L)
                # mesmo nome não se repete sobreposto na mesma corrente
                if any(q["name"] == texto and q["pts"] is p["pts"] and
                       not (q["s1"] < s0 or q["s0"] > s0 + span)
                       for q in plans):
                    continue
                p["s0"], p["s1"] = s0, s0 + span
                plans.append(p)
                break
    # nomes sem âncora: a corrente mais longa, no meio
    for nm, rs in cand.items():
        if nm in anchors:
            continue
        big0 = max(rs, key=lambda r: r.length).kind in ("avenida", "rodovia")
        texto = _texto_rotulo(nm).upper() if big0 else _texto_rotulo(nm)
        correntes = sorted(_corrente(rs), key=lambda p: -float(_arclen(p)[-1]))
        p = _plan(correntes[0], texto, big0)
        if p is None:
            continue
        L = float(p["cum"][-1])
        span = p["s1"]
        s0 = _fit(p["pts"], p["cum"], L / 2, span, L)
        p["s0"], p["s1"] = s0, s0 + span
        plans.append(p)
    return plans


def _curved_label(img: Image.Image, plan: dict, to_px) -> None:
    """Desenha o nome letra a letra, cada glifo girado pela tangente da via."""
    pts, cum = plan["pts"], plan["cum"]
    text, fnt = plan["text"], plan["fnt"]
    n = len(text)
    if n == 0 or plan["s1"] <= plan["s0"]:
        return
    widths = [_MEAS.textlength(ch, font=fnt) for ch in text]
    total = sum(widths)
    if total <= 0:
        return
    offs = (np.cumsum(widths) - np.asarray(widths) / 2.0) / total
    glyph_sz = int(fnt.size * 2 + 12)
    pad = glyph_sz // 2

    def _glyph(ch: str, halo: bool) -> Image.Image:
        g = Image.new("RGBA", (glyph_sz, glyph_sz), (0, 0, 0, 0))
        gd = ImageDraw.Draw(g)
        if halo:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    gd.text((pad + dx, pad + dy), ch, font=fnt,
                            fill=(24, 30, 38), anchor="mm")
        else:
            gd.text((pad, pad), ch, font=fnt, fill=plan["fill"], anchor="mm")
        return g

    # primeiro todos os halos, depois os glifos (halo não apaga vizinho)
    for halo in (True, False):
        for ch, f in zip(text, offs):
            s = plan["s0"] + (plan["s1"] - plan["s0"]) * float(f)
            p, ang = _at_arc(pts, cum, s)
            a = math.degrees(ang)
            if a > 90.0:
                a -= 180.0
            if a < -90.0:
                a += 180.0
            g = _glyph(ch, halo).rotate(a, resample=Image.BICUBIC)
            x, y = to_px(p[0], p[1])
            img.paste(g, (int(x - pad), int(y - pad)), g)


def compose(img: Image.Image, roads: list[Road],
            casa: tuple[float, float, float],
            spawn: tuple[float, float], header: bool = True,
            labels: bool = True, label_roads: list[Road] | None = None) -> Image.Image:
    size = img.size[0]
    s = size / C.WORLD
    d = ImageDraw.Draw(img)

    def to_px(x: float, y: float) -> tuple[float, float]:
        return (x + C.WORLD / 2) * s, (C.WORLD / 2 - y) * s

    # nomes das ruas: letra a letra, acompanhando o traçado de CADA rua
    # (v15: âncoras do próprio Google Maps + trechos de exibição, um nome
    # nunca mais cai sobre a rua vizinha)
    if labels:
        segs = label_roads if label_roads is not None else roads
        for plan in plan_labels(segs, size):
            _curved_label(img, plan, to_px)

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
    for plan in plan_labels(roads, width):
        p_mid, ang = _at_arc(plan["pts"], plan["cum"], (plan["s0"] + plan["s1"]) / 2)
        x, y = tr(p_mid[0], p_mid[1])
        a = -math.degrees(ang)
        if a > 90.0:
            a -= 180.0
        if a < -90.0:
            a += 180.0
        size = plan["fnt"].size
        fill = "#ffe08a" if plan["big"] else "#e8eef2"
        parts.append(f'<text x="{x:.0f}" y="{y:.0f}" font-size="{size}" '
                     f'fill="{fill}" text-anchor="middle" '
                     f'paint-order="stroke" stroke="#12161c" stroke-width="4" '
                     f'transform="rotate({a:.1f} {x:.0f} {y:.0f})">'
                     f'{plan["name"]}</text>')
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
