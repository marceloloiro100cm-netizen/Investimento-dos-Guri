#!/usr/bin/env python3
"""Portao por faixa (ADR-0001): decide se um PR pode seguir para o merge.

Regras (falha fechada):
- A faixa vem do rotulo lane-A, lane-B ou lane-C. Sem rotulo de faixa: falha.
  Com mais de um rotulo de faixa, vale a mais rigorosa (C > B > A).
- Caminhos sensiveis no diff forcam a faixa C, mesmo que o rotulo diga A ou B. Diff grande demais
  para listar tambem forca C. Cada caminho sensivel liga a faixa C a um especialista:
    seguranca (.github/**, Firestore/Firebase, IAM/KMS, main.py, config.py, Docker, dependencias,
               scripts do Google Cloud ...)  -> exige seguranca-ok
    fiscal    (motor de calculos, DARF/IRPF)  -> exige fiscal-ok
  Um nao vale pelo outro; se o diff tem os dois tipos, exige os dois.
  lane-C sem caminho sensivel exige seguranca-ok ou fiscal-ok.
- Rotulos exigidos:
    A: revisor-ok
    B: revisor-ok + tester-ok
    C: revisor-ok + especialista(s) do caminho + validador-ok
- Os rotulos *-ok expiram a cada commit novo: o evento synchronize os ignora no check
  (IGNORAR_OK=1) e o modo --expirar (outro workflow) os remove do PR.

So biblioteca padrao. Le o GitHub por API; o modo --expirar so remove rotulos *-ok. Nao usa segredos
alem do token automatico do proprio workflow. Nao baixa nem executa codigo do PR.
"""
from __future__ import annotations

import json
import os
import re
import sys
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

FAIXAS = ("lane-A", "lane-B", "lane-C")  # da menos para a mais rigorosa
LIMITE_ARQUIVOS_API = 3000  # maximo que a API de arquivos do PR devolve
ROTULOS_OK = ("revisor-ok", "tester-ok", "seguranca-ok", "fiscal-ok", "validador-ok")

SEGURANCA = "seguranca"
FISCAL = "fiscal"

# (padrao sobre o caminho em minusculas, especialista que o caminho exige)
CAMINHOS_SENSIVEIS = tuple((re.compile(p), cat) for p, cat in (
    (r"^\.github/", SEGURANCA),                              # workflows, scripts de CI, dependabot
    (r"(^|/)(firestore|storage)[^/]*\.rules$", SEGURANCA),   # regras do Firestore/Storage
    (r"(^|/)firestore\.indexes\.json$", SEGURANCA),
    (r"(^|/)firebase\.json$", SEGURANCA),
    (r"(^|/)\.firebaserc$", SEGURANCA),                      # projeto alvo do deploy
    (r"(^|[/_.-])(iam|kms)([/_.-]|$)", SEGURANCA),           # IAM e KMS
    (r"(^|/)api/cripto\.py$", SEGURANCA),
    (r"^api/seguranca/", SEGURANCA),                         # autenticacao, politica, limites, origem
    (r"(^|/)api/main\.py$", SEGURANCA),                      # login, App Check, CSP, origem e limites
    (r"(^|/)api/config\.py$", SEGURANCA),                    # admins, origens, cotas
    (r"(^|/)dockerfile(\.[^/]*)?$", SEGURANCA),              # imagem da API
    (r"(^|/)\.dockerignore$", SEGURANCA),                    # o que entra (ou nao) na imagem
    (r"(^|/)requirements[^/]*\.txt$", SEGURANCA),            # dependencias (cadeia de suprimentos)
    (r"^scripts/travar_dependencias\.py$", SEGURANCA),
    (r"^scripts/[^/]*google-cloud[^/]*$", SEGURANCA),        # provisionamento e IAM no GCP
    (r"\.tf$", SEGURANCA), (r"(^|/)(terraform|infra)/", SEGURANCA),   # infraestrutura como codigo
    (r"^api/calculos/", FISCAL), (r"^api/calculadoras\.py$", FISCAL),  # motor fiscal e de calculos
    (r"fiscal|darf|irpf", FISCAL),
))


def _normalizar(caminho: str) -> str:
    c = str(caminho).replace("\\", "/").lower()
    while c.startswith(("./", "/")):
        c = c[2:] if c.startswith("./") else c[1:]
    return c


def categorias_do_caminho(caminho: str) -> set[str]:
    """Especialistas que o caminho exige (vazio = caminho comum)."""
    c = _normalizar(caminho)
    return {cat for padrao, cat in CAMINHOS_SENSIVEIS if padrao.search(c)}


def caminho_sensivel(caminho: str) -> bool:
    return bool(categorias_do_caminho(caminho))


def limpar(texto, limite: int = 120) -> str:
    """Nome de arquivo seguro para log e resumo: sem caracteres de controle, entre aspas (repr)."""
    s = "".join(
        "?" if (unicodedata.category(ch)[0] == "C" or ch in "\u2028\u2029") else ch
        for ch in str(texto)
    )
    if len(s) > limite:
        s = s[:limite] + "..."
    return repr(s)


