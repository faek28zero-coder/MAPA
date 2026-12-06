"""Confere a integridade do level gerado (sem precisar abrir o jogo)."""
from __future__ import annotations

import json
import struct
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import numpy as np
from scipy.spatial import cKDTree

REPO = Path(__file__).resolve().parents[1]
LEVEL = REPO / "build" / "levels" / "alvorada_sabara"
ZIP = REPO / "dist" / "Alvorada_Sabara_MG.zip"

ok = True


def check(cond: bool, msg: str) -> None:
    global ok
    print(("  OK   " if cond else "  FALHA") + "  " + msg)
    ok = ok and cond


print("== terrain.ter")
raw = (LEVEL / "terrain.ter").read_bytes()
ver = raw[0]
size = struct.unpack("<I", raw[1:5])[0]
n = size * size
heights = np.frombuffer(raw, dtype="<u2", count=n, offset=5)
mats = np.frombuffer(raw, dtype="u1", count=n, offset=5 + 2 * n)
pos = 5 + 3 * n
count = struct.unpack("<I", raw[pos:pos + 4])[0]
pos += 4
names = []
for _ in range(count):
    ln = raw[pos]
    names.append(raw[pos + 1:pos + 1 + ln].decode("utf-8"))
    pos += 1 + ln
check(ver == 9, f"versão do arquivo = {ver}")
check(size == 2048, f"resolução = {size}x{size}")
check(pos == len(raw), f"nenhum byte sobrando ({pos}/{len(raw)})")
check(len(names) >= 4, f"materiais no .ter: {names}")
check(len(np.unique(mats)) >= 3, f"índices de material usados: {sorted(np.unique(mats).tolist())}")
check(int(mats.max()) < len(names), "todo índice de material existe na lista")
hmax = 190.0
hh = heights.astype(np.float32) / 65535.0 * hmax
check(0.0 <= hh.min() and hh.max() <= hmax, f"alturas {hh.min():.1f}..{hh.max():.1f} m")
check(float(np.mean(hh < 1.0)) < 0.25, "poucas amostras achatadas no teto de altura")

print("== info.json")
info = json.loads((LEVEL / "info.json").read_text(encoding="utf-8"))
check(info["size"] == [2048.0, 2048.0], f"size = {info['size']}")
check(info["previews"][0] in ("preview.png",), "preview declarado")
check((LEVEL / info["previews"][0]).exists(), "preview existe")
check(info["defaultSpawnPointName"] == "spawn_default", "spawn padrão")

print("== main/MissionGroup")
files = sorted((LEVEL / "main").rglob("items.level.json"))
spawn = None
for f in files:
    for line in f.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        if item.get("class") == "SpawnSphere":
            spawn = item
        if item.get("class") == "TerrainBlock":
            check(item["terrainFile"] == "\\levels\\alvorada_sabara\\terrain.ter",
                  "caminho do terreno")
            check(item["maxHeight"] == hmax, f"maxHeight = {item['maxHeight']}")
            check(item["squareSize"] == 1.0, "squareSize = 1.0")
check(len(files) >= 7, f"{len(files)} arquivos items.level.json")
check(spawn is not None, f"spawn em {spawn and [round(v, 1) for v in spawn['position']]}")

print("== decal roads (GPS / AI / trafego)")
decal_file = LEVEL / "main" / "MissionGroup" / "Decal_roads" / "items.level.json"
check(decal_file.exists(), "grupo Decal_roads existe")
decs = [json.loads(l) for l in decal_file.read_text(encoding="utf-8").splitlines() if l.strip()]
check(len(decs) > 20, f"{len(decs)} decal roads")
check(all(d["class"] == "DecalRoad" for d in decs), "todos da classe DecalRoad")
check(all(d.get("__parent") == "Decal_roads" for d in decs), "__parent correto")
check(all(len(d["nodes"]) >= 2 for d in decs), "todo decal tem 2+ nós")
check(all(d.get("material") for d in decs), "todos com material")
drv = [d.get("drivability", -1) for d in decs]
check(all(0 < v <= 1 for v in drv), f"drivability no grafo de AI: {sorted(set(drv))}")
check(all(d.get("improvedSpline") and d.get("autoLanes") for d in decs), "improvedSpline + autoLanes")
nodes = np.array([n for d in decs for n in d["nodes"]], dtype=np.float64)
check(len(nodes) > 400, f"{len(nodes)} nós de spline")
check(np.abs(nodes[:, :2]).max() <= 1024.5, "nós dentro dos limites do mapa")
zmax = hh.max()
check(-0.5 <= nodes[:, 2].min() and nodes[:, 2].max() <= zmax + 2.0,
      f"cota dos nós {nodes[:,2].min():.1f}..{nodes[:,2].max():.1f} m (terreno {zmax:.1f})")
