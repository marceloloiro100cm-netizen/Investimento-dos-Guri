"""V2-04: propriedades (Hypothesis) dos cálculos centrais de api/calculos/consultor.py.

Cada teste afirma algo que vale para QUALQUER entrada do intervalo, não só para casos escolhidos.
Sem Hypothesis instalado (o job de testes obrigatório instala só o pytest), os testes são pulados;
elas rodam no workflow cobertura.yml. Execução determinística (derandomize) e sem banco local.
"""
import math
import os
import sys

import pytest

pytest.importorskip("hypothesis")
from hypothesis import given, settings  # noqa: E402
from hypothesis import strategies as st  # noqa: E402

AQUI = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api", "calculos")
sys.path.insert(0, AQUI)
import consultor as A  # noqa: E402

PROP = settings(max_examples=200, deadline=None, derandomize=True, database=None)


@PROP
@given(st.floats(min_value=-0.5, max_value=5.0))
def test_taxa_anual_mensal_e_diaria_ida_e_volta(taxa_aa):
    """Converter ao ano -> mês -> ano (e ao ano -> dia útil -> ano, base 252) devolve a taxa original."""
    assert math.isclose(A.am_para_aa(A.aa_para_am(taxa_aa)), taxa_aa, rel_tol=1e-9, abs_tol=1e-12)
    assert math.isclose((1 + A.aa_para_du(taxa_aa)) ** 252, 1 + taxa_aa, rel_tol=1e-9)


@PROP
@given(
    meta=st.floats(min_value=1, max_value=1e7),
    inicial=st.floats(min_value=0, max_value=1e6),
    taxa_aa=st.one_of(st.just(0.0), st.floats(min_value=0.001, max_value=0.5)),
    meses=st.integers(min_value=1, max_value=360),
)
def test_aporte_necessario_fecha_a_meta(meta, inicial, taxa_aa, meses):
    """Aplicar o aporte calculado na simulação chega à meta; se o valor inicial já basta, o aporte é zero."""
    aporte = A.aporte_necessario(meta, inicial, taxa_aa, meses)
    assert aporte >= 0
    saldo = A.simular_aportes(inicial, aporte, taxa_aa, meses)[-1]["saldo"]
    if aporte > 0:
        assert math.isclose(saldo, meta, rel_tol=1e-6, abs_tol=1e-6)
    else:
        assert saldo >= meta * (1 - 1e-9)


@PROP
@given(st.integers(min_value=0, max_value=20_000), st.integers(min_value=0, max_value=20_000))
def test_ir_e_iof_nunca_sobem_com_o_prazo(dias_a, dias_b):
    """Tabela regressiva: prazo maior nunca paga alíquota maior (IR de renda fixa e IOF)."""
    menor, maior = sorted((dias_a, dias_b))
    assert A.aliquota_ir_renda_fixa(menor) >= A.aliquota_ir_renda_fixa(maior)
    assert A.aliquota_ir_renda_fixa(maior) in (0.225, 0.20, 0.175, 0.15)
    assert 0.0 <= A.aliquota_iof(maior) <= A.aliquota_iof(menor) <= 1.0
