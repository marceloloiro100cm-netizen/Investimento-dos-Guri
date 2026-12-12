"""V2-15: testes do catalogo fiscal versionado, calendario 2026 e vetores de vigencia por fato gerador.

Confere integridade do catalogo oraculos/V2-15_catalogo_fiscal.json, existencia do dossie contabil
provisorio e aderencia do motor atual (api/calculos/consultor.py) aos vetores de vigencia e fronteira.
Somente dados ficticios. Nao substitui homologacao contabil humana.
"""
from __future__ import annotations

import json
import sys
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "api" / "calculos"))

import consultor as A  # noqa: E402

CATALOGO = json.loads((RAIZ / "oraculos" / "V2-15_catalogo_fiscal.json").read_text(encoding="utf-8"))
DOSSIE = (RAIZ / "docs" / "DOSSIE_HOMOLOGACAO_CONTABIL.md").read_text(encoding="utf-8")


def _cents(valor: float) -> int:
    return int((Decimal(str(valor)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def test_catalogo_v2_15_provisorio_e_rastreavel():
    assert CATALOGO["pacote"] == "V2-15"
    assert CATALOGO["dados_ficticios"] is True
    assert CATALOGO["status_homologacao"] == "PROVISORIO_AGUARDANDO_HOMOLOGACAO_CONTABIL"
    assert CATALOGO["mp_1303_2025"]["vigente"] is False
    assert CATALOGO["mp_1303_2025"]["encerramento"] == "2025-10-08"
    assert "PROVISÓRIO — AGUARDANDO HOMOLOGAÇÃO CONTÁBIL HUMANA" in DOSSIE
    for regra in CATALOGO["regras"]:
        assert regra["url"].startswith("https://")
        assert regra["estado"] in ("PRIM", "PRIM*", "NAO_CONFIRMADO")
    assert CATALOGO["nao_confirmado"]


def test_v2_15_fronteiras_renda_fixa_e_iof():
    regra_rf = next(r for r in CATALOGO["regras"] if r["id"] == "RF-01")
    for lim, aliq in [(180, 0.225), (181, 0.20), (360, 0.20), (361, 0.175), (720, 0.175), (721, 0.15)]:
        assert A.aliquota_ir_renda_fixa(lim) == pytest.approx(aliq)
    assert len(regra_rf["faixas_dias"]) == 4
    assert A.aliquota_iof(1) == 0.96
    assert A.aliquota_iof(29) == 0.03
    assert A.aliquota_iof(30) == 0.0


def test_v2_15_vigencia_jcp_virada_2025_2026():
    v25 = next(v for v in CATALOGO["vetores_vigencia"] if v["id"] == "F-2025-001")
    v26 = next(v for v in CATALOGO["vetores_vigencia"] if v["id"] == "F-2026-001")
    d25 = date.fromisoformat(v25["pagamento"])
    d26 = date.fromisoformat(v26["pagamento"])
    assert A.aliquota_jcp(d25) == pytest.approx(v25["aliquota"])
    assert A.aliquota_jcp(d26) == pytest.approx(v26["aliquota"])
    assert _cents(A.liquido_provento("jcp", v25["bruto_c"] / 100, d25)) == v25["liquido_c"]
    assert _cents(A.liquido_provento("jcp", v26["bruto_c"] / 100, d26)) == v26["liquido_c"]


def test_v2_15_retencao_dividendos_50k_e_multiplos_pagamentos():
    assert _cents(A.retencao_dividendos_mes(50_000.00)) == 0
    assert _cents(A.retencao_dividendos_mes(60_000.00)) == 600_000
    # Dois pagamentos da mesma PJ ficticia no mesmo mes somando R$ 60 mil -> 10% sobre o total
    ag = A.agenda_pagamentos(
        [
            {"ticker": "FICA4", "tipo": "dividendo", "data_pagamento": "2026-01-05", "valor_por_cota": 30.0, "qtd": 1000},
            {"ticker": "FICA4", "tipo": "dividendo", "data_pagamento": "2026-01-20", "valor_por_cota": 30.0, "qtd": 1000},
            {"ticker": "FICB4", "tipo": "dividendo", "data_pagamento": "2026-01-20", "valor_por_cota": 30.0, "qtd": 1000},
        ],
        hoje=date(2026, 2, 1),
    )
    assert _cents(ag["por_mes"]["2026-01"]["bruto"]) == 9_000_000
    # FICA4 tem retencao de 600.000 c; FICB4 (outra PJ, R$ 30 mil) tem retencao 0
    assert _cents(ag["por_mes"]["2026-01"]["liquido"]) == 8_400_000


def test_v2_15_calendario_2026_e_vencimentos_darf():
    cal = CATALOGO["calendario_2026"]
    esperados = {date.fromisoformat(d) for d in cal["feriados_nacionais_e_anbima"]}
    assert A.feriados(2026) == esperados
    assert date(2026, 11, 20) in A.feriados(2026)  # Lei 14.759/2023
    for caso in cal["vencimentos_darf_referencia"]:
        assert A.vencimento_darf(caso["ano"], caso["mes"]).isoformat() == caso["vencimento"]
