"""V2-05: MFA administrativo na API e separação das identidades execução / publicação / admin.

Todos os dados, e-mails, projetos e retratos IAM abaixo são fictícios.
"""
import json
import os
import re

import pytest

from config import ConfiguracaoInvalida, carregar
from conftest import ADMIN, ORIGEM, Cliente, VerificadorFalso, token
from cripto import Cofre, KmsLocal
from main import criar_app
from repositorio import RepositorioMemoria
from seguranca import autenticar, auditar_separacao_identidades, validar_condicao_wif

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BASE_PROD = {
    "GURI_MODO": "producao",
    "GOOGLE_CLOUD_PROJECT": "proj-ficticio",
    "GURI_ADMINS": ADMIN,
    "GURI_CHAVE_KMS": "projects/proj-ficticio/locations/southamerica-east1/keyRings/guri/cryptoKeys/dados",
    "GURI_ORIGENS": ORIGEM,
    "GURI_APP_ID": "1:999:web:ficticio",
}


def _app_com_mfa(env_extra=None):
    env = {"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM, "GURI_LIMITE_REQ_MIN": "1000",
           "GURI_MFA_ADMIN": "1", **(env_extra or {})}
    cfg = carregar(env)
    repo = RepositorioMemoria()
    app = criar_app(cfg, repo=repo, cofre=Cofre(KmsLocal()), verificador=VerificadorFalso(), ler_isolado=False)
    return Cliente(app), repo, cfg


# --- Configuração de MFA falha fechada ---------------------------------------------------------
def test_config_mfa_admin_falha_fechada():
    assert carregar(BASE_PROD).mfa_admin_obrigatorio is False
    assert carregar({**BASE_PROD, "GURI_MFA_ADMIN": "1"}).mfa_admin_obrigatorio is True
    assert carregar({**BASE_PROD, "GURI_MFA_ADMIN": "1"}).fatores_mfa_admin == frozenset({"totp"})
    assert carregar({**BASE_PROD, "GURI_MFA_ADMIN_FATORES": "totp,phone"}).fatores_mfa_admin == frozenset({"totp", "phone"})

    for invalido in ("sim", "true", "2", "off"):
        with pytest.raises(ConfiguracaoInvalida):
            carregar({**BASE_PROD, "GURI_MFA_ADMIN": invalido})

    for fatores_ruins in ("", "sms", "totp,magic", "none"):
        with pytest.raises(ConfiguracaoInvalida):
            carregar({**BASE_PROD, "GURI_MFA_ADMIN_FATORES": fatores_ruins})


def test_autenticar_extrai_segundo_fator_somente_string():
    class _VerifBruto:
        def __init__(self, fator):
            self.fator = fator

        def verificar_id(self, _tok):
            return {"uid": "u1", "email": ADMIN, "email_verified": True, "auth_time": 1000,
                    "firebase": {"sign_in_provider": "google.com", "sign_in_second_factor": self.fator}}

        def verificar_app_check(self, _tok):
            return {}

    cab = {"authorization": "Bearer tok", "x-firebase-appcheck": "ac"}
    ident_totp = autenticar(cab, _VerifBruto("TOTP"), True)
    assert ident_totp.segundo_fator == "totp" and ident_totp.mfa_valido()

    for malformado in (None, "", "   ", ["totp"], {"tipo": "totp"}, True, 123):
        ident = autenticar(cab, _VerifBruto(malformado), True)
        assert ident.segundo_fator is None and not ident.mfa_valido()


# --- Enforcement nas rotas admin=True ----------------------------------------------------------
def test_mfa_admin_bloqueia_admin_sem_segundo_fator_e_audita():
    cli, repo, _ = _app_com_mfa()
    admin_sem_mfa = token("u1", ADMIN)

    for metodo, rota, corpo in (
        ("GET", "/api/acessos", None),
        ("POST", "/api/acessos", {"email": "convidado@exemplo.com"}),
        ("POST", "/api/acessos/revogar", {"email": "convidado@exemplo.com"}),
    ):
        s, j, _, _ = cli.chamar(metodo, rota, admin_sem_mfa, corpo)
        assert s == 403 and j["codigo"] == "mfa_admin", (metodo, rota, s, j)

    assert repo.acessos == {}  # nenhuma mutação aplicada
    recusas = [e for e in repo.auditoria if e["acao"] == "admin_mfa_recusado"]
    assert len(recusas) == 3
    assert {e["detalhe"]["rota"] for e in recusas} == {"/api/acessos", "/api/acessos/revogar"}
    assert all(e["detalhe"]["fator"] == "nenhum" for e in recusas)


