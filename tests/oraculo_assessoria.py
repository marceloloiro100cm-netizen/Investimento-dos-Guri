"""Análise independente (o "consultor" da skill Consultor de Investimentos) para conferir a assessoria do app.

Método diferente do app: em vez de tabela por perfil e prazo, resolve uma otimização
média-variância (utilidade E[r] - A/2·σ²) sobre o retorno líquido de IR de cada classe,
com as regras dos manuais da skill como restrições:

- reserva de emergência primeiro, em liquidez diária e baixo risco (financas-pessoais.md);
- curto prazo (até 2 anos): pós-fixados líquidos; médio prazo (2 a 5): prefixados ou IPCA+
  com vencimento casado; longo prazo: renda variável entra (financas-pessoais.md);
- glide path: risco cai conforme o objetivo se aproxima (carteira-e-risco.md);
- perfis: conservador preserva capital, moderado aceita oscilação moderada, agressivo
  tolera perdas relevantes (financas-pessoais.md), traduzidos em teto de renda variável;
- diversificação e liquidez (pilares de alocação em carteira-e-risco.md).

Os dados de mercado (taxas, volatilidades, correlações) são os mesmos do app: o que muda é o
método de decisão. Os limites abaixo são escritos aqui de novo, de propósito, para que uma
mudança no app não mude a régua.
"""
from __future__ import annotations

import importlib.util
import os
import sys
from datetime import date, timedelta

import numpy as np
from scipy.optimize import minimize

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "api"))

import assessoria as M  # noqa: E402  (só o modelo de mercado)

# As regras e contas vêm da própria skill quando ela está na máquina (CONSULTOR_SKILL_DIR);
# no CI, da cópia idêntica que o app carrega em api/calculos.
SKILL_DIR = os.environ.get("CONSULTOR_SKILL_DIR", "/home/claude/consultor-de-investimentos/scripts")


def _carregar_skill():
    calc_py = os.path.join(SKILL_DIR, "calc.py")
    if os.path.exists(calc_py):
        spec = importlib.util.spec_from_file_location("skill_calc", calc_py)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        import consultor as skill_consultor  # o calc da skill põe a pasta dela no caminho

        return mod, skill_consultor, f"skill ({SKILL_DIR})"
    from calculos import calc, consultor

    return calc, consultor, "cópia da skill dentro do app"


C, A, ORIGEM_SKILL = _carregar_skill()

# Tipo de cada produto na tabela de mínimos práticos da skill (escrito aqui de novo, de propósito).
TIPO_MINIMO = {"tesouro_selic": "tesouro_selic", "cdb_liquidez": "cdb_liquidez_diaria", "lci_lca": "lci_lca",
               "cdb_banco_medio": "cdb", "fundo_di": "fundo_di", "tesouro_ipca": "tesouro_outros",
               "deb_incentivada": "debenture", "cri_cra": "cri_cra", "tesouro_pre": "tesouro_outros", "cdb_pre": "cdb",
               "fundo_mm": "fundo_multimercado", "fiis_diversificados": "fii_carteira", "etf_ibov": "etf_ibovespa",
               "acoes_dividendos": "acoes_carteira", "etf_sp500": "etf_exterior"}
# Produtos com FGC e como rendem (o saldo coberto inclui os rendimentos até o vencimento).
TERMOS_FGC = {"cdb_liquidez": ("pos", 100), "lci_lca": ("pos", 92), "cdb_banco_medio": ("pos", 112), "cdb_pre": ("pre", None)}


def minimo(pid):
    return C.MINIMOS_PRATICOS[TIPO_MINIMO[pid]]


def saldo_bruto(pid, aplicado, prazo):
    """Saldo bruto no vencimento (base da cobertura do FGC), pela calculadora de renda fixa da skill."""
    tipo, pct = TERMOS_FGC[pid]
    ini = date(2026, 12, 9)
    fim = ini + timedelta(days=max(31, round(365.25 * prazo)))
    if tipo == "pos":
        return A.simular_renda_fixa(aplicado, ini, fim, tipo="pos", pct_cdi=pct, cdi_aa=M.cdi_medio(prazo)).bruto
    taxa = (M.P["prefixado_curto"] if prazo <= 3 else M.P["prefixado_longo"]) + 0.003
    return A.simular_renda_fixa(aplicado, ini, fim, tipo="pre", taxa_pre_aa=taxa).bruto


