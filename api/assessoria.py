"""Assessoria: sugestão de como dividir um valor, avaliação de qualquer divisão e alertas.

A sugestão é uma tabela por perfil e prazo (fácil de explicar), mais regras da skill
Consultor de Investimentos: reserva de emergência primeiro, dinheiro de curto prazo fora de renda
variável, vencimento casado com o prazo, limites por perfil (suitability), carências,
crédito privado sem FGC limitado e cobertura do FGC.

Os retornos esperados usam as calculadoras da skill (IR regressivo, IOF, come-cotas) e as
premissas de mercado abaixo. São estimativas, não promessa.
"""
from __future__ import annotations

import math
from datetime import date, timedelta

import numpy as np

import historico as H
from fuso import hoje as hoje_brasilia
from calculos import consultor as A
from calculos import calc as C

# ---------------------------------------------------------------------------
# Premissas de mercado (atualizar quando o Focus ou as taxas do Tesouro mudarem)
# ---------------------------------------------------------------------------
PREMISSAS = {
    "data": "2026-12-07",
    "fonte": "Boletim Focus de 07/12/2026 e taxas do Tesouro Direto da mesma data",
    # O Focus (Selic 13,75% em 2026, 13% em 2027, 11% em 2028, 10,5% em 2029; IPCA 5,32% em 2027 e
    # cerca de 4% depois) e as taxas de mercado (prefixado a 14,5% e inflação implícita perto de 6,4%)
    # discordam. Sem apostar em um lado, a premissa é a média dos dois, ano a ano.
    "cdi_ano_focus": [0.1328, 0.1190, 0.1065, 0.1040],
    "cdi_ano_mercado": [0.1345, 0.1345, 0.1397, 0.1397],
    "ipca_ano_focus": [0.0532, 0.0402, 0.0400],
    "inflacao_implicita": 0.0645,
    "prefixado_curto": 0.1395,   # Tesouro Prefixado 2029
    "prefixado_longo": 0.1447,   # Tesouro Prefixado 2032
    "ipca_real": 0.0753,         # Tesouro IPCA+ 2032
    "premio_acoes": 0.045,       # prêmio esperado das ações sobre o CDI médio
    "exterior_brl": 0.10,        # S&P 500 em reais (7,5% em dólar + 2% de desvalorização do real)
    "fii_rendimento": 0.12,      # rendimento anual isento das cotas (carteiras recomendadas: 12,3% a 13,6%, dez/2026)
    "fii_crescimento": 0.01,
    "ntnb_juros_real": 0.0737,   # Tesouro IPCA+ com Juros Semestrais 2037 (04/12/2026)
    "ntnf_juros": 0.1461,        # Tesouro Prefixado com Juros Semestrais 2037 (04/12/2026)
    "credito_real": 0.080,       # CRI, CRA e debêntures (prêmio mediano de 0,76 p.p. sobre o Tesouro IPCA+, nov/2026)
    "dividendos_dy": 0.08,       # carteiras de dividendos projetam 8,3% em 12 meses
    "mm_sobre_cdi": 0.015,       # multimercado já líquido de taxas, acima do CDI
}


def _caminho(lista: list[float], anos: float) -> float:
    """Média geométrica anual de uma trajetória (o último valor se repete)."""
    total, restante, k = 1.0, anos, 0
    while restante > 1e-9:
        passo = min(1.0, restante)
        total *= (1 + lista[min(k, len(lista) - 1)]) ** passo
        restante -= passo
        k += 1
    return total ** (1 / anos) - 1


PREMISSAS["cdi_ano"] = [round((f + m) / 2, 5) for f, m in zip(PREMISSAS["cdi_ano_focus"], PREMISSAS["cdi_ano_mercado"])]
PREMISSAS["ipca_ano"] = [round((f + PREMISSAS["inflacao_implicita"]) / 2, 5) for f in PREMISSAS["ipca_ano_focus"]]


def cdi_medio(anos: float) -> float:
    return _caminho(PREMISSAS["cdi_ano"], anos)


def ipca_medio(anos: float) -> float:
    return _caminho(PREMISSAS["ipca_ano"], anos)


# ---------------------------------------------------------------------------
# Classes e produtos
# ---------------------------------------------------------------------------
CLASSES = {
    "pos_fixado": {"nome": "Pós-fixado e reserva", "ajuda": "Acompanha o CDI. Base de segurança e liquidez.", "rv": False},
    "inflacao": {"nome": "Inflação (IPCA+)", "ajuda": "Protege o poder de compra. Melhor com vencimento casado com o prazo.", "rv": False},
    "prefixado": {"nome": "Prefixado", "ajuda": "Taxa travada hoje. Ganha se os juros caírem.", "rv": False},
    "multimercado": {"nome": "Multimercado", "ajuda": "Fundos com gestão ativa em vários mercados.", "rv": True},
    "fii": {"nome": "Fundos imobiliários", "ajuda": "Renda mensal isenta de IR, com oscilação de preço.", "rv": True},
    "acoes_brasil": {"nome": "Ações Brasil", "ajuda": "Maior retorno esperado no longo prazo, com quedas fortes no caminho.", "rv": True},
    "exterior": {"nome": "Exterior", "ajuda": "Diversifica país e moeda.", "rv": True},
}
ORDEM = list(CLASSES)

VOL_CLASSE = {"pos_fixado": 0.005, "inflacao": 0.06, "prefixado": 0.05, "multimercado": 0.06,
              "fii": 0.13, "acoes_brasil": 0.22, "exterior": 0.17}
_CORR = {
    ("inflacao", "prefixado"): 0.6, ("inflacao", "fii"): 0.4, ("inflacao", "acoes_brasil"): 0.3,
    ("prefixado", "fii"): 0.35, ("prefixado", "acoes_brasil"): 0.35, ("multimercado", "acoes_brasil"): 0.4,
    ("multimercado", "fii"): 0.2, ("multimercado", "inflacao"): 0.2, ("multimercado", "prefixado"): 0.2,
    ("fii", "acoes_brasil"): 0.5, ("acoes_brasil", "exterior"): -0.1, ("fii", "exterior"): -0.05,
    ("inflacao", "exterior"): -0.1, ("prefixado", "exterior"): -0.15, ("multimercado", "exterior"): 0.1,
}


def correlacao(a: str, b: str) -> float:
    if a == b:
        return 1.0
    return _CORR.get((a, b), _CORR.get((b, a), 0.0))


def _rf(tipo, h, pct_cdi=100.0, taxa_pre=0.0, spread=0.0, isento=False, custodia=0.0):
    hoje = hoje_brasilia()
    fim = hoje + timedelta(days=max(int(round(365.25 * h)), 31))
    r = A.simular_renda_fixa(10_000, hoje, fim, tipo=tipo, pct_cdi=pct_cdi, cdi_aa=cdi_medio(h),
                             taxa_pre_aa=taxa_pre, ipca_aa=ipca_medio(h), spread_aa=spread,
                             isento=isento, custodia_aa=custodia)
    return r.rent_liquida_aa


def _ganho_no_fim(bruto_aa, h, aliquota):
    """IR cobrado só no resgate sobre o ganho (ETFs e ações sem a isenção de R$ 20 mil)."""
    final = (1 + bruto_aa) ** h
    return (final - (final - 1) * aliquota) ** (1 / h) - 1


def _prefixado(h, adicional=0.0, custodia=0.0):
    """Taxa travada até o vencimento disponível (2029 para prazos curtos, 2032 para longos) e
    reinvestimento no CDI esperado depois disso. IR regressivo no resgate."""
    taxa, venc = (P["prefixado_curto"], 2.1) if h <= 3 else (P["prefixado_longo"], 5.1)
    taxa += adicional
    fator = (1 + taxa) ** min(h, venc)
    if h > venc:
        fator *= (1 + _caminho(PREMISSAS["cdi_ano"][3:] or [0.104], h - venc)) ** (h - venc)
    bruto_aa = fator ** (1 / h) - 1
    aliq = A.aliquota_ir_renda_fixa(int(h * 365))
    return _ganho_no_fim(bruto_aa, h, aliq) - custodia


