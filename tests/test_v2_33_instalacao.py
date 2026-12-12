import json
from pathlib import Path
import subprocess
import sys

import pytest
from repositorio import RepositorioMemoria

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))
from config_instalacao import configurar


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
