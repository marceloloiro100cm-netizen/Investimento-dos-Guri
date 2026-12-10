"""S09: o papel de quem age é conferido na mesma transação que grava.
S20: o servidor põe um teto na sessão, mesmo que o navegador renove o token sozinho."""
import pytest
from conftest import ADMIN, token
from test_auditoria_qa import DONO, HASH_A, importar, mov, nova_carteira


@pytest.fixture
def corrida(ambiente, monkeypatch):
    """Entre a primeira conferência e a gravação, o dono vira leitor (outro dono mudou, em outra aba)."""
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    repo.alterar_carteira(cid, lambda a: {"papeis": {"u1": "dono", "u9": "editor", "u8": "editor"},
                                          "membros_uids": ["u1", "u8", "u9"],
                                          "emails": {**a["emails"], "u9": "nove@exemplo.com", "u8": "oito@exemplo.com"}})
    original = repo.alterar_carteira

    def no_meio(c, fn):
        original(c, lambda a: {"papeis": {"u1": "leitor", "u9": "dono", "u8": "editor"}})  # u9 promoveu-se e rebaixou u1
        return original(c, fn)
    monkeypatch.setattr(repo, "alterar_carteira", no_meio)
    return cli, repo, cid


def test_renomear_com_papel_perdido_no_meio_nao_grava(corrida):
    cli, repo, cid = corrida
    s, j, _, _ = cli.chamar("PATCH", f"/api/carteiras/{cid}", DONO, {"nome": "Outro nome"})
    assert s == 403, j
    assert repo.obter_carteira(cid)["nome"] == "Família"


def test_convidar_com_papel_perdido_no_meio_nao_grava(corrida):
    cli, repo, cid = corrida
    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "x@exemplo.com", "papel": "leitor"})
    assert s == 403, j
    assert not repo.obter_carteira(cid).get("convites")


def test_mudar_papel_com_papel_perdido_no_meio_nao_grava(corrida):
    cli, repo, cid = corrida
    s, j, _, _ = cli.chamar("PATCH", f"/api/carteiras/{cid}/membros/u8", DONO, {"papel": "leitor"})
    assert s == 403, j
    assert repo.obter_carteira(cid)["papeis"]["u8"] == "editor"


def test_importar_com_papel_perdido_no_meio_nao_grava(corrida):
    cli, repo, cid = corrida
    s, j, _, _ = importar(cli, cid, HASH_A, [mov("2026-03-10")])
    assert s == 403, j
    assert not repo.listar_registros(cid, "movimentacoes")


def test_sair_sozinho_continua_valendo(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    repo.alterar_carteira(cid, lambda a: {"papeis": {"u1": "dono", "u9": "dono"}, "membros_uids": ["u1", "u9"]})
    s, j, _, _ = cli.chamar("DELETE", f"/api/carteiras/{cid}/membros/u1", DONO)
    assert s == 200, j
    assert "u1" not in repo.obter_carteira(cid)["papeis"]


# ---- S20 --------------------------------------------------------------------------------------
def test_sessao_mais_velha_que_o_teto_e_recusada_com_codigo_de_login(ambiente):
    cli, *_ = ambiente
    s, j, _, _ = cli.chamar("GET", "/api/eu", token("u1", ADMIN, idade_s=13 * 3600))
    assert s == 401 and j["codigo"] == "login" and "expirou" in j["erro"]


def test_sessao_dentro_do_teto_entra(ambiente):
    cli, *_ = ambiente
    assert cli.chamar("GET", "/api/eu", token("u1", ADMIN, idade_s=11 * 3600))[0] == 200