def _fundo(bruto_aa, h):
    """Fundo com come-cotas (calculadora da skill)."""
    r = C.fundo_vs_direto(10_000, bruto_aa, max(h, 0.5))
    return (r["fundo_liquido"] / 10_000) ** (1 / max(h, 0.5)) - 1


P = PREMISSAS
PRODUTOS = {
    "tesouro_selic": dict(classe="pos_fixado", nome="Tesouro Selic", risco=1, liquidez_dias=1, garantia="Tesouro",
                          ir="Regressivo (22,5% a 15%)", carencia=0, vol=0.004,
                          descricao="Título público pós-fixado. Ótimo para reserva de emergência.",
                          retorno=lambda h: _rf("pos", h, 100, custodia=0.002)),
    "cdb_liquidez": dict(classe="pos_fixado", nome="CDB liquidez diária 100% do CDI", risco=1, liquidez_dias=0,
                         garantia="FGC", ir="Regressivo (22,5% a 15%)", carencia=0, vol=0.003,
                         descricao="Resgate a qualquer dia. Prefira bancos grandes ou com nota boa.",
                         retorno=lambda h: _rf("pos", h, 100)),
    "lci_lca": dict(classe="pos_fixado", nome="LCI ou LCA 92% do CDI", risco=1, liquidez_dias=180, garantia="FGC",
                    ir="Isento", carencia=0.5,
                    descricao="Isenta de IR. Carência mínima de 6 meses. Rende mais que CDB 100% acima de ~6 meses.",
                    retorno=lambda h: _rf("pos", h, 92, isento=True)),
    "cdb_banco_medio": dict(classe="pos_fixado", nome="CDB 112% do CDI (vencimento)", risco=2, liquidez_dias=365,
                            garantia="FGC", ir="Regressivo (22,5% a 15%)", carencia=1, vol=0.003,
                            descricao="Taxa maior em troca de ficar até o vencimento. Respeite o limite do FGC por banco.",
                            retorno=lambda h: _rf("pos", h, 112 if h <= 3 else (112 * 3 + 103 * (h - 3)) / h)),
    "fundo_di": dict(classe="pos_fixado", nome="Fundo DI de taxa baixa", risco=1, liquidez_dias=1, garantia="nenhuma",
                     ir="Come-cotas + regressivo", carencia=0, vol=0.004,
                     descricao="Prático, mas tem taxa e come-cotas. Só vale com taxa até 0,3% ao ano.",
                     retorno=lambda h: _fundo(cdi_medio(h) * 0.995, h)),
    "tesouro_ipca": dict(classe="inflacao", nome="Tesouro IPCA+ (vencimento próximo ao prazo)", risco=2, liquidez_dias=1,
                         garantia="Tesouro", ir="Regressivo (22,5% a 15%)", carencia=2.5,
                         descricao=f"Hoje paga IPCA + {P['ipca_real'] * 100:.2f}% ao ano. Oscila se vender antes do vencimento.".replace(".", ",", 1),
                         retorno=lambda h: _rf("ipca", h, spread=P["ipca_real"], custodia=0.002)),
    "deb_incentivada": dict(classe="inflacao", nome="Debênture incentivada IPCA+", risco=3, liquidez_dias=30,
                            garantia="nenhuma", ir="Isento", carencia=3, credito_privado=True,
                            descricao="Isenta de IR, sem FGC: risco da empresa. Use pouco e diversifique.",
                            retorno=lambda h: _rf("ipca", h, spread=P["ipca_real"] - 0.003, isento=True) - 0.003),
    "cri_cra": dict(classe="inflacao", nome="CRI ou CRA IPCA+", risco=3, liquidez_dias=30, garantia="nenhuma",
                    ir="Isento", carencia=3, credito_privado=True,
                    descricao="Isento de IR, sem FGC: risco do devedor. Prefira os com boa nota de crédito.",
                    retorno=lambda h: _rf("ipca", h, spread=P["ipca_real"], isento=True) - 0.005),
    "tesouro_ipca_juros": dict(classe="inflacao", nome="Tesouro IPCA+ com Juros Semestrais 2037", risco=2, liquidez_dias=1,
                               garantia="Tesouro", ir="Regressivo (22,5% a 15%) em cada cupom", carencia=3, vol=0.07,
                               descricao="Paga juros em maio e novembro e corrige o principal pela inflação: mesada que não perde poder de compra.",
                               retorno=lambda h: _rf("ipca", h, spread=P["ntnb_juros_real"], custodia=0.002)),
    "tesouro_pre": dict(classe="prefixado", nome="Tesouro Prefixado", risco=2, liquidez_dias=1, garantia="Tesouro",
                        ir="Regressivo (22,5% a 15%)", carencia=1, vol=0.05,
                        descricao="Taxa fixa garantida no vencimento. Oscila se vender antes.",
                        retorno=lambda h: _prefixado(h, custodia=0.002)),
    "tesouro_pre_juros": dict(classe="prefixado", nome="Tesouro Prefixado com Juros Semestrais 2037", risco=2,
                              liquidez_dias=1, garantia="Tesouro", ir="Regressivo (22,5% a 15%) em cada cupom", carencia=3,
                              vol=0.09,
                              descricao="Paga juros em janeiro e julho a uma taxa travada hoje. Oscila se vender antes de 2037.",
                              retorno=lambda h: _rf("pre", h, taxa_pre=P["ntnf_juros"], custodia=0.002)),
    "cdb_pre": dict(classe="prefixado", nome="CDB prefixado", risco=2, liquidez_dias=365, garantia="FGC",
                    ir="Regressivo (22,5% a 15%)", carencia=1, vol=0.01,
                    descricao="Taxa fixa com FGC. Fica até o vencimento.",
                    retorno=lambda h: _prefixado(h, adicional=0.003)),
    "fundo_mm": dict(classe="multimercado", nome="Fundo multimercado macro", risco=3, liquidez_dias=30, garantia="nenhuma",
                     ir="Come-cotas + 15%", carencia=0,
                     descricao="Gestor escolhe juros, câmbio e bolsa. Compare taxa e histórico de vários anos.",
                     retorno=lambda h: _fundo(cdi_medio(h) + P["mm_sobre_cdi"], h)),
    "fiis_diversificados": dict(classe="fii", nome="Carteira de 6 a 10 FIIs (papel e tijolo)", risco=3, liquidez_dias=2,
                                garantia="nenhuma", ir="Rendimentos isentos; ganho de capital 20%", carencia=0,
                                descricao="Renda mensal isenta. Misture fundos de papel e de tijolo.",
                                retorno=lambda h: P["fii_rendimento"] + _ganho_no_fim(P["fii_crescimento"], h, 0.20)),
    "etf_ibov": dict(classe="acoes_brasil", nome="ETF de Ibovespa (ex.: BOVA11)", risco=4, liquidez_dias=2,
                     garantia="nenhuma", ir="15% no ganho, sem isenção de R$ 20 mil", carencia=0,
                     descricao="Uma cota compra a bolsa brasileira inteira, com taxa baixa.",
                     retorno=lambda h: _ganho_no_fim(cdi_medio(h) + P["premio_acoes"], h, 0.15)),
    "acoes_dividendos": dict(classe="acoes_brasil", nome="Carteira de ações pagadoras de dividendos", risco=4,
                             liquidez_dias=2, garantia="nenhuma",
                             ir="Dividendos isentos até R$ 50 mil por mês por empresa; ganho 15%", carencia=0, vol=0.20,
                             descricao="Empresas maduras que distribuem lucro. Exige acompanhar 8 a 12 empresas.",
                             retorno=lambda h: 0.06 + _ganho_no_fim(cdi_medio(h) + P["premio_acoes"] - 0.06, h, 0.15)),
    "etf_sp500": dict(classe="exterior", nome="ETF de S&P 500 em reais (ex.: IVVB11)", risco=4, liquidez_dias=2,
                      garantia="nenhuma", ir="15% no ganho", carencia=0,
                      descricao="As 500 maiores empresas dos EUA, com exposição ao dólar.",
                      retorno=lambda h: _ganho_no_fim(P["exterior_brl"], h, 0.15)),
}

