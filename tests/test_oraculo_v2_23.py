"""V2-23. Referência independente, sem importar o motor ou consultar serviços."""

import json
from collections import defaultdict
from datetime import date
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction
from itertools import combinations
from pathlib import Path
from statistics import variance

import pytest


ARQUIVO = Path(__file__).resolve().parents[1] / "oraculos" / "V2-23_oraculos.json"
DADOS = json.loads(ARQUIVO.read_text(encoding="utf-8"))
RISCO, FGC = DADOS["risco"], DADOS["fgc"]
COBERTOS = {"CDB", "RDB", "LCI", "LCA", "POUPANCA"}
EXCLUIDOS = {"LF", "LIG", "DEBENTURE", "CRI", "CRA", "TESOURO", "FUNDO_RF"}


def test_contrato_dos_vetores():
    assert DADOS["pacote"] == "V2-23" and DADOS["dados_ficticios"] is True
    assert DADOS["limites_fgc"] == {
        "por_titular_conglomerado_c": 25_000_000,
        "por_titular_periodo_c": 100_000_000,
        "anos": 4,
        "contratos_desde": "2017-12-22",
    }
    assert [c["id"] for c in RISCO + FGC] == [f"T{i:02}" for i in range(1, 31)]
    for caso in RISCO + FGC:
        assert caso["regra"] and caso["fronteira"] and len(caso["passos"]) >= 2
        assert caso["fonte"] and set(caso["fonte"]) <= DADOS["fontes"].keys()
        for chave, valor in caso["esperado"].items():
            if chave.endswith("_c"):
                assert type(valor) is int and valor >= 0


def _taxa(x, raiz=False):
    with localcontext() as ctx:
        ctx.prec = 50
        valor = Decimal(x.numerator) / Decimal(x.denominator)
        if raiz:
            valor = valor.sqrt()
        return format(valor.quantize(Decimal("1e-12"), rounding=ROUND_HALF_UP), "f")


def _centavos(x):
    # Fração não negativa. Empate de meio centavo sobe.
    return (2 * x.numerator + x.denominator) // (2 * x.denominator)


@pytest.mark.parametrize("caso", RISCO, ids=[c["id"] for c in RISCO])
def test_estresse_e_volatilidade(caso):
    e = caso["entradas"]
    assert caso["sintetico"] is True
    assert type(e["inicial_c"]) is int and e["inicial_c"] > 0
    assert e["periodos_ano"] in (12, 252)
    pb = e["retornos_pb"]
    assert pb and all(type(p) is int and p >= -10_000 for p in pb)
    retornos = [Fraction(p, 10_000) for p in pb]
    aportes = e.get("aportes_fim_c", [0] * len(pb))
    assert all(type(a) is int and a >= 0 for a in aportes)
    cotas = [Fraction(1)]
    saldo = Fraction(e["inicial_c"])
    for r, aporte in zip(retornos, aportes, strict=True):
        cotas.append(cotas[-1] * (1 + r))
        saldo = saldo * (1 + r) + aporte

    # Todos os pares em ordem temporal, inclusive o valor antes do primeiro choque.
    # A queda monetária mede a perda do capital inicial, sem os fluxos posteriores.
    pares = list(combinations(cotas, 2))
    dd = min([0] + [fim / inicio - 1 for inicio, fim in pares if inicio])
    perda = max([0] + [inicio - fim for inicio, fim in pares])
    vol = None
    if len(retornos) >= 2:
        vol = _taxa(variance(retornos) * e["periodos_ano"], raiz=True)
    assert caso["esperado"] == {
        "saldo_final_c": _centavos(saldo),
        "retorno_acumulado": _taxa(cotas[-1] - 1),
        "drawdown_maximo": _taxa(dd),
        "maior_queda_c": _centavos(perda * e["inicial_c"]),
        "volatilidade_anual": vol,
    }


def _consumo_anterior(historico, titular, evento):
    """Reconstrói períodos por credor a partir dos eventos, sem janela móvel."""
    fim = None
    usado = 0
    for h in sorted(historico, key=lambda item: item["data_evento"]):
        if h["titular"] != titular:
            continue
        dia = date.fromisoformat(h["data_evento"])
        assert dia < evento
        if fim is None or dia >= fim:
            fim, usado = dia.replace(year=dia.year + 4), 0
        assert type(h["consumo_c"]) is int and 0 < h["consumo_c"] <= 25_000_000
        usado += h["consumo_c"]
        assert usado <= 100_000_000
    return usado if fim and evento < fim else 0


@pytest.mark.parametrize("caso", FGC, ids=[c["id"] for c in FGC])
def test_garantia_ordinaria(caso):
    e = caso["entradas"]
    evento = date.fromisoformat(e["data_evento"])
    grupos = defaultdict(int)
    fora = 0
    for p in e["posicoes"]:
        assert type(p["principal_c"]) is int and p["principal_c"] > 0
        assert type(p["rendimentos_c"]) is int and p["rendimentos_c"] >= 0
        assert p["produto"] in COBERTOS | EXCLUIDOS
        credito = p["principal_c"] + p["rendimentos_c"]
        if p["produto"] in COBERTOS:
            assert p["titular"] and p["grupo"]
            grupos[p["titular"], p["grupo"]] += credito
        else:
            fora += credito

    por_titular = defaultdict(int)
    for (titular, _grupo), valor in grupos.items():
        por_titular[titular] += min(valor, 25_000_000)
    garantido = 0
    for titular, valor in por_titular.items():
        anterior = _consumo_anterior(e["historico"], titular, evento)
        garantido += min(valor, 100_000_000 - anterior)
    elegivel = sum(grupos.values())
    apos_grupos = sum(por_titular.values())
    assert caso["esperado"] == {
        "elegivel_c": elegivel,
        "inelegivel_c": fora,
        "excesso_grupo_c": elegivel - apos_grupos,
        "excesso_global_c": apos_grupos - garantido,
        "garantia_bruta_c": garantido,
    }
