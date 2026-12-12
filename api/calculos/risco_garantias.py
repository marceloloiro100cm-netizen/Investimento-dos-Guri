"""V2-23: Motor exato de risco (estresse, drawdown máximo, volatilidade) e garantias ordinárias FGC.

Convenções alinhadas a oraculos/V2-23_oraculos.json e docs/RISCO_E_GARANTIAS_ORACULOS.md:
- Estresse e volatilidade: aritmética racional exata (Fraction) + arredondamento único no fim (ROUND_HALF_UP),
  incluindo cota inicial 1 na curva de patrimônio sem acrescentar retorno zero à amostra de volatilidade.
- Garantia ordinária do FGC: centavos inteiros, R$ 250.000 por (titular, conglomerado do emissor),
  teto global de R$ 1.000.000 por titular em ciclo fixo de 4 anos a partir do primeiro evento coberto
  (sem janela móvel), separação explícita de elegíveis x inelegíveis e aviso NÃO CONFIRMADO quando
  faltarem dados reais (titular, associação, conglomerado ou histórico completo).
"""
from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction
from itertools import combinations
from statistics import variance
from typing import Any

import catalogo as catalogo_ref
from calculos import calc as C
from calculos import rebalanceamento as RB
from fuso import hoje as hoje_brasilia

LIMITE_GRUPO_FGC_C = 25_000_000       # R$ 250.000,00 em centavos
TETO_GLOBAL_FGC_C = 100_000_000       # R$ 1.000.000,00 em centavos
ANOS_CICLO_FGC = 4

PRODUTOS_COBERTOS_FGC = frozenset({"CDB", "RDB", "LCI", "LCA", "POUPANCA", "LC", "LCD", "DPGE"})
PRODUTOS_SEM_FGC = frozenset({
    "LF", "LFS", "LIG", "DEBENTURE", "DEBENTURES", "CRI", "CRA",
    "TESOURO", "FUNDO_RF", "FUNDO", "COE", "FIDC", "CCB", "CDCA",
})

# Cenários sintéticos/estilizados baseados em T01, T02 e T03 (oraculos/V2-23_oraculos.json).
# Não representam projeção nem reproduzem séries históricas reais.
CENARIOS_ESTRESSE_SINTETICOS: tuple[dict[str, Any], ...] = (
    {
        "id": "choque_inicial",
        "nome": "Choque inicial e recuperação parcial (sintético)",
        "descricao": "Queda imediata de 40% seguida de alta de 25% e 10 meses estáveis (formato T01).",
        "retornos_pb": [-4000, 2500, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0],
        "periodos_ano": 12,
    },
    {
        "id": "crise_credito_2008",
        "nome": "Crise de crédito estilizada (formato 2008, sintético)",
        "descricao": "Alta inicial seguida de quedas prolongadas em vários meses consecutivos (formato T02).",
        "retornos_pb": [1000, -1000, -1000, -1000, -1000, -1000, 0, 0, 0, 0, 0, 1000],
        "periodos_ano": 12,
    },
    {
        "id": "recuperacao_v_2020",
        "nome": "Choque e recuperação em V estilizados (formato 2020, sintético)",
        "descricao": "Dois meses de queda forte seguidos de recuperação em V no mesmo ano (formato T03).",
        "retornos_pb": [-2000, -2000, 2500, 2500, 0, 0, 0, 0, 0, 0, 0, 0],
        "periodos_ano": 12,
    },
)


