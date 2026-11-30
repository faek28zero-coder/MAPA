"""Render em perspectiva (ray marching) do heightmap, para prévia do mapa."""
from __future__ import annotations

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.ndimage import map_coordinates

from . import config as C

FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
FONT_R = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def _sample(heights: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
    fx = (x + C.WORLD / 2.0) / C.SQ
    fy = (y + C.WORLD / 2.0) / C.SQ
    return map_coordinates(heights, [fy, fx], order=1, mode="nearest")


def render(heights: np.ndarray, materials: np.ndarray,
           cam: tuple[float, float, float], target: tuple[float, float, float],
           width: int = 1280, height: int = 720, fov: float = 58.0,
           sun: tuple[float, float, float] = (-0.55, 0.45, 0.70),
           houses: list[dict] | None = None,
           trees: list[tuple[float, float]] | None = None,
           house_colors: dict | None = None) -> Image.Image:
    W, H = width, height
    eye = np.array(cam, dtype=np.float64)
    look = np.array(target, dtype=np.float64)
    f = look - eye
    f /= np.linalg.norm(f)
    right = np.cross(f, np.array([0.0, 0.0, 1.0]))
    right /= np.linalg.norm(right)
    up = np.cross(right, f)

    tanf = np.tan(np.radians(fov) / 2.0)
    aspect = W / H
    u = (2.0 * (np.arange(W) + 0.5) / W - 1.0) * tanf * aspect
    v = (1.0 - 2.0 * (np.arange(H) + 0.5) / H) * tanf
    uu, vv = np.meshgrid(u, v)
    dirs = (f[None, None, :] + uu[..., None] * right[None, None, :]
            + vv[..., None] * up[None, None, :])
    dirs /= np.linalg.norm(dirs, axis=2, keepdims=True)

    t_near, t_far, steps = 20.0, 3400.0, 300
    ts = np.linspace(t_near, t_far, steps)
    hit_t = np.full((H, W), np.nan)
    prev_t = np.zeros((H, W))

    for t in ts:
        px = eye[0] + dirs[:, :, 0] * t
        py = eye[1] + dirs[:, :, 1] * t
        pz = eye[2] + dirs[:, :, 2] * t
        h = _sample(heights, px, py)
        above = pz > h
        newly = above == False  # noqa: E712  (atingiu o terreno)
        newly &= np.isnan(hit_t)
        if newly.any():
            hit_t[newly] = t
        prev_t = np.where(np.isnan(hit_t), t, prev_t)

    # refinamento por bisseção
    lo = np.where(np.isnan(hit_t), t_far, hit_t) - (t_far - t_near) / steps
    hi = np.where(np.isnan(hit_t), t_far, hit_t)
    for _ in range(6):
        mid = (lo + hi) / 2.0
        px = eye[0] + dirs[:, :, 0] * mid
        py = eye[1] + dirs[:, :, 1] * mid
        pz = eye[2] + dirs[:, :, 2] * mid
        inside = pz <= _sample(heights, px, py)
        hi = np.where(inside, mid, hi)
        lo = np.where(inside, lo, mid)
    hit = np.where(np.isnan(hit_t), np.nan, (lo + hi) / 2.0)

    valid = ~np.isnan(hit)
    t = np.where(valid, hit, t_far)
    hx = eye[0] + dirs[:, :, 0] * t
    hy = eye[1] + dirs[:, :, 1] * t
    hz = eye[2] + dirs[:, :, 2] * t

    # normal pelo gradiente do terreno
    e = 2.0
    dzdx = (_sample(heights, hx + e, hy) - _sample(heights, hx - e, hy)) / (2 * e)
    dzdy = (_sample(heights, hx, hy + e) - _sample(heights, hx, hy - e)) / (2 * e)
    nrm = np.stack([-dzdx, -dzdy, np.ones_like(dzdx)], axis=2)
    nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)

    ldir = np.array(sun, dtype=np.float64)
    ldir /= np.linalg.norm(ldir)
    lambert = np.clip((nrm * ldir[None, None, :]).sum(axis=2), 0.0, 1.0)
    light = 0.32 + 0.85 * lambert

    # cor pelo material do terreno
    fx = np.clip(((hx + C.WORLD / 2) / C.SQ).astype(int), 0, C.RES - 1)
    fy = np.clip(((hy + C.WORLD / 2) / C.SQ).astype(int), 0, C.RES - 1)
    mat = materials[fy, fx]
    cols = np.array([m[1] for m in C.MATERIALS], dtype=np.float64) / 255.0
    rgb = cols[mat] * light[..., None]

    # névoa atmosférica por distância
    dist = np.where(valid, t, t_far)
    fog = np.clip((dist - 500.0) / 2600.0, 0.0, 0.82)[..., None]
    sky_top = np.array([0.42, 0.60, 0.80])
    sky_bot = np.array([0.80, 0.85, 0.88])
    grad = np.clip((np.arange(H)[:, None] / H), 0, 1)[..., None]
    sky = sky_top * (1 - grad) + sky_bot * grad
    out = rgb * (1 - fog) + sky * fog
    out = np.where(valid[..., None], out, sky)

    # micro-textura (grama/terra) para o terreno não ficar chapado
    rng = np.random.default_rng(7)
    tex = rng.random((256, 256)).astype(np.float32)
    nz = map_coordinates(tex, [(hy / 7.0) % 256.0, (hx / 7.0) % 256.0],
                         order=1, mode="grid-wrap")
    detail = np.clip(1.0 - np.where(valid, t, 0.0) / 1100.0, 0.0, 1.0)
    amp = (0.16 * detail)[..., None]
    out = np.where(valid[..., None], out * (1.0 + (nz[..., None] - 0.5) * 2 * amp), out)

    # realce de altitude
    hn = np.clip(hz / 140.0, 0, 1.4)[..., None]
    out = np.clip(out * (0.92 + 0.18 * hn), 0, 1)
    # saturação leve
    mean = out.mean(axis=2, keepdims=True)
    out = np.clip(mean + (out - mean) * 1.12, 0, 1)

    img = Image.fromarray((out ** (1 / 1.05) * 255).astype(np.uint8))

    if houses or trees:
        img = _splat(img, t, eye, right, up, f, tanf,
                     houses or [], trees or [], house_colors or {})
    return img


