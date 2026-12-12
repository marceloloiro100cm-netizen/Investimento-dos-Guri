"""V2-25: consistência do Design System (tokens, tema escuro, componentes, WCAG 2.2 AA e zoom 200%)."""
from pathlib import Path
import re
import shutil
import subprocess

import pytest

RAIZ = Path(__file__).resolve().parents[1]


def test_todos_os_tokens_css_documentados_no_design_system():
    css = (RAIZ / "web/css/app.css").read_text(encoding="utf-8")
    doc = (RAIZ / "docs/DESIGN_SYSTEM.md").read_text(encoding="utf-8")
    bloco_root = re.search(r":root\s*\{([^}]+)\}", css)
    assert bloco_root, "bloco :root não encontrado em app.css"
    tokens = sorted(set(re.findall(r"--[a-z0-9-]+", bloco_root.group(1))))
    faltando = [t for t in tokens if f"`{t}`" not in doc]
    assert not faltando, f"Tokens sem documentação em docs/DESIGN_SYSTEM.md: {faltando}"


def test_tema_escuro_e_acessibilidade_no_css():
    css = (RAIZ / "web/css/app.css").read_text(encoding="utf-8")
    assert "@media (prefers-color-scheme: dark)" in css
    assert "prefers-reduced-motion" in css
    assert ":focus-visible" in css
    bloco_dark = css.split("@media (prefers-color-scheme: dark)", 1)[1]
    for tok in ("--fundo", "--cartao", "--tinta", "--suave", "--linha", "--borda-campo", "--foco", "--campo", "--superficie"):
        assert f"{tok}:" in bloco_dark, f"Token {tok} não redefinido no tema escuro"


def test_componentes_reutilizaveis_existem_e_sintaxe_valida():
    comp_dir = RAIZ / "web/js/components"
    esperados = ("index.js", "kpi.js", "estado.js", "modal.js")
    for nome in esperados:
        arq = comp_dir / nome
        assert arq.is_file(), f"Componente ausente: {arq}"
    node = shutil.which("node")
    if node:
        for nome in esperados:
            r = subprocess.run([node, "--check", str(comp_dir / nome)], capture_output=True, text=True, check=False)
            assert r.returncode == 0, f"Erro de sintaxe em {nome}: {r.stderr}"


def test_zoom_200_e_resolucoes_no_navegador():
    """Garante ausência de rolagem lateral em 1920, 1366, 1024, 390 e zoom 200% (640/683px) + foco por teclado."""
    sync_api = pytest.importorskip("playwright.sync_api")
    import os
    import threading
    import time
    import uvicorn
    from starlette.staticfiles import StaticFiles
    from config import carregar
    from conftest import ADMIN, VerificadorFalso
    from cripto import Cofre, KmsLocal
    from main import criar_app
    from repositorio import RepositorioMemoria

    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": "http://127.0.0.1:8097",
                    "GURI_LIMITE_REQ_MIN": "1000"})
    app = criar_app(cfg, repo=RepositorioMemoria(), cofre=Cofre(KmsLocal()),
                    verificador=VerificadorFalso(), ler_isolado=False)
    app.mount("/", StaticFiles(directory=str(RAIZ / "web"), html=True), name="web")
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=8097, log_level="error"))
    th = threading.Thread(target=srv.run, daemon=True)
    th.start()
    time.sleep(0.6)
    try:
        with sync_api.sync_playwright() as p:
            nav = p.chromium.launch()
            pag = nav.new_page()
            for largura, altura in ((1920, 1080), (1366, 768), (1024, 768), (683, 384), (640, 360), (390, 844)):
                pag.set_viewport_size({"width": largura, "height": altura})
                pag.goto("http://127.0.0.1:8097/ajuda.html", wait_until="domcontentloaded")
                w = pag.evaluate("document.documentElement.scrollWidth")
                assert w <= largura + 1, f"Rolagem lateral em ajuda.html @{largura}x{altura}: {w}px"
            # Navegação por teclado alcança elementos interativos.
            pag.keyboard.press("Tab")
            tag = pag.evaluate("document.activeElement && document.activeElement.tagName")
            assert tag in ("A", "BUTTON", "SUMMARY", "INPUT"), f"Foco inesperado no Tab: {tag}"
            nav.close()
    finally:
        srv.should_exit = True
        th.join(timeout=3)
