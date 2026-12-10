"""Estresse da assessoria por valor: 7 valores x 105 cenários = 735 casos.

    python3 tests/estresse_assessoria.py [rotulo]

Fase 1 (skill): a análise independente roda com as regras e contas da própria skill
    (CONSULTOR_SKILL_DIR), incluindo o que depende do valor: reserva maior que o dinheiro,
    mínimos práticos por produto e FGC por conglomerado com rendimentos.
Fase 2 (ferramenta): cada cenário passa pela API de verdade (POST /api/assessoria/sugerir,
    com login, App Check e limite de requisições), como o navegador faria.
Fase 3 (bater): a sugestão da ferramenta é conferida com a régua da skill:
    - alocação: mesma régua das rodadas de R$ 100 mil (nenhum erro; até 15 p.p. ou equivalente);
    - reserva: o mesmo valor em reais e, se o dinheiro não alcança, aviso do que falta;
    - mínimos: nenhuma fatia abaixo do mínimo prático do produto;
    - FGC: a ferramenta diz em quantos bancos dividir, e o número basta para o saldo com
      rendimentos caber em R$ 250 mil por conglomerado; acima de R$ 1 milhão garantido, avisa.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from conftest import ADMIN, Cliente, VerificadorFalso, token  # noqa: E402,I001
from oraculo_assessoria import ORIGEM_SKILL, analise, checar_execucao  # noqa: E402

import assessoria as M  # noqa: E402
from comparar_assessoria import LIMITE_DISTANCIA, LIMITE_RETORNO, LIMITE_VOL, cenarios  # noqa: E402
from config import carregar  # noqa: E402
from cripto import Cofre, KmsLocal  # noqa: E402
from main import criar_app  # noqa: E402
from repositorio import RepositorioMemoria  # noqa: E402

VALORES = [10_000, 20_000, 50_000, 250_000, 300_000, 500_000, 700_000]
DESTINO = os.path.join(AQUI, "resultados", "estresse")


def casos():
    for valor in VALORES:
        for c in cenarios():
            yield {"valor": valor, **c}


def fase_skill():
    out = []
    for c in casos():
        a = analise(c["valor"], c["prazo"], c["perfil"], c["tem_reserva"], c["gasto"], reserva_separada=True)
        ex = checar_execucao(c["valor"], c["prazo"], a["produtos"])
        out.append({**c, "classes": a["classes"], "produtos": a["produtos"], "reserva_rs": a["reserva_rs"],
                    "fora_por_minimo": a["fora_por_minimo"], "bancos_fgc": ex["fgc"]["instituicoes"],
                    "teto_global": ex["fgc"]["acima_teto_global"], "inviaveis": list(ex["inviaveis"])})
    return out


def fase_ferramenta():
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": "https://guri.exemplo.app",
                    "GURI_LIMITE_REQ_MIN": "100000"})
    cli = Cliente(criar_app(cfg, repo=RepositorioMemoria(), cofre=Cofre(KmsLocal()), verificador=VerificadorFalso(),
                            ler_isolado=False))
    tok = token("u1", ADMIN)
    out = []
    for c in casos():
        st, r, _, _ = cli.chamar("POST", "/api/assessoria/sugerir", tok, {
            "valor": c["valor"], "prazo_anos": c["prazo"], "perfil": c["perfil"], "tem_reserva": c["tem_reserva"],
            "gasto_mensal": c["gasto"]})
        if st != 200:
            raise SystemExit(f"API respondeu {st} em {c}: {r}")
        out.append({**c, "sugestao": r["sugestao"], "avaliacao": r["avaliacao"]})
    return out


def _bancos_da_ferramenta(av):
    fgc = av.get("fgc")
    return fgc["bancos"] if fgc else None


def bater(skill, ferramenta):
    linhas = []
    for s, f in zip(skill, ferramenta):
        assert (s["valor"], s["perfil"], s["prazo"], s["tem_reserva"], s["gasto"]) == \
               (f["valor"], f["perfil"], f["prazo"], f["tem_reserva"], f["gasto"])
        valor, prazo = s["valor"], s["prazo"]
        sug, av = f["sugestao"], f["avaliacao"]
        alertas = av["alertas"] + [{"nivel": "aviso", "texto": t} for t in sug.get("avisos", [])]
        texto = " ".join(a["texto"] for a in alertas)
        erros = [a["texto"] for a in av["alertas"] if a["nivel"] == "erro"]
        # alocação, com a mesma régua das rodadas anteriores
        av_skill = M.avaliar(valor, prazo, s["perfil"], s["produtos"], s["tem_reserva"], s["gasto"])
        dist = sum(abs(sug["classes"][k] - s["classes"][k]) for k in M.ORDEM) / 2
        d_ret = av_skill["retorno_liquido_aa"] - av["retorno_liquido_aa"]
        d_vol = av["volatilidade_aa"] - av_skill["volatilidade_aa"]
        alocacao_ok = not erros and (dist <= LIMITE_DISTANCIA or (d_ret <= LIMITE_RETORNO and d_vol <= LIMITE_VOL))
        # reserva
        precisa = None
        if not s["tem_reserva"] and s["gasto"]:
            precisa = M.C.reserva_emergencia(s["gasto"], "clt")["meses_sugeridos"] * s["gasto"]
        reserva_app = sug.get("reserva", 0.0)
        falta_avisada = precisa is None or precisa <= valor or "falta" in texto.lower()
        reserva_ok = abs(reserva_app - s["reserva_rs"]) <= 1 and falta_avisada
        # mínimos e FGC, conferidos pela régua da skill sobre a sugestão da ferramenta
        ex = checar_execucao(valor, prazo, sug["produtos"])
        minimos_ok = not ex["inviaveis"]
        precisa_bancos = ex["fgc"]["instituicoes"]
        bancos_app = _bancos_da_ferramenta(av)
        if bancos_app is None:   # ferramenta sem contagem de bancos: vale só o aviso genérico
            fgc_ok = precisa_bancos <= 1 or "FGC" in texto
        else:
            fgc_ok = bancos_app >= precisa_bancos
        teto_ok = not ex["fgc"]["acima_teto_global"] or "1 milhão" in texto
        bate = alocacao_ok and reserva_ok and minimos_ok and fgc_ok and teto_ok
        linhas.append({
            "valor": valor, "perfil": s["perfil"], "prazo": prazo, "tem_reserva": s["tem_reserva"], "gasto": s["gasto"] or "",
            "bate": bate, "alocacao_ok": alocacao_ok, "reserva_ok": reserva_ok, "minimos_ok": minimos_ok,
            "fgc_ok": fgc_ok, "teto_fgc_ok": teto_ok, "distancia_pp": round(dist, 1),
            "ret_ferramenta": round(av["retorno_liquido_aa"] * 100, 2), "ret_skill": round(av_skill["retorno_liquido_aa"] * 100, 2),
            "vol_ferramenta": round(av["volatilidade_aa"] * 100, 2), "vol_skill": round(av_skill["volatilidade_aa"] * 100, 2),
            "reserva_ferramenta": round(reserva_app, 2), "reserva_skill": round(s["reserva_rs"], 2),
            "bancos_fgc_ferramenta": "" if bancos_app is None else bancos_app, "bancos_fgc_necessarios": precisa_bancos,
            "saldo_fgc_vencimento": ex["fgc"]["saldo_garantido"],
            "fatias_abaixo_do_minimo": " | ".join(f"{M.PRODUTOS[p]['nome']} R$ {v['valor']:.0f} (mín. {v['minimo']:.0f})"
                                                  for p, v in ex["inviaveis"].items()),
            "skill_fora_por_minimo": " ".join(s["fora_por_minimo"]),
            **{f"ferramenta_{k}": round(sug["classes"][k], 1) for k in M.ORDEM},
            **{f"skill_{k}": round(float(s["classes"][k]), 1) for k in M.ORDEM},
            "erros": " | ".join(erros),
        })
    return linhas


def salvar(nome, linhas):
    os.makedirs(DESTINO, exist_ok=True)
    caminho = os.path.join(DESTINO, nome)
    with open(caminho, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0]), delimiter=";")
        w.writeheader()
        w.writerows(linhas)
    return caminho


def resumo(linhas):
    cols = ["bate", "alocacao_ok", "reserva_ok", "minimos_ok", "fgc_ok", "teto_fgc_ok"]
    print(f"\n{'valor':>9} | {'bate':>9} | {'alocação':>8} | {'reserva':>7} | {'mínimos':>7} | {'FGC':>7} | {'teto FGC':>8} | dist. média")
    for valor in VALORES + ["total"]:
        sub = linhas if valor == "total" else [l for l in linhas if l["valor"] == valor]
        n = len(sub)
        cont = {c: sum(l[c] for l in sub) for c in cols}
        rot = "total" if valor == "total" else f"{valor / 1000:,.0f} mil".replace(",", ".")
        print(f"{rot:>9} | {cont['bate']:>4}/{n:<4} | {cont['alocacao_ok']:>8} | {cont['reserva_ok']:>7} | {cont['minimos_ok']:>7} | "
              f"{cont['fgc_ok']:>7} | {cont['teto_fgc_ok']:>8} | {sum(l['distancia_pp'] for l in sub) / n:5.1f} p.p.")
    return sum(l["bate"] for l in linhas) / len(linhas)


def main(rotulo="final"):
    t0 = time.time()
    print(f"Fase 1, skill: {ORIGEM_SKILL}")
    skill = fase_skill()
    salvar("1_skill.csv", [{**{k: v for k, v in s.items() if k not in ("classes", "produtos")},
                            "gasto": s["gasto"] or "",
                            **{f"skill_{k}": round(float(s["classes"][k]), 1) for k in M.ORDEM},
                            "produtos_reais": json.dumps({p: round(s["valor"] * w / 100, 2) for p, w in s["produtos"].items()})}
                           for s in skill])
    fora = sum(bool(s["fora_por_minimo"]) for s in skill)
    print(f"  {len(skill)} cenários; reserva maior que o valor em {sum(s['reserva_rs'] >= s['valor'] for s in skill)}; "
          f"classe tirada por mínimo em {fora}; precisam de 2 ou mais bancos no FGC: {sum(s['bancos_fgc'] >= 2 for s in skill)}; "
          f"acima do teto global: {sum(s['teto_global'] for s in skill)}  ({time.time() - t0:.0f} s)")
    t1 = time.time()
    print("Fase 2, ferramenta: POST /api/assessoria/sugerir")
    ferramenta = fase_ferramenta()
    salvar(f"2_ferramenta_{rotulo}.csv", [{"valor": f["valor"], "perfil": f["perfil"], "prazo": f["prazo"],
                                           "tem_reserva": f["tem_reserva"], "gasto": f["gasto"] or "",
                                           "reserva": f["sugestao"].get("reserva"),
                                           "produtos": json.dumps(f["sugestao"]["produtos"]),
                                           "alertas": " | ".join(a["texto"] for a in f["avaliacao"]["alertas"]),
                                           "avisos": " | ".join(f["sugestao"].get("avisos", []))} for f in ferramenta])
    print(f"  {len(ferramenta)} chamadas à API  ({time.time() - t1:.0f} s)")
    print("Fase 3, bater ferramenta x skill")
    linhas = bater(skill, ferramenta)
    print(f"  detalhe: {salvar(f'3_bate_{rotulo}.csv', linhas)}")
    taxa = resumo(linhas)
    falhas = [l for l in linhas if not l["bate"]]
    for l in falhas[:12]:
        motivo = [k for k in ("alocacao_ok", "reserva_ok", "minimos_ok", "fgc_ok", "teto_fgc_ok") if not l[k]]
        print(f"  falha: {l['valor']} {l['perfil']} {l['prazo']}a reserva={l['tem_reserva']} gasto={l['gasto']}: {motivo} "
              f"{l['fatias_abaixo_do_minimo']} bancos {l['bancos_fgc_ferramenta']}/{l['bancos_fgc_necessarios']}")
    return linhas, taxa


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "final")
