"""V2-26: onboarding/demo local fora da produção (sem gravar no Firestore de produção)."""
from pathlib import Path
import shutil
import subprocess

RAIZ = Path(__file__).resolve().parents[1]


def test_demo_local_intercepta_api_e_nao_permite_exemplo_no_servidor_em_producao():
    api_js = (RAIZ / "web/js/api.js").read_text(encoding="utf-8")
    app_js = (RAIZ / "web/js/app.js").read_text(encoding="utf-8")
    ex_js = (RAIZ / "web/js/telas/exemplo.js").read_text(encoding="utf-8")
    assert "if (emDemoLocal()) return chamarDemo(" in api_js
    assert "permitirExemploNoServidor" in app_js
    assert "permitirNoServidor = false" in ex_js


def test_suite_node_demo_local():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--test", str(RAIZ / "tests/front/demo_local.test.mjs")],
                       capture_output=True, text=True, check=False)
    assert r.returncode == 0, f"Falha nos testes Node de demo local:\n{r.stdout}\n{r.stderr}"
