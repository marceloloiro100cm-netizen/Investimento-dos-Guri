"""V2-27: catálogo de instrumentos B3 e instituições financeiras BR."""
from pathlib import Path
import re
import shutil
import subprocess

from esquemas import TICKER
from test_auditoria_qa import DONO

RAIZ = Path(__file__).resolve().parents[1]


def test_catalogo_http_retorna_instrumentos_e_instituicoes_validos(ambiente):
    cli, *_ = ambiente
    # Exige autenticação.
    assert cli.chamar("GET", "/api/catalogo")[0] == 401

    s, dados, *_ = cli.chamar("GET", "/api/catalogo", DONO)
    assert s == 200
    assert len(dados["instrumentos"]) >= 40
    assert len(dados["instituicoes"]) >= 20

    tickers = [x["ticker"] for x in dados["instrumentos"]]
    assert len(tickers) == len(set(tickers)), "tickers duplicados no catálogo"
    for item in dados["instrumentos"]:
        assert re.fullmatch(TICKER, item["ticker"]), f"ticker inválido: {item['ticker']}"
        assert item["classe"] in ("acao", "fii", "etf", "bdr")
        assert item["nome"]

    nomes_inst = [x["nome"] for x in dados["instituicoes"]]
    assert len(nomes_inst) == len(set(nomes_inst)), "instituições duplicadas no catálogo"
    assert any(x["nome"] == "Tesouro Nacional" and x["fgc"] is False for x in dados["instituicoes"])

    # Filtro ?q= funciona para tickers e instituições.
    s2, filt, *_ = cli.chamar("GET", "/api/catalogo?q=HGLG", DONO)
    assert s2 == 200 and [x["ticker"] for x in filt["instrumentos"]] == ["HGLG11"]

    s3, filt2, *_ = cli.chamar("GET", "/api/catalogo?q=Itau", DONO)
    assert s3 == 200 and any("Itaú" in x["nome"] for x in filt2["instituicoes"])
    s4, filt3, *_ = cli.chamar("GET", "/api/catalogo?q=Ita%C3%BA", DONO)
    assert s4 == 200 and any("Itaú" in x["nome"] for x in filt3["instituicoes"])

    # Termo longo demais -> 422.
    assert cli.chamar("GET", "/api/catalogo?q=" + "a" * 61, DONO)[0] == 422


def test_suite_node_catalogo():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--test", str(RAIZ / "tests/front/catalogo.test.mjs")],
                       capture_output=True, text=True, check=False)
    assert r.returncode == 0, f"Falha nos testes Node de catálogo:\n{r.stdout}\n{r.stderr}"