def test_mfa_admin_recusa_fator_nao_permitido_e_aceita_totp():
    cli, repo, _ = _app_com_mfa()  # padrão aceita só totp
    admin_phone = token("u1", ADMIN, mfa="phone")
    admin_forjado = token("u1", ADMIN, mfa="sms")
    admin_totp = token("u1", ADMIN, mfa="totp")

    assert cli.chamar("GET", "/api/acessos", admin_phone)[0] == 403
    assert cli.chamar("GET", "/api/acessos", admin_forjado)[0] == 403

    assert cli.chamar("GET", "/api/acessos", admin_totp)[0] == 200
    assert cli.chamar("POST", "/api/acessos", admin_totp, {"email": "familia@exemplo.com"})[0] == 201
    assert cli.chamar("POST", "/api/acessos/revogar", admin_totp, {"email": "familia@exemplo.com"})[0] == 200

    # Com login antigo (> 10 min), mesmo com TOTP continua exigindo reautenticação em escrita
    admin_totp_antigo = token("u1", ADMIN, idade_s=3600, mfa="totp")
    s, j, _, _ = cli.chamar("POST", "/api/acessos", admin_totp_antigo, {"email": "outro@exemplo.com"})
    assert s == 401 and j["codigo"] == "reautenticar"
    assert cli.chamar("GET", "/api/acessos", admin_totp_antigo)[0] == 200  # leitura não pede reauth


def test_mfa_admin_nao_quebra_usuario_comum_nem_vaza_mfa_para_nao_admin():
    cli, repo, _ = _app_com_mfa({"GURI_MFA_ADMIN_FATORES": "totp,phone"})
    admin_phone = token("u1", ADMIN, mfa="phone")
    assert cli.chamar("POST", "/api/acessos", admin_phone, {"email": "comum@exemplo.com"})[0] == 201

    comum = token("u2", "comum@exemplo.com")  # sem MFA
    assert cli.chamar("GET", "/api/eu", comum)[0] == 200
    assert cli.chamar("POST", "/api/carteiras", comum, {"nome": "Minha"})[0] == 201

    # Usuário comum (com ou sem MFA) continua recebendo 403 "só administradores", sem código mfa_admin
    for tok in (comum, token("u2", "comum@exemplo.com", mfa="totp")):
        s, j, _, _ = cli.chamar("GET", "/api/acessos", tok)
        assert s == 403 and j.get("codigo") is None and "administradores" in j["erro"]


# --- Separação de identidades execução / publicação / admin ------------------------------------
def _retrato_limpo() -> dict:
    p = "proj-ficticio"
    exec_sa = f"guri-api@{p}.iam.gserviceaccount.com"
    pub_sa = f"guri-deployer@{p}.iam.gserviceaccount.com"
    admin_sa = f"guri-admin@{p}.iam.gserviceaccount.com"
    return {
        "identidades": {"execucao": exec_sa, "publicacao": pub_sa, "admin": admin_sa},
        "cloud_run_sa": exec_sa,
        "project_bindings": [
            {"role": "roles/datastore.user", "members": [f"serviceAccount:{exec_sa}"]},
            {"role": "roles/firebaseauth.viewer", "members": [f"serviceAccount:{exec_sa}"]},
            {"role": "roles/run.developer", "members": [f"serviceAccount:{pub_sa}"]},
            {"role": "roles/firebasehosting.admin", "members": [f"serviceAccount:{pub_sa}"]},
            {"role": "roles/firebaserules.admin", "members": [f"serviceAccount:{pub_sa}"]},
            {"role": "roles/datastore.indexAdmin", "members": [f"serviceAccount:{pub_sa}"]},
            {"role": "roles/serviceusage.serviceUsageConsumer", "members": [f"serviceAccount:{pub_sa}"]},
        ],
        "kms_bindings": [
            {"role": "roles/cloudkms.cryptoKeyEncrypterDecrypter", "members": [f"serviceAccount:{exec_sa}"]},
        ],
        "sa_bindings": {
            exec_sa: [{"role": "roles/iam.serviceAccountUser", "members": [f"serviceAccount:{pub_sa}"]}],
            pub_sa: [{"role": "roles/iam.workloadIdentityUser",
                      "members": ["principalSet://iam.googleapis.com/projects/12345/locations/global/"
                                  "workloadIdentityPools/github/attribute.repository_id/100001"]}],
            admin_sa: [],
        },
        "sa_user_keys": {exec_sa: [], pub_sa: [], admin_sa: []},
        "wif": {
            "condition": "assertion.repository_id=='100001' && assertion.repository_owner_id=='200002' "
                         "&& assertion.ref=='refs/heads/main'",
            "repo_id": "100001",
            "owner_id": "200002",
        },
    }


def test_auditoria_identidades_aprova_retrato_separado():
    assert auditar_separacao_identidades(_retrato_limpo()) == []


