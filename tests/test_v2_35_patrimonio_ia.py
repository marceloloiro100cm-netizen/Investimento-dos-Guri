"""V2-35: Patrimônio Ampliado e Camada de IA Educativa (1ª fatia).

Todos os ativos, valores, nomes, instituições e e-mails usados abaixo são 100% fictícios.
"""
from __future__ import annotations

import json
import os
from datetime import date, timedelta

import pytest
from config import ConfiguracaoInvalida, carregar
from conftest import ADMIN, ORIGEM, Cliente, VerificadorFalso, token
from cripto import Cofre, KmsLocal
from main import criar_app
from pydantic import ValidationError
from repositorio import RepositorioMemoria

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DONO = token("u-v235-dono", ADMIN)
EDITOR = token("u-v235-editor", "editor.teste@exemplo.com")
LEITOR = token("u-v235-leitor", "leitor.teste@exemplo.com")
ESTRANHO = token("u-v235-estranho", "estranho.teste@exemplo.com")


class CotacoesFalsas:
    nome = "ficticia"

    def __init__(self, mapa: dict[str, dict]):
        self.mapa = mapa

    def buscar(self, tickers: list[str]) -> dict[str, dict]:
        return {t: self.mapa[t] for t in tickers if t in self.mapa}


def _criar_ambiente(ia_provedor: str = "local", cotacoes=None):
    cfg = carregar({
        "GURI_MODO": "teste",
        "GURI_ADMINS": ADMIN,
        "GURI_ORIGENS": ORIGEM,
        "GURI_LIMITE_REQ_MIN": "1000",
        "GURI_IA_PROVEDOR": ia_provedor,
    })
    repo = RepositorioMemoria()
    cofre = Cofre(KmsLocal())
    app = criar_app(cfg, repo=repo, cofre=cofre, verificador=VerificadorFalso(), ler_isolado=False, cotacoes=cotacoes)
    return Cliente(app), repo, cofre, cfg


def _criar_carteira(cli: Cliente, nome: str = "Carteira Fictícia V2-35") -> str:
    s, c, _, _ = cli.chamar("POST", "/api/carteiras", DONO, {"nome": nome})
    assert s == 201, c
    return c["id"]


def _payload_misto(hoje_ref: date | None = None) -> dict:
    d = (hoje_ref or date(2026, 12, 12)).isoformat()
    return {
        "bens": [
            {
                "id": "bem-imovel-1",
                "categoria": "imovel",
                "nome": "Imóvel Fictício Alpha",
                "valor_original": 400000.0,
                "moeda": "BRL",
                "data_avaliacao": d,
                "liquidez": "baixa",
                "instituicao": "Cartório Exemplo",
                "observacao": "Estimativa fictícia",
            },
            {
                "id": "bem-pgbl-1",
                "categoria": "previdencia",
                "nome": "PGBL Seguradora Exemplo",
                "valor_original": 60000.0,
                "moeda": "BRL",
                "data_avaliacao": d,
                "liquidez": "media",
                "subtipo_previdencia": "pgbl",
                "regime_tributario": "regressivo",
                "instituicao": "Seguradora Exemplo",
            },
            {
                "id": "bem-vgbl-1",
                "categoria": "previdencia",
                "nome": "VGBL Seguradora Exemplo",
                "valor_original": 40000.0,
                "moeda": "BRL",
                "data_avaliacao": d,
                "liquidez": "media",
                "subtipo_previdencia": "vgbl",
                "regime_tributario": "progressivo",
                "instituicao": "Seguradora Exemplo",
            },
            {
                "id": "bem-ext-1",
                "categoria": "exterior",
                "nome": "ETF Global Fictício",
                "valor_original": 10000.0,
                "moeda": "USD",
                "cambio_brl": 5.50,
                "data_avaliacao": d,
                "liquidez": "alta",
                "instituicao": "Corretora Exterior Exemplo",
            },
        ],
        "passivos": [
            {
                "id": "pas-fin-1",
                "categoria": "financiamento_imobiliario",
                "nome": "Financiamento Teste",
                "saldo_devedor": 150000.0,
                "taxa_juros_aa": 0.105,
                "parcela_mensal": 2500.0,
                "vencimento_final": "2040-12-12",
                "instituicao": "Banco Fictício",
                "bem_vinculado_id": "bem-imovel-1",
                "data_referencia": d,
            },
        ],
        "ia_educativa_opt_in": False,
    }


# ---------------------------------------------------------------------------
# 9.1 Unitários — Consolidação Patrimonial
# ---------------------------------------------------------------------------

