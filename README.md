# Alvorada — Sabará / MG (mapa para BeamNG.drive)

Mod de mapa jogável do **bairro Alvorada, em Sabará (MG)**, com a **malha viária
real do bairro** vetorizada de uma captura do Google Maps: **52 km de ruas
traçadas rua por rua** (34,6 km delas dentro do mapa), a **Avenida Cardoso de
Menezes** correndo no fundo do vale
e a **Rua Florestal** subindo o morro até a **casa nº 608**, que é o ponto de
spawn.

![planta do bairro](docs/mapa_alvorada.png)

![recorte do level](docs/mapa_preview.png)

## O que tem no mapa

| item | valor |
|---|---|
| área | 2048 m × 2048 m (4,2 km²) |
| terreno | 2048 × 2048 amostras, célula de 1 m |
| altimetria | **770 m** na Avenida Cardoso → **856 m** no topo do morro |
| desnível | ~86 m, encostas de 10–20 % (p99 das ruas = 20 %) |
| malha viária | **529 trechos, 34,6 km** de ruas (traçado real, recortado no mapa) |
| vias nomeadas | 32 ruas com o nome real do bairro (Rua Florestal, R. Guaraçiaba\*, R. Elói Mendes, R. Baldim, R. Jaboticatubas\*, Rodovia MG-05, Av. Cardoso de Menezes…) |
| construções | 2.675 casas (1–2 pavimentos, telha ou laje), 120 mil triângulos no total |
| vegetação | 2.600 árvores (morro a leste, encostas, quintais) |
| mobiliário urbano | meio-fio (13 cm) + calçada, muro de lote (2 m, com vãos de portão) e postes de 36 em 36 m, nas ruas até 650 m do spawn |
| materiais | asfalto, calçada, terra, grama, rocha (com groundmodel do engine) |

\* nomes atribuídos automaticamente pelo rúbulo do mapa; onde o traçado foi
partido em muitos trechos, o nome pode cobrir só parte da via.

## Instalar no jogo

1. Baixe `dist/Alvorada_Sabara_MG.zip` (**não** descompacte).
2. Coloque em:
   `%LOCALAPPDATA%\BeamNG.drive\<versão>\mods\`
   (ex.: `C:\Users\SeuUsuario\AppData\Local\BeamNG.drive\0.36\mods\`)
3. Abra o jogo → **Freeroam / Selecionar mapa** → *Alvorada (Sabará / MG)*.
   O carro nasce na Rua Florestal, em frente à casa nº 608.
4. Desça a Florestal (a rua desce o morro em curva) até a Avenida Cardoso e
   siga para o vale.

> Se o mapa não aparecer, ative o mod no **Mod Manager**.
> Para editar: `F11` (World Editor) → *File → Open Level*.

## De onde vem a geometria (e o que é real)

### Ruas — **vetorizadas do mapa**

`tools/alvorada/trace.py` lê uma captura do Google Maps (estilo padrão, ruas em
cinza-azulado sobre fundo creme), separa a malha viária por cor,
**esqueletoniza**, converte o esqueleto em polilinhas (grafo + Douglas-Peucker),
fecha os vãos deixados por rótulos e pelo pino do Maps e converte para metros
com **1 px = 1,55 m** (calibrado pelo espaçamento típico de quadra, ~60–70 m).
O resultado fica versionado em `tools/alvorada/data/ruas_tracejadas.json`
(529 trechos, 34,6 km depois do recorte), então **o build não precisa da imagem**.

Precisão esperada do traçado: **±10 %** (é vetorização de imagem, não dado
geodésico).

### Altimetria — **calibrada com as imagens de rua**

O sandbox onde o mapa foi gerado só tem acesso a GitHub/PyPI — **não** dá para
baixar SRTM/DEM (OpenTopoData, Open-Elevation, tiles Terrarium e Overpass
respondem bloqueados). Então as cotas foram **calibradas por referências
observáveis**, não inventadas:

| referência | cota | como foi obtida |
|---|---|---|
| Rua Florestal, nº 584 e 620 | **811 m / 808 m** | a URL do Street View carrega a altitude da câmera (`…,811a,…` e `…,808a,…`) |
| Avenida Cardoso de Menezes | **770 m** (datum 0 m do level) | adotada como a via mais baixa do bairro; fica ~40 m abaixo da Florestal |
| topo do morro a leste | **856 m** | perfil de encosta a partir do datum + morro florestado |
| curvas de 800 m do mapa de relevo | coerentes | o bairro (813–826 m) e o morro (820–856 m) cruzam a cota 800 m como no mapa |

O campo de altura é construído a partir do **eixo do vale**, que é a própria
Avenida Cardoso traçada do mapa: a cota cresce com a distância até esse eixo
(`PROFILE_D` / `PROFILE_H` em `terrain.py`), com espigões/grotas de ruído,
morros gaussianos e o fundo de vale aplainado. As ruas são depois **cortadas no
terreno** com perfil longitudinal suavizado e rampa limitada a 20 %.

Resultado medido no build:

* pino da casa 608 → **813 m** (alvo: 810 m, das imagens de rua);
* Avenida Cardoso → 771 m; topo → 856 m;
* rampas: mediana 3,7 %, p90 12,6 %, p99 20 % — ladeira de Sabará mesmo;
* desvio entre o eixo das ruas e o terreno carvado: 0,00 m (p95).

O que **não** é medida real: a *forma* da encosta entre as curvas (só as cotas
âncora são reais). Sem um DEM da região não há como garantir o perfil exato de
cada rua.

## Como foi feito (pipeline)

Tudo é gerado por código, sem Blender nem modelador 3D:

```
tools/
  alvorada/
    config.py       parâmetros (mundo, altura máxima, materiais, rampa máxima)
    trace.py        captura do Maps -> polilinhas -> JSON (esqueleto + grafo)
    data/           ruas_tracejadas.json (geometria versionada)
    layout.py       eixo do vale, pino da casa 608, spawn, rede de Road
    noise.py        value noise / ridged
    terrain.py      encosta calibrada (perfil por distância ao eixo do vale)
    roads.py        perfil longitudinal, corte/aterro, materiais do terreno
    buildings.py    casas (com LOD por distância), árvores, casa nº 608
    collada.py      escritor .dae (Collada 1.4.1, Z-up, metros)
    level.py        terrain.ter v9, info.json, items.level.json, materiais
    preview.py      planta do bairro (hipsometria + hillshade) e SVG
    build.py        orquestra tudo e monta o .zip
  validate_level.py valida .ter, JSONs, .dae e o pacote
