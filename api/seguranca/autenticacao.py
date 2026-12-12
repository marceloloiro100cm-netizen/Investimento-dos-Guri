"""Autenticação: token do Firebase Auth (login Google) + token do App Check.

Regras:
- Sem `Authorization: Bearer <token>` válido, nada é respondido (401).
- O token é conferido com revogação (sair de todos os aparelhos derruba a sessão).
- Só login Google com e-mail verificado.
- Com App Check obrigatório, o cabeçalho X-Firebase-AppCheck precisa ser válido
  para o app web deste projeto (barra scripts e robôs fora do site); com `app_id`, um token
  emitido para outro app do mesmo projeto também é recusado.
"""
from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol


class NaoAutenticado(Exception):
    """401: sem login válido."""


class Proibido(Exception):
    """403: logado, mas sem permissão."""


class MfaObrigatorio(Proibido):
    """403: ação administrativa exige segundo fator (V2-05)."""


@dataclass(frozen=True)
class Identidade:
    uid: str
    email: str
    nome: str
    auth_time: int
    segundo_fator: str | None = None

    def login_recente(self, segundos: int, agora: float | None = None) -> bool:
        return (agora or time.time()) - self.auth_time <= segundos

    def mfa_valido(self, fatores_aceitos: frozenset[str] = frozenset({"totp"})) -> bool:
        return bool(self.segundo_fator and self.segundo_fator in fatores_aceitos)


class Verificador(Protocol):
    def verificar_id(self, token: str) -> dict: ...
    def verificar_app_check(self, token: str) -> dict: ...


class VerificadorFirebase:
    def __init__(self, projeto: str):
        import firebase_admin
        from firebase_admin import app_check, auth

        if not firebase_admin._apps:
            firebase_admin.initialize_app(options={"projectId": projeto})
        self._auth, self._app_check = auth, app_check

    def verificar_id(self, token: str) -> dict:
        try:
            return self._auth.verify_id_token(token, check_revoked=True, clock_skew_seconds=5)
        except Exception as e:  # token expirado, revogado, de outro projeto, malformado
            raise NaoAutenticado("sessão inválida ou expirada") from e

    def verificar_app_check(self, token: str) -> dict:
        try:
            return self._app_check.verify_token(token)
        except Exception as e:
            raise NaoAutenticado("aplicativo não verificado") from e


def _bearer(cabecalhos) -> str:
    valor = cabecalhos.get("authorization", "")
    if not valor.lower().startswith("bearer "):
        raise NaoAutenticado("faça login")
    token = valor[7:].strip()
    if not token or len(token) > 4096:
        raise NaoAutenticado("faça login")
    return token


def autenticar(cabecalhos, verificador: Verificador, app_check_obrigatorio: bool, app_id: str = "") -> Identidade:
    token = _bearer(cabecalhos)
    if app_check_obrigatorio:
        ac = cabecalhos.get("x-firebase-appcheck", "")
        if not ac or len(ac) > 4096:
            raise NaoAutenticado("aplicativo não verificado")
        dados = verificador.verificar_app_check(ac) or {}
        if app_id and (dados.get("app_id") or dados.get("sub")) != app_id:
            raise NaoAutenticado("aplicativo não verificado")
    claims = verificador.verificar_id(token)
    firebase = claims.get("firebase")
    firebase = firebase if isinstance(firebase, dict) else {}
    provedor = firebase.get("sign_in_provider")
    fator_bruto = firebase.get("sign_in_second_factor")
    segundo_fator = fator_bruto.strip().lower() if isinstance(fator_bruto, str) and fator_bruto.strip() else None
    email = str(claims.get("email") or "").strip().lower()
    if provedor != "google.com":
        raise NaoAutenticado("use o login Google")
    if not email or claims.get("email_verified") is not True:
        raise NaoAutenticado("e-mail não verificado")
    return Identidade(uid=str(claims["uid"] if "uid" in claims else claims["sub"]), email=email,
                      nome=str(claims.get("name") or email.split("@")[0])[:80],
                      auth_time=int(claims.get("auth_time") or 0),
                      segundo_fator=segundo_fator)