def checar_execucao(valor, prazo, produtos_pct):
    """Regras que dependem do valor, aplicadas a qualquer divisão (do app ou da análise)."""
    reais = {p: valor * w / 100 for p, w in produtos_pct.items() if w > 0}
    fgc = C.instituicoes_fgc([saldo_bruto(p, v, prazo) for p, v in reais.items() if p in TERMOS_FGC])
    inviaveis = C.fatias_inviaveis({f"{p}": v for p, v in reais.items()}, {p: minimo(p) for p in reais})
    return {"reais": reais, "fgc": fgc, "inviaveis": inviaveis}

# Régua do consultor
AVERSAO = {"conservador": 15.0, "moderado": 6.0, "agressivo": 3.0}   # coeficiente A, fixado antes de comparar
TETO_RV = {"conservador": 0.10, "moderado": 0.40, "agressivo": 0.75}
MIN_LIQUIDEZ = 0.10          # sempre algo em pós-fixado
MAX_CLASSE = 0.60            # nenhuma classe além do pós passa de 60%
FRACAO_RV_POR_CLASSE = 0.5   # cada classe de renda variável até metade do teto de RV

CLASSES = ["reserva", "pos_livre", "inflacao", "prefixado", "multimercado", "fii", "acoes_brasil", "exterior"]
RV = {"multimercado", "fii", "acoes_brasil", "exterior"}


def teto_rv(perfil, prazo):
    if prazo <= 2:
        return 0.0
    return TETO_RV[perfil] * min(1.0, (prazo - 2) / 3)


def reserva(valor, tem_reserva, gasto):
    if tem_reserva:
        return 0.0
    if gasto:
        return min(valor, C.reserva_emergencia(gasto, "clt")["meses_sugeridos"] * gasto)
    return 0.2 * valor


def produto_da_classe(classe, perfil, prazo):
    """Escolha do consultor: o melhor produto permitido em cada classe."""
    r = lambda p: M.retorno_produto(p, prazo)  # noqa: E731
    if classe == "reserva":
        return {"tesouro_selic": 0.5, "cdb_liquidez": 0.5}
    if classe == "pos_livre":
        if prazo < 0.5:
            return {"cdb_liquidez": 1.0}
        if prazo < 1:
            return {"lci_lca": 1.0}
        return {max(("lci_lca", "cdb_banco_medio"), key=r): 1.0}
    if classe == "inflacao":
        return {"tesouro_ipca": 1.0} if prazo >= 2.5 else None
    if classe == "prefixado":
        return {max(("tesouro_pre", "cdb_pre"), key=r): 1.0} if prazo >= 1 else None
    if classe in RV and prazo <= 2:
        return None
    return {"multimercado": {"fundo_mm": 1.0}, "fii": {"fiis_diversificados": 1.0},
            "acoes_brasil": {"etf_ibov": 1.0}, "exterior": {"etf_sp500": 1.0}}[classe]


