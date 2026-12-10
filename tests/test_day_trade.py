"""Day trade: compra e venda do mesmo papel no mesmo dia são pareadas antes do estoque.

Os importadores (B3, nota de corretagem, corretora) não marcam day trade; a apuração reconhece
sozinha pelo dia e pelo papel. Caso T07 do Plano Diretor V2 (auditoria matemática, M01)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api", "calculos"))
import consultor as A  # noqa: E402


def aprox(a, b, tol=0.005):
    assert abs(a - b) <= tol, f"{a} != {b}"


def op(data, tipo, qtd, preco, custos=0.0, ticker="PETR4", classe="acao", day_trade=0):
    return {"data": data, "ticker": ticker, "classe": classe, "tipo": tipo, "qtd": qtd, "preco": preco,
            "custos": custos, "day_trade": day_trade}


def mes(rel, m):
    return next(x for x in rel["meses"] if x["mes"] == m)


def test_t07_day_trade_nao_mistura_com_o_estoque():
    # estoque anterior 100 a R$ 10; no mesmo dia compra 100 a R$ 20 e vende 100 a R$ 21
    rel = A.apurar_renda_variavel([op("2026-03-02", "C", 100, 10),
                                   op("2026-03-10", "C", 100, 20),
                                   op("2026-03-10", "V", 100, 21)])
    m = mes(rel, "2026-03")
    aprox(m["base_comum_day"], 100)          # lucro do day trade: 100 x (21 - 20)
    aprox(m["ir_comum_day"], 20)             # 20%
    aprox(m["base_comum_swing"], 0)
    assert m["isento_acoes"] == 0            # day trade nunca é isento
    aprox(m["darf"], 20 - 1)                 # menos 1% de IRRF sobre o lucro do dia
    pos = rel["posicoes"]["PETR4"]
    assert pos["qtd"] == 100
    aprox(pos["custo_total"], 1000)          # o estoque continua a R$ 10


def test_venda_antes_da_compra_no_mesmo_dia_tambem_e_day_trade():
    rel = A.apurar_renda_variavel([op("2026-03-02", "C", 100, 10),
                                   op("2026-03-10", "V", 100, 21),
                                   op("2026-03-10", "C", 100, 20)])
    aprox(mes(rel, "2026-03")["base_comum_day"], 100)
    aprox(rel["posicoes"]["PETR4"]["custo_total"], 1000)


def test_compra_maior_que_a_venda_no_dia_sobra_para_o_estoque():
    rel = A.apurar_renda_variavel([op("2026-04-06", "C", 300, 10),
                                   op("2026-04-06", "V", 100, 12)])
    m = mes(rel, "2026-04")
    aprox(m["base_comum_day"], 200)
    pos = rel["posicoes"]["PETR4"]
    assert pos["qtd"] == 200
    aprox(pos["preco_medio"], 10)


def test_venda_maior_que_a_compra_no_dia_vende_o_resto_do_estoque():
    # estoque 200 a R$ 10; no dia compra 100 a R$ 11 e vende 300 a R$ 12
    rel = A.apurar_renda_variavel([op("2026-05-04", "C", 200, 10),
                                   op("2026-05-12", "C", 100, 11),
                                   op("2026-05-12", "V", 300, 12)])
    m = mes(rel, "2026-05")
    aprox(m["base_comum_day"], 100)          # 100 x (12 - 11)
    aprox(m["isento_acoes"], 400)            # 200 x (12 - 10), vendas comuns de R$ 2.400 no mês
    assert "PETR4" not in rel["posicoes"]


def test_custos_do_dia_entram_no_resultado_do_day_trade():
    rel = A.apurar_renda_variavel([op("2026-06-01", "C", 100, 10, custos=10),
                                   op("2026-06-01", "V", 100, 11, custos=10)])
    aprox(mes(rel, "2026-06")["base_comum_day"], 1100 - 10 - (1000 + 10))


def test_dias_diferentes_continuam_operacao_comum():
    rel = A.apurar_renda_variavel([op("2026-07-01", "C", 100, 10),
                                   op("2026-07-02", "V", 100, 11)])
    m = mes(rel, "2026-07")
    aprox(m["isento_acoes"], 100)
    aprox(m["base_comum_day"], 0)


def test_papeis_diferentes_no_mesmo_dia_nao_sao_day_trade():
    rel = A.apurar_renda_variavel([op("2026-08-03", "C", 100, 60, ticker="VALE3"),
                                   op("2026-08-03", "C", 100, 30),
                                   op("2026-08-10", "V", 100, 33),
                                   op("2026-08-10", "C", 100, 62, ticker="VALE3")])
    m = mes(rel, "2026-08")
    aprox(m["base_comum_day"], 0)
    aprox(m["isento_acoes"], 300)


def test_day_trade_de_fii_vai_para_o_grupo_de_fii():
    rel = A.apurar_renda_variavel([op("2026-09-01", "C", 1000, 10, ticker="MXRF11", classe="fii"),
                                   op("2026-09-01", "V", 1000, 10.5, ticker="MXRF11", classe="fii")])
    m = mes(rel, "2026-09")
    aprox(m["base_fii"], 500)
    aprox(m["ir_fii"], 100)
