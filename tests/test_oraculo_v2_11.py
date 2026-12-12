"""V2-11: especificacao e testes de contrato fiscal para titular, instrumento estavel e bloqueio de lacunas.

Valida os vetores ficticios em oraculos/V2-11_oraculos.json contra api/calculos/consultor.py,
demonstrando o efeito fiscal da separacao por titular, preservacao de custo em troca de ticker
e sinalizacao de lacuna (venda sem historico de compra).
"""
from __future__ import annotations

import json
import sys
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "api" / "calculos"))

import consultor as A  # noqa: E402

ORACULO = json.loads((RAIZ / "oraculos" / "V2-11_oraculos.json").read_text(encoding="utf-8"))


def _cents(valor: float) -> int:
    return int((Decimal(str(valor)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def test_v2_11_decisao_pendente_marcelo_e_dados_ficticios():
    assert ORACULO["pacote"] == "V2-11"
    assert ORACULO["dados_ficticios"] is True
    dec = ORACULO["decisao_1_carteira_1_cpf"]
    assert dec["status"] == "PENDENTE_MARCELO"
    assert set(dec["opcoes"]) == {"A", "B_enxuta", "C", "D"}
    assert len(dec["perguntas_abertas"]) >= 3


def test_v2_11_separacao_por_titular_isencao_20k():
    caso = next(c for c in ORACULO["vetores_titular_fiscal"] if c["id"] == "F11-TIT-01")
    ops_misturadas = []
    for t in caso["titulares"]:
        ops = [
            {"data": "2026-01-05", "ticker": "FICT3", "classe": "acao", "tipo": "C",
             "qtd": 1, "preco": t["custo_c"] / 100, "custos": 0.0, "day_trade": 0},
            {"data": "2026-01-20", "ticker": "FICT3", "classe": "acao", "tipo": "V",
             "qtd": 1, "preco": t["venda_c"] / 100, "custos": 0.0, "day_trade": 0},
        ]
        rel = A.apurar_renda_variavel(ops)
        m = rel["meses"][0]
        assert _cents(m["ir_comum_swing"]) == t["esperado_ir_c"]
        assert _cents(m["isento_acoes"]) == t["esperado_isento_c"]
        ops_misturadas.extend(ops)
    # Prova o risco fiscal se dois CPFs forem apurados na mesma carteira
    rel_mist = A.apurar_renda_variavel(ops_misturadas)
    assert _cents(rel_mist["meses"][0]["ir_comum_swing"]) == caso["risco_se_misturar_cpfs"]["ir_indevido_c"]


def test_v2_11_separacao_por_titular_dividendos_50k():
    caso = next(c for c in ORACULO["vetores_titular_fiscal"] if c["id"] == "F11-TIT-02")
    provs_mist = []
    for t in caso["titulares"]:
        p = {"ticker": caso["pj_ficticia"], "tipo": "dividendo", "data_pagamento": "2026-01-15",
             "valor_por_cota": t["bruto_c"] / 100 / 1000, "qtd": 1000}
        ag = A.agenda_pagamentos([p], hoje=date(2026, 2, 1))
        ret = _cents(ag["por_mes"]["2026-01"]["bruto"]) - _cents(ag["por_mes"]["2026-01"]["liquido"])
        assert ret == t["esperado_retencao_c"]
        provs_mist.append(p)
    ag_mist = A.agenda_pagamentos(provs_mist, hoje=date(2026, 2, 1))
    ret_mist = _cents(ag_mist["por_mes"]["2026-01"]["bruto"]) - _cents(ag_mist["por_mes"]["2026-01"]["liquido"])
    assert ret_mist == caso["risco_se_misturar_cpfs"]["retencao_indevida_c"]


def test_v2_11_instrumento_estavel_e_bloqueio_venda_sem_compra():
    tkr = ORACULO["vetores_instrumento_estavel"][0]
    assert len(tkr["historico_tickers"]) == 2
    c = tkr["compra"]
    assert c["qtd"] * c["preco_c"] == tkr["esperado_apos_troca"]["custo_total_c"]

    blq = ORACULO["vetores_bloqueio_lacunas"][0]
    v = blq["venda"]
    rel = A.apurar_renda_variavel([
        {"data": v["data"], "ticker": v["ticker"], "classe": "acao", "tipo": "V",
         "qtd": v["qtd"], "preco": v["preco_c"] / 100, "custos": 0.0, "day_trade": 0}
    ])
    assert rel["meses"][0].get("incompleto") is blq["esperado"]["incompleto"]
    assert rel["pendencias"][0]["faltam"] == blq["esperado"]["faltam_qtd"]
