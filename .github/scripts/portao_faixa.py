#!/usr/bin/env python3
"""Portao por faixa (ADR-0001): decide se um PR pode seguir para o merge.

Regras (falha fechada):
- A faixa vem do rotulo lane-A, lane-B ou lane-C. Sem rotulo de faixa: falha.
  Com mais de um rotulo de faixa, vale a mais rigorosa (C > B > A).
- Caminhos sensiveis no diff (.github/**, regras do Firestore, IAM/KMS, motor fiscal) forcam a faixa C,
  mesmo que o rotulo diga A ou B. Diff grande demais para listar tambem forca C.
- Rotulos exigidos:
    A: revisor-ok
    B: revisor-ok + tester-ok
    C: revisor-ok + (seguranca-ok ou fiscal-ok) + validador-ok

So biblioteca padrao. Le o GitHub por API somente leitura. Nao usa segredos alem do token
automatico do proprio workflow. Nao baixa nem executa codigo do PR.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request

FAIXAS = ("lane-A", "lane-B", "lane-C")  # da menos para a mais rigorosa
LIMITE_ARQUIVOS_API = 3000  # maximo que a API de arquivos do PR devolve

CAMINHOS_SENSIVEIS = tuple(re.compile(p) for p in (
    r"^\.github/",                              # workflows, scripts de CI, dependabot
    r"(^|/)(firestore|storage)[^/]*\.rules$",   # regras do Firestore/Storage
    r"(^|/)firebase\.json$",
    r"(^|[/_.-])(iam|kms)([/_.-]|$)",           # IAM e KMS
    r"(^|/)api/cripto\.py$",
    r"^api/seguranca/",                         # autenticacao, politica, limites, origem
    r"\.tf$", r"(^|/)(terraform|infra)/",       # infraestrutura como codigo
    r"^api/calculos/", r"^api/calculadoras\.py$",   # motor fiscal e de calculos
    r"fiscal|darf|irpf",
))


def _normalizar(caminho: str) -> str:
    c = str(caminho).replace("\\", "/").lower()
    while c.startswith(("./", "/")):
        c = c[2:] if c.startswith("./") else c[1:]
    return c


def caminho_sensivel(caminho: str) -> bool:
    c = _normalizar(caminho)
    return any(p.search(c) for p in CAMINHOS_SENSIVEIS)


def faixa_de(rotulos) -> str | None:
    achadas = [f for f in FAIXAS if f in rotulos]
    return achadas[-1] if achadas else None


def faltando(faixa: str, rotulos) -> list[str]:
    """Rotulos que ainda faltam para a faixa (lista vazia = pode passar)."""
    rotulos = set(rotulos or [])
    falta: list[str] = []
    if "revisor-ok" not in rotulos:
        falta.append("revisor-ok")
    if faixa == "lane-B" and "tester-ok" not in rotulos:
        falta.append("tester-ok")
    if faixa == "lane-C":
        if not ({"seguranca-ok", "fiscal-ok"} & rotulos):
            falta.append("seguranca-ok ou fiscal-ok")
        if "validador-ok" not in rotulos:
            falta.append("validador-ok")
    return falta


def decidir(rotulos, arquivos=(), arquivos_truncados: bool = False) -> tuple[bool, str]:
    rotulos = set(rotulos or [])
    faixa = faixa_de(rotulos)
    if faixa is None:
        return False, "sem rotulo de faixa (use lane-A, lane-B ou lane-C)"
    forcada = ""
    if arquivos_truncados:
        forcada = "diff grande demais para classificar"
    else:
        sensiveis = sorted({a for a in (arquivos or []) if a and caminho_sensivel(a)})
        if sensiveis:
            forcada = "caminho sensivel: " + ", ".join(sensiveis[:3]) + (" e outros" if len(sensiveis) > 3 else "")
    efetiva = "lane-C" if forcada else faixa
    nota = f" (rotulo {faixa}, forcada a C por {forcada})" if forcada and faixa != "lane-C" else ""
    falta = faltando(efetiva, rotulos)
    if falta:
        return False, f"{efetiva}{nota} exige: " + "; ".join(falta)
    return True, f"{efetiva}{nota} com todos os rotulos exigidos"


# --- acesso ao GitHub (somente leitura) -------------------------------------------------------

def _get(url: str, token: str):
    if not url.startswith("https://api.github.com/"):
        raise ValueError("URL fora da API do GitHub")
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "portao-faixa"})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (URL validada acima)
        return json.load(resp)


def _paginar(base: str, token: str, max_paginas: int = 30) -> list:
    saida: list = []
    for pagina in range(1, max_paginas + 1):
        lote = _get(f"{base}?per_page=100&page={pagina}", token)
        saida.extend(lote)
        if len(lote) < 100:
            break
    return saida


def main() -> int:
    token = os.environ.get("GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    numero = os.environ.get("PR_NUMBER", "")
    if not token or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not re.fullmatch(r"\d+", numero):
        print("portao-faixa: FALHA - ambiente incompleto (token, repositorio ou numero do PR)")
        return 1
    api = f"https://api.github.com/repos/{repo}"
    pr = _get(f"{api}/pulls/{numero}", token)
    rotulos = {r["name"] for r in pr.get("labels", [])}
    arquivos_api = _paginar(f"{api}/pulls/{numero}/files", token)
    arquivos = []
    for a in arquivos_api:
        arquivos.append(a.get("filename", ""))
        if a.get("previous_filename"):
            arquivos.append(a["previous_filename"])
    ok, motivo = decidir(rotulos, arquivos, arquivos_truncados=len(arquivos_api) >= LIMITE_ARQUIVOS_API)
    linha = f"portao-faixa: {'OK' if ok else 'FALHA'} - {motivo}"
    print(linha)
    resumo = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumo:
        with open(resumo, "a", encoding="utf-8") as f:
            f.write(f"### {linha}\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
