"""V2-15: catálogo fiscal versionado (api/calculos/fiscal_vigencia.py) e rota /api/fiscal/vigencias."""
import json
from datetime import date
from pathlib import Path

import pytest
from calculos import fiscal_vigencia as FV
from conftest import ADMIN, token

DONO = token("u1", ADMIN)
RAIZ = Path(__file__).resolve().parent.parent
ORACULO = json.loads((RAIZ / "oraculos" / "V2-15_catalogo_fiscal.json").read_text(encoding="utf-8"))


def test_catalogo_espelha_ids_e_fatos_do_oraculo():
    assert [r["id"] for r in FV.REGRAS] == [r["id"] for r in ORACULO["regras"]]
    for r_prod, r_orac in zip(FV.REGRAS, ORACULO["regras"]):
        assert r_prod["vigencia_inicio"] == r_orac["vigencia_inicio"]
        assert r_prod["fato_gerador"] == r_orac["fato_gerador"]
        assert r_prod["norma"] == r_orac["norma"]
        assert r_prod["url"] == r_orac["url"]


def test_regra_respeita_vigencia_inicio():
    assert FV.regra("RF-01", "2026-03-01")["id"] == "RF-01"
    assert FV.regra("RV-04-05", "2010-12-19") is None
    assert FV.regra("RV-04-05", "2010-12-20")["aliquota_irrf_day"] == 0.01
    assert FV.regra("DIV-01", "2025-12-31") is None
    assert FV.regra("DIV-01", "2026-01-01")["limite_mensal_por_pj_c"] == 5_000_000
    assert FV.regra("ID-INEXISTENTE", "2026-01-01") is None


def test_vigencias_filtra_pela_data_e_mantem_selo_provisorio():
    d = FV.vigencias("2012-01-01")
    assert d["status_homologacao"] == "PROVISORIO_AGUARDANDO_HOMOLOGACAO_CONTABIL"
    assert d["data_fato"] == "2012-01-01"
    assert [r["id"] for r in d["regras"]] == ["RF-01", "RV-01", "RV-02", "RV-03", "RV-04-05"]
    assert FV.vigencias()["data_fato"] is None


def test_calendario_delega_ao_motor_e_bate_com_o_oraculo():
    cal = FV.calendario(2026)
    esp = {date.fromisoformat(x) for x in ORACULO["calendario_2026"]["feriados_nacionais_e_anbima"]}
    assert {date.fromisoformat(x) for x in cal["feriados"]} == esp
    for caso in ORACULO["calendario_2026"]["vencimentos_darf_referencia"]:
        assert cal["vencimentos_darf"][f"{caso['ano']}-{caso['mes']:02d}"] == caso["vencimento"]
    with pytest.raises(ValueError):
        FV.calendario(1999)


def test_rota_vigencias_na_api(ambiente):
    cli, *_ = ambiente
    s, j, _, _ = cli.chamar("GET", "/api/fiscal/vigencias?ano=2026", DONO)
    assert s == 200
    assert j["status_homologacao"] == "PROVISORIO_AGUARDANDO_HOMOLOGACAO_CONTABIL"
    assert j["calendario"]["ano"] == 2026
    assert j["calendario"]["vencimentos_darf"]["2026-12"] == "2027-01-29"
    s, j, _, _ = cli.chamar("GET", "/api/fiscal/vigencias?data_fato=2012-01-01", DONO)
    assert s == 200 and [r["id"] for r in j["regras"]][-1] == "RV-04-05"
    assert cli.chamar("GET", "/api/fiscal/vigencias?ano=abcd", DONO)[0] == 422
    assert cli.chamar("GET", "/api/fiscal/vigencias?data_fato=2030-1-1", DONO)[0] == 422
