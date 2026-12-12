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


# --- faixa C sem caminho sensivel ------------------------------------------------------------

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

CAMINHOS_DE_SEGURANCA = [
    ".github/workflows/ci.yml", ".github/scripts/portao_faixa.py", "firestore.rules", "infra/firestore.rules",
    "firestore.indexes.json", "firebase.json", ".firebaserc", "api/cripto.py", "api/seguranca/politica.py",
    "infra/kms.tf", "deploy/iam/papeis.yaml",
    "api/main.py", "api/config.py", "api/Dockerfile", "api/.dockerignore", ".dockerignore",
    "api/requirements.txt", "api/requirements-lock.txt", "requirements.txt", "api/requirements-dev.txt",
    "scripts/travar_dependencias.py", "scripts/preparar-google-cloud.sh", "scripts/auditar-google-cloud.sh",
    ".\\.github\\workflows\\x.yml", "./.github/dependabot.yml", "API/Cripto.py", "API/MAIN.PY",
]
CAMINHOS_FISCAIS = [
    "api/calculos/calc.py", "api/calculos/tabelas.json", "api/calculadoras.py", "tests/test_fiscal_ir.py",
    "docs/DARF.md",
]


def test_caminhos_de_seguranca_pedem_seguranca():
    for caminho in CAMINHOS_DE_SEGURANCA:
        assert P.categorias_do_caminho(caminho) == {P.SEGURANCA}, caminho
        assert P.caminho_sensivel(caminho), caminho


def test_caminhos_fiscais_pedem_fiscal():
    for caminho in CAMINHOS_FISCAIS:
        assert P.categorias_do_caminho(caminho) == {P.FISCAL}, caminho


def test_caminho_pode_pedir_os_dois():
    assert P.categorias_do_caminho("api/seguranca/fiscal_x.py") == {P.SEGURANCA, P.FISCAL}


def test_main_e_requirements_agora_sao_sensiveis():
    # antes eram tratados como comuns; a Seguranca (ciclo 2) pediu que forcassem C
    for caminho in ("api/main.py", "api/config.py", "api/requirements.txt", "api/Dockerfile",
                    "api/.dockerignore", "scripts/travar_dependencias.py", "scripts/auditar-google-cloud.sh",
                    ".firebaserc"):
        ok, motivo = decide(["lane-B", "revisor-ok", "tester-ok"], [caminho])
        assert not ok and "lane-C" in motivo and "seguranca-ok" in motivo, caminho


def test_caminhos_comuns_nao_sao_sensiveis():
    comuns = ["docs/ADR/0001.md", "web/app.js", "tests/test_calculos_base.py", "api/servicos.py",
              "api/historico.py", "api/assessoria.py", "README.md", "docs/algo.github.md",
              "tests/test_williams.py", "scripts/outro.sh", "web/main.py", "docs/main.py.md"]
    for caminho in comuns:
        assert not P.caminho_sensivel(caminho), caminho


def test_lane_a_com_caminho_sensivel_vira_c_e_exige_os_rotulos_de_c():
    ok, motivo = decide(["lane-A", "revisor-ok"], ["docs/x.md", ".github/workflows/ci.yml"])
    assert not ok and "lane-C" in motivo and "validador-ok" in motivo and "seguranca-ok" in motivo


def test_lane_b_com_caminho_fiscal_vira_c():
    ok, motivo = decide(["lane-B", "revisor-ok", "tester-ok"], ["api/calculos/calc.py"])
    assert not ok and "lane-C" in motivo and "fiscal-ok" in motivo


# --- especialista ligado ao tipo de caminho (Seguranca, ciclo 2, item 1) ---------------------

def test_workflow_so_com_fiscal_ok_falha():
    ok, motivo = decide(["lane-C", "revisor-ok", "fiscal-ok", "validador-ok"], [".github/workflows/ci.yml"])
    assert not ok and "seguranca-ok" in motivo


def test_workflow_com_seguranca_ok_passa():
    assert decide(["lane-C", "revisor-ok", "seguranca-ok", "validador-ok"], [".github/workflows/ci.yml"])[0] is True


def test_iam_e_seguranca_exigem_seguranca_ok_nao_fiscal():
    for caminho in ("api/seguranca/politica.py", "deploy/iam/papeis.yaml", "api/main.py"):
        assert decide(["lane-C", "revisor-ok", "fiscal-ok", "validador-ok"], [caminho])[0] is False, caminho
        assert decide(["lane-C", "revisor-ok", "seguranca-ok", "validador-ok"], [caminho])[0] is True, caminho


def test_fiscal_so_com_seguranca_ok_falha():
    ok, motivo = decide(["lane-C", "revisor-ok", "seguranca-ok", "validador-ok"], ["api/calculos/calc.py"])
    assert not ok and "fiscal-ok" in motivo


