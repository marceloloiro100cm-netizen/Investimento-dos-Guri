"""Planilha de banco ou corretora sem formato conhecido: adivinha o que cada coluna é pelo nome.

Procura o cabeçalho, casa os nomes das colunas com sinônimos e, se acha todos os campos obrigatórios
de um destino (compras e vendas, proventos ou renda fixa), monta o mesmo mapa que a pessoa montaria
na tela e lê com o leitor genérico. Se não tiver certeza, devolve None e a tela pede o mapeamento.
"""
from __future__ import annotations

from .formatos import CAMPOS_SENSIVEIS, generico, norm

SINONIMOS = {
    "movimentacoes": {
        "data": ("data do negocio", "data da operacao", "data operacao", "data do pregao", "data pregao", "data de negociacao", "data"),
        "ticker": ("codigo de negociacao", "codigo do ativo", "ticker", "ativo", "papel", "codigo", "simbolo", "acao"),
        "tipo": ("tipo de operacao", "compra/venda", "c/v", "operacao", "natureza", "tipo de movimentacao", "tipo"),
        "qtd": ("quantidade", "qtde", "qtd", "quant"),
        "preco": ("preco unitario", "preco medio", "preco", "valor unitario", "cotacao", "pu"),
        "custos": ("custos", "taxas", "corretagem", "despesas"),
    },
    "proventos": {
        "ticker": ("codigo de negociacao", "ticker", "ativo", "papel", "codigo", "produto"),
        "data_pagamento": ("data de pagamento", "data do pagamento", "pagamento", "data de credito", "data"),
        "tipo": ("tipo de provento", "tipo de evento", "evento", "provento", "tipo"),
        "qtd": ("quantidade", "qtde", "qtd"),
        "valor_total": ("valor liquido", "valor recebido", "valor creditado", "valor total", "valor bruto", "valor"),
        "valor_por_cota": ("valor por cota", "valor por acao", "valor unitario", "preco unitario"),
    },
    "aplicacoes": {
        "nome": ("produto", "titulo", "investimento", "aplicacao", "papel", "ativo", "nome", "descricao"),
        "emissor": ("emissor", "instituicao emissora", "banco emissor", "emitente"),
        "tipo": ("indexador", "tipo de rentabilidade", "remuneracao", "rentabilidade", "taxa contratada", "taxa", "tipo"),
        "valor": ("valor aplicado", "valor investido", "valor da aplicacao", "valor inicial", "aplicado", "valor original"),
        "inicio": ("data de aplicacao", "data da aplicacao", "data aplicacao", "data de inicio", "data inicial", "inicio", "data de emissao", "emissao"),
        "vencimento": ("data de vencimento", "vencimento"),
    },
}
OBRIGATORIOS = {
    "movimentacoes": ("data", "ticker", "tipo", "qtd", "preco"),
    "proventos": ("ticker", "data_pagamento", "qtd"),
    "aplicacoes": ("nome", "valor", "inicio", "vencimento"),
}
NOMES_DESTINO = {"movimentacoes": "compras e vendas", "proventos": "proventos", "aplicacoes": "renda fixa"}


def casar_colunas(cab: list[str], sinonimos: dict[str, tuple[str, ...]]) -> dict[str, int]:
    """Cada campo pega a coluna cujo nome casa com o sinônimo mais específico; cada coluna serve a um campo só.
    Primeiro nomes iguais, depois nomes que começam com o sinônimo."""
    cabn = [norm(c) for c in cab]
    livres = {k for k, c in enumerate(cabn) if c and not any(s in c for s in CAMPOS_SENSIVEIS)}
    achados: dict[str, int] = {}
    for modo in ("igual", "comeca"):
        for campo, opcoes in sinonimos.items():
            if campo in achados:
                continue
            for o in opcoes:
                k = next((k for k in sorted(livres) if (cabn[k] == o if modo == "igual" else cabn[k].startswith(o + " ") or cabn[k].startswith(o + "("))), None)
                if k is not None:
                    achados[campo] = k
                    livres.discard(k)
                    break
    return achados


def _melhor_mapa(linhas):
    melhor = None
    for i, l in enumerate(linhas[:40]):
        if sum(1 for c in l if str(c).strip()) < 3:
            continue
        for destino, sinonimos in SINONIMOS.items():
            col = casar_colunas(l, sinonimos)
            obrig = OBRIGATORIOS[destino]
            if destino == "proventos" and not ({"valor_total", "valor_por_cota"} & set(col)):
                continue
            if all(c in col for c in obrig):
                nota = len(col) + len(obrig)
                if not melhor or nota > melhor[0]:
                    melhor = (nota, {"destino": destino, "linha_cabecalho": i, "colunas": col})
        if melhor:
            return melhor[1]  # o primeiro cabeçalho completo é o da tabela
    return None


def automatico(linhas):
    mapa = _melhor_mapa(linhas)
    if not mapa:
        return None
    r = generico(linhas, mapa)
    if not r["registros"]:
        return None
    cab = linhas[mapa["linha_cabecalho"]]
    usadas = ", ".join(f"{campo} = \"{cab[k]}\"" for campo, k in mapa["colunas"].items())
    r["formato"] = "automatico"
    r["avisos"] = [f"Formato reconhecido pelo nome das colunas, como {NOMES_DESTINO[mapa['destino']]} "
                   f"({usadas}). Confira as linhas antes de confirmar."] + r["avisos"]
    r["mapa"] = mapa
    return r