# Limites por perfil (regras da skill: suitability e perfis do manual de finanças pessoais)
# Mínimo prático de cada produto (tabela da skill) e como o saldo coberto pelo FGC cresce até o vencimento.
TIPO_MINIMO = {"tesouro_ipca_juros": "tesouro_outros", "tesouro_pre_juros": "tesouro_outros", "tesouro_selic": "tesouro_selic", "cdb_liquidez": "cdb_liquidez_diaria", "lci_lca": "lci_lca",
               "cdb_banco_medio": "cdb", "fundo_di": "fundo_di", "tesouro_ipca": "tesouro_outros",
               "deb_incentivada": "debenture", "cri_cra": "cri_cra", "tesouro_pre": "tesouro_outros", "cdb_pre": "cdb",
               "fundo_mm": "fundo_multimercado", "fiis_diversificados": "fii_carteira", "etf_ibov": "etf_ibovespa",
               "acoes_dividendos": "acoes_carteira", "etf_sp500": "etf_exterior"}
for _pid, _tipo in TIPO_MINIMO.items():
    PRODUTOS[_pid]["minimo"] = C.MINIMOS_PRATICOS[_tipo]

# Como cada produto paga: o texto da tela e a posição no calendário de renda da skill (None = não paga até vencer
# ou ser vendido).
PAGAMENTO = {
    "tesouro_selic": ("Quando você resgatar (dá para sacar o rendimento todo mês)", {"tipo": "resgate_rendimento", "pct_cdi": 100, "tesouro_selic": True}),
    "cdb_liquidez": ("Quando você resgatar (dá para sacar o rendimento todo mês)", {"tipo": "resgate_rendimento", "pct_cdi": 100}),
    "fundo_di": ("Quando você resgatar", {"tipo": "resgate_rendimento", "pct_cdi": 97}),
    "lci_lca": ("Só no vencimento", None), "cdb_banco_medio": ("Só no vencimento", None),
    "tesouro_ipca": ("Só no vencimento", None), "tesouro_pre": ("Só no vencimento", None), "cdb_pre": ("Só no vencimento", None),
    "tesouro_ipca_juros": ("Juros em maio e novembro", {"tipo": "ntnb", "taxa": P["ntnb_juros_real"], "vencimento": date(2037, 5, 15)}),
    "tesouro_pre_juros": ("Juros em janeiro e julho", {"tipo": "ntnf", "taxa": P["ntnf_juros"], "vencimento": date(2037, 1, 1)}),
    "deb_incentivada": ("Juros a cada 6 meses, isentos", {"tipo": "cupom_semestral_ipca", "taxa": P["credito_real"]}),
    "cri_cra": ("Juros todo mês, isentos", {"tipo": "juros_mensais_ipca", "taxa": P["credito_real"]}),
    "fundo_mm": ("Quando você resgatar", None), "etf_ibov": ("Não distribui: reinveste", None),
    "etf_sp500": ("Não distribui: reinveste", None),
    "fiis_diversificados": ("Rendimento todo mês, isento", {"tipo": "fii", "dy": P["fii_rendimento"]}),
    "acoes_dividendos": ("Dividendos ao longo do ano, isentos até R$ 50 mil por mês por empresa", {"tipo": "dividendos", "dy": P["dividendos_dy"]}),
}
for _pid, (_texto, _) in PAGAMENTO.items():
    PRODUTOS[_pid]["pagamento"] = _texto
BRUTO_FGC = {"cdb_liquidez": ("pos", 100.0), "lci_lca": ("pos", 92.0), "cdb_banco_medio": ("pos", 112.0),
             "cdb_pre": ("pre", 0.003)}
FOLGA_FGC = 0.98   # usar até 98% do limite deixa espaço para diferenças de calendário e de taxa


LIMITES = {
    "conservador": {"rv": 0.10, "risco_medio": 1.8},
    "moderado": {"rv": 0.40, "risco_medio": 2.8},
    "agressivo": {"rv": 0.75, "risco_medio": 3.6},
}

# V2-22: metadado persistente de limite regulatório (não substitui parecer jurídico humano).
LIMITE_REGULATORIO = {
    "tipo": "simulacao_educativa",
    "parecer_juridico_cvm": "pendente",
    "nao_executa_ordens": True,
    "exige_confirmacao_perfil": True,
    "texto": (
        "Simulação educativa com premissas fixas; não é consultoria nem recomendação "
        "individual de valores mobiliários (Res. CVM 19/2021) e não substitui profissional autorizado."
    ),
    "dossie": "docs/DOSSIE_CVM_ASSESSORIA.md",
}
PRAZOS_ROTULO = [(0.5, "até 6 meses"), (1, "1 ano"), (2, "2 anos"), (5, "3 a 5 anos"), (10, "5 a 10 anos"), (99, "mais de 10 anos")]


def teto_rv(perfil: str, prazo: float) -> float:
    """Dinheiro para até 2 anos fica fora de renda variável; de 2 a 5 anos o limite sobe aos poucos."""
    base = LIMITES[perfil]["rv"]
    if prazo <= 2:
        return 0.0
    return base * min(1.0, (prazo - 2) / 3)


def produto_permitido(pid: str, perfil: str, prazo: float) -> str | None:
    """None se pode; senão, o motivo."""
    p = PRODUTOS[pid]
    if p.get("carencia", 0) > prazo + 1e-9:
        return f"precisa de pelo menos {str(p['carencia']).replace('.', ',')} ano(s); seu prazo é menor"
    if p.get("credito_privado") and perfil == "conservador":
        return "crédito privado sem FGC não combina com perfil conservador"
    if CLASSES[p["classe"]]["rv"] and prazo <= 2:
        return "dinheiro para até 2 anos não deve ficar em renda variável"
    return None


# ---------------------------------------------------------------------------
# Tabela de sugestão por perfil e prazo (% do que sobra depois da reserva)
# Ordem: pós, inflação, prefixado, multimercado, FII, ações, exterior
# ---------------------------------------------------------------------------
TABELA = {
    "conservador": {
        "curto": [100, 0, 0, 0, 0, 0, 0],
        "curto_pre": [100, 0, 0, 0, 0, 0, 0],
        "medio": [40, 10, 50, 0, 0, 0, 0],
        "longo": [40, 10, 50, 0, 0, 0, 0],
        "muito_longo": [35, 55, 5, 0, 0, 5, 0],
    },
    "moderado": {
        "curto": [100, 0, 0, 0, 0, 0, 0],
        "curto_pre": [100, 0, 0, 0, 0, 0, 0],
        "medio": [30, 10, 50, 0, 0, 10, 0],
        "longo": [30, 10, 50, 0, 0, 10, 0],
        "muito_longo": [25, 55, 5, 0, 0, 10, 5],
    },
    "agressivo": {
        "curto": [100, 0, 0, 0, 0, 0, 0],
        "curto_pre": [100, 0, 0, 0, 0, 0, 0],
        "medio": [20, 10, 50, 0, 0, 20, 0],
        "longo": [20, 10, 50, 0, 0, 20, 0],
        "muito_longo": [15, 55, 5, 0, 0, 20, 5],
    },
}
TEXTO_FAIXA = {
    "curto": "Até 1 ano: tudo em pós-fixado com liquidez; acima de 6 meses, LCI/LCA isenta rende mais que CDB 100%.",
    "curto_pre": "De 1 a 2 anos: pós-fixado (LCI/LCA e CDB acima de 100% do CDI) rende tanto quanto o prefixado e sem risco de vender na baixa.",
    "medio": "De 2 a 5 anos: prefixado com vencimento casado trava a taxa de hoje (perto de 14% ao ano); um pouco de IPCA+ protege da inflação.",
    "longo": "De 5 a 10 anos: prefixado e IPCA+ casados com o prazo são o centro; ações entram conforme o perfil.",
    "muito_longo": "Acima de 10 anos: IPCA+ trava juro real acima de 7% por muito tempo; ações e exterior completam conforme o perfil.",
}


