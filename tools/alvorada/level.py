"""Escrita do level do BeamNG: terrain.ter, info.json, MissionGroup e materiais."""
from __future__ import annotations

import math

import json
import struct
from pathlib import Path

import numpy as np
from PIL import Image

from . import config as C
from .buildings import MATERIAL_COLORS


# --------------------------------------------------------------------------
# terrain.ter (formato v9)
# --------------------------------------------------------------------------
def write_ter(path: Path, heights: np.ndarray, materials: np.ndarray,
              names: list[str]) -> None:
    u16 = np.round(np.clip(heights / C.MAX_HEIGHT, 0.0, 1.0) * 65535.0).astype("<u2")
    blob = bytearray()
    blob += bytes([9])
    blob += struct.pack("<I", C.RES)
    blob += u16.tobytes(order="C")
    blob += materials.astype("u1").tobytes(order="C")
    blob += struct.pack("<I", len(names))
    for n in names:
        raw = n.encode("utf-8")
        blob += bytes([len(raw)]) + raw
    path.write_bytes(bytes(blob))


# --------------------------------------------------------------------------
# texturas
# --------------------------------------------------------------------------
def _solid(path: Path, rgb: tuple[int, int, int], size: int = 512,
           noise: int = 0, seed: int = 0) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    arr = np.zeros((size, size, 3), dtype=np.int16)
    arr[:, :, 0], arr[:, :, 1], arr[:, :, 2] = rgb
    if noise:
        rng = np.random.default_rng(seed)
        arr += rng.integers(-noise, noise + 1, (size, size, 1), dtype=np.int16)
    Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)).save(path, optimize=True)


def write_terrain_textures(root: Path) -> dict[str, dict[str, str]]:
    """Gera as texturas dos materiais de terreno e devolve os caminhos do jogo."""
    out: dict[str, dict[str, str]] = {}
    base = root / "art" / "terrains"
    for i, (name, rgb, _gm) in enumerate(C.MATERIALS):
        _solid(base / f"t_{name}_b.png", rgb, 512, noise=5, seed=i)
        _solid(base / f"t_{name}_nm.png", (128, 128, 255), 256)
        _solid(base / f"t_{name}_r.png", (170, 170, 170), 256, noise=6, seed=100 + i)
        _solid(base / f"t_{name}_ao.png", (255, 255, 255), 256)
        _solid(base / f"t_{name}_h.png", (16, 16, 16), 256)
        gp = f"/levels/{C.LEVEL_NAME}/art/terrains"
        out[name] = {k: f"{gp}/t_{name}_{k}.png" for k in ("b", "nm", "r", "ao", "h")}
    return out


def write_object_textures(root: Path) -> None:
    base = root / "art" / "shapes" / "alvorada"
    for i, (name, rgb) in enumerate(MATERIAL_COLORS.items()):
        _solid(base / f"{name}.png", rgb, 64, noise=3, seed=500 + i)


# --------------------------------------------------------------------------
# materiais
# --------------------------------------------------------------------------
def terrain_materials_json(tex: dict[str, dict[str, str]]) -> dict:
    items = {}
    for name, _rgb, gm in C.MATERIALS:
        t = tex[name]
        items[f"{name}_id"] = {
            "class": "TerrainMaterial",
            "name": f"{name}_id",
            "internalName": name,
            "groundmodelName": gm,
            "baseColorBaseTex": t["b"],
            "baseColorBaseTexSize": 10,
            "baseColorBaseTexStrength": [1.0, 1.0],
            "baseColorMacroTex": t["b"],
            "baseColorMacroTexSize": 90,
            "baseColorDetailTex": t["b"],
            "baseColorDetailTexSize": 3,
            "normalBaseTex": t["nm"],
            "normalBaseTexSize": 10,
            "normalMacroTex": t["nm"],
            "normalMacroTexSize": 90,
            "normalDetailTex": t["nm"],
            "normalDetailTexSize": 3,
            "roughnessBaseTex": t["r"],
            "roughnessBaseTexSize": 10,
            "roughnessMacroTex": t["r"],
            "roughnessMacroTexSize": 90,
            "roughnessDetailTex": t["r"],
            "roughnessDetailTexSize": 3,
            "aoBaseTex": t["ao"],
            "aoBaseTexSize": 10,
            "heightBaseTex": t["h"],
            "heightBaseTexSize": 10,
            "macroDistances": [0, 10, 100, 1000],
            "macroDistAtten": [0, 1],
            "detailDistances": [0, 0, 50, 100],
            "detailDistAtten": [1, 1],
        }
    items[f"{C.LEVEL_NAME}_TerrainMaterialTextureSet"] = {
        "class": "TerrainMaterialTextureSet",
        "name": f"{C.LEVEL_NAME}_TerrainMaterialTextureSet",
        "baseTexSize": [512, 512],
        "detailTexSize": [256, 256],
        "macroTexSize": [256, 256],
    }
    return items


