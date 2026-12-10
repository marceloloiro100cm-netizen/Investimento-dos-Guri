"""Assessoria: regras, 105 cenários de R$ 100 mil comparados com a análise independente, e API."""
import math

import pytest

import assessoria as M
from comparar_assessoria import LIMITE_DISTANCIA, cenarios, comparar
from conftest import ADMIN, token

DONO = token("u1", ADMIN)
CENARIOS = list(cenarios())


def test_sao_pelo_menos_100_cenarios():
    assert len(CENARIOS) >= 100


@pytest.mark.parametrize("c", CENARIOS, ids=lambda c: f"{c['perfil']}-{c['prazo']}a-{'reserva' if c['tem_reserva'] else 'sem' + str(c['gasto'])}")
def test_sugestao_para_100_mil(c):
    s = M.sugerir(100_000, c["prazo"], c["perfil"], c["tem_reserva"], c["gasto"])
    assert abs(sum(s["classes"].values()) - 100) < 0.01
    assert abs(sum(s["produtos"].values()) - 100) < 0.01
    av = M.avaliar(100_000, c["prazo"], c["perfil"], s["produtos"], c["tem_reserva"], c["gasto"])
    assert [a for a in av["alertas"] if a["nivel"] == "erro"] == []          # sempre dentro das regras da skill
    assert av["renda_variavel"] <= M.teto_rv(c["perfil"], c["prazo"]) + 1e-6
    if c["prazo"] <= 2:
        assert av["renda_variavel"] == 0
    for pid in s["produtos"]:
        assert M.produto_permitido(pid, c["perfil"], c["prazo"]) is None
    assert av["cenario_ruim"] <= av["valor_final"]


def test_comparacao_com_a_analise():
    por_objetivo = comparar(reserva_separada=True)
    assert all(l["bate"] for l in por_objetivo)
    assert sum(l["distancia_pp"] for l in por_objetivo) / len(por_objetivo) <= 5
    portfolio = comparar()
    assert sum(l["bate"] for l in portfolio) / len(portfolio) >= 0.75
    # onde não bate na visão de portfólio, a diferença é só a reserva a montar (o app a separa, como o manual pede)
    assert all(not l["tem_reserva"] for l in portfolio if not l["bate"])
    assert all(l["conforme"] for l in portfolio)
    assert max(l["distancia_pp"] for l in por_objetivo) <= LIMITE_DISTANCIA


def test_alertas_pegam_os_erros_classicos():
    def erros(prazo, perfil, produtos, **kw):
        return [a["texto"] for a in M.avaliar(100_000, prazo, perfil, produtos, **kw)["alertas"] if a["nivel"] == "erro"]
    assert any("renda variável" in e for e in erros(1, "agressivo", {"etf_ibov": 50, "cdb_liquidez": 50}))
    assert any("LCI" in e for e in erros(0.25, "moderado", {"lci_lca": 100}))
    assert any("crédito privado" in e for e in erros(8, "conservador", {"deb_incentivada": 10, "tesouro_ipca": 90}))
    assert any("reserva" in e for e in erros(8, "moderado", {"tesouro_ipca": 100}, tem_reserva=False, gasto_mensal=5_000))
    assert any("limite" in e for e in erros(4, "conservador", {"etf_ibov": 30, "cdb_liquidez": 70}))
    grande = M.avaliar(1_000_000, 4, "moderado", {"cdb_banco_medio": 60, "tesouro_selic": 40})
    assert any("FGC" in a["texto"] for a in grande["alertas"])
    ok = M.avaliar(100_000, 4, "moderado", M.sugerir(100_000, 4, "moderado")["produtos"])
    assert ok["alertas"][0]["nivel"] == "ok"


