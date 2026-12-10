"""Testes das calculadoras complementares, com casos numéricos dos materiais de estudo.
Rodar: python3 -I scripts/test_calc.py"""
import math
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api", "calculos"))
import consultor as A  # noqa: E402
import calc as C  # noqa: E402


def aprox(a, b, tol=1e-6):
    assert abs(a - b) <= tol, f"{a} != {b}"


def test_matematica_financeira():
    aprox(C.vf(1000, 0.01, 12), 1126.825030, 1e-5)
    aprox(C.vp(C.vf(1000, 0.01, 12), 0.01, 12), 1000)
    aprox(C.vf(0, 0.01, 12, 100), 1268.250301, 1e-5)
    aprox(C.vpl(0.10, [-1000, 1100]), 0)
    aprox(C.tir([-1000, 500, 500, 500]), 0.233752, 1e-5)
    d = C.desconto_comercial(10_000, 0.02, 3)
    aprox(d["desconto_comercial"], 600); aprox(d["valor_liquido_comercial"], 9400)
    pb = C.payback(1000, [400, 400, 400, 400], 0.10)
    assert C.payback(1000, [400, 400, 400], 0.10)["descontado"] is None
    aprox(pb["simples"], 2.5)
    assert pb["descontado"] > pb["simples"]


def test_financiamentos_e_credito():
    aprox(C.pmt(100_000, 0.01, 12), 8884.878868, 1e-5)
    p, s = C.tabela_price(100_000, 0.01, 12), C.tabela_sac(100_000, 0.01, 12)
    aprox(p["linhas"][-1]["saldo"], 0, 1e-6)
    aprox(s["linhas"][0]["prestacao"], round(100_000 / 12 + 1000, 2))  # cronograma em centavos (M19)
    assert s["total_juros"] < p["total_juros"]  # SAC paga menos juros
    c = C.cet(10_000, C.pmt(10_000, 0.02, 12), 12, custos_iniciais=300)
    assert c["cet_am"] > 0.02
    ch = C.custo_cheque_especial(2000, 0.08, 30)
    aprox(ch["juros"], 160); aprox(ch["iof"], 2000 * (0.000082 * 30 + 0.0038))
    r = C.ranking_dividas([{"nome": "cartao", "saldo": 3000, "taxa_am": 0.14},
                           {"nome": "consignado", "saldo": 800, "taxa_am": 0.018}])
    assert r["avalanche"][0] == "cartao" and r["bola_de_neve"][0] == "consignado"


def test_titulos_publicos():
    aprox(C.preco_ltn(0.10, 252), 909.090909, 1e-5)
    aprox(C.preco_ntnf(0.10, [126, 252]), 48.8088 / 1.1 ** 0.5 + 1048.8088 / 1.1, 1e-6)
    b = C.preco_ntnb(0.06, [126, 252], vna=4000)
    aprox(b["cotacao"], 0.029563 / 1.06 ** 0.5 + 1.029563 / 1.06, 1e-9)
    # zero cupom: duration = prazo; YTM recupera a taxa
    fl = [(5, 1000)]
    aprox(C.duration(fl, 0.10)["macaulay"], 5)
    aprox(C.ytm(1000 / 1.1 ** 5, fl), 0.10, 1e-9)
    # título de cupom: duration menor que o prazo; convexidade melhora a aproximação
    fl = [(t, 100) for t in range(1, 10)] + [(10, 1100)]
    d = C.duration(fl, 0.10)
    aprox(d["preco"], 1000, 1e-6)
    assert d["macaulay"] < 10
    cx = C.convexidade(fl, 0.10)
    real = C._pv(fl, 0.11) / 1000 - 1
    assert abs(C.variacao_preco(d["modificada"], 0.01, cx) - real) < abs(-d["modificada"] * 0.01 - real)
    # ranking: mesma alta de juros, maior duration cai mais (9,5 x 7,8)
    assert C.variacao_preco(9.5, 0.01) < C.variacao_preco(7.8, 0.01)
    aprox(C.variacao_preco(9.5, 0.01), -0.095)


