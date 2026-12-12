import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys

import pytest
from repositorio import RepositorioMemoria

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
from config_instalacao import configurar


def _encontrar_bash():
    for candidato in (shutil.which("bash"), r"C:\Program Files\Git\bin\bash.exe"):
        if candidato and Path(candidato).is_file():
            return candidato
    pytest.skip("bash indisponível neste ambiente")


def _executar_preparar(tmp_path, projeto, env_extra):
    bash = _encontrar_bash()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    log = tmp_path / "gcloud.log"

    py_shim = bin_dir / "python3"
    py_exe = Path(sys.executable).as_posix()
    py_shim.write_text(f'#!/bin/sh\nexec "{py_exe}" "$@"\n', encoding="utf-8", newline="\n")
    py_shim.chmod(py_shim.stat().st_mode | stat.S_IXUSR)

    gcloud_stub = bin_dir / "gcloud"
    gcloud_stub.write_text(
        "#!/bin/sh\n"
        f'printf "%s\\n" "$*" >> "{log.as_posix()}"\n'
        'if [ "$1" = "projects" ] && [ "$2" = "describe" ]; then echo "123456789012"; fi\n'
        'if [ "$1" = "run" ] && [ "$2" = "services" ] && [ "$3" = "describe" ]; then exit 1; fi\n'
        "exit 0\n",
        encoding="utf-8",
        newline="\n",
    )
    gcloud_stub.chmod(gcloud_stub.stat().st_mode | stat.S_IXUSR)

    env = dict(os.environ)
    for chave in ("REGIAO", "SITE", "REPO_GITHUB", "REPO_GITHUB_ID", "REPO_OWNER_ID", "CRIAR_SA_ADMIN"):
        env.pop(chave, None)
    env["PATH"] = f"{bin_dir}{os.pathsep}{env.get('PATH', '')}"
    env.update(env_extra)

    res = subprocess.run(
        [bash, str(RAIZ / "scripts" / "preparar-google-cloud.sh"), projeto],
        env=env,
        capture_output=True,
        text=True,
    )
    return res, (log.read_text(encoding="utf-8") if log.exists() else "")


def test_fluxo_atual():
    modelo = json.loads((RAIZ / "firebase.json").read_text())
    assert configurar(modelo["hosting"][1]["site"], "southamerica-east1") == modelo


@pytest.mark.parametrize("site", [None, "site-ficticio"])
def test_projeto_independente(site):
    cfg = configurar("projeto-ficticio", "us-central1", site)
    principal, *alias = cfg["hosting"]
    assert principal["site"] == (site or "projeto-ficticio")
    assert principal["rewrites"][0]["run"]["region"] == "us-central1"
    assert "investimentodosguri" not in json.dumps(cfg)
    assert cfg["firestore"]["rules"] == "firestore.rules"
    if site:
        assert alias[0]["site"] == "projeto-ficticio"
        assert [r["destination"] for r in alias[0]["redirects"]] == [
            "https://site-ficticio.web.app/", "https://site-ficticio.web.app/:path"]
    else:
        assert not alias


@pytest.mark.parametrize("argumentos", [("../outro", "us-central1"), ("projeto-teste", "us/central1"),
                                        ("projeto-teste", "us-central1", "outro.com")])
def test_rejeita_destino_invalido(argumentos):
    with pytest.raises(ValueError):
        configurar(*argumentos)


def test_cli():
    r = subprocess.run([sys.executable, str(RAIZ / "scripts/config_instalacao.py"),
                        "--projeto", "projeto-teste", "--somente-site"], text=True, capture_output=True, check=True)
    assert r.stdout.strip() == "projeto-teste"


def test_snapshot_sintetico_em_base_isolada(tmp_path):
    origem, destino = RepositorioMemoria(), RepositorioMemoria()
    origem.salvar_usuario("uid-ficticio", {"nome": "Conta de ensaio"})
    arquivo = tmp_path / "backup.json"
    arquivo.write_text(json.dumps(origem.obter_usuario("uid-ficticio")))
    origem.salvar_usuario("uid-ficticio", {"nome": "Após o backup"})
    destino.salvar_usuario("uid-ficticio", json.loads(arquivo.read_text()))
    assert destino.obter_usuario("uid-ficticio") == {"nome": "Conta de ensaio"}
    assert origem.obter_usuario("uid-ficticio") == {"nome": "Após o backup"}


