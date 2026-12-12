"""
Investimento dos Guri: calculadoras complementares (matemática financeira, títulos públicos,
derivativos, fundos, previdência, IRPF mensal, finanças pessoais, carteira e risco).

Uso em Python:
    import sys; sys.path.insert(0, "scripts"); from calc import *
Uso por linha de comando (argumentos em JSON):
    python3 scripts/calc.py pmt '{"principal": 30000, "taxa": 0.02, "n": 24}'
    python3 scripts/calc.py --listar

Regras com data: ver REGRAS_DATA_REFERENCIA em consultor.py e references/normas-vigentes.md.
Taxas sempre em decimal (0.12 = 12%). Prazo em períodos da taxa, salvo indicação.
"""
from __future__ import annotations

import json
import math
import os
import sys
from decimal import ROUND_HALF_UP, Decimal
from statistics import NormalDist

import numpy as np
from scipy.optimize import brentq, minimize

try:  # dentro do pacote da API
    from .consultor import aliquota_previdencia_regressiva, aliquota_ir_renda_fixa, cupons_semestrais, dias_uteis
except ImportError:  # uso avulso como script
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from consultor import aliquota_previdencia_regressiva, aliquota_ir_renda_fixa, cupons_semestrais, dias_uteis  # noqa: E402

_N = NormalDist()

# ---------------------------------------------------------------------------
# Parâmetros 2026 (conferir em janeiro de cada ano)
# ---------------------------------------------------------------------------
# IRPF mensal: Lei 15.191/2025 (tabela) + Lei 15.270/2025 (redução desde jan/2026)
IRPF_TABELA_MENSAL = [(2428.80, 0.0, 0.0), (2826.65, 0.075, 182.16), (3751.05, 0.15, 394.16),
                      (4664.68, 0.225, 675.49), (math.inf, 0.275, 908.73)]
IRPF_REDUCAO_LIMITE_TOTAL = 5000.00
IRPF_REDUCAO_MAX = 312.89
IRPF_REDUCAO_LIMITE_PARCIAL = 7350.00
IRPF_REDUCAO_A, IRPF_REDUCAO_B = 978.62, 0.133145
IRPF_DEPENDENTE_MES = 189.59
IRPF_DESCONTO_SIMPLIFICADO_MES = 607.20
PGBL_LIMITE_DEDUCAO = 0.12
# INSS empregado 2026: Portaria Interministerial MPS/MF 13/2026 (faixas progressivas)
INSS_FAIXAS_2026 = [(1621.00, 0.075), (2902.84, 0.09), (4354.27, 0.12), (8475.55, 0.14)]
# Crédito PF
IOF_CREDITO_DIARIO_PF = 0.000082   # 0,0082% ao dia, até 365 dias
IOF_CREDITO_ADICIONAL = 0.0038     # 0,38% fixo
CHEQUE_ESPECIAL_TETO_AM = 0.08     # teto de 8% ao mês
# Títulos públicos
NTNF_CUPOM = 48.8088               # 10% a.a. em base semestral sobre R$ 1.000
NTNB_CUPOM = 0.029563              # 6% a.a. em base semestral


# ---------------------------------------------------------------------------
# Matemática financeira
# ---------------------------------------------------------------------------
def vf(vp: float, taxa: float, n: float, pmt: float = 0.0, antecipado: bool = False) -> float:
    """Valor futuro de um valor presente e de uma série uniforme (postecipada por padrão)."""
    f = (1 + taxa) ** n
    serie = pmt * n if taxa == 0 else pmt * (f - 1) / taxa
    if antecipado:
        serie *= 1 + taxa
    return vp * f + serie


def vp(vf: float, taxa: float, n: float, pmt: float = 0.0, antecipado: bool = False) -> float:
    """Valor presente de um valor futuro e de uma série uniforme."""
    d = (1 + taxa) ** -n
    serie = pmt * n if taxa == 0 else pmt * (1 - d) / taxa
    if antecipado:
        serie *= 1 + taxa
    return vf * d + serie


def vpl(taxa: float, fluxos: list[float]) -> float:
    """Valor presente líquido; fluxos[0] é a data zero (normalmente negativo)."""
    return sum(c / (1 + taxa) ** t for t, c in enumerate(fluxos))


def raizes_reais(f, lo: float = -0.99, hi: float = 10.0, passos: int = 400) -> list[float]:
    """Todas as taxas em [lo, hi] onde f troca de sinal (M18). Varre uma grade em 1+r e refina cada
    intervalo com brentq; pontos em que f estoura (taxa muito negativa em prazo longo) ficam de fora."""
    def seguro(x):
        try:
            v = f(x)
        except (OverflowError, ZeroDivisionError):
            return math.nan
        return v if math.isfinite(v) else math.nan

    xs = sorted(set([float(x) - 1 for x in np.geomspace(1 + lo, 1 + hi, passos)] + [0.0]))
    vals = [seguro(x) for x in xs]
    raizes = []
    for a, b, fa, fb in zip(xs, xs[1:], vals, vals[1:]):
        if math.isnan(fa) or math.isnan(fb):
            continue
        if fa == 0:
            raizes.append(a)
        elif fa * fb < 0:
            raizes.append(brentq(seguro, a, b, xtol=1e-12))
    if vals[-1] == 0:
        raizes.append(xs[-1])
    return sorted({round(r, 10) for r in raizes})


def escolher_raiz(raizes: list[float]) -> float:
    """Com mais de uma taxa possível, fica a mais perto de zero (a de menor efeito de juros)."""
    if not raizes:
        raise ValueError("nenhuma taxa zera os fluxos entre -99% e 1000% por período")
    return min(raizes, key=abs)


def tir(fluxos: list[float], lo: float = -0.99, hi: float = 10.0) -> float:
    """Taxa interna de retorno por período. Exige troca de sinal; com várias raízes, a mais perto de zero."""
    if not (min(fluxos) < 0 < max(fluxos)):
        raise ValueError("fluxos precisam ter entradas e saídas")
    return escolher_raiz(raizes_reais(lambda r: vpl(r, fluxos), lo, hi))


def desconto_comercial(valor_nominal: float, taxa_periodo: float, periodos: float) -> dict:
    """Desconto simples comercial (por fora) e racional (por dentro); taxa efetiva do desconto."""
    d_com = valor_nominal * taxa_periodo * periodos
    liq_com = valor_nominal - d_com
    liq_rac = valor_nominal / (1 + taxa_periodo * periodos)
    efetiva_simples = d_com / liq_com / periodos
    efetiva_composta = (valor_nominal / liq_com) ** (1 / periodos) - 1
    return {"desconto_comercial": d_com, "valor_liquido_comercial": liq_com,
            "desconto_racional": valor_nominal - liq_rac, "valor_liquido_racional": liq_rac,
            "taxa_efetiva_simples_periodo": efetiva_simples,
            "taxa_efetiva_composta_periodo": efetiva_composta}


