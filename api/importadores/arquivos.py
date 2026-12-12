"""Leitura segura de arquivos enviados (CSV, XLSX, XLS, PDF).

Defesas:
- Tipo decidido pelo conteúdo (assinatura), não pela extensão.
- Tamanho máximo, número de linhas e de páginas limitados.
- XLSX: barra zip bomb (tamanho expandido e taxa de compressão), arquivos com macro
  (vbaProject.bin) e XML externo (openpyxl usa defusedxml).
- PDF: barra PDF com senha e limita páginas.
- A leitura roda num processo separado com limite de CPU, memória e tempo, para um
  arquivo malicioso não derrubar a API.
- Nada é executado: fórmulas são lidas como valores e nunca avaliadas.
"""
from __future__ import annotations

import csv
import io
import json
import os
import subprocess
import sys
import threading
import zipfile

MAX_LINHAS = 50_000
MAX_COLUNAS = 80
MAX_ABAS = 8  # a posição da B3 tem uma aba por tipo de ativo
MAX_PAGINAS_PDF = 60
MAX_EXPANDIDO_ZIP = 100 * 1024 * 1024
MAX_ENTRADAS_ZIP = 3000
MAX_TAXA_COMPRESSAO = 200
TEMPO_MAX_S = 25
MEMORIA_MAX = 768 * 1024 * 1024
# S13 + V2-07: a instância tem 1 GiB; com até 768 MiB por leitura, só cabe uma de cada vez.
# Quem chega com outra leitura em andamento espera um pouco; acima de MAX_FILA_LEITURA rejeita
# imediatamente (backpressure) sem reter vários uploads de 10 MB em memória.
_LEITURA = threading.BoundedSemaphore(1)
_FILA_TRAVA = threading.Lock()
_EM_ESPERA = 0
MAX_FILA_LEITURA = 2
ESPERA_FILA_S = 20
_WORKER_SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "worker.py")


class ArquivoRecusado(Exception):
    pass


def detectar_tipo(conteudo: bytes) -> str:
    if conteudo.startswith(b"%PDF-"):
        return "pdf"
    if conteudo.startswith(b"PK\x03\x04"):
        return "xlsx"
    if conteudo.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return "xls"
    amostra = conteudo[:4096]
    if b"\x00" in amostra:
        raise ArquivoRecusado("tipo de arquivo não suportado")
    return "csv"


def _checar_xlsx(conteudo: bytes) -> None:
    try:
        z = zipfile.ZipFile(io.BytesIO(conteudo))
    except zipfile.BadZipFile as e:
        raise ArquivoRecusado("planilha corrompida") from e
    infos = z.infolist()
    if len(infos) > MAX_ENTRADAS_ZIP:
        raise ArquivoRecusado("planilha com partes demais")
    nomes = {i.filename for i in infos}
    if "[Content_Types].xml" not in nomes or "xl/workbook.xml" not in nomes:
        raise ArquivoRecusado("o arquivo não é uma planilha XLSX")
    if any(n.lower().endswith("vbaproject.bin") for n in nomes):
        raise ArquivoRecusado("planilhas com macro não são aceitas; salve como XLSX comum")
    total = 0
    for i in infos:
        total += i.file_size
        if i.compress_size and i.file_size / i.compress_size > MAX_TAXA_COMPRESSAO:
            raise ArquivoRecusado("planilha com compressão suspeita")
    if total > MAX_EXPANDIDO_ZIP:
        raise ArquivoRecusado("planilha grande demais depois de descompactada")


def _texto(valor) -> str:
    if valor is None:
        return ""
    if hasattr(valor, "isoformat"):
        return valor.isoformat()[:10]
    if isinstance(valor, float) and valor.is_integer():
        return str(int(valor))
    return str(valor).strip()


def _limitar(linhas: list[list[str]]) -> list[list[str]]:
    if len(linhas) > MAX_LINHAS:
        raise ArquivoRecusado(f"arquivo com mais de {MAX_LINHAS} linhas")
    return [l[:MAX_COLUNAS] for l in linhas]


def _ler_csv(conteudo: bytes) -> list[list[str]]:
    for cod in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            texto = conteudo.decode(cod)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialeto = csv.Sniffer().sniff(texto[:8192], delimiters=";,\t|")
    except csv.Error:
        class _Dialeto(csv.excel):
            delimiter = ";" if texto.count(";") > texto.count(",") else ","
        dialeto = _Dialeto
    linhas = []
    for i, l in enumerate(csv.reader(io.StringIO(texto), dialeto)):
        if i >= MAX_LINHAS + 1:
            break
        linhas.append([c.strip() for c in l])
    return _limitar(linhas)


def _ler_xlsx(conteudo: bytes) -> list[list[str]]:
    import openpyxl
    from openpyxl import xml as oxml

    if not getattr(oxml, "DEFUSEDXML", False):  # nunca ler XML sem proteção
        raise ArquivoRecusado("leitor de planilhas sem proteção de XML; instale defusedxml")
    wb = openpyxl.load_workbook(io.BytesIO(conteudo), read_only=True, data_only=True, keep_links=False)
    linhas: list[list[str]] = []
    abas: list[dict] = []
    try:
        for ws in wb.worksheets[:MAX_ABAS]:
            # A B3 grava a "dimensão" da aba como A1: sem esquecer esse valor, o modo de leitura
            # rápida devolve só a primeira célula de cada aba.
            ws.reset_dimensions()
            da_aba: list[list[str]] = []
            for row in ws.iter_rows(values_only=True):
                if len(linhas) + len(da_aba) > MAX_LINHAS:
                    break
                da_aba.append([_texto(v) for v in row[:MAX_COLUNAS]])
            abas.append({"nome": str(ws.title)[:60], "linhas": da_aba})
            linhas.extend(da_aba)
            linhas.append([])  # separa abas
    finally:
        wb.close()
    return _limitar(linhas), abas


