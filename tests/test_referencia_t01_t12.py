"""Casos de referência T01 a T12 do Plano Diretor V2 (auditoria matemática), um teste por caso.

Os valores esperados são os do relatório, calculados à parte do código do app."""
import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api", "calculos"))
import calc as C  # noqa: E402
import consultor as A  # noqa: E402


def op(data, tipo, qtd=0, preco=0.0, ticker="PETR4", **extra):
    return {"data": data, "ticker": ticker, "classe": "acao", "tipo": tipo, "qtd": qtd, "preco": preco,
            "custos": 0.0, "day_trade": 0, **extra}


def test_t01_juros_compostos():
    assert round(C.vf(10_000, 0.01, 12), 2) == 11_268.25


def test_t02_aportes_no_fim_do_mes():
    assert round(C.vf(10_000, 0.01, 12, 500), 2) == 17_609.50


def test_t03_price():
    t = C.tabela_price(10_000, 0.01, 12)
    assert round(t["linhas"][0]["prestacao"], 2) == 888.49
    assert t["linhas"][-1]["saldo"] == pytest.approx(0, abs=0.005)


def test_t04_sac():
    t = C.tabela_sac(10_000, 0.01, 10)
    assert round(t["linhas"][0]["prestacao"], 2) == 1_100.00
    assert round(t["linhas"][-1]["prestacao"], 2) == 1_010.00
    assert round(t["total_juros"], 2) == 550.00


def test_t05_taxa_real():
    assert A.taxa_real(0.12, 0.05) == pytest.approx(0.066667, abs=5e-7)


def test_t06_preco_medio_e_desdobramento():
    rel = A.apurar_renda_variavel([op("2026-01-05", "C", 100, 10), op("2026-01-06", "C", 100, 20)])
    assert rel["posicoes"]["PETR4"]["preco_medio"] == pytest.approx(15)
    rel = A.apurar_renda_variavel([op("2026-01-05", "C", 100, 10), op("2026-01-06", "C", 100, 20),
                                   op("2026-01-07", "D", fator=2)])
    pos = rel["posicoes"]["PETR4"]
    assert pos["qtd"] == 400 and pos["preco_medio"] == pytest.approx(7.5)


def test_t07_day_trade():
    rel = A.apurar_renda_variavel([op("2026-03-02", "C", 100, 10), op("2026-03-10", "C", 100, 20),
                                   op("2026-03-10", "V", 100, 21)])
    mes = next(m for m in rel["meses"] if m["mes"] == "2026-03")
    assert mes["base_comum_day"] == pytest.approx(100)
    assert rel["posicoes"]["PETR4"]["custo_total"] == pytest.approx(1_000)


def test_t08_meta_ja_superada():
    assert A.aporte_necessario(10_000, 12_000, A.am_para_aa(0.01), 12) == 0.0


def test_t09_limite_de_dividendos():
    assert A.retencao_dividendos_mes(50_000) == 0
    assert A.retencao_dividendos_mes(60_000) == pytest.approx(6_000)


def test_t10_aporte_nao_e_rentabilidade():
    r = A.twr_mensal([{"mes": "2026-01", "valor_inicio": 100, "valor_fim": 200, "aportes": 100}])
    assert r[0]["retorno"] == pytest.approx(0)
    fluxos = [(date(2026, 1, 1), -100), (date(2026, 7, 1), -100), (date(2026, 12, 31), 200)]
    assert A.xirr(fluxos) == pytest.approx(0, abs=1e-9)


@pytest.mark.parametrize("dias,aliq", [(180, 0.225), (181, 0.20), (360, 0.20), (361, 0.175), (720, 0.175), (721, 0.15)])
def test_t11_limites_do_ir_de_renda_fixa(dias, aliq):
    assert A.aliquota_ir_renda_fixa(dias) == aliq


def test_t12_iof_regressivo_e_base_do_ir():
    assert A.aliquota_iof(1) == 0.96 and A.aliquota_iof(29) == 0.03 and A.aliquota_iof(30) == 0.0
    r = A.simular_renda_fixa(10_000, date(2026, 3, 2), date(2026, 3, 12), tipo="pre", taxa_pre_aa=0.12)
    assert r.iof == pytest.approx(r.rendimento * A.aliquota_iof(10))
    assert r.ir == pytest.approx((r.rendimento - r.iof) * 0.225)  # IR sobre o rendimento depois do IOF
