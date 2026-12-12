#!/usr/bin/env python3
"""Gerador de plano de rollback coordenado (front, API e regras) — V2-09.

SOMENTE PROPOSTA / DRY-RUN: este script NUNCA executa comandos no Google Cloud,
Firebase nem Git. Ele apenas valida os identificadores e produz o roteiro ordenado
de comandos para aprovacao de Marcelo e execucao pelo Executor.

Apenas biblioteca padrao.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

RE_PROJETO = re.compile(r"^[a-z][a-z0-9-]{4,29}$")
RE_REGIAO = re.compile(r"^[a-z]+-[a-z]+\d+$")
RE_SERVICO = re.compile(r"^[a-z][a-z0-9-]{1,48}$")
RE_SITE = re.compile(r"^[a-z0-9][a-z0-9-]{1,62}$")
RE_REVISAO = re.compile(r"^[a-z][a-z0-9-]{2,62}$")
RE_VERSAO_HOSTING = re.compile(r"^[A-Za-z0-9_-]{4,64}$")
RE_SHA = re.compile(r"^[0-9a-f]{7,40}$")
RE_DIGEST = re.compile(r"^sha256:[0-9a-f]{64}$")
RE_URL_HTTPS = re.compile(r"^https://[a-zA-Z0-9.-]+(?::\d+)?$")


def _exigir(padrao: re.Pattern, valor: str, nome: str) -> str:
    v = str(valor or "").strip()
    if not padrao.fullmatch(v):
        raise ValueError(f"{nome} invalido: {v!r}")
    return v


def montar_plano(
    *,
    projeto: str,
    regiao: str,
    servico: str,
    site: str,
    url_site: str,
    sha_alvo: str,
    imagem_digest_alvo: str = "",
    revisao_api_alvo: str = "",
    versao_site_alvo: str = "",
    compativel_n_menos_1: bool = True,
    usar_manutencao: bool = False,
    mensagem_manutencao: str = "Voltando para a versão estável anterior. Seus dados estão seguros; tente de novo em alguns minutos.",
) -> dict:
    projeto = _exigir(RE_PROJETO, projeto, "projeto")
    regiao = _exigir(RE_REGIAO, regiao, "regiao")
    servico = _exigir(RE_SERVICO, servico, "servico")
    site = _exigir(RE_SITE, site, "site")
    url_site = _exigir(RE_URL_HTTPS, url_site.rstrip("/"), "url_site")
    sha_alvo = _exigir(RE_SHA, sha_alvo.lower(), "sha_alvo")

    if not imagem_digest_alvo and not revisao_api_alvo:
        raise ValueError("informe imagem_digest_alvo (sha256:...) ou revisao_api_alvo")
    if imagem_digest_alvo:
        imagem_digest_alvo = _exigir(RE_DIGEST, imagem_digest_alvo.lower(), "imagem_digest_alvo")
    if revisao_api_alvo:
        revisao_api_alvo = _exigir(RE_REVISAO, revisao_api_alvo, "revisao_api_alvo")
    if versao_site_alvo:
        versao_site_alvo = _exigir(RE_VERSAO_HOSTING, versao_site_alvo, "versao_site_alvo")

    exige_manutencao = bool(usar_manutencao or not compativel_n_menos_1)
    msg_limpa = re.sub(r"[\r\n|\"`$\\;]", " ", mensagem_manutencao).strip()[:200]

    passos: list[dict] = []

    if exige_manutencao:
        passos.append({
            "ordem": len(passos) + 1,
            "peca": "manutencao",
            "acao": "Ativar modo manutenção antes de mexer em regras/API/site (bloqueia gravações com 503)",
            "comando": (
                f"gcloud run services update {servico} --project {projeto} --region {regiao} "
                f"--update-env-vars '^|^GURI_MANUTENCAO=1|GURI_MANUTENCAO_MSG={msg_limpa}' --quiet"
            ),
            "esperado": f"curl -fsS {url_site}/api/estado devolve manutencao=true; /api/saude segue ok=true",
        })

    # Regras e indices voltam a partir do SHA alvo do repositorio
    passos.append({
        "ordem": len(passos) + 1,
        "peca": "regras_firestore",
        "acao": f"Restaurar firestore.rules e firestore.indexes.json do commit {sha_alvo}",
        "comando": (
            f"git checkout {sha_alvo} -- firestore.rules firestore.indexes.json && "
            f"npx --yes firebase-tools@14 deploy --only firestore:rules,firestore:indexes "
            f"--project {projeto} --non-interactive --force"
        ),
        "esperado": "Regras e índices do commit alvo publicados sem erro",
    })

    # API volta por revisao existente (caminho rapido) ou por digest imutavel
    if revisao_api_alvo:
        cmd_api = (
            f"gcloud run services update-traffic {servico} --project {projeto} "
            f"--region {regiao} --to-revisions {revisao_api_alvo}=100 --quiet"
        )
        desc_api = f"Direcionar 100% do tráfego do Cloud Run para a revisão {revisao_api_alvo}"
    else:
        imagem = f"{regiao}-docker.pkg.dev/{projeto}/guri/api@{imagem_digest_alvo}"
        cmd_api = (
            f"gcloud run deploy {servico} --project {projeto} --region {regiao} "
            f"--image {imagem} --quiet"
        )
        desc_api = f"Publicar na API o digest imutável {imagem_digest_alvo}"
    passos.append({
        "ordem": len(passos) + 1,
        "peca": "api_cloud_run",
        "acao": desc_api,
        "comando": cmd_api,
        "esperado": f"Revisão/digest alvo ativo e curl -fsS {url_site}/api/saude retorna ok=true",
    })

    # Site volta pelo historico do Hosting (se versao informada) ou via checkout do SHA
    if versao_site_alvo:
        cmd_site = f"npx --yes firebase-tools@14 hosting:clone {site}:@{versao_site_alvo} {site}:live"
        desc_site = f"Clonar versão estável @{versao_site_alvo} do Firebase Hosting para o canal live"
    else:
        cmd_site = (
            f"git checkout {sha_alvo} -- web/ firebase.json && "
            f"npx --yes firebase-tools@14 deploy --only hosting --project {projeto} --non-interactive --force"
        )
        desc_site = f"Republicar site do commit {sha_alvo} no Firebase Hosting"
    passos.append({
        "ordem": len(passos) + 1,
        "peca": "site_hosting",
        "acao": desc_site,
        "comando": cmd_site,
        "esperado": f"Site {url_site} serve a versão {sha_alvo} com cabeçalho Content-Security-Policy",
    })

    passos.append({
        "ordem": len(passos) + 1,
        "peca": "verificacao",
        "acao": "Conferir saúde, login obrigatório (401) e CSP antes de liberar o acesso",
        "comando": (
            f"curl -fsS {url_site}/api/saude && "
            f"curl -sSI {url_site}/ | grep -qi content-security-policy"
        ),
        "esperado": "/api/saude=200 ok=true, CSP presente; conta fictícia/admin confirma /api/saude/pronto=200",
    })

    if exige_manutencao:
        passos.append({
            "ordem": len(passos) + 1,
            "peca": "manutencao",
            "acao": "Desligar modo manutenção após validação",
            "comando": (
                f"gcloud run services update {servico} --project {projeto} --region {regiao} "
                f"--update-env-vars '^|^GURI_MANUTENCAO=0' --quiet"
            ),
            "esperado": f"curl -fsS {url_site}/api/estado devolve manutencao=false e /api/eu sem login devolve 401",
        })

    passos.append({
        "ordem": len(passos) + 1,
        "peca": "pos_rollback",
        "acao": "Alinhar a branch main por PR de git revert (evita que o próximo deploy sobrescreva a volta)",
        "comando": "git checkout main && git pull && git checkout -b reverter-incidente && git revert <sha-ruim>",
        "esperado": "PR aberto seguindo o fluxo normal; se tráfego ficou preso em revisão, devolver para --to-latest depois do merge",
    })

    return {
        "modo": "SOMENTE_PROPOSTA_DRY_RUN",
        "aprovacao_obrigatoria": "Marcelo (execução pelo Executor)",
        "projeto": projeto,
        "regiao": regiao,
        "servico": servico,
        "site": site,
        "sha_alvo": sha_alvo,
        "compativel_n_menos_1": compativel_n_menos_1,
        "exige_manutencao": exige_manutencao,
        "pecas_coordenadas": ["regras_firestore", "api_cloud_run", "site_hosting"],
        "passos": passos,
    }


def plano_a_partir_de_manifesto(
    manifesto: dict,
    *,
    projeto: str,
    regiao: str,
    servico: str,
    site: str,
    url_site: str,
    revisao_api_alvo: str = "",
    versao_site_alvo: str = "",
    versao_contrato_atual: str = "v1",
    usar_manutencao: bool = False,
) -> dict:
    if not isinstance(manifesto, dict) or not manifesto.get("sha"):
        raise ValueError("manifesto alvo invalido: campo sha ausente")
    comp = manifesto.get("compativel_com") or []
    compativel = versao_contrato_atual in comp if isinstance(comp, list) else False
    digest = str(manifesto.get("imagem_digest") or "")
    if digest == "nao-publicada":
        digest = ""
    return montar_plano(
        projeto=projeto,
        regiao=regiao,
        servico=servico,
        site=site,
        url_site=url_site,
        sha_alvo=str(manifesto["sha"]),
        imagem_digest_alvo=digest,
        revisao_api_alvo=revisao_api_alvo,
        versao_site_alvo=versao_site_alvo,
        compativel_n_menos_1=compativel,
        usar_manutencao=usar_manutencao,
    )


def formatar_markdown(plano: dict) -> str:
    linhas = [
        f"# Plano de Rollback Coordenado — alvo `{plano['sha_alvo']}`",
        "",
        f"- **Modo:** `{plano['modo']}` (nada executado automaticamente)",
        f"- **Aprovação:** {plano['aprovacao_obrigatoria']}",
        f"- **Alvo:** projeto `{plano['projeto']}`, serviço `{plano['servico']}` ({plano['regiao']}), site `{plano['site']}`",
        f"- **Compatível N/N-1:** {'sim' if plano['compativel_n_menos_1'] else 'NÃO (modo manutenção obrigatório)'}",
        f"- **Modo manutenção incluído:** {'sim' if plano['exige_manutencao'] else 'não'}",
        "",
        "## Passos ordenados",
    ]
    for p in plano["passos"]:
        linhas.extend([
            f"### {p['ordem']}. [{p['peca']}] {p['acao']}",
            "```bash",
            p["comando"],
            "```",
            f"- **Resultado esperado:** {p['esperado']}",
            "",
        ])
    return "\n".join(linhas)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Gera plano de rollback coordenado (dry-run, V2-09)")
    p.add_argument("--projeto", required=True)
    p.add_argument("--regiao", default="southamerica-east1")
    p.add_argument("--servico", default="guri-api")
    p.add_argument("--site", required=True)
    p.add_argument("--url-site", required=True)
    p.add_argument("--manifesto-alvo", default="", help="Caminho de manifesto JSON (V2-02)")
    p.add_argument("--sha-alvo", default="")
    p.add_argument("--digest-alvo", default="")
    p.add_argument("--revisao-api", default="")
    p.add_argument("--versao-site", default="")
    p.add_argument("--contrato-atual", default="v1")
    p.add_argument("--forcar-manutencao", action="store_true")
    p.add_argument("--formato", choices=("json", "md"), default="json")
    args = p.parse_args(argv)

    if args.manifesto_alvo:
        man = json.loads(Path(args.manifesto_alvo).read_text(encoding="utf-8"))
        plano = plano_a_partir_de_manifesto(
            man,
            projeto=args.projeto,
            regiao=args.regiao,
            servico=args.servico,
            site=args.site,
            url_site=args.url_site,
            revisao_api_alvo=args.revisao_api,
            versao_site_alvo=args.versao_site,
            versao_contrato_atual=args.contrato_atual,
            usar_manutencao=args.forcar_manutencao,
        )
    else:
        plano = montar_plano(
            projeto=args.projeto,
            regiao=args.regiao,
            servico=args.servico,
            site=args.site,
            url_site=args.url_site,
            sha_alvo=args.sha_alvo,
            imagem_digest_alvo=args.digest_alvo,
            revisao_api_alvo=args.revisao_api,
            versao_site_alvo=args.versao_site,
            usar_manutencao=args.forcar_manutencao,
        )

    if args.formato == "md":
        print(formatar_markdown(plano))
    else:
        print(json.dumps(plano, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