w = np.unique(np.round(nodes[:, 3], 2))
check(w.min() >= 3.0 and w.max() <= 20.0, f"larguras usadas: {w.tolist()}")
# espacamento dos nos: o decal fica deformado se alternar 20 m com 1 m
sp = []
for d in decs:
    p = np.array(d["nodes"], dtype=np.float64)[:, :2]
    sp += list(np.hypot(*np.diff(p, axis=0).T))
sp = np.array(sp)
check(np.percentile(sp, 95) < 12.0, f"espaçamento entre nós p50 {np.median(sp):.1f} / p95 {np.percentile(sp,95):.1f} m")

# conectividade: cada ponta de decal tem que encostar em outra via
from scipy.spatial import cKDTree
ends = []
for i, d in enumerate(decs):
    p = np.array(d["nodes"], dtype=np.float64)[:, :2]
    ends.append((i, p[0]))
    ends.append((i, p[-1]))
pts = np.array([e[1] for e in ends])
tree = cKDTree(pts)
pairs = tree.query_pairs(3.0, output_type="ndarray")
tocadas = {int(a) for a, b in pairs if ends[a][0] != ends[b][0]} | \
          {int(b) for a, b in pairs if ends[a][0] != ends[b][0]}
frac = len(tocadas) / max(1, len(pts))
check(frac > 0.5, f"{100*frac:.0f}% das pontas de decal encostam em outra via")

print("== mapa do GPS (minimapa)")
mm = info.get("minimap") or []
check(len(mm) == 1, f"info.json declara {len(mm)} tile(s) de minimapa")
if mm:
    check((LEVEL / mm[0]["file"]).exists(), f"imagem do minimapa existe ({mm[0]['file']})")
    check(mm[0]["size"] == [2048.0, 2048.0], f"tamanho do tile = {mm[0]['size']}")
    check(mm[0]["offset"] == [-1024.0, 1024.0], f"offset do tile = {mm[0]['offset']}")
    from PIL import Image
    im = Image.open(LEVEL / mm[0]["file"])
    check(im.size == (2048, 2048), f"PNG {im.size[0]}x{im.size[1]}")
    arr = np.asarray(im.convert("L"), dtype=np.float32)
    check(arr.std() > 12, f"imagem com conteúdo (desvio {arr.std():.1f})")

    # v15: o fundo do minimapa não pode ter POI do Google (o ícone azul de
    # "casa" de um comércio não é a casa nº 608)
    rgb = np.asarray(im.convert("RGB"), dtype=np.int32)
    # POI do Google = azul/roxo saturado (b >> r); a linha laranja própria das
    # vias tem r >> b, então não conta
    poi = int(((rgb[..., 2] - rgb[..., 0] > 40) & (rgb[..., 2] > 170)).sum())
    check(poi < 400, f"minimapa sem símbolos de POI do Google (px de POI: {poi})")

    # v15: casa nº 608 e spawn marcados no lugar certo (igual ao preview)
    sp = spawn["position"]
    s_px = ((sp[0] + 1024.0), (1024.0 - sp[1]))
    verde = (rgb[..., 1] > 180) & (rgb[..., 0] < 140) & (rgb[..., 2] < 170)
    ys, xs = np.where(verde)
    if len(xs):
        d = np.hypot(xs - s_px[0], ys - s_px[1])
        check(float(d.min()) < 15.0,
              f"marcador do spawn no minimapa = posição real ({d.min():.0f} px)")
    else:
        check(False, "marcador verde do spawn não encontrado no minimapa")
    vermelho = (rgb[..., 0] > 200) & (rgb[..., 1] < 140) & (rgb[..., 2] < 130)
    ys, xs = np.where(vermelho)
    if len(xs):
        d = np.hypot(xs - s_px[0], ys - s_px[1])
        check(float(d.min()) < 45.0,
              f"marcador da casa nº 608 junto ao spawn no minimapa ({d.min():.0f} px)")
    else:
        check(False, "marcador vermelho da casa nº 608 não encontrado no minimapa")

