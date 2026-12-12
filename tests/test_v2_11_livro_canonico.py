"""V2-11: testes de livro canônico (titular fiscal, instrumento estável, histórico de ticker e bloqueio com lacunas)."""
from datetime import date

from calculos import livro_canonico as LC
from conftest import ADMIN, token

DONO = token("u1", ADMIN)


def test_f11_tit_01_isencao_20k_isolada_por_titular():
    ops = [
        {"data": "2026-01-05", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 1000, "preco": 10.0, "custos": 0.0, "titular_id": "TIT_FICT_A"},
        {"data": "2026-02-10", "ticker": "FICT3", "classe": "acao", "tipo": "V", "qtd": 1000, "preco": 18.0, "custos": 0.0, "titular_id": "TIT_FICT_A"},
        {"data": "2026-01-05", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 1000, "preco": 10.0, "custos": 0.0, "titular_id": "TIT_FICT_B"},
        {"data": "2026-02-10", "ticker": "FICT3", "classe": "acao", "tipo": "V", "qtd": 1000, "preco": 18.0, "custos": 0.0, "titular_id": "TIT_FICT_B"},
    ]
    res = LC.apurar_por_titular(ops)
    assert res["titulares"] == ["TIT_FICT_A", "TIT_FICT_B"]
    for tit in ("TIT_FICT_A", "TIT_FICT_B"):
        mes = res["por_titular"][tit]["meses"][0]
        assert round(mes["isento_acoes"], 2) == 8000.0
        assert round(mes["ir_comum_swing"], 2) == 0.0
        assert round(mes["darf"], 2) == 0.0


def test_f11_tit_02_limite_dividendos_50k_isolado_por_titular():
    provs = [
        {"ticker": "FICA4", "tipo": "dividendo", "data_pagamento": "2026-01-15", "valor_por_cota": 400.0, "qtd": 100, "confirmado": True, "titular_id": "TIT_FICT_A"},
        {"ticker": "FICA4", "tipo": "dividendo", "data_pagamento": "2026-01-15", "valor_por_cota": 400.0, "qtd": 100, "confirmado": True, "titular_id": "TIT_FICT_B"},
    ]
    ag = LC.agenda_por_titular(provs, hoje=date(2026, 2, 1))
    assert ag["titulares"] == ["TIT_FICT_A", "TIT_FICT_B"]
    assert ag["alertas"] == []
    for tit in ("TIT_FICT_A", "TIT_FICT_B"):
        assert ag["por_titular"][tit]["por_mes"]["2026-01"]["liquido"] == 40000.0


def test_f11_tkr_01_troca_de_ticker_preserva_qtd_e_custo_sem_alienacao():
    instrumentos = {
        "INST-FICT-001": {
            "classe": "acao",
            "nome": "Fictícia S.A.",
            "historico_tickers": [
                {"ticker": "FICT3", "inicio": "2025-01-02", "fim": "2026-06-30"},
                {"ticker": "FCTN3", "inicio": "2026-07-01", "fim": None},
            ],
        }
    }
    ops = [
        {"data": "2025-06-10", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 15.0, "custos": 0.0},
    ]
    res = LC.apurar_por_titular(ops, instrumentos=instrumentos)
    t_padrao = res["por_titular"]["padrao"]
    assert t_padrao["meses"] == []  # sem alienação / ganho tributável
    assert "FCTN3" in t_padrao["posicoes"]
    pos = t_padrao["posicoes"]["FCTN3"]
    assert pos["instrumento_id"] == "INST-FICT-001"
    assert pos["qtd"] == 100 and pos["custo_total"] == 1500.0

    # venda posterior usando o novo ticker baixa exatamente do mesmo estoque
    ops_venda = [*ops, {"data": "2026-08-10", "ticker": "FCTN3", "classe": "acao", "tipo": "V", "qtd": 40, "preco": 20.0, "custos": 0.0}]
    res2 = LC.apurar_por_titular(ops_venda, instrumentos=instrumentos)
    pos2 = res2["por_titular"]["padrao"]["posicoes"]["FCTN3"]
    assert pos2["qtd"] == 60 and pos2["custo_total"] == 900.0
    assert res2["pendencias"] == []


def test_f11_blq_01_venda_sem_compra_bloqueia_apuracao_como_lacuna():
    ops = [
        {"data": "2026-04-10", "ticker": "FICT4", "classe": "acao", "tipo": "V", "qtd": 50, "preco": 20.0, "custos": 0.0},
    ]
    res = LC.apurar_por_titular(ops)
    assert res["bloqueio_fiscal"]["bloqueado"] is True
    assert res["bloqueio_fiscal"]["status_fiscal"] == "BLOQUEADO_LACUNA"
    assert res["pendencias"][0]["faltam"] == 50
    assert res["por_titular"]["padrao"]["meses"][0]["incompleto"] is True


def test_api_instrumentos_e_painel_com_troca_de_ticker_e_lacuna(ambiente):
    cli, *_ = ambiente
    cid = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "Livro Canônico"})[1]["id"]

    # exige autenticação
    assert cli.chamar("GET", f"/api/carteiras/{cid}/instrumentos")[0] == 401

    mapa = {
        "instrumentos": {
            "INST-FICT-001": {
                "classe": "acao",
                "nome": "Empresa Fictícia",
                "historico_tickers": [
                    {"ticker": "FICT3", "inicio": "2025-01-02", "fim": "2026-06-30"},
                    {"ticker": "FCTN3", "inicio": "2026-07-01", "fim": None},
                ],
            }
        }
    }
    s, j, _, _ = cli.chamar("PUT", f"/api/carteiras/{cid}/instrumentos", DONO, mapa)
    assert s == 200 and "INST-FICT-001" in j

    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, {
        "data": "2025-06-10", "ticker": "FICT3", "classe": "acao", "tipo": "C",
        "qtd": 100, "preco": 15.0, "custos": 0.0, "titular_id": "TIT_FICT_A", "conta_corretora": "CORR_FICT_A",
    })[0] == 201

    s, p, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s == 200
    assert p["politica_titular"]["status"] == "PENDENTE_DECISAO_MARCELO"
    assert p["bloqueio_fiscal"]["bloqueado"] is False
    assert p["posicoes"][0]["ticker"] == "FCTN3" and p["posicoes"][0]["custo_total"] == 1500.0
    assert "TIT_FICT_A" in p["titulares_detectados"]
