"""v13: canto SE — o morro do encontro Campanhã/Faria Pereira (teste Fernando).

Geometria medida na máscara (captura zoom 17):
1. Itens 56/57 (descidas da Faria Pereira para o fundo do vale em (494,-74)):
   eram retas de 2-3 vértices; no Maps são curvas. Curvas manuais com suporte
   100% na máscara (57 faz um S: desvio de até +15,7 m da reta).
2. NOVA travessa sem nome do X (411,-3) até a bifurcação (524.6,-10.5):
   rastreada por coluna na máscara (y ≈ -7..-10, contínua de x=445 a x=535;
   as lacunas em x=455 são o texto do POI "Eliane's Tour").
   Fecha o X de 4 braços em (411,-3) e a bifurcação em (525,-10) — exatamente
   como no minimapa do Fernando.
Os endpoints ficam EXATOS (solda nos cruzamentos preservada).
"""
import json
from pathlib import Path

import numpy as np

from .trace_v12 import _mask, S, OX, OY

DATA = Path(__file__).with_name("data")


def _column_centers(mask, x0=412, x1=524, y_lo=-24, y_hi=6):
    """Centro y (mundo) da travessa por coluna x (maior run contígua)."""
    out = []
    for x in range(x0, x1 + 1):
        px = int(round(OX + x / S))
        ys = []
        for y in np.arange(y_lo, y_hi + 0.5, 1.0):
            py = int(round(OY - y / S))
            if 0 <= py < mask.shape[0] and mask[py, px]:
                ys.append(float(y))
        if not ys:
            continue
        # maior run contígua (gap <= 1.5 m)
        runs, cur = [], [ys[0]]
        for a, b in zip(ys[:-1], ys[1:]):
            if b - a <= 1.5:
                cur.append(b)
            else:
                runs.append(cur); cur = [b]
        runs.append(cur)
        best = max(runs, key=len)
        out.append((float(x), float(np.mean(best))))
    return out


