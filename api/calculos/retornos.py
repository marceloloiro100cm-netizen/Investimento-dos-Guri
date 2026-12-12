"""V2-19: rentabilidade da carteira (XIRR/TIR, TWR mensal, benchmarks) e detalhe por ativo."""
from __future__ import annotations

import math
from collections import defaultdict
from datetime import date

import historico
from calculos import consultor as A


def _meses_entre(inicio: str, fim: str) -> list[str]:
    a1, m1 = map(int, inicio.split("-"))
    a2, m2 = map(int, fim.split("-"))
    out = []
    a, m = a1, m1
    while (a, m) <= (a2, m2):
        out.append(f"{a:04d}-{m:02d}")
        m += 1
        if m > 12:
            m = 1
            a += 1
    return out


def _valor_rv_atual(posicoes: list[dict], cotacoes: dict[str, dict]) -> tuple[float, str, list[str]]:
    if not posicoes:
        return 0.0, "custo", []
    total = 0.0
    cotadas = 0
    sem_cotacao = []
    for p in posicoes:
        preco = (cotacoes.get(p["ticker"]) or {}).get("preco")
        if preco:
            total += round(p["qtd"] * float(preco), 2)
            cotadas += 1
        else:
            total += float(p["custo_total"])
            sem_cotacao.append(p["ticker"])
    base = "mercado" if cotadas == len(posicoes) else ("mista" if cotadas > 0 else "custo")
    return round(total, 2), base, sem_cotacao


def _calcular_xirr_seguro(fluxos: list[tuple[date, float]]) -> dict:
    if not fluxos:
        return {"taxa": None, "raizes": [], "aviso": None, "motivo": "sem fluxos suficientes"}
    try:
        r = A.xirr_detalhado(fluxos)
        taxa = r["taxa"]
        if taxa is None or not math.isfinite(taxa):
            return {"taxa": None, "raizes": [], "aviso": None, "motivo": "não convergiu"}
        return {
            "taxa": round(float(taxa), 6),
            "raizes": [round(float(x), 6) for x in r["raizes"]],
            "aviso": r["aviso"],
            "motivo": None,
        }
    except ValueError as e:
        return {"taxa": None, "raizes": [], "aviso": None, "motivo": str(e)}


def calcular_retornos(movs: list[dict], provs: list[dict], aplic: list[dict], posicoes: list[dict],
                      rf: list[dict], cotacoes: dict[str, dict], hoje: date) -> dict:
    """Calcula XIRR (TIR), TWR mensal e comparação com benchmarks a partir dos lançamentos da carteira."""
    hoje_iso = hoje.isoformat()
    agenda = A.agenda_pagamentos(provs, hoje=hoje) if provs else {"itens": []}
    provs_recebidos = [i for i in agenda["itens"] if i["status"] == "recebido" and i["data_pagamento"] <= hoje_iso]

    fluxos_xirr: list[tuple[date, float]] = []
    fluxos_por_mes: dict[str, list[dict]] = defaultdict(list)
    ganho_realizado_mes: dict[str, float] = defaultdict(float)

    for m in movs:
        d = date.fromisoformat(m["data"])
        mes = m["data"][:7]
        if m["tipo"] == "C":
            val = float(m["qtd"]) * float(m["preco"]) + float(m.get("custos") or 0)
            fluxos_xirr.append((d, -val))
            fluxos_por_mes[mes].append({"data": m["data"], "valor": val})
        elif m["tipo"] == "V":
            val = float(m["qtd"]) * float(m["preco"]) - float(m.get("custos") or 0)
            fluxos_xirr.append((d, val))
            fluxos_por_mes[mes].append({"data": m["data"], "valor": -val})

    for a in aplic:
        d = date.fromisoformat(a["inicio"])
        val = float(a["valor"])
        fluxos_xirr.append((d, -val))
        fluxos_por_mes[a["inicio"][:7]].append({"data": a["inicio"], "valor": val})

    for p in provs_recebidos:
        d = date.fromisoformat(p["data_pagamento"])
        liq = float(p["liquido"])
        if liq > 0:
            fluxos_xirr.append((d, liq))
            ganho_realizado_mes[p["data_pagamento"][:7]] += liq

    valor_rv, base, sem_cotacao = _valor_rv_atual(posicoes, cotacoes)
    valor_rf = round(sum(float(r["liquido_hoje"]) for r in rf), 2)
    patrimonio_atual = round(valor_rv + valor_rf, 2)
    if patrimonio_atual > 0:
        fluxos_xirr.append((hoje, patrimonio_atual))

    xirr_res = _calcular_xirr_seguro(fluxos_xirr)

    # Série mensal de evolução e TWR (Modified Dietz encadeado)
    meses_com_evento = sorted(set(fluxos_por_mes) | set(ganho_realizado_mes))
    twr_series: list[dict] = []
    if meses_com_evento:
        mes_atual = hoje_iso[:7]
        mes_ini = min(meses_com_evento[0], mes_atual)
        todos_meses = _meses_entre(mes_ini, mes_atual)[-36:]
        # Valor inicial antes da janela de 36 meses (se houver histórico mais antigo)
        saldo = 0.0
        for m_ant in _meses_entre(meses_com_evento[0], todos_meses[0])[:-1]:
            saldo += sum(f["valor"] for f in fluxos_por_mes.get(m_ant, [])) + ganho_realizado_mes.get(m_ant, 0.0)
        saldo = max(0.0, saldo)
        series_brutas = []
        for idx, mes in enumerate(todos_meses):
            fl = fluxos_por_mes.get(mes, [])
            aportes = round(sum(f["valor"] for f in fl), 2)
            v_ini = round(saldo, 2)
            if idx == len(todos_meses) - 1:
                v_fim = patrimonio_atual
            else:
                v_fim = round(max(0.0, v_ini + aportes + ganho_realizado_mes.get(mes, 0.0)), 2)
            series_brutas.append({
                "mes": mes,
                "valor_inicio": v_ini,
                "valor_fim": v_fim,
                "aportes": aportes,
                "fluxos": fl,
            })
            saldo = v_fim
        twr_bruto = A.twr_mensal(series_brutas)
        twr_series = [
            {
                "mes": s["mes"],
                "valor_inicio": s["valor_inicio"],
                "valor_fim": s["valor_fim"],
                "aportes": s["aportes"],
                "retorno": round(float(s["retorno"]), 6) if s["retorno"] is not None else None,
                "acumulado": round(float(s["acumulado"]), 6),
                "sem_base": s["sem_base"],
            }
            for s in twr_bruto
        ]

    twr_acumulado = twr_series[-1]["acumulado"] if twr_series else None

    # Benchmarks nos meses em comum com historico.MESES
    idx_hist = {m: i for i, m in enumerate(historico.MESES)}
    meses_comuns = [s for s in twr_series if s["mes"] in idx_hist and not s["sem_base"] and s["retorno"] is not None]
    benchmarks = []
    if meses_comuns:
        rets_carteira = [float(s["retorno"]) for s in meses_comuns]
        for chave in ("cdi", "ibov", "ifix"):
            nome, serie = historico.INDICES[chave]
            rets_b = [serie[idx_hist[s["mes"]]] / 100.0 for s in meses_comuns]
            comp = A.comparar_benchmark(rets_carteira, rets_b)
            pct_b = comp["pct_do_benchmark"]
            benchmarks.append({
                "id": chave,
                "nome": nome,
                "meses": len(meses_comuns),
                "carteira": round(float(comp["carteira"]), 6),
                "benchmark": round(float(comp["benchmark"]), 6),
                "excesso": round(float(comp["excesso"]), 6),
                "pct_do_benchmark": round(float(pct_b), 4) if math.isfinite(pct_b) else None,
            })

    return {
        "patrimonio_atual": patrimonio_atual,
        "valor_rv": valor_rv,
        "valor_rf": valor_rf,
        "base": base,
        "sem_cotacao": sem_cotacao,
        "xirr": xirr_res,
        "twr_acumulado": twr_acumulado,
        "evolucao_mensal": twr_series,
        "benchmarks": benchmarks,
        "fonte_benchmarks": historico.FONTE,
    }