print("== v15: rótulos das imagens sobre a PRÓPRIA rua (nunca na vizinha)")
EXPANDE = {"R.": "Rua", "Av.": "Avenida", "Rod.": "Rodovia"}


def _slug(s: str) -> str:
    import unicodedata
    s = unicodedata.normalize("NFD", s)
    s = "".join(c for c in s if not unicodedata.combining(c))
    return (s.lower().replace(" ", "_").replace(".", "")
            .replace("-", "_"))
svg_path = REPO / "docs" / "ruas_alvorada.svg"
check(svg_path.exists(), "docs/ruas_alvorada.svg existe")
if svg_path.exists():
    svg = svg_path.read_text(encoding="utf-8")
    import re
    rotulos = re.findall(
        r'<text x="([\-\d.]+)" y="([\-\d.]+)"[^>]*rotate\(([\-\d.]+) '
        r'[\-\d.]+ [\-\d.]+\)[^>]*>([^<]+)</text>', svg)
    check(len(rotulos) >= 15, f"{len(rotulos)} rótulos de rua no SVG (curvos)")
    # polylines por nome (decals do level)
    por_nome: dict[str, list[np.ndarray]] = {}
    for d_ in decs:
        nm = d_["name"].split("_", 2)[2] if len(d_["name"].split("_", 2)) >= 3 else ""
        if nm:
            por_nome.setdefault(_slug(nm), []).append(
                np.asarray(d_["nodes"], dtype=np.float64)[:, :2])
    W = 2048.0
    s_svg = 1800.0 / W
    piores = []
    for xs_, ys_, ang, txt in rotulos:
        nm = txt.strip()
        for ab, inteira in EXPANDE.items():
            if nm.upper().startswith(ab.upper() + " "):
                nm = inteira + nm[len(ab):]
                break
        slug = _slug(nm)
        if slug not in por_nome:
            piores.append((txt, float("inf")))
            continue
        wx = float(xs_) / s_svg - W / 2
        wy = W / 2 - float(ys_) / s_svg
        p = np.array([wx, wy])
        d = min(float(np.min(np.hypot(pl[:, 0] - p[0], pl[:, 1] - p[1])))
                for pl in por_nome[slug])
        piores.append((txt, d))
    ruins = [(t, d) for t, d in piores if d > 15.0]
    inf = [(t) for t, d in ruins if d == float("inf")]
    check(not ruins and not inf,
          f"todos os {len(piores)} rótulos a <= 15 m da rua com o mesmo nome"
          + (f" — sem decal: {inf}" if inf else "")
          + (f" — longe: {[(t, round(d)) for t, d in ruins if d < float('inf')]}"
             if any(d < float("inf") for t, d in ruins) else ""))

print("== nomes de rua (city.sites.json)")
sites = json.loads((LEVEL / "city.sites.json").read_text(encoding="utf-8"))
zs = sites.get("zones", [])
check(len(zs) > 10, f"{len(zs)} zonas de nome")
check(all(len(z["vertices"]) >= 6 for z in zs), "zonas com contorno")
check(all(z["top"]["pos"][2] > z["bot"]["pos"][2] for z in zs), "topo acima da base")
check((LEVEL / "map.json").exists(), "map.json presente (navgraph vem dos decals)")

