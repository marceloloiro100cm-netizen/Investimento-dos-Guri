"""Gera api/requirements-lock.txt: as versões exatas que a imagem instala, com os hashes (S27).

Uso: python scripts/travar_dependencias.py
Rodar depois de mudar api/requirements.txt (onde ficam as faixas aceitas, editadas à mão).

A resolução é feita para a plataforma da imagem (Linux x86-64, CPython 3.13), mesmo rodando
em outro sistema. Para cada versão escolhida entram os hashes de todos os arquivos publicados
no PyPI, para o pip aceitar qualquer variante de wheel daquela versão, e só ela.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import urllib.request

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENTRADA = os.path.join(RAIZ, "api", "requirements.txt")
SAIDA = os.path.join(RAIZ, "api", "requirements-lock.txt")
PLATAFORMAS = ["manylinux_2_28_x86_64", "manylinux_2_17_x86_64", "manylinux2014_x86_64"]


def resolver() -> list[tuple[str, str]]:
    with tempfile.TemporaryDirectory() as tmp:
        relatorio = os.path.join(tmp, "relatorio.json")
        cmd = [sys.executable, "-m", "pip", "install", "--dry-run", "--ignore-installed", "--quiet",
               "--report", relatorio, "--implementation", "cp", "--python-version", "3.13", "--abi", "cp313",
               "--only-binary=:all:", "--target", os.path.join(tmp, "alvo"), "-r", ENTRADA]
        for p in PLATAFORMAS:
            cmd += ["--platform", p]
        subprocess.run(cmd, check=True)
        with open(relatorio, encoding="utf-8") as f:
            dados = json.load(f)
    return sorted((i["metadata"]["name"], i["metadata"]["version"]) for i in dados["install"])


def hashes(nome: str, versao: str) -> list[str]:
    with urllib.request.urlopen(f"https://pypi.org/pypi/{nome}/{versao}/json", timeout=30) as r:
        dados = json.load(r)
    return sorted({u["digests"]["sha256"] for u in dados["urls"]})


def main() -> None:
    linhas = ["# GERADO por scripts/travar_dependencias.py a partir de requirements.txt. Não edite à mão.",
              "# A imagem instala exatamente isto, com --require-hashes (S27).", ""]
    for nome, versao in resolver():
        hs = hashes(nome, versao)
        if not hs:
            raise SystemExit(f"sem hashes no PyPI para {nome}=={versao}")
        linhas.append(f"{nome}=={versao} \\")
        linhas += [f"    --hash=sha256:{h}" + (" \\" if i < len(hs) - 1 else "") for i, h in enumerate(hs)]
    with open(SAIDA, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(linhas) + "\n")
    print(f"{SAIDA}: {sum(1 for l in linhas if '==' in l)} pacotes")


if __name__ == "__main__":
    main()