def test_regras_que_dependem_do_valor():
    pequeno = M.sugerir(10_000, 8, "agressivo", False, None)
    assert all(10_000 * w / 100 >= M.PRODUTOS[p]["minimo"] - 0.01 for p, w in pequeno["produtos"].items())
    assert any("mínimo prático" in a for a in pequeno["avisos"])
    tudo_reserva = M.sugerir(10_000, 4, "moderado", False, 5_000)
    assert tudo_reserva["classes"]["pos_fixado"] == 100 and any("faltam R$ 20.000" in a for a in tudo_reserva["avisos"])
    sug = M.sugerir(700_000, 15, "moderado")
    grande = M.avaliar(700_000, 15, "moderado", sug["produtos"])
    assert any("1 milhão" in a for a in sug["avisos"])            # a própria sugestão já respeita o teto do FGC
    assert grande["fgc"]["bancos"] >= 3 and grande["fgc"]["no_vencimento"] <= 1_000_000
    manual = M.avaliar(700_000, 15, "moderado", {"cdb_banco_medio": 60, "tesouro_ipca": 40})
    assert any("1 milhão" in a["texto"] and a["nivel"] == "alerta" for a in manual["alertas"])
    assert M.avaliar(300_000, 4, "moderado", {"cdb_banco_medio": 60, "tesouro_pre": 40})["fgc"]["bancos"] == 2
    assert M.avaliar(200_000, 1, "moderado", {"cdb_banco_medio": 60, "tesouro_selic": 40})["fgc"]["bancos"] == 1
    selic = lambda v: M.avaliar(v, 2, "conservador", {"tesouro_selic": 100})["retornos_produtos"]["tesouro_selic"]  # noqa: E731
    assert selic(10_000) > selic(1_000_000)                     # custódia isenta até R$ 10 mil
    manual = M.avaliar(10_000, 4, "moderado", {"deb_incentivada": 5, "tesouro_ipca": 95})
    assert any("mínimo prático" in a["texto"] for a in manual["alertas"])
    reserva_grande = M.sugerir(700_000, 4, "moderado", False, 5_000)   # arredondamento não pode furar a reserva
    av = M.avaliar(700_000, 4, "moderado", reserva_grande["produtos"], False, 5_000)
    assert not [a for a in av["alertas"] if a["nivel"] == "erro"]


def test_estresse_735_cenarios_por_valor():
    """10, 20, 50, 250, 300, 500 e 700 mil: análise da skill x ferramenta pela API, tudo batendo."""
    import estresse_assessoria as E
    linhas = E.bater(E.fase_skill(), E.fase_ferramenta())
    assert len(linhas) == 735
    falhas = [(l["valor"], l["perfil"], l["prazo"], l["tem_reserva"], l["gasto"]) for l in linhas if not l["bate"]]
    assert not falhas, falhas[:5]


def test_historico_12_meses_confere_com_publicados():
    import historico as H
    assert len(H.MESES) == 12 and all(len(v) == 12 for _, v in H.INDICES.values())
    cdi = M.avaliar(100_000, 1, "moderado", {"cdb_liquidez": 100})["historico_12m"]
    assert cdi["retorno"] == pytest.approx(0.1414, abs=0.001) and cdi["meses_negativos"] == 0   # ~14,1% em 12 meses
    ibov = H.ultimos_12_meses(100_000, {"etf_ibov": 1.0})
    assert ibov["retorno"] == pytest.approx(0.1212, abs=0.0005)          # 12,12% publicado (Elos Ayta)
    assert ibov["pior_mes"]["mes"] == "out/26" and ibov["maior_queda"] < -0.10
    ano = lambda k: math.prod(1 + x / 100 for x in H.INDICES[k][1][1:]) - 1  # noqa: E731
    assert ano("ibov") == pytest.approx(0.1069, abs=0.0005) and ano("ima_b") == pytest.approx(0.1235, abs=0.0005)
    assert ano("ifix") == pytest.approx(-0.0223, abs=0.0005)


def test_historico_bate_com_a_calculadora_de_risco_da_skill():
    import historico as H
    pesos = {"lci_lca": 0.3, "tesouro_ipca": 0.2, "tesouro_pre": 0.3, "etf_ibov": 0.2}
    h = H.ultimos_12_meses(50_000, pesos)
    serie = [sum(w * H.SERIE_PRODUTO[k]()[i] for k, w in pesos.items()) / 100 for i in range(12)]
    ref = M.C.metricas_risco(serie)
    assert h["maior_queda"] == pytest.approx(ref["drawdown_maximo"], abs=1e-5)
    assert h["curva"][-1] == pytest.approx(50_000 * (1 + ref["retorno_acumulado"]), abs=0.05)
    assert h["maior_queda_rs"] >= 0 and len(h["curva"]) == 13


