"""Testes da decisao do portao por faixa (.github/scripts/portao_faixa.py). Sem rede."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github" / "scripts"))

import portao_faixa as P  # noqa: E402

COMUM = ["docs/algo.md", "web/app.js"]


def decide(rotulos, arquivos=COMUM, truncado=False):
    return P.decidir(rotulos, arquivos, truncado)


# --- faixa -----------------------------------------------------------------------------------

def test_sem_rotulo_de_faixa_falha_mesmo_com_todos_os_ok():
    ok, motivo = decide(["V2-01", "revisor-ok", "tester-ok", "seguranca-ok", "validador-ok"])
    assert not ok and "faixa" in motivo


def test_sem_nenhum_rotulo_ou_nulo_falha():
    assert decide([])[0] is False
    assert P.decidir(None, None)[0] is False


def test_varias_faixas_vale_a_mais_rigorosa():
    assert P.faixa_de({"lane-A", "lane-C"}) == "lane-C"
    assert P.faixa_de({"lane-B", "lane-A"}) == "lane-B"
    assert decide(["lane-A", "lane-C", "revisor-ok"])[0] is False


def test_nome_de_rotulo_e_exato():
    assert P.faixa_de({"lane-a", "Lane-B", "lane"}) is None
    assert decide(["lane-A", "Revisor-OK"])[0] is False


# --- faixa A ---------------------------------------------------------------------------------

def test_a_com_revisor_ok_passa():
    assert decide(["lane-A", "revisor-ok"])[0] is True


def test_a_sem_revisor_ok_falha():
    ok, motivo = decide(["lane-A"])
    assert not ok and "revisor-ok" in motivo


def test_a_nao_aceita_outros_rotulos_no_lugar_do_revisor():
    assert decide(["lane-A", "tester-ok", "seguranca-ok", "validador-ok", "aprovado-marcelo"])[0] is False


# --- faixa B ---------------------------------------------------------------------------------

def test_b_com_revisor_e_tester_passa():
    assert decide(["lane-B", "revisor-ok", "tester-ok"])[0] is True


def test_b_so_com_revisor_falha_e_diz_o_que_falta():
    ok, motivo = decide(["lane-B", "revisor-ok"])
    assert not ok and "tester-ok" in motivo


def test_b_so_com_tester_falha():
    ok, motivo = decide(["lane-B", "tester-ok"])
    assert not ok and "revisor-ok" in motivo


def test_b_nao_precisa_de_seguranca_nem_validador():
    assert decide(["lane-B", "revisor-ok", "tester-ok"])[0] is True


# --- faixa C ---------------------------------------------------------------------------------

def test_c_com_seguranca_passa():
    assert decide(["lane-C", "revisor-ok", "seguranca-ok", "validador-ok"])[0] is True


def test_c_com_fiscal_passa():
    assert decide(["lane-C", "revisor-ok", "fiscal-ok", "validador-ok"])[0] is True


def test_c_sem_seguranca_nem_fiscal_falha():
    ok, motivo = decide(["lane-C", "revisor-ok", "validador-ok", "tester-ok"])
    assert not ok and "seguranca-ok ou fiscal-ok" in motivo


def test_c_sem_validador_falha():
    ok, motivo = decide(["lane-C", "revisor-ok", "seguranca-ok"])
    assert not ok and "validador-ok" in motivo


def test_c_sem_revisor_falha():
    ok, motivo = decide(["lane-C", "seguranca-ok", "validador-ok"])
    assert not ok and "revisor-ok" in motivo


def test_c_nao_exige_tester():
    assert decide(["lane-C", "revisor-ok", "seguranca-ok", "validador-ok"])[0] is True


def test_aprovado_marcelo_nao_conta_mais():
    assert decide(["lane-B", "revisor-ok", "aprovado-marcelo"])[0] is False
    assert decide(["lane-C", "aprovado-marcelo"])[0] is False


# --- caminhos sensiveis forcam C -------------------------------------------------------------

def test_caminhos_sensiveis_sao_reconhecidos():
    sensiveis = [
        ".github/workflows/ci.yml", ".github/scripts/portao_faixa.py", "firestore.rules", "infra/firestore.rules",
        "firebase.json", "api/cripto.py", "api/seguranca/politica.py", "infra/kms.tf", "deploy/iam/papeis.yaml",
        "api/calculos/calc.py", "api/calculos/tabelas.json", "api/calculadoras.py", "tests/test_fiscal_ir.py",
        "docs/DARF.md", ".\\.github\\workflows\\x.yml", "./.github/dependabot.yml", "API/Cripto.py",
    ]
    for caminho in sensiveis:
        assert P.caminho_sensivel(caminho), caminho


def test_caminhos_comuns_nao_sao_sensiveis():
    comuns = ["docs/ADR/0001.md", "web/app.js", "tests/test_calculos_base.py", "api/main.py", "api/servicos.py",
              "README.md", "api/requirements.txt", "docs/algo.github.md", "tests/test_williams.py"]
    for caminho in comuns:
        assert not P.caminho_sensivel(caminho), caminho


def test_lane_a_com_caminho_sensivel_vira_c_e_exige_os_rotulos_de_c():
    ok, motivo = decide(["lane-A", "revisor-ok"], ["docs/x.md", ".github/workflows/ci.yml"])
    assert not ok and "lane-C" in motivo and "validador-ok" in motivo


def test_lane_b_com_caminho_fiscal_vira_c():
    ok, motivo = decide(["lane-B", "revisor-ok", "tester-ok"], ["api/calculos/calc.py"])
    assert not ok and "lane-C" in motivo


def test_caminho_sensivel_com_rotulos_de_c_passa():
    rotulos = ["lane-B", "revisor-ok", "fiscal-ok", "validador-ok"]
    assert decide(rotulos, ["api/calculos/calc.py"])[0] is True


def test_diff_truncado_forca_c():
    assert decide(["lane-A", "revisor-ok"], COMUM, truncado=True)[0] is False
    assert decide(["lane-A", "revisor-ok", "seguranca-ok", "validador-ok"], COMUM, truncado=True)[0] is True


def test_sem_rotulo_de_faixa_falha_mesmo_com_caminho_sensivel():
    assert decide(["revisor-ok"], [".github/workflows/ci.yml"])[0] is False


def test_arquivos_vazios_ou_nulos_nao_quebram():
    assert P.decidir(["lane-A", "revisor-ok"], None)[0] is True
    assert P.decidir(["lane-A", "revisor-ok"], ["", None])[0] is True
