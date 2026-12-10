"""Pendências do Plano Diretor V2 depois do plano: M19 (Price e SAC em centavos), M11 (isenção de custódia
do Tesouro Selic) e M09 (amortização e devolução de capital reduzem o custo, não são renda)."""
import os
import sys
from datetime import date, timedelta
from decimal import Decimal

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api", "calculos"))
import calc as C  # noqa: E402
import consultor as A  # noqa: E402
from test_auditoria_qa import DONO, HASH_A, nova_carteira  # noqa: E402


def centavos(v):
    return Decimal(str(v)) == Decimal(str(v)).quantize(Decimal("0.01"))


# --- M19: cronograma em centavos, a última parcela fecha a conta -------------------------------
def test_price_em_centavos_com_ultima_parcela_ajustada():
    t = C.tabela_price(10_000, 0.01, 12)
    assert all(centavos(l[k]) for l in t["linhas"] for k in ("prestacao", "juros", "amortizacao", "saldo"))
    assert all(l["prestacao"] == 888.49 for l in t["linhas"][:-1])
    assert t["linhas"][-1]["saldo"] == 0
    assert sum(Decimal(str(l["amortizacao"])) for l in t["linhas"]) == Decimal("10000.00")
    assert abs(t["linhas"][-1]["prestacao"] - 888.49) < 0.10
    assert Decimal(str(t["total_pago"])) == sum(Decimal(str(l["prestacao"])) for l in t["linhas"])


def test_sac_em_centavos_quando_a_divisao_nao_fecha():
    t = C.tabela_sac(10_000, 0.01, 3)
    assert [l["amortizacao"] for l in t["linhas"]] == [3333.33, 3333.33, 3333.34]
    assert t["linhas"][-1]["saldo"] == 0
    assert all(centavos(l[k]) for l in t["linhas"] for k in ("prestacao", "juros"))


def test_price_sem_juros():
    t = C.tabela_price(1_000, 0.0, 3)
    assert [l["prestacao"] for l in t["linhas"]] == [333.33, 333.33, 333.34] and t["total_juros"] == 0


# --- M11: Tesouro Selic isento de custódia até R$ 10 mil por CPF -------------------------------
INI, FIM = date(2026, 1, 2), date(2028, 1, 3)


def test_selic_ate_10_mil_nao_paga_custodia():
    r = A.simular_renda_fixa(5_000, INI, FIM, tipo="pos", custodia_aa=0.002, custodia_isento_ate=10_000)
    assert r.custodia == pytest.approx(0, abs=0.005)


def test_selic_acima_de_10_mil_paga_so_sobre_o_excedente():
    cheio = A.simular_renda_fixa(30_000, INI, FIM, tipo="pos", custodia_aa=0.002)
    isento = A.simular_renda_fixa(30_000, INI, FIM, tipo="pos", custodia_aa=0.002, custodia_isento_ate=10_000)
    anos = cheio.dias_uteis / 252
    assert 0 < isento.custodia < cheio.custodia
    # o excedente começa em R$ 20 mil e cresce com o rendimento
    assert 20_000 * 0.002 * anos * 0.99 < isento.custodia < (isento.bruto - 10_000) * 0.002 * anos * 1.01


def test_calculadora_marca_tesouro_selic(ambiente):
    cli, *_ = ambiente
    base = {"valor": 30_000, "inicio": "2026-01-02", "fim": "2028-01-03", "tipo": "pos", "custodia_aa": 0.2}
    s, cheio, _, _ = cli.chamar("POST", "/api/calculadoras/renda_fixa", DONO, base)
    s2, selic, _, _ = cli.chamar("POST", "/api/calculadoras/renda_fixa", DONO, {**base, "tesouro_selic": True})
    assert s == s2 == 200, (cheio, selic)
    chave = "Custódia descontada (sobre o saldo)"
    assert selic[chave] < cheio[chave]


