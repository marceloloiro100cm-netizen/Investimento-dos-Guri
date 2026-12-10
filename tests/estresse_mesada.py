"""300 testes de mesada com R$ 400 mil: análise da skill x ferramenta.

    python3 tests/estresse_mesada.py [rotulo] [--sem-modo]

Grade: 3 perfis x 5 prazos (1, 2, 4, 8 e 15 anos) x 5 mesadas (R$ 1.500 a R$ 5.000) x isenção (não, sim)
x modo (consumir todo o rendimento, preservar o poder de compra) = 300 cenários, todos com reserva já separada.

Fase 1 (skill): oraculo_mesada monta a carteira de renda e o calendário da skill diz quanto cai por mês.
Fase 2 (ferramenta): POST /api/assessoria/sugerir com a mesada pedida, como o navegador faz.
Fase 3 (bater), com a régua da skill aplicada às duas carteiras:
  - conforme: a sugestão da ferramenta não tem alerta de erro;
  - renda: a carteira da ferramenta paga pelo menos 90% do que a da skill paga por mês (calendário da skill);
  - veredito: a ferramenta diz "cabe" / "não cabe" igual à skill;
  - colchão: 12 meses de mesada em liquidez diária;
  - risco: no máximo 1,5 p.p. acima do risco da carteira da skill.
"""
from __future__ import annotations

import csv
import itertools
import os
import sys
import time

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import oraculo_mesada as O  # noqa: E402,I001
from conftest import ADMIN, Cliente, VerificadorFalso, token  # noqa: E402
from config import carregar  # noqa: E402
from cripto import Cofre, KmsLocal  # noqa: E402
from main import criar_app  # noqa: E402
from repositorio import RepositorioMemoria  # noqa: E402

VALOR = 400_000
PERFIS = ["conservador", "moderado", "agressivo"]
PRAZOS = [1, 2, 4, 8, 15]
MESADAS = [1_500, 2_500, 3_000, 3_500, 5_000]
ISENCAO = [False, True]
MODOS = ["consumir", "preservar"]
LIQUIDOS = ("tesouro_selic", "cdb_liquidez", "fundo_di")
DESTINO = os.path.join(AQUI, "resultados", "mesada")


def cenarios():
    for perfil, h, renda, isencao, modo in itertools.product(PERFIS, PRAZOS, MESADAS, ISENCAO, MODOS):
        yield {"perfil": perfil, "prazo": h, "renda": renda, "isencao": isencao, "modo": modo}


def fase_skill():
    cache, out = {}, []
    for c in cenarios():
        chave = (c["perfil"], c["prazo"], c["renda"])          # isenção não muda a análise da skill
        if chave not in cache:
            cache[chave] = O.analise(VALOR, c["prazo"], c["perfil"], c["renda"], "consumir")
        a = cache[chave]
        pode = a["fluxo"]["media_mensal"] if c["modo"] == "consumir" else a["fluxo"]["mesada_que_preserva"]
        out.append({**c, "analise": a, "pode": pode, "atende": c["renda"] <= pode + 1})
    return out


def fase_ferramenta(com_modo=True):
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": "https://guri.exemplo.app",
                    "GURI_LIMITE_REQ_MIN": "100000"})
    cli = Cliente(criar_app(cfg, repo=RepositorioMemoria(), cofre=Cofre(KmsLocal()), verificador=VerificadorFalso(),
                            ler_isolado=False))
    tok = token("u1", ADMIN)
    out = []
    for c in cenarios():
        pedido = {"valor": VALOR, "prazo_anos": c["prazo"], "perfil": c["perfil"], "tem_reserva": True,
                  "renda_mensal": c["renda"], "renda_quando": "agora", "isencao": c["isencao"]}
        if com_modo:
            pedido["renda_modo"] = c["modo"]
        st, r, _, _ = cli.chamar("POST", "/api/assessoria/sugerir", tok, pedido)
        if st != 200:
            raise SystemExit(f"API respondeu {st} em {c}: {r}")
        out.append({**c, "sugestao": r["sugestao"], "avaliacao": r["avaliacao"]})
    return out


