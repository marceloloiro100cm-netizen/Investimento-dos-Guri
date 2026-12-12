"""V2-13: oraculos e testes de contrato para conciliacao B3 x nota, checkpoints e rejeitados.

Valida os vetores ficticios em oraculos/V2-13_oraculos.json contra api/importadores/formatos.py,
a conciliacao transacional da API e o motor fiscal api/calculos/consultor.py.
"""
from __future__ import annotations

import json
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ / "api"))
sys.path.insert(0, str(RAIZ / "api" / "calculos"))

import consultor as A  # noqa: E402
from importadores.formatos import b3_negociacao, nota_corretagem  # noqa: E402
from test_auditoria_qa import DONO, HASH_A, HASH_B, importar, nova_carteira, registros  # noqa: E402

ORACULO = json.loads((RAIZ / "oraculos" / "V2-13_oraculos.json").read_text(encoding="utf-8"))


def _cents(valor: float) -> int:
    return int((Decimal(str(valor)) * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def test_v2_13_metadados_e_contrato_rejeitados():
    assert ORACULO["pacote"] == "V2-13"
    assert ORACULO["dados_ficticios"] is True
    assert {"titular_id", "corretora_id", "data_pregao"} <= set(ORACULO["chave_conciliacao_alvo"])
    assert ORACULO["pendencias_producao"]


def test_v2_13_b3_negociacao_rejeitados_e_derivativos_fora():
    caso = ORACULO["casos_rejeitados"][0]
    linhas = [
        ["Data do Negócio", "Tipo de Movimentação", "Mercado", "Código de Negociação", "Quantidade", "Preço", "Valor"],
        ["10/03/2026", "Compra", "Mercado à Vista", "FICT3", "100", "20,00", "2.000,00"],
        ["10/03/2026", "Compra", "Opção de Compra", "FICTZ20", "100", "1,50", "150,00"],
        ["10/03/2026", "Compra", "Mercado à Vista", "FICT4", "", "15,00", "0,00"],
    ]
    res = b3_negociacao(linhas)
    assert res is not None
    assert len(res["registros"]) == caso["esperado_validos"]
    assert len(res["revisar"]) == caso["esperado_revisar"]
    assert any("opções" in a.lower() for a in res["avisos"]) is caso["esperado_aviso_derivativos"]


def test_v2_13_conciliacao_b3_x_nota_e_rollback_preservam_custo_exato(ambiente):
    c1 = next(c for c in ORACULO["casos_conciliacao"] if c["id"] == "F13-CONC-01")
    chk = next(c for c in ORACULO["casos_conciliacao"] if c["id"] == "F13-CHK-01")
    cli, *_ = ambiente
    cid = nova_carteira(cli)

    base_mov = {
        "data": c1["data"], "ticker": c1["ticker"], "classe": "acao",
        "tipo": c1["tipo"], "qtd": c1["qtd"], "preco": c1["preco_c"] / 100,
        "custos": c1["custos_b3_c"] / 100, "day_trade": 0,
    }
    assert importar(cli, cid, HASH_A, [base_mov])[0] == 201

    nota_mov = {**base_mov, "custos": c1["custos_nota_c"] / 100}
    s, j, _, _ = cli.chamar(
        "POST", f"/api/carteiras/{cid}/importacoes", DONO,
        {"nome_arquivo": "nota_ficticia.pdf", "hash": HASH_B, "formato": "nota_corretagem",
         "movimentacoes": [nota_mov], "proventos": []},
    )
    assert s == 201, j
    assert j["custos_completados"] == c1["esperado"]["custos_completados"]
    assert j["repetidos"]["movimentacoes"] == c1["esperado"]["duplicados"]

    regs = registros(cli, cid, "movimentacoes")
    assert len(regs) == c1["esperado"]["qtd_registros"]
    rel = A.apurar_renda_variavel(regs)
    assert _cents(rel["posicoes"][c1["ticker"]]["custo_total"]) == c1["esperado"]["custo_total_c"]

    # Desfazer nota restaura exatamente o estado anterior (checkpoint)
    assert cli.chamar("DELETE", f"/api/carteiras/{cid}/importacoes/{j['id']}", DONO)[0] == 200
    regs_pos = registros(cli, cid, "movimentacoes")
    assert len(regs_pos) == chk["esperado_apos_desfazer"]["qtd_registros"]
    assert _cents(regs_pos[0]["custos"]) == chk["esperado_apos_desfazer"]["custos_c"]
    rel_pos = A.apurar_renda_variavel(regs_pos)
    assert _cents(rel_pos["posicoes"][c1["ticker"]]["custo_total"]) == chk["esperado_apos_desfazer"]["custo_total_c"]


def test_v2_13_nota_sinacor_rateio_custos_ficticios():
    pagina = "\n".join([
        "CORRETORA FICTICIA S.A.",
        "Data pregão 10/03/2026",
        "1-BOVESPA C VISTA FICT3 ON 100 20,00 2.000,00 D",
        "1-BOVESPA C VISTA FICT4 PN 100 20,00 2.000,00 D",
        "Taxa de liquidação 1,20 D",
        "Emolumentos 0,80 D",
    ])
    res = nota_corretagem([pagina])
    assert res is not None
    assert len(res["registros"]) == 2
    assert sum(_cents(r["custos"]) for r in res["registros"]) == 200
