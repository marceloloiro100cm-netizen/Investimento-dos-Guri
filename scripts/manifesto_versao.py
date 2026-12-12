#!/usr/bin/env python3
"""Gera, valida e compara o manifesto de versao do Investimento dos Guri (V2-02).

Uso (somente leitura do repositorio, sem acessar nuvem nem dados reais):
    python scripts/manifesto_versao.py --sha <commit> --ambiente staging --saida manifesto.json
    python scripts/manifesto_versao.py --validar manifesto.json

Apenas biblioteca padrao. O manifesto amarra num unico JSON:
- commit (sha) e versao do contrato HTTP;
- digest imutavel da imagem da API (sha256:...);
- hashes deterministicos do site (web/), regras/indices do Firestore, Storage e lockfile;
- lista de versoes N-1 testadas (compativel_com) e resumo de testes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ESQUEMA = "guri-manifesto/v1"
AMBIENTES_VALIDOS = ("local", "staging", "producao")
ESTADOS_VALIDOS = ("candidata", "staging-ok", "producao", "revertida")
IGNORAR_SITE = frozenset({"js/config.js", "js/config.example.js"})

RE_SHA = re.compile(r"^[0-9a-f]{7,40}$")
RE_SHA256 = re.compile(r"^sha256:[0-9a-f]{64}$")
RE_CONTRATO = re.compile(r"^v[1-9]\d*(\.\d+)?$")


def _sha256_bytes(dados: bytes) -> str:
    return "sha256:" + hashlib.sha256(dados).hexdigest()


def hash_arquivo(caminho: Path) -> str:
    if not caminho.is_file():
        raise FileNotFoundError(f"arquivo obrigatorio ausente: {caminho}")
    return _sha256_bytes(caminho.read_bytes())


def hash_diretorio_site(pasta_web: Path) -> str:
    """Hash deterministico de web/, ignorando config gerada em runtime (config.js) e config.example.js."""
    if not pasta_web.is_dir():
        raise FileNotFoundError(f"diretorio web ausente: {pasta_web}")
    h = hashlib.sha256()
    arquivos = sorted(
        (p.relative_to(pasta_web).as_posix(), p)
        for p in pasta_web.rglob("*")
        if p.is_file()
    )
    contados = 0
    for rel, caminho in arquivos:
        if rel in IGNORAR_SITE or rel.startswith(".") or "/." in rel:
            continue
        h.update(rel.encode("utf-8"))
        h.update(b"\0")
        h.update(caminho.read_bytes())
        h.update(b"\0")
        contados += 1
    if contados == 0:
        raise ValueError("nenhum arquivo de site encontrado para calcular hash")
    return "sha256:" + h.hexdigest()


def descobrir_sha(raiz: Path) -> str:
    r = subprocess.run(
        ["git", "-C", str(raiz), "rev-parse", "HEAD"],
        capture_output=True, text=True, check=True, timeout=10,
    )
    return r.stdout.strip().lower()


def gerar_manifesto(
    raiz: Path,
    *,
    sha: str,
    ambiente: str = "local",
    estado: str = "candidata",
    imagem_digest: str = "nao-publicada",
    versao_contrato: str = "v1",
    compativel_com: list[str] | tuple[str, ...] = ("v1",),
    testes: dict | None = None,
    proveniencia: str = "",
    gerado_em: str | None = None,
) -> dict:
    raiz = Path(raiz)
    manifesto = {
        "esquema": ESQUEMA,
        "gerado_em": gerado_em or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "ambiente": ambiente,
        "estado": estado,
        "sha": sha.strip().lower(),
        "versao_contrato": versao_contrato.strip(),
        "imagem_digest": imagem_digest.strip(),
        "artefatos": {
            "hash_site": hash_diretorio_site(raiz / "web"),
            "hash_regras": hash_arquivo(raiz / "firestore.rules"),
            "hash_indices": hash_arquivo(raiz / "firestore.indexes.json"),
            "hash_storage_regras": hash_arquivo(raiz / "storage.rules"),
            "hash_lock": hash_arquivo(raiz / "api" / "requirements-lock.txt"),
        },
        "compativel_com": list(dict.fromkeys(v.strip() for v in compativel_com if str(v).strip())),
        "testes": dict(testes or {}),
        "proveniencia": proveniencia.strip(),
    }
    erros = validar_manifesto(manifesto)
    if erros:
        raise ValueError("manifesto invalido: " + "; ".join(erros))
    return manifesto


def validar_manifesto(dados: dict) -> list[str]:
    """Falha fechada: devolve lista de erros (vazia = valido)."""
    if not isinstance(dados, dict):
        return ["manifesto deve ser um objeto JSON"]
    erros: list[str] = []
    if dados.get("esquema") != ESQUEMA:
        erros.append(f"esquema deve ser {ESQUEMA}")
    if dados.get("ambiente") not in AMBIENTES_VALIDOS:
        erros.append(f"ambiente invalido: {dados.get('ambiente')!r}")
    if dados.get("estado") not in ESTADOS_VALIDOS:
        erros.append(f"estado invalido: {dados.get('estado')!r}")
    sha = str(dados.get("sha", ""))
    if not RE_SHA.fullmatch(sha):
        erros.append("sha invalido (esperado 7-40 hex minusculos)")
    if not RE_CONTRATO.fullmatch(str(dados.get("versao_contrato", ""))):
        erros.append("versao_contrato invalida (ex.: v1)")

    digest = str(dados.get("imagem_digest", ""))
    exige_digest = dados.get("ambiente") in ("staging", "producao") or dados.get("estado") in ("staging-ok", "producao")
    if exige_digest:
        if not RE_SHA256.fullmatch(digest):
            erros.append("imagem_digest obrigatorio no formato sha256:<64 hex> para staging/producao")
    elif digest != "nao-publicada" and not RE_SHA256.fullmatch(digest):
        erros.append("imagem_digest deve ser 'nao-publicada' ou sha256:<64 hex>")

    art = dados.get("artefatos")
    if not isinstance(art, dict):
        erros.append("artefatos ausente ou invalido")
    else:
        for campo in ("hash_site", "hash_regras", "hash_indices", "hash_storage_regras", "hash_lock"):
            if not RE_SHA256.fullmatch(str(art.get(campo, ""))):
                erros.append(f"artefatos.{campo} invalido")

    comp = dados.get("compativel_com")
    if not isinstance(comp, list) or not comp or not all(RE_CONTRATO.fullmatch(str(x)) for x in comp):
        erros.append("compativel_com deve ser lista nao vazia de versoes (ex.: ['v1'])")
    if not isinstance(dados.get("gerado_em"), str) or not dados["gerado_em"]:
        erros.append("gerado_em obrigatorio")
    return erros


def comparar_manifestos(anterior: dict, atual: dict) -> dict:
    """Mostra quais pecas mudaram entre duas versoes (apoia promocao de staging e rollback V2-09)."""
    for nome, man in (("anterior", anterior), ("atual", atual)):
        erros = validar_manifesto(man)
        if erros:
            raise ValueError(f"manifesto {nome} invalido: " + "; ".join(erros))
    art_a, art_b = anterior["artefatos"], atual["artefatos"]
    mudancas = {
        "api": anterior["imagem_digest"] != atual["imagem_digest"] or art_a["hash_lock"] != art_b["hash_lock"],
        "site": art_a["hash_site"] != art_b["hash_site"],
        "regras": art_a["hash_regras"] != art_b["hash_regras"] or art_a["hash_storage_regras"] != art_b["hash_storage_regras"],
        "indices": art_a["hash_indices"] != art_b["hash_indices"],
    }
    compativel_n_menos_1 = anterior["versao_contrato"] in atual["compativel_com"]
    return {
        "de_sha": anterior["sha"],
        "para_sha": atual["sha"],
        "mudancas": mudancas,
        "pecas_alteradas": [k for k, v in mudancas.items() if v],
        "compativel_n_menos_1": compativel_n_menos_1,
        "exige_manutencao": not compativel_n_menos_1,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Gerador e validador de manifesto de versao (V2-02)")
    p.add_argument("--raiz", default=str(Path(__file__).resolve().parents[1]), help="Raiz do repositorio")
    p.add_argument("--sha", default="", help="SHA do commit (se omitido, le via git rev-parse HEAD)")
    p.add_argument("--ambiente", default="local", choices=AMBIENTES_VALIDOS)
    p.add_argument("--estado", default="candidata", choices=ESTADOS_VALIDOS)
    p.add_argument("--digest", default="nao-publicada", help="Digest da imagem (sha256:...)")
    p.add_argument("--versao-contrato", default="v1")
    p.add_argument("--compativel-com", default="v1", help="Lista separada por virgula (ex.: v1)")
    p.add_argument("--proveniencia", default="")
    p.add_argument("--saida", default="", help="Caminho para gravar o JSON (se omitido, imprime na tela)")
    p.add_argument("--validar", default="", help="Valida um arquivo manifesto JSON existente")
    args = p.parse_args(argv)

    if args.validar:
        dados = json.loads(Path(args.validar).read_text(encoding="utf-8"))
        erros = validar_manifesto(dados)
        if erros:
            print("MANIFESTO INVALIDO: " + "; ".join(erros), file=sys.stderr)
            return 1
        print(f"MANIFESTO OK: sha={dados['sha']} ambiente={dados['ambiente']} estado={dados['estado']}")
        return 0

    raiz = Path(args.raiz)
    sha = args.sha.strip() or descobrir_sha(raiz)
    comp = [x.strip() for x in args.compativel_com.split(",") if x.strip()]
    manifesto = gerar_manifesto(
        raiz,
        sha=sha,
        ambiente=args.ambiente,
        estado=args.estado,
        imagem_digest=args.digest,
        versao_contrato=args.versao_contrato,
        compativel_com=comp,
        proveniencia=args.proveniencia,
    )
    texto = json.dumps(manifesto, indent=2, ensure_ascii=False) + "\n"
    if args.saida:
        Path(args.saida).write_text(texto, encoding="utf-8")
    else:
        print(texto, end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