def faixa(prazo: float) -> str:
    if prazo < 1:
        return "curto"
    if prazo <= 2:
        return "curto_pre"
    if prazo <= 5:
        return "medio"
    if prazo <= 10:
        return "longo"
    return "muito_longo"


def reserva_necessaria(valor: float, tem_reserva: bool, gasto_mensal: float | None) -> tuple[float, str | None]:
    if tem_reserva:
        return 0.0, None
    if gasto_mensal:
        meses = C.reserva_emergencia(gasto_mensal, "clt")["meses_sugeridos"]
        return min(valor, meses * gasto_mensal), None
    return 0.2 * valor, "Informe o gasto mensal da família para calcular a reserva certa (usei 20% do valor)."


def _split_produtos(classe: str, perfil: str, prazo: float, reserva_frac_classe: float,
                    isencao: bool = False) -> dict[str, float]:
    """Divisão sugerida dentro da classe (frações que somam 1). Com isencao, prefere os isentos de IR."""
    if classe == "pos_fixado":
        base = {"tesouro_selic": 0.5, "cdb_liquidez": 0.5}
        if isencao and prazo >= 0.5:
            resto = {"lci_lca": 1.0}
        elif prazo < 0.5:
            resto = {"tesouro_selic": 0.5, "cdb_liquidez": 0.5}
        elif prazo < 1:
            resto = {"lci_lca": 0.6, "tesouro_selic": 0.4}
        elif perfil == "conservador":
            resto = {"lci_lca": 0.6, "tesouro_selic": 0.4}
        else:
            resto = {"lci_lca": 0.5, "cdb_banco_medio": 0.5}
        out: dict[str, float] = {}
        for d, peso in ((base, reserva_frac_classe), (resto, 1 - reserva_frac_classe)):
            for k, v in d.items():
                out[k] = out.get(k, 0) + v * peso
        return {k: v for k, v in out.items() if v > 1e-9}
    if classe == "inflacao":
        if isencao and perfil != "conservador" and prazo >= 3:
            return {"tesouro_ipca": 0.5, "deb_incentivada": 0.25, "cri_cra": 0.25}
        if perfil != "conservador" and prazo >= 3:
            return {"tesouro_ipca": 0.75, "deb_incentivada": 0.25}
        return {"tesouro_ipca": 1.0}
    if classe == "prefixado":
        return {"cdb_pre": 0.5, "tesouro_pre": 0.5}
    if classe == "multimercado":
        return {"fundo_mm": 1.0}
    if classe == "fii":
        return {"fiis_diversificados": 1.0}
    if classe == "acoes_brasil":
        if isencao:   # dividendos isentos até R$ 50 mil por mês por empresa; ETF paga 15% sobre o ganho
            return {"acoes_dividendos": 0.7, "etf_ibov": 0.3}
        return {"etf_ibov": 0.5, "acoes_dividendos": 0.5} if perfil == "agressivo" else {"etf_ibov": 1.0}
    return {"etf_sp500": 1.0}


LIMITE_CREDITO = 0.15
TAXA_RENDA_MAX = 0.06       # renda sem perder poder de compra: no máximo 6% ao ano acima da inflação
MESES_COLCHAO_RENDA = 12    # mesada a partir de já: 12 meses dela em liquidez diária
LIQUIDOS = ("tesouro_selic", "cdb_liquidez")


def sugerir(valor: float, prazo: float, perfil: str, tem_reserva: bool = True, gasto_mensal: float | None = None,
            tabela: dict | None = None, renda_mensal: float | None = None, renda_quando: str = "agora",
            isencao: bool = False, renda_modo: str = "preservar") -> dict:
    tabela = tabela or TABELA
    reserva, aviso_reserva = reserva_necessaria(valor, tem_reserva, gasto_mensal)
    resto = valor - reserva
    pesos = np.array(tabela[perfil][faixa(prazo)], float) / 100
    valores = {c: pesos[i] * resto for i, c in enumerate(ORDEM)}
    valores["pos_fixado"] += reserva
    classes = {c: valores[c] / valor for c in ORDEM}
    modo_mesada = bool(renda_mensal) and renda_quando == "agora"
    if modo_mesada:
        classes = _classes_mesada(classes, perfil, prazo)
    produtos: dict[str, float] = {}
    for c, w in classes.items():
        if w <= 0:
            continue
        frac_reserva = reserva / (w * valor) if c == "pos_fixado" else 0.0
        dividir = _split_mesada(c, perfil, prazo, isencao) if modo_mesada else _split_produtos(c, perfil, prazo, frac_reserva, isencao)
        for pid, f in dividir.items():
            produtos[pid] = produtos.get(pid, 0) + w * f
    avisos_corretor = []
    credito = sum(produtos.get(k, 0) for k in ("deb_incentivada", "cri_cra"))
    if credito > LIMITE_CREDITO:
        corte = 1 - LIMITE_CREDITO / credito
        for k in ("deb_incentivada", "cri_cra"):
            if k in produtos:
                tira = produtos[k] * corte
                produtos[k] -= tira
                destino = "tesouro_ipca_juros" if modo_mesada else "tesouro_ipca"
                produtos[destino] = produtos.get(destino, 0) + tira
    if modo_mesada:
        produtos = _titulos_longos(produtos, perfil, prazo, renda_modo)
    if renda_mensal and renda_quando == "agora":
        produtos, msgs = _preparar_mesada(produtos, valor, prazo, perfil, reserva, renda_mensal)
        avisos_corretor += msgs
    produtos, juntados = _viabilizar(produtos, valor)
    produtos, trocou_teto = _respeitar_teto_fgc(produtos, valor, prazo)
    classes = {c: 0.0 for c in ORDEM}
    for pid, w in produtos.items():
        classes[PRODUTOS[pid]["classe"]] += w
    avisos = [aviso_reserva] if aviso_reserva else []
    if not tem_reserva and gasto_mensal:
        precisa = C.reserva_emergencia(gasto_mensal, "clt")["meses_sugeridos"] * gasto_mensal
        if precisa > valor + 1:
            avisos.append(f"Todo o valor vai para a reserva de emergência e ainda faltam {_brl(precisa - valor)} para "
                          f"completar 6 meses de gasto ({_brl(precisa)}). Invista para outros objetivos depois dela.")
    avisos += avisos_corretor
    if trocou_teto:
        avisos.append("Para o saldo com FGC não passar de R$ 1 milhão no vencimento (teto do FGC por CPF), "
                      "parte dos CDBs e LCIs foi para o Tesouro.")
    if juntados:
        avisos.append("Com este valor, juntei fatias menores que o mínimo prático de cada produto: "
                      + "; ".join(f"{PRODUTOS[a]['nome']} foi para {PRODUTOS[b]['nome']}" for a, b in juntados) + ".")
    explicacao = [TEXTO_FAIXA[faixa(prazo)]]
    if reserva:
        explicacao.insert(0, f"Primeiro a reserva de emergência: R$ {reserva:,.0f} em liquidez diária.".replace(",", "."))
    teto = teto_rv(perfil, prazo)
    if teto:
        explicacao.append(f"Perfil {perfil}: renda variável até {teto:.0%} neste prazo. Com juros altos, a renda fixa paga bem sem oscilar; a bolsa precisa render mais que isso para valer o risco.")
    saida = {"classes": {c: round(w * 100, 4) for c, w in classes.items()},
             "produtos": {k: round(v * 100, 4) for k, v in produtos.items()},
             "reserva": round(reserva, 2), "avisos": avisos, "explicacao": explicacao}
    if isencao:
        base = sugerir(valor, prazo, perfil, tem_reserva, gasto_mensal, tabela, renda_mensal, renda_quando, False, renda_modo)
        antes = avaliar(valor, prazo, perfil, base["produtos"], tem_reserva, gasto_mensal)
        depois = avaliar(valor, prazo, perfil, saida["produtos"], tem_reserva, gasto_mensal)
        saida["isencao"] = {"isento_antes": antes["isento"], "isento_depois": depois["isento"],
                            "retorno_antes": antes["retorno_liquido_aa"], "retorno_depois": depois["retorno_liquido_aa"]}
        dif = (depois["retorno_liquido_aa"] - antes["retorno_liquido_aa"]) * 100
        saida["avisos"].append(
            f"Preferindo isentos: {depois['isento']:.0%} da carteira fica isenta de IR (antes {antes['isento']:.0%}); "
            f"o rendimento líquido estimado vai de {_pct(antes['retorno_liquido_aa'])} para {_pct(depois['retorno_liquido_aa'])} ao ano "
            f"({f'{dif:+.2f}'.replace('.', ',')} p.p.). Isenção vale pelo líquido: LCI e LCA seguem isentas, "
            "mas o PL 5.853/2026 propõe cobrar 7,5% delas.")
    return saida


