"""Compara a sugestão do app com a análise independente em 105 cenários de R$ 100 mil.

    python3 tests/comparar_assessoria.py            # tabela atual do app
    python3 tests/comparar_assessoria.py referencia # tabela genérica de referência da skill

Critério de "bate":
1. conformidade: a sugestão do app não pode gerar nenhum alerta de erro (perfil, prazo,
   reserva, carência, crédito privado);
2. e aderência: diferença de alocação por classe de até 15 pontos percentuais (metade da
   soma das diferenças absolutas), ou carteira equivalente para o cliente: retorno líquido
   esperado no máximo 0,30 p.p. ao ano abaixo e volatilidade no máximo 1 p.p. acima.
"""
from __future__ import annotations

import csv
import itertools
import os
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from oraculo_assessoria import analise  # noqa: E402,I001

import assessoria as M  # noqa: E402
from calculos import calc as C  # noqa: E402

VALOR = 100_000
PERFIS = ["conservador", "moderado", "agressivo"]
PRAZOS = [0.5, 1, 1.5, 2, 4, 8, 15]
RESERVAS = [(True, None), (False, 2_000), (False, 5_000), (False, 10_000), (False, None)]
LIMITE_DISTANCIA = 15.0
LIMITE_RETORNO = 0.0030
LIMITE_VOL = 0.010


def tabela_referencia_skill() -> dict:
    """Tabela genérica da skill (alocacao_sugerida), para medir o ponto de partida."""
    tab = {}
    for perfil in PERFIS:
        tab[perfil] = {}
        for faixa, prazo in (("curto", 0.5), ("curto_pre", 1.5), ("medio", 4), ("longo", 8), ("muito_longo", 15)):
            p = C.alocacao_sugerida(perfil, prazo)["pesos"]
            tab[perfil][faixa] = [p[k] * 100 for k in ("pos_fixado", "inflacao", "prefixado", "multimercado", "fii", "acoes_brasil", "exterior")]
    return tab


def cenarios():
    for perfil, prazo, (tem, gasto) in itertools.product(PERFIS, PRAZOS, RESERVAS):
        yield {"perfil": perfil, "prazo": prazo, "tem_reserva": tem, "gasto": gasto}


def comparar(tabela=None, reserva_separada=False):
    linhas = []
    for c in cenarios():
        app = M.sugerir(VALOR, c["prazo"], c["perfil"], c["tem_reserva"], c["gasto"], tabela=tabela)
        ora = analise(VALOR, c["prazo"], c["perfil"], c["tem_reserva"], c["gasto"], reserva_separada=reserva_separada)
        av_app = M.avaliar(VALOR, c["prazo"], c["perfil"], app["produtos"], c["tem_reserva"], c["gasto"])
        av_ora = M.avaliar(VALOR, c["prazo"], c["perfil"], ora["produtos"], c["tem_reserva"], c["gasto"])
        dist = sum(abs(app["classes"][k] - ora["classes"][k]) for k in M.ORDEM) / 2
        erros = [a["texto"] for a in av_app["alertas"] if a["nivel"] == "erro"]
        d_ret = av_ora["retorno_liquido_aa"] - av_app["retorno_liquido_aa"]
        d_vol = av_app["volatilidade_aa"] - av_ora["volatilidade_aa"]
        equivalente = d_ret <= LIMITE_RETORNO and d_vol <= LIMITE_VOL
        bate = not erros and (dist <= LIMITE_DISTANCIA or equivalente)
        linhas.append({**c, "gasto": c["gasto"] or "", "distancia_pp": round(dist, 1),
                       "ret_app": round(av_app["retorno_liquido_aa"] * 100, 2), "ret_analise": round(av_ora["retorno_liquido_aa"] * 100, 2),
                       "vol_app": round(av_app["volatilidade_aa"] * 100, 2), "vol_analise": round(av_ora["volatilidade_aa"] * 100, 2),
                       "conforme": not erros, "equivalente": equivalente, "bate": bate,
                       **{f"app_{k}": round(app["classes"][k], 1) for k in M.ORDEM},
                       **{f"analise_{k}": round(ora["classes"][k], 1) for k in M.ORDEM},
                       "erros": " | ".join(erros), "analise_convergiu": ora["convergiu"]})
    return linhas


def resumo(linhas, titulo):
    n = len(linhas)
    bate = sum(l["bate"] for l in linhas)
    conf = sum(l["conforme"] for l in linhas)
    perto = sum(l["distancia_pp"] <= LIMITE_DISTANCIA for l in linhas)
    eq = sum(l["equivalente"] for l in linhas)
    dist = sum(l["distancia_pp"] for l in linhas) / n
    gap = sum(l["ret_analise"] - l["ret_app"] for l in linhas) / n
    print(f"\n{titulo}: {n} cenários de R$ 100 mil")
    print(f"  bate: {bate}/{n} ({bate / n:.0%})   conformes: {conf}/{n}   distância até 15 p.p.: {perto}/{n}   equivalentes: {eq}/{n}")
    print(f"  distância média: {dist:.1f} p.p.   retorno da análise acima do app: {gap:+.2f} p.p. ao ano em média")
    for perfil in PERFIS:
        sub = [l for l in linhas if l["perfil"] == perfil]
        print(f"    {perfil:12s} bate {sum(l['bate'] for l in sub)}/{len(sub)}  distância média {sum(l['distancia_pp'] for l in sub) / len(sub):.1f} p.p.")
    for prazo in PRAZOS:
        sub = [l for l in linhas if l["prazo"] == prazo]
        print(f"    prazo {prazo:>4} anos bate {sum(l['bate'] for l in sub)}/{len(sub)}  distância média {sum(l['distancia_pp'] for l in sub) / len(sub):.1f} p.p.")
    return bate / n


def salvar(linhas, nome):
    destino = os.path.join(AQUI, "resultados", nome)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    with open(destino, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]), delimiter=";")
        w.writeheader()
        w.writerows(linhas)
    return destino


if __name__ == "__main__":
    rodadas = [
        ("1_tabela_generica_da_skill.csv", "Rodada 1: tabela genérica da skill x análise (reserva no portfólio)",
         dict(tabela=tabela_referencia_skill())),
        ("2_app_x_analise_portfolio.csv", "Rodada 2: app calibrado x análise (reserva no portfólio)", dict()),
        ("3_app_x_analise_por_objetivo.csv", "Rodada 3: app calibrado x análise (reserva como objetivo separado)",
         dict(reserva_separada=True)),
    ]
    for arquivo, titulo, kw in rodadas:
        ls = comparar(**kw)
        resumo(ls, titulo)
        print(f"  detalhe: {salvar(ls, arquivo)}")
