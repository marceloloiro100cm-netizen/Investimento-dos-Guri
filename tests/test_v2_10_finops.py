import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "plano_orcamento.py"


def rodar(valor, moeda="BRL", numero="123456789012"):
    return subprocess.run([sys.executable, str(SCRIPT), "--valor", valor, "--moeda", moeda,
                           "--numero-projeto", numero], capture_output=True, text=True)


@pytest.mark.parametrize("moeda,valor,units,nanos", [("BRL", "50", "50", 0), ("USD", "0.01", "0", 10000000)])
def test_plano(moeda, valor, units, nanos):
    p = json.loads(rodar(valor, moeda).stdout)
    assert p["budgetFilter"] == {"calendarPeriod": "MONTH", "projects": ["projects/123456789012"]}
    assert p["amount"]["specifiedAmount"] == dict(currencyCode=moeda, units=units, nanos=nanos)
    assert p["thresholdRules"] == [dict(thresholdPercent=f, spendBasis="CURRENT_SPEND") for f in (.5, .8, 1)]
    assert "spendCap" not in p


@pytest.mark.parametrize("args", [("0",), ("-10",), ("1.005",), ("nan",), ("20", "EUR"),
                                 ("50", "BRL", "meu-projeto")])
def test_entrada_invalida(args):
    r = rodar(*args)
    assert r.returncode == 2 and not r.stdout