def _classes_mesada(classes: dict[str, float], perfil: str, prazo: float) -> dict[str, float]:
    """Mesada a partir de já (manual de carteira para renda da skill): só entra o que paga renda. Multimercado e
    exterior não distribuem: o peso vai para FII e ações pagadoras de dividendos. Abaixo de 3 anos, IPCA+ e
    prefixado com juros (vencimento em 2037) oscilariam na venda: o peso vai para o pós-fixado."""
    c = dict(classes)
    for k in ("multimercado", "exterior"):
        w, c[k] = c[k], 0.0
        if w and teto_rv(perfil, prazo) > 0 and prazo > 2:
            c["fii"] += w / 2
            c["acoes_brasil"] += w / 2
        else:
            c["pos_fixado"] += w
    if prazo < 3:
        c["pos_fixado"] += c["inflacao"] + c["prefixado"]
        c["inflacao"] = c["prefixado"] = 0.0
    return c


TETO_LONGOS_ANTES_DE_10 = {"conservador": 0.10, "moderado": 0.20, "agressivo": 0.40}
TETO_POR_TITULO = 0.40


def _titulos_longos(produtos: dict[str, float], perfil: str, prazo: float, renda_modo: str) -> dict[str, float]:
    """Tesouro IPCA+ e Prefixado com juros vencem em 2037. Gastando todo o rendimento, o prefixado paga mais em
    dinheiro; preservando, o IPCA+ protege o principal. Antes de 10 anos eles oscilariam na venda: entra só uma
    parte, conforme o perfil, e o resto fica no pós-fixado (calibrado com a análise da skill, 300 testes)."""
    prods = dict(produtos)
    longos = prods.pop("tesouro_ipca_juros", 0.0) + prods.pop("tesouro_pre_juros", 0.0)
    if longos <= 0:
        return produtos
    teto = 2 * TETO_POR_TITULO if prazo >= 10 else TETO_LONGOS_ANTES_DE_10[perfil]
    usar = min(longos, teto)
    parte_pre = 0.6 if renda_modo == "consumir" else 0.4
    pre = min(usar * parte_pre, TETO_POR_TITULO)
    ipca = min(usar - pre, TETO_POR_TITULO)
    pre = min(usar - ipca, TETO_POR_TITULO)
    sobra = longos - pre - ipca
    for k, v in (("tesouro_pre_juros", pre), ("tesouro_ipca_juros", ipca), ("cdb_liquidez", sobra / 2), ("tesouro_selic", sobra / 2)):
        if v > 0:
            prods[k] = prods.get(k, 0) + v
    return prods


def _split_mesada(classe: str, perfil: str, prazo: float, isencao: bool) -> dict[str, float]:
    """Produtos que pagam dentro de cada classe (frações que somam 1)."""
    if classe == "pos_fixado":
        return {"cdb_liquidez": 0.5, "tesouro_selic": 0.5}           # saca o rendimento todo mês
    if classe == "inflacao":
        if perfil != "conservador" and prazo >= 3:
            return {"tesouro_ipca_juros": 0.4, "cri_cra": 0.6} if isencao else {"tesouro_ipca_juros": 0.5, "cri_cra": 0.5}
        return {"tesouro_ipca_juros": 1.0}
    if classe == "prefixado":
        return {"tesouro_pre_juros": 1.0}
    if classe == "fii":
        return {"fiis_diversificados": 1.0}
    if classe == "acoes_brasil":
        return {"acoes_dividendos": 1.0}
    return {"cdb_liquidez": 1.0}


def _pct(x: float) -> str:
    return f"{x * 100:.2f}%".replace(".", ",")


def _preparar_mesada(produtos: dict[str, float], valor: float, prazo: float, perfil: str, reserva: float,
                     renda: float) -> tuple[dict[str, float], list[str]]:
    """Mesada a partir de já: 12 meses dela em liquidez diária (para não vender na baixa) e, quando a renda
    variável cabe no prazo, parte das ações em FII, que paga rendimento todo mês isento de IR."""
    prods = dict(produtos)
    msgs = []
    colchao = min(valor, reserva + MESES_COLCHAO_RENDA * renda)
    falta = (colchao - sum(prods.get(k, 0) for k in LIQUIDOS) * valor) / valor
    if falta > 1e-6:
        outros = {k: w for k, w in prods.items() if k not in LIQUIDOS}
        soma = sum(outros.values())
        tira = min(falta, soma)
        for k, w in outros.items():
            prods[k] = w - tira * w / soma
        for k in LIQUIDOS:
            prods[k] = prods.get(k, 0) + tira / 2
        msgs.append(f"Separei {_brl(colchao)} em liquidez diária ({MESES_COLCHAO_RENDA} meses de mesada"
                    + (" mais a reserva" if reserva else "") + ") para pagar a mesada sem vender nada na baixa.")
    acoes = {k: prods.get(k, 0) for k in ("etf_ibov", "acoes_dividendos") if prods.get(k, 0) > 0}
    if acoes and produto_permitido("fiis_diversificados", perfil, prazo) is None:
        for k, w in acoes.items():
            prods[k] = w / 2
            prods["fiis_diversificados"] = prods.get("fiis_diversificados", 0) + w / 2
        msgs.append("Metade das ações foi para fundos imobiliários, que pagam rendimento todo mês, isento de IR.")
    return {k: v for k, v in prods.items() if v > 1e-9}, msgs


def _brl(v: float) -> str:
    return f"R$ {v:,.0f}".replace(",", ".")


TROCA_TESOURO = {"lci_lca": "tesouro_selic", "cdb_banco_medio": "tesouro_selic", "cdb_liquidez": "tesouro_selic",
                 "cdb_pre": "tesouro_pre"}


