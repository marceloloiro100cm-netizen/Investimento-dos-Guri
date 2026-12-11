"""V2-17: verificação do catálogo de fontes de mercado, TTL e validade de premissas (dados fictícios)."""
from datetime import date, timedelta
import io
import json
import os
import urllib.error

from calculos import indicadores as IND
from cotacoes import VALIDADE_S, FonteBrapi

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CATALOGO = os.path.join(RAIZ, "docs", "FONTES_DE_MERCADO.md")


def _ler_catalogo() -> str:
    with open(CATALOGO, encoding="utf-8") as f:
        return f.read()


def test_catalogo_cobre_todas_as_fontes_do_app_e_alternativas():
    texto = _ler_catalogo()
    esperadas = [
        "brapi.dev",
        "BCB",
        "Copom",
        "Focus",
        "IBGE",
        "Tesouro Direto",
        "Tesouro Transparente",
        "CVM Dados Abertos",
        "Mais Retorno",
        "ANBIMA",
        "B3",
        "S&P Dow Jones Indices",
    ]
    faltando = [fonte for fonte in esperadas if fonte not in texto]
    assert not faltando, f"fontes ausentes no catálogo V2-17: {faltando}"


def test_catalogo_marca_limites_juridicos_vereditos_e_pendencias():
    texto = _ler_catalogo()
    minusculo = texto.lower()
    assert "não é parecer jurídico" in minusculo
    assert "permitido com atribuição" in minusculo
    assert "a confirmar" in minusculo
    assert "não confirmado" in minusculo
    assert "não permitido" in minusculo
    assert "https://brapi.dev/legal/terms-of-use" in texto
    assert "https://dados.cvm.gov.br/about" in texto
    assert "https://www.tesourotransparente.gov.br/sobre/dados-abertos/termos-de-uso" in texto
    assert "https://maisretorno.com/termos-de-uso" in texto
    assert "pendências exclusivas de marcelo" in minusculo


def test_catalogo_documenta_ttl_e_validade_do_codigo():
    texto = _ler_catalogo()
    assert VALIDADE_S == 20 * 60
    assert IND.VALIDADE_PREMISSAS_DIAS == 45
    assert "VALIDADE_S = 1200" in texto
    assert "VALIDADE_PREMISSAS_DIAS = 45" in texto


def test_ttl_brapi_e_falha_nunca_vira_zero_com_dados_ficticios():
    relogio = [10_000.0]
    chamadas = []

    def abrir_ficticio(req, timeout):
        chamadas.append(req.full_url)
        if "FAIL9" in req.full_url:
            raise urllib.error.URLError("offline fictício")
        corpo = {
            "results": [
                {"symbol": "FICT4", "regularMarketPrice": 42.5, "regularMarketTime": "2026-12-11T18:00:00Z"},
            ]
        }
        return io.BytesIO(json.dumps(corpo).encode())

    fonte = FonteBrapi("tok-de-teste", abrir=abrir_ficticio, relogio=lambda: relogio[0])
    primeiro = fonte.buscar(["FICT4"])
    assert primeiro["FICT4"]["preco"] == 42.5
    assert len(chamadas) == 1

    # Dentro do TTL: não faz nova requisição externa
    relogio[0] += VALIDADE_S - 1
    assert fonte.buscar(["FICT4"])["FICT4"]["preco"] == 42.5
    assert len(chamadas) == 1

    # Após expirar o TTL: renova
    relogio[0] += 2
    assert fonte.buscar(["FICT4"])["FICT4"]["preco"] == 42.5
    assert len(chamadas) == 2

    # Falha externa nunca devolve preço zero
    assert fonte.buscar(["FAIL9"]) == {}


def test_validade_das_premissas_dispara_apos_45_dias():
    ref = date.fromisoformat(IND.INDICADORES["data_referencia"])
    assert IND.premissas_desatualizadas(hoje=ref) is False
    assert IND.premissas_desatualizadas(hoje=ref + timedelta(days=IND.VALIDADE_PREMISSAS_DIAS)) is False
    assert IND.premissas_desatualizadas(hoje=ref + timedelta(days=IND.VALIDADE_PREMISSAS_DIAS + 1)) is True