def test_derivativos():
    bs = C.black_scholes(100, 100, 1, 0.05, 0.2, r_composta=False)
    aprox(bs["preco"], 10.450584, 1e-5)
    put = C.black_scholes(100, 100, 1, 0.05, 0.2, tipo="put", r_composta=False)
    aprox(bs["preco"] - put["preco"], 100 - 100 * math.exp(-0.05), 1e-9)  # paridade put-call
    aprox(C.binomial_call(100, 100, 1, 0.05, 0.2, 500, r_composta=False), bs["preco"], 0.01)
    am = C.binomial_call(100, 100, 1, 0.05, 0.2, 300, tipo="put", americana=True, r_composta=False)
    assert am > put["preco"]
    po = C.payoff_opcao("call", "compra", 30, 2, [25, 32, 40])
    assert po["resultado"][0][1] == -2 and po["resultado"][2][1] == 8 and po["ponto_de_equilibrio"] == 32


def test_fundos():
    tp = C.taxa_performance(cota_base=1.0, cota_final=1.20, retorno_benchmark=0.10)
    aprox(tp["taxa_por_cota"], 0.02)
    assert C.taxa_performance(1.0, 0.95, -0.10)["taxa_por_cota"] == 0  # abaixo da linha d'água
    aprox(C.custo_total_fundo(0.01, 0.005, 0.001)["custo_total_aa"], 0.016)
    fv = C.fundo_vs_direto(100_000, 0.12, 10)
    assert fv["direto_liquido"] > fv["fundo_liquido"] and fv["aliquota_final"] == 0.15
    f = C.indicadores_fii(100, 10, 110)
    aprox(f["dy_12m"], 0.10); aprox(f["p_vp"], 100 / 110)
    a = C.indicadores_acao(20, lpa=2, vpa=10, dividendos_12m=1, acoes=1e6, ebitda=4e6, divida_liquida=8e6,
                           lucro_liquido=2e6, patrimonio=1e7)
    aprox(a["p_l"], 10); aprox(a["ev_ebitda"], 7); aprox(a["roe"], 0.2); aprox(a["payout"], 0.5)


def test_irpf_2026():
    aprox(C.inss_empregado(3000), 1621 * 0.075 + (2902.84 - 1621) * 0.09 + (3000 - 2902.84) * 0.12, 1e-9)
    aprox(C.inss_empregado(20_000), C.inss_empregado(8475.55))  # teto
    assert C.ir_mensal_2026(5000)["irrf"] == 0          # isenção efetiva até R$ 5 mil
    r = C.ir_mensal_2026(6000)
    assert 0 < r["irrf"] < r["imposto_tabela"]          # redução parcial
    r10 = C.ir_mensal_2026(10_000)
    assert r10["reducao"] == 0
    aprox(C.ir_progressivo_mensal(10_000), 10_000 * 0.275 - 908.73)


def test_previdencia():
    # caso de estudo: R$ 300 mil, carregamento 2%, administração 1%, 12% em 1 ano = R$ 325.987
    r = C.previdencia_valor_liquido(300_000, 1, 0.12, carregamento=0.02, taxa_adm=0.01)
    aprox(round(r["saldo_bruto"]), 325_987, 0)
    assert r["aliquota"] == 0.35
    pg = C.previdencia_valor_liquido(100_000, 12, 0.08, plano="PGBL")
    vg = C.previdencia_valor_liquido(100_000, 12, 0.08, plano="VGBL")
    assert pg["ir"] > vg["ir"] and pg["aliquota"] == 0.10
    cmp_ = C.pgbl_vs_vgbl(200_000, 24_000, 15, 0.08)
    assert cmp_["parte_dedutivel_ano"] == 24_000 and cmp_["melhor"] == "PGBL"
    assert C.pgbl_vs_vgbl(200_000, 24_000, 15, 0.08, modelo_completo=False)["melhor"] == "VGBL"
    ra = C.renda_atuarial(1_000_000, 0.04, meses=240)
    assert 5_000 < ra["renda_mensal"] < 7_000


def test_financas_pessoais():
    d = C.diagnostico_financeiro(10_000, 5_000, 3_000, parcelas_dividas=3_500, reserva_atual=5_000)
    assert d["sobra_mensal"] < 0 and len(d["alertas"]) >= 3
    assert C.reserva_emergencia(18_000, "empresario")["meses_sugeridos"] == 12
    assert C.reserva_emergencia(5_000, "servidor")["meses_sugeridos"] == 3
    i = C.independencia_financeira(10_000, 0.04, 0, 5_000, 0.04)
    aprox(i["patrimonio_alvo"], 3_000_000)
    assert 25 < i["anos"] < 35
    p = C.perfil_investidor({"horizonte": "acima_5", "objetivo": "crescer", "reacao_queda_20": "resgata_tudo",
                             "conhecimento": "fundos_e_acoes", "parcela_patrimonio": "abaixo_25",
                             "necessidade_liquidez": "baixa"})
    assert p["perfil"] == "conservador" and p["veto_aplicado"]


