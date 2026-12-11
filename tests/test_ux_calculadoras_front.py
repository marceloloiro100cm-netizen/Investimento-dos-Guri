"""UX38, UX40 e UX63: os mapas da tela de calculadoras (objetivos, resultado em destaque e exemplos)
batem com o catálogo do servidor. Uma calculadora nova ou renomeada no servidor quebra este teste,
em vez de sumir da tela ou destacar um número que não existe."""
import json
import os
import re
from datetime import date

import calculadoras as C

JS = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "web", "js", "telas", "calculadoras.js"),
          encoding="utf-8").read()


def bloco(nome: str) -> str:
    inicio = JS.index(f"export const {nome} = ")
    return JS[inicio:JS.index("\n};\n", inicio) if nome != "OBJETIVOS" else JS.index("\n];\n", inicio)]


def objeto_js(texto: str) -> dict:
    hoje = date.today()
    texto = texto.replace("hojeIso()", f'"{hoje.isoformat()}"')
    texto = re.sub(r"daqui\((\d+)\)", lambda m: f'"{hoje.year + int(m.group(1))}-{hoje:%m}-{min(hoje.day, 28):02d}"', texto)
    return json.loads("{" + re.sub(r"(\w+):", r'"\1":', texto) + "}")


def test_objetivos_cobrem_todas_as_calculadoras_do_servidor():
    nomes = re.findall(r"(\w+): \"[^\"]+\?\"", bloco("OBJETIVOS"))
    assert sorted(nomes) == sorted(C.REGISTRO), "cada calculadora do servidor tem uma pergunta na tela"


def test_cada_exemplo_calcula_e_traz_o_resultado_em_destaque():
    principal = dict(re.findall(r"(\w+): \"([^\"]+)\"", bloco("PRINCIPAL")))
    exemplos = dict(re.findall(r"(\w+): \(\) => \(\{(.*?)\}\)", bloco("EXEMPLOS")))
    comparar = {n: re.findall(r'"([^"]+)"', lista) for n, lista in re.findall(r"(\w+): \[([^\]]+)\]", bloco("COMPARAR"))}
    assert set(comparar) <= set(C.REGISTRO)
    assert sorted(principal) == sorted(C.REGISTRO)
    assert sorted(exemplos) == sorted(C.REGISTRO)
    for nome, texto in exemplos.items():
        r = C.calcular(nome, objeto_js(texto))
        assert principal[nome] in r, f"{nome}: o destaque '{principal[nome]}' não está no resultado {list(r)}"
        for chave in comparar.get(nome, []):
            assert isinstance(r.get(chave), (int, float)), f"{nome}: a barra '{chave}' não é um número do resultado {list(r)}"