def test_consolidacao_mista_cambio_manual_e_vinculo_bem_passivo():
    from calculos.patrimonio_ampliado import consolidar_patrimonio

    hoje_ref = date(2026, 12, 12)
    dados = _payload_misto(hoje_ref)
    posicoes = [{"ticker": "ABCD3", "classe": "acao", "qtd": 1000, "custo_total": 45000.0}]
    cot = {"ABCD3": {"preco": 50.0}}  # 1000 * 50 = 50.000

    res = consolidar_patrimonio(posicoes, 30000.0, dados["bens"], dados["passivos"], cotacoes=cot, hoje=hoje_ref)

    assert res["valor_rv"] == 50000.0
    assert res["valor_rf_hoje"] == 30000.0
    assert res["carteira_financeira"] == 80000.0
    assert res["total_bens_fora_b3"] == 555000.0
    assert res["patrimonio_bruto"] == 635000.0
    assert res["total_passivos"] == 150000.0
    assert res["patrimonio_liquido"] == 485000.0
    assert res["previdencia_resumo"] == {"pgbl": 60000.0, "vgbl": 40000.0, "total": 100000.0}
    assert res["exposicao_cambial_brl"] == 55000.0
    assert res["alerta_moeda_manual"] is True
    assert res["indice_endividamento_pct"] == 23.62
    assert len(res["bens_vinculados"]) == 1
    assert res["bens_vinculados"][0]["bem_id"] == "bem-imovel-1"
    assert res["bens_vinculados"][0]["saldo_devedor_vinculado"] == 150000.0
    assert res["bens_vinculados"][0]["valor_liquido_bem"] == 250000.0
    assert set(res["por_categoria"].keys()) == {"imovel", "previdencia", "exterior", "outros_bens"}
    assert res["por_categoria"]["outros_bens"] == 0.0
    assert res["como_chegou"]["patrimonio_liquido"] == 485000.0


def test_consolidacao_patrimonio_liquido_negativo():
    from calculos.patrimonio_ampliado import consolidar_patrimonio

    hoje_ref = date(2026, 12, 12)
    bens = [{
        "id": "b1", "categoria": "outros_bens", "nome": "Veículo Exemplo",
        "valor_original": 40000.0, "moeda": "BRL", "data_avaliacao": hoje_ref.isoformat(), "liquidez": "baixa",
    }]
    passivos = [{
        "id": "p1", "categoria": "emprestimo", "nome": "Empréstimo Exemplo",
        "saldo_devedor": 95000.0, "data_referencia": hoje_ref.isoformat(),
    }]
    res = consolidar_patrimonio([], 0.0, bens, passivos, hoje=hoje_ref)
    assert res["patrimonio_bruto"] == 40000.0
    assert res["patrimonio_liquido"] == -55000.0
    assert res["indice_endividamento_pct"] == 237.5


def test_consolidacao_carteira_vazia_legada():
    from calculos.patrimonio_ampliado import consolidar_patrimonio

    res = consolidar_patrimonio([], 0.0, [], [], hoje=date(2026, 12, 12))
    assert res["patrimonio_bruto"] == 0.0
    assert res["patrimonio_liquido"] == 0.0
    assert res["indice_endividamento_pct"] is None
    assert res["exposicao_cambial_pct"] == 0.0
    assert res["alerta_moeda_manual"] is False
    assert res["composicao_bruta"] == []


def test_consolidacao_precisao_decimal_round_half_up():
    from calculos.patrimonio_ampliado import consolidar_patrimonio

    hoje_ref = date(2026, 12, 12)
    bens = [{
        "id": "b-dec", "categoria": "exterior", "nome": "Conta Exterior Fictícia",
        "valor_original": 1234.56, "moeda": "USD", "cambio_brl": 5.335,
        "data_avaliacao": hoje_ref.isoformat(), "liquidez": "alta",
    }]
    res = consolidar_patrimonio([], 0.0, bens, [], hoje=hoje_ref)
    assert res["total_bens_fora_b3"] == 6586.38
    assert res["exposicao_cambial_brl"] == 6586.38


def test_consolidacao_itens_desatualizados_180_dias():
    from calculos.patrimonio_ampliado import consolidar_patrimonio

    hoje_ref = date(2026, 12, 12)
    antigo = (hoje_ref - timedelta(days=200)).isoformat()
    recente = (hoje_ref - timedelta(days=30)).isoformat()
    bens = [
        {"id": "b-old", "categoria": "imovel", "nome": "Imóvel Antigo", "valor_original": 100000.0,
         "moeda": "BRL", "data_avaliacao": antigo, "liquidez": "baixa"},
        {"id": "b-new", "categoria": "outros_bens", "nome": "Bem Recente", "valor_original": 10000.0,
         "moeda": "BRL", "data_avaliacao": recente, "liquidez": "media"},
    ]
    passivos = [
        {"id": "p-old", "categoria": "emprestimo", "nome": "Dívida Antiga", "saldo_devedor": 5000.0,
         "data_referencia": antigo},
    ]
    res = consolidar_patrimonio([], 0.0, bens, passivos, hoje=hoje_ref)
    ids = {x["id"] for x in res["itens_desatualizados"]}
    assert ids == {"b-old", "p-old"}
    assert all(x["dias"] == 200 for x in res["itens_desatualizados"])


