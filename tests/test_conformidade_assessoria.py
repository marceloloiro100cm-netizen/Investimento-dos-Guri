"""V2-22: verificação do dossiê CVM e dos limites regulatórios persistentes da Assessoria (dados fictícios)."""
import os

from conftest import ADMIN, token

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOSSIE = os.path.join(RAIZ, "docs", "DOSSIE_CVM_ASSESSORIA.md")
DOC_ASSESSORIA = os.path.join(RAIZ, "docs", "ASSESSORIA.md")
TELA_ASSESSORIA = os.path.join(RAIZ, "web", "js", "telas", "assessoria.js")
DONO = token("u1", ADMIN)


def _ler(caminho: str) -> str:
    with open(caminho, encoding="utf-8") as f:
        return f.read()


def test_dossie_cvm_cobre_normas_riscos_perguntas_e_pendencia_de_parecer():
    texto = _ler(DOSSIE)
    minusculo = texto.lower()
    assert "não é parecer jurídico" in minusculo
    for norma in ("Resolução CVM nº 19/2021", "Resolução CVM nº 20/2021", "Resolução CVM nº 21/2021",
                  "Resolução CVM nº 30/2021", "Lei nº 6.385/1976"):
        assert norma in texto, f"norma ausente no dossiê CVM: {norma}"
    assert "pendente de decisão e contratação por marcelo" in minusculo
    assert "perguntas sugeridas ao advogado" in minusculo
    assert "pendências exclusivas de marcelo" in minusculo


def test_docs_assessoria_vincula_dossie_e_limites():
    texto = _ler(DOC_ASSESSORIA)
    assert "DOSSIE_CVM_ASSESSORIA.md" in texto
    assert "Limites persistentes" in texto
    assert "simulação educativa" in texto.lower()


def test_api_assessoria_retorna_limite_regulatorio_persistente_com_dados_ficticios(ambiente):
    cli, *_ = ambiente
    pedido = {"valor": 120_000, "prazo_anos": 5, "perfil": "moderado", "tem_reserva": True}
    s, r, _, _ = cli.chamar("POST", "/api/assessoria/sugerir", DONO, pedido)
    assert s == 200
    for origem in (r["limite_regulatorio"], r["avaliacao"]["limite_regulatorio"]):
        assert origem["tipo"] == "simulacao_educativa"
        assert origem["parecer_juridico_cvm"] == "pendente"
        assert origem["nao_executa_ordens"] is True
        assert origem["exige_confirmacao_perfil"] is True
        assert "CVM" in origem["texto"]
        assert "não é consultoria" in origem["texto"].lower()
        assert origem["dossie"] == "docs/DOSSIE_CVM_ASSESSORIA.md"

    s2, av, _, _ = cli.chamar("POST", "/api/assessoria/avaliar", DONO,
                              {**pedido, "produtos": r["sugestao"]["produtos"]})
    assert s2 == 200
    assert av["limite_regulatorio"] == r["limite_regulatorio"]


def test_tela_assessoria_mantem_limite_persistente_e_exige_confirmacao_de_perfil():
    js = _ler(TELA_ASSESSORIA)
    assert "limite-regulatorio" in js
    assert "limite-regulatorio-resultado" in js
    assert "perfilConfirmado: false" in js
    assert "chips(PERFIS, null," in js
    assert "avisoRegulatorio.remove()" not in js
    assert "avisoRegulatorioResultado.remove()" not in js
    assert "const liberado = !st.exemplo && st.perfilConfirmado;" in js
