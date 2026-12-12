"""V2-16: CET regulamentar (Res. CMN 4.881/2020, art. 4o: expoente dias corridos/365) e calculadora."""
from datetime import date, timedelta

import pytest
from calculos import calc as C
from conftest import ADMIN, token

DONO = token("u1", ADMIN)


def test_cet_regulamentar_pagamento_unico():
    # R$ 1.000,00 liberados, R$ 1.100,00 em 365 dias -> CET anual de exatamente 10%
    assert C.cet_regulamentar(1000.0, [(365, 1100.0)]) == pytest.approx(0.10, abs=1e-9)


def test_cet_regulamentar_composicao_no_periodo_maior_que_um_ano():
    # R$ 1.000,00 -> R$ 1.100,00 em 400 dias: anualiza pelo período, não divide por 400/365
    obt = C.cet_regulamentar(1000.0, [(400, 1100.0)])
    assert obt == pytest.approx(1.1 ** (365 / 400) - 1, abs=1e-9)


def test_cet_regulamentar_vetor_fechado_duas_parcelas():
    # 600/(1+i) + 550/(1+i)^2 = 1000 -> i = 10% (identidade exata)
    assert C.cet_regulamentar(1000.0, [(365, 600.0), (730, 550.0)]) == pytest.approx(0.10, abs=1e-9)


def test_cet_regulamentar_identidade_de_desconto_com_tabela_price():
    # Com a TIR encontrada, o valor presente das parcelas volta a ser o principal
    tabela = C.tabela_price(10_000.0, 0.02, 12)
    parcelas = [(30 * (k + 1), linha["prestacao"]) for k, linha in enumerate(tabela["linhas"])]
    cet = C.cet_regulamentar(10_000.0, parcelas)
    vp = sum(valor / (1 + cet) ** (dias / 365) for dias, valor in parcelas)
    assert vp == pytest.approx(10_000.0, abs=1e-6)


def test_cet_regulamentar_datas_reais_na_calculadora(ambiente):
    cli, *_ = ambiente
    desembolso = date(2026, 3, 10)
    entrada = {"principal": 10_000.0, "taxa_am": 2.0, "meses": 12, "sistema": "price",
               "data_desembolso": desembolso.isoformat(),
               "data_primeira_parcela": (desembolso + timedelta(days=30)).isoformat()}
    s, r, _, _ = cli.chamar("POST", "/api/calculadoras/financiamento", DONO, entrada)
    assert s == 200
    assert r["CET base"] == "datas informadas (parcelas mensais a cada 30 dias)"
    assert r["CET regulamentar (anual)"].endswith("%")
    s2, r2, _, _ = cli.chamar("POST", "/api/calculadoras/financiamento", DONO,
                              {"principal": 10_000.0, "taxa_am": 2.0, "meses": 12})
    assert s2 == 200 and r2["CET base"].startswith("estimativa")
    assert r2["Total pago"] == r["Total pago"]


def test_cet_regulamentar_erros_e_datas_incompativeis(ambiente):
    with pytest.raises(ValueError):
        C.cet_regulamentar(1000.0, [])  # sem parcelas
    with pytest.raises(ValueError):
        C.cet_regulamentar(0.0, [(365, 1100.0)])  # liberado nulo
    with pytest.raises(ValueError):
        C.cet_regulamentar(1000.0, [(0, 1100.0)])  # parcela no dia do desembolso
    with pytest.raises(ValueError):
        C.cet_regulamentar(1000.0, [(365, 900.0)])  # parcelas não cobrem o liberado
    cli, *_ = ambiente
    entrada = {"principal": 10_000.0, "taxa_am": 2.0, "meses": 12,
               "data_desembolso": date(2026, 3, 10).isoformat()}
    assert cli.chamar("POST", "/api/calculadoras/financiamento", DONO, entrada)[0] == 422
    entrada_invertida = {**entrada, "data_primeira_parcela": date(2026, 3, 1).isoformat()}
    assert cli.chamar("POST", "/api/calculadoras/financiamento", DONO, entrada_invertida)[0] == 422
