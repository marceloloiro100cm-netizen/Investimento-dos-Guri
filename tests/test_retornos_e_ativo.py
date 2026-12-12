"""V2-19: XIRR, TWR mensal, benchmarks e página de detalhe do ativo na API."""
from config import carregar
from conftest import ADMIN, ORIGEM, Cliente, VerificadorFalso, token
from cripto import Cofre, KmsLocal
from main import criar_app
from repositorio import RepositorioMemoria
from test_auditoria_qa import DONO, nova_carteira


class CotacoesTeste:
    nome = "fonte-ficticia"

    def __init__(self, precos):
        self.precos = precos

    def buscar(self, tickers):
        return {t: {"preco": self.precos[t], "quando": "2026-12-11T15:00:00Z"} for t in tickers if t in self.precos}


def _app_com_cotacoes(precos):
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM, "GURI_LIMITE_REQ_MIN": "1000"})
    app = criar_app(cfg, repo=RepositorioMemoria(), cofre=Cofre(KmsLocal()),
                    verificador=VerificadorFalso(), ler_isolado=False, cotacoes=CotacoesTeste(precos))
    return Cliente(app)


def test_retornos_calcula_xirr_twr_e_benchmarks_com_cotacoes():
    cli = _app_com_cotacoes({"ABCD3": 120.0})
    cid = nova_carteira(cli)
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, {
        "data": "2026-01-10", "ticker": "ABCD3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 100.0,
    })[0] == 201
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/proventos", DONO, {
        "ticker": "ABCD3", "tipo": "dividendo", "data_pagamento": "2026-06-15",
        "valor_por_cota": 2.0, "qtd": 100, "confirmado": True,
    })[0] == 201

    s, r, *_ = cli.chamar("GET", f"/api/carteiras/{cid}/retornos", DONO)
    assert s == 200
    assert r["base"] == "mercado"
    assert r["patrimonio_atual"] == 12_000.0
    assert r["xirr"]["taxa"] is not None and r["xirr"]["taxa"] > 0.2
    assert r["twr_acumulado"] is not None and r["twr_acumulado"] > 0.15
    assert len(r["evolucao_mensal"]) >= 2
    assert any(b["id"] == "cdi" for b in r["benchmarks"])
    assert r["fonte_benchmarks"]


def test_detalhe_ativo_retorna_posicao_xirr_proventos_e_valida_erros():
    cli = _app_com_cotacoes({"ABCD3": 120.0})
    cid = nova_carteira(cli)
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, {
        "data": "2026-01-10", "ticker": "ABCD3", "classe": "acao", "tipo": "C", "qtd": 10, "preco": 100.0,
    })[0] == 201
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/proventos", DONO, {
        "ticker": "ABCD3", "tipo": "dividendo", "data_pagamento": "2026-05-10",
        "valor_por_cota": 5.0, "qtd": 10, "confirmado": True,
    })[0] == 201

    s, d, *_ = cli.chamar("GET", f"/api/carteiras/{cid}/ativos/ABCD3", DONO)
    assert s == 200
    assert d["ticker"] == "ABCD3"
    assert d["posicao"]["valor_mercado"] == 1200.0
    assert d["posicao"]["resultado"] == 200.0
    assert d["proventos_recebidos_total"] == 50.0
    assert d["xirr"]["taxa"] is not None and d["xirr"]["taxa"] > 0.2
    assert len(d["movimentacoes"]) == 1 and len(d["proventos"]) == 1

    # Ativo inexistente -> 404; código malformado -> 422; sem acesso -> 403.
    assert cli.chamar("GET", f"/api/carteiras/{cid}/ativos/XXXX4", DONO)[0] == 404
    assert cli.chamar("GET", f"/api/carteiras/{cid}/ativos/invalido!!", DONO)[0] == 422
    estranho = token("u9", "estranho@exemplo.com")
    assert cli.chamar("GET", f"/api/carteiras/{cid}/retornos", estranho)[0] == 403
    assert cli.chamar("GET", f"/api/carteiras/{cid}/ativos/ABCD3", estranho)[0] == 403


def test_retornos_carteira_vazia_nao_quebra(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    s, r, *_ = cli.chamar("GET", f"/api/carteiras/{cid}/retornos", DONO)
    assert s == 200
    assert r["patrimonio_atual"] == 0.0
    assert r["xirr"]["taxa"] is None
    assert r["evolucao_mensal"] == []
