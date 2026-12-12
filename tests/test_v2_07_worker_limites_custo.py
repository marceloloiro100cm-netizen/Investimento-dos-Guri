"""V2-07: prova de isolamento do worker (sem KMS/Firestore), rate limit distribuído,
backpressure e teto de custo global/cotações.

Todos os dados, e-mails, tickers e retratos IAM abaixo são fictícios.
"""
import json
import os
import subprocess
import sys

import pytest

import importadores.arquivos as arquivos
from config import ConfiguracaoInvalida, carregar
from conftest import ADMIN, ORIGEM, Cliente, VerificadorFalso, token
from cripto import Cofre, KmsLocal
from importadores import ArquivoRecusado, ler_arquivo
from importadores.worker import (
    VARIAVEIS_PROIBIDAS_WORKER,
    ambiente_worker_limpo,
    auditar_isolamento_worker,
    criar_app_worker,
)
from main import criar_app
from repositorio import RepositorioMemoria
from seguranca import ControladorBackpressure, LimiteExcedido, LimitadorDistribuido, Sobrecarga
from test_api import planilha_b3_negociacao

DONO = token("u1", ADMIN)
FAMILIAR = token("u2", "familiar@exemplo.com")
WORKER_SCRIPT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                             "api", "importadores", "worker.py")


# --- 1. Prova ativa de isolamento do worker (sem KMS, sem Firestore, sem rede, sem env) --------
def test_worker_isolado_nao_acessa_kms_firestore_rede_nem_credenciais(monkeypatch):
    # Injeta variáveis fictícias sensíveis no processo pai para provar que NÃO vazam ao worker
    for var in VARIAVEIS_PROIBIDAS_WORKER:
        monkeypatch.setenv(var, f"valor-ficticio-{var.lower()}")

    env_limpo = ambiente_worker_limpo()
    for var in VARIAVEIS_PROIBIDAS_WORKER:
        assert var not in env_limpo

    proc = subprocess.run(
        [sys.executable, "-I", WORKER_SCRIPT, "--autoverificar"],
        capture_output=True,
        timeout=20,
        env=env_limpo,
        check=True,
    )
    rel = json.loads(proc.stdout.decode("utf-8"))
    assert rel["worker_isolado"] is True
    assert rel["gce_metadata_desabilitado"] is True
    assert rel["env_vazadas"] == []
    assert rel["imports_bloqueados"] == {
        "google.cloud.kms": True,
        "google.cloud.firestore": True,
        "firebase_admin": True,
        "cripto": True,
        "repositorio": True,
    }
    assert rel["rede_metadata_bloqueada"] is True
    assert rel["subprocesso_bloqueado"] is True
    assert rel["escrita_bloqueada"] is True


def test_worker_isolado_le_csv_xlsx_e_pdf_60_paginas_validos():
    from fumaca_imagem import pdf_com_texto

    tipo_csv, lido_csv = ler_arquivo(b"data;ticker\n2026-01-02;PETR4\n", 100_000, isolado=True)
    assert tipo_csv == "csv" and lido_csv["linhas"][1] == ["2026-01-02", "PETR4"]

    tipo_xlsx, lido_xlsx = ler_arquivo(planilha_b3_negociacao(), 1_000_000, isolado=True)
    assert tipo_xlsx == "xlsx" and len(lido_xlsx["linhas"]) >= 2

    tipo_pdf, lido_pdf = ler_arquivo(pdf_com_texto(5), 2_000_000, isolado=True)
    assert tipo_pdf == "pdf" and len(lido_pdf["paginas"]) == 5 and "PETR4" in lido_pdf["paginas"][-1]


def test_app_worker_http_funciona_e_rejeita_payload_grande():
    cli_w = Cliente(criar_app_worker(max_upload_bytes=128))
    assert cli_w.chamar("GET", "/worker/saude")[0] == 200
    s, j, _, _ = cli_w.chamar("POST", "/worker/ler", corpo=b"a;b\n1;2\n")
    assert s == 200 and j["tipo"] == "csv" and j["dados"]["linhas"][1] == ["1", "2"]
    assert cli_w.chamar("POST", "/worker/ler", corpo=b"x" * 200)[0] == 413