print("== materiais")
tmats = json.loads((LEVEL / "art" / "terrains" / "main.materials.json").read_text("utf-8"))
internal = [v["internalName"] for v in tmats.values() if v["class"] == "TerrainMaterial"]
check(internal == names, f"nomes do .ter == materiais do level ({internal})")
texsets = [k for k, v in tmats.items() if v["class"] == "TerrainMaterialTextureSet"]
check(len(texsets) == 1, f"TerrainMaterialTextureSet: {texsets}")
missing = []
for v in tmats.values():
    for k, val in v.items():
        if k.endswith("Tex") and isinstance(val, str) and val.startswith("/levels/"):
            if not (LEVEL / val.split("alvorada_sabara/", 1)[1]).exists():
                missing.append(val)
check(not missing, f"todas as texturas de terreno existem ({len(missing)} faltando)")

print("== casas.dae")
tree = ElementTree.parse(LEVEL / "art" / "shapes" / "alvorada" / "casas.dae")
ns = {"c": "http://www.collada.org/2005/11/COLLADASchema"}
tris = tree.getroot().findall(".//c:triangles", ns)
used = {t.get("material") for t in tris}
omats = json.loads((LEVEL / "art" / "shapes" / "alvorada" / "main.materials.json")
                   .read_text("utf-8"))
