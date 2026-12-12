"""V2-11: Livro canônico — instrumento estável, histórico de ticker, titular fiscal e bloqueio com lacunas.

- Política 1 carteira = 1 CPF: status PENDENTE_DECISAO_MARCELO (preparado em modo expand-contract
  com titular_id opcional, padrão "padrao", sem armazenar CPF em claro).
- Selo fiscal permanece PROVISORIO até homologação contábil humana.
"""
from __future__ import annotations

from collections import defaultdict
from datetime import date

from . import consultor as A

TITULAR_PADRAO = "padrao"
CLASSES_VALIDAS = frozenset({"acao", "etf", "fii", "bdr"})
POLITICA_TITULAR = {
    "status": "PENDENTE_DECISAO_MARCELO",
    "modelo_preparado": "B_enxuta_expand_contract",
    "cpf_obrigatorio": False,
}


def _iso_data(valor: date | str | None) -> str | None:
    if valor is None:
        return None
    return valor.isoformat() if isinstance(valor, date) else str(valor)[:10]


def _ticker_atual(definicao: dict, fallback: str) -> str:
    hist = definicao.get("historico_tickers") or []
    if not hist:
        return fallback
    vigente = [h for h in hist if not h.get("fim")]
    if vigente:
        return str(vigente[-1]["ticker"]).upper()
    ordenado = sorted(hist, key=lambda h: str(h.get("inicio") or ""))
    return str(ordenado[-1]["ticker"]).upper()


def resolver_instrumento(
    ticker: str,
    data_op: date | str | None,
    instrumentos: dict[str, dict] | None,
    instrumento_explicito: str | None = None,
) -> tuple[str, str]:
    """Resolve (instrumento_id_ou_ticker, ticker_atual) preservando histórico de mudança de ticker."""
    t_norm = str(ticker or "").strip().upper()
    if not instrumentos:
        return (instrumento_explicito or t_norm), t_norm
    if instrumento_explicito and instrumento_explicito in instrumentos:
        return instrumento_explicito, _ticker_atual(instrumentos[instrumento_explicito], t_norm)
    d_iso = _iso_data(data_op)
    for inst_id, definicao in instrumentos.items():
        for trecho in definicao.get("historico_tickers") or []:
            if str(trecho.get("ticker") or "").upper() != t_norm:
                continue
            ini = _iso_data(trecho.get("inicio"))
            fim = _iso_data(trecho.get("fim"))
            if d_iso is None or ((ini is None or d_iso >= ini) and (fim is None or d_iso <= fim)):
                return inst_id, _ticker_atual(definicao, t_norm)
    return t_norm, t_norm


def avaliar_lacunas(operacoes: list[dict], pendencias_rv: list[dict]) -> dict:
    """Identifica lacunas que bloqueiam tratar a apuração fiscal como fechada."""
    motivos: list[dict] = []
    for p in pendencias_rv:
        motivos.append({
            "codigo": "venda_sem_compra",
            "ticker": p["ticker"],
            "data": p["data"],
            "faltam": p["faltam"],
            "mensagem": f"Venda de {p['ticker']} em {p['data']} sem histórico suficiente de compra (faltam {p['faltam']}).",
        })
    for o in operacoes:
        classe = str(o.get("classe") or "").strip().lower()
        if classe not in CLASSES_VALIDAS:
            motivos.append({
                "codigo": "classe_invalida",
                "ticker": o.get("ticker", ""),
                "data": _iso_data(o.get("data")) or "",
                "mensagem": f"Lançamento de {o.get('ticker', '?')} sem classe fiscal validada.",
            })
    bloqueado = bool(motivos)
    return {
        "bloqueado": bloqueado,
        "status_fiscal": "BLOQUEADO_LACUNA" if bloqueado else "PROVISORIO",
        "motivos": motivos,
    }


