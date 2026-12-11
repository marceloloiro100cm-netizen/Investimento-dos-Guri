"""Fase 3 do plano V2: App Check do app certo (S21) e convite com prazo de validade (S11)."""
import time

import pytest

from config import ConfiguracaoInvalida, carregar
from conftest import ADMIN, VerificadorFalso, token
from seguranca import NaoAutenticado
from seguranca.autenticacao import autenticar

DONO = token("u1", ADMIN)
AMIGO = token("u5", "amigo@exemplo.com")
DIA = 86_400
APP_WEB = "1:123:web:abc"


def nova_carteira(cli, tok=DONO, nome="Família"):
    s, j, _, _ = cli.chamar("POST", "/api/carteiras", tok, {"nome": nome})
    assert s == 201, j
    return j["id"]


def envelhecer_convite(cli, repo, cid, email, dias):
    """Recua a data do convite e do acesso liberado por ele, como se tivesse sido enviado há `dias` dias."""
    recuo = dias * DIA

    def recuar(c):
        return {"convites": {k: {**v, "em": v["em"] - recuo} for k, v in (c.get("convites") or {}).items()}}
    repo.alterar_carteira(cid, recuar)
    sv = cli.app.state.servicos  # acesso com e-mail cifrado, como a API grava
    acesso = sv.obter_acesso(email)
    sv.salvar_acesso(email, {**acesso, "em": acesso["em"] - recuo})


# --- S11: convite vale 14 dias ----------------------------------------------------------------
def test_convite_vencido_nao_da_acesso(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "amigo@exemplo.com", "papel": "leitor"})[0] == 201
    envelhecer_convite(cli, repo, cid, "amigo@exemplo.com", 15)
    s, j, _, _ = cli.chamar("GET", "/api/eu", AMIGO)
    assert s == 403 and "convite" in j["erro"]


def test_convite_dentro_do_prazo_entra(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "amigo@exemplo.com", "papel": "leitor"})
    envelhecer_convite(cli, repo, cid, "amigo@exemplo.com", 13)
    s, j, _, _ = cli.chamar("GET", "/api/eu", AMIGO)
    assert s == 200 and j["carteiras"][0]["id"] == cid


def test_reenviar_o_convite_renova_o_prazo(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    convite = {"email": "amigo@exemplo.com", "papel": "leitor"}
    cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, convite)
    envelhecer_convite(cli, repo, cid, "amigo@exemplo.com", 20)
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, convite)[0] == 201
    s, j, _, _ = cli.chamar("GET", "/api/eu", AMIGO)
    assert s == 200 and j["carteiras"][0]["id"] == cid


def test_quem_ja_entrou_continua_entrando_depois_do_prazo(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "amigo@exemplo.com", "papel": "leitor"})
    assert cli.chamar("GET", "/api/eu", AMIGO)[0] == 200
    # dado antigo, de antes do prazo existir: sem a marca de aceite
    sv = cli.app.state.servicos
    acesso = sv.obter_acesso("amigo@exemplo.com")
    acesso.pop("aceito_em", None)
    sv.salvar_acesso("amigo@exemplo.com", {**acesso, "em": time.time() - 60 * DIA})
    assert cli.chamar("GET", "/api/eu", AMIGO)[0] == 200
    assert sv.obter_acesso("amigo@exemplo.com").get("aceito_em")  # corrigido na primeira entrada


def test_convite_vencido_nao_e_aceito_mesmo_com_acesso_ao_app(ambiente):
    """Quem já usa o app (acesso liberado pelo administrador) não entra numa carteira com convite vencido."""
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    repo.salvar_acesso("amigo@exemplo.com", {"liberado_por": ADMIN, "origem": "admin", "em": time.time()})
    cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "amigo@exemplo.com", "papel": "leitor"})
    repo.alterar_carteira(cid, lambda c: {"convites": {k: {**v, "em": v["em"] - 15 * DIA} for k, v in c["convites"].items()}})
    s, j, _, _ = cli.chamar("GET", "/api/eu", AMIGO)
    assert s == 200 and j["carteiras"] == []


def test_lista_de_convites_mostra_o_vencimento(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "amigo@exemplo.com", "papel": "leitor"})
    envelhecer_convite(cli, repo, cid, "amigo@exemplo.com", 15)
    s, j, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/membros", DONO)
    assert s == 200
    convite = j["convites"][0]
    assert convite["vencido"] is True and convite["vence_em"] < time.time()


# --- S21: o App Check precisa ser do app web deste projeto -------------------------------------
class VerificadorDeApp(VerificadorFalso):
    def __init__(self, app_id):
        self.app_id = app_id

    def verificar_app_check(self, tok):
        super().verificar_app_check(tok)
        return {"app_id": self.app_id, "sub": self.app_id}


def cabecalhos():
    return {"authorization": f"Bearer {DONO}", "x-firebase-appcheck": "app-ok"}


def test_app_check_de_outro_app_e_recusado():
    with pytest.raises(NaoAutenticado):
        autenticar(cabecalhos(), VerificadorDeApp("1:123:android:zzz"), True, APP_WEB)


def test_app_check_do_app_certo_passa():
    assert autenticar(cabecalhos(), VerificadorDeApp(APP_WEB), True, APP_WEB).email == ADMIN


def test_producao_exige_o_id_do_app():
    base = {"GURI_MODO": "producao", "GOOGLE_CLOUD_PROJECT": "p", "GURI_ADMINS": "a@b.com",
            "GURI_CHAVE_KMS": "projects/p/locations/l/keyRings/k/cryptoKeys/c", "GURI_ORIGENS": "https://a.web.app"}
    with pytest.raises(ConfiguracaoInvalida):
        carregar(base)
    assert carregar({**base, "GURI_APP_ID": APP_WEB}).app_id == APP_WEB