def _respeitar_teto_fgc(produtos: dict[str, float], valor: float, prazo: float) -> tuple[dict[str, float], bool]:
    """Acima de R$ 1 milhão garantido no vencimento, o excedente vai para títulos públicos (manual de renda fixa)."""
    fgc = garantia_fgc(valor, prazo, produtos)
    if not fgc["acima_teto_global"]:
        return produtos, False
    manter = C.TETO_GLOBAL_FGC * FOLGA_FGC / fgc["no_vencimento"]
    out = dict(produtos)
    for k, destino in TROCA_TESOURO.items():
        if out.get(k, 0) > 0:
            movido = out[k] * (1 - manter)
            out[k] -= movido
            out[destino] = out.get(destino, 0) + movido
    return out, True


def _viabilizar(produtos: dict[str, float], valor: float) -> tuple[dict[str, float], list[tuple[str, str]]]:
    """Fatia menor que o mínimo prático do produto vai para o maior produto da mesma classe; se a classe
    inteira não alcança, vai para o pós-fixado (manual de produtos da skill)."""
    prods = {k: v for k, v in produtos.items() if v > 0}
    juntados = []
    for _ in range(len(PRODUTOS) + 1):
        pequenos = sorted((p for p, w in prods.items() if w * valor < PRODUTOS[p]["minimo"] - 0.01), key=lambda p: prods[p])
        if not pequenos:
            break
        p = pequenos[0]
        irmaos = [q for q in prods if q != p and PRODUTOS[q]["classe"] == PRODUTOS[p]["classe"]]
        if not irmaos:
            irmaos = [q for q in prods if q != p and PRODUTOS[q]["classe"] == "pos_fixado"] or ["cdb_liquidez"]
        destino = max(irmaos, key=lambda q: (prods.get(q, 0), -PRODUTOS[q]["minimo"]))
        prods[destino] = prods.get(destino, 0) + prods.pop(p)
        juntados.append((p, destino))
    return prods, juntados


def _rotulo_prazo(prazo: float) -> str:
    if prazo < 1:
        return f"{round(prazo * 12)} meses"
    return f"{prazo:g} ano".replace(".", ",") + ("s" if prazo >= 2 else "")


# ---------------------------------------------------------------------------
# Avaliação de qualquer divisão
# ---------------------------------------------------------------------------
def retorno_produto(pid: str, prazo: float) -> float:
    return float(PRODUTOS[pid]["retorno"](prazo))


# Risco medido em poder de compra (termos reais) no prazo do objetivo, como a skill orienta:
# - IPCA+ levado até um vencimento casado trava o ganho real: sobra pouco risco;
# - prefixado casado trava o valor em reais, mas não o poder de compra (risco de inflação);
# - pós-fixado em prazos longos fica exposto a quanto o CDI vai render (reinvestimento).
VENCIMENTO_CASADO = {"tesouro_ipca": 2.5, "deb_incentivada": 3.0, "cri_cra": 3.0,
                     "tesouro_pre": 1.0, "cdb_pre": 1.0, "tesouro_ipca_juros": 10.0, "tesouro_pre_juros": 10.0}
VOL_CASADO = {"tesouro_ipca": 0.005, "deb_incentivada": 0.02, "cri_cra": 0.02, "tesouro_pre": 0.025, "cdb_pre": 0.025,
              "tesouro_ipca_juros": 0.006, "tesouro_pre_juros": 0.03}
VOL_POS_LONGO = 0.012


def vol_produto(pid: str, prazo: float | None = None) -> float:
    p = PRODUTOS[pid]
    v = p.get("vol", VOL_CLASSE[p["classe"]])
    if prazo is None:
        return v
    if pid in VENCIMENTO_CASADO and prazo >= VENCIMENTO_CASADO[pid]:
        return min(v, VOL_CASADO[pid]) if pid in ("tesouro_ipca",) else VOL_CASADO[pid]
    if p["classe"] == "pos_fixado" and prazo > 3:
        return max(v, VOL_POS_LONGO)
    return v


def risco_carteira_produtos(pesos: dict[str, float], prazo: float | None = None) -> float:
    ids = [k for k, v in pesos.items() if v > 0]
    if not ids:
        return 0.0
    w = np.array([pesos[k] for k in ids])
    vols = np.array([vol_produto(k, prazo) for k in ids])
    corr = np.array([[1.0 if a == b else (0.95 if PRODUTOS[a]["classe"] == PRODUTOS[b]["classe"]
                                          else correlacao(PRODUTOS[a]["classe"], PRODUTOS[b]["classe"]))
                      for b in ids] for a in ids])
    return C.risco_carteira(list(w), list(vols), corr.tolist())


def avaliar(valor: float, prazo: float, perfil: str, produtos_pct: dict[str, float], tem_reserva: bool = True,
            gasto_mensal: float | None = None, renda_mensal: float | None = None, renda_quando: str = "agora",
            renda_modo: str = "preservar") -> dict:
    pesos = {k: v / 100 for k, v in produtos_pct.items() if v > 0}
    total = sum(pesos.values())
    if total <= 0:
        raise ValueError("escolha pelo menos um produto")
    pesos = {k: v / total for k, v in pesos.items()}
    retornos = {k: retorno_produto(k, prazo) for k in pesos}
    if "tesouro_selic" in pesos:   # Tesouro Selic não paga custódia até R$ 10 mil
        retornos["tesouro_selic"] = _rf("pos", prazo, 100, custodia=C.custodia_tesouro_aa(pesos["tesouro_selic"] * valor, selic=True))
    r = sum(pesos[k] * retornos[k] for k in pesos)
    vol = risco_carteira_produtos(pesos, prazo)
    classes = {c: 0.0 for c in ORDEM}
    for k, w in pesos.items():
        classes[PRODUTOS[k]["classe"]] += w
    rv = sum(w for c, w in classes.items() if CLASSES[c]["rv"])
    risco_medio = sum(w * PRODUTOS[k]["risco"] for k, w in pesos.items())
    liquidez = sum(w for k, w in pesos.items() if PRODUTOS[k]["liquidez_dias"] <= 1)
    garantido = sum(w for k, w in pesos.items() if PRODUTOS[k]["garantia"] in ("Tesouro", "FGC"))
    isento = sum(w for k, w in pesos.items() if PRODUTOS[k]["ir"].startswith(("Isento", "Rendimentos isentos", "Dividendos isentos")))
    credito = sum(w for k, w in pesos.items() if PRODUTOS[k].get("credito_privado"))
    h = prazo
    final = valor * (1 + r) ** h
    mu = math.log(1 + r) - vol ** 2 / 2
    ruim = valor * math.exp(mu * h - 1.645 * vol * math.sqrt(h))
    pior_ano = valor * (1 - (1.645 * vol - r)) if vol else valor * (1 + r)
    cdb = retorno_produto("cdb_liquidez", h)
    fgc = garantia_fgc(valor, prazo, pesos)
    fluxo = fluxo_renda(valor, pesos)
    renda = _renda(valor, prazo, r, final, pesos, renda_mensal, renda_quando, renda_modo, fluxo)
    alertas = _alertas(valor, prazo, perfil, pesos, classes, rv, risco_medio, credito, tem_reserva, gasto_mensal, retornos, fgc)
    alertas = _alertas_renda(alertas, valor, prazo, pesos, renda, tem_reserva, gasto_mensal)
    return {
        "retorno_liquido_aa": round(r, 5), "volatilidade_aa": round(vol, 5),
        "valor_final": round(final, 2), "cenario_ruim": round(ruim, 2), "pior_ano_provavel": round(pior_ano, 2),
        "cdb_100_final": round(valor * (1 + cdb) ** h, 2), "cdb_100_aa": round(cdb, 5),
        "liquidez_1_dia": round(liquidez, 4), "garantido": round(garantido, 4), "isento": round(isento, 4),
        "renda_variavel": round(rv, 4), "limite_rv": round(teto_rv(perfil, prazo), 4),
        "risco_medio": round(risco_medio, 2), "limite_risco": LIMITES[perfil]["risco_medio"],
        "classes": {c: round(w * 100, 2) for c, w in classes.items()},
        "retornos_produtos": {k: round(v, 5) for k, v in retornos.items()},
        "fgc": fgc,
        "renda": renda,
        "historico_12m": H.ultimos_12_meses(valor, pesos),
        "alertas": alertas,
        "limite_regulatorio": dict(LIMITE_REGULATORIO),
    }