def object_materials_json() -> dict:
    items = {}
    gp = f"/levels/{C.LEVEL_NAME}/art/shapes/alvorada"
    for name, _rgb in MATERIAL_COLORS.items():
        items[name] = {
            "class": "Material",
            "name": name,
            "mapTo": name,
            "doubleSided": True,
            "Stages": [{
                "colorMap": f"{gp}/{name}.png",
                "roughnessFactor": 0.85,
                "metalnessFactor": 0.0,
                "useAnisotropic": False,
            }],
        }
    return items


# --------------------------------------------------------------------------
# MissionGroup (itens.level.json)
# --------------------------------------------------------------------------
def _write_jsonl(path: Path, items: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False))
            f.write("\n")


def write_mission_group(root: Path, spawn: tuple[float, float, float],
                        houses_shape: str | None, yaw: float = 0.0,
                        decals: list[dict] | None = None) -> None:
    main = root / "main"
    _write_jsonl(main / "items.level.json",
                 [{"class": "SimGroup", "name": "MissionGroup"}])

    mg = main / "MissionGroup"
    sub = [{"class": "SimGroup", "name": "LevelObjects"},
           {"class": "SimGroup", "name": "PlayerDropPoints"}]
    if decals:
        sub.append({"class": "SimGroup", "name": "Decal_roads"})
    _write_jsonl(mg / "items.level.json", sub)

    lo = mg / "LevelObjects"
    groups = ["infos", "sky", "terrain", "time"]
    if houses_shape:
        groups.append("misc")
    _write_jsonl(lo / "items.level.json",
                 [{"class": "SimGroup", "name": g} for g in groups])

    _write_jsonl(lo / "terrain" / "items.level.json", [{
        "class": "TerrainBlock",
        "name": "theTerrain",
        "position": [-C.WORLD / 2, -C.WORLD / 2, 0],
        "terrainFile": f"\\levels\\{C.LEVEL_NAME}\\terrain.ter",
        "materialTextureSet": f"{C.LEVEL_NAME}_TerrainMaterialTextureSet",
        "maxHeight": C.MAX_HEIGHT,
        "squareSize": C.SQ,
        "baseTexSize": 512,
        # fundo do GPS/minimapa: caminho relativo a levels/, sem barra inicial
        "minimapImage": f"levels/{C.LEVEL_NAME}/{MINIMAP_FILE}",
    }])

    if decals:
        _write_jsonl(mg / "Decal_roads" / "items.level.json", decals)

    _write_jsonl(lo / "sky" / "items.level.json", [{
        "class": "ScatterSky",
        "name": "sunsky",
        "position": [0, 0, 0],
        "skyBrightness": 40,
        "mieScattering": 1,
        "colorize": [1, 1, 1, 1],
        "colorizeGradientFile": "art/sky_gradients/default/gradient_colorize.png",
        "sunScale": [1, 1, 1, 1],
        "sunScaleGradientFile": "art/sky_gradients/default/gradient_sunscale.png",
        "ambientScale": [1, 1, 1, 1],
        "ambientScaleGradientFile": "art/sky_gradients/default/gradient_ambient.png",
        "fogScale": [1, 1, 1, 1],
        "fogScaleGradientFile": "art/sky_gradients/default/gradient_fog.png",
        "enableFogFallBack": False,
        "texSize": 2048,
        "shadowDistance": 1500,
    }])

    _write_jsonl(lo / "time" / "items.level.json", [{
        "class": "TimeOfDay",
        "name": "tod",
        "position": [0, 0, 0],
        "startTime": 0.42,
    }])

    _write_jsonl(lo / "infos" / "items.level.json", [{
        "class": "LevelInfo",
        "name": "theLevelInfo",
        "position": [0, 0, 0],
        "nearClip": 0.1,
        "visibleDistance": 4000,
        "gravity": -9.81,
        "fogDensity": 0.00012,
        "fogDensityOffset": 0.0,
        "fogAtmosphereHeight": 900.0,
        "canvasClearColor": [0.62, 0.72, 0.85, 1.0],
    }])

    if houses_shape:
        _write_jsonl(lo / "misc" / "items.level.json", [{
            "class": "TSStatic",
            "name": "casas_e_arvores",
            "position": [0, 0, 0],
            "shapeName": houses_shape,
            "scale": [1, 1, 1],
            "rotationMatrix": [1, 0, 0, 0, 1, 0, 0, 0, 1],
            # v10: NENHUM objeto tem física -- só o terreno (o chão) colide.
            # A v8/v9 usava "Visible Mesh" aqui: 102 mil triângulos de
            # trimesh viravam colisão, e muro/casa/poste bloqueavam o carro.
            "collisionType": "None",
            "deferredMaterial": False,
            "allowPlayerStep": True,
        }])

    sx, sy, sz = spawn
    _write_jsonl(mg / "PlayerDropPoints" / "items.level.json", [{
        "class": "SpawnSphere",
        "name": "spawn_default",
        "position": [sx, sy, sz],
        "dataBlock": "SpawnSphereMarker",
        "enabled": True,
        "radius": 1.0,
        "sphereWeight": 1.0,
        "indoorWeight": 1.0,
        "outdoorWeight": 1.0,
        "autoplaceOnSpawn": False,
        "isAIControlled": False,
        # local +Y = frente do objeto; girado em torno de Z pelo rumo da via
        "rotationMatrix": [math.sin(yaw), -math.cos(yaw), 0.0,
                           math.cos(yaw), math.sin(yaw), 0.0,
                           0.0, 0.0, 1.0],
    }])


