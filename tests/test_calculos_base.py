"""Testes das calculadoras vindas da skill Consultor de Investimentos (motor em api/calculos/consultor.py)."""
import os
import sys
from datetime import date

AQUI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api", "calculos")
sys.path.insert(0, AQUI)
import consultor as A  # noqa: E402

RAIZ = os.path.dirname(AQUI)


def aprox(a, b, tol=1e-6):
    assert abs(a - b) <= tol, f"{a} != {b}"


def test_calendario():
    assert A._pascoa(2026) == date(2026, 4, 5)
    assert date(2026, 2, 16) in A.feriados(2026)  # Carnaval
    assert date(2026, 11, 20) in A.feriados(2026)
    assert A.dias_uteis(date(2026, 11, 1), date(2026, 12, 1)) == 19
    assert A.vencimento_darf(2026, 3) == date(2026, 4, 30)
    assert A.vencimento_darf(2026, 12) == date(2027, 1, 29)


def test_aliquotas():
    assert A.aliquota_ir_renda_fixa(180) == 0.225
    assert A.aliquota_ir_renda_fixa(181) == 0.20
    assert A.aliquota_ir_renda_fixa(720) == 0.175
    assert A.aliquota_ir_renda_fixa(721) == 0.15
    assert A.aliquota_iof(10) == 0.66
    assert A.aliquota_iof(30) == 0.0
    # pelo resgate líquido (M12): o ganho isento no prazo dividido por (1 - IR), convertido de volta em taxa
    aprox(A.taxa_equivalente_tributada(92, 400), ((1 + (1.92 ** (400 / 365) - 1) / 0.825) ** (365 / 400) - 1) * 100)
    aprox(A.ir_ganho_capital(6_000_000), 5_000_000 * 0.15 + 1_000_000 * 0.175)
    aprox(A.retencao_dividendos_mes(50_001), 5000.10)
    assert A.retencao_dividendos_mes(50_000) == 0
    aprox(A.liquido_provento("jcp", 100), 82.5)
    aprox(A.aliquota_irpfm(900_000), 0.05)
    assert A.aliquota_previdencia_regressiva(11) == 0.10


def test_taxas():
    aprox(A.am_para_aa(A.aa_para_am(0.12)), 0.12)
    aprox(A.aa_para_du(0.1365), 0.000508, 1e-6)
    aprox(A.taxa_real(0.1365, 0.0463), 1.1365 / 1.0463 - 1)


def test_renda_fixa():
    r = A.simular_renda_fixa(10_000, date(2026, 1, 2), date(2028, 1, 3), pct_cdi=110, cdi_aa=0.1365)
    assert r.aliquota_ir == 0.15
    assert r.iof == 0
    aprox(r.liquido, r.bruto - r.ir)
    li = A.simular_renda_fixa(10_000, date(2026, 1, 2), date(2028, 1, 3), pct_cdi=92, isento=True)
    assert li.ir == 0


def test_aportes_e_meta():
    ls = A.simular_aportes(0, 1000, 0.0, 12)
    aprox(ls[-1]["saldo"], 12000)
    pm = A.aporte_necessario(100_000, 10_000, 0.10, 60)
    ls = A.simular_aportes(10_000, pm, 0.10, 60)
    aprox(ls[-1]["saldo"], 100_000, 1e-4)


def test_rentabilidade():
    tir = A.xirr([(date(2026, 1, 1), -1000), (date(2027, 1, 1), 1100)])
    aprox(tir, 0.10, 1e-4)
    t = A.twr_mensal([{"mes": "a", "valor_inicio": 100, "valor_fim": 110, "aportes": 0},
                      {"mes": "b", "valor_inicio": 110, "valor_fim": 121, "aportes": 0}])
    aprox(t[-1]["acumulado"], 0.21)


def test_renda_variavel():
    rel = A.apurar_renda_variavel(A.ler_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "movimentacoes_modelo.csv")))
    m = {x["mes"]: x for x in rel["meses"]}
    aprox(m["2026-02"]["isento_acoes"], 400)
    assert m["2026-02"]["darf"] == 0
    aprox(m["2026-02"]["irrf_a_compensar"], 0.21, 0.001)  # dedo-duro de mês isento vai para frente
    aprox(m["2026-03"]["darf"], 900 - 1.2 - 0.21, 0.01)
    assert m["2026-03"]["vencimento"] == "2026-04-30"
    aprox(m["2026-04"]["prejuizo_a_compensar"]["comum_swing"], 500)
    aprox(m["2026-05"]["darf"], 150 - 0.7 - 0.30, 0.01)  # inclui dedo-duro de abril (mês de prejuízo)
    aprox(m["2026-06"]["darf"], 40 - 0.26, 0.01)
    assert rel["posicoes"]["PETR4"]["qtd"] == 100
    aprox(rel["posicoes"]["PETR4"]["preco_medio"], 38)


def test_agenda():
    ag = A.agenda_pagamentos(A.ler_csv(os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "proventos_modelo.csv")), hoje=date(2026, 12, 9))
    jcp = [i for i in ag["itens"] if i["tipo"] == "jcp"][0]
    aprox(jcp["liquido"], round(29.4 * 0.825, 2), 0.01)
    assert "2027-01" in ag["por_mes"]
    c = A.cupons_semestrais(1000, 0.06, (5, 11), 15, date(2026, 1, 1), date(2027, 5, 15))
    assert len(c) == 3


if __name__ == "__main__":
    falhas = 0
    for nome, f in list(globals().items()):
        if nome.startswith("test_"):
            try:
                f(); print("ok  ", nome)
            except AssertionError as e:
                falhas += 1; print("FALHA", nome, e)
    sys.exit(1 if falhas else 0)
