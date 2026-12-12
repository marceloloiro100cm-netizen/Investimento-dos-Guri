#!/usr/bin/env python3
"""Checagem sintetica somente leitura de liveness e readiness (V2-08).

Uso:
    python scripts/checar_saude.py --url https://seu-staging.web.app
    python scripts/checar_saude.py --url http://127.0.0.1:8080 --com-readiness

Apenas biblioteca padrao. Nunca grava nem altera dados.
Para checar /api/saude/pronto autenticado (conta ficticia de homologacao),
passe as credenciais pelas variaveis de ambiente GURI_CHEQUE_TOKEN e
GURI_CHEQUE_APP_CHECK (nunca na linha de comando nem no log).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


def validar_url(url: str) -> str:
    limpa = url.strip().rstrip("/")
    parsed = urllib.parse.urlparse(limpa)
    if parsed.scheme == "https" and parsed.netloc:
        return limpa
    if parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost"):
        return limpa
    raise ValueError("URL invalida: use https:// (ou http://127.0.0.1 / localhost para teste local)")


def _chamar(url: str, cabecalhos: dict[str, str] | None = None, timeout: float = 10.0) -> tuple[int, dict, dict]:
    req = urllib.request.Request(url, method="GET", headers={"User-Agent": "guri-checar-saude", **(cabecalhos or {})})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # noqa: S310 (URL validada em validar_url)
            status = resp.status
            headers = {k.lower(): v for k, v in resp.headers.items()}
            bruto = resp.read()
    except urllib.error.HTTPError as e:
        status = e.code
        headers = {k.lower(): v for k, v in (e.headers.items() if e.headers else [])}
        bruto = e.read()
    try:
        corpo = json.loads(bruto.decode("utf-8")) if bruto else {}
    except (ValueError, UnicodeDecodeError):
        corpo = {}
    return status, corpo, headers


def executar_checagem(
    url_base: str,
    *,
    verificar_csp: bool = False,
    token: str = "",
    app_check: str = "",
    timeout: float = 10.0,
) -> dict:
    base = validar_url(url_base)
    itens: list[dict] = []

    # 1. Liveness publica
    st, corpo, _ = _chamar(f"{base}/api/saude", timeout=timeout)
    itens.append({
        "cheque": "liveness_publica",
        "ok": st == 200 and corpo.get("ok") is True,
        "status": st,
    })

    # 2. /api/eu sem login deve recusar (401)
    st, _, _ = _chamar(f"{base}/api/eu", timeout=timeout)
    itens.append({
        "cheque": "login_obrigatorio",
        "ok": st == 401,
        "status": st,
    })

    # 3. /api/saude/pronto sem login deve recusar (401) - readiness nao e publica
    st, _, _ = _chamar(f"{base}/api/saude/pronto", timeout=timeout)
    itens.append({
        "cheque": "readiness_privada",
        "ok": st == 401,
        "status": st,
    })

    # 4. Readiness autenticada (opcional, com conta ficticia de homologacao)
    if token:
        cab = {"Authorization": f"Bearer {token}"}
        if app_check:
            cab["X-Firebase-AppCheck"] = app_check
        st, corpo, _ = _chamar(f"{base}/api/saude/pronto", cabecalhos=cab, timeout=timeout)
        deps = corpo.get("dependencias") if isinstance(corpo, dict) else {}
        ok_pronto = (
            st == 200
            and corpo.get("ok") is True
            and isinstance(deps, dict)
            and deps.get("banco") == "ok"
            and deps.get("kms") == "ok"
        )
        itens.append({
            "cheque": "readiness_autenticada",
            "ok": ok_pronto,
            "status": st,
            "dependencias": deps if isinstance(deps, dict) else {},
        })

    # 5. Cabecalho CSP na raiz (opcional)
    if verificar_csp:
        st, _, headers = _chamar(f"{base}/", timeout=timeout)
        itens.append({
            "cheque": "csp_raiz",
            "ok": st == 200 and "content-security-policy" in headers,
            "status": st,
        })

    return {
        "ok": all(i["ok"] for i in itens),
        "url": base,
        "itens": itens,
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Checagem sintetica de saude da API (V2-08)")
    p.add_argument("--url", required=True, help="Endereco base (https://... ou http://127.0.0.1:PORTA)")
    p.add_argument("--verificar-csp", action="store_true", help="Confere cabecalho CSP em /")
    p.add_argument("--com-readiness", action="store_true", help="Usa GURI_CHEQUE_TOKEN e GURI_CHEQUE_APP_CHECK")
    p.add_argument("--timeout", type=float, default=10.0)
    args = p.parse_args(argv)

    token = os.environ.get("GURI_CHEQUE_TOKEN", "").strip() if args.com_readiness else ""
    app_check = os.environ.get("GURI_CHEQUE_APP_CHECK", "").strip() if args.com_readiness else ""
    if args.com_readiness and not token:
        print("ERRO: defina GURI_CHEQUE_TOKEN no ambiente para usar --com-readiness", file=sys.stderr)
        return 2

    resultado = executar_checagem(
        args.url,
        verificar_csp=args.verificar_csp,
        token=token,
        app_check=app_check,
        timeout=args.timeout,
    )
    print(json.dumps(resultado, indent=2, ensure_ascii=False))
    return 0 if resultado["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