```

Pipeline de 7 passos (`alvorada/build.py`):

1. malha viária real (`layout.network()` — 34,6 km);
2. relevo base calibrado (`terrain.base_height`);
3. perfis das ruas + corte/aterro + mapa de materiais (`roads.py`);
4. casas, árvores e a casa nº 608 (`buildings.py`);
5. arquivos do level: `terrain.ter` v9, `info.json`, `items.level.json`;
6. imagens: planta hipsométrica (`docs/mapa_alvorada.png`), recorte 16:9 do
   level (`preview.png`), SVG/GeoJSON das ruas;
7. pacote `dist/Alvorada_Sabara_MG.zip`.

## Refazer o build

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd tools && ../.venv/bin/python -m alvorada.build          # ~15 s, gera level + zip
cd .. && .venv/bin/python tools/validate_level.py          # confere tudo
```

Refazer o **traçado** a partir de outra captura do Maps:

```bash
cd tools && ../.venv/bin/python -m alvorada.trace --image ~/captura.png --debug /tmp/dbg.png
```

(opcional `--out` para outro JSON; a janela, a escala e os nomes ficam no topo
de `trace.py` — `CROP`, `PX_M`, `NAMES`).

## Avisos e limites

* **Não foi testado dentro do BeamNG** neste ambiente (só há validação
  estrutural do `.ter`, dos JSONs, do `.dae` e do `.zip`).
* O traçado é aproximado (±10 %) e os **nomes de rua são parciais** — a
  atribuição automática depende de o traçado não estar fragmentado no ponto do
  rótulo.
* As cotas são **calibradas por âncoras observadas**, não um DEM: a *forma*
  fina do terreno é modelada.
* Casas são blocos paramétricos (não há fachadas reais do bairro); chão de
  asfalto é material de terreno (sem `DecalRoad`), então a aderência vem do
  groundmodel `asphalt` do material *asfalto*.
* Casas, muros e postes são **malha estática sem colisão** (um `TSStatic` só,
  sem malha de colisão): dá para atravessar. Para colisão de verdade seria
  preciso um DAE só de colisão + `collisionType` por objeto.

## Próximos passos possíveis

1. `DecalRoad` sobre as ruas (asfalto com grip e textura de verdade).
2. `Forest` nativo do engine no lugar das árvores em malha única.
3. Comércio de esquina, marquises e caixa d'água (as fotos mostram muito muro).
4. DEM real (SRTM/ALOS) assim que houver acesso a dados topográficos → cotas
   exatas rua por rua.
5. Rio das Velhas e a serra ao fundo do mapa.
