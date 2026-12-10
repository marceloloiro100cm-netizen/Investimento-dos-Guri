"""Como a carteira teria se comportado nos últimos 12 meses (dez/2025 a nov/2026).

Retornos mensais dos índices em %, antes de IR e custos. Fonte: tabelas de rentabilidade histórica
da Mais Retorno (atualizadas em 08/12/2026), conferidas com os acumulados publicados no fim de
novembro de 2026 (Elos Ayta, Seu Dinheiro, Space Money, Trader Brasil): Ibovespa +10,69% no ano e
+12,12% em 12 meses, IMA-B +12,35% e IFIX -2,23% no ano, CDI cerca de 14,1% em 12 meses.

Atualização mensal: tire o mês mais antigo de MESES e de cada índice, ponha o novo no fim e rode
os testes (tests/test_assessoria.py confere tamanho e acumulados).
"""
from __future__ import annotations

import math

from calculos import calc as C

MESES = ["2025-12", "2026-01", "2026-02", "2026-03", "2026-04", "2026-05",
         "2026-06", "2026-07", "2026-08", "2026-09", "2026-10", "2026-11"]
FONTE = "Mais Retorno (tabelas mensais de 08/12/2026); acumulados conferidos com Elos Ayta e imprensa"

INDICES = {
    "cdi": ("CDI", [1.22, 1.16, 1.00, 1.21, 1.09, 1.07, 1.12, 1.22, 1.09, 1.08, 1.07, 0.97]),
    "ima_b": ("IMA-B (Tesouro IPCA+)", [0.31, 1.00, 1.79, 0.17, 1.81, 0.31, -1.04, 0.97, 1.58, 3.15, -1.03, 3.10]),
    "ima_b5_mais": ("IMA-B 5+ (Tesouro IPCA+ longo)", [-0.19, 0.84, 2.24, -0.78, 2.20, -0.20, -2.05, 0.75, 1.81, 3.82, -1.98, 3.86]),
    "irf_m": ("IRF-M (Tesouro Prefixado)", [0.30, 1.96, 0.99, -0.59, 1.24, 0.68, 0.69, 0.85, 1.04, 2.09, -1.52, 3.71]),
    "ida_infra": ("IDA LIQ IPCA Infraestrutura (debêntures incentivadas)",
                  [0.15, 3.16, 0.77, -1.59, -0.92, 0.29, 0.05, 1.02, 1.30, 0.17, -0.30, 0.58]),
    "ihfa": ("IHFA (multimercados)", [0.54, 2.23, 1.33, -3.42, 2.05, 0.62, 0.51, -0.19, 1.61, 2.20, -1.61, 1.38]),
    "ifix": ("IFIX (fundos imobiliários)", [3.14, 2.27, 1.32, -1.06, 1.53, -1.33, -1.21, -0.32, -1.46, -0.20, -2.89, 1.22]),
    "ibov": ("Ibovespa", [1.29, 12.56, 4.09, -0.70, -0.08, -7.22, -1.01, 3.47, -0.33, 5.03, -9.88, 6.21]),
    "ibsd": ("Ibovespa Smart Dividendos (retorno total)", [0.55, 8.84, 3.54, -3.42, -0.61, -4.75, 1.75, 2.81, -1.50, 0.65, -9.44, 7.07]),
    "sp500_brl": ("S&P 500 em reais", [3.11, -3.65, -2.39, -3.80, 5.54, 6.59, 1.28, -2.04, 4.73, -0.46, 3.66, -0.80]),
}


def _irf_m_suave() -> list[float]:
    """CDB prefixado não é marcado a mercado no extrato: rende a taxa contratada todo mês.
    Uso o mesmo ganho do IRF-M nos 12 meses, distribuído igualmente."""
    total = math.prod(1 + x / 100 for x in INDICES["irf_m"][1])
    return [(total ** (1 / 12) - 1) * 100] * 12


def _pct_cdi(pct: float) -> list[float]:
    return [x * pct / 100 for x in INDICES["cdi"][1]]


# Como cada produto aparece no extrato mês a mês.
SERIE_PRODUTO = {
    "tesouro_selic": lambda: _pct_cdi(100), "cdb_liquidez": lambda: _pct_cdi(100),
    "lci_lca": lambda: _pct_cdi(92), "cdb_banco_medio": lambda: _pct_cdi(112), "fundo_di": lambda: _pct_cdi(98),
    "tesouro_ipca": lambda: INDICES["ima_b"][1], "deb_incentivada": lambda: INDICES["ida_infra"][1],
    "cri_cra": lambda: INDICES["ida_infra"][1], "tesouro_pre": lambda: INDICES["irf_m"][1], "cdb_pre": _irf_m_suave,
    "tesouro_ipca_juros": lambda: INDICES["ima_b5_mais"][1], "tesouro_pre_juros": lambda: INDICES["irf_m"][1],
    "fundo_mm": lambda: INDICES["ihfa"][1], "fiis_diversificados": lambda: INDICES["ifix"][1],
    "etf_ibov": lambda: INDICES["ibov"][1], "acoes_dividendos": lambda: INDICES["ibsd"][1],
    "etf_sp500": lambda: INDICES["sp500_brl"][1],
}

NOME_MES = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def rotulo_mes(m: str) -> str:
    a, mm = m.split("-")
    return f"{NOME_MES[int(mm) - 1]}/{a[2:]}"


def ultimos_12_meses(valor: float, pesos: dict[str, float]) -> dict:
    """pesos: frações por produto (somam 1), rebalanceadas todo mês."""
    series = {k: SERIE_PRODUTO[k]() for k in pesos}
    carteira = [float(sum(w * series[k][i] for k, w in pesos.items())) / 100 for i in range(12)]
    cdi = [x / 100 for x in INDICES["cdi"][1]]
    m = C.metricas_risco(carteira)
    saldo, saldo_cdi, curva, curva_cdi = valor, valor, [valor], [valor]
    for r, rc in zip(carteira, cdi):
        saldo *= 1 + r
        saldo_cdi *= 1 + rc
        curva.append(round(saldo, 2))
        curva_cdi.append(round(saldo_cdi, 2))
    topo, queda_rs = valor, 0.0
    for v in curva:
        topo = max(topo, v)
        queda_rs = max(queda_rs, topo - v)
    pior = min(range(12), key=lambda i: carteira[i])
    return {
        "periodo": f"{rotulo_mes(MESES[0])} a {rotulo_mes(MESES[-1])}",
        "meses": [rotulo_mes(x) for x in MESES],
        "curva": curva, "curva_cdi": curva_cdi,
        "retorno": round(float(m["retorno_acumulado"]), 5), "retorno_cdi": round(curva_cdi[-1] / valor - 1, 5),
        "volatilidade": round(float(m["volatilidade_anual"]), 5), "maior_queda": round(float(m["drawdown_maximo"]), 5),
        "maior_queda_rs": round(queda_rs, 2),
        "pior_mes": {"mes": rotulo_mes(MESES[pior]), "retorno": round(carteira[pior], 5)},
        "meses_negativos": int(sum(r < 0 for r in carteira)),
        "fonte": FONTE,
    }
