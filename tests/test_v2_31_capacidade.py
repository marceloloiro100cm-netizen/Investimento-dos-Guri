import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from carga_local import onda, resumir


def test_percentis_e_taxa():
    r = resumir([(200, n) for n in range(1, 101)], 10)
    assert (r["p95_ms"], r["p99_ms"], r["leituras_ok_s"], r["aprovado"]) == (95, 99, 10, True)


@pytest.mark.parametrize("amostras,duracao", [([(503, 1)], .01), ([(200, 1)], 1),
                                              ([(200, 1501)], .01), ([(200, 1)] * 98 + [(200, 2501)] * 2, 1)])
def test_reprova_por_erro_taxa_ou_cauda(amostras, duracao):
    assert not resumir(amostras, duracao)["aprovado"]


def test_onda_concorrente_real():
    r = onda(12, 3)
    assert (r["requisicoes"], r["clientes"], r["erros"]) == (12, 3, 0)
    assert 0 < r["p95_ms"] <= r["p99_ms"] and r["leituras_ok_s"] > 0


@pytest.mark.parametrize("n,c", [(0, 1), (2, 3), (501, 2), (30, 21)])
def test_limites(n, c):
    with pytest.raises(ValueError):
        onda(n, c)