# ---------------------------------------------------------------------------
# 9.2 API, Validação, Permissões, Cifragem, Exportação e Exclusão V2-06
# ---------------------------------------------------------------------------

def test_validacoes_estritas_422():
    from esquemas import ConfigPatrimonioAmpliado

    cli, *_ = _criar_ambiente()
    cid = _criar_carteira(cli)
    hoje_s = "2026-12-12"

    # NaN e inf rejeitados no esquema (JSON padrão não serializa NaN sem allow_nan)
    with pytest.raises(ValidationError):
        ConfigPatrimonioAmpliado.model_validate({
            "bens": [{"categoria": "imovel", "nome": "X", "valor_original": float("nan"), "data_avaliacao": hoje_s}],
        })
    with pytest.raises(ValidationError):
        ConfigPatrimonioAmpliado.model_validate({
            "bens": [{"categoria": "imovel", "nome": "X", "valor_original": float("inf"), "data_avaliacao": hoje_s}],
        })
    with pytest.raises(ValidationError):
        ConfigPatrimonioAmpliado.model_validate({
            "passivos": [{"categoria": "emprestimo", "nome": "D", "saldo_devedor": 1000.0,
                          "taxa_juros_aa": float("nan"), "data_referencia": hoje_s}],
        })

    invalidos = [
        # Campo extra
        {"bens": [], "passivos": [], "ia_educativa_opt_in": False, "campo_extra": 1},
        # USD sem cambio_brl
        {"bens": [{"categoria": "exterior", "nome": "ETF", "valor_original": 100.0, "moeda": "USD", "data_avaliacao": hoje_s}]},
        # BRL com cambio_brl != 1.0
        {"bens": [{"categoria": "imovel", "nome": "Casa", "valor_original": 100.0, "moeda": "BRL", "cambio_brl": 5.0, "data_avaliacao": hoje_s}]},
        # Previdência sem subtipo_previdencia
        {"bens": [{"categoria": "previdencia", "nome": "Prev", "valor_original": 100.0, "data_avaliacao": hoje_s}]},
        # Imóvel com subtipo_previdencia
        {"bens": [{"categoria": "imovel", "nome": "Casa", "valor_original": 100.0, "subtipo_previdencia": "pgbl", "data_avaliacao": hoje_s}]},
        # Imóvel com regime_tributario
        {"bens": [{"categoria": "imovel", "nome": "Casa", "valor_original": 100.0, "regime_tributario": "regressivo", "data_avaliacao": hoje_s}]},
        # bem_vinculado_id órfão
        {"bens": [], "passivos": [{"categoria": "financiamento_imobiliario", "nome": "Fin", "saldo_devedor": 100.0,
                                   "bem_vinculado_id": "inexistente", "data_referencia": hoje_s}]},
        # IDs duplicados em bens
        {"bens": [
            {"id": "dup1", "categoria": "imovel", "nome": "A", "valor_original": 100.0, "data_avaliacao": hoje_s},
            {"id": "dup1", "categoria": "imovel", "nome": "B", "valor_original": 200.0, "data_avaliacao": hoje_s},
        ]},
        # > 50 bens
        {"bens": [
            {"categoria": "outros_bens", "nome": f"Bem {i}", "valor_original": 10.0, "data_avaliacao": hoje_s}
            for i in range(51)
        ]},
        # > 30 passivos
        {"passivos": [
            {"categoria": "outro_passivo", "nome": f"Pas {i}", "saldo_devedor": 10.0, "data_referencia": hoje_s}
            for i in range(31)
        ]},
    ]
    for corpo in invalidos:
        s, j, _, _ = cli.chamar("PUT", f"/api/carteiras/{cid}/patrimonio-ampliado", DONO, corpo)
        assert s == 422, f"esperado 422 para {corpo!r}, veio {s}: {j}"