def detalhe_ativo(ticker: str, movs: list[dict], provs: list[dict], posicoes: list[dict],
                  cotacoes: dict[str, dict], hoje: date) -> dict | None:
    """Consolida posição, cotações, proventos, TIR individual e histórico de um ticker."""
    ticker = ticker.strip().upper()
    movs_t = sorted((m for m in movs if m.get("ticker") == ticker), key=lambda m: m["data"])
    provs_t = sorted((p for p in provs if p.get("ticker") == ticker), key=lambda p: p["data_pagamento"])
    if not movs_t and not provs_t:
        return None

    pos = next((p for p in posicoes if p["ticker"] == ticker), None)
    cot = cotacoes.get(ticker)
    preco_atual = float(cot["preco"]) if cot and cot.get("preco") else None
    valor_mercado = round(pos["qtd"] * preco_atual, 2) if (pos and preco_atual) else None
    resultado = round(valor_mercado - pos["custo_total"], 2) if (pos and valor_mercado is not None) else None
    resultado_pct = round(resultado / pos["custo_total"], 6) if (pos and resultado is not None and pos["custo_total"] > 0) else None

    agenda = A.agenda_pagamentos(provs_t, hoje=hoje) if provs_t else {"itens": []}
    recebidos = [i for i in agenda["itens"] if i["status"] == "recebido"]
    a_receber = [i for i in agenda["itens"] if i["status"] != "recebido"]
    total_proventos_recebidos = round(sum(float(i["liquido"]) for i in recebidos), 2)

    fluxos: list[tuple[date, float]] = []
    for m in movs_t:
        d = date.fromisoformat(m["data"])
        if m["tipo"] == "C":
            fluxos.append((d, -(float(m["qtd"]) * float(m["preco"]) + float(m.get("custos") or 0))))
        elif m["tipo"] == "V":
            fluxos.append((d, float(m["qtd"]) * float(m["preco"]) - float(m.get("custos") or 0)))
    for i in recebidos:
        if float(i["liquido"]) > 0:
            fluxos.append((date.fromisoformat(i["data_pagamento"]), float(i["liquido"])))
    if pos:
        val_fim = valor_mercado if valor_mercado is not None else float(pos["custo_total"])
        if val_fim > 0:
            fluxos.append((hoje, val_fim))

    classe = (pos or {}).get("classe") or (movs_t[-1].get("classe") if movs_t else "acao")
    return {
        "ticker": ticker,
        "classe": classe,
        "posicao": {
            "qtd": pos["qtd"] if pos else 0.0,
            "preco_medio": pos["preco_medio"] if pos else 0.0,
            "custo_total": pos["custo_total"] if pos else 0.0,
            "cotacao": preco_atual,
            "quando": cot.get("quando") if cot else None,
            "valor_mercado": valor_mercado,
            "resultado": resultado,
            "resultado_pct": resultado_pct,
        },
        "xirr": _calcular_xirr_seguro(fluxos),
        "proventos_recebidos_total": total_proventos_recebidos,
        "proventos_a_receber_count": len(a_receber),
        "movimentacoes": movs_t,
        "proventos": agenda["itens"],
    }