def test_auditoria_iam_worker_aprova_minimo_e_pega_kms_firestore_e_ingress():
    p = "proj-ficticio"
    limpo = {
        "worker_sa": f"guri-worker@{p}.iam.gserviceaccount.com",
        "api_sa": f"guri-api@{p}.iam.gserviceaccount.com",
        "deployer_sa": f"guri-deployer@{p}.iam.gserviceaccount.com",
        "admin_sa": f"guri-admin@{p}.iam.gserviceaccount.com",
        "project_bindings": [],
        "kms_bindings": [
            {"role": "roles/cloudkms.cryptoKeyEncrypterDecrypter",
             "members": [f"serviceAccount:guri-api@{p}.iam.gserviceaccount.com"]},
        ],
        "sa_user_keys": {f"guri-worker@{p}.iam.gserviceaccount.com": []},
        "cloud_run_worker": {
            "service_account": f"guri-worker@{p}.iam.gserviceaccount.com",
            "ingress": "internal",
            "invoker_bindings": [{"role": "roles/run.invoker",
                                  "members": [f"serviceAccount:guri-api@{p}.iam.gserviceaccount.com"]}],
            "env_vars": {"TZ": "America/Sao_Paulo"},
        },
    }
    assert auditar_isolamento_worker(limpo) == []

    # Violações: worker com Firestore, KMS, ingress público, allUsers e env KMS
    sujo = json.loads(json.dumps(limpo))
    w_sa = sujo["worker_sa"]
    sujo["project_bindings"].append({"role": "roles/datastore.user", "members": [f"serviceAccount:{w_sa}"]})
    sujo["kms_bindings"].append({"role": "roles/cloudkms.cryptoKeyDecrypter", "members": [f"serviceAccount:{w_sa}"]})
    sujo["sa_user_keys"][w_sa] = ["chave-1"]
    sujo["cloud_run_worker"]["ingress"] = "all"
    sujo["cloud_run_worker"]["invoker_bindings"].append({"role": "roles/run.invoker", "members": ["allUsers"]})
    sujo["cloud_run_worker"]["env_vars"]["GURI_CHAVE_KMS"] = "projects/p/..."
    codigos = {a.codigo for a in auditar_isolamento_worker(sujo)}
    assert {
        "WORKER_PAPEL_PROIBIDO",
        "WORKER_COM_KMS",
        "WORKER_CHAVE_JSON",
        "WORKER_INGRESS_PUBLICO",
        "WORKER_INVOKER_PUBLICO",
        "WORKER_ENV_SENSIVEL",
    } <= codigos


# --- 2. Rate limit distribuído entre múltiplas instâncias --------------------------------------
def test_liveness_preserva_limite_local_sem_depender_do_banco(monkeypatch):
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM,
                    "GURI_LIMITE_REQ_MIN": "1", "GURI_RATE_LIMIT_DISTRIBUIDO": "1"})
    repo = RepositorioMemoria()
    cli = Cliente(criar_app(cfg, repo=repo, cofre=Cofre(KmsLocal()), verificador=VerificadorFalso()))

    def banco_indisponivel(*args):
        raise RuntimeError("indisponível")

    monkeypatch.setattr(repo, "consumir_janela", banco_indisponivel)
    assert [cli.chamar("GET", "/api/saude")[0] for _ in range(3)] == [200, 200, 429]
    assert cli.chamar("GET", "/api/eu", DONO, cabecalhos={"x-forwarded-for": "192.0.2.1"})[0] == 429


def test_manutencao_nao_grava_janelas_distribuidas():
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM,
                    "GURI_MANUTENCAO": "1", "GURI_RATE_LIMIT_DISTRIBUIDO": "1"})
    repo = RepositorioMemoria()
    cli = Cliente(criar_app(cfg, repo=repo, cofre=Cofre(KmsLocal()), verificador=VerificadorFalso()))
    assert cli.chamar("GET", "/api/estado")[1]["manutencao"] is True
    assert cli.chamar("GET", "/api/eu", DONO)[0] == 503
    assert repo.limites_taxa == {}