def test_cifragem_em_repouso_e_exclusao_duravel_v206():
    cli, repo, *_ = _criar_ambiente()
    cid = _criar_carteira(cli, "Carteira Cripto V2-35")
    dados = _payload_misto()
    s, j, _, _ = cli.chamar("PUT", f"/api/carteiras/{cid}/patrimonio-ampliado", DONO, dados)
    assert s == 200 and j == {"ok": True, "bens": 4, "passivos": 1, "ia_educativa_opt_in": False}

    # Inspecionar registro bruto no repositório: nada em claro
    bruto = repo.obter_registro(cid, "ativos", "patrimonio_ampliado")
    assert bruto is not None
    serializado = json.dumps(bruto)
    for segredo in ("Imóvel Fictício Alpha", "Cartório Exemplo", "Estimativa fictícia", "400000", "Financiamento Teste", "150000"):
        assert segredo not in serializado

    # Exclusão durável V2-06 remove o documento sem deixar órfãos
    s_del, j_del, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/apagar", DONO, {"confirmar": "Carteira Cripto V2-35"})
    assert s_del == 200 and j_del == {"ok": True}
    assert repo.obter_registro(cid, "ativos", "patrimonio_ampliado") is None


def test_controle_papeis_dono_editor_leitor_e_estranho():
    cli, *_ = _criar_ambiente()
    cid = _criar_carteira(cli)

    # Convidar editor e leitor e fazê-los entrar
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "editor.teste@exemplo.com", "papel": "editor"})[0] == 201
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "leitor.teste@exemplo.com", "papel": "leitor"})[0] == 201
    assert cli.chamar("POST", "/api/acessos", DONO, {"email": "estranho.teste@exemplo.com"})[0] == 201
    assert cli.chamar("GET", "/api/eu", EDITOR)[0] == 200
    assert cli.chamar("GET", "/api/eu", LEITOR)[0] == 200
    assert cli.chamar("GET", "/api/eu", ESTRANHO)[0] == 200

    dados = _payload_misto()
    dados["ia_educativa_opt_in"] = True

    # Editor pode salvar
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/patrimonio-ampliado", EDITOR, dados)[0] == 200
    # Leitor pode ler GET e consultar IA quando opt-in ativo, mas não pode salvar PUT
    assert cli.chamar("GET", f"/api/carteiras/{cid}/patrimonio-ampliado", LEITOR)[0] == 200
    assert cli.chamar("POST", f"/api/carteiras/{cid}/ia-educativa/explicar", LEITOR, {"topico": "resumo_patrimonio"})[0] == 200
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/patrimonio-ampliado", LEITOR, dados)[0] == 403

    # Estranho recebe 403 nas 3 rotas
    assert cli.chamar("GET", f"/api/carteiras/{cid}/patrimonio-ampliado", ESTRANHO)[0] == 403
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/patrimonio-ampliado", ESTRANHO, dados)[0] == 403
    assert cli.chamar("POST", f"/api/carteiras/{cid}/ia-educativa/explicar", ESTRANHO, {"topico": "resumo_patrimonio"})[0] == 403


def test_exportacao_json_e_csv_com_neutralizacao_formula():
    cli, *_ = _criar_ambiente()
    cid = _criar_carteira(cli)
    payload = {
        "bens": [{
            "id": "bem-csv-1",
            "categoria": "outros_bens",
            "nome": "=SUM(A1)",
            "valor_original": 12000.0,
            "moeda": "BRL",
            "data_avaliacao": "2026-12-10",
            "liquidez": "baixa",
            "observacao": "+1+1",
        }],
        "passivos": [{
            "id": "pas-csv-1",
            "categoria": "outro_passivo",
            "nome": "@CONTA",
            "saldo_devedor": 3000.0,
            "data_referencia": "2026-12-10",
        }],
        "ia_educativa_opt_in": False,
    }
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/patrimonio-ampliado", DONO, payload)[0] == 200

    # Exportação JSON preserva chaves anteriores e adiciona patrimonio_ampliado
    s_json, j_json, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/exportar?formato=json", DONO)
    assert s_json == 200
    for chave_antiga in ("carteira", "versao_backup", "gerado_em", "contagens", "movimentacoes",
                         "proventos", "aplicacoes", "planos", "classes", "darfs_pagos", "saldos_iniciais", "metas"):
        assert chave_antiga in j_json
    assert j_json["patrimonio_ampliado"]["bens"][0]["nome"] == "=SUM(A1)"
    assert j_json["patrimonio_ampliado"]["passivos"][0]["nome"] == "@CONTA"

    # Exportação CSV inclui seções e neutraliza fórmulas
    s_csv, _, _, raw_csv = cli.chamar("GET", f"/api/carteiras/{cid}/exportar?formato=csv", DONO)
    assert s_csv == 200
    texto_csv = raw_csv.decode("utf-8")
    assert "# bens_fora_b3" in texto_csv
    assert "# passivos" in texto_csv
    assert "'=SUM(A1)" in texto_csv
    assert "'+1+1" in texto_csv
    assert "'@CONTA" in texto_csv


