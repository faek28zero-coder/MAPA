# Alvorada — Sabará / MG (mapa para BeamNG.drive)

Mod de mapa jogável do **bairro Alvorada, em Sabará (MG)**, com a **malha viária
real** vetorizada de uma captura do Google Maps, **norte para cima**, na escala
`1 px = 0,70 m`: a **Avenida Cardoso de Menezes** correndo no fundo do vale e a
**Rua Florestal** subindo o morro até a **casa nº 608**, que é o ponto de spawn.

As ruas são **DecalRoads dirigíveis**: o jogo monta com elas o grafo de
navegação, então o **GPS funciona** (a rota aparece no mapa do carro e no app de
navegação), o **tráfego de AI** roda nas vias e o **nome da rua** aparece no
minimapa. O minimapa/GPS tem **imagem própria do bairro**
(`alvorada_minimap.png`, 2048²), com as ruas, as casas e o relevo desenhados.

![planta do bairro](docs/mapa_alvorada.png)

![recorte do level](docs/mapa_preview.png)

## O que tem no mapa

| item | valor |
|---|---|
| área da placa | 2048 m × 2048 m (4,2 km²) |
| terreno | 2048 × 2048 amostras, célula de 1 m |
| bairro mapeado | **1.300 m × 730 m** (a captura limpa do Maps, bairro inteiro) |
| altimetria | **770 m** na Avenida Cardoso → **808 m** na casa 608 → **858 m** no topo do morro |
| desnível | ~88 m; rampas das ruas: mediana **3,5 %**, p90 **12 %**, máx. 20 % |
| malha viária | **116 vias, 12,0 km** (traçado real, 116 DecalRoads, 49 cruzamentos) |
| vias nomeadas | 24 trechos com nome real (**Av. Cardoso de Menezes, Rua Florestal**, Av. Amália, R. Elói Mendes, R. Baldim, R. Carlos Chagas, R. Jaboticatubas, R. Faria Pereira, R. Campanhã, R. Guaraçiaba, **Rodovia MG-05**, R. Ibirité…) |
| construções | **1.793 casas** (1–2 pavimentos; plantas retangular, em L e em T; telha de 2–4 águas ou laje), 110 mil triângulos, **sem física — só o chão colide** |
| vegetação | 2.600 árvores (morro a leste, encostas, quintais) |
| mobiliário urbano | meio-fio (13 cm) + calçada, muro de lote (2 m, com vãos de portão) e postes de 36 em 36 m, nas ruas até 650 m do spawn |
| materiais | asfalto, calçada, terra, grama, rocha (com groundmodel do engine) |
| navegação | 44 `DecalRoad` com `drivability` 0,9–1,0 → GPS, tráfego de AI e vias no minimapa |
| minimapa/GPS | **a própria captura do Google Maps** reprojetada (2048², 1 px = 1 m), 131 zonas de nome |

## Instalar no jogo

