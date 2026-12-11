#!/usr/bin/env python3
"""Portao por faixa (ADR-0001): decide se um PR pode seguir para o merge.

Regras:
- A faixa vem do rotulo lane-A, lane-B ou lane-C. Sem rotulo de faixa: falha.
  Com mais de um rotulo de faixa, vale a mais rigorosa (C > B > A).
- Faixa A: exige o rotulo `revisor-ok`.
- Faixas B e C: exigem aprovacao do usuario `marceloloiro100cm-netizen` no commit mais recente
  do PR, OU o rotulo `aprovado-marcelo` aplicado por ele (o ultimo evento de rotulagem precisa ser dele).

So biblioteca padrao. Le o GitHub por API somente leitura. Nao usa segredos alem do token
automatico do proprio workflow.
"""
from __future__ import annotations

import json
import os
import re
import sys
import urllib.request

APROVADOR = "marceloloiro100cm-netizen"
FAIXAS = ("lane-A", "lane-B", "lane-C")  # da menos para a mais rigorosa
ROTULO_REVISOR = "revisor-ok"
ROTULO_MARCELO = "aprovado-marcelo"


def faixa_de(rotulos) -> str | None:
    achadas = [f for f in FAIXAS if f in rotulos]
    return achadas[-1] if achadas else None


def aprovou_por_revisao(revisoes, head_sha: str | None, aprovador: str = APROVADOR) -> bool:
    """Ultima revisao decisiva do aprovador (aprovou, pediu mudancas ou foi descartada) tem de ser
    APPROVED e estar no commit mais recente. Comentarios nao anulam uma aprovacao."""
    if not head_sha:
        return False
    ultimo: dict[str, tuple[str, str | None]] = {}
    for r in revisoes or []:
        estado = str(r.get("state") or "").upper()
        if estado not in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            continue
        login = str((r.get("user") or {}).get("login") or "").lower()
        ultimo[login] = (estado, r.get("commit_id"))
    achado = ultimo.get(aprovador.lower())
    return bool(achado) and achado[0] == "APPROVED" and achado[1] == head_sha


def rotulo_aplicado_por(eventos, rotulo: str, rotulos_atuais, aprovador: str = APROVADOR) -> bool:
    """O rotulo esta no PR agora e a ultima vez que foi aplicado foi pelo aprovador."""
    if rotulo not in rotulos_atuais:
        return False
    aplicacoes = [e for e in eventos or []
                  if e.get("event") == "labeled" and (e.get("label") or {}).get("name") == rotulo]
    if not aplicacoes:
        return False
    ator = str((aplicacoes[-1].get("actor") or {}).get("login") or "").lower()
    return ator == aprovador.lower()


def decidir(rotulos, revisoes, eventos, head_sha: str | None, aprovador: str = APROVADOR) -> tuple[bool, str]:
    rotulos = set(rotulos or [])
    faixa = faixa_de(rotulos)
    if faixa is None:
        return False, "sem rotulo de faixa (use lane-A, lane-B ou lane-C)"
    if faixa == "lane-A":
        if ROTULO_REVISOR in rotulos:
            return True, f"faixa A com o rotulo {ROTULO_REVISOR}"
        return False, f"faixa A exige o rotulo {ROTULO_REVISOR}"
    if aprovou_por_revisao(revisoes, head_sha, aprovador):
        return True, f"{faixa} com aprovacao de {aprovador} no commit atual"
    if rotulo_aplicado_por(eventos, ROTULO_MARCELO, rotulos, aprovador):
        return True, f"{faixa} com o rotulo {ROTULO_MARCELO} aplicado por {aprovador}"
    return False, (f"{faixa} exige aprovacao de {aprovador} no commit atual ou o rotulo "
                   f"{ROTULO_MARCELO} aplicado por essa pessoa")


# --- acesso ao GitHub (somente leitura) -------------------------------------------------------

def _get(url: str, token: str):
    if not url.startswith("https://api.github.com/"):
        raise ValueError("URL fora da API do GitHub")
    req = urllib.request.Request(url, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "portao-faixa"})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (URL validada acima)
        return json.load(resp)


def _paginar(base: str, token: str, max_paginas: int = 20) -> list:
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
    head = (pr.get("head") or {}).get("sha")
    revisoes = eventos = []
    if faixa_de(rotulos) in ("lane-B", "lane-C"):
        revisoes = _paginar(f"{api}/pulls/{numero}/reviews", token)
        eventos = _paginar(f"{api}/issues/{numero}/events", token)
    ok, motivo = decidir(rotulos, revisoes, eventos, head)
    linha = f"portao-faixa: {'OK' if ok else 'FALHA'} - {motivo}"
    print(linha)
    resumo = os.environ.get("GITHUB_STEP_SUMMARY")
    if resumo:
        with open(resumo, "a", encoding="utf-8") as f:
            f.write(f"### {linha}\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