def fluxo_renda(valor: float, pesos: dict[str, float]) -> dict:
    """O que cai na conta mês a mês nos próximos 12 meses, líquido de IR (calendário de renda da skill)."""
    posicoes = [{"nome": k, "valor": w * valor, **PAGAMENTO[k][1]} for k, w in pesos.items() if w > 0 and PAGAMENTO[k][1]]
    hoje = hoje_brasilia()
    f = C.calendario_renda(posicoes, hoje, 12, ipca_aa=PREMISSAS["ipca_ano"][0], cdi_aa=PREMISSAS["cdi_ano"][0])
    f["sem_renda"] = round(sum(w for k, w in pesos.items() if not PAGAMENTO[k][1]), 4)
    return f


def _renda(valor, prazo, r, final, pesos, renda_mensal, renda_quando, renda_modo, fluxo) -> dict:
    """Quanto de "salário" a carteira paga. Agora: o que cai na conta por mês (calendário de renda), gastando tudo
    (consumir) ou só o que sobra depois da correção da inflação (preservar). Depois do prazo: o patrimônio vezes o
    rendimento real (regra de retirada da skill, independencia_financeira), em valores de hoje."""
    ipca = ipca_medio(prazo)
    real = (1 + r) / (1 + ipca) - 1
    taxa = max(0.0, min(real, TAXA_RENDA_MAX))
    capital_depois = final / (1 + ipca) ** prazo
    out = {"taxa_real_aa": round(float(taxa), 5), "agora": round(float(valor * taxa / 12), 2),
           "depois": round(float(capital_depois * taxa / 12), 2), "capital_depois": round(float(capital_depois), 2),
           "fii_mes": round(pesos.get("fiis_diversificados", 0) * valor * P["fii_rendimento"] / 12, 2),
           "desejada": renda_mensal, "quando": renda_quando, "modo": renda_modo,
           "caixa_mes": fluxo["media_mensal"], "caixa_menor_mes": fluxo["menor_mes"], "caixa_maior_mes": fluxo["maior_mes"],
           "correcao_inflacao": fluxo["correcao_inflacao_mensal"], "caixa_preserva": fluxo["mesada_que_preserva"],
           "sem_renda": fluxo["sem_renda"],
           "calendario": [{"mes": m["mes"], "liquido": m["liquido"], "ir": m["ir"]} for m in fluxo["meses"]]}
    if not renda_mensal:
        return out
    if renda_quando == "agora":
        pode = fluxo["media_mensal"] if renda_modo == "consumir" else fluxo["mesada_que_preserva"]
        out["pode"] = round(pode, 2)
        out["atende"] = bool(renda_mensal <= pode + 1)
        out["no_limite"] = bool(pode > 0 and abs(renda_mensal - pode) / pode <= 0.05)
        out["patrimonio_necessario"] = round(renda_mensal * valor / pode, 2) if pode > 0 else None
        if not out["atende"]:
            i = max(pode, 0) / valor
            meses = -math.log(1 - valor * i / renda_mensal) / math.log(1 + i) if i > 0 else valor / renda_mensal
            out["dura_anos"] = round(meses / 12, 1)
        return out
    capital = capital_depois
    alvo = C.independencia_financeira(renda_mensal, taxa_retirada=taxa)["patrimonio_alvo"] if taxa > 0 else float("inf")
    out["patrimonio_necessario"] = round(alvo, 2) if math.isfinite(alvo) else None
    out["atende"] = bool(capital >= alvo - 1)
    if out["atende"]:
        return out
    i = (1 + taxa) ** (1 / 12) - 1
    if renda_quando == "agora":
        if i > 0 and renda_mensal > valor * i:
            meses = -math.log(1 - valor * i / renda_mensal) / math.log(1 + i)
        else:
            meses = valor / renda_mensal
        out["dura_anos"] = round(meses / 12, 1)
    elif math.isfinite(alvo):
        n = max(1, round(prazo * 12))
        falta = alvo - capital_depois
        out["aporte_mensal"] = round(falta * i / ((1 + i) ** n - 1) if i > 0 else falta / n, 2)
    return out


def _alertas_renda(alertas, valor, prazo, pesos, renda, tem_reserva, gasto_mensal):
    desejada = renda.get("desejada")
    if not desejada:
        return alertas
    out = [a for a in alertas if a["nivel"] != "ok"
           and not (renda["quando"] == "agora" and a["texto"].startswith("Fora da reserva, LCI/LCA"))]
    quando = "agora" if renda["quando"] == "agora" else f"depois de {_rotulo_prazo(prazo)}"
    gastando = "gastando todo o rendimento" if renda.get("modo") == "consumir" else "sem perder poder de compra"
    if renda["quando"] == "agora" and renda["atende"]:
        out.append({"nivel": "info", "texto": f"A mesada de {_brl(desejada)} cabe: esta carteira paga em média "
                    f"{_brl(renda['pode'])} por mês {gastando}."})
    elif renda["quando"] == "agora":
        necessario = f"cerca de {_brl(renda['patrimonio_necessario'])}" if renda.get("patrimonio_necessario") else "muito mais"
        out.append({"nivel": "alerta", "texto": f"Esta carteira paga em média {_brl(renda['pode'])} por mês {gastando}. "
                    f"Para {_brl(desejada)} seriam precisos {necessario} investidos; tirando {_brl(desejada)} por mês, "
                    f"os {_brl(valor)} duram cerca de {str(renda['dura_anos']).replace('.', ',')} anos."})
    elif renda["atende"]:
        out.append({"nivel": "info", "texto": f"A mesada de {_brl(desejada)} cabe: esta carteira sustenta até "
                    f"{_brl(renda['depois'])} por mês {quando}, em valores de hoje, sem perder poder de compra."})
    else:
        texto = f"Para ter {_brl(desejada)} por mês {quando}, o patrimônio precisa chegar a "
        texto += f"{_brl(renda['patrimonio_necessario'])} em valores de hoje" if renda.get("patrimonio_necessario") else "um valor maior"
        if renda.get("aporte_mensal"):
            texto += f"; aportando cerca de {_brl(renda['aporte_mensal'])} por mês até lá, você chega."
        out.append({"nivel": "alerta", "texto": texto})
    if renda["quando"] == "agora" and renda.get("no_limite"):
        out.append({"nivel": "alerta", "texto": f"A mesada de {_brl(desejada)} está no limite do que a carteira paga "
                    f"({_brl(renda['pode'])} por mês): uma queda pequena nas taxas ou nos rendimentos já faz faltar."})
    if renda["quando"] == "agora" and renda.get("modo") == "consumir" and renda["correcao_inflacao"] > 1:
        out.append({"nivel": "info", "texto": f"Cerca de {_brl(renda['correcao_inflacao'])} por mês desta renda é correção da "
                    "inflação: gastando tudo, o dinheiro investido perde poder de compra com o tempo."})
    if renda["quando"] == "agora" and renda["sem_renda"] > 0.2:
        out.append({"nivel": "info", "texto": f"{renda['sem_renda']:.0%} da carteira não paga nada até vencer ou ser vendida "
                    "(LCI, CDB de vencimento, Tesouro sem juros, ETF e fundos). Para mesada, prefira o que paga juros."})
    if renda["quando"] == "agora":
        reserva, _ = reserva_necessaria(valor, tem_reserva, gasto_mensal)
        colchao = min(valor, reserva + MESES_COLCHAO_RENDA * desejada)
        liquido = sum(pesos.get(k, 0) for k in LIQUIDOS) * valor
        if liquido < colchao * 0.995 - 1:
            out.append({"nivel": "alerta", "texto": f"Para pagar a mesada sem vender na baixa, deixe {MESES_COLCHAO_RENDA} meses dela "
                        f"({_brl(MESES_COLCHAO_RENDA * desejada)}) em liquidez diária; hoje há {_brl(liquido)}."})
    if not any(a["nivel"] in ("erro", "alerta") for a in out):
        out.insert(0, {"nivel": "ok", "texto": "Divisão dentro do seu perfil e do prazo, com reserva e liquidez adequadas."})
    return out


