"""Traçado das ruas a partir da captura LIMPA do Google Maps (image-12).

A ``image-10`` era a mesma região, mas com os rótulos por cima das ruas e o
enquadramento apertado; a captura nova (``image-12``) é maior, sem sobreposição
de texto e com as quadras desenhadas -- dá para vetorizar a malha inteira.

As duas capturas estão no **mesmo zoom e mesma orientação** (verificado pelos
ícones de POI: a distância entre o ícone da Romanelli e o da casa, e a posição
do pino roxo, dão o mesmo deslocamento de +336/-162 px).  Então o mundo já
calibrado (0,70 m/px, rotação -25,88°, centro da malha) continua valendo: basta
trocar a origem de pixels, e a casa nº 608 e o relevo seguem no mesmo lugar.

Uso:
    python -m alvorada.refmap12 --image ../uploads/image-12.png
"""
from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from . import refmap as R

PX_M = 0.70

# moldura da captura nova no mesmo sistema de pixels da captura antiga
# A captura é Google Maps padrão: NORTE PARA CIMA.  A versão anterior girava
# o mundo para deixar a avenida na horizontal -- isso desalinhava o mapa do
# print de referência.  Agora rotação zero: o mundo é o print, 1:1.
ORIGIN = (1003.5, 527.0)      # centro da captura = origem do mundo
THETA = 0.0
CENTRO = (0.0, 0.0)
CASA608_PX = (1536.5, 324.5)  # símbolo de "Casa" na Rua Florestal

# rótulos lidos na captura nova (coordenadas em px da própria imagem)
LABELS12: list[tuple[str, tuple[float, float]]] = [
    ("Rua Cel. Vargas", (297, 113)),
    ("Rodovia MG-05", (403, 154)),
    ("Rodovia MG-05", (70, 233)),
    ("Rua Frei Leopoldo", (100, 275)),
    ("Rua Carlos Chagas", (531, 96)),
    ("Rua Nanã Kubitscheck Soares", (576, 147)),
    ("Rua Baldim", (947, 51)),
    ("Rua Açucena", (844, 224)),
    ("Avenida Cardoso de Menezes", (1171, 243)),
    ("Avenida Cardoso de Menezes", (544, 525)),
    ("Rua Elói Mendes", (1388, 160)),
    ("Rua Campanhã", (1337, 275)),
    ("Rua Jaboticatubas", (1708, 294)),
    ("Rua Faria Pereira", (1855, 320)),
    ("Rua Florestal", (1350, 467)),
    ("Rua Glicério Alves Pinto", (422, 409)),
    ("Rua Glória", (45, 397)),
    ("Rua Elói Mendes", (883, 544)),
    ("Avenida Amália", (934, 627)),
    ("Rua Florestal", (1068, 620)),
    ("Rua Jaboticatubas", (1459, 582)),
    ("Rua Faria Pereira", (1702, 697)),
    ("Rua Florestal", (672, 800)),
    ("Rua Jaboticatubas", (1126, 768)),
    ("Rua Ibirité", (557, 876)),
    ("Rua Florestal", (294, 915)),
    ("Rua Elói Mendes", (320, 761)),
    ("Rua Penha", (122, 832)),
    ("Rua Tereza Cristina", (237, 896)),
    ("Rua Faria Pereira", (1152, 896)),
]


def road_mask(img: np.ndarray) -> np.ndarray:
    """Malha viária da captura nova (vias em cinza-azulado)."""
    from scipy import ndimage as ndi

    a = img.astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]

    # vias: (190,205,218); o contorno dos prédios é (212,216,228), que cai
    # fora por causa do g-r (4 contra 15 das vias)
    road = (b - r >= 20) & (g - r >= 10) & (b >= 185) & (b <= 238)

    # o rótulo é cinza e cai em cima da via: entra como provável via
    txt = (a.max(2) < 150) & ((a.max(2) - a.min(2)) < 40)
    # o rótulo é escrito POR CIMA da via: as letras cortam a faixa e a rua
    # aparece partida no traçado.  Fechamento maior costura por baixo do texto.
    near = ndi.binary_dilation(road, ndi.generate_binary_structure(2, 1), 20)
    m = road | (txt & near)
    m = ndi.binary_closing(m, ndi.generate_binary_structure(2, 1), 9)
    m = ndi.binary_opening(m, ndi.generate_binary_structure(2, 1), 1)

    h, w = m.shape
    m[int(h * 0.93):, :int(w * 0.06)] = False        # "Camadas"
    m[int(h * 0.93):, int(w * 0.68):] = False        # "Google Maps"
    m[:int(h * 0.06), :int(w * 0.24)] = False        # nome do comércio
    return ndi.binary_fill_holes(m) if False else m


