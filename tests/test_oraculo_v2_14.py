"""V2-14: oraculos em centavos para precisao Decimal, day trade por corretora, IRRF separado e eventos.

Valida as identidades exatas em Decimal do arquivo oraculos/V2-14_oraculos.json e confere o motor
atual (api/calculos/consultor.py) nos casos suportados hoje. Somente dados ficticios.
"""
from __future__ import annotations

import json
import math
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "api" / "calculos"))

import consultor as A  # noqa: E402

ORACULO = json.loads((RAIZ / "oraculos" / "V2-14_oraculos.json").read_text(encoding="utf-8"))


def _cents(valor: float) -> int:
    return int((Decimal(str(valor)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _op(data: str, tipo: str, qtd: float = 0, preco: float = 0.0, ticker: str = "FICT3", **extra):
    return {"data": data, "ticker": ticker, "classe": "acao", "tipo": tipo,
            "qtd": qtd, "preco": preco, "custos": 0.0, "day_trade": 0, **extra}


def test_v2_14_precisao_decimal_e_invariantes():
    assert ORACULO["pacote"] == "V2-14"
    assert ORACULO["dados_ficticios"] is True
    assert ORACULO["fontes_oficiais"]["DAY_TRADE_CORRETORA"]["estado"] == "PRIM"

    c1 = next(c for c in ORACULO["precisao_decimal"] if c["id"] == "F14-DEC-01")
    soma_c = sum(int((Decimal(p) * 100).to_integral_exact()) for p in c1["parcelas_reais"])
    assert soma_c == c1["esperado_c"]

    c2 = next(c for c in ORACULO["precisao_decimal"] if c["id"] == "F14-DEC-02")
    custo_total_c = c2["custo_inicial_c"] + c2["bonif_qtd"] * c2["bonif_custo_unit_c"]
    qtd_total = c2["qtd_inicial"] + c2["bonif_qtd"]
    pm_reais = (Decimal(custo_total_c) / Decimal(100) / Decimal(qtd_total)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
    assert custo_total_c == c2["esperado_custo_total_c"]
    assert qtd_total == c2["esperado_qtd"]
    assert str(pm_reais) == c2["esperado_pm_4c"]

    c3 = next(c for c in ORACULO["precisao_decimal"] if c["id"] == "F14-DEC-03")
    for bruto in c3["entradas_invalidas"]:
        assert not math.isfinite(float(bruto))


def test_v2_14_day_trade_mesma_corretora_e_contrato_duas_corretoras():
    c1 = next(c for c in ORACULO["day_trade"] if c["id"] == "F14-DT-01")
    rel = A.apurar_renda_variavel([
        _op(c1["estoque_anterior"]["data"], "C", c1["estoque_anterior"]["qtd"], c1["estoque_anterior"]["preco_c"] / 100),
        _op(c1["compra_dia"]["data"], "C", c1["compra_dia"]["qtd"], c1["compra_dia"]["preco_c"] / 100),
        _op(c1["venda_dia"]["data"], "V", c1["venda_dia"]["qtd"], c1["venda_dia"]["preco_c"] / 100),
    ])
    mes = next(m for m in rel["meses"] if m["mes"] == "2026-03")
    esp = c1["esperado"]
    assert _cents(mes["base_comum_day"]) == esp["ganho_c"]
    assert _cents(mes["ir_comum_day"]) == esp["ir_bruto_c"]
    assert _cents(mes["irrf_abatido"]) == esp["irrf_day_c"]
    assert _cents(mes["darf"]) == esp["darf_c"]
    assert rel["posicoes"]["FICT3"]["qtd"] == esp["estoque_final_qtd"]
    assert _cents(rel["posicoes"]["FICT3"]["custo_total"]) == esp["estoque_final_custo_c"]

    # Contrato F14-DT-02: corretoras distintas nao pareiam day trade (aguarda campo corretora no motor)
    c2 = next(c for c in ORACULO["day_trade"] if c["id"] == "F14-DT-02")
    assert c2["corretora_compra"] != c2["corretora_venda"]
    assert c2["esperado_com_corretora"]["tipo_apuracao"] == "swing_trade"


def test_v2_14_fronteira_20k_irrf_separado_e_virada_ano():
    sw1 = next(c for c in ORACULO["swing_e_irrf"] if c["id"] == "F14-SW-01")
    r1 = A.apurar_renda_variavel([
        _op("2026-01-05", "C", 1, sw1["custo_c"] / 100),
        _op("2026-01-20", "V", 1, sw1["venda_c"] / 100),
    ])
    m1 = r1["meses"][0]
    assert _cents(m1["isento_acoes"]) == sw1["esperado_isento_c"]
    assert _cents(m1["ir_comum_swing"]) == sw1["esperado_ir_c"]

    sw2 = next(c for c in ORACULO["swing_e_irrf"] if c["id"] == "F14-SW-02")
    r2 = A.apurar_renda_variavel([
        _op("2026-02-05", "C", 1, sw2["custo_c"] / 100),
        _op("2026-02-20", "V", 1, sw2["venda_c"] / 100),
    ])
    m2 = r2["meses"][0]
    assert _cents(m2["base_comum_swing"]) == sw2["esperado_ganho_c"]
    assert _cents(m2["ir_comum_swing"]) == sw2["esperado_ir_bruto_c"]
    assert _cents(m2["irrf_abatido"]) == sw2["esperado_irrf_swing_c"]
    assert _cents(m2["darf"]) == sw2["esperado_darf_c"]

    # Virada de ano zera saldo de IRRF nao utilizado do ano anterior
    r3 = A.apurar_renda_variavel([
        _op("2025-12-01", "C", 100, 100.0),
        _op("2025-12-10", "V", 100, 110.0),  # venda R$ 11.000 isenta, gera IRRF R$ 0,55 em 2025
        _op("2026-01-05", "C", 1, 10_000.0),
        _op("2026-01-20", "V", 1, 30_000.0),  # venda R$ 30.000 em 2026, IRRF proprio = R$ 1,50
    ])
    m_2026 = next(m for m in r3["meses"] if m["mes"] == "2026-01")
    assert _cents(m_2026["irrf_abatido"]) == 150  # nao carrega os R$ 0,55 de 2025


@pytest.mark.parametrize("ev", ORACULO["eventos_societarios"], ids=lambda c: c["id"])
def test_v2_14_eventos_societarios(ev):
    ops = [_op("2026-01-05", "C", ev["qtd_antes"], (ev["custo_antes_c"] / 100) / ev["qtd_antes"])]
    if ev["tipo"] in ("D", "G"):
        ops.append(_op("2026-01-10", ev["tipo"], fator=ev["fator"]))
    elif ev["tipo"] == "B":
        ops.append(_op("2026-01-10", "B", ev["qtd_bonif"], ev["custo_unit_bonif_c"] / 100))
    elif ev["tipo"] == "R":
        ops.append(_op("2026-01-10", "R", valor=ev["capital_devolvido_c"] / 100))
    rel = A.apurar_renda_variavel(ops)
    pos = rel["posicoes"]["FICT3"]
    assert pos["qtd"] == pytest.approx(ev["qtd_depois"], abs=1e-9)
    assert _cents(pos["custo_total"]) == ev["custo_depois_c"]
