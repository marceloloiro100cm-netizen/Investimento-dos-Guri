"""Cifragem, configuração, leitura segura de arquivos e regras do Firebase."""
import io
import json
import os
import zipfile

import pytest
from pypdf import PdfWriter

from config import ConfiguracaoInvalida, carregar
from cripto import Cofre, ErroCripto, KmsLocal, aad_registro
from importadores.arquivos import ArquivoRecusado, ler_arquivo

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def test_registro_cifrado_nao_abre_em_outro_lugar():
    cofre = Cofre(KmsLocal())
    dek, dek_cifrada = cofre.nova_dek("c1")
    texto = cofre.cifrar(dek, aad_registro("c1", "movimentacoes", "r1"), {"ticker": "PETR4"})
    assert "PETR4" not in texto
    assert cofre.decifrar(dek, aad_registro("c1", "movimentacoes", "r1"), texto) == {"ticker": "PETR4"}
    with pytest.raises(ErroCripto):  # mesmo texto, outra carteira
        cofre.decifrar(dek, aad_registro("c2", "movimentacoes", "r1"), texto)
    with pytest.raises(ErroCripto):  # outra coleção
        cofre.decifrar(dek, aad_registro("c1", "proventos", "r1"), texto)
    adulterado = texto[:-4] + ("AAAA" if not texto.endswith("AAAA") else "BBBB")
    with pytest.raises(ErroCripto):
        cofre.decifrar(dek, aad_registro("c1", "movimentacoes", "r1"), adulterado)


def test_chave_da_carteira_amarrada_ao_id():
    cofre = Cofre(KmsLocal())
    _, dek_cifrada = cofre.nova_dek("c1")
    cofre.esquecer("c1")
    with pytest.raises(ErroCripto):
        cofre.abrir_dek("c2", dek_cifrada)
    assert len(cofre.abrir_dek("c1", dek_cifrada)) == 32


def test_configuracao_falha_fechada():
    with pytest.raises(ConfiguracaoInvalida):
        carregar({"GURI_MODO": "producao"})
    with pytest.raises(ConfiguracaoInvalida):
        carregar({"GURI_MODO": "teste", "K_SERVICE": "guri-api"})
    base = {"GURI_MODO": "producao", "GOOGLE_CLOUD_PROJECT": "p", "GURI_ADMINS": "a@b.com",
            "GURI_CHAVE_KMS": "projects/p/locations/l/keyRings/k/cryptoKeys/c", "GURI_ORIGENS": "https://a.web.app",
            "GURI_APP_ID": "1:123:web:abc"}
    assert carregar(base).producao
    with pytest.raises(ConfiguracaoInvalida):
        carregar({**base, "GURI_APP_CHECK": "0"})
    with pytest.raises(ConfiguracaoInvalida):
        carregar({**base, "GURI_ORIGENS": "http://a.web.app"})


def _xlsx_com(extra: dict) -> bytes:
    import openpyxl
    wb = openpyxl.Workbook()
    wb.active.append(["a", "b"])
    buf = io.BytesIO()
    wb.save(buf)
    entrada = zipfile.ZipFile(io.BytesIO(buf.getvalue()))
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        for i in entrada.infolist():
            z.writestr(i, entrada.read(i))
        for nome, dados in extra.items():
            z.writestr(nome, dados)
    return saida.getvalue()


def test_planilha_com_macro_e_recusada():
    with pytest.raises(ArquivoRecusado, match="macro"):
        ler_arquivo(_xlsx_com({"xl/vbaProject.bin": b"x" * 100}), 10_000_000, isolado=False)


def test_zip_bomb_e_recusada():
    with pytest.raises(ArquivoRecusado, match="compress"):
        ler_arquivo(_xlsx_com({"xl/media/bomba.bin": b"\0" * 20_000_000}), 10_000_000, isolado=False)


def test_pdf_com_senha_e_recusado():
    w = PdfWriter()
    w.add_blank_page(100, 100)
    w.encrypt("segredo")
    buf = io.BytesIO()
    w.write(buf)
    with pytest.raises(ArquivoRecusado, match="senha"):
        ler_arquivo(buf.getvalue(), 10_000_000, isolado=False)