def road_mask_strict(img: np.ndarray) -> np.ndarray:
    """v14: máscara para AUDITORIA — sem as bordas de prédio.

    A road_mask() admite o traço escuro do contorno dos prédios (~(170,180,200):
    b-r>=20 passa), que forma uma REDE FALSA ao longo dos lotes — o esqueleto
    dessa rede fazia o corretor "encontrar rua" onde só existe quadra. Asfalto
    de verdade é CLARO (r ~189); borda de prédio é escura (r ~170-180).
    """
    from scipy import ndimage as ndi

    a = img.astype(int)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    road = (b - r >= 20) & (g - r >= 10) & (b >= 185) & (b <= 238) & (r >= 183)
    txt = (a.max(2) < 150) & ((a.max(2) - a.min(2)) < 40)
    near = ndi.binary_dilation(road, ndi.generate_binary_structure(2, 1), 20)
    m = road | (txt & near)
    m = ndi.binary_closing(m, ndi.generate_binary_structure(2, 1), 9)
    m = ndi.binary_opening(m, ndi.generate_binary_structure(2, 1), 1)
    h, w = m.shape
    m[int(h * 0.93):, :int(w * 0.06)] = False
    m[int(h * 0.93):, int(w * 0.68):] = False
    m[:int(h * 0.06), :int(w * 0.24)] = False
    return m


def _to_world_pt(p) -> list[float]:
    c, s = math.cos(THETA), math.sin(THETA)
    dx, dy = (float(p[0]) - ORIGIN[0]) * PX_M, -(float(p[1]) - ORIGIN[1]) * PX_M
    return [round((c * dx - s * dy) - CENTRO[0], 2),
            round((s * dx + c * dy) - CENTRO[1], 2)]


def _axis_px(antigo: dict) -> list[tuple[float, float]]:
    """Volta o eixo do vale (em metros, do JSON antigo) para px da captura."""
    out = []
    for x, y in antigo["meta"]["eixo"]:
        c, s = math.cos(THETA), math.sin(THETA)
        dx, dy = x + CENTRO[0], y + CENTRO[1]
        px = c * dx + s * dy
        py = -s * dx + c * dy
        out.append((ORIGIN[0] + px / PX_M, ORIGIN[1] - py / PX_M))
    return out


def to_world(items: list[dict], median_w: float) -> list[dict]:
    """px da captura nova -> metros no mesmo mundo da versão anterior."""
    c, s = math.cos(THETA), math.sin(THETA)
    ox, oy = ORIGIN
    out = []
    for it in items:
        p = np.asarray(it["pts"], float) - np.array([ox, oy])
        dx, dy = p[:, 0] * PX_M, -p[:, 1] * PX_M
        X = (c * dx - s * dy) - CENTRO[0]
        Y = (s * dx + c * dy) - CENTRO[1]
        q = np.column_stack([X, Y])
        kind, hw = R.classify(it["w_px"], median_w)
        L = float(np.sum(np.hypot(*np.diff(q, axis=0).T))) if len(q) > 1 else 0.0
        if L < 8.0:
            continue
        out.append({"pts": q, "name": it.get("name"), "kind": kind,
                    "half_width": hw, "len": L})
    return out


