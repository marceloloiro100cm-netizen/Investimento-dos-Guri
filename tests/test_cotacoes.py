"""Item 2.4 do plano V2: cotações da brapi.dev para o valor de mercado da renda variável."""
import io
import json
import urllib.error

import pytest

from conftest import ADMIN, Cliente, VerificadorFalso, token
from cotacoes import FonteBrapi

DONO = token("u1", ADMIN)
TOKEN_FALSO = "tok-de-teste"


class Transporte:
    """Faz o papel da brapi: guarda cada pedido e responde como ela."""

    def __init__(self, precos, limite_por_pedido=10, falhar=None):
        self.precos, self.limite, self.falhar, self.pedidos = precos, limite_por_pedido, falhar, []

    def __call__(self, req, timeout):
        self.pedidos.append(req)
        if self.falhar:
            raise self.falhar
        tickers = req.full_url.rsplit("/", 1)[1].split(",")
        if len(tickers) > self.limite:
            corpo = json.dumps({"error": True, "code": "QUOTES_PER_REQUEST_EXCEEDED"}).encode()
            raise urllib.error.HTTPError(req.full_url, 400, "Bad Request", {}, io.BytesIO(corpo))
        resultados = [{"symbol": t, "regularMarketPrice": self.precos[t], "regularMarketTime": "2026-12-10T21:00:00.000Z"}
                      for t in tickers if t in self.precos]  # ativo desconhecido some da resposta, como na brapi
        return io.BytesIO(json.dumps({"results": resultados}).encode())


def fonte(transporte, relogio=lambda: 1000.0):
    return FonteBrapi(TOKEN_FALSO, abrir=transporte, relogio=relogio)


def test_busca_em_lotes_de_10_com_token_no_cabecalho():
    precos = {f"ABCD{i}": 10.0 + i for i in range(1, 13)}
    t = Transporte(precos)
    r = fonte(t).buscar(sorted(precos))
    assert {k: v["preco"] for k, v in r.items()} == precos
    assert len(t.pedidos) == 2
    for req in t.pedidos:
        assert req.get_header("Authorization") == f"Bearer {TOKEN_FALSO}"
        assert TOKEN_FALSO not in req.full_url and req.full_url.startswith("https://brapi.dev/api/quote/")


def test_plano_que_recusa_o_lote_cai_para_um_por_vez():
    t = Transporte({"ITSA4": 12.73, "TAEE11": 38.5}, limite_por_pedido=1)
    r = fonte(t).buscar(["ITSA4", "TAEE11"])
    assert r["ITSA4"]["preco"] == 12.73 and r["TAEE11"]["preco"] == 38.5
    assert len(t.pedidos) == 3  # o lote recusado e mais um pedido por ativo


def test_guarda_a_cotacao_por_20_minutos():
    agora = [1000.0]
    t = Transporte({"ITSA4": 12.73})
    f = fonte(t, relogio=lambda: agora[0])
    f.buscar(["ITSA4"])
    agora[0] += 19 * 60
    f.buscar(["ITSA4"])
    assert len(t.pedidos) == 1
    agora[0] += 2 * 60
    f.buscar(["ITSA4"])
    assert len(t.pedidos) == 2


def test_ativo_desconhecido_fica_sem_cotacao_e_tambem_vai_para_o_cache():
    t = Transporte({"ITSA4": 12.73})
    f = fonte(t)
    assert set(f.buscar(["ITSA4", "XXXX9"])) == {"ITSA4"}
    f.buscar(["XXXX9"])
    assert len(t.pedidos) == 1


@pytest.mark.parametrize("preco", [0, -1, None, "abc", float("inf")])
def test_preco_invalido_e_ignorado(preco):
    assert fonte(Transporte({"ITSA4": preco})).buscar(["ITSA4"]) == {}


def test_falha_de_rede_nao_derruba_nada():
    assert fonte(Transporte({}, falhar=urllib.error.URLError("sem rede"))).buscar(["ITSA4"]) == {}


def test_ticker_fora_do_padrao_nem_chega_a_ser_pedido():
    t = Transporte({"ITSA4": 12.73})
    assert set(fonte(t).buscar(["ITSA4/../x", "itsa4", "ITSA4"])) == {"ITSA4"}
    assert all("/.." not in req.full_url and "itsa4" not in req.full_url for req in t.pedidos)


# --- rota da API -------------------------------------------------------------------------------
def com_fonte(ambiente, fonte_):
    from main import criar_app
    _, repo, cofre, cfg = ambiente
    return Cliente(criar_app(cfg, repo=repo, cofre=cofre, verificador=VerificadorFalso(), ler_isolado=False,
                             cotacoes=fonte_))


def test_rota_devolve_as_cotacoes_e_o_que_ficou_sem(ambiente):
    cli = com_fonte(ambiente, fonte(Transporte({"ITSA4": 12.73})))
    s, j, _, _ = cli.chamar("GET", "/api/cotacoes?tickers=ITSA4,XXXX9", DONO)
    assert s == 200, j
    assert j["ativo"] is True and j["cotacoes"]["ITSA4"]["preco"] == 12.73 and j["sem_cotacao"] == ["XXXX9"]
    assert "brapi" in j["fonte"]


def test_rota_sem_token_configurado_responde_sem_cotacao(ambiente):
    cli, *_ = ambiente
    s, j, _, _ = cli.chamar("GET", "/api/cotacoes?tickers=ITSA4", DONO)
    assert s == 200 and j["ativo"] is False and j["sem_cotacao"] == ["ITSA4"] and j["cotacoes"] == {}


def test_rota_exige_login_e_limita_a_lista(ambiente):
    cli = com_fonte(ambiente, fonte(Transporte({"ITSA4": 12.73})))
    assert cli.chamar("GET", "/api/cotacoes?tickers=ITSA4")[0] == 401
    muitos = ",".join(f"ABCD{i}" for i in range(61))
    assert cli.chamar("GET", f"/api/cotacoes?tickers={muitos}", DONO)[0] == 422
    assert cli.chamar("GET", "/api/cotacoes?tickers=ITSA4%2F..", DONO)[0] == 422