def apurar_por_titular(
    operacoes: list[dict],
    saldos_por_titular: dict[str, dict] | None = None,
    instrumentos: dict[str, dict] | None = None,
) -> dict:
    """Apura RV isoladamente por titular_id (isenção R$ 20k e prejuízo por CPF) e por instrumento estável."""
    grupos_ops: dict[str, list[dict]] = defaultdict(list)
    chave_para_ticker: dict[str, str] = {}
    chave_para_inst: dict[str, str | None] = {}

    for o in operacoes:
        tit = str(o.get("titular_id") or TITULAR_PADRAO).strip() or TITULAR_PADRAO
        chave, t_atual = resolver_instrumento(
            o.get("ticker", ""),
            o.get("data"),
            instrumentos,
            instrumento_explicito=o.get("instrumento_id"),
        )
        chave_para_ticker[chave] = t_atual
        chave_para_inst[chave] = chave if (instrumentos and chave in instrumentos) else o.get("instrumento_id")
        grupos_ops[tit].append({**o, "ticker": chave})

    saldos_map = saldos_por_titular or {}
    por_titular: dict[str, dict] = {}
    todas_pendencias: list[dict] = []
    bloqueio_geral = False
    motivos_gerais: list[dict] = []

    for tit in sorted(grupos_ops):
        ops_tit = grupos_ops[tit]
        rv = A.apurar_renda_variavel(ops_tit, saldos_map.get(tit))
        pos_norm: dict[str, dict] = {}
        for chave, dados_pos in rv["posicoes"].items():
            t_atual = chave_para_ticker.get(chave, chave)
            inst_id = chave_para_inst.get(chave)
            pos_norm[t_atual] = {
                **dados_pos,
                "ticker": t_atual,
                "instrumento_id": inst_id,
                "titular_id": tit,
            }
        pend_norm = [
            {**p, "ticker": chave_para_ticker.get(p["ticker"], p["ticker"]), "titular_id": tit}
            for p in rv["pendencias"]
        ]
        lacunas = avaliar_lacunas(ops_tit, pend_norm)
        if lacunas["bloqueado"]:
            bloqueio_geral = True
            motivos_gerais.extend([{**m, "titular_id": tit} for m in lacunas["motivos"]])
        todas_pendencias.extend(pend_norm)
        por_titular[tit] = {
            "titular_id": tit,
            "meses": rv["meses"],
            "posicoes": pos_norm,
            "pendencias": pend_norm,
            "bloqueio_fiscal": lacunas,
        }

    return {
        "por_titular": por_titular,
        "titulares": sorted(por_titular),
        "pendencias": todas_pendencias,
        "bloqueio_fiscal": {
            "bloqueado": bloqueio_geral,
            "status_fiscal": "BLOQUEADO_LACUNA" if bloqueio_geral else "PROVISORIO",
            "motivos": motivos_gerais,
        },
        "politica_titular": dict(POLITICA_TITULAR),
    }


def agenda_por_titular(proventos: list[dict], hoje: date | None = None) -> dict:
    """Separa a agenda de proventos por titular_id para aplicar o teto de R$ 50 mil/mês/PJ por PF."""
    grupos: dict[str, list[dict]] = defaultdict(list)
    for p in proventos:
        tit = str(p.get("titular_id") or TITULAR_PADRAO).strip() or TITULAR_PADRAO
        grupos[tit].append(p)
    por_titular: dict[str, dict] = {}
    itens_todos: list[dict] = []
    alertas_todos: list[str] = []
    for tit in sorted(grupos):
        ag = A.agenda_pagamentos(grupos[tit], hoje=hoje)
        por_titular[tit] = ag
        itens_todos.extend([{**x, "titular_id": tit} for x in ag["itens"]])
        alertas_todos.extend([f"[{tit}] {a}" if len(grupos) > 1 else a for a in ag["alertas"]])
    itens_todos.sort(key=lambda x: x["data_pagamento"])
    return {
        "por_titular": por_titular,
        "titulares": sorted(por_titular),
        "itens": itens_todos,
        "alertas": alertas_todos,
    }