def test_rate_limit_distribuido_compartilha_limite_entre_duas_instancias():
    repo_compartilhado = RepositorioMemoria()
    kms_compartilhado = KmsLocal()
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM,
                    "GURI_LIMITE_REQ_MIN": "4", "GURI_RATE_LIMIT_DISTRIBUIDO": "1"})
    inst_a = Cliente(criar_app(cfg, repo=repo_compartilhado, cofre=Cofre(kms_compartilhado),
                               verificador=VerificadorFalso(), ler_isolado=False))
    inst_b = Cliente(criar_app(cfg, repo=repo_compartilhado, cofre=Cofre(kms_compartilhado),
                               verificador=VerificadorFalso(), ler_isolado=False))

    # 2 requisições na instância A + 2 na instância B = 4 no total (teto global = 4)
    assert [inst_a.chamar("GET", "/api/eu", DONO)[0] for _ in range(2)] == [200, 200]
    assert [inst_b.chamar("GET", "/api/eu", DONO)[0] for _ in range(2)] == [200, 200]
    # A 5ª requisição em QUALQUER instância precisa ser barrada com 429 + Retry-After
    s_a, _, h_a, _ = inst_a.chamar("GET", "/api/eu", DONO)
    s_b, _, h_b, _ = inst_b.chamar("GET", "/api/eu", DONO)
    assert s_a == 429 and h_a.get("retry-after") == "60"
    assert s_b == 429 and h_b.get("retry-after") == "60"


def test_rate_limit_distribuido_janela_deslizante_e_falha_fechada():
    repo = RepositorioMemoria()
    lim_a = LimitadorDistribuido(repo, por_minuto=4, janela_s=60, falha_fechada=True)
    lim_b = LimitadorDistribuido(repo, por_minuto=4, janela_s=60, falha_fechada=True)

    # 4 requisições no final do balde 10 (t = 650s)
    for _ in range(2):
        lim_a.consumir("usr_x", 1, agora=650.0)
        lim_b.consumir("usr_x", 1, agora=650.0)
    # No início do balde 11 (t = 666s, frac=0.1 -> peso 0.9 * 4 = 3.6): +1 estoura 4 (impede burst 2x)
    with pytest.raises(LimiteExcedido):
        lim_b.consumir("usr_x", 1, agora=666.0)
    # Depois de 30s no balde 11 (t = 690s, peso 0.5 * 4 = 2.0): cabem 2 novas requisições
    lim_b.consumir("usr_x", 2, agora=690.0)

    # Falha no repositório falha fechado
    class _RepoQuebrado:
        def consumir_janela(self, *a, **k):
            raise RuntimeError("indisponivel")

    lim_falha = LimitadorDistribuido(_RepoQuebrado(), por_minuto=10, falha_fechada=True)
    with pytest.raises(LimiteExcedido):
        lim_falha.consumir("usr_y", 1, agora=700.0)


# --- 3. Backpressure (concorrência global, rotas pesadas e fila de upload) ---------------------
def test_backpressure_rejeita_com_503_e_protege_rotas_leves_de_pesadas():
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM,
                    "GURI_LIMITE_REQ_MIN": "1000", "GURI_MAX_EM_VOO": "3", "GURI_MAX_PESADAS_EM_VOO": "1"})
    repo = RepositorioMemoria()
    app = criar_app(cfg, repo=repo, cofre=Cofre(KmsLocal()), verificador=VerificadorFalso(), ler_isolado=False)
    cli = Cliente(app)
    cid = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "BP"})[1]["id"]

    # Ocupa o único slot de rota pesada: rota pesada (/painel, custo=3) devolve 503 + Retry-After
    with app.state.backpressure.reservar(pesada=True):
        s_pesada, j_p, h_p, _ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
        assert s_pesada == 503 and j_p["codigo"] == "sobrecarga" and h_p.get("retry-after") == "5"
        # Rota leve (/api/eu, custo=1) continua passando enquanto há slot global livre
        assert cli.chamar("GET", "/api/eu", DONO)[0] == 200
        # Satura os 2 slots globais restantes -> até rota leve devolve 503
        with app.state.backpressure.reservar(pesada=False), app.state.backpressure.reservar(pesada=False):
            assert cli.chamar("GET", "/api/eu", DONO)[0] == 503
            assert cli.chamar("GET", "/api/saude")[0] == 200  # healthcheck público permanece respondendo

    assert app.state.backpressure.estado()["em_voo"] == 0
    assert app.state.backpressure.estado()["pesadas_em_voo"] == 0