def _norm(texto: str | None) -> str:
    nfkd = unicodedata.normalize("NFKD", str(texto or ""))
    sem = "".join(c for c in nfkd if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", sem).strip().upper()


def _taxa_12(x: Fraction, raiz: bool = False) -> str:
    with localcontext() as ctx:
        ctx.prec = 50
        valor = Decimal(x.numerator) / Decimal(x.denominator)
        if raiz:
            valor = valor.sqrt()
        return format(valor.quantize(Decimal("1e-12"), rounding=ROUND_HALF_UP), "f")


def _centavos_half_up(x: Fraction) -> int:
    if x <= 0:
        return 0
    return (2 * x.numerator + x.denominator) // (2 * x.denominator)


def simular_estresse_serie(
    inicial_c: int,
    retornos_pb: list[int],
    periodos_ano: int = 12,
    aportes_fim_c: list[int] | None = None,
) -> dict[str, Any]:
    """Calcula estresse, drawdown máximo (com cota inicial 1) e volatilidade anual exatamente como o oráculo V2-23."""
    if inicial_c <= 0:
        raise ValueError("capital inicial deve ser positivo")
    if not retornos_pb:
        raise ValueError("informe ao menos um retorno")
    if periodos_ano not in (12, 252):
        raise ValueError("periodos_ano deve ser 12 ou 252")

    retornos = [Fraction(pb, 10_000) for pb in retornos_pb]
    aportes = aportes_fim_c if aportes_fim_c is not None else [0] * len(retornos)
    if len(aportes) != len(retornos):
        raise ValueError("aportes_fim_c deve ter o mesmo tamanho de retornos_pb")

    cotas: list[Fraction] = [Fraction(1)]
    saldo = Fraction(inicial_c)
    for r, aporte in zip(retornos, aportes, strict=True):
        cotas.append(cotas[-1] * (1 + r))
        saldo = saldo * (1 + r) + aporte

    pares = list(combinations(cotas, 2))
    dd: Fraction = min([Fraction(0)] + [fim / inicio - 1 for inicio, fim in pares if inicio])
    perda: Fraction = max([Fraction(0)] + [inicio - fim for inicio, fim in pares])
    vol: str | None = None
    if len(retornos) >= 2:
        vol = _taxa_12(variance(retornos) * periodos_ano, raiz=True)

    return {
        "saldo_final_c": _centavos_half_up(saldo),
        "retorno_acumulado": _taxa_12(cotas[-1] - 1),
        "drawdown_maximo": _taxa_12(dd),
        "maior_queda_c": _centavos_half_up(perda * inicial_c),
        "volatilidade_anual": vol,
    }


def _consumo_anterior_fgc(
    historico: list[dict[str, Any]],
    titular: str,
    evento: date,
    limite_grupo_c: int = LIMITE_GRUPO_FGC_C,
    teto_global_c: int = TETO_GLOBAL_FGC_C,
    anos_ciclo: int = ANOS_CICLO_FGC,
) -> int:
    """Reconstrói o consumo no ciclo fixo de 4 anos por titular (sem janela móvel)."""
    fim: date | None = None
    usado = 0
    for h in sorted(historico, key=lambda item: str(item.get("data_evento", ""))):
        if h.get("titular") != titular:
            continue
        dia = date.fromisoformat(str(h["data_evento"]))
        if dia >= evento:
            continue
        if fim is None or dia >= fim:
            fim = dia.replace(year=dia.year + anos_ciclo)
            usado = 0
        consumo = int(h["consumo_c"])
        if consumo <= 0 or consumo > limite_grupo_c:
            raise ValueError("consumo_c inválido no histórico FGC")
        usado += consumo
        if usado > teto_global_c:
            raise ValueError("histórico FGC excede o teto global no mesmo ciclo")
    return usado if fim is not None and evento < fim else 0


def avaliar_garantia_fgc(
    posicoes: list[dict[str, Any]],
    data_evento: date | str,
    historico: list[dict[str, Any]] | None = None,
    limite_grupo_c: int = LIMITE_GRUPO_FGC_C,
    teto_global_c: int = TETO_GLOBAL_FGC_C,
    anos_ciclo: int = ANOS_CICLO_FGC,
    historico_completo: bool = False,
) -> dict[str, Any]:
    """Avalia exposição bruta coberta e excessos FGC por (titular, conglomerado) e teto global de 4 anos."""
    evento = data_evento if isinstance(data_evento, date) else date.fromisoformat(str(data_evento))
    hist = list(historico or [])

    grupos: dict[tuple[str, str], int] = defaultdict(int)
    inelegivel_c = 0
    motivos_incompletos: list[str] = []
    if not historico_completo:
        motivos_incompletos.append("histórico completo de garantias acionadas em 4 anos não informado")

    for pos in posicoes:
        principal_c = int(pos.get("principal_c", 0))
        rendimentos_c = int(pos.get("rendimentos_c", 0))
        if principal_c <= 0 or rendimentos_c < 0:
            raise ValueError("valores de posição FGC inválidos")
        credito = principal_c + rendimentos_c
        prod = _norm(pos.get("produto"))
        if prod in PRODUTOS_COBERTOS_FGC:
            titular = str(pos.get("titular") or "").strip()
            grupo = str(pos.get("grupo") or "").strip()
            if not titular:
                titular = "__TITULAR_NAO_CONFIRMADO__"
                motivos_incompletos.append("titular (CPF) não confirmado")
            if not grupo:
                grupo = "__CONGLOMERADO_NAO_CONFIRMADO__"
                motivos_incompletos.append("conglomerado financeiro do emissor não confirmado")
            if pos.get("conglomerado_confirmado") is False:
                motivos_incompletos.append(f"conglomerado de '{grupo}' não confirmado no catálogo")
            grupos[(titular, grupo)] += credito
        elif prod in PRODUTOS_SEM_FGC:
            inelegivel_c += credito
        else:
            inelegivel_c += credito
            motivos_incompletos.append(f"produto '{prod or 'desconhecido'}' fora da lista confirmada do FGC")

    por_titular: dict[str, int] = defaultdict(int)
    detalhes_grupos: list[dict[str, Any]] = []
    for (titular, grupo), valor in sorted(grupos.items(), key=lambda x: (-x[1], x[0])):
        coberto_grupo = min(valor, limite_grupo_c)
        por_titular[titular] += coberto_grupo
        detalhes_grupos.append({
            "titular": titular,
            "conglomerado": grupo,
            "elegivel_c": valor,
            "excesso_grupo_c": valor - coberto_grupo,
            "coberto_grupo_c": coberto_grupo,
            "elegivel": round(valor / 100.0, 2),
            "excesso_grupo": round((valor - coberto_grupo) / 100.0, 2),
            "coberto_grupo": round(coberto_grupo / 100.0, 2),
        })

    garantido_c = 0
    for titular, valor_tit in por_titular.items():
        anterior = _consumo_anterior_fgc(
            hist, titular, evento, limite_grupo_c=limite_grupo_c, teto_global_c=teto_global_c, anos_ciclo=anos_ciclo
        )
        garantido_c += min(valor_tit, max(0, teto_global_c - anterior))

    elegivel_c = sum(grupos.values())
    apos_grupos_c = sum(por_titular.values())
    excesso_grupo_c = elegivel_c - apos_grupos_c
    excesso_global_c = apos_grupos_c - garantido_c

    motivos_unicos = list(dict.fromkeys(motivos_incompletos))
    incompleta = bool(motivos_unicos)
    aviso = (
        "NÃO CONFIRMADO: estimativa incompleta (" + "; ".join(motivos_unicos) + "). "
        "Não presuma teto integral nem substitua a apuração oficial do FGC."
        if incompleta
        else None
    )

    return {
        "elegivel_c": elegivel_c,
        "inelegivel_c": inelegivel_c,
        "excesso_grupo_c": excesso_grupo_c,
        "excesso_global_c": excesso_global_c,
        "garantia_bruta_c": garantido_c,
        "elegivel": round(elegivel_c / 100.0, 2),
        "inelegivel": round(inelegivel_c / 100.0, 2),
        "excesso_grupo": round(excesso_grupo_c / 100.0, 2),
        "excesso_global": round(excesso_global_c / 100.0, 2),
        "garantia_bruta": round(garantido_c / 100.0, 2),
        "por_conglomerado": detalhes_grupos,
        "estimativa_incompleta": incompleta,
        "status_confirmacao": "NAO_CONFIRMADO" if incompleta else "CONFIRMADO",
        "motivos_incompletos": motivos_unicos,
        "aviso": aviso,
    }


# Índice de instituições conhecidas -> conglomerado (V2-27 / V2-23)
_MAPA_CONGLOMERADOS: dict[str, str] = {}
for _inst in catalogo_ref.INSTITUICOES:
    _MAPA_CONGLOMERADOS[_norm(_inst["nome"])] = _inst["conglomerado"]
    _MAPA_CONGLOMERADOS[_norm(_inst["conglomerado"])] = _inst["conglomerado"]


def resolver_conglomerado(emissor: str | None) -> tuple[str, bool]:
    """Resolve emissor conhecido para o conglomerado financeiro; retorna (nome_grupo, confirmado)."""
    bruto = str(emissor or "").strip()
    if not bruto:
        return "", False
    chave = _norm(bruto)
    if chave in _MAPA_CONGLOMERADOS:
        return _MAPA_CONGLOMERADOS[chave], True
    # Correspondência por prefixo/inclusão clara de instituições do catálogo
    for inst in catalogo_ref.INSTITUICOES:
        n_inst = _norm(inst["nome"])
        n_cong = _norm(inst["conglomerado"])
        if chave == n_inst or chave == n_cong or (len(n_cong) >= 4 and n_cong in chave):
            return inst["conglomerado"], True
    return bruto, False


def _detectar_produto_fgc(nome: str, emissor: str = "") -> str:
    cob = RB.cobertura_fgc(nome, emissor)
    if cob == "tesouro":
        return "TESOURO"
    palavras = set(re.findall(r"[A-Z]+", _norm(nome)))
    # Exclusões têm precedência: "Fundo de CDB" e "LIG (troca de CDB)" não são cobertos.
    for p in ("LIG", "LF", "LFS", "CRI", "CRA", "DEBENTURE", "DEBENTURES", "COE", "FIDC", "CCB", "CDCA", "FUNDO"):
        if p in palavras:
            return p
    for p in ("CDB", "RDB", "LCI", "LCA", "POUPANCA", "LC", "LCD", "DPGE"):
        if p in palavras:
            return p
    return "DESCONHECIDO"


def analisar_risco_carteira(
    posicoes: list[dict[str, Any]],
    renda_fixa: list[dict[str, Any]],
    retornos_mensais: list[float],
    valor_total: float,
    hoje: date | None = None,
    limite_pct: float = RB.LIMITE_CONCENTRACAO_PCT,
    titular_padrao: str = "titular_padrao",
    historico_fgc: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Consolida métricas validadas da carteira, estresse sintético e garantia ordinária FGC."""
    hoje_ref = hoje or hoje_brasilia()

    # 1. Métricas da carteira (usando calc.metricas_risco corrigido)
    if retornos_mensais:
        m = C.metricas_risco(retornos_mensais, periodos_ano=12)
        metricas_carteira: dict[str, Any] = {
            "observacoes": len(retornos_mensais),
            "dados_insuficientes": len(retornos_mensais) < 2,
            "retorno_acumulado": round(float(m["retorno_acumulado"]), 6),
            "drawdown_maximo": round(float(m["drawdown_maximo"]), 6),
            "volatilidade_anual": round(float(m["volatilidade_anual"]), 6) if m["volatilidade_anual"] is not None else None,
            "aviso": (
                "Menos de 2 meses de histórico: volatilidade anualizada requer pelo menos 2 observações."
                if len(retornos_mensais) < 2
                else None
            ),
        }
    else:
        metricas_carteira = {
            "observacoes": 0,
            "dados_insuficientes": True,
            "retorno_acumulado": None,
            "drawdown_maximo": None,
            "volatilidade_anual": None,
            "aviso": "Sem histórico mensal suficiente para calcular drawdown e volatilidade da carteira.",
        }

    # 2. Cenários de estresse de anos ruins (sintéticos/estilizados)
    base_c = max(int(round(valor_total * 100)), 1_000_000)  # usa R$ 10.000 de referência se carteira zerada
    estresse = []
    for cen in CENARIOS_ESTRESSE_SINTETICOS:
        s = simular_estresse_serie(base_c, cen["retornos_pb"], periodos_ano=cen["periodos_ano"])
        estresse.append({
            "id": cen["id"],
            "nome": cen["nome"],
            "descricao": cen["descricao"],
            "sintetico": True,
            "valor_base": round(base_c / 100.0, 2),
            "saldo_final": round(s["saldo_final_c"] / 100.0, 2),
            "retorno_acumulado": round(float(s["retorno_acumulado"]), 6),
            "drawdown_maximo": round(float(s["drawdown_maximo"]), 6),
            "maior_queda": round(s["maior_queda_c"] / 100.0, 2),
            "volatilidade_anual": round(float(s["volatilidade_anual"]), 6) if s["volatilidade_anual"] is not None else None,
        })

    # 3. Garantia ordinária do FGC por conglomerado
    posicoes_fgc: list[dict[str, Any]] = []
    for r in renda_fixa:
        # No painel, valor é líquido. Entradas avulsas podem informar só o crédito bruto em valor.
        val_c = int(round(float(r.get("bruto_hoje", r.get("valor")) or 0.0) * 100))
        if val_c <= 0:
            continue
        emissor = str(r.get("emissor") or "").strip()
        grupo, confirmado = resolver_conglomerado(emissor)
        prod = _detectar_produto_fgc(str(r.get("nome") or ""), emissor)
        posicoes_fgc.append({
            "produto": prod,
            "principal_c": val_c,
            "rendimentos_c": 0,
            "titular": str(r.get("titular_id") or titular_padrao),
            "grupo": grupo or emissor,
            "conglomerado_confirmado": confirmado,
        })

    garantia_fgc = avaliar_garantia_fgc(
        posicoes_fgc,
        data_evento=hoje_ref,
        historico=historico_fgc,
        historico_completo=False,
    )

    # 4. Riscos de concentração (compatível com rebalanceamento.riscos)
    concentracao = RB.riscos(posicoes, renda_fixa, limite_pct=limite_pct)

    return {
        "valor_total": round(valor_total, 2),
        "metricas_carteira": metricas_carteira,
        "estresse_anos_ruins": estresse,
        "garantia_fgc": garantia_fgc,
        "concentracao": concentracao,
    }