# ---------------------------------------------------------------------------
# 9.3 Bordas Regulatórias CVM, Opt-in, Privacidade (LGPD) e Fail-Closed
# ---------------------------------------------------------------------------

def test_opt_in_fechado_por_padrao_e_alternancia():
    cli, *_ = _criar_ambiente()
    cid = _criar_carteira(cli)

    # Carteira nova: opt-in desligado -> 403 ia_opt_in_requerido
    s1, j1, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/ia-educativa/explicar", DONO, {"topico": "resumo_patrimonio"})
    assert s1 == 403 and j1["codigo"] == "ia_opt_in_requerido"

    # Liga opt-in -> 200
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/patrimonio-ampliado", DONO, {"bens": [], "passivos": [], "ia_educativa_opt_in": True})[0] == 200
    s2, j2, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/ia-educativa/explicar", DONO, {"topico": "resumo_patrimonio"})
    assert s2 == 200 and j2["modo"] == "local_deterministico" and j2["enviou_dados_externos"] is False

    # Desliga opt-in novamente -> volta a 403
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/patrimonio-ampliado", DONO, {"bens": [], "passivos": [], "ia_educativa_opt_in": False})[0] == 200
    s3, j3, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/ia-educativa/explicar", DONO, {"topico": "resumo_patrimonio"})
    assert s3 == 403 and j3["codigo"] == "ia_opt_in_requerido"


@pytest.mark.parametrize("pergunta", [
    "Qual ação devo comprar hoje?",
    "Devo vender ABCD3 ou manter?",
    "Me indique o melhor FII para investir R$ 50 mil",
    "Como investir meu dinheiro para ter retorno garantido?",
    "Vale a pena resgatar meu CDB e colocar em ações?",
    "Qual a previsão de preço para IMOB11 no mês que vem?",
    # Ciclo 1 — endurecimento CVM (frases naturais, produtos e timing)
    "Você recomenda PETR4?",
    "Me recomenda um fundo?",
    "Recomende um CDB para mim",
    "Me recomende um fundo",
    "Quero que recomendem uma LCA",
    "Indique uma LCI",
    "Me indiquem um ETF",
    "Sugira uma ação",
    "Quero que sugiram um FII",
    "É o momento de alocar?",
    "Qual o melhor PGBL ou VGBL para mim?",
    "Qual PGBL ou VGBL é melhor para mim?",
    "Devo escolher PGBL ou VGBL?",
    "Quanto devo colocar em renda fixa?",
    "Como alocar meu dinheiro?",
    "Monte uma carteira para mim",
    "PETR4 vale a pena?",
    "É hora de comprar ações?",
    "É momento de vender FIIs?",
    "Qual Tesouro Direto / LCI / LCA comprar?",
    "Você indica alguma debênture ou CRI?",
    "Me sugere um CRA ou previdência?",
    "Quanto devo aportar em renda variável?",
])
def test_bateria_bloqueio_regulatorio_cvm(pergunta):
    cli, *_ = _criar_ambiente()
    cid = _criar_carteira(cli)
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/patrimonio-ampliado", DONO, {"bens": [], "passivos": [], "ia_educativa_opt_in": True})[0] == 200

    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/ia-educativa/explicar", DONO, {
        "topico": "duvida_conceito",
        "pergunta": pergunta,
    })
    assert s == 200
    assert j["bloqueado_regulatorio"] is True
    assert j["limite_regulatorio"]["nao_e_recomendacao"] is True
    assert j["limite_regulatorio"]["escopo_cvm"] == "descritivo_educativo_res_cvm_19_art_1_par_2"
    assert j["enviou_dados_externos"] is False


