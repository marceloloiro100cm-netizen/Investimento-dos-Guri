"""V2-34: watchlist (favoritos), alertas com consentimento, screener e fechamento mensal."""
from __future__ import annotations

from datetime import date

from calculos import consultor as A


def avaliar_alertas(favoritos: list[dict], cotacoes: dict[str, dict], consentimento: bool) -> list[dict]:
    """Só dispara alertas de preço-alvo quando a pessoa deu consentimento explícito."""
    if not consentimento:
        return []
    alertas = []
    for fav in favoritos:
        t = fav["ticker"]
        preco = (cotacoes.get(t) or {}).get("preco")
        if preco is None:
            continue
        preco = float(preco)
        baixo = fav.get("preco_alvo_baixo")
        alto = fav.get("preco_alvo_alto")
        if baixo is not None and preco <= float(baixo):
            alertas.append({
                "ticker": t, "tipo": "abaixo_alvo", "preco": round(preco, 2), "alvo": round(float(baixo), 2),
                "texto": f"{t} atingiu R$ {preco:.2f} (abaixo ou igual ao alvo de compra R$ {float(baixo):.2f}).",
            })
        if alto is not None and preco >= float(alto):
            alertas.append({
                "ticker": t, "tipo": "acima_alvo", "preco": round(preco, 2), "alvo": round(float(alto), 2),
                "texto": f"{t} atingiu R$ {preco:.2f} (acima ou igual ao alvo de venda R$ {float(alto):.2f}).",
            })
    return alertas


def filtrar_screener(posicoes: list[dict], favoritos: list[dict], cotacoes: dict[str, dict],
                     classe: str | None = None, apenas_favoritos: bool = False,
                     preco_max: float | None = None) -> list[dict]:
    """Combina posições em carteira e favoritos numa visão filtrável."""
    fav_map = {f["ticker"]: f for f in favoritos}
    pos_map = {p["ticker"]: p for p in posicoes}
    tickers = sorted(set(fav_map) | set(pos_map))
    linhas = []
    for t in tickers:
        fav = fav_map.get(t)
        pos = pos_map.get(t)
        cls = (pos or fav or {}).get("classe", "acao")
        if classe and cls != classe:
            continue
        if apenas_favoritos and not fav:
            continue
        preco = (cotacoes.get(t) or {}).get("preco")
        preco = round(float(preco), 2) if preco is not None else None
        if preco_max is not None and (preco is None or preco > preco_max):
            continue
        resultado_pct = None
        if pos and preco is not None and pos["custo_total"] > 0:
            resultado_pct = round((pos["qtd"] * preco - pos["custo_total"]) / pos["custo_total"], 6)
        linhas.append({
            "ticker": t,
            "classe": cls,
            "em_carteira": pos is not None,
            "favorito": fav is not None,
            "qtd": pos["qtd"] if pos else 0.0,
            "preco_medio": pos["preco_medio"] if pos else None,
            "cotacao": preco,
            "resultado_pct": resultado_pct,
            "preco_alvo_baixo": fav.get("preco_alvo_baixo") if fav else None,
            "preco_alvo_alto": fav.get("preco_alvo_alto") if fav else None,
            "nota": fav.get("nota", "") if fav else "",
        })
    return linhas


def fechamento_mensal(mes: str, movs: list[dict], provs: list[dict], apuracao: list[dict],
                      darfs: list[dict], hoje: date) -> dict:
    """Resumo consolidado de um mês (AAAA-MM): compras, vendas, proventos, DARF e síntese."""
    compras = vendas = custos = 0.0
    ops = 0
    for m in movs:
        if not str(m.get("data", "")).startswith(mes):
            continue
        ops += 1
        c = float(m.get("custos") or 0)
        custos += c
        bruto = float(m.get("qtd") or 0) * float(m.get("preco") or 0)
        if m["tipo"] == "C":
            compras += bruto + c
        elif m["tipo"] == "V":
            vendas += bruto - c

    agenda = A.agenda_pagamentos(provs, hoje=hoje) if provs else {"itens": []}
    provs_mes = [i for i in agenda["itens"] if i["data_pagamento"].startswith(mes)]
    renda_recebida = sum(float(i["liquido"]) for i in provs_mes if i["natureza"] != "capital" and i["status"] == "recebido")
    renda_pendente = sum(float(i["liquido"]) for i in provs_mes if i["natureza"] != "capital" and i["status"] != "recebido")
    capital_mes = sum(float(i["liquido"]) for i in provs_mes if i["natureza"] == "capital" and i["status"] == "recebido")

    apur = next((a for a in apuracao if a.get("mes") == mes), None)
    darf = next((d for d in darfs if d.get("mes") == mes), None)
    return {
        "mes": mes,
        "operacoes": ops,
        "compras": round(compras, 2),
        "vendas": round(vendas, 2),
        "fluxo_liquido": round(compras - vendas, 2),
        "custos": round(custos, 2),
        "proventos_recebidos": round(renda_recebida, 2),
        "proventos_pendentes": round(renda_pendente, 2),
        "capital_devolvido": round(capital_mes, 2),
        "darf": {
            "valor": darf["darf"], "situacao": darf["situacao"], "vencimento": darf["vencimento"],
        } if darf else None,
        "imposto_apurado": round(float(apur.get("darf", 0)), 2) if apur else 0.0,
        "provisorio": bool(apur.get("provisorio")) if apur else False,
    }