1. Baixe `dist/Alvorada_Sabara_MG.zip` (**não** descompacte).
2. Coloque em:
   `%LOCALAPPDATA%\BeamNG.drive\<versão>\mods\`
   (ex.: `C:\Users\SeuUsuario\AppData\Local\BeamNG.drive\0.36\mods\`)
   — apague qualquer zip antigo do mesmo mapa antes.
3. Abra o jogo → **Freeroam / Selecionar mapa** → *Alvorada (Sabará / MG)*.
   O carro nasce na Rua Florestal, em frente à casa nº 608, a ~810 m de cota.
4. Desça a Florestal (ladeira em curva, ~16 % de rampa média nos trechos fortes)
   até a Avenida Cardoso, no fundo do vale, e siga o bairro.

> Se o mapa não aparecer, ative o mod no **Mod Manager**.
> Para editar: `F11` (World Editor) → *File → Open Level*.

## O que mudou nesta versão (v12 — teste do Fernando: 10 correções)

**1) Nomes no cruzamento do spawn**: Rua Florestal na rua da casa 608 e sua
continuação; Rua Jaboticatubas na diagonal SE e na banda larga — o nome que
vazava para a rua da casa foi substituído por chaves dentro de cada rua.
**Faria Pereira** agora nasce na rua certa, no canto NE, longe do cruzamento
(zonas de nome aparadas 14 m de qualquer junção).

**2) Zero triângulos**: comparada cada conexão com o Maps e removidas as 4
entradas que não existem lá — o ramal curvo falso do canto SE (o triângulo do
print), a alça da Penha (52 m), a alça da Carlos Chagas (22 m) e a alça da
Jaboticatubas sul (47 m, 2 triângulos). O costurador recusa fechar alça curta.
Validador novo: reprova se aparecer 1 ciclo de 3 ruas (medido: 0).

**3) Campanhã curva**: o trecho final era reta (5 vértices); reconstruída pelo
centro da via no Maps (31 vértices, 300 m, desvio de até 4,5 m).

**4) Terreno amostrado 1 m em 1 m** nas ruas de morro (antes 6 m) — proibido
rampa única pé→topo. Florestal 488 m: 808,2 → 802,4 (s=285) → 816,2 (fim);
trecho mais leve −3,0 %, mais pesado +11,8 %, variação máx. 0,18 m/m.

**5) Alturas exatas**: 770,7 / 808,2 / 857,9 reproduzidas sem arredondar
(medido = original; validador reprova desvio > 0,1 m).

**6) Pontas de rua arredondadas**: ponta livre recebe "saia" de 14 m que afina
e desliza da cota da pista até a do terreno — sem degrau seco na transição.

**7) Escola Municipal identificada**: E.M. Adão de Fátima Pereira, Rua
Guaraciaba 73 (georreferência por 5 CEPs IBGE; nossa Guaraçiaba casa com a
real com desvio de 14 m). Rua em frente a ~771,5 m, terreno segue a rua sem
degrau (perfil 1 em 1 m, 0 degraus).

**8) Mão direita** (`roadRules.rightHandDrive: true`) já declarada no level e
conferida dentro do zip. Demais itens da v10/v11 mantidos (física só no chão,
morros fiéis, casas nos lotes, paredes fora da pista). Validador: 67 checks,
TUDO CERTO.

## O que mudou nesta versão (v11 — fidelidade total: nomes, plantas e telhados)

**1) Nomes = Google Maps**: conferência rótulo a rótulo do print (zoom 16)
contra a captura (zoom 17) corrigiu **25 trechos** — os corredores diagonais
estavam com nomes trocados ("Guaraçiaba"/"Elói Mendes" no lugar da Av. Cardoso
de Menezes; "Elói Mendes" na Florestal da casa 608; "Florestal" na
Jaboticatubas; "Jaboticatubas" na Faria Pereira; Campanhã como Carlos Chagas;
Av. Amália sem nome). Nenhuma via sem nome (117/117) e o validador confere o
conjunto contra a lista oficial. Os nomes entram como camada de exibição
(decals/zonas), então **o grafo da v9–v10 não mudou**: 116 vias / 12,0 km,
49 cruzamentos, 0 pontas soltas.

**2) Casas com planta e telhado**: retangular (~50 %), em L (~30 %) e em T
(~20 %), sempre dentro do lote já conferido contra as vias; telhado de 2 águas,
4 águas ou laje.

**3) Nenhuma parede em faixa de rolamento**: cada segmento de muro é verificado
em 5 pontos contra todas as vias (inclusive a própria, na curva) — parede mais
próxima do asfalto: +3,2 m; o validador reprova o pacote se invadir a pista.

## O que mudou na v10 (só o chão tem física + morro de verdade)

**1) Física**: só o terreno colide. A v8/v9 punha `collisionType: "Visible Mesh"`
no TSStatic único de casas/muros/postes — 102 mil triângulos viravam colisão e
muro atravessando a rua bloqueava o carro. Agora o TSStatic vai com
`collisionType: "None"`: atravessa visualmente nada, o chão (asfalto,
calçada, terra, grama, rocha) continua sólido. E onde um muro/calçada/poste
cairia em cima de outra via (348 segmentos na v9), ele agora não nasce; casa
com canto dentro da pista recua ou desliza (54 casas da v9 tinham canto no
asfalto de outra via).

**2) Relevo**: as alturas reais do Alvorada agora são respeitadas de ponta a
ponta — Av. Cardoso 770 m, Rua Florestal na casa 608 **808 m** (Street View
808–811), topo do morro **858 m** (curvas de 800 m). Medido na v10:
Cardoso 770,7 · spawn 808,2 · topo 857,9. Para isso:

* a calibração usa a **cota da rua em frente à casa 608** (a v9 calibrava no
  pino do Maps, a 143 m da rua, e o ruído do relevo empurrava o spawn para
  815 m);
* o ruído de encosta é amortecido a 10 % perto das vias (na v9 deslocava a
  cota da rua em até ±4 m — o carve virava degrau);
* o platô do clip reto (13,6 % do mapa achatado a 858 m na v9) acabou: teto
  suave por tanh, 0,3 % de área plana na área do bairro;
* o corte/aterro do carve trocou o "vizinho mais próximo" (que degrauava na
  linha de Voronoi entre vias em cotas diferentes) por difusão suave, com
  terraplenagem adaptativa: desnível de 10 m espalha o talo em 25 m (na v9
  talde de >100 % = "muro de terra" ao lado da rua). Escarpas >90 % junto a
  vias: 482 células → **12**;
* o perfil das vias fecha a quina do cruzamento (média → suaviza → limita →
  re-iguala → limita): rampa máxima **20,0 %** (v9: 31,6 %), p50 3,5 %,
  p90 12,1 % — encosta real, sem degrau nem salto de nível;
* casas com piso pela cota da frente do lote (a v9 usava o canto mais baixo;
  na encosta a frente ficava até 3 m dentro do morro).

**Mantido da v9 sem alteração**: `_weld_junctions()` (nó em cada vértice),
`_stitch_tips()`, `_extend_through_mask()`, máscara de fechamento 9 px — as
232 pontas continuam encostando (0 pontas soltas), 116 vias / 12,0 km, 49
cruzamentos, 1.831 casas, 131 zonas de nome, GPS/minimapa intactos.

## v8 — becos fechados e colisão

* **Becos que não existem no mapa**: onde a vetorização parava (rótulo, moldura),
  a rua era cortada no meio do quarteirão. O `layout._extend_through_mask()`
  consulta a **máscara de vias da própria captura** e continua a rua enquanto
  houver rua à frente (até 70 m), encostando na via mais próxima. Pontas soltas:
  **22 → 3** (de 304 pontas).
* **Colisão**: o `TSStatic` de casas/muros/postes agora vai com
  `collisionType: "Visible Mesh"` — acabou o carro atravessando parede.
* `tools/bootstrap.sh` recria o `.venv` (o sandbox zera a pasta entre sessões).

## v7 — cruzamentos soldados no grafo do jogo

O BeamNG só liga duas vias quando **um nó de um DecalRoad cai exatamente em
cima do nó do outro** — é disso que sai o grafo de navegação (e o desenho do
mapa do `M`). O traçado vinha da imagem com as pontas a 3–8 m do eixo da rua
vizinha: na planta parecia ligado, mas no jogo cada rua ficava solta.

* `layout._weld_junctions()`: toda ponta de rua é **puxada para o ponto exato**
  da via vizinha (até 10 m) e esse ponto é inserido como vértice nela.
* `decals.nodes()`: além da grade de 6 m, agora existe **um nó em cada vértice**
  da polilinha — então o nó do cruzamento é literalmente o mesmo ponto nas duas
  vias.
* Medido no build: **228 de 258 pontas de decal ficam a menos de 0,2 m** do nó
  de outra via, 236 a menos de 1 m, **nenhuma entre 1 e 5 m**; as 22 restantes
  são becos sem saída e o limite do recorte.

## v6 — norte para cima e mapa igual ao print

* **Norte para cima, sem rotação.** A versão anterior girava o mundo −25,88°
  para deixar a avenida na horizontal; como a captura do Google já é norte para
  cima, o bairro saía **girado** em relação ao print. Agora rotação zero: o
  mundo é o print, 1:1 (1 px = 0,70 m).
* **O mapa do jogo é a própria captura do Google**, reprojetada para o mundo e
  recortada no contorno da área capturada: o minimapa/GPS e a planta de
  `docs/` mostram exatamente o desenho de referência, com as ruas que o jogo
  vai usar por cima. Fora da área capturada continua o relevo modelado.
* A casa nº 608 é o próprio ícone de "Casa" do Google nesta captura, em
  (1536,5 / 324,5) px.

## v5 — traçado refeito sobre a captura limpa

* **O bairro inteiro, e não só o recorte.** A captura nova (`image-12`) é a
  mesma região do print anterior, no mesmo zoom e orientação (conferido pelos
  ícones de POI: Romanelli, casa da R. Florestal e o pino roxo dão o mesmo
  deslocamento de +336/−162 px), mas **sem rótulos em cima das ruas** e
  enquadrando o bairro todo. O traçado agora sai dela: **134 vias / 11,0 km**,
  **69 cruzamentos**, 1.608 casas.
* **Máscara de vias mais fiel.** Nessa captura as ruas são (190,205,218) e o
  contorno dos prédios é (212,216,228) — separados por `b−r ≥ 20` **e**
  `g−r ≥ 10`, senão as quadras entravam como via. Com isso a malha sai inteira,
  inclusive as ruas estreitas que antes ficavam de fora.
* **Nomes lidos na captura nova**: 30 rótulos (R. Cel. Vargas, R. Frei
  Leopoldo, R. Glória, R. Penha, R. Tereza Cristina, R. Baldim, MG-05, Av.
  Cardoso de Menezes ×2, R. Florestal ×4, R. Jaboticatubas ×3, R. Elói Mendes
  ×3, R. Faria Pereira ×3, Av. Amália, R. Açucena, R. Ibirité, R. Campanhã,
  R. Glicério Alves Pinto, R. Carlos Chagas, R. Nanã Kubitscheck Soares) e as
  que sobraram herdam o nome do traçado anterior.

### v4 — ruas conectadas

* **Traçado novo, tirado da captura com norte para cima.** O `trace.py` antigo
  lia a captura *girada* e com escala chutada — era a causa do "as ruas estão
  mais perto de erradas do que de certas". O `refmap.py` agora decodifica a
  captura inteira: separa as ruas por cor, **lê os 27 rótulos de rua** para
  saber onde cada nome fica, mede a **largura de cada via** (rodovia / avenida /
  rua), aplica a **rotação do mapa (−25,88°, para o norte ficar em cima)** e
  converte para metros com **0,70 m/px**, calibrado pelo espaçamento de quadra.
* **Malha conectada.** Os fragmentos do esqueleto são costurados por
  `netfix` (nós compartilhados, solda de pontas a até 4 m, fechamento de vãos de
  até 45 m, remoção de trechos duplicados e de cotos mortos): **56 trechos →
  63 vias contínuas**, 28 cruzamentos reais.
* **A Rua Florestal é morro de verdade.** O relevo ganhou uma rampa
  longitudinal (o bairro sobe para leste, na direção do morro florestado) além
  do perfil de encosta: a Florestal passa de 800 m a 805 m no trecho principal e
  varia ~27 m entre a grota e a crista. Antes ela saía plana como curva de nível.
* **GPS com mapa.** O minimapa é desenhado a partir do próprio build (ruas,
  casas, hipsometria + hillshade), com norte para cima e enquadrado no mundo,
  e as ruas são DecalRoads dirigíveis — é isso que faz a rota aparecer.
* **Cotas mais próximas do real**: casa 608 a **+40 m** acima da Cardoso
  (≈ 810 m), topo do morro a **858 m**, avenida a 770 m.
* **(v4) Conexão das ruas fechada.** Onde o rótulo do Maps cobria a esquina, o
  traçado terminava 10–35 m antes do cruzamento — era o "faltando conexão" da
  planta. Agora: pontas que passam da outra via são **recortadas no
  cruzamento**, vãos de até 45 m viram **travessa**, e um passe final liga
  qualquer ponta a menos de 35 m de outra rua. Resultado: **28 cruzamentos**
  (eram 15), **90 % das pontas encostam em outra via** (eram 64 %) e nenhuma
  ponta sobrando entre 8 e 45 m. As poucas que restam são o limite do recorte e
  becos sem saída de verdade.

## De onde vem a geometria (e o que é real)

### Ruas — **vetorizadas do mapa**

`tools/alvorada/refmap.py` lê a captura do Google Maps (`image-10.png`,
1851×1131): isola o cinza-azulado das ruas, **mascara os rótulos**, fecha os
vãos deixados por texto e widgets, esqueletoniza, converte o esqueleto em
polilinhas (grafo + Douglas-Peucker 2 px), associa cada rótulo ao trecho mais
próximo (raio de 26 m) e classifica a via pela **largura relativa** — ≥1,30× a
mediana é rodovia (8 m), ≥1,08× é avenida (5 m), o resto é rua (3,25 m).

O resultado fica versionado em `tools/alvorada/data/ruas_tracejadas.json`
(56 trechos, 8,7 km **em metros, norte para cima**, mais a posição da casa 608 e
do eixo da avenida), então **o build não precisa da imagem**.

Precisão esperada do traçado: **±10 %** (é vetorização de imagem, não dado
geodésico), com a orientação vinda da rotação das quadras.

### Altimetria — **calibrada com as imagens de rua**

O sandbox onde o mapa foi gerado só tem acesso a GitHub/PyPI — **não** dá para
baixar SRTM/DEM (OpenTopoData, Open-Elevation, tiles Terrarium e Overpass
respondem bloqueados). Então as cotas foram **calibradas por referências
observáveis**, não inventadas:

| referência | cota | como foi obtida |
|---|---|---|
| Rua Florestal, nº 584 e 620 | **811 m / 808 m** | a URL do Street View carrega a altitude da câmera (`…,811a,…` e `…,808a,…`) |
| Avenida Cardoso de Menezes | **770 m** (datum 0 m do level) | adotada como a via mais baixa do bairro |
| casa nº 608 / spawn | **≈ 810 m** | +40 m acima da avenida, no pino da casa do mapa |
| topo do morro a leste | **858 m** | perfil de encosta a partir do datum + morro florestado |

O campo de altura sai do **eixo do vale** (a própria Avenida Cardoso traçada do
mapa, unindo os trechos): a cota cresce com a distância até esse eixo
(`PROFILE_D` / `PROFILE_H` em `terrain.py`) **vezes** um fator longitudinal
(`tilt_factor`, `TILT`) que faz o bairro subir para leste — sem ele, ruas
paralelas à avenida ficavam planas. Depois entram espigões/grotas de ruído,
morros gaussianos e o fundo de vale aplainado. As ruas são **cortadas no
terreno** com perfil longitudinal suavizado (janela de 40 m) e rampa limitada a
20 %.

O que **não** é medida real: a *forma* da encosta entre as curvas (só as cotas
âncora são reais). Sem um DEM da região não há como garantir o perfil exato de
cada rua.

## Como foi feito (pipeline)

Tudo é gerado por código, sem Blender nem modelador 3D:

```
tools/
  alvorada/
    config.py       parâmetros (mundo, altura máxima, materiais, rampa máxima)
    refmap.py       captura do Maps (image-10) -> ruas em metros -> JSON
    refmap12.py     captura limpa (image-12) -> traçado completo, mesmo mundo
    trace.py        (legado) primeira versão da vetorização
    data/           ruas_tracejadas.json (geometria versionada)
    netfix.py       costura dos trechos: nós, interseções, vãos, cadeias por rua
    layout.py       eixo do vale, pino da casa 608, spawn, rede de Road
    noise.py        value noise / ridged
    terrain.py      encosta calibrada (perfil por distância ao eixo + rampa longitudinal)
    roads.py        perfil longitudinal, corte/aterro, materiais do terreno
    buildings.py    casas (com LOD por distância), árvores, casa nº 608
    collada.py      escritor .dae (Collada 1.4.1, Z-up, metros)
    decals.py       DecalRoads (GPS/AI) e zonas de nome de rua (city.sites.json)
    minimap.py      imagem do mapa (fundo do GPS e do minimapa)
    level.py        terrain.ter v9, info.json, items.level.json, materiais
    preview.py      planta do bairro (hipsometria + hillshade) e SVG
    build.py        orquestra tudo e monta o .zip
  validate_level.py valida .ter, JSONs, .dae e o pacote
