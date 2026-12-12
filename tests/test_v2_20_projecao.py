"""V2-20: projeção de 12 meses (anunciado x estimado) no motor, no painel e na tela do painel."""
from datetime import date

from calculos import consultor as A
from conftest import ADMIN, token

DONO = token("u1", ADMIN)
HOJE = date(2026, 12, 11)


def proventos_ficticios():
    return [
        {"ticker": "FICA4", "tipo": "dividendo", "data_pagamento": "2026-06-10",
         "valor_por_cota": 30.0, "qtd": 1000, "confirmado": True},   # recebido: 30.000,00
        {"ticker": "FICA4", "tipo": "dividendo", "data_pagamento": "2027-01-15",
         "valor_por_cota": 20.0, "qtd": 1000},                       # anunciado: 20.000,00
        {"ticker": "FICB4", "tipo": "dividendo", "data_pagamento": "2027-02-05",
         "valor_por_cota": 5.0, "qtd": 1000},                        # anunciado: 5.000,00
        {"ticker": "FICA4", "tipo": "amortizacao", "data_pagamento": "2027-03-01",
         "valor_por_cota": 10.0, "qtd": 1000},                       # capital: fora da renda
    ]


def test_projecao_separa_anunciado_de_estimado_sem_contar_duas_vezes():
    r = A.projecao_proventos_12m(proventos_ficticios(), hoje=HOJE)
    # FICA4: anunciado 20.000; histórico 30.000 -> estimado 10.000 (não 30.000)
    fica = next(p for p in r["por_ticker"] if p["ticker"] == "FICA4")
    assert fica["anunciado_12m"] == 20_000.0 and fica["estimado_12m"] == 10_000.0
    ficb = next(p for p in r["por_ticker"] if p["ticker"] == "FICB4")
    assert ficb["anunciado_12m"] == 5_000.0 and ficb["estimado_12m"] == 0.0
    assert r["anunciado_12m"] == 25_000.0 and r["estimado_12m"] == 10_000.0 and r["total_12m"] == 35_000.0


def test_projecao_concentracao_e_avisos():
    r = A.projecao_proventos_12m(proventos_ficticios(), hoje=HOJE)
    assert r["concentracao"]["ticker"] == "FICA4"
    assert r["concentracao"]["participacao_pct"] == 85.71
    assert any("concentração" in a for a in r["avisos"])


def test_projecao_amortizacao_e_historico_vazio():
    r = A.projecao_proventos_12m(proventos_ficticios()[1:], hoje=HOJE)  # sem o recebido
    assert r["estimado_12m"] == 0.0
    assert any("só o anunciado" in a for a in r["avisos"])


def test_projecao_announced_igual_historico_zera_estimado():
    provs = [{"ticker": "FICC6", "tipo": "jcp", "data_pagamento": "2026-06-10",
              "valor_por_cota": 40.0, "qtd": 100, "confirmado": True},
             {"ticker": "FICC6", "tipo": "jcp", "data_pagamento": "2027-06-10",
              "valor_por_cota": 40.0, "qtd": 100}]
    r = A.projecao_proventos_12m(provs, hoje=HOJE)  # anunciado (líquido de 17,5%) cobre o histórico
    p = r["por_ticker"][0]
    assert p["estimado_12m"] == 0.0 and p["anunciado_12m"] == round(4000.0 * 0.825, 2)


def test_painel_traz_projecao_12m(ambiente):
    cli, *_ = ambiente
    cid = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "Projeção"})[1]["id"]
    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/registros/proventos", DONO,
                            {"ticker": "FICA4", "tipo": "dividendo", "data_pagamento": "2027-01-15",
                             "valor_por_cota": 20.0, "qtd": 1000})
    assert s == 201, j
    p = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)[1]["proventos"]["projecao_12m"]
    assert p["anunciado_12m"] == 20_000.0 and p["estimado_12m"] == 0.0 and p["total_12m"] == 20_000.0
    assert p["premissa_estimado"]
