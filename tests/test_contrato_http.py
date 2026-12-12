"""O catálogo documenta os métodos, caminhos, cabeçalhos e erros publicados pela aplicação (V2-03)."""
from pathlib import Path
import re
import tomllib

from test_auditoria_qa import DONO


def test_rotas_documentadas_correspondem_a_aplicacao(ambiente):
    cliente, *_ = ambiente
    contrato = (Path(__file__).resolve().parents[1] / "docs/CONTRATO_HTTP.md").read_text(encoding="utf-8")
    rotas_tabela = re.findall(r"^\| ([A-Z ,]+) \| `(/api/[^\x60]+)` \|", contrato, re.MULTILINE)
    documentadas = {
        (metodo.strip(), caminho.split("?")[0])
        for metodos, caminho in rotas_tabela
        for metodo in metodos.split(",")
    }
    reais = {
        (metodo, rota.path)
        for rota in cliente.app.routes
        if rota.path.startswith("/api/") and ":path}" not in rota.path
        for metodo in rota.methods
        if metodo != "HEAD"  # Starlette registra HEAD implicitamente para GET.
    }
    assert reais == documentadas, f"Faltam: {reais - documentadas}. Sobram: {documentadas - reais}."


def test_contrato_cabecalhos_e_erros_padrao(ambiente):
    cli, *_ = ambiente
    s, j, h, _ = cli.chamar("GET", "/api/saude")
    assert s == 200 and j == {"ok": True}
    assert h.get("cache-control") == "no-store"
    assert h.get("x-content-type-options") == "nosniff"
    assert h.get("referrer-policy") == "no-referrer"
    assert h.get("cross-origin-resource-policy") == "same-origin"

    s404, j404, _, _ = cli.chamar("GET", "/api/rota-inexistente-contrato")
    assert s404 == 404 and j404 == {"erro": "rota inexistente"}

    s401, j401, _, _ = cli.chamar("GET", "/api/eu")
    assert s401 == 401 and j401.get("codigo") == "login" and "erro" in j401

    s422, j422, _, _ = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "", "extra": 1})
    assert s422 == 422 and j422.get("erro") == "dados inválidos" and isinstance(j422.get("detalhes"), list)


def test_pyproject_configura_ruff_e_mypy():
    caminho = Path(__file__).resolve().parents[1] / "api/pyproject.toml"
    dados = tomllib.loads(caminho.read_text(encoding="utf-8"))
    assert "ruff" in dados["tool"] and "lint" in dados["tool"]["ruff"]
    assert "mypy" in dados["tool"] and dados["tool"]["mypy"]["python_version"] == "3.13"