def test_auditoria_identidades_pega_violacoes_de_segregacao():
    # 1. Publicação com acesso a Firestore e KMS
    est = _retrato_limpo()
    pub = est["identidades"]["publicacao"]
    est["project_bindings"].append({"role": "roles/datastore.user", "members": [f"serviceAccount:{pub}"]})
    est["kms_bindings"].append({"role": "roles/cloudkms.cryptoKeyEncrypterDecrypter", "members": [f"serviceAccount:{pub}"]})
    codigos = {a.codigo for a in auditar_separacao_identidades(est)}
    assert {"PUBLICACAO_PAPEL_PROIBIDO", "PUBLICACAO_COM_KMS"} <= codigos

    # 2. Execução com papel amplo, chave JSON ou WIF
    est2 = _retrato_limpo()
    exe = est2["identidades"]["execucao"]
    est2["project_bindings"].append({"role": "roles/owner", "members": [f"serviceAccount:{exe}"]})
    est2["sa_user_keys"][exe] = ["chave-estatica-1"]
    est2["sa_bindings"][exe].append({"role": "roles/iam.workloadIdentityUser", "members": ["principalSet://x"]})
    codigos2 = {a.codigo for a in auditar_separacao_identidades(est2)}
    assert {"EXECUCAO_PAPEL_PROIBIDO", "CHAVE_JSON_ATIVA", "EXECUCAO_COM_WIF"} <= codigos2

    # 3. Admin no Cloud Run, no WIF ou impersonável pelo deployer
    est3 = _retrato_limpo()
    adm = est3["identidades"]["admin"]
    est3["cloud_run_sa"] = adm
    est3["sa_bindings"][adm] = [
        {"role": "roles/iam.workloadIdentityUser", "members": ["principalSet://y"]},
        {"role": "roles/iam.serviceAccountUser", "members": [f"serviceAccount:{pub}"]},
    ]
    codigos3 = {a.codigo for a in auditar_separacao_identidades(est3)}
    assert {"CLOUD_RUN_SA_ERRADA", "ADMIN_NO_CLOUD_RUN", "ADMIN_COM_WIF", "ADMIN_IMPERSONAVEL"} <= codigos3

    # 4. Mesma identidade para execução e publicação
    est4 = _retrato_limpo()
    est4["identidades"]["publicacao"] = est4["identidades"]["execucao"]
    assert "IDENTIDADES_MESMA_CONTA" in {a.codigo for a in auditar_separacao_identidades(est4)}


def test_validar_condicao_wif_exige_branch_e_ids_imutable():
    ok = "assertion.repository_id=='100001' && assertion.repository_owner_id=='200002' && assertion.ref=='refs/heads/main'"
    assert validar_condicao_wif(ok, repo_id="100001", owner_id="200002") == []

    mutavel = "assertion.repository=='dono/repo' && assertion.ref=='refs/heads/main'"
    assert "WIF_ID_MUTAVEL" in {a.codigo for a in validar_condicao_wif(mutavel)}

    sem_branch = "assertion.repository_id=='100001' && assertion.repository_owner_id=='200002'"
    assert "WIF_SEM_BRANCH" in {a.codigo for a in validar_condicao_wif(sem_branch)}

    assert "WIF_SEM_CONDICAO" in {a.codigo for a in validar_condicao_wif("")}


# --- Verificação estática dos scripts Google Cloud ---------------------------------------------
def test_script_auditoria_e_somente_leitura_e_verifica_separacao():
    auditoria = open(os.path.join(RAIZ, "scripts", "auditar-google-cloud.sh"), encoding="utf-8").read()
    sem_coment = "\n".join(l for l in auditoria.splitlines() if not l.lstrip().startswith("#"))
    comandos_mutacao = re.findall(
        r"gcloud\s+[^\n]*\b(create|delete|update|deploy|add-iam-policy-binding|remove-iam-policy-binding|set-iam-policy)\b",
        sem_coment,
    )
    assert comandos_mutacao == [], f"auditar-google-cloud.sh não pode alterar a nuvem: {comandos_mutacao}"
    for termo in ("guri-api", "guri-deployer", "guri-admin", "repository_id", "repository_owner_id", "serviceAccountName"):
        assert termo in sem_coment, f"falta checagem de {termo} em scripts/auditar-google-cloud.sh"


def test_script_preparacao_mantem_menor_privilegio_e_suporta_ids_imutable():
    prep = open(os.path.join(RAIZ, "scripts", "preparar-google-cloud.sh"), encoding="utf-8").read()
    assert "roles/owner" not in prep and "roles/editor" not in prep
    assert "assertion.repository_id" in prep and "assertion.repository_owner_id" in prep
    # DEPLOY_SA não pode receber acesso à chave KMS nem datastore.user
    for linha in prep.splitlines():
        if "DEPLOY_SA" in linha:
            assert "cloudkms" not in linha and "datastore.user" not in linha
    assert "CRIAR_SA_ADMIN" in prep
