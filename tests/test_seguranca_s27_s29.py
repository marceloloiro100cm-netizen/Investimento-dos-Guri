"""S27: a imagem instala versões exatas, com hash, que respeitam as faixas de requirements.txt.
S29: cada evento de auditoria também sai como linha JSON no registro do Cloud Run, que um coletor
copia para um bucket fora do alcance da conta da API."""
import json
import os
import re

try:
    from packaging.requirements import Requirement
except ImportError:  # pragma: no cover
    from pip._vendor.packaging.requirements import Requirement

from test_auditoria_qa import DONO, nova_carteira

import servicos

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _ler(rel):
    with open(os.path.join(RAIZ, rel), encoding="utf-8") as f:
        return f.read()


def _travadas():
    texto = _ler("api/requirements-lock.txt")
    return {m.group(1).lower().replace("_", "-"): m.group(2)
            for m in re.finditer(r"^([A-Za-z0-9_.\-]+)==(\S+) \\$", texto, re.M)}


def test_trava_tem_hash_em_todo_pacote():
    blocos = re.split(r"\n(?=[A-Za-z])", _ler("api/requirements-lock.txt").split("\n\n", 1)[1].strip())
    assert len(blocos) == len(_travadas()) > 20
    assert all("--hash=sha256:" in b for b in blocos)


def test_cada_dependencia_direta_esta_travada_dentro_da_faixa():
    travadas = _travadas()
    for linha in _ler("api/requirements.txt").splitlines():
        linha = linha.split("#")[0].strip()
        if not linha:
            continue
        req = Requirement(linha)
        nome = req.name.lower().replace("_", "-")
        assert nome in travadas, f"{req.name} falta em requirements-lock.txt: rode scripts/travar_dependencias.py"
        assert req.specifier.contains(travadas[nome], prereleases=True), \
            f"{req.name}=={travadas[nome]} fora de '{req.specifier}': rode scripts/travar_dependencias.py"


def test_imagem_usa_a_trava_e_a_base_pelo_digest():
    docker = _ler("api/Dockerfile")
    assert re.search(r"^FROM python:3\.13-slim@sha256:[0-9a-f]{64}$", docker, re.M)
    assert "--require-hashes -r requirements-lock.txt" in docker
    assert "requirements.txt" not in docker.replace("requirements-lock.txt", "")


def test_ci_testa_com_o_mesmo_python_e_as_mesmas_versoes_da_imagem():
    ci = _ler(".github/workflows/ci.yml")
    assert re.findall(r'python-version: "([\d.]+)"', ci) and set(re.findall(r'python-version: "([\d.]+)"', ci)) == {"3.13"}
    assert ci.count("--require-hashes -r api/requirements-lock.txt") >= 2


# ---- S29 --------------------------------------------------------------------------------------
def _linhas_de_auditoria(saida):
    return [json.loads(l) for l in saida.splitlines() if l.startswith("{") and "guri_auditoria" in l]


def test_evento_de_auditoria_sai_como_linha_json(ambiente, capsys):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "Esposa@Exemplo.com", "papel": "leitor"})
    eventos = [l["guri_auditoria"] for l in _linhas_de_auditoria(capsys.readouterr().out)]
    acoes = [e["acao"] for e in eventos]
    assert "carteira_criada" in acoes and "convite_enviado" in acoes
    convite = next(e for e in eventos if e["acao"] == "convite_enviado")
    assert convite["carteira"] == cid and convite["uid"] == "u1" and convite["em"] > 0
    assert "esposa@exemplo.com" not in json.dumps(eventos).lower()  # e-mail só como hash


def test_falha_ao_copiar_a_auditoria_nao_derruba_a_acao(ambiente, monkeypatch):
    cli, *_ = ambiente

    class SaidaQuebrada:
        def write(self, _):
            raise OSError("saída fechada")

        def flush(self):
            pass
    monkeypatch.setattr(servicos.sys, "stdout", SaidaQuebrada())
    assert nova_carteira(cli)
