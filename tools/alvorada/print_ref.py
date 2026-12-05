"""Extrai as vias do print do Google Maps (zoom 16) e compara com o traçado.

Georreferenciação validada: âncora casa 608 (mundo 373,142 = print 1508,676)
+ barra de escala 136 px = 200 m  ->  1.499 m/px, rotação 0.

Saídas (cache em tools/alvorada/data/print_edges.json):
  - polilinhas do print em metros do mundo (só dentro de ±1010 m)
  - classificação NEW (rua que falta) x MATCH (rua que já temos)
"""
from pathlib import Path

import json
import numpy as np
from PIL import Image
from scipy import ndimage as ndi
from scipy.spatial import cKDTree
from skimage.morphology import skeletonize, disk, binary_opening  # noqa

PRINT = '/tmp/arena-coding-uploads/image-9840f9b2.png'
MPP = 1.499                 # metros por pixel do print
OX = 1508 - 373 / MPP       # print px do mundo (0,0):  x
OY = 676 + 142 / MPP        #                            y


def to_world(px, py):
    return ((np.asarray(px) - OX) * MPP, (OY - np.asarray(py)) * MPP)


def print_mask(a):
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mean = (r + g + b) / 3
    bmr = b - r
    # preenchimento da via: azul-claro; o rótulo cinza-escuro EM CIMA da via
    # é buraco na faixa -- o closing (abaixo) costura por baixo do texto
    fill = (bmr >= 15) & (bmr <= 95) & (mean >= 175) & (b >= 160)
    fill[:285, :] = False; fill[1340:, :] = False; fill[:, :130] = False
    fill = ndi.binary_closing(fill, disk(2))   # costura por baixo do rótulo
    fill = binary_opening(fill, disk(1))       # mata tracinho solto (1-2 px)
    return fill


def trace_polylines(sk):
    """Esqueleto -> cadeias entre junções (pixels de grau >= 3)."""
    H, W = sk.shape
    nb = np.zeros((H, W, 8), bool)
    sh = [(-1,-1),(-1,0),(-1,1),(0,-1),(0,1),(1,-1),(1,0),(1,1)]
    for k, (dy, dx) in enumerate(sh):
        ys, ye = max(0, dy), H + min(0, dy)
        xs, xe = max(0, dx), W + min(0, dx)
        nb[ys:ye, xs:xe, k] = sk[ys-dy:ye-dy, xs-dx:xe-dx]
    deg = nb.sum(2)
    junction = ndi.binary_dilation(sk & (deg >= 3), np.ones((3, 3)))
    chains_mask = sk & ~junction
    lab, n = ndi.label(chains_mask, structure=np.ones((3, 3)))
    out = []
    for ci in range(1, n + 1):
        ys, xs = np.nonzero(lab == ci)
        if len(ys) < 8:
            continue
        pts = list(zip(ys.tolist(), xs.tolist()))
        pset = set(pts)
        # ordena pela caminhada do vizinho mais próximo a partir de uma ponta
        start = pts[0]
        for p in pts:
            dsum = sum((p[0]+dy, p[1]+dx) not in pset for dy, dx in sh)
            if dsum == 7:                # ponta livre
                start = p
                break
        order = [start]; used = {start}
        cur = start
        while True:
            cand = [(cur[0]+dy, cur[1]+dx) for dy, dx in sh
                    if (cur[0]+dy, cur[1]+dx) in pset and (cur[0]+dy, cur[1]+dx) not in used]
            if not cand:
                break
            nxt = min(cand, key=lambda q: (q[0]-cur[0])**2 + (q[1]-cur[1])**2)
            order.append(nxt); used.add(nxt); cur = nxt
        if len(order) >= 8:
            out.append(order)
    return out


def rdp(pts, eps):
    if len(pts) < 3:
        return pts
    p0 = pts[0]; p1 = pts[-1]
    d = np.abs((p1[0]-p0[0])*(pts[:,1]-p0[1]) - (p1[1]-p0[1])*(pts[:,0]-p0[0])) / (np.linalg.norm(p1-p0) + 1e-9)
    i = int(np.argmax(d))
    if d[i] > eps:
        a = rdp(pts[:i+1], eps); b = rdp(pts[i:], eps)
        return np.vstack([a[:-1], b])
    return np.array([p0, p1])


def main():
    a = np.asarray(Image.open(PRINT).convert('RGB'), int)
    m = print_mask(a)
    print('mask px:', int(m.sum()))
    sk = skeletonize(m)
    print('skeleton px:', int(sk.sum()))
    edges = trace_polylines(sk)
    print('arestas brutas:', len(edges))

    out = []
    for path in edges:
        arr = np.asarray(path, float)          # (y, x)
        wx, wy = to_world(arr[:, 1], arr[:, 0])
        seg = np.stack([wx, wy], 1)
        # simplifica em px (aprox 4.5 m)
        simp = rdp(seg, 4.5)
        L = float(np.hypot(*np.diff(simp, axis=0).T).sum())
        if L < 55:
            continue
        if np.abs(simp).max() > 1015:
            continue
        out.append({'pts': np.round(simp, 1).tolist(), 'len': round(L, 1)})
    print('polilinhas >=55 m dentro do mundo:', len(out),
          '| total', round(sum(o['len'] for o in out)), 'm')

    # compara com o nosso traçado
    d = json.load(open(Path(__file__).with_name('data') / 'ruas_tracejadas.json'))
    ours = np.vstack([np.asarray(r['pts'], float) for r in d['roads']])
    tree = cKDTree(ours)
    for o in out:
        P = np.asarray(o['pts'])
        dd, _ = tree.query(P)
        o['dist_media'] = round(float(dd.mean()), 1)
        o['novo'] = bool(dd.mean() > 12.0)

    nn = [o for o in out if o['novo']]
    print(f'NOVAS (dist média > 12 m): {len(nn)} | '
          f'{sum(o["len"] for o in nn):.0f} m')
    for o in sorted(nn, key=lambda x: -x['len'])[:40]:
        print(f'   {o["len"]:6.0f} m  ({o["pts"][0][0]:6.0f},{o["pts"][0][1]:6.0f})'
              f'->({o["pts"][-1][0]:6.0f},{o["pts"][-1][1]:6.0f})')

    with open(Path(__file__).with_name('data') / 'print_edges.json', 'w') as f:
        json.dump({'mpp': MPP, 'ox': OX, 'oy': OY, 'edges': out}, f)


if __name__ == '__main__':
    main()
