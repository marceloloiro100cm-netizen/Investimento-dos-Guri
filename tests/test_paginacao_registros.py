"""Leitura paginada de registros fictícios, sem corte silencioso."""
import pytest

from test_auditoria_qa import DONO, nova_carteira
from test_leitura_completa import doc, firestore_falso


@pytest.mark.parametrize("total", [20_001, 50_000])
def test_cursor_do_firestore_percorre_todos_os_ids(total):
    repo = firestore_falso([doc(i) for i in reversed(range(total))])
    assert hasattr(repo, "pagina_registros"), "repositório ainda não expõe cursor"
    cursor, lidos = None, []
    while True:
        itens, cursor = repo.pagina_registros("c1", "movimentacoes", 1_000, cursor)
        lidos.extend(item["id"] for item in itens)
        if cursor is None:
            break
    assert lidos == [f"{i:024x}" for i in range(total)]


def test_cursor_http_continua_mesmo_quando_o_ultimo_id_foi_apagado(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    rota = f"/api/carteiras/{cid}/registros/movimentacoes"
    ids = []
    for data in ("2026-02-02", "2026-01-01", "2026-03-03"):
        status, corpo, *_ = cli.chamar("POST", rota, DONO, {
            "data": data, "ticker": "ABCD3", "classe": "acao", "tipo": "C", "qtd": 1, "preco": 10,
        })
        assert status == 201
        ids.append(corpo["id"])

    status, pagina, *_ = cli.chamar("GET", rota + "?limite=2", DONO)
    assert status == 200
    assert isinstance(pagina, dict), "com limite a rota deve devolver página e cursor"
    assert [r["id"] for r in pagina["itens"]] == sorted(ids)[:2]
    cursor = pagina["proximo_cursor"]
    assert cursor == sorted(ids)[1]
    assert cli.chamar("DELETE", f"{rota}/{cursor}", DONO)[0] == 200
    status, pagina, *_ = cli.chamar("GET", f"{rota}?limite=2&cursor={cursor}", DONO)
    assert status == 200
    assert [r["id"] for r in pagina["itens"]] == sorted(ids)[2:]
    assert pagina["proximo_cursor"] is None
    assert isinstance(cli.chamar("GET", rota, DONO)[1], list)


@pytest.mark.parametrize("consulta", ["limite=0", "limite=1001", "limite=x", "limite=2&cursor=inválido", "cursor="])
def test_consulta_invalida_tem_erro_claro(ambiente, consulta):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    assert cli.chamar("GET", f"/api/carteiras/{cid}/registros/movimentacoes?{consulta}", DONO)[0] == 422


@pytest.mark.parametrize("total", [20_001, 50_000])
def test_repositorio_memoria_percorre_sem_truncar(total):
    import repositorio as R

    repo = R.RepositorioMemoria()
    repo.inserir_registros("c1", "movimentacoes", [doc(i) for i in reversed(range(total))])
    assert len(repo.listar_registros("c1", "movimentacoes")) == total
    cursor, lidos = None, []
    while True:
        itens, cursor = repo.pagina_registros("c1", "movimentacoes", 1_000, cursor)
        lidos.extend(item["id"] for item in itens)
        if cursor is None:
            break
    assert lidos == [f"{i:024x}" for i in range(total)]