def faixa_de(rotulos) -> str | None:
    achadas = [f for f in FAIXAS if f in rotulos]
    return achadas[-1] if achadas else None


def sem_selos(rotulos) -> set[str]:
    """Tira os rotulos *-ok (usado quando o evento e um commit novo: os selos antigos expiraram)."""
    return {r for r in (rotulos or []) if r not in ROTULOS_OK}


def rotulos_a_remover(rotulos) -> list[str]:
    return [r for r in ROTULOS_OK if r in set(rotulos or [])]


def faltando(faixa: str, rotulos, categorias=()) -> list[str]:
    """Rotulos que ainda faltam para a faixa (lista vazia = pode passar)."""
    rotulos = set(rotulos or [])
    categorias = set(categorias or [])
    falta: list[str] = []
    if "revisor-ok" not in rotulos:
        falta.append("revisor-ok")
    if faixa == "lane-B" and "tester-ok" not in rotulos:
        falta.append("tester-ok")
    if faixa == "lane-C":
        if SEGURANCA in categorias and "seguranca-ok" not in rotulos:
            falta.append("seguranca-ok (caminho de seguranca)")
        if FISCAL in categorias and "fiscal-ok" not in rotulos:
            falta.append("fiscal-ok (caminho fiscal)")
        if not categorias and not ({"seguranca-ok", "fiscal-ok"} & rotulos):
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
    categorias: set[str] = set()
    if arquivos_truncados:
        forcada = "diff grande demais para classificar"
        categorias = {SEGURANCA, FISCAL}  # nao da para saber: exige os dois especialistas
    else:
        sensiveis = sorted({a for a in (arquivos or []) if a and caminho_sensivel(a)})
        for a in sensiveis:
            categorias |= categorias_do_caminho(a)
        if sensiveis:
            forcada = "caminho sensivel: " + ", ".join(limpar(a) for a in sensiveis[:3]) + (
                " e outros" if len(sensiveis) > 3 else "")
    efetiva = "lane-C" if forcada else faixa
    nota = f" (rotulo {faixa}, forcada a C por {forcada})" if forcada and faixa != "lane-C" else ""
    if forcada and faixa == "lane-C":
        nota = f" ({forcada})"
    falta = faltando(efetiva, rotulos, categorias)
    if falta:
        return False, f"{efetiva}{nota} exige: " + "; ".join(falta)
    return True, f"{efetiva}{nota} com todos os rotulos exigidos"


# --- acesso ao GitHub -------------------------------------------------------------------------

def _requisicao(metodo: str, url: str, token: str):
    if not url.startswith("https://api.github.com/"):
        raise ValueError("URL fora da API do GitHub")
    req = urllib.request.Request(url, method=metodo, headers={
        "Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "portao-faixa"})
    with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (URL validada acima)
        corpo = resp.read()
        return json.loads(corpo) if corpo.strip() else None


def _get(url: str, token: str):
    return _requisicao("GET", url, token)


def _paginar(base: str, token: str, max_paginas: int = 30) -> list:
    saida: list = []
    for pagina in range(1, max_paginas + 1):
        lote = _get(f"{base}?per_page=100&page={pagina}", token)
        saida.extend(lote)
        if len(lote) < 100:
            break
    return saida


def _ambiente():
    token = os.environ.get("GITHUB_TOKEN", "")
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    numero = os.environ.get("PR_NUMBER", "")
    if not token or not re.fullmatch(r"[\w.-]+/[\w.-]+", repo) or not re.fullmatch(r"\d+", numero):
        return None
    return token, f"https://api.github.com/repos/{repo}", numero


def expirar() -> int:
    """Remove do PR os rotulos *-ok (commit novo: as revisoes antigas nao valem para o diff novo)."""
    amb = _ambiente()
    if amb is None:
        print("portao-faixa: FALHA - ambiente incompleto (token, repositorio ou numero do PR)")
        return 1
    token, api, numero = amb
    pr = _get(f"{api}/pulls/{numero}", token)
    presentes = rotulos_a_remover({r["name"] for r in pr.get("labels", [])})
    for nome in presentes:
        try:
            _requisicao("DELETE", f"{api}/issues/{numero}/labels/{urllib.parse.quote(nome, safe='')}", token)
        except urllib.error.HTTPError as erro:
            if erro.code != 404:  # 404 = alguem ja tirou o rotulo
                raise
    print("portao-faixa: rotulos *-ok removidos por commit novo: " + (", ".join(presentes) or "nenhum"))
    return 0


def main() -> int:
    amb = _ambiente()
    if amb is None:
        print("portao-faixa: FALHA - ambiente incompleto (token, repositorio ou numero do PR)")
        return 1
    token, api, numero = amb
    pr = _get(f"{api}/pulls/{numero}", token)
    rotulos = {r["name"] for r in pr.get("labels", [])}
    if os.environ.get("IGNORAR_OK") == "1":  # evento synchronize: selos antigos expiraram
        rotulos = sem_selos(rotulos)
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
    sys.exit(expirar() if "--expirar" in sys.argv[1:] else main())