def test_mesada_e_salario_conferidos_por_simulacao():
    for modo in ("preservar", "consumir"):
        prods = M.sugerir(300_000, 8, "moderado", renda_mensal=3_000, renda_modo=modo)["produtos"]
        r = M.avaliar(300_000, 8, "moderado", prods, renda_mensal=3_000, renda_modo=modo)["renda"]
        # taxa_real_aa vem arredondada em 5 casas: o erro máximo é 300 mil x 0,000005 / 12 = R$ 0,125
        assert r["agora"] == pytest.approx(300_000 * r["taxa_real_aa"] / 12, abs=0.13)
        pode = r["caixa_mes"] if modo == "consumir" else r["caixa_preserva"]
        assert r["pode"] == pytest.approx(pode, abs=0.01)
        assert r["caixa_preserva"] == pytest.approx(r["caixa_mes"] - r["correcao_inflacao"], abs=0.02)
        assert sum(m["liquido"] for m in r["calendario"]) / 12 == pytest.approx(r["caixa_mes"], abs=0.02)
        assert not r["atende"] and r["patrimonio_necessario"] == pytest.approx(3_000 * 300_000 / pode, rel=1e-6)
        i = pode / 300_000
        saldo, meses = 300_000.0, 0
        while saldo > 0:                                   # saca a mesada todo mês, rendendo o que a carteira paga
            saldo = saldo * (1 + i) - 3_000
            meses += 1
        assert abs(meses - r["dura_anos"] * 12) <= 2
    d = M.avaliar(100_000, 15, "agressivo", M.sugerir(100_000, 15, "agressivo")["produtos"], renda_mensal=5_000, renda_quando="depois")["renda"]
    i = (1 + d["taxa_real_aa"]) ** (1 / 12) - 1
    saldo = 0.0
    for _ in range(15 * 12):                           # aportes que completam o patrimônio no prazo
        saldo = saldo * (1 + i) + d["aporte_mensal"]
    assert d["capital_depois"] + saldo == pytest.approx(d["patrimonio_necessario"], rel=0.01)
    cabe = M.avaliar(1_000_000, 4, "moderado", M.sugerir(1_000_000, 4, "moderado", renda_mensal=2_000)["produtos"], renda_mensal=2_000)
    assert cabe["renda"]["atende"] and any("cabe" in a["texto"] for a in cabe["alertas"])


def test_mesada_400_mil_bate_com_a_skill_em_300_cenarios():
    """3 perfis x 5 prazos x 5 mesadas x isenção x modo: carteira e veredito conferidos com a análise da skill."""
    import estresse_mesada as E
    linhas = E.bater(E.fase_skill(), E.fase_ferramenta())
    assert len(linhas) == 300 and all(l["conforme"] and l["renda_ok"] and l["colchao_ok"] and l["risco_ok"] for l in linhas)
    diferentes = [l for l in linhas if not l["veredito_ok"]]
    assert len(diferentes) <= 6 and all(l["no_limite_ferramenta"] for l in diferentes)   # só no limite


def test_mesada_paga_todo_mes_com_produtos_que_pagam():
    s = M.sugerir(400_000, 10, "moderado", renda_mensal=2_500, renda_modo="consumir")
    av = M.avaliar(400_000, 10, "moderado", s["produtos"], renda_mensal=2_500, renda_modo="consumir")
    assert av["renda"]["sem_renda"] == 0 and av["renda"]["caixa_menor_mes"] > 0
    assert all(M.PAGAMENTO[p][1] for p in s["produtos"])          # tudo paga renda
    assert any("correção da inflação" in a["texto"] for a in av["alertas"])
    acumula = M.avaliar(400_000, 10, "moderado", M.sugerir(400_000, 10, "moderado")["produtos"], renda_mensal=2_500)
    assert acumula["renda"]["sem_renda"] > 0.2 and any("não paga nada" in a["texto"] for a in acumula["alertas"])


@pytest.mark.parametrize("opcao", [{"isencao": True}, {"renda_mensal": 1_500}, {"renda_mensal": 5_000, "renda_quando": "depois"},
                                   {"isencao": True, "renda_mensal": 800}], ids=["isencao", "mesada-ja", "mesada-depois", "as-duas"])