def bater(skill, ferramenta):
    linhas = []
    for s, f in zip(skill, ferramenta):
        assert {k: s[k] for k in ("perfil", "prazo", "renda", "isencao", "modo")} == \
               {k: f[k] for k in ("perfil", "prazo", "renda", "isencao", "modo")}
        prods = f["sugestao"]["produtos"]
        av = f["avaliacao"]
        fluxo_f = O.caixa_mensal(VALOR, prods)                       # régua da skill sobre a carteira da ferramenta
        fluxo_s = s["analise"]["fluxo"]
        erros = [a["texto"] for a in av["alertas"] if a["nivel"] == "erro"]
        atende_f = (av.get("renda") or {}).get("atende")
        liquido = sum(prods.get(k, 0) for k in LIQUIDOS) / 100 * VALOR
        risco_f, risco_s = O.risco(prods, s["prazo"]), s["analise"]["risco"]
        renda_ok = fluxo_f["media_mensal"] >= 0.9 * fluxo_s["media_mensal"]
        veredito_ok = atende_f == s["atende"]
        colchao_ok = liquido >= min(VALOR, 12 * s["renda"]) - 2
        risco_ok = risco_f <= risco_s + 0.015
        sem_renda = [p for p, w in prods.items() if w > 0 and p not in {x["nome"] for x in O.posicoes(VALOR, prods)}]
        linhas.append({
            "perfil": s["perfil"], "prazo": s["prazo"], "mesada": s["renda"], "isencao": s["isencao"], "modo": s["modo"],
            "bate": not erros and renda_ok and veredito_ok and colchao_ok and risco_ok,
            "conforme": not erros, "renda_ok": renda_ok, "veredito_ok": veredito_ok, "colchao_ok": colchao_ok, "risco_ok": risco_ok,
            "renda_ferramenta": fluxo_f["media_mensal"], "renda_skill": fluxo_s["media_mensal"],
            "preserva_ferramenta": fluxo_f["mesada_que_preserva"], "preserva_skill": fluxo_s["mesada_que_preserva"],
            "menor_mes_ferramenta": fluxo_f["menor_mes"], "menor_mes_skill": fluxo_s["menor_mes"],
            "cabe_ferramenta": atende_f, "cabe_skill": s["atende"], "no_limite_ferramenta": (av.get("renda") or {}).get("no_limite"),
            "risco_ferramenta": round(risco_f * 100, 2), "risco_skill": round(risco_s * 100, 2),
            "liquidez_ferramenta": round(liquido, 2), "sem_renda_ferramenta": " ".join(sorted(sem_renda)),
            **{f"ferramenta_{k}": round(v, 1) for k, v in f["sugestao"]["classes"].items()},
            **{f"skill_{k}": round(float(v), 1) for k, v in s["analise"]["classes"].items()},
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
    cols = ["bate", "conforme", "renda_ok", "veredito_ok", "colchao_ok", "risco_ok"]
    n = len(linhas)
    print(f"\n  {n} cenários: " + "  ".join(f"{c} {sum(l[c] for l in linhas)}" for c in cols))
    for grupo, chave in (("perfil", "perfil"), ("prazo", "prazo"), ("modo", "modo"), ("isenção", "isencao")):
        vals = sorted({l[chave] for l in linhas}, key=str)
        print(f"  por {grupo}: " + "  ".join(f"{v}: {sum(l['bate'] for l in linhas if l[chave] == v)}/{sum(l[chave] == v for l in linhas)}" for v in vals))
    dif = [l for l in linhas if not l["veredito_ok"]]
    if dif:
        print(f"  vereditos diferentes: {len(dif)}, avisados como 'no limite' pela ferramenta: {sum(bool(l['no_limite_ferramenta']) for l in dif)}")
    rf = sum(l["renda_ferramenta"] for l in linhas) / n
    rs = sum(l["renda_skill"] for l in linhas) / n
    print(f"  renda média por mês: ferramenta R$ {rf:,.0f}  skill R$ {rs:,.0f}".replace(",", "."))
    return sum(l["bate"] for l in linhas)


def main(rotulo="final", com_modo=True):
    t0 = time.time()
    print(f"Fase 1, skill ({O.ORIGEM_SKILL if hasattr(O, 'ORIGEM_SKILL') else 'skill'})")
    skill = fase_skill()
    print(f"  {len(skill)} cenários em {time.time() - t0:.0f} s")
    t1 = time.time()
    print("Fase 2, ferramenta pela API")
    ferramenta = fase_ferramenta(com_modo)
    print(f"  {len(ferramenta)} chamadas em {time.time() - t1:.0f} s")
    linhas = bater(skill, ferramenta)
    print(f"Fase 3, bater: {salvar(f'bate_{rotulo}.csv', linhas)}")
    resumo(linhas)
    return linhas


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    main(args[0] if args else "final", com_modo="--sem-modo" not in sys.argv)
