"""Metas por classe, aporte que aproxima a carteira das metas e riscos de concentração (V2-23/24).

O aporte nunca manda vender: o dinheiro novo vai para as classes abaixo da meta, na proporção do
que falta a cada uma. Os riscos são avisos, não regras: concentração num ativo ou num emissor e
valor acima da garantia do FGC por instituição.
"""
from __future__ import annotations

import re
import unicodedata

from calculos.calc import LIMITE_FGC, TETO_GLOBAL_FGC
import catalogo as catalogo_ref

CLASSES_META = ("acao", "fii", "etf", "bdr", "renda_fixa")
LIMITE_CONCENTRACAO_PCT = 20.0

COBERTOS_FGC = {"CDB", "RDB", "LCI", "LCA", "LC", "LCD", "POUPANCA", "DPGE"}
SEM_FGC = {"CRI", "CRA", "DEBENTURE", "DEBENTURES", "CDCA", "CCB", "COE", "FUNDO", "FIDC", "LF", "LFS", "LIG"}


def _texto(t) -> str:
    t = unicodedata.normalize("NFD", str(t or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().upper()


def _brl(v: float) -> str:
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def distribuir_aporte(atual: dict[str, float], alvos_pct: dict[str, float], aporte: float) -> dict[str, float]:
    """Quanto do aporte vai para cada classe com meta. As classes acima da meta não recebem nada;
    as abaixo recebem na proporção do que falta. Se nenhuma está abaixo, o aporte segue as metas."""
    classes = [c for c in CLASSES_META if alvos_pct.get(c, 0) > 0]
    if aporte <= 0 or not classes:
        return {c: 0.0 for c in classes}
    total = sum(atual.get(c, 0.0) for c in CLASSES_META) + aporte
    falta = {c: max(0.0, alvos_pct[c] / 100 * total - atual.get(c, 0.0)) for c in classes}
    pesos = falta if sum(falta.values()) > 0 else {c: alvos_pct[c] for c in classes}
    base = sum(pesos.values())
    partes = {c: round(aporte * pesos[c] / base, 2) for c in classes}
    resto = round(aporte - sum(partes.values()), 2)
    if resto:  # o centavo do arredondamento vai para quem mais precisa
        maior = max(classes, key=lambda c: pesos[c])
        partes[maior] = round(partes[maior] + resto, 2)
    return partes


def situacao(atual: dict[str, float], alvos_pct: dict[str, float], aporte: float = 0.0) -> dict:
    """Tabela por classe: valor e % de hoje, meta, desvio, quanto aportar e o % depois do aporte."""
    aporte = max(aporte, 0.0)
    compras = distribuir_aporte(atual, alvos_pct, aporte)
    total = sum(atual.get(c, 0.0) for c in CLASSES_META)
    depois = total + aporte
    linhas = []
    for c in CLASSES_META:
        valor, meta = atual.get(c, 0.0), alvos_pct.get(c, 0.0)
        if not valor and not meta:
            continue
        pct = valor / total * 100 if total else 0.0
        comprar = compras.get(c, 0.0)
        linhas.append({"classe": c, "valor": round(valor, 2), "pct": round(pct, 2), "meta_pct": meta,
                       "desvio_pct": round(pct - meta, 2) if meta else None, "aportar": comprar,
                       "pct_depois": round((valor + comprar) / depois * 100, 2) if depois else 0.0})
    return {"total": round(total, 2), "aporte": round(aporte, 2), "linhas": linhas}


def cobertura_fgc(nome: str, emissor: str = "") -> str:
    """'tesouro', 'fgc' ou 'sem_fgc', pelo nome do título. Na dúvida, não promete garantia."""
    n, e = _texto(nome), _texto(emissor)
    if "TESOURO" in n or "TESOURO" in e or re.match(r"^(LTN|LFT|NTN)", n):
        return "tesouro"
    palavras = set(re.findall(r"[A-Z]+", n))
    if palavras & SEM_FGC:
        return "sem_fgc"
    if palavras & COBERTOS_FGC:
        return "fgc"
    return "sem_fgc"


def _conglomerado(emissor: str) -> str:
    chave = _texto(emissor)
    if not chave:
        return ""
    for inst in catalogo_ref.INSTITUICOES:
        n_inst = _texto(inst["nome"])
        n_cong = _texto(inst["conglomerado"])
        if chave == n_inst or chave == n_cong or (len(n_cong) >= 4 and n_cong in chave):
            return inst["conglomerado"]
    return emissor


def _por_emissor(renda_fixa: list[dict]) -> dict[str, dict]:
    emissores: dict[str, dict] = {}
    for r in renda_fixa:
        cob = cobertura_fgc(r.get("nome", ""), r.get("emissor", ""))
        emissor_bruto = r.get("emissor", "")
        grupo = _conglomerado(emissor_bruto) if emissor_bruto else ""
        chave = "TESOURO NACIONAL" if cob == "tesouro" else (_texto(grupo) or _texto(r.get("nome")))
        nome = "Tesouro Nacional" if cob == "tesouro" else (grupo or r.get("nome") or "?")
        e = emissores.setdefault(chave, {"emissor": nome, "valor": 0.0, "com_fgc": 0.0, "sem_fgc": 0.0,
                                         "tesouro": cob == "tesouro"})
        e["valor"] += r["valor"]
        if cob in ("fgc", "sem_fgc"):
            e["com_fgc" if cob == "fgc" else "sem_fgc"] += r.get("bruto_hoje", r["valor"])
    return emissores


def riscos(posicoes: list[dict], renda_fixa: list[dict], limite_pct: float = LIMITE_CONCENTRACAO_PCT,
           limite_fgc: float = LIMITE_FGC) -> dict:
    """posicoes: [{ticker, valor}]; renda_fixa: [{nome, emissor, valor}], com o valor de hoje.
    O FGC soma créditos brutos por conglomerado. Se informado, bruto_hoje vale apenas para
    essa exposição, preservando o valor líquido no cálculo de concentração."""
    total = sum(p["valor"] for p in posicoes) + sum(r["valor"] for r in renda_fixa)
    if total <= 0:
        return {"total": 0.0, "emissores": [], "alertas": []}
    alertas = []
    for p in sorted(posicoes, key=lambda p: -p["valor"]):
        pct = p["valor"] / total * 100
        if pct > limite_pct:
            alertas.append({"tipo": "concentracao_ativo", "nome": p["ticker"], "pct": round(pct, 1),
                            "texto": f"{p['ticker']} é {pct:.0f}% da carteira (acima de {limite_pct:.0f}%)."})
    lista = []
    for e in sorted(_por_emissor(renda_fixa).values(), key=lambda e: -e["valor"]):
        pct = e["valor"] / total * 100
        excesso = max(0.0, e["com_fgc"] - limite_fgc)
        lista.append({"emissor": e["emissor"], "valor": round(e["valor"], 2), "com_fgc": round(e["com_fgc"], 2),
                      "sem_fgc": round(e["sem_fgc"], 2), "tesouro": e["tesouro"], "pct": round(pct, 1),
                      "acima_fgc": round(excesso, 2)})
        if e["tesouro"]:
            continue
        if excesso > 0:
            alertas.append({"tipo": "fgc", "nome": e["emissor"], "valor": round(excesso, 2),
                            "texto": f"{e['emissor']}: {_brl(excesso)} acima da garantia do FGC "
                                     f"({_brl(limite_fgc)} por instituição)."})
        if e["sem_fgc"] > 0:
            alertas.append({"tipo": "sem_fgc", "nome": e["emissor"], "valor": round(e["sem_fgc"], 2),
                            "texto": f"{e['emissor']}: {_brl(e['sem_fgc'])} em títulos sem garantia do FGC "
                                     "(CRI, CRA, debênture e outros): o risco é do emissor."})
        if pct > limite_pct:
            alertas.append({"tipo": "concentracao_emissor", "nome": e["emissor"], "pct": round(pct, 1),
                            "texto": f"{e['emissor']} concentra {pct:.0f}% da carteira (acima de {limite_pct:.0f}%)."})
    coberto_apos_grupos = sum(min(e["com_fgc"], limite_fgc) for e in lista if not e["tesouro"])
    if coberto_apos_grupos > TETO_GLOBAL_FGC:
        excesso_global = round(coberto_apos_grupos - TETO_GLOBAL_FGC, 2)
        alertas.append({
            "tipo": "fgc_global",
            "nome": "FGC (teto 4 anos)",
            "valor": excesso_global,
            "texto": f"Créditos elegíveis ao FGC somam {_brl(excesso_global)} acima do teto global de "
                     f"{_brl(TETO_GLOBAL_FGC)} por CPF a cada 4 anos.",
        })
    return {"total": round(total, 2), "emissores": lista, "alertas": alertas}
