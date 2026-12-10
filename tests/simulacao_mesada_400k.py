"""Simulação do relatório: R$ 400 mil em renda mensal já, perfil moderado, 10 anos ou mais, gastando o rendimento.
Tudo pela análise e pelas calculadoras da skill (oraculo_mesada). Grava resultados/mesada/simulacao_400k.json."""
from __future__ import annotations

import json
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import oraculo_mesada as O  # noqa: E402,I001

import assessoria as M  # noqa: E402
import historico as H  # noqa: E402

VALOR, PRAZO, PERFIL = 400_000, 10, "moderado"
NOMES = {"cdb_liquidez": "CDB de liquidez diária 100% do CDI (colchão e saque do rendimento)",
         "tesouro_ipca_juros": "Tesouro IPCA+ com Juros Semestrais 2037",
         "tesouro_pre_juros": "Tesouro Prefixado com Juros Semestrais 2037",
         "cri_cra": "CRI e CRA IPCA+ com juros mensais (3 ou mais emissores)",
         "fiis_diversificados": "Carteira de FII (papel e tijolo)",
         "acoes_dividendos": "Carteira de ações pagadoras de dividendos (8 a 12 empresas)"}
PAGA = {"cdb_liquidez": "todo mês (saque do rendimento)", "tesouro_ipca_juros": "maio e novembro",
        "tesouro_pre_juros": "janeiro e julho", "cri_cra": "todo mês", "fiis_diversificados": "todo mês",
        "acoes_dividendos": "março, junho, setembro e dezembro"}


def main():
    a = O.analise(VALOR, PRAZO, PERFIL)                      # sem valor de mesada: o máximo que a carteira paga
    fluxo = a["fluxo"]
    posicoes = []
    for pid, pct in sorted(a["produtos"].items(), key=lambda x: -x[1]):
        posicoes.append({"id": pid, "nome": NOMES[pid], "pct": round(pct, 1), "valor": round(VALOR * pct / 100, 2),
                         "paga": PAGA[pid], "renda_12m": fluxo["por_posicao"][pid]})
    so_caixa = O.analise(VALOR, 2, PERFIL)                   # alternativa: tudo no pós-fixado
    # o CDI esperado cai: em 2029 (premissa de 12,31%) o que muda na mesada de cada alternativa
    cdi3 = M.PREMISSAS["cdi_ano"][2]
    fluxo3 = O.C.calendario_renda(O.posicoes(VALOR, a["produtos"]), O.INICIO, 12, O.ipca_1o_ano(), cdi3)
    caixa3 = O.C.calendario_renda(O.posicoes(VALOR, so_caixa["produtos"]), O.INICIO, 12, O.ipca_1o_ano(), cdi3)
    pesos = {k: v / 100 for k, v in a["produtos"].items()}
    hist = H.ultimos_12_meses(VALOR, pesos)
    av = M.avaliar(VALOR, PRAZO, PERFIL, a["produtos"], renda_mensal=round(fluxo["media_mensal"], -1), renda_modo="consumir")
    out = {
        "valor": VALOR, "prazo": PRAZO, "perfil": PERFIL, "posicoes": posicoes,
        "classes": {k: round(v, 1) for k, v in a["classes"].items() if v > 0},
        "retorno_total_aa": round(a["retorno"], 4), "risco_aa": round(a["risco"], 4),
        "colchao": round(a["colchao"], 2),
        "fluxo": fluxo, "ir_12m": round(sum(m["ir"] for m in fluxo["meses"]), 2),
        "bruto_12m": round(sum(m["bruto"] for m in fluxo["meses"]), 2),
        "alternativa_so_pos": {"media": so_caixa["fluxo"]["media_mensal"], "preserva": so_caixa["fluxo"]["mesada_que_preserva"],
                               "media_2029": caixa3["media_mensal"]},
        "carteira_2029": {"media": fluxo3["media_mensal"]},
        "historico_12m": {k: hist[k] for k in ("retorno", "retorno_cdi", "maior_queda", "maior_queda_rs", "pior_mes", "meses_negativos")},
        "ferramenta_alertas": [x["texto"] for x in av["alertas"]],
        "ferramenta_fgc": av["fgc"],
    }
    destino = os.path.join(AQUI, "resultados", "mesada", "simulacao_400k.json")
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1, default=float)
    return out


if __name__ == "__main__":
    o = main()
    print(json.dumps({k: o[k] for k in o if k not in ("fluxo",)}, ensure_ascii=False, indent=1, default=float))
    print("meses:", [(m["mes"], m["liquido"], m["ir"]) for m in o["fluxo"]["meses"]])
    print({k: o["fluxo"][k] for k in ("media_mensal", "menor_mes", "maior_mes", "total", "correcao_inflacao_mensal", "mesada_que_preserva")})