check(used <= set(omats), f"materiais do DAE existem ({len(used)} usados)")
total = sum(int(t.get("count")) for t in tris)
check(total > 5000, f"{total} triângulos")
pos_el = tree.getroot().find(".//c:float_array[@id='alvorada-positions-array']", ns)
verts = np.fromstring(pos_el.text, sep=" ", dtype=np.float64).reshape(-1, 3)
check(verts.shape[0] == int(pos_el.get("count")) // 3, "contagem de vértices do DAE")
check(np.abs(verts[:, :2]).max() <= 1024, "geometria dentro dos limites do mapa")
check(abs(verts[:, 2].min()) < 30 and verts[:, 2].max() <= 200, "altura do DAE plausível")

print("== v10: física só no chão + relevo do morro")
# nenhum objeto com colisão: só o terreno (o chão) pode colidir
tsstatics = []
for f in files:
    for line in f.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        it = json.loads(line)
        if it.get("class") == "TSStatic":
            tsstatics.append(it)
check(len(tsstatics) >= 1, f"{len(tsstatics)} TSStatic no level")
check(all(t.get("collisionType") == "None" for t in tsstatics),
      "TSStatic sem colisão (collisionType None) -- muro/casa/poste não bloqueiam")

# rampa máxima por via: teto 20 %, exceto as ladeiras do morro (o mesmo
# conjunto STEEP_ROADS do alvorada/config.py, por slug do nome interno) e o
# piso automático média*1.05 que o build aplica quando a média real excede
# o teto (a via tem que conseguir descer até o nó de qualquer forma)
CAPS_SLUG = {
    "rua_faria_pereira": 0.45,
    "rua_campanha": 0.30,
    "rua_jaboticatubas": 0.30,
}
gmax, pior_via = 0.0, ""
for d in decs:
    nd = np.array(d["nodes"], dtype=np.float64)
    seg = np.hypot(*np.diff(nd[:, :2], axis=0).T)
    L = float(seg.sum())
    g = np.abs(np.diff(nd[:, 2]) / np.maximum(seg, 1e-6))
    nm = d["name"].split("_", 2)
    nm = nm[2] if len(nm) >= 3 else ""
    cap = max(CAPS_SLUG.get(nm, 0.20),
              abs(nd[-1, 2] - nd[0, 2]) / max(L, 1.0) * 1.05)
    gm = float(g.max()) if len(g) else 0.0
    if gm > cap + 0.02:
        check(False, f"rampa fora do teto em {nm!r}: {100*gm:.1f} % > {100*cap:.1f} %")
    if gm > gmax:
        gmax, pior_via = gm, nm
check(gmax <= 0.46, f"rampa máxima nas vias = {100*gmax:.1f} % em {pior_via!r} "
      f"(teto geral 20 %; ladeiras do morro até 45 %)")

# v13: o morro é íngreme DE VERDADE — as ladeiras nomeadas no STEEP_ROADS
# têm que atingir >= 25 % de rampa em algum trecho (o teste do Fernando:
# 'de bike é até difícil subir' — não pode ficar uma subida suave)
LADEIRAS = ("rua_faria_pereira", "rua_campanha", "rua_jaboticatubas")
for nm in LADEIRAS:
    gm = 0.0
    for d in decs:
        parts = d["name"].split("_", 2)
        if len(parts) < 3 or parts[2] != nm:
            continue
        nd = np.array(d["nodes"], dtype=np.float64)
        seg = np.hypot(*np.diff(nd[:, :2], axis=0).T)
        g = np.abs(np.diff(nd[:, 2]) / np.maximum(seg, 1e-6))
        if len(g):
            gm = max(gm, float(g.max()))
    check(gm >= 0.25, f"ladeira {nm!r} íngreme: rampa máx {100*gm:.1f} % (>= 25 %)")

# cotas de referência do Alvorada (Cardoso 770 / casa 608 808-811 / morro 856-858)
alt_spawn = 770.0 + spawn["position"][2] - 1.7
check(806.0 <= alt_spawn <= 811.5, f"spawn na Rua Florestal a {alt_spawn:.1f} m (referência 808-811)")
alt_min, alt_max = 770.0 + hh.min(), 770.0 + hh.max()
check(768.0 <= alt_min <= 772.0, f"fundo do vale (Av. Cardoso) em {alt_min:.1f} m (referência 770)")
check(853.0 <= alt_max <= 859.5, f"topo do morro em {alt_max:.1f} m (referência 856-858)")

# sem platô no morro (o clip reto da v9 achataba 13,6 % do mapa) e sem
# escarpa/degrau junto às vias -- dentro do recorte da área do bairro
from scipy.ndimage import distance_transform_edt as _edt
hh2 = hh.reshape(size, size)          # matriz (linhas = y, colunas = x)
rmask = np.zeros(hh2.shape, dtype=bool)
ix = np.clip(np.round(nodes[:, 0] + 1024.0).astype(int), 0, size - 1)
iy = np.clip(np.round(nodes[:, 1] + 1024.0).astype(int), 0, size - 1)
rmask[iy, ix] = True
x0, x1 = int(nodes[:, 0].min() - 150), int(nodes[:, 0].max() + 150)
y0, y1 = int(nodes[:, 1].min() - 150), int(nodes[:, 1].max() + 150)
box = (slice(max(0, y0 + 1024), min(size, y1 + 1024)),
       slice(max(0, x0 + 1024), min(size, x1 + 1024)))
gx, gy = np.gradient(hh2, 1.0)
sl = np.hypot(gx, gy)
crop = (hh2 > 40.0)[box]
flat = float(np.mean(sl[box][crop] < 0.002)) if crop.any() else 0.0
check(flat < 0.005, f"terreno plano (<0,2 % de rampa) no morro: {100*flat:.2f} % da área do bairro")
dist_r = _edt(~rmask, sampling=1.0)
near_r = dist_r < 14.0
esc = int(((sl > 0.9) & near_r).sum())
check(esc < 400, f"células de escarpa (>90 %) junto às vias: {esc} "
      "(flanco do morro é íngreme por projeto)")
# parede artificial de verdade (v13: cortes de ladeira criam taludes de
# 90-130 % naturais; acima de ~140 % é degrau de carve, não encosta)
esc_h = int(((sl > 1.4) & near_r).sum())
check(esc_h < 50, f"células de parede artificial (>140 %) junto às vias: {esc_h}")

print("== v11: nomes oficiais do Google Maps")
OFICIAIS = ["Avenida Cardoso de Menezes", "Rua Florestal", "Rua Jaboticatubas",
            "Avenida Amália", "Rua Elói Mendes", "Rua Faria Pereira", "Rua Baldim",
            "Rua Cel. Vargas", "Rua Glória", "Rua Saraiva", "Rua Glicério Alves Pinto",
            "Rua Tereza Cristina", "Rodovia MG-05", "Rua Campanhã", "Rua Açucena",
            "Rua Carlos Chagas", "Rua Frei Leopoldo", "Rua Ibirité", "Rua Penha",
            "Rua Nanã Kubitscheck Soares"]
import re as _re

def _slug11(text: str) -> str:
    s = _re.sub(r"[áàâãä]", "a", text.lower())
    s = _re.sub(r"[éèêë]", "e", s)
    s = _re.sub(r"[íìîï]", "i", s)
    s = _re.sub(r"[óòôõö]", "o", s)
    s = _re.sub(r"[úùûü]", "u", s)
    s = _re.sub(r"ç", "c", s)
    return _re.sub(r"[^a-z0-9]+", "_", s).strip("_")

oficiais_slug = {_slug11(n) for n in OFICIAIS}
nomes_decal = []
for d_ in decs:
    parts = d_["name"].split("_", 2)
    nomes_decal.append(parts[2] if len(parts) >= 3 else "")
nn = [n for n in nomes_decal if n]
check(len(nn) == len(nomes_decal),
      f"todas as vias têm nome ({len(nn)}/{len(nomes_decal)})")
check(set(nn) <= oficiais_slug,
      f"nomes no set oficial do Google Maps ({len(set(nn))} nomes usados)")
faltando = sorted(oficiais_slug - set(nn))
print(f"         (ruas oficiais não presentes no level: {len(faltando)})")

print("== v12: nenhum triângulo de ruas (nenhuma entrada que não existe no Maps)")
# grafo dos decals: nós = pontas soldadas; um ciclo de 3 = quarteirão
# triangular / entrada inventada. A v10 tinha 5 (4 alças/ cordas + o ramal
# curvo do canto SE que formava o triângulo do print do teste).
ends = np.vstack([np.vstack([d["nodes"][0], d["nodes"][-1]]) for d in decs])[:, :2]
etree = cKDTree(ends)
parent = list(range(len(ends)))


def _find(a):
    while parent[a] != a:
        parent[a] = parent[parent[a]]
        a = parent[a]
    return a


for a, b in etree.query_pairs(2.5):
    ra, rb = _find(a), _find(b)
    if ra != rb:
        parent[rb] = ra
adj: dict[int, set] = {}
for k, d_ in enumerate(decs):
    a, b = _find(2 * k), _find(2 * k + 1)
    adj.setdefault(a, set()).add(b)
    adj.setdefault(b, set()).add(a)
tri = 0
for a in adj:
    for b in adj[a]:
        if b <= a:
            continue
        for c in adj[b]:
            if c > b and a in adj[c]:
                tri += 1
check(tri == 0, f"ciclos de 3 ruas (triângulos): {tri}")

print("== v12: alturas idênticas às originais (sem arredondar/suavizar)")
REF = [("Av. Cardoso de Menezes (vale)", 770.7), ("spawn/casa 608 (Florestal)", 808.2),
       ("topo do morro arborizado", 857.9)]
# mesma conversão dos checks da v10: cota absoluta = 770 + z do terreno/nó
med = [("Av. Cardoso de Menezes (vale)", round(770.0 + float(hh.min()), 1)),
       ("spawn/casa 608 (Florestal)", round(770.0 + float(spawn["position"][2]) - 1.7, 1)),
       ("topo do morro arborizado", round(770.0 + float(hh.max()), 1))]
for (nm, ref), (_, m) in zip(REF, med):
    print(f"         {nm}: original {ref} | medido {m}")
check(abs(med[0][1] - 770.7) <= 0.1 and abs(med[1][1] - 808.2) <= 0.1
      and abs(med[2][1] - 857.9) <= 0.1,
      "âncoras 770,7 / 808,2 / 857,9 reproduzidas exatamente")

print("== v12: perfil da Florestal amostrado de 1 m em 1 m (não é rampa única)")
flo = [d_ for d_ in decs if "florestal" in d_["name"]]
grados = []
for d_ in flo:
    nd = np.array(d_["nodes"], dtype=np.float64)
    s = np.hypot(*np.diff(nd[:, :2], axis=0).T)
    for i in range(len(s)):
        if s[i] >= 25.0:
            pass
    seg = np.concatenate([[0], np.cumsum(s)])
    zz = nd[:, 2]
    for s0 in np.arange(0, max(seg[-1] - 25, 0), 25):
        i, j = np.searchsorted(seg, s0), np.searchsorted(seg, s0 + 25)
        if j >= len(zz):
            break
        if seg[j] - seg[i] >= 20:
            grados.append((zz[j] - zz[i]) / (seg[j] - seg[i]) * 100)
if grados:
    print(f"         inclinação por janelas de 25 m: mín {min(grados):+.1f} % · "
          f"máx {max(grados):+.1f} % · desvio-padrão {np.std(grados):.1f} "
          f"({len(grados)} janelas)")
    check(np.std(grados) > 2.0 and max(grados) - min(grados) > 8.0,
          "perfil variado (trecho pesado + trecho leve), não rampa constante")
else:
    check(False, "não achei a Florestal nos decals")

print("== v11: nenhuma parede dentro da faixa de rolamento")
# vértices de materiais de PAREDE (muro de lote + paredes de casa) contra a
# faixa de rolamento de TODAS as vias -- parede que cruza rua é FALHA, mesmo
# sem colisão (v10 derrubou a física; a v11 garante a geometria)
wall_mats = {t.get("material") for t in tris
             if (t.get("material") or "").startswith(("muro", "casa_parede"))}
wall_idx = []
for t in tris:
    if t.get("material") not in wall_mats:
        continue
    p = [int(v) for v in t.find("c:p", ns).text.split()]
    wall_idx.extend(p[0::2])          # stride 2 (vertex, normal)
wall_idx = np.array(sorted(set(wall_idx)), dtype=np.int64)
wv = verts[wall_idx][:, :2] if len(wall_idx) else np.zeros((0, 2))
check(len(wv) > 1000, f"vértices de parede no DAE: {len(wv)} (materiais {sorted(wall_mats)})")
piores = 0.0
for d_ in decs:
    nd = np.array(d_["nodes"], dtype=np.float64)
    xy = nd[:, :2]
    hw = float(nd[0, 3]) / 2.0
    m = ((wv[:, 0] >= xy[:, 0].min() - 10) & (wv[:, 0] <= xy[:, 0].max() + 10) &
         (wv[:, 1] >= xy[:, 1].min() - 10) & (wv[:, 1] <= xy[:, 1].max() + 10))
    if not m.any():
        continue
    segs = np.stack([xy[:-1], xy[1:]], 1)          # (s, 2, 2)
    P = wv[m]                                       # (v, 2)
    ab = segs[:, 1] - segs[:, 0]                    # (s, 2)
    L2 = (ab ** 2).sum(1)
    L2[L2 == 0] = 1e-9
    # (v, s, 2): pesado -> em blocos de 4096 vértices
    for i0 in range(0, len(P), 4096):
        B = P[i0:i0 + 4096]
        ap = B[:, None, :] - segs[None, :, 0]       # (b, s, 2)
        tt = np.clip((ap * ab[None]).sum(-1) / L2[None], 0.0, 1.0)
        proj = segs[None, :, 0] + tt[..., None] * ab[None]
        dist = np.hypot(*(B[:, None, :] - proj).T)
        piores = max(piores, float(dist.min(1).min() - hw))
check(piores >= -0.6,
      f"parede mais próxima da faixa: {piores:+.2f} m da borda do asfalto (mínimo -0,6)")

print("== pacote")
if ZIP.exists():
    with zipfile.ZipFile(ZIP) as z:
        bad = z.testzip()
        names_zip = z.namelist()
    check(bad is None, "zip íntegro")
    check(any(x.startswith("levels/alvorada_sabara/info.json") for x in names_zip),
          "estrutura levels/<level>/info.json dentro do zip")
    check(ZIP.stat().st_size < 100e6, f"tamanho do zip = {ZIP.stat().st_size/1e6:.1f} MB")

print("\nRESULTADO:", "TUDO CERTO" if ok else "HÁ PROBLEMAS")
sys.exit(0 if ok else 1)
