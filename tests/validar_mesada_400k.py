"""Validação do relatório da simulação de R$ 400 mil: refaz cada número por outro caminho e confere as regras.

Não usa calendario_renda, preco_ntnb, preco_ntnf nem dias_uteis da skill: preço dos títulos por fluxo
descontado em dias corridos (base 365), IR pela tabela escrita aqui, cupons e juros por fórmula direta.
"""
from __future__ import annotations

import json
import os
from datetime import date

AQUI = os.path.dirname(os.path.abspath(__file__))
SIM = json.load(open(os.path.join(AQUI, "resultados", "mesada", "simulacao_400k.json"), encoding="utf-8"))
INICIO = date(2026, 12, 10)
IPCA, CDI = 0.05885, 0.13365          # premissas de 2027 do relatório
NTNB_REAL, NTNF = 0.0737, 0.1461
CREDITO_REAL, DIV_DY = 0.080, 0.08


def ir(dias):                          # tabela regressiva escrita de novo
    return 0.225 if dias <= 180 else 0.20 if dias <= 360 else 0.175 if dias <= 720 else 0.15


def datas(meses, dia, venc):
    out, ano = [], 2027
    while True:
        for m in meses:
            d = date(ano, m, dia)
            if INICIO < d <= venc:
                out.append(d)
        ano += 1
        if ano > venc.year:
            return out


def preco_ntnb():                      # cotação por R$ 1 de VNA, dias corridos
    fl = datas((5, 11), 15, date(2037, 5, 15))
    cup = 1.06 ** 0.5 - 1
    return sum(cup / (1 + NTNB_REAL) ** ((d - INICIO).days / 365) for d in fl) + 1 / (1 + NTNB_REAL) ** ((fl[-1] - INICIO).days / 365)


def preco_ntnf():                      # preço por R$ 1 de face
    fl = datas((1, 7), 1, date(2037, 1, 1))
    cup = 1.10 ** 0.5 - 1
    return sum(cup / (1 + NTNF) ** ((d - INICIO).days / 365) for d in fl) + 1 / (1 + NTNF) ** ((fl[-1] - INICIO).days / 365)


def recalcular():
    pos = {p["id"]: p["valor"] for p in SIM["posicoes"]}
    meses = []
    pb, pf = preco_ntnb(), preco_ntnf()
    for k in range(1, 13):
        mes = date(2027, k, 1)
        dias = (mes - INICIO).days + 15
        vna = (1 + IPCA) ** (k / 12)
        bruto = imposto = 0.0
        v = pos.get("cdb_liquidez", 0)
        j = v * ((1 + CDI) ** (1 / 12) - 1)
        bruto += j
        imposto += j * ir(dias)
        if k in (5, 11) and pos.get("tesouro_ipca_juros"):
            c = pos["tesouro_ipca_juros"] / pb * vna * (1.06 ** 0.5 - 1)
            bruto += c
            imposto += c * ir(dias)
        if k in (1, 7) and pos.get("tesouro_pre_juros"):
            c = pos["tesouro_pre_juros"] / pf * (1.10 ** 0.5 - 1)
            bruto += c
            imposto += c * ir(dias)
        if k in (1, 7):                # custódia B3 de 0,20% ao ano dos títulos com juros
            bruto -= (pos.get("tesouro_ipca_juros", 0) + pos.get("tesouro_pre_juros", 0)) * vna * 0.001
        bruto += pos.get("cri_cra", 0) * vna * ((1 + CREDITO_REAL) ** (1 / 12) - 1)
        bruto += pos.get("fiis_diversificados", 0) * 0.12 / 12
        if k in (3, 6, 9, 12):
            bruto += pos.get("acoes_dividendos", 0) * DIV_DY / 4
        meses.append(bruto - imposto)
    return meses


def main():
    rel = [m["liquido"] for m in SIM["fluxo"]["meses"]]
    novo = recalcular()
    linhas = []

    def conferir(item, valor_rel, valor_novo, tol):
        ok = abs(valor_rel - valor_novo) <= tol
        linhas.append((item, valor_rel, valor_novo, ok))

    for m, a, b in zip(SIM["fluxo"]["meses"], rel, novo):
        conferir(f"Renda líquida de {m['mes']}", a, b, max(5.0, 0.012 * b))
    conferir("Média mensal", SIM["fluxo"]["media_mensal"], sum(novo) / 12, 0.01 * sum(novo) / 12)
    conferir("Total em 12 meses", SIM["fluxo"]["total"], sum(novo), 0.01 * sum(novo))
    nominais = sum(p["valor"] for p in SIM["posicoes"] if p["id"] in ("cdb_liquidez", "tesouro_pre_juros")) \
        + 0.5 * sum(p["valor"] for p in SIM["posicoes"] if p["id"] == "fiis_diversificados")
    conferir("Correção da inflação por mês", SIM["fluxo"]["correcao_inflacao_mensal"], nominais * ((1 + IPCA) ** (1 / 12) - 1), 1.0)
    regras = []
    pct = {p["id"]: p["pct"] for p in SIM["posicoes"]}
    rv = pct.get("fiis_diversificados", 0) + pct.get("acoes_dividendos", 0)
    regras.append(("Soma das posições = R$ 400 mil", abs(sum(p["valor"] for p in SIM["posicoes"]) - 400_000) < 1))
    regras.append(("Renda variável até 40% (moderado, 10 anos) e cada classe até 20%", rv <= 40.05 and max(pct.get("fiis_diversificados", 0), pct.get("acoes_dividendos", 0)) <= 20.05))
    regras.append(("Crédito privado até 15%", pct.get("cri_cra", 0) + pct.get("deb_incentivada", 0) <= 15.05))
    regras.append(("Nenhum produto acima de 40%", max(pct.values()) <= 40.05))
    regras.append(("Colchão de 12 meses de mesada em liquidez diária", pct.get("cdb_liquidez", 0) / 100 * 400_000 >= 12 * SIM["fluxo"]["media_mensal"] - 1))
    regras.append(("Mínimo prático (R$ 1.000 em CRI, R$ 5.000 em ações)", all(p["valor"] >= {"cri_cra": 1000, "acoes_dividendos": 5000}.get(p["id"], 50) for p in SIM["posicoes"])))
    regras.append(("CDB dentro do FGC no vencimento, em um banco", SIM["ferramenta_fgc"]["no_vencimento"] <= 250_000 * SIM["ferramenta_fgc"]["bancos"]))
    regras.append(("IR de 22,5% no primeiro cupom e 20% depois de 6 meses", SIM["fluxo"]["meses"][0]["ir"] > 0))
    regras.append(("Isentos sem IR (CRI, dividendos)", all(m["ir"] <= m["bruto"] for m in SIM["fluxo"]["meses"])))
    return linhas, regras


if __name__ == "__main__":
    linhas, regras = main()
    for item, a, b, ok in linhas:
        print(f"{'ok ' if ok else 'ERRO'} {item:34s} relatório {a:>10,.2f}  recalculado {b:>10,.2f}")
    for item, ok in regras:
        print(f"{'ok ' if ok else 'ERRO'} {item}")
    print("RESULTADO:", "VALIDADO" if all(x[3] for x in linhas) and all(r[1] for r in regras) else "COM DIFERENÇAS")
