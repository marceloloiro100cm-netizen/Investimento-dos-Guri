"""Teste de fumaça da imagem Docker da API (roda no CI, dentro do container final).

Pega o que os testes com pacotes da máquina não pegam: dependência faltando no
requirements.txt, código somente leitura, usuário sem root, leitura isolada de PDF
com o limite de memória real (RLIMIT_AS) e as calculadoras com numpy/scipy.

Uso no CI:
    docker run --rm --network none -e GURI_MODO=teste -v "$PWD/tests/fumaca_imagem.py:/tmp/fumaca.py:ro" \
        --entrypoint python IMAGEM /tmp/fumaca.py
Uso local (sem os pacotes do Google instalados):
    cd api && python ../tests/fumaca_imagem.py --local
"""
import asyncio
import importlib
import json
import os
import sys

LOCAL = "--local" in sys.argv
sys.path.insert(0, os.getcwd())


def pdf_com_texto(paginas: int) -> bytes:
    """PDF mínimo e válido, com 45 linhas de nota de corretagem por página."""
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>"]
    kids = " ".join(f"{3 + 2 * i} 0 R" for i in range(paginas))
    objs.append(f"<< /Type /Pages /Kids [{kids}] /Count {paginas} >>".encode())
    fonte = 3 + 2 * paginas
    for i in range(paginas):
        linhas = " ".join(f"(1-BOVESPA C VISTA PETR4 PN {100 + j} 34,{j:02d} {3400 + j * 7},00 D) Tj 0 -16 Td"
                          for j in range(45))
        fluxo = f"BT /F1 9 Tf 40 800 Td (NOTA DE NEGOCIACAO {i + 1}) Tj 0 -20 Td {linhas} ET"
        objs.append(f"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                    f"/Resources << /Font << /F1 {fonte} 0 R >> >> /Contents {4 + 2 * i} 0 R >>".encode())
        objs.append(f"<< /Length {len(fluxo)} >>\nstream\n{fluxo}\nendstream".encode())
    objs.append(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")
    out, offs = b"%PDF-1.4\n", []
    for n, o in enumerate(objs, 1):
        offs.append(len(out))
        out += f"{n} 0 obj\n".encode() + o + b"\nendobj\n"
    xref = len(out)
    out += f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode()
    out += b"".join(f"{o:010d} 00000 n \n".encode() for o in offs)
    out += f"trailer\n<< /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode()
    return out


async def chamar(app, caminho: str) -> tuple[int, dict]:
    enviados = []

    async def receber():
        return {"type": "http.request", "body": b"", "more_body": False}

    async def enviar(msg):
        enviados.append(msg)

    escopo = {"type": "http", "asgi": {"version": "3.0"}, "http_version": "1.1", "method": "GET",
              "scheme": "http", "path": caminho, "raw_path": caminho.encode(), "query_string": b"",
              "headers": [], "client": ("127.0.0.1", 1), "server": ("teste", 80), "root_path": ""}
    await app(escopo, receber, enviar)
    status = next(m["status"] for m in enviados if m["type"] == "http.response.start")
    corpo = b"".join(m.get("body", b"") for m in enviados if m["type"] == "http.response.body")
    return status, json.loads(corpo or b"{}")


def main():
    modulos = ["main", "assessoria", "calculadoras", "historico", "servicos", "importadores.arquivos",
               "calculos.calc", "calculos.consultor", "numpy", "scipy.optimize", "scipy.stats", "zoneinfo"]
    if not LOCAL:
        modulos += ["firebase_admin", "google.cloud.kms", "pdfplumber", "pypdf", "openpyxl", "xlrd"]
    for m in modulos:
        importlib.import_module(m)
    print("ok: módulos importam")

    from zoneinfo import ZoneInfo
    ZoneInfo("America/Sao_Paulo")
    print("ok: fuso America/Sao_Paulo disponível")

    if not LOCAL:
        try:
            with open("/app/main.py", "a"):
                raise SystemExit("ERRO: o código da imagem deveria ser somente leitura")
        except PermissionError:
            pass
        if os.getuid() == 0:
            raise SystemExit("ERRO: a imagem deveria rodar sem root")
        print("ok: código somente leitura e usuário sem root")

    from config import carregar
    from main import criar_app
    app = criar_app(carregar({"GURI_MODO": "teste"}), verificador=object())
    status, corpo = asyncio.run(chamar(app, "/api/saude"))
    assert status == 200 and corpo.get("ok") is True, (status, corpo)
    print("ok: /api/saude responde")

    from importadores.arquivos import ler_arquivo
    for paginas in (1, 30, 60):
        tipo, lido = ler_arquivo(pdf_com_texto(paginas), 10 * 1024 * 1024, isolado=True)
        assert tipo == "pdf" and len(lido["paginas"]) == paginas and "PETR4" in lido["paginas"][-1]
    print("ok: PDF de 60 páginas lido no processo isolado com o limite de memória")

    import assessoria
    s = assessoria.sugerir(valor=100_000, prazo=5, perfil="moderado")
    assert abs(sum(s["produtos"].values()) - 100) < 0.1, s["produtos"]
    print("ok: Assessoria calcula com numpy/scipy")
    print("FUMAÇA APROVADA")


if __name__ == "__main__":
    main()