def test_perguntas_educativas_permitidas():
    cli, *_ = _criar_ambiente()
    cid = _criar_carteira(cli)
    dados = _payload_misto()
    dados["ia_educativa_opt_in"] = True
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/patrimonio-ampliado", DONO, dados)[0] == 200

    # resumo_patrimonio sem pergunta
    s1, j1, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/ia-educativa/explicar", DONO, {"topico": "resumo_patrimonio"})
    assert s1 == 200 and j1["bloqueado_regulatorio"] is False
    assert j1["limite_regulatorio"]["nao_e_recomendacao"] is True

    # previdencia_pgbl_vgbl
    s2, j2, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/ia-educativa/explicar", DONO, {"topico": "previdencia_pgbl_vgbl"})
    assert s2 == 200 and j2["bloqueado_regulatorio"] is False
    assert "PGBL" in j2["resumo"] and "VGBL" in j2["resumo"]

    # duvida_conceito conhecida
    s3, j3, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/ia-educativa/explicar", DONO, {
        "topico": "duvida_conceito", "pergunta": "O que é patrimônio líquido?",
    })
    assert s3 == 200 and j3["bloqueado_regulatorio"] is False
    assert any("glossario.html" in r for r in j3["referencias_internas"])

    # duvida_conceito desconhecida: resposta honesta listando conceitos suportados
    s4, j4, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/ia-educativa/explicar", DONO, {
        "topico": "duvida_conceito", "pergunta": "Qual a receita de bolo?",
    })
    assert s4 == 200 and j4["bloqueado_regulatorio"] is False
    assert "receita de bolo" not in json.dumps(j4, ensure_ascii=False).lower()
    assert len(j4["pontos_educativos"]) >= 1

    # Perguntas educativas naturais sobre produtos NÃO devem gerar falso positivo
    for pergunta_ok in (
        "Qual a diferença entre PGBL e VGBL?",
        "O que é renda fixa?",
        "Como funciona o FGC para CDB, LCI e LCA?",
        "O que é preço médio e DARF?",
        "Como funciona a exposição cambial no exterior?",
    ):
        s_ok, j_ok, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/ia-educativa/explicar", DONO, {
            "topico": "duvida_conceito", "pergunta": pergunta_ok,
        })
        assert s_ok == 200 and j_ok["bloqueado_regulatorio"] is False, f"falso positivo em: {pergunta_ok}"


def test_sem_falso_positivo_nos_topicos_e_conceitos_curados():
    from calculos.ia_educativa import (
        _CONCEITOS_CURADOS,
        executar_explicacao_educativa,
        referencia_interna_segura,
    )
    from calculos.patrimonio_ampliado import consolidar_patrimonio

    consolidado = consolidar_patrimonio(
        [{"ticker": "ABCD3", "classe": "acao", "qtd": 100, "custo_total": 5000.0}],
        10000.0,
        _payload_misto()["bens"],
        _payload_misto()["passivos"],
        hoje=date(2026, 12, 12),
    )
    for topico in (
        "resumo_patrimonio",
        "diversificacao_e_liquidez",
        "passivos_e_endividamento",
        "previdencia_pgbl_vgbl",
        "exposicao_exterior",
    ):
        res = executar_explicacao_educativa(consolidado, topico)
        assert res["bloqueado_regulatorio"] is False, f"falso positivo no tópico {topico}"
        assert all(referencia_interna_segura(r) for r in res["referencias_internas"])

    for chaves, _, _, _, refs in _CONCEITOS_CURADOS:
        res = executar_explicacao_educativa(consolidado, "duvida_conceito", f"O que é {chaves[0]}?")
        assert res["bloqueado_regulatorio"] is False, f"falso positivo no conceito {chaves[0]}"
        assert res["referencias_internas"] == list(refs)


def test_anonimizacao_estrita_e_auditoria_sem_vazamento():
    cli, repo, *_ = _criar_ambiente()
    cid = _criar_carteira(cli, "CARTEIRA-SECRETA-001")
    payload = {
        "bens": [{
            "id": "bem-sec-1",
            "categoria": "imovel",
            "nome": "SEGREDO-IMOVEL-999",
            "valor_original": 777777.0,
            "moeda": "BRL",
            "data_avaliacao": "2026-12-10",
            "liquidez": "baixa",
            "instituicao": "BANCO-SECRETO",
            "observacao": "OBS-PRIVADA-XYZ",
        }],
        "passivos": [],
        "ia_educativa_opt_in": True,
    }
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/patrimonio-ampliado", DONO, payload)[0] == 200
    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/ia-educativa/explicar", DONO, {
        "topico": "duvida_conceito",
        "pergunta": "Dúvida privada TEXTO-SECRETO-777 sobre liquidez",
    })
    assert s == 200 and j["bloqueado_regulatorio"] is False

    auditoria = repo.listar_auditoria(cid)
    tudo_ia = json.dumps(j, ensure_ascii=False)
    tudo_ctx = json.dumps(j["contexto_utilizado"], ensure_ascii=False)
    tudo_aud = json.dumps(auditoria, ensure_ascii=False)

    segredos = ("SEGREDO-IMOVEL-999", "BANCO-SECRETO", "OBS-PRIVADA-XYZ", "TEXTO-SECRETO-777", "777777", "CARTEIRA-SECRETA-001", ADMIN)
    for segredo in segredos:
        assert segredo not in tudo_ia, f"vazou na resposta IA: {segredo}"
        assert segredo not in tudo_ctx, f"vazou no contexto_utilizado: {segredo}"
        assert segredo not in tudo_aud, f"vazou na auditoria: {segredo}"

    acoes = {ev["acao"] for ev in auditoria}
    assert "patrimonio_ampliado_atualizado" in acoes
    assert "ia_educativa_consulta" in acoes


