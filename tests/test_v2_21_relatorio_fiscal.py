"""V2-21: relatório fiscal anual auxiliar e simulação de venda (motor, serviços e rotas)."""

import pytest
from calculos import consultor as A
from conftest import ADMIN, token

DONO = token("u1", ADMIN)
ESTRANHO = token("u9", "estranho@exemplo.com")


def operacoes_ficticias():
    return [
        {"data": "2026-01-05", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 200, "preco": 15.0, "custos": 10.0},
        {"data": "2026-12-20", "ticker": "FICT3", "classe": "acao", "tipo": "V", "qtd": 100, "preco": 12.0, "custos": 5.0},
    ]


def test_relatorio_anual_posicao_custos_e_prejuizo_em_31_12():
    r = A.relatorio_fiscal_anual(operacoes_ficticias(), 2026)
    assert r["selo"] == "PROVISORIO_AGUARDANDO_HOMOLOGACAO_CONTABIL"
    assert "não substitui contador" in r["aviso"]
    pos = next(p for p in r["posicoes_31_12"] if p["ticker"] == "FICT3")
    assert pos["qtd"] == 100 and pos["custo_total"] == 1505.0
    assert r["prejuizo_a_compensar_31_12"]["comum_swing"] == 310.0
    assert len(r["checklist_irpf"]) >= 5


def test_relatorio_anual_filtra_operacoes_do_ano():
    ops = operacoes_ficticias() + [
        {"data": "2027-06-01", "ticker": "FICT3", "classe": "acao", "tipo": "V", "qtd": 50, "preco": 20.0, "custos": 0.0},
    ]
    r = A.relatorio_fiscal_anual(ops, 2026)
    assert next(p for p in r["posicoes_31_12"] if p["ticker"] == "FICT3")["qtd"] == 100
    assert all(m["mes"].startswith("2026") for m in r["meses"])
    with pytest.raises(ValueError):
        A.relatorio_fiscal_anual(operacoes_ficticias(), 1899)


def test_simulacao_venda_isencao_de_20_mil_sem_gravar():
    base = [{"data": "2026-03-02", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 10.0, "custos": 0.0}]
    venda = {"data": "2026-03-20", "ticker": "FICT3", "classe": "acao", "qtd": 100, "preco": 150.0, "custos": 0.0}
    antes = len(base)
    r = A.simular_venda(base, venda)
    assert len(base) == antes  # não muta a lista recebida
    assert r["simulacao"] is True and r["mes"] == "2026-03"
    assert r["isento_acoes"] == 14_000.0 and r["base_comum_swing"] == 0.0
    assert r["ir_comum_swing"] == 0.0 and r["darf"] == 0.0


def test_simulacao_venda_day_trade_e_acima_de_20_mil():
    compra = {"data": "2026-03-20", "ticker": "FICT3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 10.0, "custos": 0.0}
    venda = {"data": "2026-03-20", "ticker": "FICT3", "classe": "acao", "qtd": 100, "preco": 250.0, "custos": 0.0}
    r = A.simular_venda([compra], venda)
    assert r["base_comum_day"] == 24_000.0 and r["ir_comum_day"] == 4_800.0
    assert r["isento_acoes"] == 0.0


def test_simulacao_venda_erros():
    base = operacoes_ficticias()
    with pytest.raises(ValueError):
        A.simular_venda(base, {"ticker": "FICT3", "qtd": 10, "preco": 1.0})  # sem data
    with pytest.raises(ValueError):
        A.simular_venda(base, {"data": "2026-04-01", "ticker": "FICT3", "qtd": -5, "preco": 1.0})
    with pytest.raises(ValueError):
        A.simular_venda(base, {"data": "não é data", "ticker": "FICT3", "qtd": 5, "preco": 1.0})


def test_rotas_fiscais_na_api(ambiente):
    cli, *_ = ambiente
    cid = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "Fiscal"})[1]["id"]
    for op in operacoes_ficticias():
        corpo = {k: op[k] for k in ("data", "ticker", "tipo", "qtd", "preco", "custos")} | {"classe": op["classe"]}
        assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, corpo)[0] == 201
    s, r, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/fiscal/relatorio-anual", DONO, {"ano": 2026})
    assert s == 200
    assert r["selo"] == "PROVISORIO_AGUARDANDO_HOMOLOGACAO_CONTABIL"
    assert next(p for p in r["posicoes_31_12"] if p["ticker"] == "FICT3")["custo_total"] == 1505.0
    s, sim, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/fiscal/simular-venda", DONO,
                              {"ticker": "FICT3", "data": "2026-12-28", "qtd": 10, "preco": 20.0, "custos": 1.0})
    assert s == 200 and sim["simulacao"] is True and sim["mes"] == "2026-12"
    # estranho não lê; corpo inválido vira 422
    assert cli.chamar("POST", f"/api/carteiras/{cid}/fiscal/relatorio-anual", ESTRANHO, {"ano": 2026})[0] == 403
    assert cli.chamar("POST", f"/api/carteiras/{cid}/fiscal/relatorio-anual", DONO, {"ano": 1899})[0] == 422
    assert cli.chamar("POST", f"/api/carteiras/{cid}/fiscal/simular-venda", DONO,
                      {"ticker": "FICT3", "data": "2026-12-28", "qtd": 0, "preco": 20.0})[0] == 422
