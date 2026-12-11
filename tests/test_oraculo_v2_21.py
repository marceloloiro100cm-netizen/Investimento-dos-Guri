"""V2-21: oraculos em centavos para relatorio anual por titular, checklist e simulacao de venda.

Valida os vetores ficticios em oraculos/V2-21_oraculos.json contra api/calculos/consultor.py,
cobrindo custo historico em 31/12, prejuizo a compensar e simulacao pre-operacao sem mutacao.
"""
from __future__ import annotations

import json
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "api" / "calculos"))

import consultor as A  # noqa: E402

ORACULO = json.loads((RAIZ / "oraculos" / "V2-21_oraculos.json").read_text(encoding="utf-8"))


def _cents(valor: float) -> int:
    return int((Decimal(str(valor)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def test_v2_21_metadados_avisos_e_checklist():
    assert ORACULO["pacote"] == "V2-21"
    assert ORACULO["dados_ficticios"] is True
    assert ORACULO["relatorio_auxiliar_provisorio"] is True
    assert ORACULO["nao_emite_darf_nem_substitui_contador"] is True
    assert len(ORACULO["checklist_irpf_anual"]) >= 5


def test_v2_21_relatorio_anual_custo_historico_31_12_e_prejuizo():
    anual = ORACULO["relatorio_anual_ficticio"]
    rel = A.apurar_renda_variavel(anual["operacoes"])
    esp = anual["esperado_31_12"]
    pos = rel["posicoes"][esp["ticker"]]
    assert pos["qtd"] == esp["qtd"]
    # Custo de 200 acoes = 3000 + 10 = 3010 -> metade vendida (1505) -> sobra 1505,00 (150.500 c)
    assert _cents(pos["custo_total"]) == esp["custo_total_c"]
    # Venda liquida 1200 - 5 = 1195 menos custo 1505 = prejuizo de 310,00 (31.000 c)
    mes = rel["meses"][-1]
    assert _cents(mes["prejuizo_a_compensar"]["comum_swing"]) == esp["prejuizo_comum_swing_c"]


def test_v2_21_simulacao_de_venda_fronteira_20k_e_day_trade():
    sim = ORACULO["simulacoes_venda"]
    base = list(sim["operacoes_base"])
    saldos = {"prejuizo": {"comum_swing": sim["prejuizo_inicial_comum_swing_c"] / 100}}

    c1 = next(c for c in sim["casos"] if c["id"] == "F21-SIM-01")
    r1 = A.apurar_renda_variavel(base + [c1["venda_simulada"]], saldos=saldos)
    m1 = next(m for m in r1["meses"] if m["mes"] == sim["contexto_mes"])
    assert _cents(m1["isento_acoes"]) == c1["esperado"]["isento_acoes_c"]
    assert _cents(m1["base_comum_swing"]) == c1["esperado"]["base_comum_swing_c"]
    assert _cents(m1["ir_comum_swing"]) == c1["esperado"]["ir_comum_swing_c"]
    assert _cents(m1["darf"]) == c1["esperado"]["darf_c"]
    assert _cents(m1["prejuizo_a_compensar"]["comum_swing"]) == c1["esperado"]["prejuizo_restante_c"]

    c2 = next(c for c in sim["casos"] if c["id"] == "F21-SIM-02")
    r2 = A.apurar_renda_variavel(base + [c2["venda_simulada"]], saldos=saldos)
    m2 = next(m for m in r2["meses"] if m["mes"] == sim["contexto_mes"])
    assert _cents(m2["isento_acoes"]) == c2["esperado"]["isento_acoes_c"]
    assert _cents(m2["base_comum_swing"]) == c2["esperado"]["base_comum_swing_c"]
    assert _cents(m2["ir_comum_swing"]) == c2["esperado"]["ir_comum_swing_c"]
    assert _cents(m2["irrf_abatido"]) == c2["esperado"]["irrf_abatido_c"]
    assert _cents(m2["darf"]) == c2["esperado"]["darf_c"]
    assert _cents(m2["prejuizo_a_compensar"]["comum_swing"]) == c2["esperado"]["prejuizo_restante_c"]

    c3 = next(c for c in sim["casos"] if c["id"] == "F21-SIM-03")
    r3 = A.apurar_renda_variavel([c3["compra_mesmo_dia"], c3["venda_simulada"]])
    m3 = next(m for m in r3["meses"] if m["mes"] == sim["contexto_mes"])
    assert _cents(m3["base_comum_day"]) == c3["esperado"]["base_comum_day_c"]
    assert _cents(m3["ir_comum_day"]) == c3["esperado"]["ir_comum_day_c"]
    assert _cents(m3["irrf_abatido"]) == c3["esperado"]["irrf_abatido_c"]
    assert _cents(m3["darf"]) == c3["esperado"]["darf_c"]