def test_preparar_wif_falha_fechado_em_projeto_proprio(tmp_path):
    res, log = _executar_preparar(tmp_path, "projeto-ficticio", {})
    assert res.returncode != 0
    assert log == ""
    assert "ERRO:" in res.stderr


@pytest.mark.parametrize(
    "env_extra",
    [
        {"REPO_GITHUB_ID": "12345"},
        {"REPO_OWNER_ID": "67890"},
        {"REPO_GITHUB_ID": "123' || true", "REPO_OWNER_ID": "67890"},
        {"REPO_GITHUB_ID": "12345", "REPO_OWNER_ID": "abc"},
        {"REPO_GITHUB": "dono/repo' || true"},
        {"REPO_GITHUB": "sem-barra"},
        {"REPO_GITHUB": "a/b/c"},
        {"REPO_GITHUB": "dono/repo com espaco"},
        {"REPO_GITHUB_ID": "12345", "REPO_OWNER_ID": "67890", "REPO_GITHUB": "invalido;id"},
    ],
)
def test_preparar_wif_rejeita_entradas_invalidas(tmp_path, env_extra):
    res, log = _executar_preparar(tmp_path, "projeto-ficticio", env_extra)
    assert res.returncode != 0
    assert log == ""
    assert "ERRO:" in res.stderr


def test_preparar_wif_aceita_ids_imutable_em_projeto_proprio(tmp_path):
    res, log = _executar_preparar(
        tmp_path,
        "projeto-ficticio",
        {"REPO_GITHUB_ID": "111222", "REPO_OWNER_ID": "333444", "REGIAO": "us-central1"},
    )
    assert res.returncode == 0, res.stderr
    assert (
        "--attribute-condition=assertion.repository_id=='111222' "
        "&& assertion.repository_owner_id=='333444' && assertion.ref=='refs/heads/main'"
    ) in log
    assert "marceloloiro100cm-netizen/Investimento-dos-Guri" not in log
    assert "marceloloiro100cm-netizen/Investimento-dos-Guri" not in res.stdout


def test_preparar_wif_aceita_repo_explicito_em_projeto_proprio(tmp_path):
    res, log = _executar_preparar(tmp_path, "projeto-ficticio", {"REPO_GITHUB": "dono-teste/repo-teste"})
    assert res.returncode == 0, res.stderr
    assert "--attribute-condition=assertion.repository=='dono-teste/repo-teste' && assertion.ref=='refs/heads/main'" in log
    assert "marceloloiro100cm-netizen/Investimento-dos-Guri" not in log


def test_preparar_wif_preserva_padrao_no_projeto_original(tmp_path):
    res, log = _executar_preparar(tmp_path, "investimento-dos-guri-a6cff", {})
    assert res.returncode == 0, res.stderr
    assert (
        "--attribute-condition=assertion.repository=='marceloloiro100cm-netizen/Investimento-dos-Guri' "
        "&& assertion.ref=='refs/heads/main'"
    ) in log


def test_workflow_publicar_gitignore_e_docs_alinhados():
    gitignore = (RAIZ / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "firebase.instalacao.json" in gitignore

    workflow = (RAIZ / ".github" / "workflows" / "publicar.yml").read_text(encoding="utf-8")
    topo, _, resto = workflow.partition("\njobs:\n")
    assert "REGIAO:" not in topo
    assert re.search(r"environment:\s*producao[\s\S]*?\n\s+env:\n\s+REGIAO:\s*\$\{\{\s*vars\.GCP_REGION", resto)

    m = re.search(
        r"- name: Publicar site e regras do Firestore\n([\s\S]*?)\n\s+- name: Conferir no ar",
        workflow,
    )
    assert m is not None
    bloco = m.group(1)
    assert "PROJETO: ${{ vars.GCP_PROJECT }}" in bloco
    run_part = bloco.split("run: |", 1)[1]
    assert '--project "$PROJETO"' in run_part
    assert "${{" not in run_part

    implantacao = (RAIZ / "docs" / "IMPLANTACAO.md").read_text(encoding="utf-8")
    for var in ("REPO_GITHUB", "REPO_GITHUB_ID", "REPO_OWNER_ID"):
        assert var in implantacao
