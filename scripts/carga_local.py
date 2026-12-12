"""Mede ondas de leitura autenticada da API com o cliente ASGI de testes."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from math import ceil
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tests"))
from conftest import ADMIN, Cliente, Cofre, KmsLocal, RepositorioMemoria, VerificadorFalso
from conftest import carregar, criar_app, token


def resumir(amostras, duracao):
    tempos = sorted(ms for _, ms in amostras)
    n = len(tempos)
    p95 = tempos[ceil(n * .95) - 1]
    p99 = tempos[ceil(n * .99) - 1]
    erros = sum(status != 200 for status, _ in amostras)
    taxa = (n - erros) / duracao
    return dict(requisicoes=n, erros=erros, p95_ms=round(p95, 2), p99_ms=round(p99, 2),
                leituras_ok_s=round(taxa, 2), aprovado=erros == 0 and p95 <= 1500 and p99 <= 2500 and taxa >= 10)


def onda(n, concorrencia):
    if not 1 <= concorrencia <= min(n, 20) or not 1 <= n <= 500:
        raise ValueError("Use 1 a 500 leituras e 1 a 20 clientes, no máximo um cliente por leitura.")
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_LIMITE_REQ_MIN": "1000"})
    app = criar_app(cfg, repo=RepositorioMemoria(), cofre=Cofre(KmsLocal()),
                    verificador=VerificadorFalso(), ler_isolado=False)
    cliente = Cliente(app)
    sessao = token("usuario-carga", ADMIN)

    def medir(_):
        inicio = perf_counter()
        status, *_ = cliente.chamar("GET", "/api/eu", tok=sessao)
        return status, (perf_counter() - inicio) * 1000

    if medir(0)[0] != 200:
        raise RuntimeError("Falha no aquecimento da leitura autenticada.")
    inicio = perf_counter()
    with ThreadPoolExecutor(max_workers=concorrencia) as executor:
        amostras = list(executor.map(medir, range(n)))
    return {"clientes": concorrencia, **resumir(amostras, perf_counter() - inicio)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--leituras", type=int, default=100, help="leituras por onda")
    parser.add_argument("--clientes", nargs="+", type=int, default=[1, 5, 10])
    args = parser.parse_args()
    try:
        ondas = [onda(args.leituras, clientes) for clientes in args.clientes]
    except ValueError as erro:
        parser.error(str(erro))
    print(json.dumps(ondas, indent=2))
    sys.exit(0 if all(o["aprovado"] for o in ondas) else 1)
