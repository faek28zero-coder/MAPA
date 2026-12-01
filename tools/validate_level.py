"""Confere a integridade do level gerado (sem precisar abrir o jogo)."""
from __future__ import annotations

import json
import struct
import sys
import zipfile
from pathlib import Path
from xml.etree import ElementTree

import numpy as np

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
