"""V2-24: múltiplos objetivos financeiros com recursos isolados, independência financeira ligada à carteira e diário."""
from __future__ import annotations

from calculos import calc as C
from calculos import consultor as A


def avaliar_plano(plano: dict, patrimonio_total: float) -> dict:
    """Avalia metas simultâneas, sobra/excesso de alocação e independência financeira com base na carteira."""
    patrimonio_total = round(max(0.0, float(patrimonio_total)), 2)
    objetivos_raw = list(plano.get("objetivos") or [])
    objetivos = []
    total_alocado = 0.0

    for o in objetivos_raw:
        alvo = float(o["valor_alvo"])
        alocado = float(o.get("valor_alocado") or 0.0)
        prazo = int(o["prazo_meses"])
        taxa = float(o.get("taxa_real_aa", 0.04))
        total_alocado += alocado
        falta = max(0.0, round(alvo - alocado, 2))
        progresso = min(100.0, round((alocado / alvo) * 100.0, 2)) if alvo > 0 else 100.0
        aporte_nec = 0.0 if falta == 0 else round(
            float(A.aporte_necessario(alvo, alocado, taxa, prazo)), 2
        )
        objetivos.append({
            **o,
            "valor_alvo": round(alvo, 2),
            "valor_alocado": round(alocado, 2),
            "falta": falta,
            "progresso_pct": progresso,
            "aporte_necessario": aporte_nec,
            "atingido": falta == 0,
        })

    total_alocado = round(total_alocado, 2)
    excesso_alocacao = round(max(0.0, total_alocado - patrimonio_total), 2)
    patrimonio_livre = round(max(0.0, patrimonio_total - total_alocado), 2)

    ind_cfg = plano.get("independencia")
    independencia = None
    if ind_cfg:
        descontar = bool(ind_cfg.get("descontar_objetivos", False))
        base = patrimonio_livre if descontar else patrimonio_total
        gasto = float(ind_cfg["gasto_mensal"])
        taxa_ret = float(ind_cfg.get("taxa_retirada_aa", 0.04))
        aporte = float(ind_cfg.get("aporte_mensal") or 0.0)
        taxa_real = float(ind_cfg.get("taxa_real_aa", 0.04))
        calc = C.independencia_financeira(gasto, taxa_ret, base, aporte, taxa_real)
        alvo_if = round(float(calc["patrimonio_alvo"]), 2)
        falta_if = round(max(0.0, alvo_if - base), 2)
        progresso_if = min(100.0, round((base / alvo_if) * 100.0, 2)) if alvo_if > 0 else 100.0
        independencia = {
            **ind_cfg,
            "patrimonio_base": base,
            "patrimonio_alvo": alvo_if,
            "falta": falta_if,
            "progresso_pct": progresso_if,
            "meses": calc["meses"],
            "anos": round(float(calc["anos"]), 1) if calc["anos"] is not None else None,
            "atingido": falta_if == 0,
        }

    diario = sorted(list(plano.get("diario") or []), key=lambda x: str(x.get("data", "")), reverse=True)
    return {
        "patrimonio_total": patrimonio_total,
        "total_alocado": total_alocado,
        "patrimonio_livre": patrimonio_livre,
        "excesso_alocacao": excesso_alocacao,
        "alerta_alocacao": (
            f"Os objetivos somam R$ {total_alocado:,.2f} alocados, acima do patrimônio atual de R$ {patrimonio_total:,.2f}."
            if excesso_alocacao > 0 else None
        ),
        "objetivos": objetivos,
        "independencia": independencia,
        "diario": diario,
    }
