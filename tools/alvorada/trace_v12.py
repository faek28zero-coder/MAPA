"""v12: limpeza dos traçados contra o Google Maps (zoom 17, máscara da captura).

1. REMOVE o item 56 — pseudo-conexão horizontal (463,-6)->(503,-8) que, com as
   pontes do fechador de vãos, formava o triângulo do canto SE (print do
   Fernando). No Maps não existe rua ali: o real é uma curva descendo ao sul
   (itens 57/58) e a rua N-S ao longo do Eliane's Tour (item 36).
2. RECONSTRÓI o trecho final da Rua Campanhã (item 43, de (65,60) a (-35,8))
   seguindo o CENTRO da via na captura: no real o trecho é curvo (desvio de
   ~12 m do traçado reto que estava no mapa).
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image

from . import refmap12

DATA = Path(__file__).with_name("data")
S = 0.7
OX, OY = 1003.5, 527.0


def _mask():
    bm = np.asarray(Image.open(DATA / "base_maps.jpg").convert("RGB"))
    return refmap12.road_mask(bm)


def _centerline(mask, p0, p1, reach=16.0, step=2.0):
    """Centro da via na captura ao longo da reta p0->p1 (normais +-reach)."""
    p0 = np.asarray(p0, float); p1 = np.asarray(p1, float)
    L = float(np.hypot(*(p1 - p0)))
    tan = (p1 - p0) / L
    nor = np.array([-tan[1], tan[0]])
    out = []
    for s in np.arange(0.0, L + 1e-6, step):
        base = p0 + tan * s
        ts = np.arange(-reach, reach + 1e-6, 1.0)
        best = None
        for t in ts:
            q = base + nor * t
            px = int(round(OX + q[0] / S)); py = int(round(OY - q[1] / S))
            if not (0 <= py < mask.shape[0] and 0 <= px < mask.shape[1]):
                continue
            if mask[py, px]:
                # centro do trecho contíguo de máscara ao redor de t
                lo = t
                while lo > -reach:
                    qq = base + nor * (lo - 1)
                    qx = int(round(OX + qq[0] / S)); qy = int(round(OY - qq[1] / S))
                    if not (0 <= qy < mask.shape[0] and 0 <= qx < mask.shape[1]) \
                            or not mask[qy, qx]:
                        break
                    lo -= 1
                hi = t
                while hi < reach:
                    qq = base + nor * (hi + 1)
                    qx = int(round(OX + qq[0] / S)); qy = int(round(OY - qq[1] / S))
                    if not (0 <= qy < mask.shape[0] and 0 <= qx < mask.shape[1]) \
                            or not mask[qy, qx]:
                        break
                    hi += 1
                cand = (lo + hi) / 2.0
                if best is None or abs(cand - t) < abs(best - t):
                    best = cand
        if best is None:
            out.append([base[0], base[1]])          # sem máscara: mantém a reta
        else:
            q = base + nor * best
            out.append([q[0], q[1]])
    return np.asarray(out)


def _smooth(pts, passes=2):
    pts = pts.copy()
    for _ in range(passes):
        pts[1:-1] = 0.25 * pts[:-2] + 0.5 * pts[1:-1] + 0.25 * pts[2:]
    return pts


def main() -> None:
    path = DATA / "ruas_tracejadas.json"
    d = json.loads(path.read_text(encoding="utf-8"))
    roads = d["roads"]
    print(f"itens antes: {len(roads)}")

    # --- 1) remover o item 56 (pseudo-conexão que fechava o triângulo SE)
    p56 = np.asarray(roads[56]["pts"], float)
    assert np.hypot(p56[0, 0] - 463, p56[0, 1] + 6) < 6, "item 56 inesperado"
    assert roads[56].get("name") is None, "item 56 deveria ser sem nome"
    del roads[56]
    print("item 56 (conexão falsa do triângulo SE) removido")

    # --- 2) reconstruir o trecho final da Campanhã pelo centro da máscara
    mask = _mask()
    idx = 43 - 0 if False else next(
        k for k, it in enumerate(roads)
        if it.get("name") == "Rua Campanhã"
        and np.hypot(np.asarray(it["pts"], float)[:, 0] - 65,
                     np.asarray(it["pts"], float)[:, 1] - 60).min() < 6)
    it = roads[idx]
    p = np.asarray(it["pts"], float)
    i0 = int(np.argmin(np.hypot(p[:, 0] - 65, p[:, 1] - 60)))   # início do trecho
    head = p[:i0 + 1]                                            # (228,148)..(65,60)
    curve = _centerline(mask, p[i0], p[-1])
    # costura: garante ponto compartilhado exato
    curve[0] = p[i0]
    curve[-1] = p[-1]
    new = np.vstack([head, _smooth(curve)])
    # simplifica (3 m) mantendo o formato
    keep = [0]
    for k in range(1, len(new) - 1):
        if np.hypot(*(new[k] - new[keep[-1]])) >= 3.0:
            keep.append(k)
    keep.append(len(new) - 1)
    it["pts"] = np.round(new[keep], 2).tolist()
    L_old = float(np.hypot(*np.diff(p, axis=0).T).sum())
    L_new = float(np.hypot(*np.diff(np.asarray(it["pts"], float), axis=0).T).sum())
    off = float(np.abs(np.asarray(it["pts"], float) -
                       np.interp(np.linspace(0, 1, len(p)), [0, 1], [0, 1])[:, None]
                       ).max()) if False else None
    print(f"item {idx} (Campanhã final): {L_old:.0f} m -> {L_new:.0f} m "
          f"({len(it['pts'])} vértices, curva do Maps)")

    path.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    print(f"itens depois: {len(roads)}")


if __name__ == "__main__":
    main()