def test_fiscal_com_fiscal_ok_passa():
    assert decide(["lane-C", "revisor-ok", "fiscal-ok", "validador-ok"], ["api/calculos/calc.py"])[0] is True
    assert decide(["lane-B", "revisor-ok", "fiscal-ok", "validador-ok"], ["api/calculos/calc.py"])[0] is True


def test_diff_com_os_dois_tipos_exige_os_dois():
    arquivos = [".github/workflows/ci.yml", "api/calculos/calc.py"]
    base = ["lane-C", "revisor-ok", "validador-ok"]
    assert decide(base + ["seguranca-ok"], arquivos)[0] is False
    assert decide(base + ["fiscal-ok"], arquivos)[0] is False
    assert decide(base + ["seguranca-ok", "fiscal-ok"], arquivos)[0] is True


def test_lane_c_com_caminho_de_seguranca_tambem_exige_o_especialista_certo():
    ok, motivo = decide(["lane-C", "revisor-ok", "validador-ok"], ["api/config.py"])
    assert not ok and "seguranca-ok" in motivo


def test_diff_truncado_forca_c_e_exige_os_dois_especialistas():
    assert decide(["lane-A", "revisor-ok"], COMUM, truncado=True)[0] is False
    base = ["lane-A", "revisor-ok", "validador-ok"]
    assert decide(base + ["seguranca-ok"], COMUM, truncado=True)[0] is False
    assert decide(base + ["fiscal-ok"], COMUM, truncado=True)[0] is False
    assert decide(base + ["seguranca-ok", "fiscal-ok"], COMUM, truncado=True)[0] is True


def test_sem_rotulo_de_faixa_falha_mesmo_com_caminho_sensivel():
    assert decide(["revisor-ok"], [".github/workflows/ci.yml"])[0] is False


def test_arquivos_vazios_ou_nulos_nao_quebram():
    assert P.decidir(["lane-A", "revisor-ok"], None)[0] is True
    assert P.decidir(["lane-A", "revisor-ok"], ["", None])[0] is True


def test_renomeacao_conta_o_nome_antigo():
    # o script passa filename e previous_filename; os dois chegam a decidir()
    assert decide(["lane-A", "revisor-ok"], ["docs/novo.md", "api/main.py"])[0] is False


# --- selos *-ok expiram com commit novo (Seguranca, ciclo 2, item 3) -------------------------

def test_sem_selos_tira_so_os_ok():
    assert P.sem_selos(["lane-B", "V2-04", "ciclo-1", "revisor-ok", "tester-ok", "seguranca-ok",
                        "fiscal-ok", "validador-ok"]) == {"lane-B", "V2-04", "ciclo-1"}
    assert P.sem_selos(None) == set()


def test_rotulos_a_remover_lista_so_os_ok_presentes():
    assert P.rotulos_a_remover(["lane-A", "revisor-ok", "V2-01", "validador-ok"]) == ["revisor-ok", "validador-ok"]
    assert P.rotulos_a_remover(["lane-A", "V2-01", "aprovado-marcelo"]) == []
    assert P.rotulos_a_remover(None) == []


def test_apos_commit_novo_os_selos_antigos_nao_liberam():
    rotulos = ["lane-A", "revisor-ok"]
    assert decide(rotulos)[0] is True
    assert decide(P.sem_selos(rotulos))[0] is False   # evento synchronize: selo antigo nao vale
    assert decide(P.sem_selos(["lane-C", "revisor-ok", "seguranca-ok", "validador-ok"]))[0] is False


def test_rotulos_ok_sao_os_cinco_esperados():
    assert set(P.ROTULOS_OK) == {"revisor-ok", "tester-ok", "seguranca-ok", "fiscal-ok", "validador-ok"}


# --- caracteres de controle em nomes de arquivo (Seguranca, ciclo 2, item 5) -----------------

def test_limpar_troca_controle_e_usa_repr():
    assert P.limpar("a\nb") == "'a?b'"
    assert P.limpar("x\r::error::y") == "'x?::error::y'"
    assert P.limpar("t\u2028u") == "'t?u'"        # separador de linha Unicode
    assert P.limpar("z\x1b[31m") == "'z?[31m'"    # escape de terminal
    assert "\n" not in P.limpar("a\nb") and "\r" not in P.limpar("a\rb")


def test_limpar_corta_nome_gigante():
    assert len(P.limpar("a" * 5000)) < 200


def test_nome_com_quebra_de_linha_nao_vaza_comando_nem_titulo_falso_no_motivo():
    nome = ".github/x\n::error::falso\n### portao-faixa: OK"
    ok, motivo = decide(["lane-A", "revisor-ok"], [nome])
    assert not ok
    assert "\n" not in motivo and "\r" not in motivo
    linha = f"portao-faixa: FALHA - {motivo}"
    assert len(linha.splitlines()) == 1 and linha.startswith("portao-faixa:")


# --- ambiente, URL, main(), expirar() e seguranca estatica dos workflows ---------------------

