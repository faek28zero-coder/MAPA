"""Parâmetros globais do mapa."""
from __future__ import annotations

# --- Terreno / mundo -------------------------------------------------------
WORLD = 2048.0          # tamanho do mundo em metros (m x m)
RES = 2048              # amostras por eixo -> squareSize = 1.0 m
SQ = WORLD / RES        # 1.0 m
MAX_HEIGHT = 190.0      # altura usada para normalizar o .ter (metros)
SEED = 20261130
MAX_GRADE = 0.20        # rampa máxima admitida nas vias (20 %)
# v13: tetos por rua no setor do morro (Fernando: "de bike é difícil subir")
STEEP_ROADS = {"Rua Faria Pereira": 0.45, "Rua Campanhã": 0.30,
               "Rua Jaboticatubas": 0.30}

# --- v13: trincheira do vale SE --------------------------------------------
# O fundo de vale real entra pelo SE: desce a Rua Faria Pereira (55/57) até o
# encontro (494,-74), segue o corredor SW (item 66) e morre na bifurcação do
# X (410,-3), que é o nó BAIXO (o "final da Campanhã" de onde sobe o morro).
# Com um eixo só (Avenida Cardoso) o canto SE virava planalto; no real é bacia
# cercada de morro (vistas 3D do Google; teste do Fernando na v12).
TRENCH_PTS = [(410.0, -3.2),     # nó do X (Campanhã × Faria Pereira) - BAIXO
              (494.2, -73.8),    # encontro das descidas (fundo)
              (154.3, -279.3)]   # corredor SW da Faria Pereira
TRENCH_FLOOR = 55.0             # D efetivo no fundo (~781 m de altitude)
TRENCH_HANDOFF = 200.0          # a SW, o piso entrega p/ o campo antigo

# --- Identidade do mod -----------------------------------------------------
LEVEL_NAME = "alvorada_sabara"
TITLE = "Alvorada (Sabar\u00e1 / MG) \u2014 tra\u00e7ado real"
AUTHORS = "Arena.ai Agent Mode"
DESCRIPTION = (
    "Bairro Alvorada, em Sabar\u00e1 (MG), com a malha vi\u00e1ria vetorizada de uma "
    "captura do Google Maps: 31 km de ruas reais costuradas em DecalRoads "
    "dirig\u00edveis (GPS e tr\u00e1fego de AI funcionando), a Avenida Cardoso de Menezes "
    "no fundo do vale e a Rua Florestal subindo o morro at\u00e9 a casa n\u00b0 608, "
    "que \u00e9 o ponto de spawn. Cotas calibradas pelas imagens de rua."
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
