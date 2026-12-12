"""Reconhece o formato do arquivo e converte para registros normalizados.

Formatos:
- b3_negociacao    : Área do Investidor B3 > Extratos > Negociação (XLSX/CSV)
- b3_movimentacao  : Área do Investidor B3 > Extratos > Movimentação (proventos e eventos)
- b3_proventos_recebidos, b3_eventos, b3_posicao : outros relatórios da B3 (em b3.py)
- automatico       : planilha de banco reconhecida pelo nome das colunas (em automatico.py)
- modelo_movimentacoes / modelo_proventos / modelo_aplicacoes : modelos do app (CSV/XLSX)
- nota_corretagem  : nota de corretagem em PDF no padrão SINACOR
- generico         : qualquer planilha de banco ou corretora, com mapeamento de colunas feito na tela

Saída: {"formato", "destino", "registros": [...], "avisos": [...], "revisar": [...]}.
Nada é gravado aqui; a gravação só acontece depois da confirmação na tela.
"""
from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime

# ---------------------------------------------------------------------------
# utilidades
# ---------------------------------------------------------------------------
PADRAO_TICKER = re.compile(r"\b([A-Z]{4}\d{1,2})F?\b")
CAMPOS_SENSIVEIS = ("conta", "cpf", "cnpj", "agencia", "titular", "documento")


def norm(txt: str) -> str:
    t = unicodedata.normalize("NFKD", str(txt or "")).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().lower()


def numero(txt) -> float | None:
    if txt is None:
        return None
    if isinstance(txt, (int, float)):
        return float(txt)
    t = str(txt).strip().replace("R$", "").replace("%", "").replace("\u00a0", "").replace(" ", "")
    if t in ("", "-", "--"):
        return None
    neg = t.startswith("(") and t.endswith(")")
    t = t.strip("()")
    if "," in t and "." in t:
        t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
    elif "," in t:
        t = t.replace(",", ".")
    try:
        v = float(t)
    except ValueError:
        return None
    return -v if neg else v