def _project(P, eye, right, up, f, tanf, W, H):
    rel = np.asarray(P, dtype=np.float64) - eye
    dist = float(np.linalg.norm(rel))
    if dist < 1.0:
        return None
    d = rel / dist
    zc = float(d @ f)
    if zc <= 0.05:
        return None
    nu = float(d @ right) / (zc * tanf * (W / H))
    nv = float(d @ up) / (zc * tanf)
    px = (nu + 1.0) * 0.5 * W
    py = (1.0 - nv) * 0.5 * H
    return px, py, dist, zc


def _splat(img: Image.Image, depth: np.ndarray, eye, right, up, f, tanf,
           houses: list[dict], trees: list[tuple[float, float]],
           house_colors: dict) -> Image.Image:
    W, H = img.size
    draw = ImageDraw.Draw(img, "RGBA")
    focal = (H / 2.0) / tanf

    items = []
    for h in houses:
        col = house_colors.get(h.get("wall", ""), (215, 205, 190))
        items.append((h["x"], h["y"], h.get("top", 0.0), h, col, False))
    for x, y in trees:
        items.append((x, y, 0.0, None, (38, 62, 40), True))

    proj = []
    for x, y, z, h, col, is_tree in items:
        pr = _project((x, y, (z if z else 0.0) + 1.5), eye, right, up, f, tanf, W, H)
        if pr is None:
            continue
        px, py, dist, zc = pr
        if not (0 <= px < W and 0 <= py < H):
            continue
        ipx, ipy = int(px), int(py)
        if dist > depth[ipy, ipx] + 4.0:
            continue
        size = min(30.0, max(1.4, (h["w"] if h else 3.4) * focal / dist))
        proj.append((dist, px, py, size, col, is_tree, h))

    proj.sort(key=lambda t: -t[0])
    for dist, px, py, size, col, is_tree, h in proj:
        fade = 1.0 - min(0.75, max(0.0, (dist - 400.0) / 3000.0))
        c = tuple(int(v * (0.55 + 0.45 * fade)) for v in col[:3])
        if is_tree:
            ts = size * 1.5
            draw.ellipse([px - ts * 0.6, py - ts * 1.25,
                          px + ts * 0.6, py - ts * 0.05], fill=c + (245,))
        else:
            hgt = size * (0.75 if h["floors"] == 1 else 1.25)
            draw.rectangle([px - size / 2, py - hgt, px + size / 2, py],
                           fill=c + (245,))
            draw.rectangle([px - size / 2, py - hgt - size * 0.14,
                            px + size / 2, py - hgt], fill=(150, 84, 62, 245))
    return img


def compose(img: Image.Image, title: str, subtitle: str) -> Image.Image:
    W, H = img.size
    d = ImageDraw.Draw(img, "RGBA")
    band = int(H * 0.16)
    d.rectangle([0, H - band, W, H], fill=(10, 13, 18, 165))
    d.text((int(W * 0.035), H - band + int(band * 0.12)), title,
           font=ImageFont.truetype(FONT, int(H * 0.062)), fill=(255, 255, 255))
    d.text((int(W * 0.037), H - band + int(band * 0.62)), subtitle,
           font=ImageFont.truetype(FONT_R, int(H * 0.032)), fill=(196, 210, 222))
    return img