def test_ambiente_recusa_incompleto_ou_invalido(monkeypatch):
    monkeypatch.delenv("GITHUB_TOKEN", raising=False)
    monkeypatch.delenv("GITHUB_REPOSITORY", raising=False)
    monkeypatch.delenv("PR_NUMBER", raising=False)
    assert P._ambiente() is None

    monkeypatch.setenv("GITHUB_TOKEN", "tok-ficticio")
    monkeypatch.setenv("GITHUB_REPOSITORY", "dono/repo-teste")
    monkeypatch.setenv("PR_NUMBER", "abc")
    assert P._ambiente() is None

    monkeypatch.setenv("GITHUB_REPOSITORY", "dono/repo/extra")
    monkeypatch.setenv("PR_NUMBER", "42")
    assert P._ambiente() is None

    monkeypatch.setenv("GITHUB_REPOSITORY", "dono/repo-teste")
    assert P._ambiente() == ("tok-ficticio", "https://api.github.com/repos/dono/repo-teste", "42")


def test_requisicao_recusa_url_fora_da_api_github():
    import pytest

    with pytest.raises(ValueError, match="GitHub"):
        P._requisicao("GET", "https://exemplo.invalid/repos/a/b", "tok")


def test_main_com_ignorar_ok_resumo_e_renomeacao(monkeypatch, tmp_path):
    resumo = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_TOKEN", "tok-ficticio")
    monkeypatch.setenv("GITHUB_REPOSITORY", "dono/repo-teste")
    monkeypatch.setenv("PR_NUMBER", "99")
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(resumo))
    monkeypatch.setenv("IGNORAR_OK", "1")
    monkeypatch.setattr(P, "_get", lambda url, tok: {"labels": [{"name": "lane-A"}, {"name": "revisor-ok"}]})
    monkeypatch.setattr(P, "_paginar", lambda url, tok: [{"filename": "docs/novo.md", "previous_filename": "api/main.py"}])

    assert P.main() == 1
    linhas = resumo.read_text(encoding="utf-8").splitlines()
    assert len(linhas) == 1 and "FALHA" in linhas[0] and "lane-C" in linhas[0] and "seguranca-ok" in linhas[0]

    monkeypatch.setenv("IGNORAR_OK", "0")
    monkeypatch.setattr(P, "_get", lambda url, tok: {
        "labels": [{"name": "lane-C"}, {"name": "revisor-ok"}, {"name": "seguranca-ok"}, {"name": "validador-ok"}]
    })
    assert P.main() == 0


def test_expirar_remove_so_selos_ok_e_ignora_404(monkeypatch):
    import urllib.error
    import pytest

    chamadas = []
    monkeypatch.setenv("GITHUB_TOKEN", "tok-ficticio")
    monkeypatch.setenv("GITHUB_REPOSITORY", "dono/repo-teste")
    monkeypatch.setenv("PR_NUMBER", "33")
    monkeypatch.setattr(P, "_get", lambda url, tok: {
        "labels": [{"name": "lane-C"}, {"name": "V2-01"}, {"name": "revisor-ok"}, {"name": "tester-ok"}]
    })

    def fake_req(metodo, url, tok):
        chamadas.append((metodo, url))
        if url.endswith("/tester-ok"):
            raise urllib.error.HTTPError(url, 404, "Not Found", {}, None)
        return []

    monkeypatch.setattr(P, "_requisicao", fake_req)
    assert P.expirar() == 0
    assert len(chamadas) == 2
    assert all(m == "DELETE" for m, _ in chamadas)
    assert any(u.endswith("/labels/revisor-ok") for _, u in chamadas)
    assert not any("lane-C" in u or "V2-01" in u for _, u in chamadas)

    def fake_500(metodo, url, tok):
        raise urllib.error.HTTPError(url, 500, "Server Error", {}, None)

    monkeypatch.setattr(P, "_requisicao", fake_500)
    with pytest.raises(urllib.error.HTTPError):
        P.expirar()


def test_workflows_do_portao_seguem_regras_de_seguranca():
    import re

    raiz = Path(__file__).resolve().parents[1]
    wf_portao = (raiz / ".github" / "workflows" / "portao-faixa.yml").read_text(encoding="utf-8")
    wf_expirar = (raiz / ".github" / "workflows" / "portao-faixa-expirar.yml").read_text(encoding="utf-8")

    for nome, texto in (("portao-faixa.yml", wf_portao), ("portao-faixa-expirar.yml", wf_expirar)):
        assert "pull_request_target:" in texto, nome
        assert "ref: ${{ github.event.repository.default_branch }}" in texto, nome
        assert "persist-credentials: false" in texto, nome
        usos = re.findall(r"uses:\s*([^\s#]+)", texto)
        assert usos, nome
        assert all(re.search(r"@[0-9a-f]{40}$", u) for u in usos), f"action sem SHA fixo em {nome}: {usos}"

    assert "pull-requests: read" in wf_portao and "pull-requests: write" not in wf_portao
    assert "pull-requests: write" in wf_expirar and "cancel-in-progress: false" in wf_expirar
    assert "--expirar" in wf_expirar
