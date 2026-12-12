"""V2-35: Consolidação patrimonial ampliada em Decimal (bens fora da B3 + carteira - passivos).

Opera 100% offline/local. Câmbio de bens no exterior é informado manualmente pelo usuário.
"""
from __future__ import annotations

from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from fuso import hoje as hoje_brasilia

CENT = Decimal("0.01")
ZERO = Decimal("0.00")
CEM = Decimal("100")

CATEGORIAS_BENS = ("imovel", "previdencia", "exterior", "outros_bens")
ROTULOS_BLOCO = {
    "renda_variavel_b3": "Renda variável (B3)",
    "renda_fixa_br": "Renda fixa",
    "imovel": "Imóveis",
    "previdencia": "Previdência (PGBL/VGBL)",
    "exterior": "Exterior",
    "outros_bens": "Outros bens",
}
DIAS_DESATUALIZADO = 180


def _d(valor: float | int | str | Decimal | None) -> Decimal:
    if valor is None:
        return ZERO
    return Decimal(str(valor))


def _r2(valor: Decimal) -> Decimal:
    return valor.quantize(CENT, rounding=ROUND_HALF_UP)


def _para_data(valor: date | str | None) -> date | None:
    if valor is None:
        return None
    if isinstance(valor, date):
        return valor
    try:
        return date.fromisoformat(str(valor)[:10])
    except ValueError:
        return None


def _pct(parte: Decimal, total: Decimal) -> float:
    if total <= ZERO:
        return 0.0
    return float(_r2((parte / total) * CEM))


