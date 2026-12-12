"""V2-08: testes de liveness x readiness, script sintetico e docs operacionais.

Apenas dados sinteticos e servidor local efemero (127.0.0.1); sem nuvem real.
"""
from __future__ import annotations

import http.server
import json
import sys
import threading
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

import checar_saude as CS  # noqa: E402
from conftest import ADMIN, token  # noqa: E402

DONO = token("u-sre-1", ADMIN)
MEMBRO = token("u-sre-2", "convidado@exemplo.com")


# --- Liveness x Readiness na API --------------------------------------------------------------

def test_liveness_continua_200_mesmo_com_falha_de_banco_e_kms(ambiente, monkeypatch):
    cli, repo, cofre, _ = ambiente

    def quebrar():
        raise RuntimeError("erro interno secreto projeto-xyz")

    monkeypatch.setattr(repo, "verificar_saude", quebrar)
    monkeypatch.setattr(cofre, "verificar_saude", quebrar)

    s, j, h, _ = cli.chamar("GET", "/api/saude")
    assert s == 200 and j == {"ok": True}
    assert h["cache-control"] == "no-store"


def test_readiness_exige_login_de_administrador(ambiente):
    cli, *_ = ambiente
    # Sem login -> 401
    assert cli.chamar("GET", "/api/saude/pronto")[0] == 401
    # Usuario liberado que nao e admin -> 403
    assert cli.chamar("POST", "/api/acessos", DONO, {"email": "convidado@exemplo.com"})[0] == 201
    assert cli.chamar("GET", "/api/saude/pronto", MEMBRO)[0] == 403


def test_readiness_saudavel_retorna_200_com_dependencias(ambiente):
    cli, *_ = ambiente
    s, j, h, _ = cli.chamar("GET", "/api/saude/pronto", DONO)
    assert s == 200
    assert j == {"ok": True, "tipo": "readiness", "dependencias": {"banco": "ok", "kms": "ok"}}
    assert h["cache-control"] == "no-store" and h["x-content-type-options"] == "nosniff"


def test_readiness_falha_banco_retorna_503_sem_vazar_erro(ambiente, monkeypatch):
    cli, repo, *_ = ambiente

    def quebrar_banco():
        raise RuntimeError("segredo-firestore-interno-123")

    monkeypatch.setattr(repo, "verificar_saude", quebrar_banco)
    s, j, h, bruto = cli.chamar("GET", "/api/saude/pronto", DONO)
    assert s == 503
    assert j == {"ok": False, "tipo": "readiness", "dependencias": {"banco": "falha", "kms": "ok"}}
    assert b"segredo-firestore-interno-123" not in bruto
    assert h["cache-control"] == "no-store"


def test_readiness_falha_kms_retorna_503_sem_vazar_erro(ambiente, monkeypatch):
    cli, _, cofre, _ = ambiente

    def quebrar_kms():
        raise RuntimeError("chave-kms-projects-secreto")

    monkeypatch.setattr(cofre, "verificar_saude", quebrar_kms)
    s, j, _, bruto = cli.chamar("GET", "/api/saude/pronto", DONO)
    assert s == 503
    assert j == {"ok": False, "tipo": "readiness", "dependencias": {"banco": "ok", "kms": "falha"}}
    assert b"chave-kms-projects-secreto" not in bruto


def test_readiness_falha_ambas_dependencias_retorna_503(ambiente, monkeypatch):
    cli, repo, cofre, _ = ambiente
    monkeypatch.setattr(repo, "verificar_saude", lambda: False)
    monkeypatch.setattr(cofre, "verificar_saude", lambda: False)
    s, j, _, _ = cli.chamar("GET", "/api/saude/pronto", DONO)
    assert s == 503
    assert j == {"ok": False, "tipo": "readiness", "dependencias": {"banco": "falha", "kms": "falha"}}


# --- Script sintetico scripts/checar_saude.py -------------------------------------------------

def _subir_servidor_falso(handler_cls):
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}"


def test_checar_saude_valida_url_e_fluxo_completo():
    with pytest.raises(ValueError):
        CS.validar_url("http://exemplo.com")
    with pytest.raises(ValueError):
        CS.validar_url("file:///etc/passwd")
    assert CS.validar_url("https://staging.exemplo.app/") == "https://staging.exemplo.app"

    class HandlerOk(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path == "/api/saude":
                self._json(200, {"ok": True})
            elif self.path == "/api/eu":
                self._json(401, {"erro": "login"})
            elif self.path == "/api/saude/pronto":
                if self.headers.get("Authorization") == "Bearer tok-ficticio":
                    self._json(200, {"ok": True, "dependencias": {"banco": "ok", "kms": "ok"}})
                else:
                    self._json(401, {"erro": "login"})
            elif self.path == "/":
                self.send_response(200)
                self.send_header("Content-Security-Policy", "default-src 'self'")
                self.end_headers()
                self.wfile.write(b"ok")

        def _json(self, st, dados):
            raw = json.dumps(dados).encode("utf-8")
            self.send_response(st)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(raw)

    srv, url = _subir_servidor_falso(HandlerOk)
    try:
        res = CS.executar_checagem(url, verificar_csp=True, token="tok-ficticio", app_check="app-ok")
        assert res["ok"] is True
        assert all(i["ok"] for i in res["itens"])
    finally:
        srv.shutdown()
        srv.server_close()


def test_checar_saude_reprova_se_readiness_ficar_publica_ou_503():
    class HandlerFalho(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if self.path == "/api/saude":
                corpo = b'{"ok": true}'
                st = 200
            elif self.path == "/api/eu":
                corpo = b'{"erro": "login"}'
                st = 401
            else:
                # Readiness respondendo 503 mesmo autenticado (e sem exigir 401 sem token -> falha dupla)
                corpo = b'{"ok": false, "dependencias": {"banco": "falha", "kms": "ok"}}'
                st = 503
            self.send_response(st)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(corpo)

    srv, url = _subir_servidor_falso(HandlerFalho)
    try:
        res = CS.executar_checagem(url, token="tok-ficticio")
        assert res["ok"] is False
        por_nome = {i["cheque"]: i["ok"] for i in res["itens"]}
        assert por_nome["liveness_publica"] is True
        assert por_nome["readiness_privada"] is False
        assert por_nome["readiness_autenticada"] is False
    finally:
        srv.shutdown()
        srv.server_close()


# --- Documentacao operacional (7 secoes do runbook + SLO/RTO/RPO) -----------------------------

def test_docs_operacionais_tem_secoes_obrigatorias():
    runbook = (RAIZ / "docs" / "RUNBOOK_INCIDENTES.md").read_text(encoding="utf-8")
    for secao in ("Quando usar", "Quem decide e quem executa", "Pré-requisitos",
                  "Passos", "Verificação", "Reversão", "Registro"):
        assert secao in runbook, f"secao ausente no runbook: {secao}"

    slo = (RAIZ / "docs" / "SLO_RTO_RPO.md").read_text(encoding="utf-8")
    for termo in ("99,5 %", "RTO", "RPO", "/api/saude/pronto", "liveness", "readiness"):
        assert termo in slo, f"termo ausente em docs/SLO_RTO_RPO.md: {termo}"