def main() -> None:
    path = DATA / "ruas_tracejadas.json"
    d = json.loads(path.read_text(encoding="utf-8"))
    roads = d["roads"]

    # --- 1) curvas manuais das descidas (56/57), suporte 100% na máscara
    p57 = [(432.9, -21.7), (440, -23), (447, -25), (452, -29), (457, -34),
           (462, -39), (467, -44), (472, -49), (477, -54), (481, -59),
           (484, -63), (487, -67), (490, -70), (493.9, -73.5)]
    p56 = [(524.6, -10.5), (522.5, -13), (521.5, -17), (520.5, -21), (519, -25),
           (517.5, -31.5), (515.8, -35.1), (514.6, -39), (512.7, -42.5),
           (510.7, -46), (509, -49.6), (507.4, -53.2), (505.7, -56.9),
           (504, -60.5), (502.3, -64.1), (500, -67.5), (496.5, -70),
           (494.6, -73.5)]
    for k, e0, e1, novo in ((56, (524.6, -10.5), (494.6, -73.5), p56),
                            (57, (432.9, -21.7), (493.9, -73.5), p57)):
        it = roads[k]
        p = np.asarray(it["pts"], float)
        assert (np.hypot(p[0, 0] - e0[0], p[0, 1] - e0[1]) < 6
                and np.hypot(p[-1, 0] - e1[0], p[-1, 1] - e1[1]) < 6), \
            f"item {k} inesperado: {it.get('name')}"
        L_old = float(np.hypot(*np.diff(p, axis=0).T).sum())
        L_new = float(np.hypot(*np.diff(np.asarray(novo, float), axis=0).T).sum())
        it["pts"] = [list(q) for q in novo]
        print(f"item {k} ({it.get('name')}): {L_old:.0f} m -> {L_new:.0f} m "
              f"(curva do Maps, {len(novo)} vértices)")

    # --- 2) travessa sem nome do X até a bifurcação (rastreada por coluna)
    ja_tem = any(
        it.get("name") is None
        and np.hypot(np.asarray(it["pts"], float)[0, 0] - 411.2,
                     np.asarray(it["pts"], float)[0, 1] + 3.5) < 4
        and np.hypot(np.asarray(it["pts"], float)[-1, 0] - 524.6,
                     np.asarray(it["pts"], float)[-1, 1] + 10.5) < 4
        for it in roads)
    if not ja_tem:
        mask = _mask()
        cols = _column_centers(mask)
        trav = [(411.2, -3.5)] + [(x, y) for x, y in cols] + [(524.6, -10.5)]
        # suaviza o interior
        t = np.asarray(trav, float)
        for _ in range(3):
            t[1:-1] = 0.25 * t[:-2] + 0.5 * t[1:-1] + 0.25 * t[2:]
        t[0] = (411.2, -3.5)
        t[-1] = (524.6, -10.5)
        keep = [0]
        for i in range(1, len(t) - 1):
            if np.hypot(*(t[i] - t[keep[-1]])) >= 4.0:
                keep.append(i)
        keep.append(len(t) - 1)
        trav = np.round(t[keep], 2)
        L = float(np.hypot(*np.diff(trav, axis=0).T).sum())
        roads.append({"name": None, "pts": trav.tolist()})
        print(f"travessa do X (nova, sem nome): {L:.0f} m, {len(trav)} vértices "
              f"({trav[0][0]:.0f},{trav[0][1]:.0f}) -> ({trav[-1][0]:.0f},{trav[-1][1]:.0f})")
    else:
        print("travessa do X: já existe (idempotente)")

    # --- 3) a perna X->(432,-21) é a própria descida da Faria Pereira no real
    # (o Google/IBGE não a nomeiam; a placa do jogo já mostrava "Faria
    # Pereira" ali). Com o nome certo ela entra no teto de rampa 45 % e o
    # netfix costura 55+57 numa rua só X->fundo.
    it55 = roads[55]
    p55 = np.asarray(it55["pts"], float)
    assert (np.hypot(p55[0, 0] - 411.2, p55[0, 1] + 3.5) < 4
            and np.hypot(p55[-1, 0] - 432.2, p55[-1, 1] + 21.0) < 4), \
        f"item 55 inesperado: {it55.get('name')}"
    if it55.get("name") == "Rua Elói Mendes":
        it55["name"] = "Rua Faria Pereira"
        print("item 55: Rua Elói Mendes -> Rua Faria Pereira (a descida do X)")
    else:
        print(f"item 55: já é {it55.get('name')!r} (idempotente)")

    # --- 4) a diagonal (231,148)->(320,71)->X é a RUA CAMPANHÃ real (o rótulo
    # "R. Campanhã" do Google cai exatamente nela e é a rua que o Fernando
    # pedala até o morro). O teto de rampa 30 % precisa do nome na FONTE
    # (o cap é aplicado por r.name em compute_profiles). Os nomes de exibição
    # continuam no nomes_v11.json; aqui só o nome interno muda e nenhuma
    # costura por nome muda (44+50 já se costuravam entre si; nenhum gap
    # <8 m entre nomes distintos é afetado).
    for k in (44, 50):
        it = roads[k]
        p = np.asarray(it["pts"], float)
        if k == 44:
            e0, e1 = (231.3, 148.4), (320.2, 71.4)
        else:
            e0, e1 = (321.6, 70.7), (409.1, -2.8)
        assert (np.hypot(p[0, 0] - e0[0], p[0, 1] - e0[1]) < 4
                and np.hypot(p[-1, 0] - e1[0], p[-1, 1] - e1[1]) < 4), \
            f"item {k} inesperado: {it.get('name')}"
        if it.get("name") == "Rua Elói Mendes":
            it["name"] = "Rua Campanhã"
            print(f"item {k}: Rua Elói Mendes -> Rua Campanhã (a diagonal real)")
        else:
            print(f"item {k}: já é {it.get('name')!r} (idempotente)")

    path.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    print(f"itens: {len(roads)} (93 -> 94)")


if __name__ == "__main__":
    main()