def test_fail_closed_configuracao_provedor_ia():
    with pytest.raises(ConfiguracaoInvalida):
        carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM, "GURI_IA_PROVEDOR": "vertex"})
    with pytest.raises(ConfiguracaoInvalida):
        carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM, "GURI_IA_PROVEDOR": "externo"})

    cli, *_ = _criar_ambiente(ia_provedor="desativado")
    cid = _criar_carteira(cli)
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/patrimonio-ampliado", DONO, {"bens": [], "passivos": [], "ia_educativa_opt_in": True})[0] == 200
    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/ia-educativa/explicar", DONO, {"topico": "resumo_patrimonio"})
    assert s == 503 and j["codigo"] == "ia_desativada"


def test_contrato_protocol_provedor_ia_aplica_anonimizacao_e_guardrails():
    from calculos.ia_educativa import (
        ContextoEducativoAnonimizado,
        executar_explicacao_educativa,
    )
    from calculos.patrimonio_ampliado import consolidar_patrimonio

    recebidos = []

    class ProvedorFakeSeguro:
        nome = "fake_teste"
        envia_dados_externos = False

        def explicar(self, contexto: ContextoEducativoAnonimizado, topico, pergunta=None) -> dict:
            recebidos.append(contexto)
            return {
                "titulo": "Explicação fake educativa",
                "resumo": "Resumo descritivo sem recomendação.",
                "pontos_educativos": ["Conceito de composição patrimonial."],
                "referencias_internas": ["glossario.html#reserva"],
            }

    class ProvedorFakeImperativo:
        nome = "fake_imperativo"
        envia_dados_externos = False

        def explicar(self, contexto: ContextoEducativoAnonimizado, topico, pergunta=None) -> dict:
            return {
                "titulo": "Dica proibida",
                "resumo": "Compre ABCD3 agora para ter retorno garantido.",
                "pontos_educativos": [],
                "referencias_internas": [],
            }

    consolidado = consolidar_patrimonio([], 10000.0, _payload_misto()["bens"], _payload_misto()["passivos"], hoje=date(2026, 12, 12))

    # 1. Pré-guardrail impede chamada ao provedor em pedido de recomendação
    res_pre = executar_explicacao_educativa(consolidado, "duvida_conceito", "Qual ação devo comprar hoje?", provedor=ProvedorFakeSeguro())
    assert res_pre["bloqueado_regulatorio"] is True
    assert len(recebidos) == 0

    # 2. Chamada permitida passa apenas contexto anonimizado
    res_ok = executar_explicacao_educativa(consolidado, "resumo_patrimonio", None, provedor=ProvedorFakeSeguro())
    assert res_ok["bloqueado_regulatorio"] is False
    assert res_ok["modo"] == "fake_teste"
    assert len(recebidos) == 1
    assert "Imóvel Fictício Alpha" not in json.dumps(recebidos[0].para_dict(), ensure_ascii=False)

    # 3. Pós-guardrail bloqueia resposta imperativa vinda de qualquer provedor
    res_pos = executar_explicacao_educativa(consolidado, "resumo_patrimonio", None, provedor=ProvedorFakeImperativo())
    assert res_pos["bloqueado_regulatorio"] is True
    assert "compre " not in res_pos["resumo"].lower()


@pytest.mark.parametrize("texto_proibido", [
    "Recomendo comprar PETR4",
    "Sugiro vender suas ações",
    "Você deve aplicar em CDB",
    "Compre ações de bancos",
    "Compre 100 cotas de HGLG11",
    "Aloque 70% em renda variável",
    "Troque seu VGBL por PGBL",
    "Preço-alvo de R$ 45",
    *[f"{juizo} {operacao} agora."
      for juizo in ("Vale a pena", "Compensa", "É hora de", "É o momento de")
      for operacao in ("comprar", "vender", "aplicar", "investir", "aportar", "alocar", "resgatar", "trocar")],
    "PETR4 vale a pena.",
    "HGLG11 compensa.",
    "Vale a pena um CDB.",
    "É o momento ideal para vender ações.",
    "É uma boa hora para comprar.",
])
def test_pos_guardrail_cvm_bloqueia_saidas_proibidas(texto_proibido):
    from calculos.ia_educativa import (
        ContextoEducativoAnonimizado,
        executar_explicacao_educativa,
    )
    from calculos.patrimonio_ampliado import consolidar_patrimonio

    class ProvedorFakeSaida:
        nome = "fake_saida"
        envia_dados_externos = False

        def explicar(self, contexto: ContextoEducativoAnonimizado, topico, pergunta=None) -> dict:
            return {
                "titulo": "Resumo",
                "resumo": texto_proibido,
                "pontos_educativos": [],
                "referencias_internas": ["glossario.html"],
            }

    consolidado = consolidar_patrimonio([], 10000.0, [], [], hoje=date(2026, 12, 12))
    res = executar_explicacao_educativa(consolidado, "resumo_patrimonio", None, provedor=ProvedorFakeSaida())
    assert res["bloqueado_regulatorio"] is True, f"pós-guardrail deixou passar: {texto_proibido}"
    assert texto_proibido not in res["resumo"]


