# Alvorada — Sabará / MG (mapa para BeamNG.drive)

Mod de mapa jogável do **bairro Alvorada, em Sabará (MG)**, feito a partir da
topografia do lugar: a **Avenida Cardoso** corre no fundo do vale (a cota mais
baixa) e as ruas sobem os morros em curvas de nível, ligadas por ladeiras.
O ponto de spawn é a **casa nº 608 da Rua Florestal**.

![vista 3D](docs/mapa_3d.png)

![planta](docs/mapa_alvorada.png)

## O que já está pronto

| item | valor |
|---|---|
| área | 2048 m × 2048 m (4,2 km²) |
| terreno | 2048 × 2048 amostras, célula de 1 m, altura máx. 158 m |
| desnível | ~0 m na várzea até ~158 m nos espigões (encostas de 20–35 %) |
| malha viária | 64 vias, ~38,6 km, com corte/aterro e calçada |
| construções | 1.010 casas (1–2 pavimentos, telhado de telha ou laje) |
| vegetação | 1.200 árvores nas encostas e nos vazios |
| materiais de terreno | asfalto, calçada, terra, grama, rocha (com groundmodel) |

## Instalar no jogo

1. Baixe `dist/Alvorada_Sabara_MG.zip` (não descompacte).
2. Coloque em:
   `%LOCALAPPDATA%\BeamNG.drive\<versão>\mods\`
   (ex.: `C:\Users\SeuUsuario\AppData\Local\BeamNG.drive\0.36\mods\`)
3. Abra o jogo → **Freeroam / Selecionar mapa** → *Alvorada (Sabará / MG)*.
   O carro nasce em frente à casa nº 608, no alto da Rua Florestal.
4. Desça a Rua Florestal em zigue-zague até a Avenida Cardoso e explore.

> Se o mapa não aparecer, ative o mod no **Mod Manager** do jogo.
> Para editar: `F11` (World Editor) → *File → Open Level*.

## Como foi feito

Tudo é gerado por código, sem depender de software de modelagem:

```
tools/
  alvorada/
    config.py       parâmetros (tamanho do mundo, altura máxima, materiais)
    noise.py        ruído procedural (value noise / ridged)
    terrain.py      relevo: vale encaixado + morros + grotas + várzea plana
    roads.py        perfil longitudinal das ruas, corte/aterro e materiais
    contours.py     extrai as ruas das CURVAS DE NÍVEL (marching squares)
    layout.py       avenida de fundo de vale, Rua Florestal, campo, quadras
    buildings.py    casas, árvores e a casa nº 608
    collada.py      escritor de .dae (Collada 1.4.1, Z-up, metros)
    level.py        terrain.ter v9, info.json e os items.level.json
    preview.py      planta do bairro (PNG) e SVG das ruas
    render3d.py     vista em perspectiva por ray marching (prévia)
    build.py        orquestra tudo e monta o .zip
  validate_level.py valida .ter, JSONs, .dae e o pacote
```

Pipeline:

1. **relevo** — vale com eixo sinuoso, encostas de 20–35 %, morros, grotas e
   várzea aplainada junto ao córrego;
2. **ruas** — as vias de encosta são extraídas das **curvas de nível** do
   terreno (a cada 16 m), cortadas nos limites do mapa e ligadas por ladeiras
   radiais — é o padrão real de ocupação de morro em BH/Sabará;
3. **terraplenagem** — cada rua recebe perfil suavizado, rampa máxima de 13 %,
   alturas empatadas nos cruzamentos, e o terreno é cortado/aterrado
   (transformada de distância) com talude de 11 m;
4. **materiais** — asfalto na pista, calçada no meio-fio, terra/rocha nas
   encostas íngremes, grama no resto;
5. **ocupação** — casas alinhadas às ruas (afastamento de 3,6–5,6 m do meio-fio),
   árvores nas encostas livres;
6. **exportação** — `terrain.ter` (formato v9), `main/MissionGroup` do BeamNG,
   materiais PBR de terreno com texturas geradas, `.dae` das construções.

Rebuild:

```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
cd tools && ../.venv/bin/python -m alvorada.build
.venv/bin/python tools/validate_level.py     # confere tudo
```

Saídas: `build/levels/alvorada_sabara/` (level cru), `dist/Alvorada_Sabara_MG.zip`
(mod), `docs/` (imagens, SVG e GeoJSON das ruas).

## Avisos importantes (leia antes de cobrar fidelidade)

* **Não tenho acesso ao Google Maps nesta sessão** (só GitHub/PyPI). O traçado é
  uma **reconstrução paramétrica plausível** de um bairro de encosta de Sabará,
  não um levantamento do bairro real. A topologia (vale baixo + ruas em curva de
  nível + ladeiras + casa no alto) segue o que você descreveu; o desenho exato
  das ruas **não** corresponde ao Alvorada de verdade.
* Nomes de ruas são **fictícios** (gerados), exceto **Avenida Cardoso** e
  **Rua Florestal**, que vieram do seu pedido.
* A casa nº 608 é uma casa genérica de 2 pavimentos marcada no mapa — não é a
  casa real.
* Não consigo rodar o BeamNG aqui, então o level não foi testado no jogo. O
  arquivo `.ter`, os `items.level.json`, os materiais e o `.dae` foram validados
  estruturalmente (`tools/validate_level.py`), não visualmente.

### Como deixar fiel ao bairro real

1. Mande um **print do Google Maps** (satélite ou mapa, com escala) do Alvorada,
   de preferência pegando a Avenida Cardoso e a Rua Florestal inteiras.
2. Eu traço as ruas de verdade sobre esse print (ou você edita
   `tools/alvorada/layout.py`) e o terreno se ajusta sozinho, porque o corte e
   as casas são derivados do traçado.
3. Alternativa: dentro do jogo, `F11` → *Terrain Editor* para esculpir e
   *Road Tool* para refazer vias sobre o terreno já pronto.

## Estrutura do level

```
levels/alvorada_sabara/
  info.json                  título, tamanho, spawn e preview
  preview.png                imagem da tela de seleção
  terrain.ter                heightmap + mapa de materiais (v9)
  art/terrains/              materiais PBR do terreno + texturas geradas
  art/shapes/alvorada/       casas.dae, materiais e texturas dos objetos
  main/MissionGroup/         TerrainBlock, Scenery, TimeOfDay, LevelInfo
                             e PlayerDropPoints (spawn_default)
```

## Próximos passos possíveis

* ruas com **DecalRoad** (asfalto com textura e faixa central) em vez de só
  material de terreno;
* **Forest items** nativos (árvores com LOD) no lugar das árvores em malha;
* muros de arrimo, postes, calçamento e comércio na avenida;
* traçado real a partir de print/OSM;
* versão com o **rio das Velhas** e a serra ao fundo.
