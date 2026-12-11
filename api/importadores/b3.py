"""Relatórios da Área do Investidor da B3 além de Negociação e Movimentação (que ficam em formatos.py).

- b3_proventos_recebidos : Extratos > Proventos recebidos (o que já caiu na conta)
- b3_eventos             : Eventos > Proventos a receber (agenda, ainda não pagos)
- b3_posicao             : Posição (uma aba por tipo de ativo). Não traz preço médio, então não vira
                           compra: serve para a classe dos ativos e para conferir as quantidades.

Mesma saída dos outros leitores. Nada é gravado aqui.
"""
from __future__ import annotations

from datetime import date

from calculos.consultor import aliquota_jcp

from .formatos import _cel, _indices, _linha_cabecalho, _resultado, classe_sugerida, data_iso, norm, numero, ticker_de

TIPOS_EVENTO = (("juros sobre capital", "jcp"), ("dividendo", "dividendo"), ("rendimento", "rendimento_fii"),
                ("amortizacao", "amortizacao"), ("restituicao de capital", "restituicao_capital"))


def quantidade(txt) -> float | None:
    """Quantidade de cotas: "1.000" é mil (separador de milhar), não um."""
    t = str(txt or "").strip()
    partes = t.split(".")
    if (len(partes) > 1 and "," not in t and partes[0].isdigit() and len(partes[0]) <= 3
            and all(len(p) == 3 and p.isdigit() for p in partes[1:])):
        return float(t.replace(".", ""))
    return numero(t)


def tipo_do_evento(txt: str) -> str | None:
    n = norm(txt)
    return next((v for k, v in TIPOS_EVENTO if n.startswith(k)), None)


def valor_por_cota(tipo: str, qtd: float, preco_unitario: float | None, valor: float | None, pagamento: str | None) -> float | None:
    """O app guarda o valor BRUTO por cota e desconta o IR do JCP no cálculo. A B3 mostra o JCP
    líquido no valor total e bruto no preço unitário. O preço unitário vem arredondado de jeito
    diferente em cada relatório; o líquido é igual em todos. Por isso o bruto sai do líquido, e o
    mesmo JCP lido de dois relatórios dá o mesmo registro (e não entra repetido)."""
    if tipo == "jcp":
        if valor and qtd:
            pag = date.fromisoformat(pagamento) if pagamento else None
            return round(valor / qtd / (1 - aliquota_jcp(pag)), 8)
        return round(preco_unitario, 8) if preco_unitario else None
    if valor and qtd:
        return round(valor / qtd, 8)
    return round(preco_unitario, 8) if preco_unitario else None


def _proventos(linhas, i, campos, confirmado: bool):
    idx = _indices(linhas[i], campos)
    regs, revisar, sem_data, ignorados = [], [], 0, {}
    for n, l in enumerate(linhas[i + 1:], start=i + 2):
        produto = _cel(l, idx, "produto").strip()
        if not produto:  # linha em branco ou de total
            continue
        t = ticker_de(produto.split(" - ")[0])
        tp = tipo_do_evento(_cel(l, idx, "evento"))
        if not tp:
            chave = _cel(l, idx, "evento").strip().lower() or "sem tipo"
            ignorados[chave] = ignorados.get(chave, 0) + 1
            continue
        d = data_iso(_cel(l, idx, "data"))
        if not d:
            sem_data += 1
            continue
        q = quantidade(_cel(l, idx, "qtd"))
        vpc = valor_por_cota(tp, q or 0, numero(_cel(l, idx, "preco")), numero(_cel(l, idx, "valor")), d)
        if not (t and q and vpc is not None):
            revisar.append(f"linha {n}: provento sem código, quantidade ou valor")
            continue
        regs.append({"ticker": t, "tipo": tp, "data_com": None, "data_pagamento": d, "valor_por_cota": vpc,
                     "qtd": q, "confirmado": confirmado})
    return regs, revisar, sem_data, ignorados


CAMPOS_RECEBIDOS = {"produto": ("produto",), "data": ("pagamento",), "evento": ("tipo de evento",),
                    "qtd": ("quantidade",), "preco": ("preco unitario",), "valor": ("valor liquido",)}


def b3_proventos_recebidos(linhas):
    i = _linha_cabecalho(linhas, ("produto", "pagamento", "tipo de evento", "valor liquido"))
    if i is None:
        return None
    regs, revisar, sem_data, ignorados = _proventos(linhas, i, CAMPOS_RECEBIDOS, confirmado=True)
    avisos = ["Proventos que já caíram na conta: entram como recebidos. O JCP entra pelo valor bruto e o app desconta o IR."]
    if ignorados:
        avisos.append("Ficaram de fora: " + ", ".join(f"{k} ({v})" for k, v in ignorados.items()))
    if sem_data:
        revisar.append(f"{sem_data} linha(s) sem data de pagamento")
    return _resultado("b3_proventos_recebidos", "proventos", regs, avisos, revisar)


