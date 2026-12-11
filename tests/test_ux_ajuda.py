"""UX60 e UX61: os termos linkados nas telas existem no glossário, e as páginas de ajuda são estáticas."""
import os
import re

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WEB = os.path.join(RAIZ, "web")


def _ler(*partes):
    with open(os.path.join(WEB, *partes), encoding="utf-8") as f:
        return f.read()


def test_todo_termo_linkado_existe_no_glossario():
    ids = set(re.findall(r'<dt id="([a-z0-9-]+)"', _ler("glossario.html")))
    usados = {}
    for pasta, _, arquivos in os.walk(os.path.join(WEB, "js")):
        for nome in arquivos:
            if not nome.endswith(".js"):
                continue
            texto = open(os.path.join(pasta, nome), encoding="utf-8").read()
            for alvo in re.findall(r"glossario\.html#([a-z0-9-]+)", texto):
                usados.setdefault(alvo, nome)
            for termos in re.findall(r"ajudaDaTela\(\[.*?\], \[(.*?)\]\)", texto, flags=re.S):
                for alvo in re.findall(r'\["([a-z0-9-]+)", "', termos):
                    usados.setdefault(alvo, nome)
    assert usados, "nenhuma tela linka o glossário"
    faltando = {a: n for a, n in usados.items() if a not in ids}
    assert not faltando, f"termos sem verbete no glossário: {faltando}"


def test_cada_tela_tem_como_usar():
    telas = ["painel", "assessoria", "importar", "lancamentos", "impostos", "proventos", "calculadoras"]
    sem = [t for t in telas if "ajudaDaTela(" not in _ler("js", "telas", f"{t}.js")]
    assert not sem, f"telas sem \"Como usar esta tela\": {sem}"


def test_central_de_ajuda_estatica_e_com_ancoras_unicas():
    html = _ler("ajuda.html")
    assert "<script" not in html.lower()
    ids = re.findall(r'id="([a-z0-9-]+)"', html)
    assert len(ids) >= 12 and len(ids) == len(set(ids))
