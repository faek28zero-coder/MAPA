"""Gera o level completo do BeamNG para o bairro Alvorada (Sabar\u00e1/MG).

Uso:  python -m alvorada.build
"""
from __future__ import annotations

import argparse
import json
import shutil
import zipfile
from pathlib import Path

import numpy as np

from . import config as C
from . import layout, level, preview, render3d, terrain
from .buildings import MATERIAL_COLORS, Builder
from .roads import carve, compute_profiles

REPO = Path(__file__).resolve().parents[2]


def build(out_root: Path, size: int = 1024, zip_it: bool = True) -> dict:
    rng = np.random.default_rng(C.SEED)

    print("1/7 relevo base...")
    X, Y = terrain.coords()
    base = terrain.base_height(X, Y, rng)

    print("2/7 malha vi\u00e1ria...")
    road_list = layout.network(base)
    compute_profiles(road_list, base)

    print("3/7 corte do terreno (ruas, cal\u00e7adas, encostas)...")
    heights, materials = carve(base, road_list)

    print("4/7 casas e \u00e1rvores...")
    florestal = next(r for r in road_list if r.name == "Rua Florestal")
    builder = Builder(heights, rng)
    builder.run(road_list, layout.casa_608(florestal))

    print("5/7 arquivos do level...")
    lvl = out_root / "levels" / C.LEVEL_NAME
    if lvl.exists():
        shutil.rmtree(lvl)
    lvl.mkdir(parents=True)

    tex = level.write_terrain_textures(lvl)
    level.write_object_textures(lvl)
    level.write_ter(lvl / "terrain.ter", heights, materials,
                    [m[0] for m in C.MATERIALS])

    shapes = f"/levels/{C.LEVEL_NAME}/art/shapes/alvorada/casas.dae"
    level.write_art(lvl, builder.mesh.to_dae("alvorada"), tex)

    # ponto de spawn: na Rua Florestal, em frente \u00e0 casa n\u00ba 608
    i = max(2, len(florestal.pts) - 9)
    sx, sy = florestal.pts[i]
    sz = float(florestal.z[i]) + 1.6
    level.write_mission_group(lvl, spawn=(float(sx), float(sy), sz),
                              houses_shape=shapes)
    level.write_info(lvl, [
        {"name": "Casa n\u00ba 608 \u2014 Rua Florestal",
         "objectname": "spawn_default", "preview": "preview.png"},
    ])

    print("6/7 imagens...")
    docs = REPO / "docs"
    docs.mkdir(exist_ok=True)

    # vista aérea (topo) com nomes de rua
    top = preview.render(heights, materials, builder.houses, builder.trees, size=size)
    top = preview.compose(top, road_list, builder.casa, (float(sx), float(sy)))
    top.save(docs / "mapa_alvorada.png", optimize=True)

    # perspectiva 3D para a tela de seleção do level
    hero = render3d.render(
        heights, materials, (-360.0, -820.0, 235.0), (70.0, 120.0, 35.0),
        width=1280, height=720, fov=60.0,
        houses=builder.houses, trees=builder.trees,
        house_colors=MATERIAL_COLORS)
    hero = render3d.compose(
        hero, "ALVORADA \u2014 SABAR\u00c1 / MG",
        "Avenida Cardoso no fundo do vale \u00b7 Rua Florestal \u00b7 casa n\u00ba 608")
    hero.save(lvl / "preview.png", optimize=True)
    hero.save(docs / "mapa_3d.png", optimize=True)
    preview.write_svg(docs / "ruas_alvorada.svg", road_list, builder.houses,
                      builder.casa, (float(sx), float(sy)))

    (docs / "ruas_alvorada.geojson").write_text(
        json.dumps(_geojson(road_list, builder), ensure_ascii=False), encoding="utf-8")

    if zip_it:
        print("7/7 empacotando mod...")
        dist = REPO / "dist"
        dist.mkdir(exist_ok=True)
        zpath = dist / "Alvorada_Sabara_MG.zip"
        with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for f in sorted(lvl.rglob("*")):
                if f.is_file():
                    z.write(f, f.relative_to(out_root))
        print(f"    -> {zpath} ({zpath.stat().st_size / 1e6:.1f} MB)")

    stats = {
        "casas": len(builder.houses),
        "arvores": len(builder.trees),
        "ruas": len(road_list),
        "comprimento_viario_m": round(sum(r.length for r in road_list)),
        "triangulos_objetos": sum(len(v) for v in builder.mesh.tris.values()),
        "altura_min": float(heights.min()),
        "altura_max": float(heights.max()),
    }
    print(json.dumps(stats, indent=2, ensure_ascii=False))
    return stats


def _geojson(roads, builder) -> dict:
    feats = []
    for r in roads:
        feats.append({
            "type": "Feature",
            "properties": {"nome": r.name, "tipo": r.kind,
                           "largura_m": round(r.half_width * 2, 1)},
            "geometry": {"type": "LineString",
                         "coordinates": [[round(float(x), 2), round(float(y), 2)]
                                         for x, y in r.pts]},
        })
    for h in builder.houses:
        feats.append({
            "type": "Feature",
            "properties": {"tipo": "casa", "largura_m": round(h["w"], 1),
                           "profundidade_m": round(h["d"], 1),
                           "pavimentos": h["floors"], "rumo_deg": round(np.degrees(h["ang"]), 1)},
            "geometry": {"type": "Point", "coordinates": [round(h["x"], 2), round(h["y"], 2)]},
        })
    return {"type": "FeatureCollection",
            "name": "alvorada_sabara",
            "properties": {"escala": "metros, origem no centro do mapa",
                           "aviso": "tra\u00e7ado aproximado/param\u00e9trico"},
            "features": feats}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "build"))
    ap.add_argument("--size", type=int, default=1024)
    ap.add_argument("--no-zip", action="store_true")
    a = ap.parse_args()
    build(Path(a.out), size=a.size, zip_it=not a.no_zip)
