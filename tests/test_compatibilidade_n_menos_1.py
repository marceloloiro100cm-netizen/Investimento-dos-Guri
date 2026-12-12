"""V2-02: testes de manifesto de versao, matriz N/N-1 e workflow de homologacao.

Apenas dados sinteticos, sem rede e sem tocar em nuvem real.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "scripts"))

import manifesto_versao as M  # noqa: E402
from conftest import ADMIN, token  # noqa: E402

DONO = token("u-stg-1", ADMIN)
DIGEST_A = "sha256:" + "a" * 64
DIGEST_B = "sha256:" + "b" * 64


# --- Matriz N/N-1 (4 casos) -------------------------------------------------------------------

def test_caso1_n_com_n_fluxo_critico_e_regras(ambiente):
    """Caso 1 (Front N + API N + Regras N): fluxo critico completo com dados sinteticos."""
    cli, *_ = ambiente
    s, j, _, _ = cli.chamar("GET", "/api/saude")
    assert s == 200 and j == {"ok": True}

    s, eu, _, _ = cli.chamar("GET", "/api/eu", DONO)
    assert s == 200 and eu["admin"] is True

    s, c, _, _ = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "Homologacao N"})
    assert s == 201
    cid = c["id"]

    mov = {"data": "2026-01-10", "tipo": "C", "ticker": "PETR4", "classe": "acao",
           "qtd": 100, "preco": 35.0, "custos": 0.0}
    s, inc, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, mov)
    assert s == 201 and inc["id"]

    s, painel, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s == 200 and painel["papel"] == "dono" and painel["nome"] == "Homologacao N"
    assert "posicoes" in painel and "custo_rv" in painel

    s, sair, _, _ = cli.chamar("POST", "/api/sessao/sair", DONO)
    assert s == 200 and sair == {"ok": True}

    regras = (RAIZ / "firestore.rules").read_text(encoding="utf-8")
    assert "allow read, write: if false;" in regras


def test_caso2_front_n_menos_1_com_api_n_payloads_legados(ambiente):
    """Caso 2 (Front N-1 + API N): payloads antigos sem campos opcionais novos continuam aceitos."""
    cli, *_ = ambiente
    s, c, _, _ = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "Cliente N-1"})
    assert s == 201
    cid = c["id"]

    # Movimentacao minima (sem custos/day_trade/fator/descricao)
    s, _, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, {
        "data": "2026-02-01", "tipo": "C", "ticker": "VALE3", "classe": "acao",
        "qtd": 50, "preco": 60.0,
    })
    assert s == 201

    # Provento minimo (sem data_com nem confirmado)
    s, _, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/registros/proventos", DONO, {
        "ticker": "VALE3", "tipo": "dividendo", "data_pagamento": "2026-02-15",
        "valor_por_cota": 2.4, "qtd": 50,
    })
    assert s == 201

    # Assessoria no formato antigo (sem renda_mensal/renda_quando/renda_modo/isencao)
    s, ass, _, _ = cli.chamar("POST", "/api/assessoria/sugerir", DONO, {
        "valor": 50000, "prazo_anos": 5, "perfil": "moderado",
    })
    assert s == 200 and "sugestao" in ass and "avaliacao" in ass

    # Respostas mantem as chaves estaveis que o front N-1 le
    s, eu, _, _ = cli.chamar("GET", "/api/eu", DONO)
    assert s == 200 and {"email", "nome", "admin", "carteiras"}.issubset(eu)
    s, painel, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s == 200 and {"posicoes", "por_classe", "custo_rv", "renda_fixa", "darfs", "proventos", "papel", "nome"}.issubset(painel)


def test_caso3_front_n_degrada_com_mensagem_clara_diante_de_api_n_menos_1():
    """Caso 3 (Front N + API N-1): o cliente trata erros HTTP/rede e ausencias opcionais sem quebrar."""
    api_js = (RAIZ / "web" / "js" / "api.js").read_text(encoding="utf-8")
    app_js = (RAIZ / "web" / "js" / "app.js").read_text(encoding="utf-8")
    # api.js traduz 401, 403, 404, 409, 429 e >=500 em mensagens claras para o usuario
    for codigo in ("401", "403", "404", "429", ">= 500"):
        assert codigo in api_js, f"tratamento de status {codigo} ausente em web/js/api.js"
    assert "Tentar de novo" in app_js
    assert "Sem conexão com o servidor" in api_js


def test_caso4_api_n_le_dados_v1_sem_campos_novos_e_regras_n_menos_1(ambiente):
    """Caso 4 (API N + dados gravados por N-1 + Regras N-1): leitura retrocompativel de carteira v1."""
    cli, repo, cofre, _ = ambiente
    # Simula carteira gravada por versao anterior (sem metas, saldos nem darfs_pagas)
    cid = "a1b2c3d4e5f6a1b2c3d4e5f6"
    dek, dek_cifrada = cofre.nova_dek(cid)
    repo.criar_carteira(cid, {
        "nome": "Carteira Legada",
        "papeis": {"u-stg-1": "dono"},
        "membros_uids": ["u-stg-1"],
        "convites": {},
        "convites_emails": [],
        "dek_cifrada": dek_cifrada,
    })
    from cripto import aad_registro
    payload_antigo = {"id": "111122223333444455556666", "data": "2025-11-10", "tipo": "C", "ticker": "ITUB4",
                      "classe": "acao", "qtd": 100, "preco": 30.0, "custos": 0.0}
    repo.inserir_registros(cid, "movimentacoes", [{
        "id": "111122223333444455556666",
        "mes": "2025-11",
        "dados": cofre.cifrar(dek, aad_registro(cid, "movimentacoes", "111122223333444455556666"), payload_antigo),
    }])

    s, painel, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s == 200, painel
    assert painel["nome"] == "Carteira Legada"
    assert any(p["ticker"] == "ITUB4" for p in painel["posicoes"])

    # Regras seguem negando o navegador (compativel com N-1)
    for arq in ("firestore.rules", "storage.rules"):
        texto = (RAIZ / arq).read_text(encoding="utf-8")
        assert "allow read, write: if false;" in texto


# --- Manifesto de versao (scripts/manifesto_versao.py) ----------------------------------------

def test_manifesto_deterministico_e_ignora_config_js(tmp_path):
    # Copia minima para testar determinismo e exclusao de config.js
    for sub in ("web/js", "api"):
        (tmp_path / sub).mkdir(parents=True)
    (tmp_path / "web" / "index.html").write_text("<h1>Guri</h1>", encoding="utf-8")
    (tmp_path / "web" / "js" / "app.js").write_text("export const x = 1;\n", encoding="utf-8")
    (tmp_path / "web" / "js" / "config.example.js").write_text("export const CONFIG = {};\n", encoding="utf-8")
    (tmp_path / "firestore.rules").write_text("rules_version = '2';", encoding="utf-8")
    (tmp_path / "firestore.indexes.json").write_text("{}", encoding="utf-8")
    (tmp_path / "storage.rules").write_text("rules_version = '2';", encoding="utf-8")
    (tmp_path / "api" / "requirements-lock.txt").write_text("pytest==9.0.0\n", encoding="utf-8")

    m1 = M.gerar_manifesto(tmp_path, sha="9c52d26", ambiente="staging", estado="staging-ok",
                           imagem_digest=DIGEST_A, gerado_em="2026-12-11T00:00:00Z")
    # Criar web/js/config.js nao deve mudar hash_site
    (tmp_path / "web" / "js" / "config.js").write_text("export const CONFIG = {projectId:'stg'};\n", encoding="utf-8")
    m2 = M.gerar_manifesto(tmp_path, sha="9c52d26", ambiente="staging", estado="staging-ok",
                           imagem_digest=DIGEST_A, gerado_em="2026-12-11T00:00:00Z")
    assert m1 == m2
    assert M.validar_manifesto(m1) == []

    # Alterar um arquivo real do site muda hash_site
    (tmp_path / "web" / "index.html").write_text("<h1>Guri v2</h1>", encoding="utf-8")
    m3 = M.gerar_manifesto(tmp_path, sha="9c52d27", ambiente="staging", estado="staging-ok",
                           imagem_digest=DIGEST_B, gerado_em="2026-12-11T00:01:00Z")
    diff = M.comparar_manifestos(m1, m3)
    assert diff["mudancas"]["site"] is True
    assert diff["mudancas"]["api"] is True
    assert diff["mudancas"]["regras"] is False
    assert diff["compativel_n_menos_1"] is True
    assert diff["exige_manutencao"] is False


def test_manifesto_falha_fechada_em_dados_invalidos():
    base = M.gerar_manifesto(RAIZ, sha="9c52d26", ambiente="local", estado="candidata")
    assert M.validar_manifesto(base) == []

    # Staging exige digest sha256 real
    with pytest.raises(ValueError, match="imagem_digest"):
        M.gerar_manifesto(RAIZ, sha="9c52d26", ambiente="staging", estado="staging-ok", imagem_digest="nao-publicada")

    # SHA invalido
    with pytest.raises(ValueError, match="sha"):
        M.gerar_manifesto(RAIZ, sha="nao-e-hex!", ambiente="local", estado="candidata")

    # Contrato incompativel sinaliza exige_manutencao
    m_v1 = M.gerar_manifesto(RAIZ, sha="9c52d26", ambiente="staging", estado="staging-ok",
                             imagem_digest=DIGEST_A, versao_contrato="v1", compativel_com=["v1"])
    m_v2 = M.gerar_manifesto(RAIZ, sha="9c52d27", ambiente="staging", estado="staging-ok",
                             imagem_digest=DIGEST_B, versao_contrato="v2", compativel_com=["v2"])
    diff = M.comparar_manifestos(m_v1, m_v2)
    assert diff["compativel_n_menos_1"] is False and diff["exige_manutencao"] is True


def test_manifesto_cli_gera_e_valida(tmp_path):
    saida = tmp_path / "manifesto.json"
    rc = M.main(["--raiz", str(RAIZ), "--sha", "9c52d26", "--ambiente", "local",
                 "--estado", "candidata", "--saida", str(saida)])
    assert rc == 0 and saida.is_file()
    dados = json.loads(saida.read_text(encoding="utf-8"))
    assert dados["esquema"] == M.ESQUEMA and dados["sha"] == "9c52d26"
    assert M.main(["--validar", str(saida)]) == 0

    invalido = tmp_path / "ruim.json"
    invalido.write_text(json.dumps({**dados, "sha": "invalido"}), encoding="utf-8")
    assert M.main(["--validar", str(invalido)]) == 1


# --- Workflow de homologacao (.github/workflows/staging.yml) ----------------------------------

def test_workflow_staging_isolado_da_producao_e_com_actions_fixadas():
    wf = (RAIZ / ".github" / "workflows" / "staging.yml").read_text(encoding="utf-8")
    assert "environment: homologacao" in wf
    assert "vars.GCP_STAGING_PROJECT != ''" in wf
    # Nunca referencia variaveis de producao
    assert "vars.GCP_PROJECT" not in wf
    assert "environment: producao" not in wf
    assert "investimentodosguri.web.app" not in wf
    # Actions externas fixadas por SHA de 40 hex
    usos = [u for u in re.findall(r"uses:\s*([^\s#]+)", wf) if not u.startswith("./")]
    assert usos and all(re.search(r"@[0-9a-f]{40}$", u) for u in usos), usos
    # Documentacao acompanha
    doc = (RAIZ / "docs" / "STAGING.md").read_text(encoding="utf-8")
    assert "N/N-1" in doc and "manifesto_versao.py" in doc