def test_binario_tamanho_e_vazio():
    with pytest.raises(ArquivoRecusado):
        ler_arquivo(b"\x7fELF\x00\x00\x00", 1000, isolado=False)
    with pytest.raises(ArquivoRecusado, match="maior"):
        ler_arquivo(b"a;b\n" * 1000, 100, isolado=False)
    with pytest.raises(ArquivoRecusado):
        ler_arquivo(b"", 100, isolado=False)


def test_leitura_isolada_em_outro_processo():
    tipo, lido = ler_arquivo("data;ticker\n2026-01-01;PETR4\n".encode(), 10_000, isolado=True)
    assert tipo == "csv" and lido["linhas"][1] == ["2026-01-01", "PETR4"]
    with pytest.raises(ArquivoRecusado):
        ler_arquivo(b"%PDF-1.4 lixo", 10_000, isolado=True)


def test_regras_do_firebase_negam_o_navegador():
    fs = open(os.path.join(RAIZ, "firestore.rules")).read()
    st = open(os.path.join(RAIZ, "storage.rules")).read()
    for regras in (fs, st):
        sem_comentarios = "\n".join(l.split("//")[0] for l in regras.splitlines())
        assert "allow read, write: if false;" in sem_comentarios
        assert sem_comentarios.count("allow") == 1


SITE_PRINCIPAL = "investimentodosguri"
SITE_ANTIGO = "investimento-dos-guri-a6cff"


def _sites_hosting():
    hosting = json.load(open(os.path.join(RAIZ, "firebase.json")))["hosting"]
    return {s["site"]: s for s in hosting} if isinstance(hosting, list) else {SITE_PRINCIPAL: hosting}


def test_endereco_antigo_redireciona_para_o_principal():
    antigo = _sites_hosting()[SITE_ANTIGO]
    assert "rewrites" not in antigo
    destinos = {r["source"]: (r["destination"], r["type"]) for r in antigo["redirects"]}
    assert destinos["/"] == ("https://investimentodosguri.web.app/", 301)
    assert destinos["/:path*"] == ("https://investimentodosguri.web.app/:path", 301)


def test_hosting_com_cabecalhos_de_seguranca():
    cfg = _sites_hosting()[SITE_PRINCIPAL]
    cab = {h["key"]: h["value"] for bloco in cfg["headers"] if bloco["source"] == "**" for h in bloco["headers"]}
    csp = cab["Content-Security-Policy"]
    assert "'unsafe-inline'" not in csp.split("script-src")[1].split(";")[0]
    assert "'unsafe-eval'" not in csp
    assert "frame-ancestors 'none'" in csp and "object-src 'none'" in csp
    assert cab["X-Frame-Options"] == "DENY" and "max-age" in cab["Strict-Transport-Security"]
    assert any(r["source"] == "/api/**" and r["run"]["serviceId"] == "guri-api" for r in cfg["rewrites"])


def test_raiz_e_arquivos_do_app_sem_cache():
    """Depois de publicar, a família vê a versão nova na hora: "/" não casa com *.html."""
    cfg = _sites_hosting()[SITE_PRINCIPAL]
    sem_cache = {b["source"] for b in cfg["headers"]
                 if {"key": "Cache-Control", "value": "no-cache"} in b["headers"]}
    assert "/" in sem_cache and "**/*.@(html|js|css)" in sem_cache


def test_front_sem_innerhtml_com_dados():
    """O front monta a tela com textContent; innerHTML só aparece para limpar elementos."""
    import glob
    for arq in glob.glob(os.path.join(RAIZ, "web", "js", "**", "*.js"), recursive=True):
        for n, linha in enumerate(open(arq, encoding="utf-8"), 1):
            if "innerHTML" in linha:
                assert "innerHTML = \"\"" in linha or "innerHTML = ''" in linha, f"{arq}:{n}"
            assert "eval(" not in linha and "new Function" not in linha, f"{arq}:{n}"
