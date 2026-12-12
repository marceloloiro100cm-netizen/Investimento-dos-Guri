"""V2-29: verificação do cliente de rede (timeout, offline e descarte de respostas obsoletas)."""
from pathlib import Path
import shutil
import subprocess

RAIZ = Path(__file__).resolve().parents[1]


def test_rede_ligada_em_api_e_app():
    api_js = (RAIZ / "web/js/api.js").read_text(encoding="utf-8")
    app_js = (RAIZ / "web/js/app.js").read_text(encoding="utf-8")
    assert 'from "./rede.js"' in api_js and "requisitar(" in api_js
    assert 'from "./rede.js"' in app_js and "controleDeResposta(" in app_js
    assert '"offline"' in app_js and '"online"' in app_js


def test_suite_node_rede():
    node = shutil.which("node")
    if not node:
        return
    r = subprocess.run([node, "--test", str(RAIZ / "tests/front/rede.test.mjs")],
                       capture_output=True, text=True, check=False)
    assert r.returncode == 0, f"Falha nos testes Node de rede:\n{r.stdout}\n{r.stderr}"