# --- M09: amortização e devolução de capital --------------------------------------------------
def compra_hglg(qtd=100, preco=150):
    return {"data": "2026-01-05", "ticker": "HGLG11", "classe": "fii", "tipo": "C", "qtd": qtd, "preco": preco, "custos": 0}


def test_devolucao_de_capital_reduz_o_custo_sem_mudar_a_quantidade():
    ops = [compra_hglg(), {"data": "2026-06-10", "ticker": "HGLG11", "classe": "fii", "tipo": "R", "valor": 200}]
    pos = A.apurar_renda_variavel(ops)["posicoes"]["HGLG11"]
    assert pos["qtd"] == 100 and pos["custo_total"] == pytest.approx(14_800) and pos["preco_medio"] == pytest.approx(148)


def test_venda_depois_da_amortizacao_usa_o_custo_reduzido():
    ops = [compra_hglg(), {"data": "2026-06-10", "ticker": "HGLG11", "classe": "fii", "tipo": "R", "valor": 200},
           {"data": "2026-07-10", "ticker": "HGLG11", "classe": "fii", "tipo": "V", "qtd": 100, "preco": 150, "custos": 0}]
    mes = next(m for m in A.apurar_renda_variavel(ops)["meses"] if m["mes"] == "2026-07")
    assert mes["base_fii"] == pytest.approx(200)  # a parte devolvida vira ganho na venda


def test_devolucao_maior_que_o_custo_nao_deixa_custo_negativo():
    ops = [compra_hglg(1, 10), {"data": "2026-06-10", "ticker": "HGLG11", "classe": "fii", "tipo": "R", "valor": 50}]
    assert A.apurar_renda_variavel(ops)["posicoes"]["HGLG11"]["custo_total"] == 0


def test_agenda_separa_capital_de_renda():
    provs = [{"ticker": "HGLG11", "tipo": "amortizacao", "data_pagamento": "2026-06-10", "valor_por_cota": 2, "qtd": 100},
             {"ticker": "HGLG11", "tipo": "restituicao_capital", "data_pagamento": "2026-06-11", "valor_por_cota": 1, "qtd": 100},
             {"ticker": "HGLG11", "tipo": "rendimento_fii", "data_pagamento": "2026-06-12", "valor_por_cota": 1, "qtd": 100}]
    ag = A.agenda_pagamentos(provs, hoje=date(2026, 12, 1))
    assert ag["por_mes"]["2026-06"]["liquido"] == pytest.approx(100)  # só o rendimento é renda
    naturezas = {i["tipo"]: i["natureza"] for i in ag["itens"]}
    assert naturezas == {"amortizacao": "capital", "restituicao_capital": "capital", "rendimento_fii": "renda"}


def test_extrato_da_b3_reconhece_restituicao_de_capital():
    from importadores.formatos import b3_movimentacao
    linhas = [["Entrada/Saída", "Data", "Movimentação", "Produto", "Instituição", "Quantidade", "Preço unitário", "Valor da Operação"],
              ["Credito", "10/06/2026", "Restituição de Capital", "HGLG11 - CSHG LOGISTICA", "CORRETORA X", "100", "1,00", "100,00"]]
    assert b3_movimentacao(linhas)["registros"][0]["tipo"] == "restituicao_capital"


def test_painel_reduz_o_custo_e_nao_conta_capital_como_renda(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    pago = (date.today() - timedelta(days=30)).isoformat()
    corpo = {"nome_arquivo": "c.csv", "hash": HASH_A, "formato": "modelo",
             "movimentacoes": [{**compra_hglg(), "data": (date.today() - timedelta(days=60)).isoformat()}],
             "proventos": [{"ticker": "HGLG11", "tipo": "amortizacao", "data_pagamento": pago,
                            "valor_por_cota": 2, "qtd": 100, "confirmado": True}]}
    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/importacoes", DONO, corpo)
    assert s == 201, j
    s, p, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s == 200
    assert p["posicoes"][0]["custo_total"] == pytest.approx(14_800)
    assert p["proventos"]["recebido_12m"] == 0
    assert p["proventos"]["capital_devolvido_12m"] == pytest.approx(200)
