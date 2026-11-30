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