def test_perguntas_de_corretor_em_105_cenarios(opcao):
    for c in CENARIOS:
        s = M.sugerir(100_000, c["prazo"], c["perfil"], c["tem_reserva"], c["gasto"], **opcao)
        assert abs(sum(s["produtos"].values()) - 100) < 0.01
        av = M.avaliar(100_000, c["prazo"], c["perfil"], s["produtos"], c["tem_reserva"], c["gasto"],
                       opcao.get("renda_mensal"), opcao.get("renda_quando", "agora"))
        assert not [a for a in av["alertas"] if a["nivel"] == "erro"], (c, opcao)
        if opcao.get("isencao"):
            assert s["isencao"]["isento_depois"] >= s["isencao"]["isento_antes"] - 1e-9
        if opcao.get("renda_mensal") and opcao.get("renda_quando", "agora") == "agora":
            reserva, _ = M.reserva_necessaria(100_000, c["tem_reserva"], c["gasto"])
            liquido = sum(s["produtos"].get(k, 0) for k in M.LIQUIDOS) * 1_000
            assert liquido >= min(100_000, reserva + 12 * opcao["renda_mensal"]) - 2


def test_api_perguntas_de_corretor(ambiente):
    cli, *_ = ambiente
    pedido = {"valor": 300000, "prazo_anos": 8, "perfil": "moderado", "renda_mensal": 3000, "isencao": True}
    s, r, _, _ = cli.chamar("POST", "/api/assessoria/sugerir", DONO, pedido)
    assert s == 200 and r["avaliacao"]["renda"]["desejada"] == 3000 and len(r["avaliacao"]["historico_12m"]["curva"]) == 13
    assert "isencao" in r["sugestao"]
    assert cli.chamar("POST", "/api/assessoria/sugerir", DONO, {**pedido, "renda_mensal": -5})[0] == 422
    assert cli.chamar("POST", "/api/assessoria/sugerir", DONO, {**pedido, "renda_quando": "ontem"})[0] == 422


def test_retornos_de_produto_coerentes():
    for prazo in (0.5, 2, 8):
        assert M.retorno_produto("lci_lca", 2) > M.retorno_produto("cdb_liquidez", 2)  # isenta rende mais fora da reserva
        assert all(-0.05 < M.retorno_produto(p, prazo) < 0.3 for p in M.PRODUTOS)
    assert M.vol_produto("tesouro_ipca", 10) < M.vol_produto("tesouro_ipca", 1)  # vencimento casado trava o ganho real


def test_api_sugerir_avaliar_e_salvar_plano(ambiente):
    cli, *_ = ambiente
    s, r, _, _ = cli.chamar("POST", "/api/assessoria/sugerir", DONO,
                            {"valor": 100000, "prazo_anos": 4, "perfil": "moderado", "tem_reserva": True})
    assert s == 200 and len(r["produtos"]) == len(M.PRODUTOS) and r["sugestao"]["classes"]["prefixado"] == 50
    prods = dict(r["sugestao"]["produtos"])
    prods["etf_ibov"] = prods.get("etf_ibov", 0) + 10
    prods["cdb_banco_medio"] -= 10
    s, av, _, _ = cli.chamar("POST", "/api/assessoria/avaliar", DONO,
                             {"valor": 100000, "prazo_anos": 4, "perfil": "moderado", "produtos": prods})
    assert s == 200 and av["renda_variavel"] == pytest.approx(0.2)
    assert cli.chamar("POST", "/api/assessoria/avaliar", DONO,
                      {"valor": 100000, "prazo_anos": 4, "perfil": "moderado", "produtos": {"bitcoin": 100}})[0] == 422
    assert cli.chamar("POST", "/api/assessoria/avaliar", DONO,
                      {"valor": 100000, "prazo_anos": 4, "perfil": "moderado", "produtos": {"cdb_liquidez": 50}})[0] == 422
    assert cli.chamar("POST", "/api/assessoria/sugerir", None, {"valor": 1, "prazo_anos": 1, "perfil": "x"})[0] == 401
    s, j, _, _ = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "Família"})
    cid = j["id"]
    plano = {"nome": "Reserva + objetivo 2030", "data": "2026-12-09", "valor": 100000, "prazo_anos": 4,
             "perfil": "moderado", "tem_reserva": True, "produtos": prods}
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/planos", DONO, plano)[0] == 201
    s, lista, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/registros/planos", DONO)
    assert s == 200 and lista[0]["nome"] == "Reserva + objetivo 2030"