def consolidar_patrimonio(
    posicoes: list[dict[str, Any]],
    valor_rf_hoje: float | Decimal,
    bens: list[dict[str, Any]],
    passivos: list[dict[str, Any]],
    cotacoes: dict[str, dict[str, Any]] | None = None,
    hoje: date | None = None,
) -> dict[str, Any]:
    """Consolida carteira financeira, bens fora da B3 e passivos com exatidão em centavos."""
    hoje_ref = hoje or hoje_brasilia()
    cot = cotacoes or {}

    # 1. Carteira financeira (B3 + Renda Fixa)
    valor_rv = ZERO
    sem_cotacao: list[str] = []
    com_cotacao = False
    for pos in posicoes:
        ticker = str(pos.get("ticker") or "")
        preco = (cot.get(ticker) or {}).get("preco")
        if preco:
            com_cotacao = True
            valor_rv += _r2(_d(pos.get("qtd", 0)) * _d(preco))
        else:
            if ticker:
                sem_cotacao.append(ticker)
            valor_rv += _r2(_d(pos.get("custo_total", 0)))

    valor_rf = _r2(_d(valor_rf_hoje))
    carteira_financeira = _r2(valor_rv + valor_rf)

    # 2. Bens fora da B3
    por_categoria: dict[str, Decimal] = {cat: ZERO for cat in CATEGORIAS_BENS}
    prev_pgbl = ZERO
    prev_vgbl = ZERO
    liquidez: dict[str, Decimal] = {"alta": ZERO, "media": ZERO, "baixa": ZERO}
    exposicao_cambial = ZERO
    alerta_moeda_manual = False
    itens_desatualizados: list[dict[str, Any]] = []
    bens_por_id: dict[str, dict[str, Any]] = {}
    bens_avaliados: list[dict[str, Any]] = []

    for bem in bens:
        moeda = str(bem.get("moeda") or "BRL").upper()
        valor_orig = _d(bem.get("valor_original", 0))
        if moeda == "BRL":
            cambio_efetivo = 1.0
            valor_brl = _r2(valor_orig)
        else:
            cambio_d = _d(bem.get("cambio_brl", 1))
            cambio_efetivo = float(cambio_d)
            valor_brl = _r2(valor_orig * cambio_d)
            exposicao_cambial += valor_brl
            alerta_moeda_manual = True

        cat = str(bem.get("categoria") or "outros_bens")
        if cat in por_categoria:
            por_categoria[cat] += valor_brl
        else:
            por_categoria["outros_bens"] += valor_brl

        if cat == "previdencia":
            sub = str(bem.get("subtipo_previdencia") or "").lower()
            if sub == "pgbl":
                prev_pgbl += valor_brl
            elif sub == "vgbl":
                prev_vgbl += valor_brl

        liq = str(bem.get("liquidez") or "baixa").lower()
        if liq in liquidez:
            liquidez[liq] += valor_brl
        else:
            liquidez["baixa"] += valor_brl

        bid = str(bem.get("id") or "")
        avaliado = {
            "id": bid,
            "nome": str(bem.get("nome") or ""),
            "categoria": cat,
            "moeda": moeda,
            "cambio_efetivo": cambio_efetivo,
            "valor_brl": float(valor_brl),
        }
        bens_avaliados.append(avaliado)
        if bid:
            bens_por_id[bid] = {**avaliado, "_valor_brl_dec": valor_brl}

        dt = _para_data(bem.get("data_avaliacao"))
        if dt is not None:
            dias = (hoje_ref - dt).days
            if dias > DIAS_DESATUALIZADO:
                itens_desatualizados.append({
                    "tipo": "bem",
                    "id": bid,
                    "nome": str(bem.get("nome") or ""),
                    "data": dt.isoformat(),
                    "dias": dias,
                })

    total_bens_fora_b3 = _r2(sum(por_categoria.values(), ZERO))
    patrimonio_bruto = _r2(carteira_financeira + total_bens_fora_b3)

    # 3. Passivos e vínculos bem-passivo
    total_passivos = ZERO
    vinculados_soma: dict[str, Decimal] = {}
    for pas in passivos:
        saldo = _r2(_d(pas.get("saldo_devedor", 0)))
        total_passivos += saldo
        vinculo = pas.get("bem_vinculado_id")
        if vinculo and str(vinculo) in bens_por_id:
            vinculados_soma[str(vinculo)] = vinculados_soma.get(str(vinculo), ZERO) + saldo

        dt = _para_data(pas.get("data_referencia"))
        if dt is not None:
            dias = (hoje_ref - dt).days
            if dias > DIAS_DESATUALIZADO:
                itens_desatualizados.append({
                    "tipo": "passivo",
                    "id": str(pas.get("id") or ""),
                    "nome": str(pas.get("nome") or ""),
                    "data": dt.isoformat(),
                    "dias": dias,
                })

    total_passivos = _r2(total_passivos)
    patrimonio_liquido = _r2(patrimonio_bruto - total_passivos)

    bens_vinculados: list[dict[str, Any]] = []
    for bid, saldo_vinc in vinculados_soma.items():
        info = bens_por_id[bid]
        valor_bem_dec: Decimal = info["_valor_brl_dec"]
        bens_vinculados.append({
            "bem_id": bid,
            "nome": info["nome"],
            "categoria": info["categoria"],
            "valor_brl": float(valor_bem_dec),
            "saldo_devedor_vinculado": float(_r2(saldo_vinc)),
            "valor_liquido_bem": float(_r2(valor_bem_dec - saldo_vinc)),
        })

    # 4. Composição bruta (maior para menor, omitindo blocos zerados)
    blocos_dec: list[tuple[str, Decimal]] = [
        ("renda_variavel_b3", valor_rv),
        ("renda_fixa_br", valor_rf),
        ("imovel", por_categoria["imovel"]),
        ("previdencia", por_categoria["previdencia"]),
        ("exterior", por_categoria["exterior"]),
        ("outros_bens", por_categoria["outros_bens"]),
    ]
    composicao_bruta = [
        {
            "bloco": bloco,
            "rotulo": ROTULOS_BLOCO[bloco],
            "valor": float(_r2(val)),
            "pct": _pct(val, patrimonio_bruto),
        }
        for bloco, val in sorted(blocos_dec, key=lambda x: (-x[1], x[0]))
        if val > ZERO
    ]

    indice_endividamento_pct: float | None = (
        _pct(total_passivos, patrimonio_bruto) if patrimonio_bruto > ZERO else None
    )
    exposicao_cambial_r2 = _r2(exposicao_cambial)
    exposicao_cambial_pct = _pct(exposicao_cambial_r2, patrimonio_bruto)

    aviso_moeda_manual = (
        "O câmbio dos bens em moeda estrangeira foi informado manualmente e não reflete cotação em tempo real."
        if alerta_moeda_manual
        else None
    )

    if com_cotacao and not sem_cotacao:
        origem_precos = "Renda variável pelo valor de mercado; renda fixa líquida estimada hoje; bens fora da B3 por estimativa manual."
    elif com_cotacao and sem_cotacao:
        origem_precos = (
            "Renda variável pelo valor de mercado nos ativos com cotação e pelo custo de compra nos demais; "
            "bens fora da B3 por estimativa manual."
        )
    else:
        origem_precos = "Renda variável pelo custo de compra (sem cotação); renda fixa líquida estimada hoje; bens fora da B3 por estimativa manual."

    return {
        "valor_rv": float(valor_rv),
        "valor_rf_hoje": float(valor_rf),
        "carteira_financeira": float(carteira_financeira),
        "total_bens_fora_b3": float(total_bens_fora_b3),
        "patrimonio_bruto": float(patrimonio_bruto),
        "total_passivos": float(total_passivos),
        "patrimonio_liquido": float(patrimonio_liquido),
        "por_categoria": {k: float(_r2(v)) for k, v in por_categoria.items()},
        "previdencia_resumo": {
            "pgbl": float(_r2(prev_pgbl)),
            "vgbl": float(_r2(prev_vgbl)),
            "total": float(_r2(prev_pgbl + prev_vgbl)),
        },
        "bens_avaliados": bens_avaliados,
        "bens_vinculados": bens_vinculados,
        "composicao_bruta": composicao_bruta,
        "indice_endividamento_pct": indice_endividamento_pct,
        "exposicao_cambial_brl": float(exposicao_cambial_r2),
        "exposicao_cambial_pct": exposicao_cambial_pct,
        "alerta_moeda_manual": alerta_moeda_manual,
        "aviso_moeda_manual": aviso_moeda_manual,
        "liquidez_bens_fora_b3": {k: float(_r2(v)) for k, v in liquidez.items()},
        "itens_desatualizados": itens_desatualizados,
        "sem_cotacao": sorted(sem_cotacao),
        "com_cotacao": com_cotacao,
        "como_chegou": {
            "valor_rv": float(valor_rv),
            "valor_rf_hoje": float(valor_rf),
            "carteira_financeira": float(carteira_financeira),
            "total_bens_fora_b3": float(total_bens_fora_b3),
            "total_passivos": float(total_passivos),
            "patrimonio_bruto": float(patrimonio_bruto),
            "patrimonio_liquido": float(patrimonio_liquido),
            "sem_cotacao": sorted(sem_cotacao),
            "origem_precos": origem_precos,
        },
    }