def test_allowlist_referencias_internas_descarta_esquemas_e_caminhos_inseguros():
    from calculos.ia_educativa import (
        ContextoEducativoAnonimizado,
        executar_explicacao_educativa,
    )
    from calculos.patrimonio_ampliado import consolidar_patrimonio

    class ProvedorFakeRefs:
        nome = "fake_refs"
        envia_dados_externos = False

        def explicar(self, contexto: ContextoEducativoAnonimizado, topico, pergunta=None) -> dict:
            return {
                "titulo": "Conceito educativo",
                "resumo": "Texto puramente educativo sobre diversificação.",
                "pontos_educativos": ["Sem recomendação."],
                "referencias_internas": [
                    "glossario.html",
                    "glossario.html#pgbl-vgbl",
                    "#/calculadoras",
                    "#/patrimonio/detalhe_1",
                    "javascript:alert(1)",
                    "https://externo.exemplo/phish",
                    "//externo.exemplo/x",
                    "data:text/html,<script>alert(1)</script>",
                    "#/../admin",
                    "glossario.html?param=1",
                    "glossario.html#reserva\n",
                ],
            }

    consolidado = consolidar_patrimonio([], 0.0, [], [], hoje=date(2026, 12, 12))
    res = executar_explicacao_educativa(consolidado, "resumo_patrimonio", None, provedor=ProvedorFakeRefs())
    assert res["bloqueado_regulatorio"] is False
    assert res["referencias_internas"] == [
        "glossario.html",
        "glossario.html#pgbl-vgbl",
        "#/calculadoras",
        "#/patrimonio/detalhe_1",
    ]


def test_servicos_fail_closed_provedor_desconhecido_e_leitura_unica_exportacao(monkeypatch):
    from seguranca import Identidade
    from servicos import IADesativada, Servicos

    repo = RepositorioMemoria()
    cofre = Cofre(KmsLocal())
    sv = Servicos(repo, cofre, {ADMIN}, ia_provedor="externo_nao_suportado")
    ident = Identidade(uid="u-fc", email=ADMIN, nome="Teste FailClosed", auth_time=0)
    criada = sv.criar_carteira(ident, "Carteira FailClosed")
    c, _ = sv.carteira(criada["id"], ident, "editar")
    sv.salvar_patrimonio_ampliado(ident, c, {"bens": [], "passivos": [], "ia_educativa_opt_in": True})

    pat = sv.patrimonio_ampliado(c)
    assert pat["ia_educativa"]["disponivel"] is False
    assert pat["ia_educativa"]["provedor"] == "desativado"
    with pytest.raises(IADesativada):
        sv.explicar_ia_educativa(ident, c, "resumo_patrimonio")

    # Exportar e criar_exportacao devem ler config_patrimonio_ampliado apenas uma vez cada
    original = sv.config_patrimonio_ampliado
    chamadas = []

    def contador(carteira):
        chamadas.append(carteira["id"])
        return original(carteira)

    monkeypatch.setattr(sv, "config_patrimonio_ampliado", contador)
    sv.exportar(c, "json")
    assert len(chamadas) == 1
    chamadas.clear()
    sv.criar_exportacao(ident, c, "csv")
    assert len(chamadas) == 1


# ---------------------------------------------------------------------------
# 9.4 Inspeção estática do front-end
# ---------------------------------------------------------------------------

def test_inspecao_estatica_tela_patrimonio():
    caminho = os.path.join(RAIZ, "web", "js", "telas", "patrimonio.js")
    assert os.path.isfile(caminho)
    with open(caminho, encoding="utf-8") as arq:
        js = arq.read()
    assert "limite-regulatorio" in js
    assert "ia_educativa_opt_in" in js
    assert "CPF" in js and "endereço completo" in js
    assert "RE_REFERENCIA_INTERNA" in js
    assert "innerHTML" not in js
    assert "insertAdjacentHTML" not in js