def _ler_xls(conteudo: bytes) -> list[list[str]]:
    import xlrd

    try:
        wb = xlrd.open_workbook(file_contents=conteudo, on_demand=True)
    except Exception as e:
        raise ArquivoRecusado("planilha XLS ilegível ou protegida por senha") from e
    linhas = []
    for idx in range(min(wb.nsheets, 5)):
        ws = wb.sheet_by_index(idx)
        for r in range(min(ws.nrows, MAX_LINHAS + 1)):
            linha = []
            for c in range(min(ws.ncols, MAX_COLUNAS)):
                cel = ws.cell(r, c)
                if cel.ctype == xlrd.XL_CELL_DATE:
                    linha.append(xlrd.xldate.xldate_as_datetime(cel.value, wb.datemode).date().isoformat())
                else:
                    linha.append(_texto(cel.value))
            linhas.append(linha)
        linhas.append([])
    return _limitar(linhas)


def _ler_pdf(conteudo: bytes) -> dict:
    import pdfplumber
    from pypdf import PdfReader

    leitor = PdfReader(io.BytesIO(conteudo))
    if leitor.is_encrypted:
        raise ArquivoRecusado("PDF protegido por senha; salve uma cópia sem senha")
    if len(leitor.pages) > MAX_PAGINAS_PDF:
        raise ArquivoRecusado(f"PDF com mais de {MAX_PAGINAS_PDF} páginas")
    paginas, tabelas = [], []
    with pdfplumber.open(io.BytesIO(conteudo)) as pdf:
        for p in pdf.pages:
            paginas.append(p.extract_text() or "")
            for t in p.extract_tables() or []:
                tabelas.extend([[_texto(c) for c in linha] for linha in t])
                tabelas.append([])
    return {"paginas": paginas, "tabelas": _limitar(tabelas)}


def _ler(tipo: str, conteudo: bytes):
    if tipo == "csv":
        return {"linhas": _ler_csv(conteudo)}
    if tipo == "xlsx":
        _checar_xlsx(conteudo)
        linhas, abas = _ler_xlsx(conteudo)
        return {"linhas": linhas, "abas": abas}
    if tipo == "xls":
        return {"linhas": _ler_xls(conteudo)}
    if tipo == "pdf":
        return _ler_pdf(conteudo)
    raise ArquivoRecusado("tipo de arquivo não suportado")


def _ler_sem_excecao(tipo, conteudo) -> tuple[str, object]:
    """("ok", dados) ou ("recusado", mensagem curta): nenhuma exceção escapa."""
    try:
        return "ok", _ler(tipo, conteudo)
    except ArquivoRecusado as e:
        return "recusado", str(e)
    except MemoryError:
        return "recusado", "arquivo exige memória demais"
    except Exception:
        return "recusado", "não foi possível ler o arquivo"


def ler_arquivo(conteudo: bytes, max_bytes: int, isolado: bool = True) -> tuple[str, dict]:
    global _EM_ESPERA
    if not conteudo:
        raise ArquivoRecusado("arquivo vazio")
    if len(conteudo) > max_bytes:
        raise ArquivoRecusado(f"arquivo maior que {max_bytes // (1024 * 1024)} MB")
    tipo = detectar_tipo(conteudo)
    if not isolado:
        return tipo, _ler(tipo, conteudo)
    with _FILA_TRAVA:
        if _EM_ESPERA >= MAX_FILA_LEITURA:
            raise ArquivoRecusado("fila de leitura de arquivos cheia; tente de novo em alguns segundos")
        _EM_ESPERA += 1
    try:
        if not _LEITURA.acquire(timeout=ESPERA_FILA_S):
            raise ArquivoRecusado("outro arquivo está sendo lido agora; tente de novo em alguns segundos")
        try:
            return tipo, _ler_isolado(tipo, conteudo)
        finally:
            _LEITURA.release()
    finally:
        with _FILA_TRAVA:
            _EM_ESPERA -= 1


def _ler_isolado(tipo: str, conteudo: bytes) -> dict:
    # V2-07: subprocesso Python em modo isolado (-I), com ambiente limpo (sem credenciais, KMS ou
    # projeto GCP), bloqueio de imports KMS/Firestore e bloqueio de rede/escrita por audit hook.
    from importadores.worker import ambiente_worker_limpo

    try:
        proc = subprocess.run(
            [sys.executable, "-I", _WORKER_SCRIPT, tipo],
            input=conteudo,
            capture_output=True,
            timeout=TEMPO_MAX_S + 5,
            env=ambiente_worker_limpo(),
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise ArquivoRecusado("leitura demorou demais; o arquivo pode estar corrompido")
    except Exception:
        raise ArquivoRecusado("não foi possível ler o arquivo")
    if not proc.stdout:
        raise ArquivoRecusado("não foi possível ler o arquivo")
    try:
        resposta = json.loads(proc.stdout.decode("utf-8"))
        status, valor = resposta["status"], resposta["valor"]
    except Exception:
        raise ArquivoRecusado("não foi possível ler o arquivo")
    if status != "ok":
        raise ArquivoRecusado(str(valor))
    return valor