def data_iso(txt) -> str | None:
    if txt is None:
        return None
    if isinstance(txt, (date, datetime)):
        return txt.strftime("%Y-%m-%d")
    t = str(txt).strip()[:19]
    for f in ("%d/%m/%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%Y", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            d = datetime.strptime(t if "T" in f or " " in f else t[:10], f).date()
            if 1990 <= d.year <= 2100:
                return d.isoformat()
        except ValueError:
            continue
    return None


def taxa_decimal(v: float | None) -> float:
    """Aceita 12,5 (por cento) ou 0,125 (decimal) e devolve decimal."""
    if not v:
        return 0.0
    return v / 100 if abs(v) > 1 else v


def ticker_de(txt: str) -> str | None:
    m = PADRAO_TICKER.search(str(txt or "").upper())
    return m.group(1) if m else None


def classe_sugerida(ticker: str, descricao: str = "") -> str | None:
    t, d = (ticker or "").upper(), norm(descricao).upper()
    if re.fullmatch(r"[A-Z]{4}[345678]", t):
        return "acao"
    if re.fullmatch(r"[A-Z]{4}3[2-59]", t):
        return "bdr"
    if t.endswith("11"):
        if any(k in d for k in ("FIAGRO", "FII", "IMOB", "FDO INV IMOB", "FUNDO DE INVESTIMENTO IMOBILI")):
            return "fii"
        if any(k in d for k in ("ETF", "ISHARES", "INDICE", "INDEX", "IT NOW", "TREND")):
            return "etf"
    return None


def rentabilidade(txt) -> tuple[str, float, float]:
    """"110% do CDI" -> ("pos", 110, 0); "IPCA + 6,5%" -> ("ipca", 100, 0.065); "Pré 12% a.a." -> ("pre", 100, 0.12)."""
    t = norm(txt)
    nums = [numero(x) for x in re.findall(r"\d+(?:[.,]\d+)?", t)]
    nums = [x for x in nums if x is not None]
    if "ipca" in t:
        return "ipca", 100.0, taxa_decimal(nums[0]) if nums else 0.0
    if "cdi" in t or "di" == t or "selic" in t:
        return "pos", nums[0] if nums else 100.0, 0.0
    if "pre" in t or nums:
        return "pre", 100.0, taxa_decimal(nums[0]) if nums else 0.0
    return "pos", 100.0, 0.0


def _linha_cabecalho(linhas: list[list[str]], obrigatorios: tuple[str, ...], ate: int = 40) -> int | None:
    for i, l in enumerate(linhas[:ate]):
        cab = [norm(c) for c in l]
        if all(any(o == c or c.startswith(o) for c in cab) for o in obrigatorios):
            return i
    return None


def _indices(cab: list[str], nomes: dict[str, tuple[str, ...]]) -> dict[str, int]:
    cabn = [norm(c) for c in cab]
    out = {}
    for campo, opcoes in nomes.items():
        for i, c in enumerate(cabn):
            if any(c == o or c.startswith(o) for o in opcoes):
                out[campo] = i
                break
    return out


def _cel(linha, idx, campo):
    i = idx.get(campo)
    return linha[i] if i is not None and i < len(linha) else ""


def _resultado(formato, destino, registros, avisos, revisar=None, rejeitados=None):
    return {"formato": formato, "destino": destino, "registros": registros, "avisos": avisos,
            "revisar": revisar or [], "rejeitados": rejeitados or []}


# ---------------------------------------------------------------------------
# B3: negociação
# ---------------------------------------------------------------------------
B3_NEG = {"data": ("data do negocio", "data"), "tipo": ("tipo de movimentacao", "tipo"),
          "mercado": ("mercado",), "ticker": ("codigo de negociacao", "codigo"),
          "qtd": ("quantidade",), "preco": ("preco",), "valor": ("valor",)}


def b3_negociacao(linhas):
    i = _linha_cabecalho(linhas, ("data do negocio", "codigo de negociacao", "quantidade"))
    if i is None:
        return None
    idx = _indices(linhas[i], B3_NEG)
    regs, avisos, revisar, rejeitados, ignoradas = [], [], [], [], 0
    for n, l in enumerate(linhas[i + 1:], start=i + 2):
        if not any(c.strip() for c in l):
            continue
        tipo = norm(_cel(l, idx, "tipo"))
        mercado = norm(_cel(l, idx, "mercado"))
        if "opcao" in mercado or "opcoes" in mercado or "termo" in mercado or "futuro" in mercado:
            ignoradas += 1
            rejeitados.append({
                "linha": n,
                "motivo_codigo": "derivativo_fora_escopo",
                "mensagem": f"linha {n}: operação de derivativo ({mercado or 'mercado fora de escopo'}) não apurada pelo app",
                "acao_sugerida": "Acompanhe derivativos (opções, termo e futuros) em controle separado.",
            })
            continue
        t = ticker_de(_cel(l, idx, "ticker"))
        d, q, p = data_iso(_cel(l, idx, "data")), numero(_cel(l, idx, "qtd")), numero(_cel(l, idx, "preco"))
        if not (t and d and q and p is not None) or tipo not in ("compra", "venda"):
            revisar.append(f"linha {n}: dados incompletos")
            rejeitados.append({
                "linha": n,
                "motivo_codigo": "dados_incompletos",
                "mensagem": f"linha {n}: faltam data, ativo, tipo, quantidade ou preço válidos",
                "acao_sugerida": "Confira a linha no extrato original e corrija ou lance manualmente.",
            })
            continue
        regs.append({"data": d, "ticker": t, "classe": classe_sugerida(t), "tipo": "C" if tipo == "compra" else "V",
                     "qtd": abs(q), "preco": p, "custos": 0.0, "day_trade": 0})
    if ignoradas:
        avisos.append(f"{ignoradas} operações de opções, termo ou futuro ficaram de fora (o app ainda não apura derivativos)")
    avisos.append("O extrato da B3 não traz custos (corretagem e emolumentos): importe as notas de corretagem "
                  "para o preço médio exato, ou ajuste os custos na tela.")
    avisos.append("Day trade não vem marcado no extrato da B3; marque na revisão se houver.")
    return _resultado("b3_negociacao", "movimentacoes", regs, avisos, revisar, rejeitados)


# ---------------------------------------------------------------------------
# B3: movimentação (proventos e eventos)
# ---------------------------------------------------------------------------
B3_MOV = {"es": ("entrada/saida", "entrada"), "data": ("data",), "mov": ("movimentacao",),
          "produto": ("produto",), "qtd": ("quantidade",), "preco": ("preco unitario", "preco"),
          "valor": ("valor da operacao", "valor")}


def b3_movimentacao(linhas):
    from .b3 import quantidade, valor_por_cota
    i = _linha_cabecalho(linhas, ("entrada/saida", "movimentacao", "produto"))
    if i is None:
        return None
    idx = _indices(linhas[i], B3_MOV)
    movs, provs, avisos, revisar = [], [], [], []
    tipos_prov = {"dividendo": "dividendo", "juros sobre capital proprio": "jcp", "rendimento": "rendimento_fii",
                  "amortizacao": "amortizacao", "restituicao de capital": "restituicao_capital"}
    ignorados: dict[str, int] = {}
    for n, l in enumerate(linhas[i + 1:], start=i + 2):
        if not any(c.strip() for c in l):
            continue
        mov = norm(_cel(l, idx, "mov"))
        produto = _cel(l, idx, "produto")
        t = ticker_de(produto.split(" - ")[0]) if produto else None
        d, q = data_iso(_cel(l, idx, "data")), quantidade(_cel(l, idx, "qtd")) or 0.0
        preco, valor = numero(_cel(l, idx, "preco")), numero(_cel(l, idx, "valor"))
        credito = norm(_cel(l, idx, "es")).startswith("cred")
        tp = next((v for k, v in tipos_prov.items() if mov.startswith(k)), None)
        if tp and t and d and credito:
            vpc = valor_por_cota(tp, q, preco, valor, d) if q else None
            if vpc is not None:
                provs.append({"ticker": t, "tipo": tp, "data_com": None, "data_pagamento": d,
                              "valor_por_cota": vpc, "qtd": q,
                              "confirmado": True})  # o extrato só lista o que já foi creditado
            else:
                revisar.append(f"linha {n}: provento sem quantidade ou valor")
        elif mov.startswith("desdobro") and t and d and q:
            # desdobramento = ações novas a custo zero (o custo total não muda)
            movs.append({"data": d, "ticker": t, "classe": classe_sugerida(t, produto), "tipo": "B",
                         "qtd": q, "preco": 0.0, "custos": 0.0, "day_trade": 0})
        elif mov.startswith("bonificacao") and t and d and q:
            movs.append({"data": d, "ticker": t, "classe": classe_sugerida(t, produto), "tipo": "B",
                         "qtd": q, "preco": preco or 0.0, "custos": 0.0, "day_trade": 0})
            if not preco:
                revisar.append(f"linha {n}: bonificação de {t} sem custo atribuído; preencha o valor informado pela empresa")
        elif mov.startswith("grupamento") and t and d:
            revisar.append(f"linha {n}: grupamento de {t}; informe o fator (ex.: 0,1 para 10 por 1) na revisão")
            movs.append({"data": d, "ticker": t, "classe": classe_sugerida(t, produto), "tipo": "G",
                         "qtd": 0.0, "preco": 0.0, "custos": 0.0, "day_trade": 0, "fator": None})
        elif mov.startswith("leilao de fracao") and t and d and q and valor:
            movs.append({"data": d, "ticker": t, "classe": classe_sugerida(t, produto), "tipo": "V",
                         "qtd": q, "preco": round(valor / q, 8), "custos": 0.0, "day_trade": 0})
        else:
            chave = mov or "sem descrição"
            ignorados[chave] = ignorados.get(chave, 0) + 1
    if ignorados:
        lista = ", ".join(f"{k} ({v})" for k, v in sorted(ignorados.items(), key=lambda x: -x[1])[:8])
        avisos.append("Linhas sem efeito na apuração ficaram de fora (compras e vendas vêm do extrato de "
                      f"negociação): {lista}")
    if any(p["tipo"] == "jcp" for p in provs):
        avisos.append("O JCP entra pelo valor bruto por ação (o extrato mostra o líquido no total); o app desconta o IR.")
    destino = "misto" if movs and provs else ("proventos" if provs else "movimentacoes")
    return {"formato": "b3_movimentacao", "destino": destino, "registros": provs if destino == "proventos" else movs,
            "movimentacoes": movs, "proventos": provs, "avisos": avisos, "revisar": revisar}


# ---------------------------------------------------------------------------
# modelos do app
# ---------------------------------------------------------------------------
def modelo(linhas):
    i = _linha_cabecalho(linhas, ("data", "ticker", "tipo", "qtd", "preco"))
    if i is not None:
        idx = _indices(linhas[i], {k: (k,) for k in ("data", "ticker", "classe", "tipo", "qtd", "preco", "custos", "day_trade", "fator")})
        regs, revisar = [], []
        for n, l in enumerate(linhas[i + 1:], start=i + 2):
            if not any(c.strip() for c in l):
                continue
            t, d = ticker_de(_cel(l, idx, "ticker")), data_iso(_cel(l, idx, "data"))
            tipo = _cel(l, idx, "tipo").strip().upper()[:1]
            q, p = numero(_cel(l, idx, "qtd")), numero(_cel(l, idx, "preco"))
            if not (t and d and tipo in "CVBDG" and tipo):
                revisar.append(f"linha {n}: dados incompletos")
                continue
            classe = norm(_cel(l, idx, "classe")) or classe_sugerida(t)
            regs.append({"data": d, "ticker": t, "classe": classe, "tipo": tipo, "qtd": q or 0.0, "preco": p or 0.0,
                         "custos": numero(_cel(l, idx, "custos")) or 0.0,
                         "day_trade": 1 if _cel(l, idx, "day_trade").strip().lower() in ("1", "sim", "true") else 0,
                         **({"fator": numero(_cel(l, idx, "fator"))} if tipo in "DG" else {})})
        return _resultado("modelo_movimentacoes", "movimentacoes", regs, [], revisar)
    i = _linha_cabecalho(linhas, ("ticker", "tipo", "data_pagamento", "valor_por_cota", "qtd"))
    if i is not None:
        idx = _indices(linhas[i], {k: (k,) for k in ("ticker", "tipo", "data_com", "data_pagamento", "valor_por_cota", "qtd")})
        regs, revisar = [], []
        for n, l in enumerate(linhas[i + 1:], start=i + 2):
            if not any(c.strip() for c in l):
                continue
            t, d = ticker_de(_cel(l, idx, "ticker")), data_iso(_cel(l, idx, "data_pagamento"))
            v, q = numero(_cel(l, idx, "valor_por_cota")), numero(_cel(l, idx, "qtd"))
            if not (t and d and v is not None and q):
                revisar.append(f"linha {n}: dados incompletos")
                continue
            regs.append({"ticker": t, "tipo": norm(_cel(l, idx, "tipo")) or "dividendo",
                         "data_com": data_iso(_cel(l, idx, "data_com")), "data_pagamento": d,
                         "valor_por_cota": v, "qtd": q})
        return _resultado("modelo_proventos", "proventos", regs, [], revisar)
    i = _linha_cabecalho(linhas, ("nome", "tipo", "valor", "inicio", "vencimento"))
    if i is not None:
        idx = _indices(linhas[i], {k: (k,) for k in ("nome", "emissor", "tipo", "pct_cdi", "taxa_aa", "valor", "inicio", "vencimento", "isento")})
        regs, revisar = [], []
        for n, l in enumerate(linhas[i + 1:], start=i + 2):
            if not any(c.strip() for c in l):
                continue
            v, ini, venc = numero(_cel(l, idx, "valor")), data_iso(_cel(l, idx, "inicio")), data_iso(_cel(l, idx, "vencimento"))
            tipo = norm(_cel(l, idx, "tipo"))
            if not (v and ini and venc and tipo in ("pos", "pre", "ipca")):
                revisar.append(f"linha {n}: dados incompletos")
                continue
            regs.append({"nome": _cel(l, idx, "nome")[:80], "emissor": _cel(l, idx, "emissor")[:80], "tipo": tipo,
                         "pct_cdi": numero(_cel(l, idx, "pct_cdi")) or 100.0, "taxa_aa": taxa_decimal(numero(_cel(l, idx, "taxa_aa"))),
                         "valor": v, "inicio": ini, "vencimento": venc,
                         "isento": _cel(l, idx, "isento").strip().lower() in ("1", "sim", "true")})
        return _resultado("modelo_aplicacoes", "aplicacoes", regs, [], revisar)
    return None


# ---------------------------------------------------------------------------
# genérico: mapeamento de colunas feito pela pessoa
# ---------------------------------------------------------------------------
CAMPOS_DESTINO = {
    "movimentacoes": ("data", "ticker", "tipo", "qtd", "preco", "custos", "classe"),
    "proventos": ("ticker", "tipo", "data_pagamento", "valor_por_cota", "qtd", "data_com", "valor_total"),
    "aplicacoes": ("nome", "emissor", "tipo", "pct_cdi", "taxa_aa", "valor", "inicio", "vencimento"),
}


def amostra_para_mapeamento(linhas, max_linhas=8):
    """Sem formato reconhecido: devolve o provável cabeçalho e algumas linhas para a pessoa mapear."""
    i = next((k for k, l in enumerate(linhas[:40]) if sum(1 for c in l if c.strip()) >= 3), 0)
    cab = [c for c in linhas[i]] if linhas else []
    # colunas com nomes sensíveis não são oferecidas (conta, CPF etc. não entram no app)
    colunas = [{"indice": k, "nome": c} for k, c in enumerate(cab) if c.strip() and not any(s in norm(c) for s in CAMPOS_SENSIVEIS)]
    return {"linha_cabecalho": i, "colunas": colunas,
            "exemplos": [[l[c["indice"]] if c["indice"] < len(l) else "" for c in colunas] for l in linhas[i + 1:i + 1 + max_linhas]]}


def generico(linhas, mapa: dict):
    destino = mapa.get("destino")
    if destino not in CAMPOS_DESTINO:
        raise ValueError("destino inválido")
    i = int(mapa.get("linha_cabecalho", 0))
    colunas = {k: int(v) for k, v in (mapa.get("colunas") or {}).items() if k in CAMPOS_DESTINO[destino] and v is not None}
    fixos = {k: v for k, v in (mapa.get("fixos") or {}).items() if k in CAMPOS_DESTINO[destino]}
    regs, revisar = [], []
    vocab_tipo = {"compra": "C", "c": "C", "venda": "V", "v": "V", "credito": "C", "debito": "V"}
    for n, l in enumerate(linhas[i + 1:], start=i + 2):
        if not any(c.strip() for c in l):
            continue
        val = {k: (l[c] if c < len(l) else "") for k, c in colunas.items()}
        val.update({k: v for k, v in fixos.items() if not val.get(k)})
        if destino == "movimentacoes":
            t, d = ticker_de(val.get("ticker", "")), data_iso(val.get("data"))
            tipo = vocab_tipo.get(norm(val.get("tipo", "")), str(val.get("tipo", "")).strip().upper()[:1])
            q, p = numero(val.get("qtd")), numero(val.get("preco"))
            if not (t and d and tipo in ("C", "V") and q and p is not None):
                revisar.append(f"linha {n}: dados incompletos")
                continue
            regs.append({"data": d, "ticker": t, "classe": norm(val.get("classe", "")) or classe_sugerida(t),
                         "tipo": tipo, "qtd": abs(q), "preco": p, "custos": numero(val.get("custos")) or 0.0, "day_trade": 0})
        elif destino == "proventos":
            t, d, q = ticker_de(val.get("ticker", "")), data_iso(val.get("data_pagamento")), numero(val.get("qtd"))
            vpc, tot = numero(val.get("valor_por_cota")), numero(val.get("valor_total"))
            if vpc is None and tot and q:
                vpc = tot / q
            if not (t and d and q and vpc is not None):
                revisar.append(f"linha {n}: dados incompletos")
                continue
            tp = norm(val.get("tipo", "dividendo"))
            tp = "jcp" if "juros" in tp or "jcp" in tp else ("rendimento_fii" if "rendimento" in tp else "dividendo")
            regs.append({"ticker": t, "tipo": tp, "data_com": data_iso(val.get("data_com")), "data_pagamento": d,
                         "valor_por_cota": vpc, "qtd": q})
        else:
            v, ini, venc = numero(val.get("valor")), data_iso(val.get("inicio")), data_iso(val.get("vencimento"))
            tipo, pct, taxa = rentabilidade(val.get("tipo", ""))
            if not (v and ini and venc):
                revisar.append(f"linha {n}: dados incompletos")
                continue
            nome = str(val.get("nome", ""))[:80]
            regs.append({"nome": nome, "emissor": str(val.get("emissor", ""))[:80], "tipo": tipo,
                         "pct_cdi": numero(val.get("pct_cdi")) or pct, "taxa_aa": taxa_decimal(numero(val.get("taxa_aa"))) or taxa,
                         "valor": v, "inicio": ini, "vencimento": venc,
                         "isento": any(k in norm(nome) for k in ("lci", "lca", "cri", "cra", "incentivad"))})
    return _resultado("generico", destino, regs, [], revisar)


# ---------------------------------------------------------------------------
# nota de corretagem (SINACOR)
# ---------------------------------------------------------------------------
RE_NEGOCIO = re.compile(
    r"(?:1-BOVESPA|B3 RV LISTADO|BOVESPA)\s+([CV])\s+(VISTA|FRACIONARIO|OPCAO DE COMPRA|OPCAO DE VENDA|EXERC OPC \w+|TERMO)\s+"
    r"(.+?)\s+([\d.]+)\s+([\d.]+,\d{2,8})\s+([\d.]+,\d{2})\s+([DC])\s*$", re.M)
RE_DATA = re.compile(r"Data preg[aã]o\s*\n?\s*.*?(\d{2}/\d{2}/\d{4})", re.I | re.S)
RE_CUSTOS = re.compile(r"(Taxa de liquida[cç][aã]o|Taxa de [Rr]egistro|Emolumentos|Taxa Operacional|Corretagem|"
                       r"Execu[cç][aã]o|Taxa de Cust[oó]dia|ISS(?: \(SÃO PAULO\))?|Impostos|Outros)\s+([\d.]+,\d{2})\s*([DC])?")


def nota_corretagem(paginas: list[str]):
    regs, avisos, revisar = [], [], []
    texto_total = "\n".join(paginas)
    if "BOVESPA" not in texto_total.upper() and "B3 RV" not in texto_total.upper():
        return None
    for num, pag in enumerate(paginas, start=1):
        m = RE_DATA.search(pag)
        pregao = data_iso(m.group(1)) if m else None
        negocios = list(RE_NEGOCIO.finditer(pag))
        if not negocios:
            continue
        if not pregao:
            revisar.append(f"página {num}: data do pregão não encontrada")
            continue
        custos = sum(numero(v) or 0 for nome, v, dc in RE_CUSTOS.findall(pag) if dc != "C")
        # rateio pelo valor de todas as operações da nota; a parte das opções (não importadas) fica com elas
        total_ops = sum(numero(g.group(6)) or 0 for g in negocios)
        por_ticker: dict[str, set] = {}
        pagina_regs = []
        for g in negocios:
            cv, mercado, spec, q, p, v = g.group(1), g.group(2), g.group(3), numero(g.group(4)), numero(g.group(5)), numero(g.group(6))
            if mercado.startswith(("OPCAO", "EXERC", "TERMO")):
                avisos.append(f"página {num}: operação de {mercado.lower()} ignorada")
                continue
            t = ticker_de(spec)
            reg = {"data": pregao, "ticker": t, "classe": classe_sugerida(t or "", spec) if t else None, "tipo": cv,
                   "qtd": q, "preco": p, "custos": round(custos * (v / total_ops), 2) if total_ops else 0.0,
                   "day_trade": 0, "descricao": spec.strip()[:60]}
            if not t:
                revisar.append(f"página {num}: informe o código de negociação de \"{spec.strip()[:40]}\"")
            por_ticker.setdefault(t or reg["descricao"], set()).add(cv)
            pagina_regs.append(reg)
        for r in pagina_regs:
            if por_ticker.get(r["ticker"] or r["descricao"]) == {"C", "V"}:
                r["day_trade"] = 1
        if any(r["day_trade"] for r in pagina_regs):
            avisos.append(f"página {num}: compra e venda do mesmo ativo no mesmo pregão; a quantidade casada entra como day trade")
        regs.extend(pagina_regs)
    if not regs:
        return None
    avisos.append("Custos da nota distribuídos entre as operações pelo valor de cada uma.")
    return _resultado("nota_corretagem", "movimentacoes", regs, avisos, revisar)


# ---------------------------------------------------------------------------
# entrada principal
# ---------------------------------------------------------------------------
def interpretar(tipo: str, lido: dict, mapa: dict | None = None) -> dict:
    if tipo == "pdf":
        r = nota_corretagem(lido.get("paginas", []))
        if r:
            return r
        linhas = lido.get("tabelas", [])
    else:
        linhas = lido.get("linhas", [])
    if mapa:
        return generico(linhas, mapa)
    from .automatico import automatico
    from .b3 import b3_eventos, b3_posicao, b3_proventos_recebidos

    r = b3_posicao(lido.get("abas"))
    if r is not None:
        return r
    for f in (b3_negociacao, b3_movimentacao, b3_proventos_recebidos, b3_eventos, modelo, automatico):
        r = f(linhas)
        if r is not None:
            return r
    return {"formato": "desconhecido", "destino": None, "registros": [], "avisos": [],
            "revisar": [], "mapeamento": amostra_para_mapeamento(linhas)}
