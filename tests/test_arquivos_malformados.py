"""S14: arquivos corrompidos, cortados ou maliciosos nunca derrubam a leitura.

No servidor, a leitura roda num processo filho (`_filho`) que devolve ("ok", dados) ou
("recusado", mensagem). Aqui o filho roda no próprio processo, com uma coleção de arquivos
estragados e variações aleatórias (semente fixa), e o contrato tem de valer para todos:
nenhuma exceção escapa e a mensagem de recusa é curta, sem detalhe interno.
"""
import io
import random
import time
import zipfile

import pytest
from openpyxl import Workbook
from pypdf import PdfWriter

from importadores.arquivos import ArquivoRecusado, _filho, detectar_tipo


class Fila:
    def __init__(self):
        self.itens = []

    def put(self, item):
        self.itens.append(item)


def ler_no_filho(conteudo: bytes):
    try:
        tipo = detectar_tipo(conteudo)
    except ArquivoRecusado as e:
        return "recusado", str(e)
    fila = Fila()
    inicio = time.monotonic()
    _filho(tipo, conteudo, fila)
    assert time.monotonic() - inicio < 20, "leitura lenta demais"
    assert len(fila.itens) == 1
    return fila.itens[0]


def xlsx_valido() -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.append(["Data do Negócio", "Tipo de Movimentação", "Código de Negociação", "Quantidade", "Preço"])
    for i in range(30):
        ws.append([f"{i % 28 + 1:02d}/03/2026", "Compra", "PETR4", 100 + i, 34.5])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def pdf_valido() -> bytes:
    w = PdfWriter()
    w.add_blank_page(200, 200)
    buf = io.BytesIO()
    w.write(buf)
    return buf.getvalue()


CSV = ("Data;Ativo;Quantidade;Preço\n" + "".join(f"0{i % 9 + 1}/02/2026;ITSA4;{i};10,50\n" for i in range(40))).encode()


def xlsx_trocando(nome: str, dados: bytes) -> bytes:
    entrada = zipfile.ZipFile(io.BytesIO(xlsx_valido()))
    saida = io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        for i in entrada.infolist():
            z.writestr(i, dados if i.filename == nome else entrada.read(i))
    return saida.getvalue()


def folha_com_entidade(doctype: bytes, entidade: bytes) -> bytes:
    """A própria folha (que o leitor sempre abre) declara e usa a entidade numa célula."""
    return (b'<?xml version="1.0"?>' + doctype
            + b'<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
              b'<row r="1"><c r="A1" t="inlineStr"><is><t>' + entidade + b"</t></is></c></row>"
              b"</sheetData></worksheet>")


RISADAS = folha_com_entidade(
    b'<!DOCTYPE lolz [<!ENTITY lol "lol">'
    + b"".join(b'<!ENTITY lol%d "%s">' % (i, (b"&lol%d;" % (i - 1)) * 10 if i > 1 else b"&lol;" * 10)
               for i in range(1, 10)) + b"]>",
    b"&lol9;")
XXE = folha_com_entidade(b'<!DOCTYPE x [<!ENTITY xxe SYSTEM "file:///etc/passwd">]>', b"&xxe;")

CASOS = {
    "xlsx cortado ao meio": lambda: xlsx_valido()[: len(xlsx_valido()) // 2],
    "zip que não é planilha": lambda: _zip({"leia-me.txt": b"oi"}),
    "xlsx sem a planilha": lambda: _zip({"[Content_Types].xml": b"<x/>", "xl/workbook.xml": b"<x/>"}),
    "xlsx com XML quebrado": lambda: xlsx_trocando("xl/worksheets/sheet1.xml", b"<worksheet><sheetData><row>"),
    "xlsx com bilhão de risadas": lambda: xlsx_trocando("xl/worksheets/sheet1.xml", RISADAS),
    "xlsx com entidade externa": lambda: xlsx_trocando("xl/worksheets/sheet1.xml", XXE),
    "pdf cortado": lambda: pdf_valido()[:200],
    "pdf só com cabeçalho": lambda: b"%PDF-1.7\n" + bytes(range(256)) * 20,
    "xls com lixo": lambda: b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + b"\xff" * 4000,
    "csv em UTF-16": lambda: CSV.decode().encode("utf-16"),
    "csv em latin-1": lambda: CSV.decode().encode("latin-1"),
    "csv com uma linha enorme": lambda: b"Data;Ativo\n" + b"x" * 2_000_000 + b"\n",
    "csv com NUL depois do começo": lambda: CSV + b"\x00" * 100,
    "csv só com aspas abertas": lambda: b'Data;"Ativo\n' * 1000,
    "binário qualquer": lambda: bytes(random.Random(7).randrange(1, 256) for _ in range(5000)),
}


def _zip(partes: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for nome, dados in partes.items():
            z.writestr(nome, dados)
    return buf.getvalue()


def _confere(status, valor):
    assert status in ("ok", "recusado")
    if status == "recusado":
        assert isinstance(valor, str) and 0 < len(valor) <= 200
        assert "Traceback" not in valor and "File \"" not in valor
    else:
        assert isinstance(valor, dict)


@pytest.mark.parametrize("nome", sorted(CASOS))
def test_arquivo_estragado_e_recusado_ou_lido_sem_derrubar(nome):
    status, valor = ler_no_filho(CASOS[nome]())
    _confere(status, valor)


@pytest.mark.parametrize("nome", ["xlsx com bilhão de risadas", "xlsx com entidade externa"])
def test_ataques_de_xml_sao_recusados(nome):
    # o openpyxl lê pelo defusedxml, que recusa declaração de entidade
    assert ler_no_filho(CASOS[nome]())[0] == "recusado"


@pytest.mark.parametrize("base", ["xlsx", "pdf", "csv"])
def test_bits_trocados_ao_acaso_nunca_derrubam(base):
    original = {"xlsx": xlsx_valido, "pdf": pdf_valido, "csv": lambda: CSV}[base]()
    sorteio = random.Random(2026)
    for _ in range(40):
        dados = bytearray(original)
        for _ in range(sorteio.randint(1, 30)):
            dados[sorteio.randrange(len(dados))] = sorteio.randrange(256)
        if sorteio.random() < 0.3:
            dados = dados[: sorteio.randrange(1, len(dados))]
        _confere(*ler_no_filho(bytes(dados)))
