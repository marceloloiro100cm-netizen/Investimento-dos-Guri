"""Premissas de mercado usadas nas estimativas do painel. Atualizar quando o Copom ou o IBGE publicarem
dados novos (a skill Consultor de Investimentos lembra disso). Valores em decimal."""

INDICADORES = {
    "cdi_aa": 0.1365,      # CDI anual (BCB), referência 24/11/2026
    "selic_meta": 0.1375,  # Copom 04/11/2026
    "ipca_12m": 0.0463,    # IPCA 12 meses até outubro/2026 (IBGE)
    "data_referencia": "2026-12-09",
}

FONTES = {
    "cdi_aa": "CDI anual: Banco Central do Brasil (taxa DI over anualizada)",
    "selic_meta": "Selic meta: decisão do Copom",
    "ipca_12m": "IPCA acumulado em 12 meses: IBGE",
}

VALIDADE_PREMISSAS_DIAS = 45  # depois disso as estimativas avisam que as premissas podem estar velhas (M24)


def premissas_desatualizadas(hoje=None) -> bool:
    from datetime import date
    hoje = hoje or date.today()
    return (hoje - date.fromisoformat(INDICADORES["data_referencia"])).days > VALIDADE_PREMISSAS_DIAS