def payback(investimento: float, fluxos: list[float], taxa: float | None = None) -> dict:
    """Payback simples e, se taxa informada, descontado (em períodos, com fração linear)."""
    def _pb(fl):
        acum = -investimento
        for t, c in enumerate(fl, start=1):
            if acum + c >= 0:
                return t - 1 + (-acum / c if c else 0)
            acum += c
        return None
    out = {"simples": _pb(fluxos)}
    if taxa is not None:
        out["descontado"] = _pb([c / (1 + taxa) ** t for t, c in enumerate(fluxos, start=1)])
    return out


def pmt(principal: float, taxa: float, n: int) -> float:
    """Prestação da tabela Price (série postecipada)."""
    return principal / n if taxa == 0 else principal * taxa / (1 - (1 + taxa) ** -n)


def _cent(v) -> Decimal:
    return Decimal(str(v)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _cronograma(principal: float, taxa: float, n: int, amortizacao) -> dict:
    """Cronograma em centavos (M19): juros de cada mês arredondados, a última parcela leva o saldo
    que sobrou, e a soma das amortizações fecha exatamente o valor financiado."""
    tx, saldo, linhas = Decimal(str(taxa)), _cent(principal), []
    for k in range(1, n + 1):
        j = _cent(saldo * tx)
        a = saldo if k == n else min(amortizacao(j), saldo)
        saldo -= a
        linhas.append({"parcela": k, "prestacao": float(a + j), "juros": float(j), "amortizacao": float(a),
                       "saldo": float(saldo)})
    total = sum(_cent(l["prestacao"]) for l in linhas)
    return {"linhas": linhas, "total_pago": float(total), "total_juros": float(total - _cent(principal))}


def tabela_price(principal: float, taxa: float, n: int) -> dict:
    p = _cent(pmt(principal, taxa, n))
    return _cronograma(principal, taxa, n, lambda juros: p - juros)


def tabela_sac(principal: float, taxa: float, n: int) -> dict:
    a = _cent(principal / n)
    return _cronograma(principal, taxa, n, lambda juros: a)


def cet(valor_liberado: float, parcelas: list[float] | float, n: int | None = None,
        custos_iniciais: float = 0.0) -> dict:
    """CET: TIR do que efetivamente entra (liberado - tarifas, IOF, seguros) contra as parcelas."""
    if not isinstance(parcelas, list):
        parcelas = [float(parcelas)] * int(n)
    m = tir([valor_liberado - custos_iniciais] + [-p for p in parcelas])
    return {"cet_am": m, "cet_aa": (1 + m) ** 12 - 1}


def cet_regulamentar(valor_liberado: float, parcelas: list[tuple[int, float]]) -> float:
    """CET anual pelo art. 4o da Res. CMN 4.881/2020: expoente de dias corridos/365.

    parcelas: pares (dias corridos desde o desembolso, valor pago). Resolve por bisseção
    a taxa anual i tal que a soma das parcelas descontadas por (1+i)^(dias/365) seja o liberado.
    """
    if valor_liberado <= 0:
        raise ValueError("valor liberado deve ser positivo")
    if not parcelas:
        raise ValueError("informe ao menos uma parcela")
    for dias, valor in parcelas:
        if dias <= 0:
            raise ValueError("toda parcela deve vencer depois do desembolso (dias corridos > 0)")
        if valor <= 0:
            raise ValueError("parcelas devem ser positivas")
    soma = sum(p[1] for p in parcelas)
    if soma <= valor_liberado:
        raise ValueError("a soma das parcelas deve superar o valor liberado")

    def _vpl(i: float) -> float:
        return sum(valor / (1 + i) ** (dias / 365) for dias, valor in parcelas) - valor_liberado

    lo, hi = 0.0, 10.0
    if _vpl(hi) > 0:
        raise ValueError("parcelas não alcançam uma CET anual dentro do intervalo suportado")
    for _ in range(200):
        meio = (lo + hi) / 2
        if _vpl(meio) > 0:
            lo = meio
        else:
            hi = meio
    return (lo + hi) / 2


def iof_credito_pf(principal: float, dias: int) -> float:
    return principal * (IOF_CREDITO_DIARIO_PF * min(dias, 365) + IOF_CREDITO_ADICIONAL)


def custo_cheque_especial(saldo_devedor: float, taxa_am: float, dias: int) -> dict:
    """Juros compostos pró-rata (mês de 30 dias) + IOF PF; alerta se a taxa passa do teto."""
    juros = saldo_devedor * ((1 + taxa_am) ** (dias / 30) - 1)
    iof = iof_credito_pf(saldo_devedor, dias)
    total = juros + iof
    return {"juros": juros, "iof": iof, "custo_total": total,
            "custo_efetivo_periodo": total / saldo_devedor,
            "custo_efetivo_am": (1 + total / saldo_devedor) ** (30 / dias) - 1,
            "acima_do_teto": taxa_am > CHEQUE_ESPECIAL_TETO_AM}


def ranking_dividas(dividas: list[dict]) -> dict:
    """dividas: [{nome, saldo, taxa_am, parcela?}]. Avalanche (maior taxa) e bola de neve (menor saldo)."""
    av = sorted(dividas, key=lambda d: -float(d["taxa_am"]))
    bn = sorted(dividas, key=lambda d: float(d["saldo"]))
    juros_mes = sum(float(d["saldo"]) * float(d["taxa_am"]) for d in dividas)
    return {"avalanche": [d["nome"] for d in av], "bola_de_neve": [d["nome"] for d in bn],
            "juros_mensais_totais": juros_mes,
            "taxa_media_ponderada_am": juros_mes / max(sum(float(d["saldo"]) for d in dividas), 1e-9)}


# ---------------------------------------------------------------------------
# Títulos públicos e análise de títulos
# ---------------------------------------------------------------------------
def preco_ltn(taxa_aa: float, du: int, face: float = 1000.0) -> float:
    return face / (1 + taxa_aa) ** (du / 252)


def preco_ntnf(taxa_aa: float, du_fluxos: list[int], face: float = 1000.0, cupom: float = NTNF_CUPOM) -> float:
    """du_fluxos: dias úteis até cada cupom; o último inclui o principal."""
    pu = sum(cupom / (1 + taxa_aa) ** (du / 252) for du in du_fluxos)
    return pu + face / (1 + taxa_aa) ** (du_fluxos[-1] / 252)


def preco_ntnb(taxa_real_aa: float, du_fluxos: list[int], vna: float, com_cupom: bool = True) -> dict:
    """NTN-B (com cupom) ou NTN-B Principal (com_cupom=False, du_fluxos=[du_vencimento])."""
    cup = NTNB_CUPOM if com_cupom else 0.0
    cot = sum(cup / (1 + taxa_real_aa) ** (du / 252) for du in du_fluxos)
    cot += 1 / (1 + taxa_real_aa) ** (du_fluxos[-1] / 252)
    return {"cotacao": cot, "pu": cot * vna}


def _pv(fluxos, y):
    return sum(c / (1 + y) ** t for t, c in fluxos)


def ytm(preco: float, fluxos: list[tuple[float, float]]) -> float:
    """fluxos: [(t_em_anos, valor)]. Taxa anual que iguala o preço ao valor presente."""
    return brentq(lambda y: _pv(fluxos, y) - preco, -0.95, 5.0)


def duration(fluxos: list[tuple[float, float]], taxa_aa: float) -> dict:
    p = _pv(fluxos, taxa_aa)
    mac = sum(t * c / (1 + taxa_aa) ** t for t, c in fluxos) / p
    return {"preco": p, "macaulay": mac, "modificada": mac / (1 + taxa_aa)}


def convexidade(fluxos: list[tuple[float, float]], taxa_aa: float) -> float:
    p = _pv(fluxos, taxa_aa)
    return sum(t * (t + 1) * c / (1 + taxa_aa) ** (t + 2) for t, c in fluxos) / p


def variacao_preco(dmod: float, delta_taxa: float, convex: float = 0.0) -> float:
    """ΔP/P ≈ -Dmod·Δy + ½·C·Δy²."""
    return -dmod * delta_taxa + 0.5 * convex * delta_taxa ** 2


# ---------------------------------------------------------------------------
# Derivativos
# ---------------------------------------------------------------------------
def black_scholes(S: float, K: float, T: float, r: float, sigma: float, tipo: str = "call",
                  q: float = 0.0, r_composta: bool = True) -> dict:
    """Opção europeia. T em anos; r anual (composta por padrão, convertida para contínua)."""
    rc = math.log(1 + r) if r_composta else r
    d1 = (math.log(S / K) + (rc - q + sigma ** 2 / 2) * T) / (sigma * math.sqrt(T))
    d2 = d1 - sigma * math.sqrt(T)
    N, n = _N.cdf, _N.pdf
    df, dq = math.exp(-rc * T), math.exp(-q * T)
    if tipo == "call":
        preco, delta = S * dq * N(d1) - K * df * N(d2), dq * N(d1)
        rho = K * T * df * N(d2) / 100
    else:
        preco, delta = K * df * N(-d2) - S * dq * N(-d1), -dq * N(-d1)
        rho = -K * T * df * N(-d2) / 100
    gamma = dq * n(d1) / (S * sigma * math.sqrt(T))
    vega = S * dq * n(d1) * math.sqrt(T) / 100
    return {"preco": preco, "delta": delta, "gamma": gamma, "vega_por_1pp": vega, "rho_por_1pp": rho,
            "d1": d1, "d2": d2}


def binomial_call(S: float, K: float, T: float, r: float, sigma: float, passos: int = 100,
                  tipo: str = "call", americana: bool = False, r_composta: bool = True) -> float:
    """Árvore Cox-Ross-Rubinstein (call ou put; europeia ou americana)."""
    rc = math.log(1 + r) if r_composta else r
    dt = T / passos
    u = math.exp(sigma * math.sqrt(dt)); d = 1 / u
    p = (math.exp(rc * dt) - d) / (u - d)
    disc = math.exp(-rc * dt)
    ex = (lambda s: max(s - K, 0)) if tipo == "call" else (lambda s: max(K - s, 0))
    v = [ex(S * u ** j * d ** (passos - j)) for j in range(passos + 1)]
    for i in range(passos - 1, -1, -1):
        v = [disc * (p * v[j + 1] + (1 - p) * v[j]) for j in range(i + 1)]
        if americana:
            v = [max(v[j], ex(S * u ** j * d ** (i - j))) for j in range(i + 1)]
    return v[0]


def payoff_opcao(tipo: str, posicao: str, strike: float, premio: float, precos: list[float]) -> dict:
    """Resultado no vencimento por unidade. tipo call|put; posicao compra|venda."""
    sinal = 1 if posicao == "compra" else -1
    f = (lambda s: max(s - strike, 0)) if tipo == "call" else (lambda s: max(strike - s, 0))
    res = [(s, sinal * (f(s) - premio)) for s in precos]
    be = strike + premio if tipo == "call" else strike - premio
    return {"resultado": res, "ponto_de_equilibrio": be,
            "perda_maxima": premio if posicao == "compra" else (math.inf if tipo == "call" else strike - premio),
            "ganho_maximo": (math.inf if tipo == "call" else strike - premio) if posicao == "compra" else premio}


# ---------------------------------------------------------------------------
# Fundos
# ---------------------------------------------------------------------------
def taxa_performance(cota_base: float, cota_final: float, retorno_benchmark: float,
                     percentual: float = 0.20, qtd_cotas: float = 1.0) -> dict:
    """Cobra sobre o que excede o benchmark, só acima da linha d'água (cota_base = última cota
    em que houve cobrança, ou cota inicial). Retorna valor por cota e total."""
    alvo = cota_base * (1 + retorno_benchmark)
    excesso = max(cota_final - alvo, 0.0) if cota_final > cota_base else 0.0
    taxa = excesso * percentual
    return {"cota_benchmark": alvo, "excesso_por_cota": excesso, "taxa_por_cota": taxa,
            "taxa_total": taxa * qtd_cotas, "cota_liquida": cota_final - taxa}


def custo_total_fundo(taxa_adm: float, taxa_adm_investidos: float = 0.0, outras_despesas: float = 0.0,
                      performance_esperada: float = 0.0, retorno_bruto: float | None = None) -> dict:
    """Soma as camadas (FIC + fundos investidos + despesas + performance estimada) em % a.a."""
    total = taxa_adm + taxa_adm_investidos + outras_despesas + performance_esperada
    out = {"custo_total_aa": total}
    if retorno_bruto is not None:
        out["retorno_liquido_de_taxas_aa"] = (1 + retorno_bruto) * (1 - total) - 1
        out["fatia_do_retorno_consumida"] = total / retorno_bruto if retorno_bruto > 0 else None
    return out


def fundo_vs_direto(valor: float, taxa_bruta_aa: float, anos: float, taxa_adm: float = 0.0,
                    come_cotas: float = 0.15, ir_final: float | None = None) -> dict:
    """Fundo com come-cotas semestral x título direto com IR só no resgate (mesma taxa bruta).
    Simplificação: semestres iguais; o fundo complementa até a alíquota final no resgate."""
    if ir_final is None:
        ir_final = aliquota_ir_renda_fixa(int(anos * 365))
    sem = int(round(anos * 2))
    r_sem = ((1 + taxa_bruta_aa) * (1 - taxa_adm)) ** 0.5 - 1
    saldo, base, pago = valor, valor, 0.0
    for _ in range(sem):
        saldo *= 1 + r_sem
        cc = max(saldo - base, 0) * come_cotas
        saldo -= cc; pago += cc; base = saldo
    ir_total = max((saldo + pago - valor) * ir_final - pago, 0)
    fundo = saldo - ir_total
    bruto_direto = valor * (1 + taxa_bruta_aa) ** anos
    direto = bruto_direto - (bruto_direto - valor) * ir_final
    return {"fundo_liquido": fundo, "direto_liquido": direto, "diferenca": direto - fundo,
            "come_cotas_pago": pago, "aliquota_final": ir_final}


def indicadores_fii(preco: float, rendimentos_12m: float, vp_cota: float,
                    ultimo_rendimento: float | None = None, taxa_referencia_liquida: float | None = None) -> dict:
    dy = rendimentos_12m / preco
    out = {"dy_12m": dy, "p_vp": preco / vp_cota}
    if ultimo_rendimento is not None:
        out["dy_mensal"] = ultimo_rendimento / preco
        out["dy_anualizado_ultimo"] = (1 + ultimo_rendimento / preco) ** 12 - 1
    if taxa_referencia_liquida is not None:
        out["premio_sobre_referencia"] = dy - taxa_referencia_liquida
    return out


def indicadores_acao(preco: float, lpa: float | None = None, vpa: float | None = None,
                     dividendos_12m: float | None = None, acoes: float | None = None,
                     lucro_liquido: float | None = None, patrimonio: float | None = None,
                     ebitda: float | None = None, divida_liquida: float | None = None,
                     receita: float | None = None) -> dict:
    out = {}
    if lpa: out["p_l"] = preco / lpa
    if vpa: out["p_vp"] = preco / vpa
    if dividendos_12m is not None: out["dividend_yield"] = dividendos_12m / preco
    if lpa and dividendos_12m is not None: out["payout"] = dividendos_12m / lpa
    if lucro_liquido is not None and patrimonio: out["roe"] = lucro_liquido / patrimonio
    if acoes:
        vm = preco * acoes
        out["valor_de_mercado"] = vm
        if ebitda and divida_liquida is not None:
            out["ev"] = vm + divida_liquida
            out["ev_ebitda"] = (vm + divida_liquida) / ebitda
    if ebitda and divida_liquida is not None: out["divida_liquida_ebitda"] = divida_liquida / ebitda
    if receita and lucro_liquido is not None: out["margem_liquida"] = lucro_liquido / receita
    return out


# ---------------------------------------------------------------------------
# IRPF mensal 2026 e previdência
# ---------------------------------------------------------------------------
def inss_empregado(salario: float) -> float:
    """Contribuição progressiva do empregado (tabela 2026), limitada ao teto."""
    total, ant = 0.0, 0.0
    for lim, aliq in INSS_FAIXAS_2026:
        if salario > ant:
            total += (min(salario, lim) - ant) * aliq
        ant = lim
    return total


def ir_progressivo_mensal(base: float) -> float:
    """Imposto pela tabela mensal (sem a redução da Lei 15.270)."""
    for lim, aliq, ded in IRPF_TABELA_MENSAL:
        if base <= lim:
            return max(base * aliq - ded, 0.0)
    return 0.0


def reducao_lei_15270(rendimento_tributavel: float, imposto: float) -> float:
    if rendimento_tributavel <= IRPF_REDUCAO_LIMITE_TOTAL:
        red = IRPF_REDUCAO_MAX
    elif rendimento_tributavel <= IRPF_REDUCAO_LIMITE_PARCIAL:
        red = IRPF_REDUCAO_A - IRPF_REDUCAO_B * rendimento_tributavel
    else:
        red = 0.0
    return min(max(red, 0.0), imposto)


def ir_mensal_2026(rendimento_tributavel: float, dependentes: int = 0, inss: float | None = None,
                   pensao: float = 0.0, previdencia_privada: float = 0.0, outras_deducoes: float = 0.0) -> dict:
    """IRRF mensal de salário em 2026: escolhe o maior entre deduções legais e o desconto
    simplificado, aplica a tabela e a redução da Lei 15.270/2025."""
    if inss is None:
        inss = inss_empregado(rendimento_tributavel)
    legais = inss + dependentes * IRPF_DEPENDENTE_MES + pensao + previdencia_privada + outras_deducoes
    deducao = max(legais, IRPF_DESCONTO_SIMPLIFICADO_MES)
    base = max(rendimento_tributavel - deducao, 0.0)
    imp = ir_progressivo_mensal(base)
    imp = round(imp, 2)
    red = round(reducao_lei_15270(rendimento_tributavel, imp), 2)
    return {"inss": round(inss, 2), "deducao_usada": deducao,
            "modo": "simplificado" if deducao == IRPF_DESCONTO_SIMPLIFICADO_MES and legais < deducao else "legais",
            "base": base, "imposto_tabela": imp, "reducao": red, "irrf": imp - red,
            "aliquota_efetiva": (imp - red) / rendimento_tributavel if rendimento_tributavel else 0.0}


def aliquota_marginal_mensal(base: float) -> float:
    for lim, aliq, _ in IRPF_TABELA_MENSAL:
        if base <= lim:
            return aliq
    return 0.275


def previdencia_valor_liquido(aporte: float, anos: float, retorno_bruto_aa: float, carregamento: float = 0.0,
                              taxa_adm: float = 0.0, plano: str = "VGBL", regime: str = "regressivo",
                              aliquota_progressiva: float = 0.15) -> dict:
    """Aporte único. Saldo = aporte·(1-carregamento)·[(1+r)(1-adm)]^anos.
    IR: VGBL só sobre o rendimento (saldo - aporte); PGBL sobre o total."""
    saldo = aporte * (1 - carregamento) * ((1 + retorno_bruto_aa) * (1 - taxa_adm)) ** anos
    base = saldo if plano.upper() == "PGBL" else max(saldo - aporte, 0.0)
    aliq = aliquota_previdencia_regressiva(anos) if regime == "regressivo" else aliquota_progressiva
    ir = base * aliq
    return {"saldo_bruto": saldo, "base_ir": base, "aliquota": aliq, "ir": ir, "liquido": saldo - ir}


def pgbl_vs_vgbl(renda_bruta_anual: float, aporte_anual: float, anos: float, retorno_aa: float,
                 modelo_completo: bool = True, contribui_inss: bool = True,
                 aliquota_marginal: float = 0.275, regime: str = "regressivo") -> dict:
    """Compara aporte anual constante, feito no fim de cada ano. No PGBL, a restituição (parte dedutível
    x alíquota marginal) chega no ano seguinte e é reinvestida em VGBL. Na tabela regressiva cada aporte
    é um lote com a própria idade no resgate: o último paga 35%, não a alíquota do prazo total."""
    dedutivel = min(aporte_anual, PGBL_LIMITE_DEDUCAO * renda_bruta_anual) if (modelo_completo and contribui_inss) else 0.0
    restituicao = dedutivel * aliquota_marginal
    n = int(round(anos))

    def aliq(idade: int) -> float:
        return aliquota_previdencia_regressiva(idade) if regime == "regressivo" else 0.15

    def lotes(valor: float, quantos: int):
        """(saldo no resgate, valor aportado, alíquota) de cada lote; o último lote tem idade 0."""
        return [(valor * (1 + retorno_aa) ** idade, valor, aliq(idade)) for idade in range(quantos - 1, -1, -1)]

    def vgbl_liquido(valor: float, quantos: int) -> float:  # IR só sobre o rendimento de cada lote
        return sum(s - max(s - v, 0) * a for s, v, a in lotes(valor, quantos))

    aportes = lotes(aporte_anual, n)
    vgbl = vgbl_liquido(aporte_anual, n)
    pgbl = sum(s * (1 - a) for s, _, a in aportes) + (vgbl_liquido(restituicao, n - 1) if n > 1 else 0.0)
    efetiva = sum(s * a for s, _, a in aportes) / sum(s for s, _, _ in aportes)
    rec = "PGBL" if pgbl > vgbl else "VGBL"
    return {"parte_dedutivel_ano": dedutivel, "restituicao_ano": restituicao, "aliquota_efetiva_resgate": efetiva,
            "pgbl_liquido": pgbl, "vgbl_liquido": vgbl, "melhor": rec,
            "observacao": "PGBL só faz sentido com declaração completa e contribuição ao INSS ou regime próprio; acima de 12% da renda, o excedente vai melhor em VGBL."}


def renda_atuarial(saldo: float, taxa_juros_aa: float, meses: int | None = None,
                   anos_sobrevida: float | None = None) -> dict:
    """Renda mensal por prazo certo (meses) ou vitalícia aproximada pela sobrevida esperada.
    A seguradora usa tábua biométrica e carregamentos; o resultado é uma estimativa."""
    n = meses if meses else int(round(anos_sobrevida * 12))
    i = (1 + taxa_juros_aa) ** (1 / 12) - 1
    return {"meses": n, "taxa_am": i, "renda_mensal": pmt(saldo, i, n)}


# ---------------------------------------------------------------------------
# Finanças pessoais
# ---------------------------------------------------------------------------
def diagnostico_financeiro(renda_liquida: float, despesas_fixas: float, despesas_variaveis: float,
                           parcelas_dividas: float = 0.0, reserva_atual: float = 0.0,
                           ativos: float = 0.0, dividas_totais: float = 0.0) -> dict:
    gasto = despesas_fixas + despesas_variaveis + parcelas_dividas
    sobra = renda_liquida - gasto
    comp = parcelas_dividas / renda_liquida if renda_liquida else 0.0
    meses = reserva_atual / (despesas_fixas + despesas_variaveis) if (despesas_fixas + despesas_variaveis) else 0.0
    alertas = []
    if sobra < 0: alertas.append("orçamento deficitário: cortar gastos ou renegociar dívidas antes de investir")
    if comp > 0.30: alertas.append("comprometimento com dívidas acima de 30% da renda")
    if meses < 3: alertas.append("reserva de emergência abaixo de 3 meses de despesas")
    if renda_liquida and sobra / renda_liquida < 0.10 and sobra >= 0: alertas.append("taxa de poupança abaixo de 10%")
    return {"sobra_mensal": sobra, "taxa_poupanca": sobra / renda_liquida if renda_liquida else 0.0,
            "comprometimento_dividas": comp, "meses_de_reserva": meses,
            "patrimonio_liquido": ativos - dividas_totais, "alertas": alertas}


def reserva_emergencia(despesa_mensal: float, vinculo: str = "clt", dependentes: int = 0) -> dict:
    """Faixa de meses conforme estabilidade (servidor 3-6, CLT 6, autônomo 6-12, empresário 12);
    dependentes empurram para o topo da faixa."""
    faixas = {"servidor": (3, 6), "clt": (6, 6), "autonomo": (6, 12), "empresario": (12, 12)}
    lo, hi = faixas.get(vinculo, (6, 12))
    meses = hi if dependentes > 0 else lo
    return {"meses_minimo": lo, "meses_maximo": hi, "meses_sugeridos": meses,
            "valor_sugerido": meses * despesa_mensal,
            "onde": "Tesouro Selic, CDB com liquidez diária de banco sólido, fundo DI de taxa baixa"}


def independencia_financeira(gasto_mensal: float, taxa_retirada: float = 0.04, patrimonio_atual: float = 0.0,
                             aporte_mensal: float = 0.0, taxa_real_aa: float = 0.04) -> dict:
    """Patrimônio necessário = gasto anual / taxa de retirada (valores de hoje) e prazo para chegar lá."""
    alvo = gasto_mensal * 12 / taxa_retirada
    i = (1 + taxa_real_aa) ** (1 / 12) - 1
    if patrimonio_atual >= alvo:
        m = 0
    elif aporte_mensal <= 0 and i <= 0:
        m = None
    else:
        try:
            m = math.ceil(brentq(lambda k: vf(patrimonio_atual, i, k, aporte_mensal) - alvo, 0, 1200))
        except ValueError:
            m = None
    return {"patrimonio_alvo": alvo, "meses": m, "anos": None if m is None else m / 12}


QUESTIONARIO_PERFIL = {
    "horizonte": {"ate_1_ano": 0, "1_a_3": 1, "3_a_5": 2, "acima_5": 3},
    "objetivo": {"preservar": 0, "renda": 1, "crescer": 2, "maximizar": 3},
    "reacao_queda_20": {"resgata_tudo": 0, "resgata_parte": 1, "mantem": 2, "aplica_mais": 3},
    "conhecimento": {"nenhum": 0, "renda_fixa": 1, "fundos_e_acoes": 2, "derivativos": 3},
    "parcela_patrimonio": {"acima_75": 0, "50_a_75": 1, "25_a_50": 2, "abaixo_25": 3},
    "necessidade_liquidez": {"alta": 0, "media": 1, "baixa": 2, "nenhuma": 3},
}


def perfil_investidor(respostas: dict) -> dict:
    """Questionário simplificado (6 perguntas, 0 a 18 pontos). Regras de veto: quem não aceita
    perda (resgata tudo) ou tem horizonte até 1 ano é conservador, qualquer que seja a soma."""
    pts = sum(QUESTIONARIO_PERFIL[k][v] for k, v in respostas.items() if k in QUESTIONARIO_PERFIL)
    perfil = "conservador" if pts <= 7 else ("moderado" if pts <= 12 else "agressivo")
    veto = respostas.get("reacao_queda_20") == "resgata_tudo" or respostas.get("horizonte") == "ate_1_ano"
    if veto:
        perfil = "conservador"
    return {"pontos": pts, "perfil": perfil, "veto_aplicado": veto,
            "lembrete": "atualizar a cada 24 meses ou quando a situação mudar"}


# ---------------------------------------------------------------------------
# Carteira e risco
# ---------------------------------------------------------------------------
def metricas_risco(retornos: list[float], rf: float = 0.0, bench: list[float] | None = None,
                   periodos_ano: int = 12) -> dict:
    """retornos e rf por período. Anualiza vol por raiz do número de períodos.

    V2-23: inclui cota inicial 1.0 na curva de patrimônio para o cálculo de drawdown máximo,
    sem acrescentar retorno zero à amostra de volatilidade. Com menos de 2 observações,
    volatilidade_anual e sharpe retornam None.
    """
    r = np.asarray(retornos, float)
    if len(r) == 0:
        raise ValueError("informe ao menos um retorno")
    ex = r - rf
    vol = float(r.std(ddof=1)) if len(r) >= 2 else None
    curva = np.cumprod(1 + r)
    curva_com_inicio = np.concatenate(([1.0], curva))
    picos = np.maximum.accumulate(curva_com_inicio)
    # O pico acumulado começa em 1, mesmo quando a primeira cota cai a zero.
    dd = float(np.min(curva_com_inicio / picos - 1))
    neg = np.minimum(ex, 0)
    downside = math.sqrt(float((neg ** 2).mean()))
    ann = math.sqrt(periodos_ano)
    ultimo = float(curva[-1])
    out: dict = {
        "retorno_acumulado": ultimo - 1.0,
        "retorno_anualizado": (ultimo ** (periodos_ano / len(r)) - 1.0) if ultimo >= 0 else -1.0,
        "volatilidade_anual": vol * ann if vol is not None else None,
        "drawdown_maximo": dd,
        "sharpe": float(ex.mean()) / vol * ann if (vol is not None and vol > 0) else None,
        "sortino": float(ex.mean()) / downside * ann if downside else None,
    }
    if bench is not None and len(r) >= 2:
        b = np.asarray(bench, float)
        beta = float(np.cov(r, b, ddof=1)[0, 1] / b.var(ddof=1))
        alfa = float(r.mean() - rf) - beta * float(b.mean() - rf)
        te = float((r - b).std(ddof=1))
        vb = float(b.std(ddof=1))
        out.update({"beta": beta, "alfa_jensen_anual": alfa * periodos_ano,
                    "treynor": float(r.mean() - rf) * periodos_ano / beta if beta else None,
                    "tracking_error": te * ann,
                    "information_ratio": float((r - b).mean()) / te * ann if te else None,
                    "m2_anual": ((float(ex.mean()) / vol) * vb + rf) * periodos_ano if (vol is not None and vol > 0) else None,
                    "correlacao": float(np.corrcoef(r, b)[0, 1])})
    return out


def var_parametrico(valor: float, vol: float, confianca: float = 0.95, horizonte: float = 1.0,
                    media: float = 0.0) -> float:
    """VaR normal: valor·(z·σ·√h - μ·h). vol e média na mesma base de tempo do horizonte unitário."""
    z = _N.inv_cdf(confianca)
    return valor * (z * vol * math.sqrt(horizonte) - media * horizonte)


def var_historico(valor: float, retornos: list[float], confianca: float = 0.95) -> float:
    return -valor * float(np.quantile(np.asarray(retornos, float), 1 - confianca))


def retorno_carteira(pesos: list[float], retornos: list[float]) -> float:
    return float(np.dot(pesos, retornos))


def _cov(vols, correl=None, cov=None):
    if cov is not None:
        return np.asarray(cov, float)
    v = np.asarray(vols, float)
    c = np.eye(len(v)) if correl is None else np.asarray(correl, float)
    return np.outer(v, v) * c


def risco_carteira(pesos: list[float], vols: list[float] | None = None, correl=None, cov=None) -> float:
    w = np.asarray(pesos, float)
    return float(math.sqrt(w @ _cov(vols, correl, cov) @ w))


def fronteira_eficiente(retornos: list[float], vols: list[float] | None = None, correl=None, cov=None,
                        rf: float = 0.0, pontos: int = 15, venda_descoberto: bool = False) -> dict:
    mu = np.asarray(retornos, float)
    S = _cov(vols, correl, cov)
    n = len(mu)
    bnds = None if venda_descoberto else [(0, 1)] * n
    soma1 = {"type": "eq", "fun": lambda w: w.sum() - 1}
    w0 = np.full(n, 1 / n)
    var = lambda w: w @ S @ w
    mv = minimize(var, w0, bounds=bnds, constraints=[soma1]).x
    sh = minimize(lambda w: -(w @ mu - rf) / math.sqrt(w @ S @ w), w0, bounds=bnds, constraints=[soma1]).x
    curva = []
    for alvo in np.linspace(mv @ mu, mu.max(), pontos):
        res = minimize(var, w0, bounds=bnds,
                       constraints=[soma1, {"type": "eq", "fun": lambda w, a=alvo: w @ mu - a}])
        if res.success:
            curva.append({"retorno": float(alvo), "risco": float(math.sqrt(res.fun)), "pesos": res.x.round(4).tolist()})
    f = lambda w: {"pesos": w.round(4).tolist(), "retorno": float(w @ mu), "risco": float(math.sqrt(w @ S @ w))}
    return {"minima_variancia": f(mv), "maximo_sharpe": f(sh), "fronteira": curva}


def alocacao_alvo_volatilidade(vol_risco: float, vol_alvo: float, retorno_risco: float | None = None,
                               taxa_livre: float | None = None) -> dict:
    """Peso no ativo de risco para atingir a volatilidade-alvo, com o resto no ativo sem risco (vol 0).
    Com retornos informados, devolve também o retorno esperado da combinação."""
    w = vol_alvo / vol_risco
    out = {"peso_risco": w, "peso_sem_risco": 1 - w}
    if retorno_risco is not None and taxa_livre is not None:
        out["retorno_esperado"] = w * retorno_risco + (1 - w) * taxa_livre
    return out


def perda_esperada(exposicao: float, pd: float, lgd: float | None = None, recuperacao: float | None = None) -> float:
    if lgd is None:
        lgd = 1 - (recuperacao or 0.0)
    return exposicao * pd * lgd


def spread_justo(recuperacao: float, pd_anual: float | None = None, pd_acumulada: float | None = None,
                 anos: float | None = None, premio_liquidez_bps: float = 0.0) -> float:
    """Aproximação de prova: PD anual x LGD + prêmio de liquidez, em pontos-base.
    Com PD acumulada, a PD anual é aproximada por divisão linear pelo prazo."""
    if pd_anual is None:
        pd_anual = pd_acumulada / anos
    return pd_anual * (1 - recuperacao) * 10_000 + premio_liquidez_bps


def rebalancear(posicoes: dict, alvo: dict, aporte: float = 0.0, apenas_aporte: bool = False,
                banda: float | None = None) -> dict:
    """posicoes: {classe: valor} ou {classe: {"valor", "custo", "aliquota"}} para estimar o IR das vendas.
    banda: só mexe nas classes que saíram mais de X pontos do alvo (ex.: 0.05)."""
    val = {k: (v["valor"] if isinstance(v, dict) else v) for k, v in posicoes.items()}
    total = sum(val.values()) + aporte
    atual = {k: val.get(k, 0) / (total - aporte) if total - aporte else 0 for k in alvo}
    ordens, ir = {}, 0.0
    if apenas_aporte:
        falta = {k: max(alvo[k] * total - val.get(k, 0), 0) for k in alvo}
        s = sum(falta.values())
        ordens = {k: aporte * f / s if s else aporte * alvo[k] for k, f in falta.items()}
    else:
        for k in alvo:
            if banda is not None and abs(atual[k] - alvo[k]) <= banda:
                continue
            ordens[k] = alvo[k] * total - val.get(k, 0)
        for k, o in ordens.items():
            p = posicoes.get(k)
            if o < 0 and isinstance(p, dict) and p.get("custo") is not None:
                lucro_prop = max(p["valor"] - p["custo"], 0) * (-o / p["valor"])
                ir += lucro_prop * p.get("aliquota", 0.15)
    return {"pesos_atuais": atual, "ordens": ordens, "ir_estimado_vendas": ir,
            "dica": "prefira rebalancear com aportes e confira prazos de IR e isenções antes de vender"}


def simular_cppi(valor_inicial: float, piso: float, multiplicador: float, retornos_risco: list[float],
                 retorno_seguro: float) -> list[dict]:
    """Exposição ao risco = m x (carteira - piso), limitada a 100% da carteira; piso cresce à taxa segura."""
    v, f, out = valor_inicial, piso, []
    for r in retornos_risco:
        exp = min(max(multiplicador * (v - f), 0), v)
        v = exp * (1 + r) + (v - exp) * (1 + retorno_seguro)
        f *= 1 + retorno_seguro
        out.append({"exposicao": exp, "carteira": v, "piso": f, "colchao": v - f})
    return out


def backtest_var(perdas: list[float], vars_: list[float], confianca: float = 0.99) -> dict:
    """Conta exceções (perda > VaR), zona de Basileia (para 250 obs a 99%: verde 0-4, amarela 5-9,
    vermelha 10+) e teste de Kupiec (proporção de falhas)."""
    n = len(perdas)
    x = sum(1 for p, v in zip(perdas, vars_) if p > v)
    esperado = n * (1 - confianca)
    p = 1 - confianca
    ph = x / n
    def ll(q):
        return (n - x) * math.log(1 - q) + (x * math.log(q) if x else 0)
    lr = -2 * (ll(p) - (ll(ph) if 0 < ph < 1 else 0))
    from scipy.stats import chi2
    zona = None
    if abs(confianca - 0.99) < 1e-9:
        esc = x * 250 / n
        zona = "verde" if esc <= 4 else ("amarela" if esc <= 9 else "vermelha")
    return {"observacoes": n, "excecoes": x, "esperado": esperado, "zona_basileia": zona,
            "kupiec_lr": lr, "kupiec_p_valor": float(1 - chi2.cdf(lr, 1))}


# ---------------------------------------------------------------------------
# Execução da carteira: FGC por conglomerado, mínimos práticos e custódia do Tesouro
# ---------------------------------------------------------------------------
LIMITE_FGC = 250_000.0            # por CPF, por conglomerado, principal + rendimentos
TETO_GLOBAL_FGC = 1_000_000.0     # por CPF, garantias pagas a cada 4 anos
CUSTODIA_TESOURO_AA = 0.002       # taxa B3 sobre o saldo
ISENCAO_CUSTODIA_SELIC = 10_000.0 # Tesouro Selic: só o saldo acima disso paga custódia

# Valores típicos em dez/2026 para montar a posição de forma diversificada (confira o do produto escolhido).
MINIMOS_PRATICOS = {
    "tesouro_selic": 200.0,         # 1% do título (cerca de R$ 200); o Tesouro Reserva aceita a partir de R$ 1
    "tesouro_outros": 50.0,         # 1% do título
    "cdb_liquidez_diaria": 100.0,
    "cdb": 1_000.0,
    "lci_lca": 1_000.0,
    "debenture": 1_000.0,           # valor unitário perto de R$ 1.000 na maioria das emissões
    "cri_cra": 1_000.0,
    "fundo_di": 100.0,
    "fundo_multimercado": 1_000.0,
    "fii_carteira": 1_000.0,        # 5 ou mais fundos, misturando papel e tijolo
    "etf_ibovespa": 200.0,          # uma cota
    "acoes_carteira": 5_000.0,      # 8 a 12 empresas com peso razoável
    "etf_exterior": 500.0,          # uma cota de ETF de S&P 500 na B3
}


def instituicoes_fgc(saldos_no_vencimento, limite: float = LIMITE_FGC) -> dict:
    """Quantos conglomerados diferentes são precisos para todo o saldo garantido caber no FGC.
    O FGC cobre principal mais rendimentos até a data da intervenção e soma todos os produtos
    garantidos do mesmo conglomerado; por isso a conta usa o saldo esperado no vencimento."""
    saldos = [saldos_no_vencimento] if isinstance(saldos_no_vencimento, (int, float)) else list(saldos_no_vencimento)
    total = float(sum(s for s in saldos if s > 0))
    n = math.ceil(total / limite - 1e-9) if total > 0 else 0
    alertas = []
    if total > TETO_GLOBAL_FGC:
        alertas.append("Saldo garantido acima de R$ 1 milhão: o FGC paga no máximo R$ 1 milhão por CPF a cada 4 anos; "
                       "prefira títulos públicos para o excedente.")
    return {"saldo_garantido": round(total, 2), "instituicoes": n,
            "saldo_por_instituicao": round(total / n, 2) if n else 0.0,
            "acima_teto_global": total > TETO_GLOBAL_FGC, "alertas": alertas}


def fatias_inviaveis(fatias: dict, minimos: dict | None = None) -> dict:
    """fatias: {tipo de MINIMOS_PRATICOS: valor em R$}. Devolve as que ficam abaixo do mínimo prático
    (posição que não dá para montar ou que fica concentrada demais)."""
    m = MINIMOS_PRATICOS if minimos is None else minimos
    return {k: {"valor": v, "minimo": m[k]} for k, v in fatias.items() if 0 < v < m.get(k, 0)}


def custodia_tesouro_aa(saldo: float, selic: bool = False) -> float:
    """Taxa de custódia efetiva ao ano sobre o saldo todo (Tesouro Selic isento até R$ 10 mil)."""
    if saldo <= 0:
        return 0.0
    if selic:
        return CUSTODIA_TESOURO_AA * max(0.0, saldo - ISENCAO_CUSTODIA_SELIC) / saldo
    return CUSTODIA_TESOURO_AA


# ---------------------------------------------------------------------------
# Renda mensal ("mesada"): o que cai na conta mês a mês, líquido de IR
# ---------------------------------------------------------------------------
PROTECAO_INFLACAO = {"resgate_rendimento": 0.0, "ntnf": 0.0, "ntnb": 1.0, "juros_mensais_ipca": 1.0,
                     "cupom_semestral_ipca": 1.0, "fii": 0.5, "dividendos": 1.0}


def _somar_meses(d, k: int):
    from datetime import date as _date
    m = d.month - 1 + k
    return _date(d.year + m // 12, m % 12 + 1, 1)


@__import__("functools").lru_cache(maxsize=256)
def _cotacao_titulo(tipo: str, taxa: float, inicio, vencimento) -> float:
    """Preço de compra por R$ 1 de valor de face (NTN-F) ou de VNA (NTN-B), pelas calculadoras de título."""
    if tipo == "ntnb":
        datas = [d for d, _ in cupons_semestrais(1.0, 0.06, (5, 11), 15, inicio, vencimento)]
        return preco_ntnb(taxa, [dias_uteis(inicio, d) for d in datas], 1.0)["cotacao"]
    datas = [d for d, _ in cupons_semestrais(1000.0, 0.10, (1, 7), 1, inicio, vencimento)]
    return preco_ntnf(taxa, [dias_uteis(inicio, d) for d in datas]) / 1000.0


def calendario_renda(posicoes: list[dict], inicio, meses: int = 12, ipca_aa: float = 0.045,
                     cdi_aa: float = 0.1365) -> dict:
    """Quanto cai na conta por mês, líquido de IR, numa carteira montada para renda (aplicação em `inicio`).
    posicoes: dicts com 'nome', 'tipo', 'valor' e, conforme o tipo:
      resgate_rendimento  pós-fixado de liquidez diária; saca só o rendimento do mês ('pct_cdi', 'tesouro_selic')
      ntnb                Tesouro IPCA+ com Juros Semestrais: cupom de 6% ao ano sobre o VNA em 15/mai e 15/nov
                          ('taxa' real de compra, 'vencimento')
      ntnf                Tesouro Prefixado com Juros Semestrais: R$ 48,81 por título em 1/jan e 1/jul ('taxa', 'vencimento')
      juros_mensais_ipca  CRI, CRA ou debênture com juros mensais isentos ('taxa' real; principal corrigido pelo IPCA)
      cupom_semestral_ipca  debênture com cupom semestral isento ('taxa' real, 'meses', padrão (6, 12))
      fii                 rendimento mensal isento ('dy' ao ano sobre o aplicado)
      dividendos          'dy' ao ano, pago nos 'meses' (padrão (3, 6, 9, 12)); isento até R$ 50 mil por mês por empresa
    O IR regressivo vale pela data de cada pagamento; a custódia do Tesouro (0,20% ao ano, Selic isento até
    R$ 10 mil) sai em janeiro e julho. 'correcao_inflacao' é a parte da renda que, se gasta, faz o principal
    perder poder de compra (a do pós-fixado e do prefixado inteira; metade da do FII)."""
    i_mes = (1 + ipca_aa) ** (1 / 12) - 1
    linhas, por_posicao = [], {p["nome"]: 0.0 for p in posicoes}
    cot = {p["nome"]: _cotacao_titulo(p["tipo"], p["taxa"], inicio, p["vencimento"])
           for p in posicoes if p["tipo"] in ("ntnb", "ntnf") and p["valor"] > 0}
    correcao = sum(p["valor"] * (1 - PROTECAO_INFLACAO[p["tipo"]]) for p in posicoes) * i_mes
    for k in range(1, meses + 1):
        mes = _somar_meses(inicio, k)                 # pagamentos que caem dentro do mês k
        dias = (mes - inicio).days + 15
        bruto = ir = 0.0
        for p in posicoes:
            v, t = p["valor"], p["tipo"]
            if v <= 0:
                continue
            vna = (1 + ipca_aa) ** (k / 12)
            b = imp = 0.0
            if t == "resgate_rendimento":
                b = v * ((1 + cdi_aa * p.get("pct_cdi", 100) / 100) ** (1 / 12) - 1)
                imp = b * aliquota_ir_renda_fixa(dias)
                if p.get("tesouro_selic") and mes.month in (1, 7):
                    b -= v * custodia_tesouro_aa(v, selic=True) / 2
            elif t == "ntnb" and mes.month in (5, 11):
                b = v / cot[p["nome"]] * vna * NTNB_CUPOM
                imp = b * aliquota_ir_renda_fixa(dias)
            elif t == "ntnf" and mes.month in (1, 7):
                b = v / cot[p["nome"]] * NTNF_CUPOM / 1000
                imp = b * aliquota_ir_renda_fixa(dias)
            elif t == "juros_mensais_ipca":
                b = v * vna * ((1 + p["taxa"]) ** (1 / 12) - 1)
            elif t == "cupom_semestral_ipca" and mes.month in p.get("meses", (6, 12)):
                b = v * vna * ((1 + p["taxa"]) ** 0.5 - 1)
            elif t == "fii":
                b = v * p["dy"] / 12
            elif t == "dividendos" and mes.month in p.get("meses", (3, 6, 9, 12)):
                b = v * p["dy"] / len(p.get("meses", (3, 6, 9, 12)))
            if t in ("ntnb", "ntnf") and mes.month in (1, 7):
                b -= v * vna * CUSTODIA_TESOURO_AA / 2
            bruto += b
            ir += imp
            por_posicao[p["nome"]] += b - imp
        linhas.append({"mes": f"{mes.year}-{mes.month:02d}", "bruto": round(bruto, 2), "ir": round(ir, 2),
                       "liquido": round(bruto - ir, 2)})
    liquidos = [x["liquido"] for x in linhas]
    media = sum(liquidos) / len(liquidos)
    return {"meses": linhas, "por_posicao": {k: round(v, 2) for k, v in por_posicao.items()},
            "media_mensal": round(media, 2), "menor_mes": round(min(liquidos), 2), "maior_mes": round(max(liquidos), 2),
            "total": round(sum(liquidos), 2), "correcao_inflacao_mensal": round(correcao, 2),
            "mesada_que_preserva": round(media - correcao, 2)}


ALOCACOES_REFERENCIA = {
    # pós-fixado/reserva, inflação, prefixado, multimercado, FII, ações Brasil, exterior
    "conservador": {"pos_fixado": 0.60, "inflacao": 0.25, "prefixado": 0.10, "multimercado": 0.05,
                    "fii": 0.0, "acoes_brasil": 0.0, "exterior": 0.0},
    "moderado": {"pos_fixado": 0.35, "inflacao": 0.25, "prefixado": 0.05, "multimercado": 0.10,
                 "fii": 0.05, "acoes_brasil": 0.10, "exterior": 0.10},
    "agressivo": {"pos_fixado": 0.15, "inflacao": 0.20, "prefixado": 0.05, "multimercado": 0.10,
                  "fii": 0.10, "acoes_brasil": 0.20, "exterior": 0.20},
}


def alocacao_sugerida(perfil: str, horizonte_anos: float) -> dict:
    """Carteira de referência (ponto de partida para conversa, não recomendação). Horizonte curto
    (até 2 anos) desloca risco para pós-fixado; entre 2 e 5 anos, metade do risco."""
    base = dict(ALOCACOES_REFERENCIA[perfil])
    risco = ["multimercado", "fii", "acoes_brasil", "exterior", "prefixado"]
    corte = 1.0 if horizonte_anos <= 2 else (0.5 if horizonte_anos <= 5 else 0.0)
    mover = sum(base[k] * corte for k in risco)
    for k in risco:
        base[k] *= 1 - corte
    base["pos_fixado"] += mover
    return {"perfil": perfil, "horizonte_anos": horizonte_anos, "pesos": {k: round(v, 4) for k, v in base.items()},
            "aviso": "referência educativa; ajustar a objetivos, reserva, dívidas e tributação"}


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def _publicas():
    import inspect
    return {n: f for n, f in globals().items() if inspect.isfunction(f) and not n.startswith("_")
            and f.__module__ == __name__}


def main():
    fs = _publicas()
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "--listar"):
        for n, f in sorted(fs.items()):
            print(f"{n}: {(f.__doc__ or '').strip().splitlines()[0] if f.__doc__ else ''}")
        return
    nome = sys.argv[1]
    kwargs = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
    res = fs[nome](**kwargs)
    print(json.dumps(res, ensure_ascii=False, indent=2, default=lambda o: float(o) if isinstance(o, (np.floating,)) else str(o)))


if __name__ == "__main__":
    main()
