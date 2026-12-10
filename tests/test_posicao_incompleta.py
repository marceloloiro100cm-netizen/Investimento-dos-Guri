"""Venda maior que a posição: falta histórico de compra (Plano Diretor V2, M02).

Antes, a posição ficava negativa e a parte sem compra virava lucro com custo zero. Agora o lucro é
apurado só sobre o que havia na carteira, a falta vira pendência e o mês fica marcado como
provisório até a compra (ou a posição inicial) ser lançada."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api", "calculos"))
import consultor as A  # noqa: E402
from test_auditoria_qa import DONO, HASH_A, importar, mov, nova_carteira  # noqa: E402


def aprox(a, b, tol=0.005):
    assert abs(a - b) <= tol, f"{a} != {b}"


def op(data, tipo, qtd, preco, ticker="PETR4"):
    return {"data": data, "ticker": ticker, "classe": "acao", "tipo": tipo, "qtd": qtd, "preco": preco, "custos": 0}


def mes(rel, m):
    return next(x for x in rel["meses"] if x["mes"] == m)


def test_venda_sem_nenhuma_compra_vira_pendencia_e_nao_lucro():
    rel = A.apurar_renda_variavel([op("2026-03-10", "V", 100, 30)])
    m = mes(rel, "2026-03")
    assert m["isento_acoes"] == 0 and m["base_comum_swing"] == 0
    assert m["incompleto"] is True
    assert rel["pendencias"] == [{"ticker": "PETR4", "data": "2026-03-10", "faltam": 100}]
    assert "PETR4" not in rel["posicoes"]


def test_venda_maior_que_a_posicao_apura_so_o_que_havia():
    rel = A.apurar_renda_variavel([op("2026-02-02", "C", 100, 10),
                                   op("2026-03-10", "V", 150, 12)])
    m = mes(rel, "2026-03")
    aprox(m["isento_acoes"], 200)            # 100 x (12 - 10); as 50 sem compra ficam de fora
    assert m["incompleto"] is True
    assert rel["pendencias"] == [{"ticker": "PETR4", "data": "2026-03-10", "faltam": 50}]
    assert "PETR4" not in rel["posicoes"]    # nunca negativa


def test_venda_sem_compra_conta_no_limite_de_20_mil():
    # 1.000 vendidas sem compra a R$ 30 = R$ 30 mil vendidos: o lucro de 100 ações compradas não fica isento
    rel = A.apurar_renda_variavel([op("2026-02-02", "C", 100, 10, ticker="VALE3"),
                                   op("2026-03-10", "V", 100, 12, ticker="VALE3"),
                                   op("2026-03-10", "V", 1000, 30)])
    m = mes(rel, "2026-03")
    assert m["isento_acoes"] == 0
    aprox(m["base_comum_swing"], 200)


def test_day_trade_com_sobra_de_venda_maior_que_o_estoque():
    rel = A.apurar_renda_variavel([op("2026-04-01", "C", 100, 10),
                                   op("2026-04-15", "C", 100, 20),
                                   op("2026-04-15", "V", 300, 21)])
    m = mes(rel, "2026-04")
    aprox(m["base_comum_day"], 100)
    aprox(m["isento_acoes"], 1100)           # 100 do estoque a R$ 10
    assert rel["pendencias"] == [{"ticker": "PETR4", "data": "2026-04-15", "faltam": 100}]


def test_meses_completos_nao_tem_marca_nem_pendencia():
    rel = A.apurar_renda_variavel([op("2026-02-02", "C", 100, 10), op("2026-03-10", "V", 100, 12)])
    assert not mes(rel, "2026-03").get("incompleto")
    assert rel["pendencias"] == []


def test_painel_mostra_a_pendencia(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    importar(cli, cid, HASH_A, [mov("2026-03-10", tipo="V", qtd=100, preco=30)])
    s, p, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s == 200
    assert p["pendencias"] == [{"ticker": "PETR4", "data": "2026-03-10", "faltam": 100}]
