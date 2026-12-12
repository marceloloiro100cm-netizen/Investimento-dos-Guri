"""V2-09: testes de modo manutencao (API + front) e gerador de plano de rollback coordenado.

Apenas dados sinteticos, sem rede e sem tocar em nuvem real.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

import plano_rollback as PR  # noqa: E402
from config import carregar  # noqa: E402
from conftest import ADMIN, ORIGEM, Cliente, VerificadorFalso, token  # noqa: E402
from cripto import Cofre, KmsLocal  # noqa: E402
from main import criar_app  # noqa: E402
from repositorio import RepositorioMemoria  # noqa: E402

DONO = token("u-rb-1", ADMIN)
DIGEST_BOM = "sha256:" + "1" * 64


def _ambiente_com(env_extra: dict | None = None, repo=None, cofre=None):
    env = {"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM, "GURI_LIMITE_REQ_MIN": "1000"}
    if env_extra:
        env.update(env_extra)
    cfg = carregar(env)
    repo = repo or RepositorioMemoria()
    cofre = cofre or Cofre(KmsLocal())
    app = criar_app(cfg, repo=repo, cofre=cofre, verificador=VerificadorFalso(), ler_isolado=False)
    return Cliente(app), repo, cofre, cfg


# --- Modo manutencao na API -------------------------------------------------------------------

def test_estado_normal_sem_manutencao(ambiente):
    cli, *_ = ambiente
    s, j, h, _ = cli.chamar("GET", "/api/estado")
    assert s == 200 and j == {"manutencao": False}
    assert h["cache-control"] == "no-store" and h["x-content-type-options"] == "nosniff"


def test_modo_manutencao_bloqueia_rotas_sem_apagar_dados_e_mantem_liveness():
    repo = RepositorioMemoria()
    cofre = Cofre(KmsLocal())

    # 1. Cria carteira e movimento antes da manutencao
    cli_normal, _, _, _ = _ambiente_com(repo=repo, cofre=cofre)
    s, c, _, _ = cli_normal.chamar("POST", "/api/carteiras", DONO, {"nome": "Carteira Segura"})
    assert s == 201
    cid = c["id"]
    s, inc, _, _ = cli_normal.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, {
        "data": "2026-03-01", "tipo": "C", "ticker": "PETR4", "classe": "acao", "qtd": 10, "preco": 30.0,
    })
    assert s == 201
    rid = inc["id"]

    # 2. Liga modo manutencao com a mesma base
    cli_man, _, _, _ = _ambiente_com({
        "GURI_MANUTENCAO": "1",
        "GURI_MANUTENCAO_MSG": "Atualizando regras. Seus dados estão seguros.",
        "GURI_MANUTENCAO_ATE": "19h30 BRT",
    }, repo=repo, cofre=cofre)

    # Liveness continua 200 ok=True
    s, j, _, _ = cli_man.chamar("GET", "/api/saude")
    assert s == 200 and j == {"ok": True}

    # /api/estado informa manutencao ativa com previsao
    s, j, h, _ = cli_man.chamar("GET", "/api/estado")
    assert s == 200 and j["manutencao"] is True
    assert "dados estão seguros" in j["mensagem"] and j["previsao"] == "19h30 BRT"
    assert h["cache-control"] == "no-store"

    # Leitura e gravacao/exclusao bloqueadas com 503 + Retry-After
    for metodo, rota, corpo in (
        ("GET", "/api/eu", None),
        ("GET", f"/api/carteiras/{cid}/painel", None),
        ("POST", "/api/carteiras", {"nome": "Nao deve criar"}),
        ("POST", f"/api/carteiras/{cid}/apagar", {"confirmar": "Carteira Segura"}),
        ("DELETE", f"/api/carteiras/{cid}/registros/movimentacoes/{rid}", None),
    ):
        s, j, h, _ = cli_man.chamar(metodo, rota, DONO, corpo)
        assert s == 503, (metodo, rota, s, j)
        assert j["codigo"] == "manutencao" and j["previsao"] == "19h30 BRT"
        assert h["retry-after"] == "300" and h["cache-control"] == "no-store"

    # 3. Desliga manutencao: nenhum dado foi alterado nem apagado
    assert len(repo.carteiras) == 1 and cid in repo.carteiras
    assert len(repo.listar_registros(cid, "movimentacoes")) == 1
    s, painel, _, _ = cli_normal.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s == 200 and painel["nome"] == "Carteira Segura" and painel["contagem"]["movimentacoes"] == 1


def test_manutencao_bloqueia_prontidao_sem_consultar_banco_ou_kms(monkeypatch):
    cli, repo, cofre, _ = _ambiente_com({"GURI_MANUTENCAO": "1"})

    def consulta_indevida():
        pytest.fail("A manutenção deve bloquear as sondas de prontidão")

    monkeypatch.setattr(repo, "verificar_saude", consulta_indevida)
    monkeypatch.setattr(cofre, "verificar_saude", consulta_indevida)
    s, j, h, _ = cli.chamar("GET", "/api/saude/pronto", DONO)
    assert s == 503 and j["codigo"] == "manutencao"
    assert h["retry-after"] == "300" and "dependencias" not in j


def test_modo_manutencao_respeita_limite_de_ip_e_tamanho_da_mensagem():
    cli, _, _, cfg = _ambiente_com({
        "GURI_MANUTENCAO": "true",
        "GURI_MANUTENCAO_MSG": "X" * 500,
        "GURI_MANUTENCAO_ATE": "Y" * 200,
        "GURI_LIMITE_REQ_MIN": "1",
    })
    assert len(cfg.manutencao_mensagem) == 240
    assert len(cfg.manutencao_ate) == 60
    # Limite de IP e 2x limite_req_min (= 2 req/min); 3a chamada deve dar 429 mesmo em manutencao
    assert cli.chamar("GET", "/api/eu")[0] == 503
    assert cli.chamar("GET", "/api/eu")[0] == 503
    assert cli.chamar("GET", "/api/eu")[0] == 429


# --- Front-end trata manutencao sem innerHTML -------------------------------------------------

def test_front_tem_tela_e_evento_de_manutencao():
    api_js = (RAIZ / "web" / "js" / "api.js").read_text(encoding="utf-8")
    app_js = (RAIZ / "web" / "js" / "app.js").read_text(encoding="utf-8")
    assert 'codigo === "manutencao"' in api_js
    assert 'guri:manutencao' in api_js and 'guri:manutencao' in app_js
    assert '"/api/estado"' in api_js
    assert "function telaManutencao" in app_js
    assert "Sistema em manutenção" in app_js


# --- Plano de rollback coordenado (scripts/plano_rollback.py) ---------------------------------

def test_plano_rollback_coordena_regras_api_e_site_e_forca_manutencao_se_incompativel():
    plano = PR.montar_plano(
        projeto="investimento-dos-guri-stg",
        regiao="southamerica-east1",
        servico="guri-api",
        site="investimento-dos-guri-stg",
        url_site="https://investimento-dos-guri-stg.web.app",
        sha_alvo="9c52d26",
        revisao_api_alvo="guri-api-00018-abc",
        versao_site_alvo="v1234abcd",
        compativel_n_menos_1=False,
    )
    assert plano["modo"] == "SOMENTE_PROPOSTA_DRY_RUN"
    assert plano["exige_manutencao"] is True
    pecas = [p["peca"] for p in plano["passos"]]
    assert pecas[0] == "manutencao"
    assert "regras_firestore" in pecas and "api_cloud_run" in pecas and "site_hosting" in pecas
    assert pecas.index("regras_firestore") < pecas.index("verificacao") < pecas.index("pos_rollback")
    assert pecas.count("manutencao") == 2  # ligar antes e desligar depois

    md = PR.formatar_markdown(plano)
    assert "GURI_MANUTENCAO=1" in md and "GURI_MANUTENCAO=0" in md
    assert "hosting:clone" in md and "update-traffic" in md


def test_plano_rollback_a_partir_de_manifesto_e_cli(tmp_path):
    man_path = tmp_path / "manifesto.json"
    man_path.write_text(json.dumps({
        "esquema": "guri-manifesto/v1",
        "sha": "9c52d26",
        "imagem_digest": DIGEST_BOM,
        "compativel_com": ["v1"],
    }), encoding="utf-8")
    rc = PR.main([
        "--projeto", "investimento-dos-guri-stg",
        "--site", "investimento-dos-guri-stg",
        "--url-site", "https://investimento-dos-guri-stg.web.app",
        "--manifesto-alvo", str(man_path),
        "--formato", "json",
    ])
    assert rc == 0


def test_plano_rollback_recusa_injecao_e_identificadores_invalidos():
    base = dict(
        projeto="investimento-dos-guri-stg",
        regiao="southamerica-east1",
        servico="guri-api",
        site="investimento-dos-guri-stg",
        url_site="https://investimento-dos-guri-stg.web.app",
        sha_alvo="9c52d26",
        imagem_digest_alvo=DIGEST_BOM,
    )
    for campo, ruim in (
        ("projeto", "proj; rm -rf /"),
        ("regiao", "us-central1 && whoami"),
        ("servico", "guri-api$(id)"),
        ("site", "site|cat"),
        ("url_site", "http://inseguro.exemplo"),
        ("sha_alvo", "9c52d26;echo"),
        ("imagem_digest_alvo", "sha256:curto"),
    ):
        with pytest.raises(ValueError):
            PR.montar_plano(**{**base, campo: ruim})

    with pytest.raises(ValueError, match="imagem_digest_alvo"):
        PR.montar_plano(**{**base, "imagem_digest_alvo": ""})


def test_runbook_rollback_tem_sete_secoes_e_link_em_voltar_versao():
    rb = (RAIZ / "docs" / "RUNBOOK_ROLLBACK_MANUTENCAO.md").read_text(encoding="utf-8")
    for secao in ("Quando usar", "Quem decide e quem executa", "Pré-requisitos",
                  "Passos", "Verificação", "Reversão", "Registro"):
        assert secao in rb, secao
    voltar = (RAIZ / "docs" / "VOLTAR_VERSAO.md").read_text(encoding="utf-8")
    assert "RUNBOOK_ROLLBACK_MANUTENCAO.md" in voltar and "plano_rollback.py" in voltar