def analise(valor, prazo, perfil, tem_reserva=True, gasto=None, reserva_separada=False, minimos=True) -> dict:
    """reserva_separada=False: otimiza a carteira inteira com a reserva como piso (visão de portfólio).
    reserva_separada=True: separa a reserva e otimiza só o dinheiro do objetivo, como o manual de
    finanças pessoais manda tratar recursos com uso diferente ("objetivo separado").
    minimos=True: classe cuja fatia não alcança o mínimo prático do produto sai da conta e a
    otimização roda de novo (manual de produtos da skill)."""
    res_rs = reserva(valor, tem_reserva, gasto)
    res = res_rs / valor
    if reserva_separada and 0 < res < 1:
        resto = analise(valor - res_rs, prazo, perfil, True, None, minimos=minimos)
        classes = {k: v * (1 - res) for k, v in resto["classes"].items()}
        classes["pos_fixado"] += res * 100
        produtos = {k: v * (1 - res) for k, v in resto["produtos"].items()}
        for p in ("tesouro_selic", "cdb_liquidez"):
            produtos[p] = produtos.get(p, 0) + res * 50
        return {"classes": classes, "produtos": produtos, "convergiu": resto["convergiu"], "reserva_rs": res_rs,
                "fora_por_minimo": resto["fora_por_minimo"]}
    fora: set[str] = set()
    while True:
        r = _otimizar(valor, prazo, perfil, res, fora)
        if not minimos:
            break
        pequenas = {c for c, w in r["pesos"].items() if c not in ("reserva", "pos_livre") and r["prods"][c]
                    and 0 < w * valor < min(minimo(p) for p in r["prods"][c])}
        if not pequenas:
            break
        fora |= pequenas
    if minimos and r["prods"]["pos_livre"] and 0 < r["pesos"]["pos_livre"] * valor < minimo(next(iter(r["prods"]["pos_livre"]))):
        r["prods"]["pos_livre"] = {"cdb_liquidez": 1.0}   # pouco dinheiro: CDB de liquidez diária aceita valores pequenos
    pesos, prods = r["pesos"], r["prods"]
    produtos: dict[str, float] = {}
    for c, peso in pesos.items():
        for p, f in (prods[c] or {}).items():
            produtos[p] = produtos.get(p, 0) + peso * f * 100
    classes_app = {"pos_fixado": (pesos["reserva"] + pesos["pos_livre"]) * 100,
                   **{c: pesos[c] * 100 for c in CLASSES[2:]}}
    return {"classes": classes_app, "produtos": {k: v for k, v in produtos.items() if v > 0.05}, "convergiu": r["convergiu"],
            "reserva_rs": res_rs, "fora_por_minimo": sorted(fora)}


def _otimizar(valor, prazo, perfil, res, fora):
    prods = {c: (None if c in fora else produto_da_classe(c, perfil, prazo)) for c in CLASSES}
    ret = np.array([sum(f * M.retorno_produto(p, prazo) for p, f in (prods[c] or {"cdb_liquidez": 1}).items())
                    for c in CLASSES])
    vols, classe_mercado = [], []
    for c in CLASSES:
        pr = prods[c] or {"cdb_liquidez": 1}
        pid = max(pr, key=pr.get)
        vols.append(M.vol_produto(pid, prazo))
        classe_mercado.append(M.PRODUTOS[pid]["classe"])
    corr = [[1.0 if i == j else (0.95 if classe_mercado[i] == classe_mercado[j] else M.correlacao(classe_mercado[i], classe_mercado[j]))
             for j in range(len(CLASSES))] for i in range(len(CLASSES))]
    a = AVERSAO[perfil]

    def menos_utilidade(w):
        return -(C.retorno_carteira(list(w), list(ret)) - a / 2 * C.risco_carteira(list(w), vols, corr) ** 2)

    teto = teto_rv(perfil, prazo)
    limites = []
    for c in CLASSES:
        if c == "reserva":
            limites.append((res, res))
        elif prods[c] is None:
            limites.append((0.0, 0.0))
        elif c in RV:
            limites.append((0.0, teto * FRACAO_RV_POR_CLASSE))
        elif c == "pos_livre":
            limites.append((max(0.0, MIN_LIQUIDEZ - res), 1.0))
        else:
            limites.append((0.0, MAX_CLASSE))
    idx_rv = [i for i, c in enumerate(CLASSES) if c in RV]
    restricoes = [{"type": "eq", "fun": lambda w: w.sum() - 1},
                  {"type": "ineq", "fun": lambda w: teto - w[idx_rv].sum()}]
    w0 = np.array([max(lo, 0.0) for lo, _ in limites])
    w0[1] += 1 - w0.sum()
    sol = minimize(menos_utilidade, w0, bounds=limites, constraints=restricoes, method="SLSQP",
                   options={"maxiter": 500, "ftol": 1e-12})
    w = np.clip(sol.x, 0, 1)
    w = w / w.sum()
    w[w < 1e-4] = 0
    w = w / w.sum()
    return {"pesos": dict(zip(CLASSES, w)), "prods": prods, "convergiu": bool(sol.success)}
