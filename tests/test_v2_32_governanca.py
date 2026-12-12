"""V2-32: testes de integridade documental de licença, atribuição e governança."""
import os
import re

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RE_PACOTE = re.compile(r"^\s*([A-Za-z0-9_.-]+)")


def _ler(caminho_relativo: str) -> str:
    caminho = os.path.join(RAIZ, caminho_relativo)
    assert os.path.isfile(caminho), f"arquivo obrigatório ausente: {caminho_relativo}"
    with open(caminho, encoding="utf-8") as f:
        conteudo = f.read()
    assert conteudo.strip(), f"arquivo vazio: {caminho_relativo}"
    return conteudo


def _pacotes_diretos_api() -> list[str]:
    linhas = _ler(os.path.join("api", "requirements.txt")).splitlines()
    pacotes = []
    for linha in linhas:
        sem_comentario = linha.split("#", 1)[0].strip()
        if not sem_comentario:
            continue
        m = RE_PACOTE.match(sem_comentario)
        if m:
            pacotes.append(m.group(1).lower())
    return pacotes


def test_documentos_v2_32_existem_e_sem_espacos_reservados():
    arquivos = [
        "CONTRIBUTING.md",
        "NOTICE",
        "SECURITY.md",
        os.path.join("docs", "LICENCA_DECISAO.md"),
    ]
    marcadores_proibidos = [
        "[e-mail a definir",
        "[titular a definir",
        "todo:",
        "fixme:",
    ]
    for rel in arquivos:
        texto = _ler(rel).lower()
        for marcador in marcadores_proibidos:
            assert marcador not in texto, f"marcador inacabado ({marcador}) em {rel}"


def test_license_atual_preservada_e_decisao_exclusiva_de_marcelo():
    licenca = _ler("LICENSE")
    assert "MIT License" in licenca

    decisao = _ler(os.path.join("docs", "LICENCA_DECISAO.md"))
    minusculo = decisao.lower()
    assert "não é parecer jurídico" in minusculo
    assert "não escolhe nem altera a licença" in minusculo
    assert "exclusiva de" in minusculo and "marcelo" in minusculo
    for termo in [
        "https://spdx.org/licenses/MIT.html",
        "https://spdx.org/licenses/Apache-2.0.html",
        "https://spdx.org/licenses/AGPL-3.0-only.html",
        "https://docs.github.com/en/site-policy/github-terms/github-terms-of-service",
        "FONTES_DE_MERCADO.md",
        "DOSSIE_CVM_ASSESSORIA.md",
    ]:
        assert termo in decisao, f"referência esperada ausente em docs/LICENCA_DECISAO.md: {termo}"


def test_notice_cobre_dependencias_diretas_e_marca_incertezas():
    notice = _ler("NOTICE")
    notice_lower = notice.lower()

    faltando = [pkg for pkg in _pacotes_diretos_api() if pkg not in notice_lower]
    assert not faltando, f"dependências diretas de api/requirements.txt ausentes no NOTICE: {faltando}"

    assert "firebase js sdk 11.10.0" in notice_lower
    assert "não é parecer" in notice_lower
    assert "não significa que o projeto possua licença" in notice_lower
    assert "não confirmado" in notice_lower
    assert "docs/FONTES_DE_MERCADO.md" in notice
    assert "docs/LICENCA_DECISAO.md" in notice
    assert "mais retorno" in notice_lower


def test_contributing_alinhado_com_seguranca_e_portao_faixa():
    contrib = _ler("CONTRIBUTING.md")
    minusculo = contrib.lower()
    for esperado in [
        "dados fictícios",
        "security.md",
        "sem deploy",
        "docs/portao_faixa.md",
        "lane-a",
        "lane-b",
        "lane-c",
        "2 ciclos",
        "docs/licenca_decisao.md",
        "docs/dossie_cvm_assessoria.md",
        "docs/inventario_dados_lgpd.md",
        "docs/fontes_de_mercado.md",
        "https://docs.github.com/en/site-policy/github-terms/github-terms-of-service",
    ]:
        assert esperado in minusculo, f"item obrigatório ausente em CONTRIBUTING.md: {esperado}"


def test_security_alinhado_ao_canal_privado_e_documentos_do_repo():
    sec = _ler("SECURITY.md")
    minusculo = sec.lower()
    assert "não abra uma issue pública" in minusculo
    assert "security/advisories/new" in sec
    assert "private-vulnerability-reporting" in sec
    assert "relato privado está desligado" not in minusculo
    assert "docs/SEGURANCA.md" in sec
    assert "docs/INVENTARIO_DADOS_LGPD.md" in sec
    assert "docs/LICENCA_DECISAO.md" in sec
    assert "web/privacidade.html" in sec