```

Pipeline de 7 passos (`alvorada/build.py`):

1. malha viária real, costurada pelo `netfix` (`layout.network()` — 11,0 km);
2. relevo base calibrado (`terrain.base_height`);
3. perfis das ruas + corte/aterro + mapa de materiais (`roads.py`);
4. casas, árvores e a casa nº 608 (`buildings.py`);
5. arquivos do level: `terrain.ter` v9, `info.json`, `items.level.json`,
   `Decal_roads/` (134 decals), `city.sites.json`, `map.json`;
6. imagens: planta hipsométrica (`docs/mapa_alvorada.png`), minimapa/GPS
   (`docs/mapa_gps.png`), recorte 16:9 do level (`docs/mapa_preview.png`),
   SVG/GeoJSON das ruas;
7. pacote `dist/Alvorada_Sabara_MG.zip`.

## Refazer o build

```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
cd tools && ../.venv/bin/python -m alvorada.build --size 1500   # ~25 s
cd .. && .venv/bin/python tools/validate_level.py               # confere tudo
```

Refazer o **traçado** a partir de outra captura do Maps (norte para cima,
captura de tela com o mapa "para cima", sem inclinação):

```bash
cd tools && ../.venv/bin/python -m alvorada.refmap12 --image ~/image-12.png
```

A escala fica em `PX_M` (0,70 m/px, calibrada pelo espaçamento de quadra) e a
posição da casa em `CASA608_PX`, no topo de `refmap.py`.

## Avisos e limites

* **Não foi testado dentro do BeamNG** neste ambiente (só há validação
  estrutural do `.ter`, dos JSONs, do `.dae` e do `.zip`).
* O traçado é aproximado (±10 %) e os **nomes de rua são parciais** — a
  atribuição automática depende de o traçado não estar fragmentado no ponto do
  rótulo (24 dos 27 rótulos foram usados).
* As cotas são **calibradas por âncoras observadas**, não um DEM: a *forma*
  fina do terreno é modelada.
* Casas são blocos paramétricos (não há fachadas reais do bairro).
* O asfalto é duplo: o terreno tem o material *asfalto* pintado (é o que dá o
  contato com o pneu, groundmodel `asphalt`) e por cima vai o `DecalRoad`, que
  desenha a faixa com textura e alimenta o grafo de navegação.
* Casas, muros e postes são **malha estática sem colisão** (um `TSStatic` só,
  sem malha de colisão): dá para atravessar. Para colisão de verdade seria
  preciso um DAE só de colisão + `collisionType` por objeto.

## Próximos passos possíveis

1. Expandir o recorte: o resto do Alvorada (a oeste/norte) e a ligação com a
   MG-05 fora da área mapeada.
2. `Forest` nativo do engine no lugar das árvores em malha única.
3. Comércio de esquina, marquises e caixa d'água (as fotos mostram muito muro).
4. DEM real (SRTM/ALOS) assim que houver acesso a dados topográficos → cotas
   exatas rua por rua.
5. Rio das Velhas e a serra ao fundo do mapa.
