"""V2-14: precisão Decimal/centavos, day trade por corretora, IRRF separado e eventos societários."""
import pytest
from calculos import consultor as A
from conftest import ADMIN, token

DONO = token("u1", ADMIN)


def test_f14_dec_01_a_03_precisao_decimal_e_rejeicao_nan_inf():
    assert A.somar_centavos(["0.10", "0.20"]) == 30

    rel = A.apurar_renda_variavel([
        {"data": "2026-01-10", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 10.0, "custos": 0.0},
        {"data": "2026-02-10", "ticker": "FICT3", "classe": "acao", "tipo": "B", "qtd": 10, "preco": 3.0, "custos": 0.0},
    ])
    pos = rel["posicoes"]["FICT3"]
    assert pos["qtd"] == 110.0
    assert pos["custo_total"] == 1030.0
    assert pos["preco_medio"] == 9.3636

    for invalido in ("NaN", "Infinity", "-Infinity", float("nan"), float("inf"), float("-inf")):
        with pytest.raises(ValueError):
            A.apurar_renda_variavel([
                {"data": "2026-01-10", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 10, "preco": invalido, "custos": 0.0},
            ])


def test_f14_dt_01_mesma_corretora_pareia_day_trade_sem_tocar_estoque():
    ops = [
        {"data": "2026-03-02", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 10.0, "custos": 0.0, "corretora": "CORR_FICT_A"},
        {"data": "2026-03-10", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 20.0, "custos": 0.0, "corretora": "CORR_FICT_A"},
        {"data": "2026-03-10", "ticker": "FICT3", "classe": "acao", "tipo": "V", "qtd": 100, "preco": 21.0, "custos": 0.0, "corretora": "CORR_FICT_A"},
    ]
    rel = A.apurar_renda_variavel(ops)
    m = rel["meses"][0]
    assert m["base_comum_day"] == 100.0
    assert m["ir_comum_day"] == 20.0
    assert m["irrf_day"] == 1.0
    assert m["irrf_swing"] == 0.0
    assert m["darf"] == 19.0
    assert rel["posicoes"]["FICT3"]["qtd"] == 100.0
    assert rel["posicoes"]["FICT3"]["custo_total"] == 1000.0


def test_f14_dt_02_corretoras_distintas_nao_configuram_day_trade():
    ops = [
        {"data": "2026-03-02", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 10.0, "custos": 0.0, "corretora": "CORR_FICT_A"},
        {"data": "2026-03-10", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 20.0, "custos": 0.0, "corretora": "CORR_FICT_A"},
        {"data": "2026-03-10", "ticker": "FICT3", "classe": "acao", "tipo": "V", "qtd": 100, "preco": 21.0, "custos": 0.0, "corretora": "CORR_FICT_B"},
    ]
    rel = A.apurar_renda_variavel(ops)
    m = rel["meses"][0]
    assert m["base_comum_day"] == 0.0
    assert m["irrf_day"] == 0.0
    assert m["ir_comum_swing"] == 0.0
    assert m["isento_acoes"] == 600.0  # PM 15,00; venda 21,00 -> ganho 600,00 isento (vendas = 2.100 <= 20.000)
    assert m["darf"] == 0.0


def test_f14_sw_01_e_02_fronteira_20k_e_irrf_separado():
    r1 = A.apurar_renda_variavel([
        {"data": "2026-01-05", "ticker": "FICT4", "classe": "acao", "tipo": "C", "qtd": 1, "preco": 10000.0, "custos": 0.0},
        {"data": "2026-02-10", "ticker": "FICT4", "classe": "acao", "tipo": "V", "qtd": 1, "preco": 20000.0, "custos": 0.0},
    ])
    m1 = r1["meses"][0]
    assert m1["isento_acoes"] == 10000.0 and m1["ir_comum_swing"] == 0.0 and m1["darf"] == 0.0

    r2 = A.apurar_renda_variavel([
        {"data": "2026-01-05", "ticker": "FICT4", "classe": "acao", "tipo": "C", "qtd": 1, "preco": 10000.0, "custos": 0.0},
        {"data": "2026-02-10", "ticker": "FICT4", "classe": "acao", "tipo": "V", "qtd": 1, "preco": 20000.01, "custos": 0.0},
    ])
    m2 = r2["meses"][0]
    assert m2["base_comum_swing"] == 10000.01
    assert m2["ir_comum_swing"] == 1500.0
    assert m2["irrf_swing"] == 1.0
    assert m2["irrf_day"] == 0.0
    assert m2["darf"] == 1499.0


def test_f14_ev_01_a_04_eventos_societarios_em_decimal():
    # Desdobramento 1:2
    r_d = A.apurar_renda_variavel([
        {"data": "2026-01-05", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 20.0, "custos": 0.0},
        {"data": "2026-02-01", "ticker": "FICT3", "classe": "acao", "tipo": "D", "fator": 2.0},
    ])
    assert r_d["posicoes"]["FICT3"] == {"qtd": 200.0, "preco_medio": 10.0, "custo_total": 2000.0}

    # Grupamento 10:1
    r_g = A.apurar_renda_variavel([
        {"data": "2026-01-05", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 1000, "preco": 1.0, "custos": 0.0},
        {"data": "2026-02-01", "ticker": "FICT3", "classe": "acao", "tipo": "G", "fator": 0.1},
    ])
    assert r_g["posicoes"]["FICT3"] == {"qtd": 100.0, "preco_medio": 10.0, "custo_total": 1000.0}

    # Bonificação
    r_b = A.apurar_renda_variavel([
        {"data": "2026-01-05", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 20.0, "custos": 0.0},
        {"data": "2026-02-01", "ticker": "FICT3", "classe": "acao", "tipo": "B", "qtd": 10, "preco": 3.0},
    ])
    assert r_b["posicoes"]["FICT3"]["qtd"] == 110.0 and r_b["posicoes"]["FICT3"]["custo_total"] == 2030.0

    # Devolução de capital
    r_r = A.apurar_renda_variavel([
        {"data": "2026-01-05", "ticker": "FICT11", "classe": "fii", "tipo": "C", "qtd": 100, "preco": 20.0, "custos": 0.0},
        {"data": "2026-02-01", "ticker": "FICT11", "classe": "fii", "tipo": "R", "valor": 150.0},
    ])
    assert r_r["posicoes"]["FICT11"]["qtd"] == 100.0 and r_r["posicoes"]["FICT11"]["custo_total"] == 1850.0


def test_api_aceita_corretora_e_nao_pareia_corretoras_diferentes(ambiente):
    cli, *_ = ambiente
    cid = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "DayTrade Corretora"})[1]["id"]
    for mov in (
        {"data": "2026-03-02", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 10.0, "corretora": "CORR_A"},
        {"data": "2026-03-10", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 20.0, "corretora": "CORR_A"},
        {"data": "2026-03-10", "ticker": "FICT3", "classe": "acao", "tipo": "V", "qtd": 100, "preco": 21.0, "corretora": "CORR_B"},
    ):
        assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, mov)[0] == 201
    p = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)[1]
    assert p["apuracao"][0]["base_comum_day"] == 0.0 and p["apuracao"][0]["isento_acoes"] == 600.0
