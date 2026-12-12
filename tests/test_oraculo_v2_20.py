"""V2-20: oraculos em centavos para proventos (anunciado x estimado, projecao 12m, concentracao e fontes).

Valida os vetores ficticios em oraculos/V2-20_oraculos.json contra api/calculos/consultor.py e verifica
as identidades matematicas de projecao 12 meses e concentracao com fontes obrigatorias.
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

ORACULO = json.loads((RAIZ / "oraculos" / "V2-20_oraculos.json").read_text(encoding="utf-8"))


def _cents(valor: float) -> int:
    return int((Decimal(str(valor)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def test_v2_20_agenda_estados_capital_e_aliquota_jcp_2026():
    assert ORACULO["pacote"] == "V2-20"
    assert ORACULO["dados_ficticios"] is True

    caso = ORACULO["casos_agenda"]
    entrada = [
        {k: it[k] for k in ("ticker", "tipo", "data_pagamento", "valor_por_cota", "qtd", "confirmado")}
        for it in caso["itens"]
    ]
    ag = A.agenda_pagamentos(entrada, hoje=date.fromisoformat(caso["hoje"]))

    # Confere cada item por (ticker, tipo, data_pagamento)
    por_chave = {(i["ticker"], i["tipo"], i["data_pagamento"]): i for i in ag["itens"]}
    for esp in caso["itens"]:
        obt = por_chave[(esp["ticker"], esp["tipo"], esp["data_pagamento"])]
        assert obt["status"] == esp["esperado_status"]
        assert obt["natureza"] == esp["esperado_natureza"]
        assert _cents(obt["liquido"]) == esp["esperado_liquido_c"]

    # Amortizacao (capital) nao entra nos totais mensais de renda
    for mes, esp_m in caso["esperado_renda_por_mes_c"].items():
        assert _cents(ag["por_mes"][mes]["bruto"]) == esp_m["bruto_c"]
        assert _cents(ag["por_mes"][mes]["liquido"]) == esp_m["liquido_c"]


def test_v2_20_projecao_12m_separacao_anunciado_estimado_e_concentracao():
    proj = ORACULO["projecao_12m_e_concentracao"]
    anunciado_c = 0
    estimado_c = 0
    por_ticker: dict[str, int] = {}

    for comp in proj["componentes"]:
        assert comp["fonte"] and comp["premissa"]
        bruto_12m = Decimal(comp["eventos_12m"] * comp["bruto_evento_c"])
        liq_12m = int((bruto_12m * (Decimal("1") - Decimal(str(comp["aliquota_ir"])))).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        assert liq_12m == comp["liquido_12m_c"]
        if comp["origem"] == "anunciado":
            anunciado_c += liq_12m
        else:
            estimado_c += liq_12m
        por_ticker[comp["ticker"]] = por_ticker.get(comp["ticker"], 0) + liq_12m

    assert anunciado_c == proj["esperado_anunciado_12m_c"]
    assert estimado_c == proj["esperado_estimado_12m_c"]
    total_c = anunciado_c + estimado_c
    assert total_c == proj["esperado_total_12m_c"]

    top_ticker, top_val = max(por_ticker.items(), key=lambda kv: kv[1])
    pct = (Decimal(top_val) * Decimal("100") / Decimal(total_c)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    assert top_ticker == proj["esperado_maior_concentracao"]["ticker"]
    assert str(pct) == proj["esperado_maior_concentracao"]["participacao_pct_2c"]