CAMPOS_EVENTOS = {"produto": ("produto",), "data": ("previsao de pagamento",), "evento": ("tipo de evento",),
                  "qtd": ("quantidade",), "preco": ("preco unitario",), "valor": ("valor liquido",)}


def b3_eventos(linhas):
    i = _linha_cabecalho(linhas, ("produto", "tipo de evento", "previsao de pagamento"))
    if i is None:
        return None
    regs, revisar, sem_data, ignorados = _proventos(linhas, i, CAMPOS_EVENTOS, confirmado=False)
    avisos = ["Proventos anunciados e ainda não pagos: entram na agenda \"A receber\". Quando caírem, o extrato de "
              "Movimentação ou de Proventos recebidos confirma cada um sem repetir."]
    if sem_data:
        avisos.append(f"{sem_data} provento(s) ainda sem data de pagamento ficaram de fora; importe de novo quando a empresa marcar a data.")
    if ignorados:
        avisos.append("Ficaram de fora: " + ", ".join(f"{k} ({v})" for k, v in ignorados.items()))
    return _resultado("b3_eventos", "proventos", regs, avisos, revisar)


# ---------------------------------------------------------------------------
# posição
# ---------------------------------------------------------------------------
def _classe_da_aba(nome_aba: str, ticker: str, produto: str) -> str | None:
    a = norm(nome_aba)
    if a.startswith("acoes") or a.startswith("acao"):
        return "acao"
    if a.startswith("bdr"):
        return "bdr"
    if a.startswith("etf"):
        return "etf"
    if "imobiliario" in a or "fii" in a:
        return "fii"
    sugerida = classe_sugerida(ticker, produto)
    if not sugerida and a.startswith("fundo") and ticker.endswith("11"):
        return "fii"  # a aba de fundos listados traz os FII; o nome nem sempre diz "FII"
    return sugerida


def _renda_variavel(aba, linhas, i, posicao):
    idx = _indices(linhas[i], {"produto": ("produto",), "ticker": ("codigo de negociacao",), "qtd": ("quantidade",)})
    for l in linhas[i + 1:]:
        t, q = ticker_de(_cel(l, idx, "ticker")), quantidade(_cel(l, idx, "qtd"))
        if not (t and q):
            continue
        produto = _cel(l, idx, "produto").strip()
        p = posicao.setdefault(t, {"ticker": t, "qtd": 0.0, "classe": _classe_da_aba(aba["nome"], t, produto),
                                   "nome": produto.split(" - ", 1)[-1][:60]})
        p["qtd"] += q  # o mesmo ativo pode estar em duas corretoras


def _renda_fixa(linhas, i, renda_fixa):
    idx = _indices(linhas[i], {"produto": ("produto",), "emissor": ("emissor",), "indexador": ("indexador",),
                               "emissao": ("data de emissao",), "vencimento": ("vencimento",),
                               "valor": ("valor atualizado curva", "valor atualizado")})
    for l in linhas[i + 1:]:
        produto = _cel(l, idx, "produto").strip()
        if produto:
            renda_fixa.append({"nome": produto[:80], "emissor": _cel(l, idx, "emissor").strip()[:80],
                               "indexador": _cel(l, idx, "indexador").strip()[:20],
                               "emissao": data_iso(_cel(l, idx, "emissao")),
                               "vencimento": data_iso(_cel(l, idx, "vencimento")), "valor": numero(_cel(l, idx, "valor"))})


def b3_posicao(abas: list[dict]):
    """Junta as abas de renda variável (quantidade por código) e lista a renda fixa custodiada."""
    posicao: dict[str, dict] = {}
    renda_fixa: list[dict] = []
    achou = False
    for aba in abas or []:
        linhas = aba.get("linhas") or []
        i = _linha_cabecalho(linhas, ("produto", "codigo de negociacao", "quantidade disponivel"), ate=5)
        if i is not None:
            achou = True
            _renda_variavel(aba, linhas, i, posicao)
            continue
        i = _linha_cabecalho(linhas, ("produto", "indexador", "vencimento"), ate=5)
        if i is not None:
            achou = True
            _renda_fixa(linhas, i, renda_fixa)
    if not achou:
        return None
    lista = sorted(posicao.values(), key=lambda x: x["ticker"])
    avisos = ["A posição da B3 não traz o preço médio, então não vira compra: serve para conferir as quantidades "
              "depois de importar e para dizer a classe de cada ativo."]
    if renda_fixa:
        avisos.append(f"{len(renda_fixa)} título(s) de renda fixa na B3. A B3 não informa o valor aplicado nem a taxa: "
                      "lance cada um em Lançamentos > Renda fixa, com os dados da nota de aplicação ou do extrato do banco.")
    r = _resultado("b3_posicao", "conferencia", [], avisos)
    r.update(posicao=lista, renda_fixa_b3=renda_fixa,
             classes={p["ticker"]: p["classe"] for p in lista if p["classe"]})
    return r
