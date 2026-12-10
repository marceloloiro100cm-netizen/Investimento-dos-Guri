"""Item 2.8 do plano V2: custódia sobre o saldo (M11), taxa equivalente pelo resgate líquido (M12) e
PGBL/VGBL por lote de aporte (M14), do Plano Diretor V2."""
import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api", "calculos"))
import calc as C  # noqa: E402
import consultor as A  # noqa: E402
from test_auditoria_qa import DONO  # noqa: E402


# --- M11: custódia cobrada sobre o saldo, não sobre o valor aplicado --------------------------
def test_custodia_incide_sobre_o_saldo():
    ini, fim = date(2026, 1, 2), date(2031, 1, 2)
    sem = A.simular_renda_fixa(10_000, ini, fim, tipo="pre", taxa_pre_aa=0.12)
    com = A.simular_renda_fixa(10_000, ini, fim, tipo="pre", taxa_pre_aa=0.12, custodia_aa=0.002)
    anos = sem.dias_uteis / 252
    assert com.bruto == pytest.approx(sem.bruto / 1.002 ** anos, rel=1e-9)
    assert com.custodia == pytest.approx(sem.bruto - com.bruto, rel=1e-9)
    # sobre o saldo custa mais do que sobre o principal, que era a conta antiga
    assert com.custodia > 10_000 * (1.002 ** anos - 1)


# --- M12: taxa equivalente pelo resgate líquido, com juros compostos --------------------------
def liquido_tributado(taxa_aa, dias):
    t = dias / 365
    return 1 + ((1 + taxa_aa) ** t - 1) * (1 - A.aliquota_ir_renda_fixa(dias))


def test_equivalente_em_taxa_ao_ano_empata_o_resgate():
    eq = A.taxa_equivalente_tributada(10, 400, unidade="aa")
    assert liquido_tributado(eq / 100, 400) == pytest.approx(1.10 ** (400 / 365), rel=1e-12)
    assert eq != pytest.approx(10 / 0.825, rel=1e-4)  # não é mais a divisão simples


def test_equivalente_em_percentual_do_cdi_empata_o_resgate():
    cdi = 0.1365
    eq = A.taxa_equivalente_tributada(92, 400, unidade="cdi", cdi_aa=cdi)
    du, cdi_du = 400 * 252 / 365, A.aa_para_du(cdi)
    isento = (1 + cdi_du * 0.92) ** du
    tributado = 1 + ((1 + cdi_du * eq / 100) ** du - 1) * (1 - A.aliquota_ir_renda_fixa(400))
    assert tributado == pytest.approx(isento, rel=1e-12)


def test_calculadora_de_equivalencia_aceita_a_unidade(ambiente):
    cli, *_ = ambiente
    s, j, _, _ = cli.chamar("POST", "/api/calculadoras/equivalencia", DONO, {"taxa_isenta": 92, "dias": 400, "unidade": "cdi"})
    assert s == 200, j
    assert "% do CDI" in j["Taxa tributada equivalente"]


# --- M14: PGBL x VGBL com a alíquota de cada lote de aporte -----------------------------------
def esperado_vgbl(aporte, anos, r):
    total = 0.0
    for k in range(1, anos + 1):  # aporte no fim de cada ano; o lote k fica anos - k anos aplicado
        idade = anos - k
        valor = aporte * (1 + r) ** idade
        total += valor - (valor - aporte) * A.aliquota_previdencia_regressiva(idade)
    return total


def test_vgbl_tributa_cada_lote_pela_propria_idade():
    r = C.pgbl_vs_vgbl(200_000, 24_000, 15, 0.08)
    assert r["vgbl_liquido"] == pytest.approx(esperado_vgbl(24_000, 15, 0.08), rel=1e-12)


def test_pgbl_lote_recente_paga_aliquota_alta():
    """Antes, todos os lotes saíam a 10% (prazo total de 15 anos). O último aporte tem 0 ano e paga 35%."""
    r = C.pgbl_vs_vgbl(200_000, 24_000, 15, 0.08)
    assert r["aliquota_efetiva_resgate"] > 0.10


def test_regime_progressivo_continua_com_aliquota_unica():
    r = C.pgbl_vs_vgbl(200_000, 24_000, 15, 0.08, regime="progressivo")
    assert r["aliquota_efetiva_resgate"] == pytest.approx(0.15)
