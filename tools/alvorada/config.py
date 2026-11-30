"""Parâmetros globais do mapa."""
from __future__ import annotations

# --- Terreno / mundo -------------------------------------------------------
WORLD = 2048.0          # tamanho do mundo em metros (m x m)
RES = 2048              # amostras por eixo -> squareSize = 1.0 m
SQ = WORLD / RES        # 1.0 m
MAX_HEIGHT = 190.0      # altura usada para normalizar o .ter (metros)
SEED = 20261130

# --- Identidade do mod -----------------------------------------------------
LEVEL_NAME = "alvorada_sabara"
TITLE = "Alvorada (Sabar\u00e1 / MG) \u2014 Avenida Cardoso"
AUTHORS = "Arena.ai Agent Mode"
DESCRIPTION = (
    "Reconstru\u00e7\u00e3o jog\u00e1vel do bairro Alvorada, em Sabar\u00e1 (MG), com a "
    "Avenida Cardoso como fundo de vale e as ruas subindo os morros. "
    "Inclui a Rua Florestal e a casa n\u00b0 608 (ponto de spawn)."
)

# --- Cores dos materiais de terreno (RGB) ----------------------------------
MATERIALS = [
    # (internalName, cor, groundmodel)
    ("asfalto", (58, 58, 60), "asphalt"),
    ("calcada", (150, 147, 140), "concrete"),
    ("terra", (120, 96, 68), "dirt"),
    ("grama", (74, 96, 44), "grass"),
    ("rocha", (124, 120, 112), "rock"),
]
MAT_ASFALTO, MAT_CALCADA, MAT_TERRA, MAT_GRAMA, MAT_ROCHA = range(5)
