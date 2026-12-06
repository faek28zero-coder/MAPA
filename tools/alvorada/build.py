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
from . import decals, layout, level, minimap, preview, terrain
from .buildings import Builder
from .roads import carve, compute_profiles

REPO = Path(__file__).resolve().parents[2]


def build(out_root: Path, size: int = 2048, zip_it: bool = True) -> dict:
    rng = np.random.default_rng(C.SEED)

    print("1/7 malha vi\u00e1ria real (tra\u00e7ado do Maps)...")
    road_list = layout.network()
    print(f"    {len(road_list)} trechos, "
          f"{sum(r.length for r in road_list) / 1000:.1f} km de vias")

    print("2/7 relevo base (encosta calibrada pela rua da casa 608)...")
    X, Y = terrain.coords()
    ax, pino = layout.axis_from(road_list), layout.pin()
    d_rua, p_rua = terrain.calibrate_street(ax, pino, road_list)
    print(f"    rua em frente à casa 608 ({p_rua[0]:.0f},{p_rua[1]:.0f}), a {d_rua:.0f} m "
          f"do pino do Maps -> cota-alvo {terrain.AVE_ALTITUDE + terrain.PIN_RISE:.0f} m")
    road_dist = terrain.road_distance(road_list)
    base = terrain.base_height(X, Y, rng, ax, pino, road_dist=road_dist)
    compute_profiles(road_list, base)
    # v15: trechos de exibição (divididos nos pontos de troca de nome) também
    # guiam os RÓTULOS das imagens -- cada nome fica só no trecho da sua rua.
    display = decals.display_roads(road_list)

    print("3/7 corte do terreno (ruas, cal\u00e7adas, encostas)...")
    heights, materials = carve(base, road_list)

    print("4/7 casas e \u00e1rvores...")
    builder = Builder(heights, rng)
    builder.run(road_list, layout.casa_608(road_list))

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

    # DecalRoads: e deles que saem o GPS, o trafego de AI e o desenho das vias.
    # v11: decals/zonas usam as vias de EXIBICAO (copias divididas nos pontos
    # de troca de nome, nomes oficiais do Maps); terreno/carve/casas ficam com
    # as vias originais (grafo da v9 intocado).
    decal_items = decals.decals(display)
    n_zonas = level.write_sites(lvl, display)
    print(f"    {len(decal_items)} decal roads, {n_zonas} zonas de nome de rua")

    # ponto de spawn: na Rua Florestal, em frente \u00e0 casa n\u00ba 608
    sx, sy, sz, _, _, yaw = layout.spawn(road_list)
    level.write_mission_group(lvl, spawn=(float(sx), float(sy), sz), yaw=yaw,
                              houses_shape=shapes, decals=decal_items)
    level.write_info(lvl, [
        {"name": "Casa n\u00ba 608 \u2014 Rua Florestal",
         "objectname": "spawn_default", "preview": "preview.png"},
    ])

    print("6/7 imagens...")
    docs = REPO / "docs"
    docs.mkdir(exist_ok=True)

    # planta do bairro: hipsometria + sombreamento + nomes de rua
    raw = preview.render(heights, materials, builder.houses, builder.trees, size=size)
    top = preview.compose(_plant_base(raw, size), road_list, builder.casa,
                          (float(sx), float(sy)), labels=False)
    top = _plant_crop(top, road_list)
    top.save(docs / "mapa_alvorada.png", optimize=True)

    # imagem do level (16:9): recorte da planta centrado no bairro
    plain = preview.compose(raw.copy(), road_list, builder.casa,
                            (float(sx), float(sy)), header=False,
                            label_roads=display)
    hero = preview.level_preview(plain, (float(sx), float(sy)))
    hero.save(lvl / "preview.png", optimize=True)
    hero.save(docs / "mapa_preview.png", optimize=True)

    # fundo do GPS/minimapa: norte para cima, 1 px ~ 1 m
    # v15: sem os POIs do Google (o ícone "casa" de um comércio não é a casa
    # 608) e com a casa/spawn marcados no lugar certo, igual ao preview.
    minimap.write(lvl / level.MINIMAP_FILE, heights, materials, road_list,
                  builder.houses, builder.trees, size=2048,
                  casa=builder.casa, spawn=(float(sx), float(sy)))
    minimap.write(docs / "mapa_gps.png", heights, materials, road_list,
                  builder.houses, builder.trees, size=2048,
                  casa=builder.casa, spawn=(float(sx), float(sy)))

    # v11: documentação com os nomes oficiais (mesmos decals/zonas do level)
    preview.write_svg(docs / "ruas_alvorada.svg", display, builder.houses,
                      builder.casa, (float(sx), float(sy)))

    (docs / "ruas_alvorada.geojson").write_text(
        json.dumps(_geojson(display, builder), ensure_ascii=False), encoding="utf-8")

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

    gmax = 0.0
    for r in road_list:
        seg = np.hypot(*np.diff(r.pts, axis=0).T)
        gmax = max(gmax, float(np.max(np.abs(np.diff(r.z)) / np.maximum(seg, 1e-6))))
    mesa = float(np.mean(heights >= heights.max() - 0.25))

    stats = {
        "casas": len(builder.houses),
        "casas_candidatas_descartadas": builder.skipped["casa"],
        "muros_fora_da_via": builder.skipped["muro"],
        "postes_fora_da_via": builder.skipped["poste"],
        "arvores": len(builder.trees),
        "ruas": len(road_list),
        "decal_roads": len(decal_items),
        "zonas_de_nome": n_zonas,
        "comprimento_viario_m": round(sum(r.length for r in road_list)),
        "triangulos_objetos": sum(len(v) for v in builder.mesh.tris.values()),
        "altura_min": float(heights.min()),
        "altura_max": float(heights.max()),
        "altitude_avenida_m": terrain.AVE_ALTITUDE,
        "altitude_spawn_m": round(terrain.AVE_ALTITUDE + float(layout.spawn(road_list)[2] - 1.7), 1),
        "rampa_max_pct": round(100 * gmax, 1),
        "plato_no_topo_pct": round(100 * mesa, 2),
        "altitude_topo_m": round(terrain.AVE_ALTITUDE + float(heights.max()), 1),
    }
    print(json.dumps(stats, indent=2, ensure_ascii=False))
    return stats