def test_fila_leitura_upload_rejeita_excesso_sem_esperar(monkeypatch):
    monkeypatch.setattr(arquivos, "MAX_FILA_LEITURA", 1)
    monkeypatch.setattr(arquivos, "_EM_ESPERA", 1)
    with pytest.raises(ArquivoRecusado, match="fila de leitura"):
        ler_arquivo(b"a;b\n1;2\n", 10_000, isolado=True)
    assert arquivos._EM_ESPERA == 1  # contador não foi corrompido


# --- 4. Teto de custo global diário e teto de cotações externas --------------------------------
def test_teto_custo_global_e_teto_cotacoes_bloqueiam_e_auditam():
    chamadas_cot = {"n": 0}

    class _CotacoesFalsas:
        nome = "ficticia"

        def buscar(self, tickers):
            chamadas_cot["n"] += 1
            return {t: {"preco": 10.0} for t in tickers}

    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM,
                    "GURI_LIMITE_REQ_MIN": "1000", "GURI_COTA_DIARIA": "100",
                    "GURI_TETO_CUSTO_DIARIO": "8", "GURI_TETO_COTACOES_DIARIO": "1"})
    repo = RepositorioMemoria()
    app = criar_app(cfg, repo=repo, cofre=Cofre(KmsLocal()), verificador=VerificadorFalso(),
                    ler_isolado=False, cotacoes=_CotacoesFalsas())
    cli = Cliente(app)
    assert cli.chamar("POST", "/api/acessos", DONO, {"email": "familiar@exemplo.com"})[0] == 201
    cid = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "Teto"})[1]["id"]
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "familiar@exemplo.com", "papel": "leitor"})[0] == 201
    assert cli.chamar("GET", "/api/eu", FAMILIAR)[0] == 200

    # 1ª chamada /api/cotacoes (custo=2, cotacoes=1): passa
    assert cli.chamar("GET", "/api/cotacoes?tickers=PETR4", DONO)[0] == 200
    assert chamadas_cot["n"] == 1
    # 2ª chamada /api/cotacoes: barra no teto diário de cotações (1/dia) SEM chamar provedor externo!
    s_cot, j_cot, h_cot, _ = cli.chamar("GET", "/api/cotacoes?tickers=VALE3", FAMILIAR)
    assert s_cot == 429 and j_cot["codigo"] == "teto_custo" and h_cot.get("retry-after") == "3600"
    assert chamadas_cot["n"] == 1

    # Teto global: já gastou 4 pontos (2+2); mais um /painel (custo=3 -> total 7 <= 8) passa; próximo /painel (7+3 > 8) trava
    assert cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)[0] == 200
    s_g, j_g, h_g, _ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", FAMILIAR)
    assert s_g == 429 and j_g["codigo"] == "teto_custo" and h_g.get("retry-after") == "3600"

    # Rota barata (custo=1) continua funcionando mesmo com teto de operações caras atingido
    assert cli.chamar("GET", f"/api/carteiras/{cid}/registros/movimentacoes", DONO)[0] == 200

    eventos = [e for e in repo.auditoria if e["acao"] == "teto_custo_atingido"]
    assert {e["detalhe"]["escopo"] for e in eventos} == {"cotacoes", "global"}


def test_config_v207_falha_fechada_em_valores_invalidos():
    base = {"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM}
    with pytest.raises(ConfiguracaoInvalida):
        carregar({**base, "GURI_RATE_LIMIT_DISTRIBUIDO": "talvez"})
    with pytest.raises(ConfiguracaoInvalida):
        carregar({**base, "GURI_MAX_EM_VOO": "0"})
    with pytest.raises(ConfiguracaoInvalida):
        carregar({**base, "GURI_MAX_EM_VOO": "3", "GURI_MAX_PESADAS_EM_VOO": "5"})
    with pytest.raises(ConfiguracaoInvalida):
        carregar({**base, "GURI_TETO_CUSTO_DIARIO": "-10"})
    with pytest.raises(ConfiguracaoInvalida):
        carregar({**base, "GURI_TETO_COTACOES_DIARIO": "abc"})
    with pytest.raises(ValueError):
        ControladorBackpressure(max_em_voo=2, max_pesadas=3)
