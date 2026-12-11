"""V2-34: watchlist (favoritos), alertas com consentimento, screener e fechamento mensal."""
from config import carregar
from conftest import ADMIN, ORIGEM, Cliente, VerificadorFalso, token
from cripto import Cofre, KmsLocal
from main import criar_app
from repositorio import RepositorioMemoria
from test_auditoria_qa import DONO, nova_carteira


class CotacoesFalsas:
    nome = "teste"

    def __init__(self, precos):
        self.precos = precos

    def buscar(self, tickers):
        return {t: {"preco": self.precos[t], "quando": "2026-12-11T15:00:00Z"} for t in tickers if t in self.precos}


def _cli(precos):
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM, "GURI_LIMITE_REQ_MIN": "1000"})
    repo = RepositorioMemoria()
    app = criar_app(cfg, repo=repo, cofre=Cofre(KmsLocal()), verificador=VerificadorFalso(),
                    ler_isolado=False, cotacoes=CotacoesFalsas(precos))
    return Cliente(app), repo


def test_watchlist_alertas_com_consentimento_screener_e_fechamento():
    cli, repo = _cli({"ABCD3": 18.0, "IMOB11": 105.0})
    cid = nova_carteira(cli)
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, {
        "data": "2026-11-10", "ticker": "ABCD3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 20.0, "custos": 5.0,
    })[0] == 201
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/proventos", DONO, {
        "ticker": "ABCD3", "tipo": "dividendo", "data_pagamento": "2026-11-20",
        "valor_por_cota": 0.5, "qtd": 100, "confirmado": True,
    })[0] == 201

    favs = [
        {"ticker": "ABCD3", "classe": "acao", "preco_alvo_baixo": 19.0, "nota": "Aumentar abaixo de 19"},
        {"ticker": "IMOB11", "classe": "fii", "preco_alvo_alto": 100.0, "nota": "Avaliar ganho"},
    ]

    # Sem consentimento: nenhum alerta dispara.
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/exploracao", DONO, {
        "favoritos": favs, "alertas_consentimento": False,
    })[0] == 200
    bruto = repo.obter_registro(cid, "ativos", "exploracao")
    assert bruto is not None and "Aumentar abaixo" not in str(bruto["dados"])

    s, r, *_ = cli.chamar("GET", f"/api/carteiras/{cid}/exploracao?mes=2026-11", DONO)
    assert s == 200
    assert r["alertas_consentimento"] is False
    assert r["alertas"] == []
    assert r["fechamento_mensal"]["mes"] == "2026-11"
    assert r["fechamento_mensal"]["operacoes"] == 1
    assert r["fechamento_mensal"]["compras"] == 2005.0
    assert r["fechamento_mensal"]["proventos_recebidos"] == 50.0

    # Com consentimento explícito: alertas disparam para alvo baixo e alto.
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/exploracao", DONO, {
        "favoritos": favs, "alertas_consentimento": True,
    })[0] == 200
    s, r2, *_ = cli.chamar("GET", f"/api/carteiras/{cid}/exploracao?classe=fii&apenas_favoritos=1", DONO)
    assert s == 200
    assert len(r2["alertas"]) == 2
    assert {a["tipo"] for a in r2["alertas"]} == {"abaixo_alvo", "acima_alvo"}
    assert [x["ticker"] for x in r2["screener"]] == ["IMOB11"]


def test_validacao_e_permissoes_exploracao(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/exploracao", DONO, {
        "favoritos": [{"ticker": "ABCD3", "preco_alvo_baixo": 50, "preco_alvo_alto": 30}],
    })[0] == 422
    assert cli.chamar("GET", f"/api/carteiras/{cid}/exploracao?mes=2026-99", DONO)[0] == 422

    leitor = token("u2", "leitor@exemplo.com")
    cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "leitor@exemplo.com", "papel": "leitor"})
    cli.chamar("GET", "/api/eu", leitor)
    assert cli.chamar("GET", f"/api/carteiras/{cid}/exploracao", leitor)[0] == 200
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/exploracao", leitor, {"favoritos": []})[0] == 403