def _saldo_no_vencimento(pid: str, aplicado: float, prazo: float) -> float:
    """Saldo bruto esperado no fim do prazo: é o que o FGC precisa cobrir (principal mais rendimentos)."""
    tipo, x = BRUTO_FGC[pid]
    hoje = hoje_brasilia()
    fim = hoje + timedelta(days=max(31, round(365.25 * prazo)))
    if tipo == "pos":
        return A.simular_renda_fixa(aplicado, hoje, fim, tipo="pos", pct_cdi=x, cdi_aa=cdi_medio(prazo)).bruto
    taxa = (P["prefixado_curto"] if prazo <= 3 else P["prefixado_longo"]) + x
    return A.simular_renda_fixa(aplicado, hoje, fim, tipo="pre", taxa_pre_aa=taxa).bruto


def garantia_fgc(valor: float, prazo: float, pesos: dict[str, float]) -> dict:
    """Quantos bancos (conglomerados diferentes) usar para os produtos com FGC, contando rendimentos."""
    limite = C.LIMITE_FGC * FOLGA_FGC
    aplicado = {k: w * valor for k, w in pesos.items() if PRODUTOS[k]["garantia"] == "FGC" and w > 0}
    saldo = {k: _saldo_no_vencimento(k, v, prazo) for k, v in aplicado.items()}
    total = C.instituicoes_fgc(list(saldo.values()), limite)
    soma_aplicado = sum(aplicado.values())
    fator = total["saldo_garantido"] / soma_aplicado if soma_aplicado else 1.0
    return {"aplicado": round(soma_aplicado, 2), "no_vencimento": total["saldo_garantido"], "bancos": total["instituicoes"],
            "aplicar_ate_por_banco": round(limite / fator, 2) if soma_aplicado else 0.0,
            "produtos": {k: max(1, math.ceil(v / limite - 1e-9)) for k, v in saldo.items()},
            "acima_teto_global": total["acima_teto_global"]}


def _alertas(valor, prazo, perfil, pesos, classes, rv, risco_medio, credito, tem_reserva, gasto_mensal, retornos, fgc=None):
    out = []

    def add(nivel, texto):
        out.append({"nivel": nivel, "texto": texto})

    teto = teto_rv(perfil, prazo)
    if rv > teto + 0.005:
        if prazo <= 2:
            add("erro", f"{rv:.0%} em renda variável para dinheiro de {_rotulo_prazo(prazo)}: o risco de precisar vender na baixa é alto. O indicado é zero.")
        else:
            add("erro", f"{rv:.0%} em renda variável passa do limite de {teto:.0%} para perfil {perfil} neste prazo.")
    if risco_medio > LIMITES[perfil]["risco_medio"] + 0.01:
        add("erro", f"Risco médio {risco_medio:.1f} acima do adequado ao perfil {perfil} ({LIMITES[perfil]['risco_medio']:.1f}).")
    for pid, w in pesos.items():
        motivo = produto_permitido(pid, perfil, prazo)
        if motivo and not (CLASSES[PRODUTOS[pid]["classe"]]["rv"] and prazo <= 2):
            add("erro", f"{PRODUTOS[pid]['nome']}: {motivo}.")
        if 0 < w * valor < PRODUTOS[pid]["minimo"] - 0.01:
            add("alerta", f"{PRODUTOS[pid]['nome']}: {_brl(w * valor)} fica abaixo do mínimo prático de {_brl(PRODUTOS[pid]['minimo'])}; "
                          "junte com outro produto da mesma classe.")
        if w > 0.5 and PRODUTOS[pid]["garantia"] != "Tesouro" and len(pesos) > 1:
            add("alerta", f"{PRODUTOS[pid]['nome']} concentra {w:.0%} da carteira.")
    if credito > LIMITE_CREDITO + 1e-6:
        add("alerta", f"{credito:.0%} em crédito privado sem FGC; o recomendado é até 15%, espalhado em vários emissores.")
    reserva, _ = reserva_necessaria(valor, tem_reserva, gasto_mensal)
    liquido_seguro = sum(w for k, w in pesos.items() if PRODUTOS[k]["liquidez_dias"] <= 1 and PRODUTOS[k]["risco"] == 1) * valor
    if fgc and fgc["bancos"] >= 2:
        add("info", f"Produtos com FGC: {_brl(fgc['aplicado'])} hoje, perto de {_brl(fgc['no_vencimento'])} no vencimento. "
                    f"O FGC cobre R$ 250 mil por banco contando os rendimentos: use pelo menos {fgc['bancos']} bancos de grupos "
                    f"diferentes, com até {_brl(fgc['aplicar_ate_por_banco'])} aplicados em cada um.")
    if fgc and fgc["acima_teto_global"]:
        add("alerta", "O saldo com FGC passa de R$ 1 milhão no vencimento, e o FGC paga no máximo R$ 1 milhão por CPF a cada 4 anos. "
                      "Prefira Tesouro para o excedente.")
    if reserva and liquido_seguro < reserva * 0.995 - 1:
        add("erro", f"A reserva de emergência pede R$ {reserva:,.0f} em liquidez diária e baixo risco; hoje há R$ {liquido_seguro:,.0f}.".replace(",", "."))
    if prazo >= 0.5 and pesos.get("cdb_liquidez", 0) * valor > reserva + 1 and "lci_lca" not in pesos:
        ganho = retorno_produto("lci_lca", prazo) - retorno_produto("cdb_liquidez", prazo)
        if ganho > 0:
            add("info", f"Fora da reserva, LCI/LCA de 92% do CDI rende cerca de {ganho * 100:.1f} p.p. ao ano a mais que o CDB 100% neste prazo.".replace(".", ",", 1))
    if not any(a["nivel"] in ("erro", "alerta") for a in out):
        out.insert(0, {"nivel": "ok", "texto": "Divisão dentro do seu perfil e do prazo, com reserva e liquidez adequadas."})
    return out


def catalogo(perfil: str, prazo: float) -> dict:
    prods = []
    for pid, p in PRODUTOS.items():
        prods.append({"id": pid, "classe": p["classe"], "nome": p["nome"], "descricao": p["descricao"], "risco": p["risco"],
                      "liquidez_dias": p["liquidez_dias"], "garantia": p["garantia"], "ir": p["ir"], "minimo": p["minimo"],
                      "pagamento": p["pagamento"],
                      "retorno_liquido_aa": round(retorno_produto(pid, prazo), 5),
                      "bloqueio": produto_permitido(pid, perfil, prazo)})
    return {"classes": [{"id": c, **v} for c, v in CLASSES.items()], "produtos": prods,
            "premissas": {"data": P["data"], "fonte": P["fonte"], "cdi_medio": round(cdi_medio(prazo), 5),
                          "ipca_medio": round(ipca_medio(prazo), 5), "ipca_real": P["ipca_real"],
                          "prefixado": P["prefixado_curto"] if prazo <= 3 else P["prefixado_longo"]},
            "limite_regulatorio": dict(LIMITE_REGULATORIO)}
