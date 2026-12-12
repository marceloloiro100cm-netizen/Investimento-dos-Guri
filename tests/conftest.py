"""Infra de testes: API com repositório em memória, KMS local e verificador falso de tokens."""
import asyncio
import json
import os
import sys
import time

import pytest

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "api"))
sys.path.insert(0, os.path.join(RAIZ, "tests"))

from config import carregar  # noqa: E402
from cripto import Cofre, KmsLocal  # noqa: E402
from main import criar_app  # noqa: E402
from repositorio import RepositorioMemoria  # noqa: E402
from seguranca import NaoAutenticado  # noqa: E402

ADMIN = "marcelo@exemplo.com"
ORIGEM = "https://guri.exemplo.app"


class VerificadorFalso:
    """Token no formato uid|email|auth_time|provedor|verificado[|segundo_fator]."""

    def verificar_id(self, token):
        partes = token.split("|")
        if len(partes) not in (5, 6):
            raise NaoAutenticado("sessão inválida")
        uid, email, auth, prov, verif = partes[:5]
        firebase = {"sign_in_provider": prov}
        if len(partes) == 6 and partes[5]:
            firebase["sign_in_second_factor"] = partes[5]
        return {"uid": uid, "email": email, "auth_time": int(auth), "email_verified": verif == "1",
                "firebase": firebase, "name": email.split("@")[0]}

    def verificar_app_check(self, token):
        if token != "app-ok":
            raise NaoAutenticado("aplicativo não verificado")
        return {}


def token(uid, email, idade_s=10, prov="google.com", verificado=True, mfa=None):
    base = f"{uid}|{email}|{int(time.time() - idade_s)}|{prov}|{'1' if verificado else '0'}"
    return f"{base}|{mfa}" if mfa is not None else base


class Cliente:
    def __init__(self, app):
        self.app = app

    def chamar(self, metodo, caminho, tok=None, corpo=None, cabecalhos=None, app_check="app-ok", origem=ORIGEM):
        h = {}
        if tok:
            h["authorization"] = f"Bearer {tok}"
        if app_check:
            h["x-firebase-appcheck"] = app_check
        if origem and metodo not in ("GET", "HEAD"):
            h["origin"] = origem
        dados = b""
        if isinstance(corpo, (dict, list)):
            dados = json.dumps(corpo).encode()
            h["content-type"] = "application/json"
        elif isinstance(corpo, bytes):
            dados = corpo
            h["content-type"] = "application/octet-stream"
        h.update(cabecalhos or {})
        h["content-length"] = str(len(dados))
        caminho, _, qs = caminho.partition("?")
        escopo = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": metodo,
                  "scheme": "https", "path": caminho, "raw_path": caminho.encode(), "query_string": qs.encode(),
                  "headers": [(k.lower().encode(), v.encode()) for k, v in h.items()],
                  "client": ("203.0.113.7", 1234), "server": ("testserver", 443), "root_path": ""}
        enviado = {"status": None, "headers": [], "body": b""}
        mensagens = [{"type": "http.request", "body": dados, "more_body": False}]

        async def receber():
            return mensagens.pop(0) if mensagens else {"type": "http.disconnect"}

        async def enviar(msg):
            if msg["type"] == "http.response.start":
                enviado["status"] = msg["status"]
                enviado["headers"] = msg["headers"]
            elif msg["type"] == "http.response.body":
                enviado["body"] += msg.get("body", b"")

        asyncio.run(self.app(escopo, receber, enviar))
        ct = dict((k.decode(), v.decode()) for k, v in enviado["headers"])
        corpo_r = enviado["body"]
        try:
            j = json.loads(corpo_r) if "json" in ct.get("content-type", "") else None
        except ValueError:
            j = None
        return enviado["status"], j, ct, corpo_r


@pytest.fixture
def ambiente():
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM, "GURI_LIMITE_REQ_MIN": "1000"})
    repo = RepositorioMemoria()
    cofre = Cofre(KmsLocal())
    app = criar_app(cfg, repo=repo, cofre=cofre, verificador=VerificadorFalso(), ler_isolado=False)
    return Cliente(app), repo, cofre, cfg
