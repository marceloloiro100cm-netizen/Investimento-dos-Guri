"""Análise da skill para carteiras de mesada (renda mensal a partir de já). Independente da ferramenta.

Método (o mesmo da análise de alocação, aplicado só ao que paga renda): média-variância sobre o retorno
total líquido de cada produto, com a aversão a risco de cada perfil e as regras da skill como restrições:
- renda variável até o teto do perfil e do prazo, cada classe de renda variável até metade dele;
- crédito privado (CRI, CRA, debêntures) até 15%, nunca no conservador nem abaixo de 3 anos;
- títulos longos (vencimento em 2037) só a partir de 3 anos, pela marcação a mercado;
- colchão de 12 meses de mesada em liquidez diária (manual de carteira para renda mensal);
- nenhum produto além do caixa acima de 40% (diversificação por indexador); fatia abaixo do mínimo prático sai da conta.
Depois, `calendario_renda` da skill diz quanto cai na conta por mês.

A preferência por isentos não muda a análise: a skill escolhe pelo líquido.
"""
from __future__ import annotations

import os
import sys
from datetime import date

import numpy as np
from scipy.optimize import minimize

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from oraculo_assessoria import AVERSAO, ORIGEM_SKILL, A, C, teto_rv  # noqa: E402,I001,F401

import assessoria as M  # noqa: E402  (só premissas de mercado: CDI e IPCA esperados)

INICIO = date(2026, 12, 10)
MERCADO = {   # dezembro de 2026 (fontes no relatório)
    "ntnb_real": 0.0737, "ntnb_venc": date(2037, 5, 15),
    "ntnf": 0.1461, "ntnf_venc": date(2037, 1, 1),
    "credito_real": 0.080, "perda_credito": 0.005,
    "fii_dy": 0.12, "div_dy": 0.08,
}
CLASSES = ["caixa", "ntnb", "ntnf", "credito", "fii", "dividendos"]
RV = {"fii", "dividendos"}
PRODUTO = {"caixa": "cdb_liquidez", "ntnb": "tesouro_ipca_juros", "ntnf": "tesouro_pre_juros",
           "credito": "cri_cra", "fii": "fiis_diversificados", "dividendos": "acoes_dividendos"}
CLASSE_APP = {"caixa": "pos_fixado", "ntnb": "inflacao", "credito": "inflacao", "ntnf": "prefixado",
              "fii": "fii", "dividendos": "acoes_brasil"}
MINIMO = {"caixa": C.MINIMOS_PRATICOS["cdb_liquidez_diaria"], "ntnb": C.MINIMOS_PRATICOS["tesouro_outros"],
          "ntnf": C.MINIMOS_PRATICOS["tesouro_outros"], "credito": C.MINIMOS_PRATICOS["cri_cra"],
          "fii": C.MINIMOS_PRATICOS["fii_carteira"], "dividendos": C.MINIMOS_PRATICOS["acoes_carteira"]}
LIMITE_CREDITO, MAX_CLASSE, MIN_LIQUIDEZ, MESES_COLCHAO = 0.15, 0.40, 0.10, 12


def cdi_1o_ano():
    return M.PREMISSAS["cdi_ano"][0]


def ipca_1o_ano():
    return M.PREMISSAS["ipca_ano"][0]


def _rf(tipo, h, **kw):
    ini = INICIO
    fim = date(ini.year + int(h), ini.month, ini.day) if float(h).is_integer() else date(ini.year + int(h) + 1, 6, 10)
    return A.simular_renda_fixa(10_000, ini, fim, tipo=tipo, **kw).rent_liquida_aa


