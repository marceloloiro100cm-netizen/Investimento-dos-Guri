"""V2-16: checagem independente de oraculos em centavos (renda fixa, IOF, previdencia, equivalencia e CET).

Le os vetores calculados por fora em oraculos/V2-16_oraculos.json, valida suas identidades matematicas
independentes e confere o motor atual (api/calculos/consultor.py, calc.py e calculadoras.py).
Somente dados ficticios. Nao substitui homologacao contabil humana.
"""
from __future__ import annotations

import json
import os
import sys
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "api"))
sys.path.insert(0, str(RAIZ / "api" / "calculos"))

import calc as C  # noqa: E402
import calculadoras as CAL  # noqa: E402
import consultor as A  # noqa: E402

ORACULO_PATH = RAIZ / "oraculos" / "V2-16_oraculos.json"
ORACULO = json.loads(ORACULO_PATH.read_text(encoding="utf-8"))


def _cents(valor_reais: float) -> int:
    return int((Decimal(str(valor_reais)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def test_metadados_oraculo_v2_16():
    assert ORACULO["pacote"] == "V2-16"
    assert ORACULO["dados_ficticios"] is True
    assert ORACULO["status_homologacao"] == "PROVISORIO_AGUARDANDO_HOMOLOGACAO_CONTABIL"
    assert "definitivo" not in ORACULO["aviso"].lower()
    for chave in ("RF_REGRESSIVO", "IOF_REGRESSIVO", "PREVIDENCIA_REGRESSIVA", "CET_REGULAMENTAR"):
        assert ORACULO["fontes_oficiais"][chave]["estado"] == "PRIM"
        assert ORACULO["fontes_oficiais"][chave]["url"].startswith("https://")
    assert ORACULO["nao_confirmado"]


@pytest.mark.parametrize("caso", ORACULO["renda_fixa_regressiva"], ids=lambda c: c["id"])
def test_oraculo_v2_16_renda_fixa_regressiva(caso):
    aliq = A.aliquota_ir_renda_fixa(caso["dias"])
    assert aliq == pytest.approx(caso["aliquota"], abs=1e-12)
    rend = Decimal(caso["rendimento_c"])
    ir_esp = int((max(rend, Decimal(0)) * Decimal(str(aliq))).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    assert ir_esp == caso["ir_c"]
    assert int(rend) - ir_esp == caso["liquido_c"]


@pytest.mark.parametrize("caso", ORACULO["iof_regressivo"], ids=lambda c: c["id"])
def test_oraculo_v2_16_iof_regressivo(caso):
    aliq = A.aliquota_iof(caso["dias"])
    assert aliq == pytest.approx(caso["aliquota"], abs=1e-12)
    iof_c = int((Decimal(caso["rendimento_c"]) * Decimal(str(aliq))).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    assert iof_c == caso["iof_c"]


@pytest.mark.parametrize("caso", ORACULO["previdencia_regressiva"]["fronteiras"], ids=lambda c: c["id"])
def test_oraculo_v2_16_previdencia_fronteiras(caso):
    assert A.aliquota_previdencia_regressiva(caso["anos"]) == pytest.approx(caso["aliquota"], abs=1e-12)


@pytest.mark.parametrize("caso", ORACULO["previdencia_regressiva"]["casos"], ids=lambda c: c["id"])
def test_oraculo_v2_16_previdencia_pgbl_vgbl(caso):
    res = C.previdencia_valor_liquido(
        aporte=caso["aporte_c"] / 100,
        anos=caso["anos"],
        retorno_bruto_aa=caso["retorno_aa"],
        carregamento=0.0,
        taxa_adm=0.0,
        plano=caso["plano"],
        regime="regressivo",
    )
    assert res["aliquota"] == pytest.approx(caso["aliquota"], abs=1e-12)
    assert _cents(res["saldo_bruto"]) == caso["saldo_c"]
    assert _cents(res["base_ir"]) == caso["base_ir_c"]
    assert _cents(res["ir"]) == caso["ir_c"]
    assert _cents(res["liquido"]) == caso["liquido_c"]


@pytest.mark.parametrize("caso", ORACULO["equivalencia_taxas"], ids=lambda c: c["id"])
def test_oraculo_v2_16_equivalencia_taxas(caso):
    tipo = caso["tipo"]
    e = caso["entrada"]
    if tipo == "aa_para_am":
        obt = A.aa_para_am(e["taxa_aa"])
        assert obt == pytest.approx(caso["esperado"], abs=caso["tol"])
        assert (1 + obt) ** 12 - 1 == pytest.approx(e["taxa_aa"], abs=1e-10)
    elif tipo == "am_para_aa":
        assert A.am_para_aa(e["taxa_am"]) == pytest.approx(caso["esperado"], abs=caso["tol"])
    elif tipo == "aa_para_du":
        obt = A.aa_para_du(e["taxa_aa"])
        assert obt == pytest.approx(caso["esperado"], abs=caso["tol"])
        assert (1 + obt) ** 252 - 1 == pytest.approx(e["taxa_aa"], abs=1e-10)
    elif tipo == "taxa_real":
        assert A.taxa_real(e["nominal"], e["inflacao"]) == pytest.approx(caso["esperado"], abs=caso["tol"])
    elif tipo == "cdb_equiv_aa":
        obt = A.taxa_equivalente_tributada(e["taxa_isenta_pct"], e["dias"], unidade="aa")
        assert obt == pytest.approx(caso["esperado_pct"], abs=caso["tol"])
        # Contra-prova: resgate liquido composto do CDB empata com o isento
        t = e["dias"] / 365
        ir = A.aliquota_ir_renda_fixa(e["dias"])
        f_isento = (1 + e["taxa_isenta_pct"] / 100) ** t
        f_cdb_liq = 1 + ((1 + obt / 100) ** t - 1) * (1 - ir)
        assert f_cdb_liq == pytest.approx(f_isento, rel=1e-12)
    elif tipo == "cdb_equiv_cdi":
        obt = A.taxa_equivalente_tributada(e["taxa_isenta_pct"], e["dias"], unidade="cdi", cdi_aa=e["cdi_aa"])
        assert obt == pytest.approx(caso["esperado_pct"], abs=caso["tol"])
    else:
        pytest.fail(f"tipo desconhecido: {tipo}")


@pytest.mark.parametrize("caso", ORACULO["cet"], ids=lambda c: c["id"])
def test_oraculo_v2_16_cet_periodico_e_cmn_4881(caso):
    # 1) Equacao regulamentar Res. CMN 4.881/2020 art. 4o (dias corridos / 365)
    d0 = date.fromisoformat(caso["data_liberacao"])
    vp_cmn = 0.0
    for p in caso["parcelas"]:
        dias = (date.fromisoformat(p["data"]) - d0).days
        assert dias == p["dias"]
        vp_cmn += p["valor_c"] / (1 + caso["cet_cmn_4881_aa"]) ** (dias / 365)
    assert vp_cmn == pytest.approx(caso["fc0_c"], abs=1e-4)

    # 2) Funcao atual calc.cet() (taxa periodica mensal anualizada em 12 meses)
    parcelas_reais = [p["valor_c"] / 100 for p in caso["parcelas"]]
    res = C.cet(caso["valor_liberado_c"] / 100, parcelas_reais, custos_iniciais=caso["custos_iniciais_c"] / 100)
    assert res["cet_am"] == pytest.approx(caso["cet_periodico_am"], abs=caso["tol"])
    assert res["cet_aa"] == pytest.approx(caso["cet_periodico_aa"], abs=caso["tol"])


def test_oraculo_v2_16_contrato_moeda_percentual_e_memoria_calculadora():
    casos = ORACULO["contrato_moeda_percentual"]["casos"]
    assert any(not c["valido"] and c["campo"] == "moeda" for c in casos)
    assert any(not c["valido"] and c["campo"] == "percentual" for c in casos)
    # Verifica memoria de calculo da calculadora de equivalencia com dados ficticios
    mem = CAL.memoria("equivalencia", {"taxa_isenta": 9.0, "unidade": "aa", "dias": 400})
    assert mem["resultado"]["Alíquota de IR no prazo"] == "17,5%"
    assert mem["resultado"]["Taxa tributada equivalente"] == "10,90 % ao ano"
