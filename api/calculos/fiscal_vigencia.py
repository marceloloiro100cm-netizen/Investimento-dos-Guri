"""V2-15: catálogo fiscal versionado por vigência e fato gerador (pessoa física residente).

Catálogo PROVISÓRIO: aguarda homologação contábil humana (docs/DOSSIE_HOMOLOGACAO_CONTABIL.md).
As alíquotas aplicadas nos cálculos continuam nas constantes de api/calculos/consultor.py;
este módulo descreve vigências, fato gerador e calendário para consulta pela API e pelas telas.
"""
from __future__ import annotations

from datetime import date

from calculos import consultor as A

VERSAO = "1.0.0"
STATUS_HOMOLOGACAO = "PROVISORIO_AGUARDANDO_HOMOLOGACAO_CONTABIL"
AVISO = ("Catálogo fiscal provisório por vigência e fato gerador (PF residente). "
         "Não chamar de definitivo sem homologação contábil humana.")
ANOS_CALENDARIO = (2020, 2040)

# Mesmos identificadores e fatos gerador do oráculo (oraculos/V2-15_catalogo_fiscal.json).
REGRAS: list[dict] = [
    {
        "id": "RF-01",
        "vigencia_inicio": "2005-01-01",
        "fato_gerador": "resgate ou pagamento de rendimento de renda fixa",
        "norma": "Lei 11.033/2004, art. 1o, I a IV",
        "url": "https://www.planalto.gov.br/ccivil_03/_Ato2004-2006/2004/Lei/L11033compilado.htm",
        "estado": "PRIM",
        "faixas_dias": [[180, 0.225], [360, 0.20], [720, 0.175], [None, 0.15]],
    },
    {
        "id": "RV-01",
        "vigencia_inicio": "2005-01-01",
        "fato_gerador": "alienacao em pregao (apuracao mensal)",
        "norma": "Lei 11.033/2004, art. 2o, I (20% day trade) e II (15% operacoes comuns)",
        "url": "https://www.planalto.gov.br/ccivil_03/_Ato2004-2006/2004/Lei/L11033compilado.htm",
        "estado": "PRIM*",
        "nota": "Pagina compilada traz notas da MP 1.303 caducada; conferir DOU de 22/12/2004.",
    },
    {
        "id": "RV-02",
        "vigencia_inicio": "2005-01-01",
        "fato_gerador": "alienacoes mensais de acoes no mercado a vista por PF",
        "norma": "Lei 11.033/2004, art. 3o, I (limite R$ 20.000,00 em vendas no mes)",
        "url": "https://www.planalto.gov.br/ccivil_03/_Ato2004-2006/2004/Lei/L11033compilado.htm",
        "estado": "PRIM*",
        "limite_vendas_c": 2_000_000,
    },
    {
        "id": "RV-03",
        "vigencia_inicio": "2005-01-01",
        "fato_gerador": "alienacao a vista (operacoes comuns)",
        "norma": "Lei 11.033/2004, art. 2o, par. 1o IV, par. 4o e par. 7o (IRRF 0,005%, dispensa <= R$ 1,00)",
        "url": "https://www.planalto.gov.br/ccivil_03/_Ato2004-2006/2004/Lei/L11033compilado.htm",
        "estado": "PRIM*",
        "aliquota_irrf": 0.00005,
        "dispensa_c": 100,
    },
    {
        "id": "RV-04-05",
        "vigencia_inicio": "2010-12-20",
        "fato_gerador": "operacoes iniciadas e encerradas no mesmo dia, mesmo ativo e mesma instituicao intermediadora",
        "norma": ("Lei 9.959/2000, art. 8o e par. 1o I 'a' e II (redacao Lei 12.350/2010): "
                  "IRRF 1% sobre rendimento positivo, sem considerar estoque anterior"),
        "url": "https://www.planalto.gov.br/ccivil_03/leis/l9959.htm",
        "estado": "PRIM",
        "aliquota_irrf_day": 0.01,
    },
    {
        "id": "JCP-01",
        "vigencia_inicio": "2026-01-01",
        "fato_gerador": "pagamento ou credito ao beneficiario (texto legal; virada 2025/2026 pendente de parecer contabil)",
        "norma": ("LC 224/2025, art. 8o (altera Lei 9.249/1995, art. 9o, par. 2o): "
                  "15% ate 2025-12-31; 17,5% desde 2026-01-01"),
        "url": "https://www.planalto.gov.br/ccivil_03/leis/LCP/Lcp224.htm",
        "estado": "PRIM",
        "aliquota_ate_2025": 0.15,
        "aliquota_desde_2026": 0.175,
    },
    {
        "id": "DIV-01",
        "vigencia_inicio": "2026-01-01",
        "fato_gerador": "dividendos pagos por mesma PJ a mesma PF acima de R$ 50.000,00 no mes",
        "norma": "Lei 9.250/1995, art. 6o-A (Lei 15.270/2025, art. 2o): 10% sobre o total do mes por PJ pagadora",
        "url": "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/lei/l15270.htm",
        "estado": "PRIM",
        "limite_mensal_por_pj_c": 5_000_000,
        "aliquota": 0.1,
    },
    {
        "id": "DIV-02",
        "vigencia_inicio": "2026-01-01",
        "fato_gerador": "transicao de lucros apurados ate 2025 com distribuicao aprovada ate 2025-12-31",
        "norma": "Lei 9.250/1995, art. 6o-A, par. 3o, I a III (exige data de aprovacao da ata no modelo)",
        "url": "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2025/lei/l15270.htm",
        "estado": "PRIM",
    },
]


def _data(valor: date | str) -> date:
    return date.fromisoformat(valor) if isinstance(valor, str) else valor


def regra(regra_id: str, data_fato: date | str) -> dict | None:
    """Devolve a regra vigente na data do fato gerador (vigencia_inicio <= data) ou None."""
    d = _data(data_fato)
    for r in REGRAS:
        if r["id"] == regra_id and date.fromisoformat(r["vigencia_inicio"]) <= d:
            return r
    return None


def vigencias(data_fato: date | str | None = None) -> dict:
    """Catálogo completo com as regras vigentes na data do fato gerador."""
    d = _data(data_fato) if data_fato else None
    regras = [r for r in REGRAS if d is None or date.fromisoformat(r["vigencia_inicio"]) <= d]
    return {"versao": VERSAO, "status_homologacao": STATUS_HOMOLOGACAO, "aviso": AVISO,
            "data_fato": d.isoformat() if d else None, "regras": regras}


def calendario(ano: int) -> dict:
    """Feriados nacionais e Anbima + vencimento de DARF por mês (delegam ao motor)."""
    if not ANOS_CALENDARIO[0] <= ano <= ANOS_CALENDARIO[1]:
        raise ValueError(f"ano fora do calendário suportado ({ANOS_CALENDARIO[0]}-{ANOS_CALENDARIO[1]})")
    feriados = sorted(f.isoformat() for f in A.feriados(ano))
    vencimentos = {f"{ano}-{m:02d}": A.vencimento_darf(ano, m).isoformat() for m in range(1, 13)}
    return {"ano": ano, "feriados": feriados, "vencimentos_darf": vencimentos}


def resumo(data_fato: date | str | None = None, ano: int | None = None) -> dict:
    """Vigências + calendário em uma resposta única para a API."""
    return {**vigencias(data_fato), "calendario": calendario(ano) if ano else None}