MINIMAP_FILE = "alvorada_minimap.png"


def write_info(root: Path, spawns: list[dict]) -> None:
    half = C.WORLD / 2.0
    info = {
        "title": C.TITLE,
        "description": C.DESCRIPTION,
        "authors": C.AUTHORS,
        "biome": "temperate",
        "country": "BR",
        "region": "Sudeste",
        "features": "Bairro real de Sabará/MG: ruas vetorizadas do Maps viradas em "
                    "DecalRoads dirigiveis (GPS e trafego), relevo calibrado e 2.700 casas.",
        "defaultSpawnPointName": "spawn_default",
        "size": [C.WORLD, C.WORLD],
        "previews": ["preview.png"],
        "spawnPoints": spawns,
        # mapa do menu/GPS: a imagem do bairro, norte para cima, 1 px ~ 1 m
        "minimap": [{
            "file": MINIMAP_FILE,
            "size": [C.WORLD, C.WORLD],
            "offset": [-half, half],
        }],
        # Brasil: mao direita, sem virar a direita no vermelho
        "roadRules": {"rightHandDrive": True, "turnOnRed": False},
        "supportsTraffic": True,
        "supportsTimeOfDay": True,
    }
    (root / "info.json").write_text(
        json.dumps(info, ensure_ascii=False, indent=2), encoding="utf-8")


def write_sites(root: Path, roads) -> int:
    """city.sites.json (nome da rua no minimap) + map.json vazio (navgraph vem
    dos DecalRoads, como nos niveis oficiais)."""
    from . import decals as D

    sites = D.sites_json(roads)
    (root / "city.sites.json").write_text(
        json.dumps(sites, ensure_ascii=False), encoding="utf-8")
    (root / "map.json").write_text(
        json.dumps({"segments": {}}, indent=2), encoding="utf-8")
    return len(sites["zones"])


def write_art(root: Path, dae: str | None, tex: dict) -> None:
    tdir = root / "art" / "terrains"
    tdir.mkdir(parents=True, exist_ok=True)
    (tdir / "main.materials.json").write_text(
        json.dumps(terrain_materials_json(tex), ensure_ascii=False, indent=1),
        encoding="utf-8")

    sdir = root / "art" / "shapes" / "alvorada"
    sdir.mkdir(parents=True, exist_ok=True)
    (sdir / "main.materials.json").write_text(
        json.dumps(object_materials_json(), ensure_ascii=False, indent=1),
        encoding="utf-8")
    if dae:
        (sdir / "casas.dae").write_text(dae, encoding="utf-8")