def retorno(classe: str, h: float) -> float:
    """Retorno total líquido ao ano no prazo h, pelas calculadoras da skill."""
    cdi, ipca = M.cdi_medio(h), M.ipca_medio(h)
    if classe == "caixa":
        return _rf("pos", h, pct_cdi=100, cdi_aa=cdi)
    if classe == "ntnb":
        return _rf("ipca", h, spread_aa=MERCADO["ntnb_real"], ipca_aa=ipca, custodia_aa=0.002)
    if classe == "ntnf":
        return _rf("pre", h, taxa_pre_aa=MERCADO["ntnf"], custodia_aa=0.002)
    if classe == "credito":
        return _rf("ipca", h, spread_aa=MERCADO["credito_real"], ipca_aa=ipca, isento=True) - MERCADO["perda_credito"]
    if classe == "fii":
        return MERCADO["fii_dy"] + 0.01
    return M.retorno_produto("acoes_dividendos", max(h, 3))


def vol(classe: str, h: float) -> float:
    """Risco em poder de compra no prazo: título levado ao vencimento trava o ganho; vendido antes, oscila."""
    longo = h >= 10
    return {"caixa": 0.012 if h > 3 else 0.005, "ntnb": 0.006 if longo else 0.07,
            "ntnf": 0.03 if longo else 0.09, "credito": 0.025, "fii": 0.13, "dividendos": 0.22}[classe]


def _corr(a, b):
    if a == b:
        return 1.0
    ca, cb = CLASSE_APP[a], CLASSE_APP[b]
    return 0.95 if ca == cb else M.correlacao(ca, cb)


def permitido(classe, perfil, h):
    if classe in RV and (h <= 2 or teto_rv(perfil, h) <= 0):
        return False
    if classe in ("ntnb", "ntnf") and h < 3:
        return False
    if classe == "credito" and (perfil == "conservador" or h < 3):
        return False
    return True


def _otimizar(valor, h, perfil, colchao, fora):
    ret = np.array([retorno(c, h) for c in CLASSES])
    vols = [vol(c, h) for c in CLASSES]
    corr = [[_corr(a, b) for b in CLASSES] for a in CLASSES]
    aversao = AVERSAO[perfil]
    teto = teto_rv(perfil, h) if h > 2 else 0.0
    limites = []
    for c in CLASSES:
        if c in fora or not permitido(c, perfil, h):
            limites.append((0.0, 0.0))
        elif c == "caixa":
            limites.append((min(1.0, max(MIN_LIQUIDEZ, colchao / valor)), 1.0))
        elif c in RV:
            limites.append((0.0, teto / 2))
        elif c == "credito":
            limites.append((0.0, LIMITE_CREDITO))
        else:
            limites.append((0.0, MAX_CLASSE))
    idx_rv = [i for i, c in enumerate(CLASSES) if c in RV]

    def menos_util(w):
        return -(C.retorno_carteira(list(w), list(ret)) - aversao / 2 * C.risco_carteira(list(w), vols, corr) ** 2)

    w0 = np.array([lo for lo, _ in limites])
    w0[0] += 1 - w0.sum()
    sol = minimize(menos_util, w0, bounds=limites, method="SLSQP", options={"maxiter": 500, "ftol": 1e-12},
                   constraints=[{"type": "eq", "fun": lambda w: w.sum() - 1},
                                {"type": "ineq", "fun": lambda w: teto - w[idx_rv].sum()}])
    w = np.clip(sol.x, 0, 1)
    w[w < 1e-4] = 0
    return dict(zip(CLASSES, w / w.sum())), bool(sol.success)


