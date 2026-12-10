"""Itens M18 (TWR e XIRR robustos), M22 (memória de cálculo) e M24 (premissas desatualizadas) do Plano Diretor V2."""
import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api", "calculos"))
import calc as C  # noqa: E402
import consultor as A  # noqa: E402
import indicadores as I  # noqa: E402
from test_auditoria_qa import DONO  # noqa: E402


# --- M18: XIRR ------------------------------------------------------------------------------------
def test_xirr_sem_troca_de_sinal_explica_o_erro():
    with pytest.raises(ValueError, match="aporte e um resgate"):
        A.xirr([(date(2026, 1, 1), -100), (date(2027, 1, 1), -50)])


def test_xirr_com_todos_os_fluxos_no_mesmo_dia():
    with pytest.raises(ValueError, match="mesma data"):
        A.xirr([(date(2026, 1, 1), -100), (date(2026, 1, 1), 100)])


def test_xirr_fora_de_ordem_da_o_mesmo_resultado():
    fluxos = [(date(2026, 1, 1), -1000), (date(2026, 7, 1), -500), (date(2027, 1, 1), 1700)]
    assert A.xirr(list(reversed(fluxos))) == pytest.approx(A.xirr(fluxos))


def test_xirr_com_duas_raizes_lista_as_duas_e_escolhe_a_mais_perto_de_zero():
    # -100, +230, -132 por ano: raízes em 10% e 20%
    fluxos = [(date(2026, 1, 1), -100), (date(2027, 1, 1), 230), (date(2028, 1, 1), -132)]
    r = A.xirr_detalhado(fluxos)
    assert r["raizes"] == pytest.approx([0.10, 0.20], abs=2e-3)
    assert r["taxa"] == pytest.approx(0.10, abs=2e-3) and r["aviso"]
    assert A.xirr(fluxos) == pytest.approx(r["taxa"])


def test_xirr_simples_sem_aviso():
    r = A.xirr_detalhado([(date(2026, 1, 1), -1000), (date(2027, 1, 1), 1100)])
    assert r["taxa"] == pytest.approx(0.10, abs=1e-3) and r["aviso"] is None


def test_tir_por_periodo_com_duas_raizes():
    assert C.tir([-100, 230, -132]) == pytest.approx(0.10, abs=1e-6)


def test_tir_longa_nao_estoura():
    assert C.tir([-10_000] + [100] * 600) == pytest.approx(0.01, abs=1e-3)


# --- M18: TWR -------------------------------------------------------------------------------------
def test_dietz_sem_base_devolve_none():
    assert A.modified_dietz(0, 0, []) is None
    assert A.modified_dietz(0, 50, [(0.0, 0)]) is None


def test_twr_pula_mes_sem_base_sem_quebrar_o_acumulado():
    t = A.twr_mensal([{"mes": "2026-01", "valor_inicio": 0, "valor_fim": 0, "aportes": 0},
                      {"mes": "2026-02", "valor_inicio": 100, "valor_fim": 110, "aportes": 0}])
    assert t[0]["retorno"] is None and t[0]["sem_base"] is True
    assert t[1]["acumulado"] == pytest.approx(0.10)


def test_twr_usa_a_data_de_cada_aporte():
    # aporte de 100 no dia 1 de um mês de 31 dias pesa quase inteiro; no dia 31, quase nada
    cedo = A.twr_mensal([{"mes": "2026-01", "valor_inicio": 100, "valor_fim": 210,
                          "fluxos": [{"data": "2026-01-01", "valor": 100}]}])[0]["retorno"]
    tarde = A.twr_mensal([{"mes": "2026-01", "valor_inicio": 100, "valor_fim": 210,
                           "fluxos": [{"data": "2026-01-31", "valor": 100}]}])[0]["retorno"]
    assert cedo == pytest.approx(10 / 200, rel=0.02)
    assert tarde == pytest.approx(10 / 100, rel=0.05)


# --- M24: premissas desatualizadas ---------------------------------------------------------------
def test_premissas_ficam_desatualizadas_depois_de_45_dias():
    ref = date.fromisoformat(I.INDICADORES["data_referencia"])
    assert I.premissas_desatualizadas(ref) is False
    assert I.premissas_desatualizadas(date.fromordinal(ref.toordinal() + 46)) is True


def test_painel_informa_premissas_desatualizadas(ambiente):
    from test_auditoria_qa import nova_carteira
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    s, p, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s == 200 and isinstance(p["premissas_desatualizadas"], bool)


# --- M22: memória de cálculo ---------------------------------------------------------------------
def test_memoria_traz_entradas_premissas_metodo_e_versao(ambiente):
    cli, *_ = ambiente
    entrada = {"valor": 10_000, "inicio": "2026-01-02", "fim": "2027-01-04", "tipo": "pos"}
    s, m, _, _ = cli.chamar("POST", "/api/calculadoras/renda_fixa/memoria", DONO, entrada)
    assert s == 200, m
    assert m["calculadora"] == "renda_fixa" and m["titulo"]
    assert m["entradas"]["valor"] == 10_000 and m["entradas"]["pct_cdi"] == 100  # padrões explícitos
    assert m["premissas"]["cdi_aa"] == I.INDICADORES["cdi_aa"] and m["premissas"]["fontes"]
    assert m["metodo"] and m["versao"] and m["gerado_em"]
    s2, r, _, _ = cli.chamar("POST", "/api/calculadoras/renda_fixa", DONO, entrada)
    assert m["resultado"] == r


def test_toda_calculadora_tem_metodo():
    import calculadoras
    assert all(calculadoras.METODOS.get(n) for n in calculadoras.REGISTRO)


def test_memoria_de_calculadora_inexistente_e_entrada_invalida(ambiente):
    cli, *_ = ambiente
    assert cli.chamar("POST", "/api/calculadoras/os_system/memoria", DONO, {})[0] == 404
    assert cli.chamar("POST", "/api/calculadoras/financiamento/memoria", DONO, {"principal": -1, "taxa_am": 1, "meses": 1})[0] == 422
