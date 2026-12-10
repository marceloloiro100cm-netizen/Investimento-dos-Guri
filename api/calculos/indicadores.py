"""Premissas de mercado usadas nas estimativas do painel. Atualizar quando o Copom ou o IBGE publicarem
dados novos (a skill Consultor de Investimentos lembra disso). Valores em decimal."""

INDICADORES = {
    "cdi_aa": 0.1365,      # CDI anual (BCB), referência 24/11/2026
    "selic_meta": 0.1375,  # Copom 04/11/2026
    "ipca_12m": 0.0463,    # IPCA 12 meses até outubro/2026 (IBGE)
    "data_referencia": "2026-12-09",
}
