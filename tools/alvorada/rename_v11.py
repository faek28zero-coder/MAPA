"""v11: correção dos nomes das ruas conforme os rótulos do Google Maps.

Os nomes entram como OVERRIDES DE EXIBIÇÃO (decals + zonas do minimapa),
nunca na malha que o netfix costura: o grafo da v9 (0 pontas soltas,
49 cruzamentos) é construído com os nomes da captura e continua intacto.

Chaves = primeiro ponto do trecho vetorizado (mundo, ±3 m); nome = rótulo
lido no print zoom 16 / captura zoom 17 sobre aquele trecho.
"""
import json
from pathlib import Path

RENAMES = [
    # --- Av. Cardoso de Menezes: corredor central + aproximação E da rotatória
    ((301, 314), "Avenida Cardoso de Menezes"),   # era Guaraçiaba
    ((403, 270), "Avenida Cardoso de Menezes"),   # era Elói Mendes
    ((406, 271), "Avenida Cardoso de Menezes"),   # sem nome
    ((428, 315), "Avenida Cardoso de Menezes"),   # sem nome
    ((408, 328), "Avenida Cardoso de Menezes"),   # sem nome
    ((463, 242), "Avenida Cardoso de Menezes"),   # sem nome
    ((514, 253), "Avenida Cardoso de Menezes"),   # sem nome
    ((38, 181), "Avenida Cardoso de Menezes"),    # era Baldim
    ((-525, -45), "Avenida Cardoso de Menezes"),  # era Elói Mendes
    ((-524, -45), "Avenida Cardoso de Menezes"),  # era Elói Mendes
    # --- Rua Florestal: trecho da casa nº 608 e ramal NE
    ((394, 235), "Rua Florestal"),                # era Elói Mendes
    ((320, 71), "Rua Florestal"),                 # era Elói Mendes
    # v12: o CORREDOR inteiro da Florestal (rua da casa 608 dos dois lados do
    # cruzamento do spawn). A chave antiga (322,71) vazava para os vizinhos
    # (todas as cadeias se tocam na mesma junção) — substituída por chaves
    # DENTRO de cada rua:
    ((355, 150), "Rua Florestal"),                # rua da casa 608 (calibração, 19 m do pino)
    ((296, 57), "Rua Florestal"),                 # continuação da Florestal pelo cruzamento
    # v12: Rua Jaboticatubas = o ramal SE (diagonal entre Florestal e Faria
    # Pereira no print), não a rua do spawn:
    ((340, 55), "Rua Jaboticatubas"),
    ((345, -15), "Rua Jaboticatubas"),
    ((330, -45), "Rua Jaboticatubas"),
    # --- Rua Jaboticatubas: ramal N
    ((504, 231), "Rua Jaboticatubas"),            # sem nome
    ((70, -188), "Rua Jaboticatubas"),            # era Florestal
    # --- Rua Faria Pereira: canto NE + ramal que fecha a quadra leste
    ((409, -4), "Rua Faria Pereira"),             # era Elói Mendes
    ((411, -4), "Rua Faria Pereira"),             # era Elói Mendes
    ((327, -50), "Rua Faria Pereira"),            # era Jaboticatubas
    ((463, -6), "Rua Faria Pereira"),             # sem nome
    ((441, -29), "Rua Faria Pereira"),            # ramal s/n (rótulos 38/39 do print)
    # --- Avenida Amália (rótulo do print a 2 m do trecho)
    ((279, -76), "Avenida Amália"),               # sem nome
    # --- Rua Campanhã (rótulo da captura a 7 m)
    ((59, 362), "Rua Campanhã"),                  # era Carlos Chagas
    # --- Rua Saraiva (dois rótulos do print na diagonal SW)
    ((-70, -26), "Rua Saraiva"),                  # era Elói Mendes
    # --- Rodovia MG-05: aproximação W do trevo
    ((-693, 247), "Rodovia MG-05"),               # sem nome
    # --- Rua Penha: ponta W
    ((-680, -300), "Rua Penha"),                  # sem nome
]


def main() -> None:
    out = [{"pt": [float(x), float(y)], "nome": nm} for (x, y), nm in RENAMES]
    p = Path(__file__).with_name("data") / "nomes_v11.json"
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"nomes_v11.json: {len(out)} correções")


if __name__ == "__main__":
    main()
