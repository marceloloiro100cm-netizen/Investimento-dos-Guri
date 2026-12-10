"""Item 2.1 do plano V2 (V2-11 e M06 do Plano Diretor): prejuízo a compensar e IRRF de antes do app."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api", "calculos"))
import consultor as A  # noqa: E402
from conftest import token  # noqa: E402
from test_auditoria_qa import DONO, mov, nova_carteira  # noqa: E402


def op(data, tipo, qtd, preco, ticker="PETR4", classe="acao"):
    return {"data": data, "ticker": ticker, "classe": classe, "tipo": tipo, "qtd": qtd, "preco": preco}


VENDA_GRANDE = [op("2026-03-10", "C", 100, 10), op("2026-04-06", "V", 100, 300)]  # lucro 29 mil, vendas 30 mil


def test_prejuizo_anterior_compensa_lucro_do_mesmo_grupo():
    rel = A.apurar_renda_variavel(VENDA_GRANDE, {"prejuizo": {"comum_swing": 9_000, "fii": 5_000}})
    abril = rel["meses"][-1]
    assert abril["base_comum_swing"] == 20_000
    assert abril["prejuizo_a_compensar"] == {"comum_swing": 0.0, "comum_day": 0.0, "fii": 5_000.0}


def test_sem_saldos_nada_muda():
    assert A.apurar_renda_variavel(VENDA_GRANDE) == A.apurar_renda_variavel(VENDA_GRANDE, {})


def test_irrf_anterior_abate_so_no_mesmo_ano():
    mesmo_ano = A.apurar_renda_variavel(VENDA_GRANDE, {"irrf": {"ano": 2026, "valor": 100}})["meses"][-1]
    outro_ano = A.apurar_renda_variavel(VENDA_GRANDE, {"irrf": {"ano": 2025, "valor": 100}})["meses"][-1]
    assert round(outro_ano["darf"] - mesmo_ano["darf"], 2) == 100.00


def test_saldos_gravados_entram_no_painel_e_no_backup(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    for corpo in (mov("2026-03-10", qtd=100, preco=10), mov("2026-04-06", tipo="V", qtd=100, preco=300)):
        assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, corpo)[0] == 201
    saldos = {"prejuizo_comum_swing": 9000, "prejuizo_comum_day": 0, "prejuizo_fii": 0, "irrf_ano": None, "irrf_valor": 0}
    s, j, _, _ = cli.chamar("PUT", f"/api/carteiras/{cid}/saldos", DONO, saldos)
    assert s == 200, j
    p = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)[1]
    assert p["apuracao"][-1]["base_comum_swing"] == 20_000
    assert p["saldos_iniciais"]["prejuizo_comum_swing"] == 9000
    backup = json.loads(cli.chamar("GET", f"/api/carteiras/{cid}/exportar?formato=json", DONO)[3])
    assert backup["saldos_iniciais"]["prejuizo_comum_swing"] == 9000


def test_saldos_validados_e_leitor_nao_grava(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    url = f"/api/carteiras/{cid}/saldos"
    assert cli.chamar("PUT", url, DONO, {"prejuizo_comum_swing": -1})[0] == 422
    assert cli.chamar("PUT", url, DONO, {"irrf_valor": 50})[0] == 422  # IRRF sem o ano
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "leitora@exemplo.com", "papel": "leitor"})[0] == 201
    leitora = token("u2", "leitora@exemplo.com")
    assert cli.chamar("GET", "/api/eu", leitora)[0] == 200
    assert cli.chamar("PUT", url, leitora, {"prejuizo_fii": 10})[0] == 403
