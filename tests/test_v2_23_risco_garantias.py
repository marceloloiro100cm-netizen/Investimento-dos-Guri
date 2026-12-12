"""V2-23: Risco (estresse, drawdown máximo, volatilidade anualizada) e garantias FGC.

Valida a implementação de produção (api/calculos/calc.py, api/calculos/risco_garantias.py,
api/calculos/rebalanceamento.py e rota /api/carteiras/{cid}/risco-garantias) contra todos
os 30 vetores fictícios de oraculos/V2-23_oraculos.json.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from datetime import date
from pathlib import Path

import pytest
from calculos import calc as C
from calculos import rebalanceamento as RB
from calculos import risco_garantias as RG
from conftest import token
from test_auditoria_qa import DONO, mov, nova_carteira

RAIZ = Path(__file__).resolve().parents[1]
ORACULO = json.loads((RAIZ / "oraculos" / "V2-23_oraculos.json").read_text(encoding="utf-8"))
RISCO = ORACULO["risco"]
FGC = ORACULO["fgc"]

LEITOR = token("u-v223-leitor", "leitor.v223@exemplo.com")
ESTRANHO = token("u-v223-estranho", "estranho.v223@exemplo.com")


# ---------------------------------------------------------------------------
# 1. Validação dos 12 vetores de risco (T01..T12) em calc.py e risco_garantias.py
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("caso", RISCO, ids=[c["id"] for c in RISCO])
def test_calc_metricas_risco_bate_com_oraculo_v2_23(caso):
    """Confirma correção do drawdown inicial em api/calculos/calc.py sem distorcer volatilidade."""
    e = caso["entradas"]
    retornos = [pb / 10_000.0 for pb in e["retornos_pb"]]
    m = C.metricas_risco(retornos, periodos_ano=e["periodos_ano"])
    esp = caso["esperado"]

    assert m["retorno_acumulado"] == pytest.approx(float(esp["retorno_acumulado"]), abs=1e-12)
    assert m["drawdown_maximo"] == pytest.approx(float(esp["drawdown_maximo"]), abs=1e-12)
    if esp["volatilidade_anual"] is None:
        assert m["volatilidade_anual"] is None
    else:
        assert m["volatilidade_anual"] == pytest.approx(float(esp["volatilidade_anual"]), abs=1e-12)


def test_perda_total_no_primeiro_periodo_mantem_pico_inicial():
    m = C.metricas_risco([-1.0])
    exato = RG.simular_estresse_serie(1_000_000, [-10_000])
    assert m["drawdown_maximo"] == float(exato["drawdown_maximo"]) == -1.0
    assert m["volatilidade_anual"] is None


@pytest.mark.parametrize("caso", RISCO, ids=[c["id"] for c in RISCO])
def test_simular_estresse_serie_exato_contra_oraculo_v2_23(caso):
    """Valida todos os 5 campos exatos de T01..T12 sem arredondamento intermediário."""
    e = caso["entradas"]
    res = RG.simular_estresse_serie(
        inicial_c=e["inicial_c"],
        retornos_pb=e["retornos_pb"],
        periodos_ano=e["periodos_ano"],
        aportes_fim_c=e.get("aportes_fim_c"),
    )
    assert res == caso["esperado"]


# ---------------------------------------------------------------------------
# 2. Validação dos 18 vetores de FGC (T13..T30) em risco_garantias.py
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("caso", FGC, ids=[c["id"] for c in FGC])
def test_avaliar_garantia_fgc_exato_contra_oraculo_v2_23(caso):
    """Valida limites de R$ 250 mil/grupo, teto global R$ 1M em ciclo fixo de 4 anos e inelegíveis."""
    e = caso["entradas"]
    res = RG.avaliar_garantia_fgc(
        posicoes=e["posicoes"],
        data_evento=e["data_evento"],
        historico=e["historico"],
        historico_completo=True,
    )
    comparacao = {
        "elegivel_c": res["elegivel_c"],
        "inelegivel_c": res["inelegivel_c"],
        "excesso_grupo_c": res["excesso_grupo_c"],
        "excesso_global_c": res["excesso_global_c"],
        "garantia_bruta_c": res["garantia_bruta_c"],
    }
    assert comparacao == caso["esperado"]
    assert res["elegivel_c"] == res["excesso_grupo_c"] + res["excesso_global_c"] + res["garantia_bruta_c"]


def test_conglomerado_agrupa_bancos_do_mesmo_grupo_e_separa_lig_lf():
    # LIG e LF não possuem garantia ordinária do FGC
    assert RB.cobertura_fgc("LIG Banco Exemplo", "Banco Exemplo") == "sem_fgc"
    assert RB.cobertura_fgc("LF Subordinada", "Banco Exemplo") == "sem_fgc"
    assert RB.cobertura_fgc("CDB Liquidez", "Banco Pan") == "fgc"

    # Banco Pan e BTG Pactual pertencem ao mesmo conglomerado (BTG Pactual)
    grupo_pan, conf_pan = RG.resolver_conglomerado("Banco Pan")
    grupo_btg, conf_btg = RG.resolver_conglomerado("BTG Pactual")
    assert conf_pan is True and conf_btg is True and grupo_pan == grupo_btg == "BTG Pactual"

    rf = [
        {"nome": "CDB Banco Pan", "emissor": "Banco Pan", "valor": 180_000.0},
        {"nome": "LCI BTG Pactual", "emissor": "BTG Pactual", "valor": 120_000.0},
        {"nome": "LIG Banco Exemplo", "emissor": "Banco Exemplo", "valor": 50_000.0},
    ]
    r = RB.riscos([], rf)
    btg = next(e for e in r["emissores"] if e["emissor"] == "BTG Pactual")
    assert btg["com_fgc"] == 300_000.0 and btg["acima_fgc"] == 50_000.0
    assert any(a["tipo"] == "fgc" and a["nome"] == "BTG Pactual" for a in r["alertas"])


def test_nomes_mistos_priorizam_exclusao_do_fgc():
    # Nomes mistos: termos de exclusão (Fundo/LIG) vencem produtos cobertos (CDB).
    assert RG._detectar_produto_fgc("Fundo de CDB") == "FUNDO"
    assert RG._detectar_produto_fgc("LIG (troca de CDB)") == "LIG"
    for nome in ("Fundo de CDB", "LIG (troca de CDB)"):
        r = RG.analisar_risco_carteira(
            [],
            [{"nome": nome, "emissor": "Banco Exemplo", "valor": 252_000.0, "bruto_hoje": 252_000.0}],
            [],
            252_000.0,
        )
        fgc = r["garantia_fgc"]
        assert fgc["elegivel"] == 0.0, nome
        assert fgc["inelegivel"] == 252_000.0, nome
        assert fgc["garantia_bruta"] == 0.0, nome
        # Coerente com a concentração (rebalanceamento) e com o demo local.
        assert RB.cobertura_fgc(nome) == "sem_fgc", nome


def test_aviso_nao_confirmado_quando_faltam_dados_reais():
    res = RG.avaliar_garantia_fgc(
        posicoes=[{"produto": "CDB", "principal_c": 10_000_000, "rendimentos_c": 0, "titular": "", "grupo": ""}],
        data_evento="2026-12-12",
        historico=[],
        historico_completo=False,
    )
    assert res["estimativa_incompleta"] is True
    assert res["status_confirmacao"] == "NAO_CONFIRMADO"
    assert "NÃO CONFIRMADO" in res["aviso"]


# ---------------------------------------------------------------------------
# 3. Integração na API (GET /api/carteiras/{cid}/risco-garantias) e papéis
# ---------------------------------------------------------------------------

def test_rota_risco_garantias_consolida_estresse_vol_e_fgc_por_conglomerado(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli, "Carteira Risco Fictícia")

    # Movimentações em 3 meses diferentes para gerar série de retornos
    for m in (
        mov("2026-08-10", "ABCD3", qtd=100, preco=20.0),
        mov("2026-09-10", "ABCD3", qtd=100, preco=25.0),
        mov("2026-10-10", "IMOB11", qtd=50, preco=100.0, classe="fii"),
    ):
        assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, m)[0] == 201

    # Renda fixa: 2 bancos do mesmo conglomerado (BTG Pactual + Banco Pan) + 1 LIG inelegível + 1 Tesouro
    for apl in (
        {"nome": "CDB Banco Pan", "emissor": "Banco Pan", "tipo": "pos", "pct_cdi": 100, "valor": 180_000,
         "inicio": "2026-01-05", "vencimento": "2028-01-05"},
        {"nome": "LCI BTG Pactual", "emissor": "BTG Pactual", "tipo": "pos", "pct_cdi": 95, "valor": 120_000,
         "inicio": "2026-01-05", "vencimento": "2028-01-05", "isento": True},
        {"nome": "LIG Imobiliária Exemplo", "emissor": "Banco Desconhecido", "tipo": "pre", "taxa_aa": 0.12,
         "valor": 50_000, "inicio": "2026-01-05", "vencimento": "2028-01-05", "isento": True},
        {"nome": "Tesouro Selic 2029", "emissor": "Tesouro Nacional", "tipo": "pos", "pct_cdi": 100,
         "valor": 80_000, "inicio": "2026-01-05", "vencimento": "2029-03-01"},
    ):
        assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/aplicacoes", DONO, apl)[0] == 201

    s, j, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/risco-garantias", DONO)
    assert s == 200, j
    assert j["valor_total"] > 0
    assert len(j["estresse_anos_ruins"]) == 3
    assert all(c["sintetico"] is True and c["drawdown_maximo"] < 0 for c in j["estresse_anos_ruins"])

    fgc = j["garantia_fgc"]
    assert fgc["estimativa_incompleta"] is True
    assert fgc["status_confirmacao"] == "NAO_CONFIRMADO"
    assert "NÃO CONFIRMADO" in fgc["aviso"]
    assert fgc["elegivel"] >= 300_000.0
    assert fgc["inelegivel"] >= 130_000.0
    assert fgc["excesso_grupo"] >= 50_000.0
    assert any(g["conglomerado"] == "BTG Pactual" and g["excesso_grupo"] >= 50_000.0 for g in fgc["por_conglomerado"])

    # Papéis: leitor lê 200; estranho recebe 403
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "leitor.v223@exemplo.com", "papel": "leitor"})[0] == 201
    assert cli.chamar("POST", "/api/acessos", DONO, {"email": "estranho.v223@exemplo.com"})[0] == 201
    assert cli.chamar("GET", "/api/eu", LEITOR)[0] == 200
    assert cli.chamar("GET", "/api/eu", ESTRANHO)[0] == 200
    assert cli.chamar("GET", f"/api/carteiras/{cid}/risco-garantias", LEITOR)[0] == 200
    assert cli.chamar("GET", f"/api/carteiras/{cid}/risco-garantias", ESTRANHO)[0] == 403


def test_fgc_excesso_bruto_mesmo_quando_liquido_abaixo_do_teto(ambiente, monkeypatch):
    cli, repo, *_ = ambiente
    monkeypatch.setattr("main.hoje", lambda: date(2026, 1, 2))
    cid = nova_carteira(cli)
    base = f"/api/carteiras/{cid}"
    # 252 dias úteis. R$ 27 mil de rendimento bruto e R$ 4.725 de IR.
    apl = {"nome": "CDB fictício", "emissor": "Banco Exemplo", "tipo": "pre",
           "taxa_aa": 0.12, "valor": 225_000, "inicio": "2025-01-02", "vencimento": "2027-01-04"}
    assert cli.chamar("POST", f"{base}/registros/aplicacoes", DONO, apl)[0] == 201
    s, painel, *_ = cli.chamar("GET", f"{base}/painel", DONO)
    assert s == 200 and painel["valor_rf_hoje"] == 247_275

    # Uma projeção da versão anterior ainda pode estar em cache no mesmo dia.
    sv = cli.app.state.servicos
    carteira = repo.obter_carteira(cid)
    anterior = sv._ler_projecao(carteira)
    anterior["painel"]["renda_fixa"][0].pop("bruto_hoje", None)
    sv._salvar_projecao(carteira, anterior["versao_livro"], anterior["data_ref"], anterior["painel"])
    s, risco, *_ = cli.chamar("GET", f"{base}/risco-garantias", DONO)
    assert s == 200 and risco["valor_total"] == 247_275
    fgc = risco["garantia_fgc"]
    assert fgc["elegivel_c"] == 25_200_000
    assert fgc["garantia_bruta_c"] == 25_000_000
    assert fgc["excesso_grupo_c"] == 200_000
    assert risco["concentracao"]["emissores"][0]["acima_fgc"] == 2_000
    assert cli.chamar("GET", f"{base}/painel", DONO)[1]["renda_fixa"][0]["bruto_hoje"] == 252_000
    s, metas, *_ = cli.chamar("POST", f"{base}/rebalancear", DONO, {"aporte": 0})
    assert s == 200 and metas["situacao"]["total"] == 247_275
    assert metas["riscos"]["emissores"][0]["acima_fgc"] == 2_000


def test_rota_risco_garantias_carteira_vazia(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli, "Carteira Vazia Risco")
    s, j, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/risco-garantias", DONO)
    assert s == 200, j
    assert j["valor_total"] == 0.0
    assert j["metricas_carteira"]["dados_insuficientes"] is True
    assert j["metricas_carteira"]["volatilidade_anual"] is None
    assert j["garantia_fgc"]["elegivel"] == 0.0
    assert j["garantia_fgc"]["status_confirmacao"] == "NAO_CONFIRMADO"


@pytest.fixture(scope="module")
def demo_risco():
    if not shutil.which("node"):
        pytest.skip("Node necessário para executar a demonstração local")
    script = """
        import {ativarDemoLocal, chamarDemo, DEMO_ID} from './web/js/demo_local.js';
        ativarDemoLocal('2026-01-02');
        const base = '/api/carteiras/' + DEMO_ID;
        const adicionar = (nome, emissor, valor) => chamarDemo('POST', base + '/registros/aplicacoes',
            {json: {nome, emissor, valor, isento: true}});
        const ler = () => chamarDemo('GET', base + '/risco-garantias');
        const inicial = ler();
        for (const produto of ['Tesouro Selic', 'LIG', 'LF', 'Desconhecido'])
            adicionar(produto, 'Banco Exemplo', 1000);
        adicionar('LCI', 'Banco Pan', 150000);
        adicionar('LCA', 'BTG Pactual', 100000);
        const misto = ler();
        for (let i = 0; i < 4; i++) adicionar('LCI', 'Fictício ' + i, 250000);
        console.log(JSON.stringify([inicial, misto, ler()]));
    """
    return json.loads(subprocess.check_output(["node", "--input-type=module", "-e", script], cwd=RAIZ, timeout=15))


def test_demo_estresse_corresponde_ao_motor_em_centavos(demo_risco):
    for demo in demo_risco:
        motor = RG.analisar_risco_carteira([], [], [], demo["valor_total"])
        assert len(demo["estresse_anos_ruins"]) == len(motor["estresse_anos_ruins"]) == 3
        for local, real in zip(demo["estresse_anos_ruins"], motor["estresse_anos_ruins"], strict=True):
            for campo in ("id", "valor_base", "saldo_final", "retorno_acumulado", "drawdown_maximo",
                          "maior_queda", "volatilidade_anual"):
                assert local[campo] == real[campo], (local["id"], campo)


def test_demo_fgc_separa_inelegiveis_e_limita_por_grupo_e_teto_global(demo_risco):
    inicial, misto, global_ = [d["garantia_fgc"] for d in demo_risco]
    assert misto["inelegivel"] == 4_280
    assert misto["elegivel"] == pytest.approx(inicial["elegivel"] + 267_500)
    assert misto["excesso_grupo"] == 17_500
    assert misto["garantia_bruta"] == pytest.approx(inicial["garantia_bruta"] + 250_000)
    assert global_["garantia_bruta"] == 1_000_000
    assert global_["excesso_global"] == misto["garantia_bruta"]
    assert global_["status_confirmacao"] == "NAO_CONFIRMADO"


def test_inspecao_estatica_ui_risco_garantias():
    metas_js = (RAIZ / "web" / "js" / "telas" / "metas.js").read_text(encoding="utf-8")
    painel_js = (RAIZ / "web" / "js" / "telas" / "painel.js").read_text(encoding="utf-8")
    assert "cartaoRiscoGarantias" in metas_js
    assert "cartaoRiscoGarantias" in painel_js
    assert "NÃO CONFIRMADO" in metas_js
    assert "innerHTML" not in metas_js