def build(image: str | Path, out_json: str | Path) -> dict:
    from PIL import Image
    from scipy import ndimage as ndi
    from skimage.morphology import skeletonize

    img = np.asarray(Image.open(image).convert("RGB"))
    mask = road_mask(img)
    dist = ndi.distance_transform_edt(mask)
    sk = skeletonize(mask)
    chains = R._prune(R._chains(sk), minlen=22)

    items = []
    for ch in chains:
        L = R._plen(ch)
        if L < 30:
            continue
        pts = np.asarray(R._rdp([(float(x), float(y)) for y, x in ch], R.RDP_EPS), float)
        if np.hypot(*(pts[0] - pts[-1])) < 12.0 and L < 90.0:
            continue
        items.append({"pts": pts,
                      "w_px": float(np.mean([dist[y, x] for y, x in ch])) * 2.0,
                      "len_px": L})

    R.assign_names(items, R.label_points(img, LABELS12, max_shift=70.0), reach=30.0)

    widths = np.array([i["w_px"] for i in items])
    median_w = float(np.median(widths))
    world = to_world(items, median_w)

    # nome das vias que a captura nova não rotulou: herda do traçado anterior
    antigo = json.loads((Path(__file__).with_name("data")
                         / "ruas_tracejadas.json").read_text(encoding="utf-8"))
    old = [(np.asarray(r["pts"], float), r.get("name")) for r in antigo["roads"]
           if r.get("name")]
    # e do backup da captura antiga, se existir
    bak = Path(__file__).with_name("data") / "ruas_v3_image10.json"
    if bak.exists():
        d0 = json.loads(bak.read_text(encoding="utf-8"))
        old += [(np.asarray(r["pts"], float), r.get("name")) for r in d0["roads"]
                if r.get("name")]

    for r in world:
        if r["name"]:
            continue
        best = None
        for pts, name in old:
            a, b = pts[:-1], pts[1:]
            ab = b - a
            ap = r["pts"][:, None, :] - a[None, :, :]
            den = np.maximum((ab * ab).sum(1), 1e-9)[None, :]
            t = np.clip((ap * ab[None]).sum(2) / den, 0.0, 1.0)
            proj = a[None] + ab[None] * t[..., None]
            d = np.hypot(*(proj - r["pts"][:, None, :]).transpose(2, 0, 1))
            dm = float(d.min())
            if best is None or dm < best[0]:
                best = (dm, name)
        if best is not None and best[0] <= 14.0:
            r["name"] = best[1]

    roads = []
    for r in world:
        pts = r["pts"]
        roads.append({
            "pts": [[round(float(a), 2), round(float(b), 2)] for a, b in pts],
            "w_px": round(float(r.get("w_px", median_w)), 2),
            "len": round(float(np.sum(np.hypot(*np.diff(pts, axis=0).T))), 1),
            "kind": r["kind"],
            "half_width": r["half_width"],
            **({"name": r["name"]} if r.get("name") else {}),
        })

    data = {
        "meta": {
            "fonte": "captura limpa do Google Maps (image-12), mesmo enquadramento "
                     "geográfico da image-10",
            "sistema": "metros, origem no centro da malha, +Y = norte",
            "escala_m_por_px": PX_M,
            "rotacao_deg": round(math.degrees(THETA), 2),
            "janela_px": [0, 0, img.shape[1], img.shape[0]],
            "largura_mediana_px": round(median_w, 2),
            "centro_m": [round(float(CENTRO[0]), 2), round(float(CENTRO[1]), 2)],
            "casa_608": _to_world_pt(CASA608_PX),
            "eixo": [_to_world_pt(p) for p in _axis_px(antigo)],
            "aviso": "geometria vetorizada da captura; escala calibrada pelo "
                     "espaçamento de quadra (±10 %)",
        },
        "roads": roads,
    }
    Path(out_json).write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return data


def main() -> None:
    import argparse

    ap = argparse.ArgumentParser(description="captura nova -> JSON do mundo")
    ap.add_argument("--image", required=True)
    ap.add_argument("--out", default=str(Path(__file__).with_name("data")
                                         / "ruas_tracejadas.json"))
    a = ap.parse_args()
    d = build(a.image, a.out)
    roads = d["roads"]
    km = sum(r["len"] for r in roads) / 1000
    named = sum(1 for r in roads if r.get("name"))
    print(f"{len(roads)} vias, {km:.1f} km, {named} nomeadas")
    xs = np.concatenate([[p[0] for p in r["pts"]] for r in roads])
    ys = np.concatenate([[p[1] for p in r["pts"]] for r in roads])
    print(f"extensão: x {xs.min():.0f}..{xs.max():.0f} | y {ys.min():.0f}..{ys.max():.0f}")


if __name__ == "__main__":
    main()
