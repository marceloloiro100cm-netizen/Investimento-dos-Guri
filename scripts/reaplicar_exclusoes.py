#!/usr/bin/env python3
"""V2-06: extrai e reaplica lápides anti-ressurreição após restauração do Firestore.

Por padrão roda em modo simulação (--dry-run): apenas lista as lápides coletadas sem
escrever em nenhum banco. Para aplicar em um banco restaurado (somente com autorização
explícita do operador), informe `--aplicar --projeto ID-DO-PROJETO`.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "api"))

from seguranca.exclusoes import extrair_lapides_auditoria, reaplicar_exclusoes  # noqa: E402


def carregar_lapides(caminho_logs: str | None = None, caminho_json: str | None = None) -> list[dict]:
    lapides: list[dict] = []
    if caminho_logs:
        with open(caminho_logs, encoding="utf-8") as f:
            lapides.extend(extrair_lapides_auditoria(f))
    if caminho_json:
        with open(caminho_json, encoding="utf-8") as f:
            bruto = json.load(f)
        if isinstance(bruto, list):
            lapides.extend(item for item in bruto if isinstance(item, dict))
    return lapides


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Reaplica lápides anti-ressurreição (V2-06)")
    p.add_argument("--logs-auditoria", help="Arquivo NDJSON exportado do bucket de auditoria (400 dias)")
    p.add_argument("--lapides-json", help="Arquivo JSON com lista de lápides exportadas de exclusoes")
    p.add_argument("--projeto", help="ID do projeto GCP (somente com --aplicar)")
    p.add_argument("--aplicar", action="store_true", help="Aplica a purga no Firestore informado (sem esta flag, só simula)")
    args = p.parse_args(argv)

    lapides = carregar_lapides(args.logs_auditoria, args.lapides_json)
    if not args.aplicar:
        print(json.dumps({"modo": "simulacao", "lapides_encontradas": len(lapides),
                          "ids": sorted({l["id"] for l in lapides if "id" in l})}, ensure_ascii=False))
        return 0
    if not args.projeto:
        raise SystemExit("Erro: informe --projeto junto com --aplicar")
    from repositorio import RepositorioFirestore  # noqa: E402
    repo = RepositorioFirestore(args.projeto)
    resumo = reaplicar_exclusoes(repo, cofre=None, lapides=lapides)
    print(json.dumps({"modo": "aplicado", **resumo}, ensure_ascii=False))
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