def test_carteira_e_risco():
    # perda esperada: R$ 200 mi, PD 2%, LGD 50% = R$ 2 mi
    aprox(C.perda_esperada(200e6, 0.02, 0.5), 2e6)
    # spread justo: PD 3% em 5 anos, recuperação 40%, liquidez 20 bps = 56 bps
    aprox(C.spread_justo(0.40, pd_acumulada=0.03, anos=5, premio_liquidez_bps=20), 56, 1e-9)
    aprox(C.var_parametrico(1_000_000, 0.02, 0.95), 1_000_000 * 1.6448536 * 0.02, 1)
    aprox(C.var_parametrico(1_000_000, 0.01, 0.99, 10), 1_000_000 * 2.3263479 * 0.01 * math.sqrt(10), 1)
    aprox(C.retorno_carteira([0.6, 0.4], [0.12, 0.08]), 0.104)
    aprox(C.risco_carteira([0.5, 0.5], [0.2, 0.2], [[1, -1], [-1, 1]]), 0, 1e-12)  # correlação -1
    aprox(C.risco_carteira([0.5, 0.5], [0.2, 0.1], [[1, 0.3], [0.3, 1]]),
          math.sqrt(0.25 * 0.04 + 0.25 * 0.01 + 2 * 0.25 * 0.3 * 0.02), 1e-12)
    aprox(C.alocacao_alvo_volatilidade(0.25, 0.10)["peso_risco"], 0.4)
    # caso de estudo: 16% de retorno e 18% de vol, livre de risco 10,5%, alvo 12% = 66,7% e 14,17%
    av = C.alocacao_alvo_volatilidade(0.18, 0.12, 0.16, 0.105)
    aprox(av["peso_risco"], 2 / 3); aprox(round(av["retorno_esperado"], 4), 0.1417)
    fe = C.fronteira_eficiente([0.08, 0.14], [0.10, 0.25], [[1, 0.2], [0.2, 1]], rf=0.05)
    assert fe["minima_variancia"]["risco"] <= 0.10 + 1e-6
    # backtest: 8 exceções em 250 dias com VaR 99% = zona amarela
    perdas = [1.0] * 8 + [0.0] * 242
    bt = C.backtest_var(perdas, [0.5] * 250, 0.99)
    assert bt["excecoes"] == 8 and bt["zona_basileia"] == "amarela"
    aprox(bt["esperado"], 2.5)
    # rebalanceamento 68/32 para 60/40
    rb = C.rebalancear({"acoes": 68, "rf": 32}, {"acoes": 0.6, "rf": 0.4})
    aprox(rb["ordens"]["acoes"], -8); aprox(rb["ordens"]["rf"], 8)
    so = C.rebalancear({"acoes": 68, "rf": 32}, {"acoes": 0.6, "rf": 0.4}, aporte=20, apenas_aporte=True)
    aprox(so["ordens"]["rf"], 16)
    cp = C.simular_cppi(100, 80, 3, [-0.2, -0.2, 0.1], 0.01)
    assert all(x["carteira"] >= x["piso"] for x in cp)
    m = C.metricas_risco([0.02, -0.01, 0.03, -0.02, 0.01, 0.02], 0.008, [0.01, -0.02, 0.02, -0.01, 0.0, 0.015])
    assert m["drawdown_maximo"] < 0 and "beta" in m and m["volatilidade_anual"] > 0
    al = C.alocacao_sugerida("agressivo", 1)
    aprox(sum(al["pesos"].values()), 1, 1e-9)
    aprox(al["pesos"]["acoes_brasil"], 0)


def test_eventos_corporativos():
    ops = [{"data": "2026-01-10", "ticker": "XPTO3", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 20},
           {"data": "2026-02-01", "ticker": "XPTO3", "tipo": "D", "fator": 2},
           {"data": "2026-03-01", "ticker": "XPTO3", "tipo": "B", "qtd": 20, "preco": 5}]
    pos = A.apurar_renda_variavel(ops)["posicoes"]["XPTO3"]
    assert pos["qtd"] == 220
    aprox(pos["custo_total"], 2100)


if __name__ == "__main__":
    falhas = 0
    for nome, f in list(globals().items()):
        if nome.startswith("test_") and callable(f):
            try:
                f(); print("ok  ", nome)
            except AssertionError as e:
                falhas += 1; print("FALHA", nome, e)
    sys.exit(1 if falhas else 0)