def _plant_crop(img, roads, margin: int = 70, out: int = 1500):
    """Recorta a planta na área do bairro (senão é 2/3 de morro vazio)."""
    from PIL import Image

    s = img.size[0] / __import__("alvorada.config", fromlist=["WORLD"]).WORLD
    pts = np.concatenate([r.pts for r in roads])
    x0 = (pts[:, 0].min() + 1024) * s - margin
    x1 = (pts[:, 0].max() + 1024) * s + margin
    y0 = (1024 - pts[:, 1].max()) * s - margin
    y1 = (1024 - pts[:, 1].min()) * s + margin
    box = (max(0, int(x0)), max(0, int(y0)), min(img.size[0], int(x1)), min(img.size[1], int(y1)))
    return img.crop(box).resize((out, out), Image.LANCZOS)


def _plant_base(raw, size: int):
    """Base da planta: a captura do Google (norte para cima) + relevo fora dela."""
    from PIL import Image

    capt = minimap._capture_layer(size)
    if capt is None:
        return raw.copy()
    return Image.alpha_composite(raw.convert("RGBA"), capt).convert("RGB")


def _geojson(roads, builder) -> dict:
    feats = []
    for r in roads:
        feats.append({
            "type": "Feature",
            "properties": {"nome": r.name, "tipo": r.kind,
                           "largura_m": round(r.half_width * 2, 1),
                           "altitude_m": round(terrain.AVE_ALTITUDE + float(np.mean(r.z)), 1)
                           if r.z is not None else None},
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
                           "fonte": "tra\u00e7ado vetorizado de captura do Google Maps",
                           "altitude_avenida_m": terrain.AVE_ALTITUDE,
                           "aviso": "geometria aproximada (\u00b110 %); cotas modeladas"},
            "features": feats}


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(REPO / "build"))
    ap.add_argument("--size", type=int, default=2048)
    ap.add_argument("--no-zip", action="store_true")
    a = ap.parse_args()
    build(Path(a.out), size=a.size, zip_it=not a.no_zip)