def posicoes(valor: float, produtos_pct: dict[str, float]) -> list[dict]:
    """Produtos (ids da ferramenta) em posições do calendário de renda da skill. O que só paga no vencimento,
    ou que reinveste sozinho (LCI, CDB de vencimento, IPCA+ e Prefixado sem juros, ETF, fundos), não gera mesada."""
    tipo = {"tesouro_selic": {"tipo": "resgate_rendimento", "pct_cdi": 100, "tesouro_selic": True},
            "cdb_liquidez": {"tipo": "resgate_rendimento", "pct_cdi": 100},
            "fundo_di": {"tipo": "resgate_rendimento", "pct_cdi": 97},
            "tesouro_ipca_juros": {"tipo": "ntnb", "taxa": MERCADO["ntnb_real"], "vencimento": MERCADO["ntnb_venc"]},
            "tesouro_pre_juros": {"tipo": "ntnf", "taxa": MERCADO["ntnf"], "vencimento": MERCADO["ntnf_venc"]},
            "cri_cra": {"tipo": "juros_mensais_ipca", "taxa": MERCADO["credito_real"]},
            "deb_incentivada": {"tipo": "cupom_semestral_ipca", "taxa": MERCADO["credito_real"]},
            "fiis_diversificados": {"tipo": "fii", "dy": MERCADO["fii_dy"]},
            "acoes_dividendos": {"tipo": "dividendos", "dy": MERCADO["div_dy"]}}
    return [{"nome": p, "valor": valor * w / 100, **tipo[p]} for p, w in produtos_pct.items() if w > 0 and p in tipo]


def caixa_mensal(valor: float, produtos_pct: dict[str, float]) -> dict:
    return C.calendario_renda(posicoes(valor, produtos_pct), INICIO, 12, ipca_aa=ipca_1o_ano(), cdi_aa=cdi_1o_ano())


def risco(produtos_pct: dict[str, float], h: float) -> float:
    """Mesma régua de risco para qualquer divisão (da skill ou da ferramenta)."""
    inverso = {v: k for k, v in PRODUTO.items()}
    inverso.update({"tesouro_selic": "caixa", "fundo_di": "caixa", "deb_incentivada": "credito", "etf_ibov": "dividendos"})
    ids = [k for k, w in produtos_pct.items() if w > 0]
    w = [produtos_pct[k] / 100 for k in ids]
    vols, classes = [], []
    for k in ids:
        if k in inverso:
            vols.append(vol(inverso[k], h))
            classes.append(CLASSE_APP[inverso[k]])
        else:
            vols.append(M.vol_produto(k, h))
            classes.append(M.PRODUTOS[k]["classe"])
    corr = [[1.0 if i == j else (0.95 if classes[i] == classes[j] else M.correlacao(classes[i], classes[j]))
             for j in range(len(ids))] for i in range(len(ids))]
    return C.risco_carteira(w, vols, corr)


def analise(valor: float, h: float, perfil: str, renda_mensal: float | None = None, renda_modo: str = "consumir") -> dict:
    """Carteira de mesada da skill. Sem valor de mesada, o colchão vira 12 vezes o que a carteira paga."""
    colchao = MESES_COLCHAO * renda_mensal if renda_mensal else 0.0
    for _ in range(6):
        fora: set[str] = set()
        while True:
            pesos, ok = _otimizar(valor, h, perfil, colchao, fora)
            pequenas = {c for c, w in pesos.items() if c != "caixa" and 0 < w * valor < MINIMO[c]}
            if not pequenas:
                break
            fora |= pequenas
        produtos = {PRODUTO[c]: w * 100 for c, w in pesos.items() if w > 0}
        fluxo = caixa_mensal(valor, produtos)
        if renda_mensal:
            break
        novo = MESES_COLCHAO * fluxo["media_mensal"]
        if abs(novo - colchao) < 50:
            break
        colchao = novo
    classes = {c: 0.0 for c in M.ORDEM}
    for c, w in pesos.items():
        classes[CLASSE_APP[c]] += w * 100
    pode = fluxo["media_mensal"] if renda_modo == "consumir" else fluxo["mesada_que_preserva"]
    return {"pesos": pesos, "produtos": produtos, "classes": classes, "fluxo": fluxo, "convergiu": ok,
            "retorno": float(sum(pesos[c] * retorno(c, h) for c in CLASSES)), "risco": risco(produtos, h),
            "colchao": colchao, "mesada_possivel": pode,
            "atende": None if not renda_mensal else bool(renda_mensal <= pode + 1)}
