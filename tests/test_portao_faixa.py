"""Testes da decisao do portao por faixa (.github/scripts/portao_faixa.py). Sem rede."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts"))

import portao_faixa as P  # noqa: E402

MARCELO = "marceloloiro100cm-netizen"
HEAD = "abc123"


def revisao(login, estado, commit=HEAD):
    return {"user": {"login": login}, "state": estado, "commit_id": commit}


def rotulagem(rotulo, ator, evento="labeled"):
    return {"event": evento, "label": {"name": rotulo}, "actor": {"login": ator}}


def decide(rotulos, revisoes=(), eventos=(), head=HEAD):
    return P.decidir(rotulos, list(revisoes), list(eventos), head)


# --- faixa ---------------------------------------------------------------------------------

def test_sem_rotulo_de_faixa_falha():
    ok, motivo = decide(["V2-01", "ciclo-1", "revisor-ok"])
    assert not ok and "faixa" in motivo


def test_sem_nenhum_rotulo_falha():
    assert decide([])[0] is False


def test_varias_faixas_vale_a_mais_rigorosa():
    assert P.faixa_de({"lane-A", "lane-C"}) == "lane-C"
    assert P.faixa_de({"lane-B", "lane-A"}) == "lane-B"
    # A com revisor-ok, mas tambem C: precisa da aprovacao de Marcelo
    assert decide(["lane-A", "lane-C", "revisor-ok"])[0] is False


def test_nome_de_rotulo_e_exato():
    assert P.faixa_de({"lane-a", "Lane-B", "lane"}) is None


# --- faixa A -------------------------------------------------------------------------------

def test_faixa_a_com_revisor_ok_passa():
    assert decide(["lane-A", "revisor-ok"])[0] is True


def test_faixa_a_sem_revisor_ok_falha():
    ok, motivo = decide(["lane-A"])
    assert not ok and "revisor-ok" in motivo


def test_faixa_a_nao_aceita_so_aprovado_marcelo():
    assert decide(["lane-A", "aprovado-marcelo"], eventos=[rotulagem("aprovado-marcelo", MARCELO)])[0] is False


# --- faixas B e C: aprovacao por revisao ----------------------------------------------------

def test_b_e_c_com_aprovacao_de_marcelo_no_commit_atual_passam():
    for faixa in ("lane-B", "lane-C"):
        assert decide([faixa], revisoes=[revisao(MARCELO, "APPROVED")])[0] is True


def test_aprovacao_de_outra_pessoa_nao_vale():
    assert decide(["lane-B"], revisoes=[revisao("outra-pessoa", "APPROVED")])[0] is False


def test_revisor_ok_nao_basta_em_b_e_c():
    assert decide(["lane-B", "revisor-ok"])[0] is False
    assert decide(["lane-C", "revisor-ok"])[0] is False


def test_aprovacao_de_commit_antigo_nao_vale():
    assert decide(["lane-C"], revisoes=[revisao(MARCELO, "APPROVED", commit="velho")])[0] is False


def test_pedido_de_mudancas_depois_da_aprovacao_anula():
    rev = [revisao(MARCELO, "APPROVED"), revisao(MARCELO, "CHANGES_REQUESTED")]
    assert decide(["lane-B"], revisoes=rev)[0] is False


def test_aprovacao_depois_do_pedido_de_mudancas_vale():
    rev = [revisao(MARCELO, "CHANGES_REQUESTED"), revisao(MARCELO, "APPROVED")]
    assert decide(["lane-B"], revisoes=rev)[0] is True


def test_comentario_nao_anula_aprovacao():
    rev = [revisao(MARCELO, "APPROVED"), revisao(MARCELO, "COMMENTED")]
    assert decide(["lane-B"], revisoes=rev)[0] is True


def test_aprovacao_descartada_nao_vale():
    rev = [revisao(MARCELO, "APPROVED"), revisao(MARCELO, "DISMISSED")]
    assert decide(["lane-C"], revisoes=rev)[0] is False


def test_sem_sha_do_commit_nao_aprova():
    assert P.decidir(["lane-B"], [revisao(MARCELO, "APPROVED", commit=None)], [], None)[0] is False
    assert P.decidir(["lane-B"], [revisao(MARCELO, "APPROVED", commit="")], [], "")[0] is False


def test_login_e_comparado_sem_diferenciar_maiusculas():
    assert decide(["lane-B"], revisoes=[revisao(MARCELO.upper(), "APPROVED")])[0] is True


# --- faixas B e C: rotulo aprovado-marcelo --------------------------------------------------

def test_rotulo_aplicado_por_marcelo_passa():
    ev = [rotulagem("aprovado-marcelo", MARCELO)]
    for faixa in ("lane-B", "lane-C"):
        assert decide([faixa, "aprovado-marcelo"], eventos=ev)[0] is True


def test_rotulo_aplicado_por_outra_pessoa_nao_passa():
    ev = [rotulagem("aprovado-marcelo", "outra-pessoa")]
    assert decide(["lane-B", "aprovado-marcelo"], eventos=ev)[0] is False


def test_rotulo_reaplicado_por_outra_pessoa_nao_passa():
    ev = [rotulagem("aprovado-marcelo", MARCELO), rotulagem("aprovado-marcelo", "outra-pessoa")]
    assert decide(["lane-C", "aprovado-marcelo"], eventos=ev)[0] is False


def test_rotulo_removido_nao_passa_mesmo_com_historico():
    ev = [rotulagem("aprovado-marcelo", MARCELO), rotulagem("aprovado-marcelo", MARCELO, "unlabeled")]
    assert decide(["lane-B"], eventos=ev)[0] is False


def test_rotulo_sem_evento_de_aplicacao_nao_passa():
    assert decide(["lane-B", "aprovado-marcelo"], eventos=[])[0] is False


def test_evento_de_outro_rotulo_nao_conta():
    ev = [rotulagem("revisor-ok", MARCELO)]
    assert decide(["lane-B", "aprovado-marcelo"], eventos=ev)[0] is False


def test_entradas_vazias_ou_nulas_nao_quebram():
    assert P.decidir(None, None, None, None)[0] is False
    assert P.decidir(["lane-B"], None, None, HEAD)[0] is False
