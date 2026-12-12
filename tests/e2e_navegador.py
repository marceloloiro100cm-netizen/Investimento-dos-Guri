"""Teste de ponta a ponta no navegador (Chromium headless) das correções da auditoria de dez/2026.

Sobe a API real em modo de teste (repositório em memória, KMS local, verificador falso) servindo
também o site, e troca os módulos do Firebase por versões falsas que só emitem tokens de teste.
Nada sai da máquina. Rodar da raiz do repositório:

    python tests/e2e_navegador.py            # imprime cada verificação e salva capturas em /tmp/guri-e2e
"""
import io
import json
import os
import sys
import threading
import time

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(RAIZ, "api"))
sys.path.insert(0, os.path.join(RAIZ, "tests"))

import openpyxl  # noqa: E402
import uvicorn  # noqa: E402
from playwright.sync_api import expect, sync_playwright  # noqa: E402
from starlette.staticfiles import StaticFiles  # noqa: E402

from conftest import ADMIN, Cliente, VerificadorFalso, token  # noqa: E402
from config import carregar  # noqa: E402
from cripto import Cofre, KmsLocal  # noqa: E402
from main import criar_app  # noqa: E402
from repositorio import RepositorioMemoria  # noqa: E402

PORTA = 8095
BASE = f"http://127.0.0.1:{PORTA}"
CAPTURAS = "/tmp/guri-e2e"

FIREBASE = {
    "firebase-app.js": "export function initializeApp(cfg) { return { cfg }; }",
    "firebase-app-check.js": """
export class ReCaptchaEnterpriseProvider { constructor() {} }
export function initializeAppCheck() { return {}; }
export function getToken() { return Promise.resolve({ token: "app-ok" }); }""",
    "firebase-auth.js": """
const g = window.__guriAuth;
const usuario = { uid: "u1", email: "%s", displayName: "Marcelo",
  getIdToken: async () => `u1|%s|${g.authTime}|google.com|1` };
const auth = { currentUser: usuario, languageCode: "pt" };
export const browserSessionPersistence = "session";
export class GoogleAuthProvider { setCustomParameters() {} }
export function getAuth() { return auth; }
export function setPersistence() { return Promise.resolve(); }
export function onAuthStateChanged(a, fn) { setTimeout(() => fn(auth.currentUser), 0); return () => {}; }
export function signInWithPopup() { return Promise.resolve({ user: usuario }); }
export function signOut() { auth.currentUser = null; return Promise.resolve(); }
export function reauthenticateWithPopup() {
  // registra se o "popup" abriu dentro do toque do usuário (o que Safari e celular exigem)
  g.reauth.push(navigator.userActivation ? navigator.userActivation.isActive : null);
  g.authTime = Math.floor(Date.now() / 1000);
  return Promise.resolve({ user: usuario });
}""" % (ADMIN, ADMIN),
}


def planilha(linhas):
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Data do Negócio", "Tipo de Movimentação", "Mercado", "Prazo/Vencimento", "Instituição",
               "Código de Negociação", "Quantidade", "Preço", "Valor"])
    for data, tipo, ticker, qtd, preco in linhas:
        ws.append([data, tipo, "Mercado à Vista", "-", "CORRETORA X", ticker, qtd, preco, qtd * preco])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def planilha_abas(abas):
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nome, linhas in abas.items():
        ws = wb.create_sheet(nome)
        for l in linhas:
            ws.append(l)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def relatorios_b3_ficticios():
    """Os relatórios da B3 com dados inventados: Negociação, Movimentação, Proventos recebidos e Posição."""
    xlsx = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    mov = ["Entrada/Saída", "Data", "Movimentação", "Produto", "Instituição", "Quantidade", "Preço unitário", "Valor da Operação"]
    rec = ["Produto", "Pagamento", "Tipo de Evento", "Instituição", "Quantidade", "Preço unitário", "Valor líquido"]
    pos = ["Produto", "Instituição", "Conta", "Código de Negociação", "Quantidade", "Quantidade Disponível", "Preço de Fechamento", "Valor Atualizado"]
    abas = {
        "negociacao.xlsx": {"Negociação": [["Data do Negócio", "Tipo de Movimentação", "Mercado", "Prazo/Vencimento", "Instituição",
                                            "Código de Negociação", "Quantidade", "Preço", "Valor"],
                                           ["05/11/2026", "Compra", "Mercado à Vista", "-", "CORRETORA X", "KNRI11", 5, 100.0, 500.0],
                                           ["05/11/2026", "Compra", "Mercado Fracionário", "-", "CORRETORA X", "ITSA4F", 100, 10.0, 1000.0]]},
        "movimentacao.xlsx": {"Movimentação": [mov,
                                               ["Credito", "10/11/2026", "Rendimento", "KNRI11 - FUNDO FICTICIO", "CORRETORA X", 5, 1.0, 5.0],
                                               ["Credito", "15/11/2026", "Juros Sobre Capital Próprio", "ITSA4 - EMPRESA FICTICIA", "CORRETORA X", 100, 0.1, 8.25]]},
        "proventos-recebidos.xlsx": {"Proventos Recebidos": [rec,
                                                             ["KNRI11 - FUNDO FICTICIO", "10/11/2026", "Rendimento", "CORRETORA X", "5", 1.0, 5.0],
                                                             ["ITSA4 - EMPRESA FICTICIA", "15/11/2026", "Juros Sobre Capital Próprio", "CORRETORA X", "100", 0.1, 8.25],
                                                             ["", "", "", "", "", "", 13.25]]},
        "posicao.xlsx": {"Acoes": [pos, ["ITSA4 - EMPRESA FICTICIA", "CORRETORA X", "0", "ITSA4", 100, 100, 10.0, 1000.0],
                                   ["BBDC4 - BANCO FICTICIO", "CORRETORA X", "0", "BBDC4", 30, 30, 15.0, 450.0]],
                         "Fundo de Investimento": [pos, ["KNRI11 - FUNDO FICTICIO", "CORRETORA X", "0", "KNRI11", 5, 5, 100.0, 500.0]],
                         "Renda Fixa": [["Produto", "Instituição", "Emissor", "Código", "Indexador", "Data de Emissão", "Vencimento",
                                         "Quantidade", "Valor Atualizado CURVA"],
                                        ["LCI - BANCO FICTICIO", "CORRETORA X", "BANCO FICTICIO", "LCI0000AAAA", "DI", "02/01/2025",
                                         "02/01/2028", 1, 1100.0]]},
    }
    return [{"name": n, "mimeType": xlsx, "buffer": planilha_abas(a)} for n, a in abas.items()]


class CotacoesFalsas:
    """Cotações fixas para o teste; BBAS3 fica sem cotação de propósito."""
    nome = "fonte de teste"
    PRECOS = {"ITSA4": 12.0, "TAEE11": 30.0, "WEGE3": 50.0}

    def buscar(self, tickers):
        return {t: {"preco": self.PRECOS[t], "quando": "2026-12-10T21:00:00.000Z"} for t in tickers if t in self.PRECOS}


def subir_api():
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": BASE, "GURI_LIMITE_REQ_MIN": "5000"})
    repo = RepositorioMemoria()
    app = criar_app(cfg, repo=repo, cofre=Cofre(KmsLocal()), verificador=VerificadorFalso(), ler_isolado=False,
                    cotacoes=CotacoesFalsas())
    app.mount("/", StaticFiles(directory=os.path.join(RAIZ, "web"), html=True))
    servidor = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=PORTA, log_level="warning"))
    threading.Thread(target=servidor.run, daemon=True).start()
    for _ in range(100):
        if servidor.started:
            break
        time.sleep(0.05)
    return app, repo


def main():
    os.makedirs(CAPTURAS, exist_ok=True)
    app, repo = subir_api()
    cliente = Cliente(app)

    def chamar(*a, **k):
        # mesmas chamadas do conftest, com a origem do site de teste; numa thread à parte porque o
        # Playwright já ocupa o laço de eventos desta
        r = {}
        t = threading.Thread(target=lambda: r.setdefault("v", cliente.chamar(*a, origem=BASE, **k)))
        t.start()
        t.join()
        return r["v"]

    class cli:
        pass
    cli.chamar = staticmethod(chamar)
    dono = token("u1", ADMIN)
    s, j, _, _ = cli.chamar("POST", "/api/carteiras", dono, {"nome": "Família"})
    cid = j["id"]
    for corpo in ({"data": "2026-03-10", "ticker": "PETR4", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 30},
                  {"data": "2026-11-05", "ticker": "PETR4", "classe": "acao", "tipo": "V", "qtd": 100, "preco": 260}):
        assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", dono, corpo)[0] == 201
    prov = {"ticker": "HGLG11", "tipo": "rendimento_fii", "data_pagamento": "2026-11-10", "valor_por_cota": 1.1, "qtd": 10}
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/proventos", dono, prov)[0] == 201
    config_js = open(os.path.join(RAIZ, "web/js/config.example.js")).read()

    ok = []

    def confere(cond, texto):
        assert cond, texto
        ok.append(texto)
        print("ok:", texto)

    with sync_playwright() as p:
        nav = p.chromium.launch()
        ctx = nav.new_context(viewport={"width": 390, "height": 844}, accept_downloads=True)
        ctx.add_init_script("window.__guriAuth = { authTime: Math.floor(Date.now() / 1000) - 3600, reauth: [] };")
        ctx.route("https://www.gstatic.com/firebasejs/**", lambda rota: rota.fulfill(
            status=200, content_type="text/javascript", body=FIREBASE[rota.request.url.rsplit("/", 1)[1]]))
        ctx.route(f"{BASE}/js/config.js", lambda rota: rota.fulfill(status=200, content_type="text/javascript", body=config_js))
        pag = ctx.new_page()
        erros = []
        pag.on("pageerror", lambda e: erros.append(str(e)))
        pedidos_painel = []
        pag.on("request", lambda r: pedidos_painel.append(r.url) if r.url.endswith("/painel") else None)

        # QA-08: Painel, Impostos e Proventos usam a mesma resposta guardada
        pag.goto(f"{BASE}/#/painel")
        expect(pag.locator("h1").first).to_be_visible()
        for aba in ("impostos", "proventos", "painel", "impostos"):
            pag.goto(f"{BASE}/#/{aba}")
            pag.wait_for_timeout(250)
        confere(len(pedidos_painel) == 1, f"5 trocas de aba entre Painel, Impostos e Proventos fizeram {len(pedidos_painel)} leitura no servidor")

        # M02: venda sem compra no histórico aparece como aviso; carteira completa não mostra nada
        confere(pag.get_by_text("Faltam compras no histórico").count() == 0, "carteira com compra e venda completas não mostra pendência")
        aviso = pag.evaluate("import('/js/telas/impostos.js').then(m => m.avisoPendencias("
                             "[{ticker: 'VALE3', data: '2026-11-06', faltam: 50}]).textContent)")
        confere("VALE3 (50 vendidas em 06/11/2026)" in aviso and "provisório" in aviso,
                "venda sem compra vira aviso com o ativo, a quantidade e a data")

        # QA-04: "hoje" de Brasília no navegador, também às 22h30
        dia = pag.evaluate("import('/js/ui.js').then(m => m.hojeIso(new Date('2026-12-11T01:30:00Z')))")
        confere(dia == "2026-12-10", "às 22h30 de 10/12 em Brasília (já 11/12 em UTC) a tela usa 10/12")

        # UX07 e UX64: o que pede ação num lugar só, e a carteira em frases
        pag.goto(f"{BASE}/#/painel")
        central = pag.locator("section.pendencias")
        expect(central).to_contain_text("vence em")
        expect(central).to_contain_text("a confirmar")
        confere(central.get_by_role("link", name="Confirmar").get_attribute("href") == "#/proventos"
                and central.get_by_role("link", name="Ver DARF").get_attribute("href") == "#/impostos",
                "painel junta o DARF a vencer e o provento a confirmar, com atalho para cada tela")
        confere("O próximo DARF" in pag.locator(".resumo-texto").inner_text(), "painel resume a carteira em texto")

        # UX10: ocultar valores borra os números e volta ao normal
        ocultar = pag.get_by_role("button", name="Ocultar valores")
        ocultar.click()
        borrado = pag.locator(".kpi .valor").first.evaluate("e => getComputedStyle(e).filter")
        confere("blur" in borrado and ocultar.get_attribute("aria-pressed") == "true", "\"Ocultar valores\" borra os números da tela")
        pag.screenshot(path=f"{CAPTURAS}/valores-ocultos.png")
        ocultar.click()
        confere(pag.locator(".kpi .valor").first.evaluate("e => getComputedStyle(e).filter") == "none", "clicar de novo mostra os valores")

        # UX08: cada indicador abre "Como chegou"; UX09: o gráfico escolhe o período
        kpi_darf = pag.locator(".kpi", has_text="DARF")
        kpi_darf.locator("summary", has_text="Como chegou").click()
        confere("nov/26 · vence" in kpi_darf.inner_text(), "o indicador de DARF abre a conta, com o mês e o vencimento")
        periodo = pag.get_by_label("Período do gráfico")
        periodo.select_option("6")
        confere(periodo.input_value() == "6" and pag.locator(".kpi details").count() == 4, "o gráfico de proventos troca o período; os 4 indicadores se explicam")
        # UX60 e UX62: ajuda da tela e tour pelas seções
        ajuda = pag.locator("details.ajuda-tela")
        ajuda.locator("summary").click()
        ajuda.get_by_role("button", name="Fazer um tour pelo app").click()
        tour = pag.locator("dialog.tour")
        expect(tour.locator("h2")).to_have_text("Painel")
        tour.get_by_role("button", name="Próximo").click()
        expect(tour.locator("h2")).to_have_text("Assessoria")
        destaque = pag.locator("nav.abas a.tour-destaque")
        confere(destaque.count() == 1 and destaque.get_attribute("href") == "#/assessoria" and "2 de 8" in tour.inner_text(),
                "o tour passa pelas seções e destaca cada uma no menu")
        pag.screenshot(path=f"{CAPTURAS}/tour.png")
        pag.keyboard.press("Escape")
        expect(tour).to_have_count(0)
        confere(pag.locator(".tour-destaque").count() == 0, "Esc fecha o tour e tira o destaque")
        # UX51: tema escuro pela preferência do sistema
        pag.emulate_media(color_scheme="dark")
        fundo = pag.evaluate("getComputedStyle(document.documentElement).backgroundColor")
        pag.screenshot(path=f"{CAPTURAS}/tema-escuro.png", full_page=True)
        pag.emulate_media(color_scheme="light")
        confere(fundo == "rgb(15, 26, 36)" and pag.evaluate("getComputedStyle(document.documentElement).backgroundColor") == "rgb(243, 245, 247)",
                f"tema escuro segue o sistema ({fundo}) e volta ao claro")
        # UX54: o carregamento mostra a forma da tela, ocupado para o leitor de tela
        esq = pag.evaluate("""async () => { const { esqueleto } = await import('/js/ui.js'); const e = esqueleto();
          return [e.getAttribute('aria-busy'), e.querySelectorAll('.esq-cartao').length, e.querySelector('[role=status]').textContent]; }""")
        confere(esq == ["true", 5, "Carregando…"], f"esqueleto de carregamento com aviso para leitor de tela ({esq})")

        # UX31, UX33 e UX34: próxima obrigação em destaque e o DARF explicado passo a passo
        pag.goto(f"{BASE}/#/impostos")
        expect(pag.locator(".proxima-obrigacao")).to_contain_text("código 6015, vence em")
        detalhe = pag.locator(".cartao", has=pag.locator("h2", has_text="Como o DARF foi calculado"))
        expect(detalhe).to_contain_text("× 15%")
        texto = detalhe.inner_text().replace("\xa0", " ")
        confere("× 15% = R$ 3.450,00" in texto and "− R$ 1,30" in texto and "DARF: R$ 3.448,70" in texto,
                f"impostos mostra a próxima obrigação e o caminho do lucro até o DARF: 15%, menos o IR retido")
        pag.screenshot(path=f"{CAPTURAS}/darf-passo-a-passo.png", full_page=True)

        # UX35 e UX37: agenda por mês e filtro de recebidos (funções da tela)
        cal = pag.evaluate("import('/js/telas/proventos.js').then(m => { const c = m.calendario(["
                           "{data_pagamento: '2027-01-15', ticker: 'ITUB4', tipo: 'jcp', liquido: 82.5},"
                           "{data_pagamento: '2027-01-02', ticker: 'PETR4', tipo: 'dividendo', liquido: 45},"
                           "{data_pagamento: '2027-02-10', ticker: 'HGLG11', tipo: 'rendimento_fii', liquido: 11}]);"
                           "return [...c.querySelectorAll('h3')].map(h => h.textContent).join('|') + '#' + c.querySelector('li').textContent; })")
        cal = cal.replace("\xa0", " ")
        confere(cal.startswith("jan/27 · R$ 127,50|fev/27 · R$ 11,00#02PETR4"), f"calendário agrupa por mês, em ordem de data ({cal})")
        filtro = pag.evaluate("import('/js/telas/proventos.js').then(m => [m.filtrarRecebidos(["
                              "{ticker: 'ITUB4', data_pagamento: '2026-11-01'}, {ticker: 'ITUB4', data_pagamento: '2026-03-01'},"
                              "{ticker: 'BBAS3', data_pagamento: '2026-11-20'}], 'ITUB4', 6, '2026-12-11').length,"
                              "m.mesesAtras(3, '2026-03-31')])")
        confere(filtro == [1, "2025-12-28"], f"filtro de recebidos por ativo e período ({filtro})")

        # UX55: a mensagem diz o tipo do problema
        msgs = pag.evaluate("import('/js/api.js').then(m => [m.mensagemDoErro(403, {erro: 'só o dono pode convidar'}),"
                            "m.mensagemDoErro(422, {erro: 'dados inválidos', detalhes: [{campo: 'body.qtd', msg: 'x'}]}),"
                            "m.mensagemDoErro(429, {}), m.mensagemDoErro(503, {})])")
        confere(msgs[0].startswith("Sem permissão: só o dono") and msgs[1] == "Dados não aceitos: confira qtd."
                and "Espere um minuto" in msgs[2] and "Tente de novo em alguns minutos" in msgs[3],
                "erros separam permissão, dados, excesso de pedidos e falha do servidor")

        # QA-10: editar lançamento sem apagar, e QA-08: gravar limpa o guardado
        pag.goto(f"{BASE}/#/lancamentos")
        linha = pag.locator("tr", has_text="Venda").first
        linha.get_by_role("button", name="Editar registro").click()
        expect(pag.locator("form h2")).to_have_text("Editar lançamento")
        pag.locator("input[name=preco]").fill("255")
        previa = pag.locator("form p.previa").inner_text().replace("\xa0", " ")
        confere(previa.startswith("Venda de 100 PETR4 a R$ 255,00") and "R$ 25.500,00 líquidos" in previa,
                f"o formulário mostra em uma frase o que vai ser gravado ({previa})")
        pag.screenshot(path=f"{CAPTURAS}/editar.png")
        pag.get_by_role("button", name="Salvar alteração").click()
        expect(pag.locator(".aviso, [role=status]").filter(has_text="Alteração salva").first).to_be_visible()
        destacada = pag.locator("tr.destacada")
        expect(destacada).to_contain_text("Venda")
        confere(destacada.evaluate("tr => tr.contains(document.activeElement)"),
                "depois de salvar, a tela volta à linha editada, destacada e com o foco nela")
        confere(pag.locator("datalist#ativos-conhecidos option[value=PETR4]").count() == 1,
                "o campo do ativo sugere os códigos que já estão na carteira")
        regs = cli.chamar("GET", f"/api/carteiras/{cid}/registros/movimentacoes", dono)[1]
        venda = [r for r in regs if r["tipo"] == "V"]
        confere(len(regs) == 2 and venda[0]["preco"] == 255, "Editar trocou o preço da venda sem criar outro lançamento")
        pag.goto(f"{BASE}/#/painel")
        pag.wait_for_timeout(300)
        confere(len(pedidos_painel) == 2, "depois de gravar, o Painel buscou os dados de novo")

        # M09: provento de data passada sem confirmação fica "a confirmar" até alguém marcar "Recebi"
        pag.goto(f"{BASE}/#/proventos")
        cartao = pag.locator(".cartao", has=pag.locator("h2", has_text="A confirmar"))
        expect(cartao).to_contain_text("HGLG11")
        confere(pag.locator(".cartao", has=pag.locator("h2", has_text="Últimos recebidos")).locator("table").get_by_text("HGLG11").count() == 0,
                "provento com data passada e sem confirmação não conta como recebido")
        cartao.get_by_role("button", name="Recebi").click()
        expect(pag.locator(".aviso").filter(has_text="Provento confirmado").first).to_be_visible()
        expect(pag.locator("h2", has_text="A confirmar")).to_have_count(0)
        recebidos = pag.locator(".cartao", has=pag.locator("h2", has_text="Últimos recebidos"))
        expect(recebidos.locator("table").get_by_text("HGLG11")).to_have_count(1)
        confere(recebidos.locator("table").get_by_text("HGLG11").count() == 1,
                "\"Recebi\" passa o provento para os recebidos")
        recebidos.get_by_label("Ativo").select_option("HGLG11")
        confere(recebidos.locator(".total-filtro").inner_text().startswith("1 pagamento: R$"),
                "recebidos filtram por ativo e mostram o total do filtro")

        # V2-21: DARF marcado como pago e desmarcado
        pag.goto(f"{BASE}/#/impostos")
        darfs = pag.locator(".cartao", has=pag.locator("h2", has_text="DARFs"))
        darfs.get_by_role("button", name="Paguei").first.click()
        expect(pag.locator(".aviso").filter(has_text="DARF marcado como pago").first).to_be_visible()
        expect(darfs.get_by_text("paga em")).to_have_count(1)
        darfs.get_by_role("button", name="Desfazer").click()
        expect(darfs.get_by_text("paga em")).to_have_count(0)
        expect(darfs.get_by_role("button", name="Paguei")).to_have_count(1)
        confere(darfs.get_by_role("button", name="Paguei").count() == 1, "DARF marcado como pago e desfeito pela tela")

        # QA-10: confirmação em <dialog>, com Cancelar mantendo o registro
        pag.goto(f"{BASE}/#/lancamentos")
        pag.locator("tr", has_text="Venda").first.get_by_role("button", name="Apagar registro").click()
        dlg = pag.locator("dialog[open]")
        expect(dlg).to_contain_text("Apagar este registro?")
        pag.screenshot(path=f"{CAPTURAS}/confirmar.png")
        dlg.get_by_role("button", name="Cancelar").click()
        expect(pag.locator("dialog")).to_have_count(0)
        confere(len(cli.chamar("GET", f"/api/carteiras/{cid}/registros/movimentacoes", dono)[1]) == 2,
                "Cancelar no diálogo não apaga nada")

        # V2-27: o formulário mostra só os campos do tipo e marca o erro ao lado do campo, sem enviar
        form = pag.locator("form", has=pag.locator("h2", has_text="Novo lançamento"))
        form.locator("select[name=tipo]").select_option("D")
        expect(form.locator("input[name=qtd]")).to_be_hidden()
        expect(form.locator("input[name=fator]")).to_be_visible()
        form.locator("select[name=tipo]").select_option("C")
        expect(form.locator("input[name=fator]")).to_be_hidden()
        form.locator("input[name=ticker]").fill("PETR4")
        form.locator("input[name=qtd]").fill("")
        form.locator("input[name=preco]").fill("")
        form.get_by_role("button", name="Lançar").click()
        expect(form.get_by_text("Informe a quantidade.")).to_be_visible()
        expect(form.get_by_text("Informe o preço unitário.")).to_be_visible()
        confere(len(cli.chamar("GET", f"/api/carteiras/{cid}/registros/movimentacoes", dono)[1]) == 2,
                "lançamento incompleto mostra o erro em cada campo e não é enviado")
        msg = pag.evaluate("import('/js/telas/regras_lancamento.js').then(m => m.validarLancamento('movimentacoes', "
                           "{data: '2026-01-02', ticker: 'PETR4', tipo: 'G', fator: 10}).fator)")
        confere("entre 0 e 1" in msg, "grupamento com fator maior que 1 é barrado com explicação")

        # UX12: número do jeito brasileiro
        lidos = pag.evaluate("import('/js/ui.js').then(m => ['1.234,56', '12,5', 'R$ 1.000', '12.5', '1.234', '', 'abc'].map(m.lerNumero))")
        confere(lidos[:5] == [1234.56, 12.5, 1000, 12.5, 1234] and lidos[5] is None and lidos[6] != lidos[6],
                f"campos aceitam 1.234,56 e 12,5 ({lidos})")  # "abc" dá NaN (diferente de si mesmo)
        # UX13: busca nos lançamentos
        busca = pag.get_by_role("searchbox", name="Buscar em Compras e vendas")
        busca.fill("venda")
        expect(pag.locator("h2", has_text="(1 de 2)")).to_be_visible()
        busca.fill("")
        confere(pag.locator("tr", has_text="Compra").count() >= 1, "busca nos lançamentos filtra e volta a mostrar tudo")
        # UX16: sair com o formulário preenchido pergunta antes; Cancelar mantém o que foi digitado
        pag.goto(f"{BASE}/#/painel")
        dlg = pag.locator("dialog[open]")
        expect(dlg).to_contain_text("Sair sem salvar?")
        dlg.get_by_role("button", name="Cancelar").click()
        expect(pag.locator("h1").first).to_have_text("Lançamentos")
        confere(form.locator("input[name=ticker]").input_value() == "PETR4" and pag.url.endswith("#/lancamentos"),
                "sair com lançamento não salvo pergunta, e Cancelar mantém o que foi digitado")
        pag.goto(f"{BASE}/#/painel")
        pag.locator("dialog[open]").get_by_role("button", name="Descartar e sair").click()
        expect(pag.locator("h1").first).not_to_have_text("Lançamentos")

        # V2-26: carteira vazia mostra os primeiros passos com atalhos
        vazia = cli.chamar("POST", "/api/carteiras", dono, {"nome": "Vazia"})[1]["id"]
        pag.evaluate(f"sessionStorage.setItem('guri.carteira', '{vazia}')")
        pag.goto(f"{BASE}/#/painel")
        pag.reload()
        passos = pag.locator(".cartao", has=pag.locator("h2", has_text="Primeiros passos"))
        expect(passos).to_be_visible()
        confere(passos.locator("a[href='#/importar']").count() == 1 and passos.locator("a[href='#/impostos']").count() == 1,
                "carteira vazia guia para importar o extrato e lançar os saldos de antes")
        pag.evaluate(f"sessionStorage.setItem('guri.carteira', '{cid}')")
        pag.goto(f"{BASE}/#/painel")
        pag.reload()
        expect(pag.locator("h1").first).to_have_text("Família")

        # QA-06: ação sensível pede confirmação num diálogo; o Google abre no toque do botão
        pag.goto(f"{BASE}/#/carteira")
        with pag.expect_download() as baixado:
            pag.get_by_role("button", name="Baixar JSON").click()
            dlg = pag.locator("dialog[open]")
            expect(dlg).to_contain_text("Confirme que é você")
            pag.screenshot(path=f"{CAPTURAS}/reautenticar.png")
            dlg.get_by_role("button", name="Confirmar com o Google").click()
        reauth = pag.evaluate("window.__guriAuth.reauth")
        confere(reauth == [True], "o login do Google abriu dentro do toque do usuário (Safari e celular não bloqueiam)")
        arq = baixado.value
        backup = json.loads(open(arq.path()).read())
        confere(arq.suggested_filename.startswith("guri-2") and arq.suggested_filename.endswith(".json"),
                f"backup baixado depois da confirmação ({arq.suggested_filename})")
        # QA-07
        confere({"planos", "classes", "versao_backup"} <= set(backup), "o backup traz planos e classes dos ativos")
        confere(pag.get_by_text("para abrir no Excel", exact=False).count() == 1, "a exportação diz para que serve cada formato")

        # QA-02: cancelar convite tira o acesso de quem não tem outra carteira
        pag.locator("input[type=email]").first.fill("engano@exemplo.com")
        pag.get_by_role("button", name="Convidar").click()
        expect(pag.get_by_text("Convites pendentes")).to_be_visible()
        confere(app.state.servicos.obter_acesso("engano@exemplo.com") is not None, "convite libera o acesso")
        pag.locator("tr", has_text="engano@exemplo.com").get_by_role("button", name="Cancelar").click()
        expect(pag.get_by_text("não entra mais no app")).to_be_visible()
        confere(app.state.servicos.obter_acesso("engano@exemplo.com") is None, "cancelar o convite tirou o acesso ao app")

        # QA-03: extrato acumulado não duplica
        jan_nov = [("10/01/2026", "Compra", "ITSA4", 100, 10.0), ("10/01/2026", "Compra", "ITSA4", 100, 10.0),
                   ("20/06/2026", "Compra", "BBAS3", 50, 25.0)]
        jan_dez = jan_nov + [("03/12/2026", "Compra", "WEGE3", 10, 40.0)]
        pag.goto(f"{BASE}/#/importar")
        origem = pag.get_by_label("De onde vem o arquivo")
        origem.select_option("nota")
        expect(pag.locator(".guia-origem")).to_contain_text("Notas de corretagem")
        confere(pag.locator(".guia-origem li").count() == 4, "a importação mostra o passo a passo conforme a origem do arquivo")
        for nome, linhas, esperado in (("jan-nov.xlsx", jan_nov, "3 movimentações"), ("jan-dez.xlsx", jan_dez, "1 movimentações")):
            if nome == "jan-dez.xlsx":
                pag.get_by_role("button", name="Importar outro arquivo").click()
            pag.locator("#arquivo").set_input_files({"name": nome, "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                                     "buffer": planilha(linhas)})
            for sel in pag.locator("select").all():  # classe de ativo que o extrato não traz
                if sel.input_value() == "":
                    sel.select_option("acao")
            pag.get_by_role("button", name="Confirmar importação").click()
            expect(pag.get_by_text("Importado:")).to_contain_text(esperado)
        expect(pag.get_by_text("já estavam na carteira")).to_contain_text("3 linha(s)")
        resumo_imp = pag.locator("ul.resumo-importacao").inner_text().replace("\xa0", " ")
        confere("Período: 10/01/2026 a 03/12/2026" in resumo_imp and "4 compras: R$ 3.650,00" in resumo_imp,
                f"depois de importar, o resumo diz o período e quanto entrou ({resumo_imp})")
        pag.screenshot(path=f"{CAPTURAS}/importar.png", full_page=True)
        movs = cli.chamar("GET", f"/api/carteiras/{cid}/registros/movimentacoes", dono)[1]
        confere(sum(1 for m in movs if m["ticker"] in ("ITSA4", "BBAS3", "WEGE3")) == 4,
                "o extrato jan a dez depois do jan a nov trouxe só a linha de dezembro (as duas compras iguais seguem valendo)")
        expect(pag.get_by_text("(+3 já existiam)")).to_be_visible()
        # UX27: linha sem classe fica marcada na tabela, com aviso que não some; Cancelar não grava nada
        pag.get_by_role("button", name="Importar outro arquivo").click()
        pag.locator("#arquivo").set_input_files({"name": "knri.xlsx", "mimeType": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                                 "buffer": planilha([("15/02/2026", "Compra", "KNRI11", 5, 100.0)])})
        pag.get_by_role("button", name="Confirmar importação").click()
        expect(pag.get_by_text("precisam de código do ativo, classe ou fator", exact=False)).to_be_visible()
        marcado = pag.locator("select[aria-invalid=true]")
        expect(marcado).to_have_count(1)
        pag.screenshot(path=f"{CAPTURAS}/importar-pendente.png", full_page=True)
        confere(marcado.evaluate("e => e === document.activeElement"), "linha sem classe fica marcada e recebe o foco, sem gravar")
        lote = pag.locator(".lote")
        expect(lote).to_contain_text("1 linha está sem classe")
        lote.get_by_label("Classe para as linhas sem classe").select_option("fii")
        lote.get_by_role("button", name="Aplicar").click()
        expect(lote).to_be_hidden()
        confere(pag.locator("select[aria-invalid=true]").count() == 0 and pag.locator("tbody select").first.input_value() == "fii",
                "a classe escolhida no lote preenche as linhas sem classe")
        pag.get_by_role("button", name="Cancelar").click()

        # Importação inteligente: quatro relatórios da B3 de uma vez, numa carteira à parte
        lote_id = cli.chamar("POST", "/api/carteiras", dono, {"nome": "Lote"})[1]["id"]
        pag.goto(f"{BASE}/#/importar")
        pag.reload()  # a lista de carteiras é lida ao abrir o app
        pag.get_by_label("Carteira", exact=True).select_option(lote_id)
        expect(pag.locator("#arquivo")).to_be_visible()
        pag.locator("#arquivo").set_input_files(relatorios_b3_ficticios())
        arquivos = pag.locator(".lista-arquivos li")
        expect(arquivos).to_have_count(4)
        expect(arquivos.filter(has_text="posicao.xlsx")).to_contain_text("Posição da B3")
        expect(arquivos.filter(has_text="proventos-recebidos.xlsx")).to_contain_text("Proventos recebidos da B3")
        expect(pag.get_by_text("apareciam em mais de um arquivo", exact=False)).to_contain_text("2 linha(s)")
        confere(all(sel.input_value() for sel in pag.locator("tbody select").all()),
                "a Posição da B3 diz a classe dos ativos que vieram sem")
        pag.screenshot(path=f"{CAPTURAS}/importar-varios.png", full_page=True)
        pag.get_by_role("button", name="Confirmar importação").click()
        expect(pag.get_by_text("Importado:")).to_contain_text("2 movimentações, 2 proventos")
        conferencia = pag.locator("section.conferencia")
        expect(conferencia).to_contain_text("1 ativo está com quantidade diferente")
        expect(conferencia.locator("tbody tr")).to_have_count(1)
        expect(conferencia.locator("tbody")).to_contain_text("BBDC4")
        pag.screenshot(path=f"{CAPTURAS}/importar-conferencia.png", full_page=True)
        # o que falta no app sai da própria conferência: a quantidade da B3 já vem preenchida
        conferencia.get_by_role("button", name="Lançar o que falta").click()
        confere(conferencia.get_by_label("Quantidade de BBDC4").input_value() == "30", "a quantidade que falta vem da posição da B3")
        conferencia.get_by_label("Preço médio de BBDC4").fill("15,50")
        conferencia.get_by_label("Data da posição de BBDC4").fill("2025-01-02")
        conferencia.get_by_role("button", name="Lançar BBDC4").click()
        expect(pag.locator("section.conferencia")).to_contain_text("As quantidades dos 3 ativos batem")
        # renda fixa da B3: nome, tipo, emissão e vencimento preenchidos; falta o valor aplicado
        rf = pag.locator("section.conferencia li", has_text="LCI - BANCO FICTICIO")
        rf.get_by_role("button", name="Lançar").click()
        confere(rf.locator("input[name=inicio]").input_value() == "2025-01-02" and rf.locator("select[name=tipo]").input_value() == "pos"
                and rf.locator("input[name=isento]").is_checked(), "o título da B3 vem com emissão, tipo e isenção preenchidos")
        rf.locator("input[name=valor]").fill("1.000,00")
        rf.get_by_role("button", name="Lançar título").click()
        expect(pag.locator("section.conferencia li", has_text="LCI - BANCO FICTICIO")).to_contain_text("lançado")
        aplics = cli.chamar("GET", f"/api/carteiras/{lote_id}/registros/aplicacoes", dono)[1]
        movs_lote = cli.chamar("GET", f"/api/carteiras/{lote_id}/registros/movimentacoes", dono)[1]
        confere([(a["tipo"], a["pct_cdi"], a["valor"], a["inicio"], a["vencimento"], a["isento"]) for a in aplics]
                == [("pos", 100, 1000, "2025-01-02", "2028-01-02", True)]
                and any(m["ticker"] == "BBDC4" and m["descricao"] == "Posição inicial" and m["preco"] == 15.5 for m in movs_lote),
                "da conferência com a B3 saem a posição de antes e a renda fixa, sem digitar o que a B3 já informa")
        pag.screenshot(path=f"{CAPTURAS}/importar-conferencia-lancada.png", full_page=True)
        provs_lote = cli.chamar("GET", f"/api/carteiras/{lote_id}/registros/proventos", dono)[1]
        confere(len(provs_lote) == 2 and all(p["confirmado"] for p in provs_lote),
                "vários relatórios de uma vez: cada um reconhecido, sem repetir o que aparece em dois deles")
        pag.get_by_label("Carteira", exact=True).select_option(cid)

        # V2-11: saldos e posição de antes do app, na aba Impostos
        base_antes = cli.chamar("GET", f"/api/carteiras/{cid}/painel", dono)[1]["apuracao"][-1]["base_comum_swing"]
        pag.goto(f"{BASE}/#/impostos")
        antes = pag.locator(".cartao", has=pag.locator("h2", has_text="Antes do app"))
        antes.locator("input[name=prejuizo_comum_swing]").fill("1000")
        antes.get_by_role("button", name="Salvar saldos").click()
        expect(pag.locator(".aviso").filter(has_text="Saldos salvos").first).to_be_visible()
        base_depois = cli.chamar("GET", f"/api/carteiras/{cid}/painel", dono)[1]["apuracao"][-1]["base_comum_swing"]
        confere(round(base_antes - base_depois, 2) == 1000, "prejuízo de antes do app compensa o lucro na apuração")
        antes = pag.locator(".cartao", has=pag.locator("h2", has_text="Antes do app"))
        expect(antes.locator("input[name=prejuizo_comum_swing]")).to_have_value("1000")
        antes.locator("input[name=ticker]").fill("taee11")
        antes.locator("input[name=qtd]").fill("50")
        antes.locator("input[name=preco]").fill("33.5")
        antes.locator("input[name=data]").fill("2020-01-02")
        antes.get_by_role("button", name="Lançar posição").click()
        expect(pag.locator(".aviso").filter(has_text="Posição lançada").first).to_be_visible()
        movs = cli.chamar("GET", f"/api/carteiras/{cid}/registros/movimentacoes", dono)[1]
        confere(any(m["ticker"] == "TAEE11" and m["descricao"] == "Posição inicial" and m["qtd"] == 50 for m in movs),
                "posição de antes do app entra como compra marcada")

        # V2-25: no computador, as seções viram menu lateral; no celular continuam abas no topo
        abas_celular = pag.locator("nav.abas").bounding_box()
        pag.set_viewport_size({"width": 1280, "height": 800})
        pag.goto(f"{BASE}/#/painel")
        expect(pag.locator("h1").first).to_be_visible()
        menu, conteudo = pag.locator("nav.abas").bounding_box(), pag.locator("main").bounding_box()
        pag.screenshot(path=f"{CAPTURAS}/menu-lateral.png")
        # V2-20: valor de mercado com cotação; ativo sem cotação não vira zero
        resumo = pag.locator("text=Valor de mercado:")
        expect(resumo).to_be_visible()
        texto = resumo.inner_text().replace("\xa0", " ")  # o real formatado usa espaço não separável
        confere("R$ 4.400,00" in texto and "BBAS3" in texto and "sem cotação" in pag.locator("main").inner_text(),
                "valor de mercado pelas cotações, com o ativo sem cotação fora da conta")
        confere(abas_celular["width"] > abas_celular["height"] and menu["height"] > menu["width"] and conteudo["x"] >= menu["x"] + menu["width"],
                "menu lateral no computador, com o conteúdo ao lado; abas no topo no celular")
        pag.set_viewport_size({"width": 390, "height": 844})

        # UX47, UX50 e V2-25: resoluções desktop/celular (1920, 1366, 1024, 683=zoom 200%, 640, 320) sem rolagem lateral
        estouros = []
        for largura, altura in ((320, 800), (640, 800), (683, 384), (1024, 768), (1366, 768), (1920, 1080)):
            pag.set_viewport_size({"width": largura, "height": altura})
            for aba in ("painel", "assessoria", "importar", "lancamentos", "impostos", "proventos", "calculadoras", "carteira"):
                pag.goto(f"{BASE}/#/{aba}")
                expect(pag.locator("main h1").first).to_be_visible()
                pag.wait_for_timeout(120)
                w = pag.evaluate("document.documentElement.scrollWidth")
                if w > largura:
                    estouros.append(f"{aba}@{largura}x{altura}: {w}px")
        confere(not estouros, f"telas cabem em celular, 1024, 1366, 1920 e zoom 200% sem rolagem lateral ({estouros})")
        pag.set_viewport_size({"width": 390, "height": 844})
        alinhamento = pag.evaluate("[...document.querySelectorAll('td.num, th.num')].map(e => getComputedStyle(e).textAlign)")
        pag.goto(f"{BASE}/#/impostos")
        alinhamento += pag.evaluate("[...document.querySelectorAll('td.num, th.num')].map(e => getComputedStyle(e).textAlign)")
        confere(alinhamento and set(alinhamento) == {"right"}, f"valores em tabela alinhados à direita ({len(alinhamento)} células)")
        pag.set_viewport_size({"width": 390, "height": 844})

        # UX18 + V2-22: a Assessoria abre como exemplo, com aviso regulatório persistente e sem perfil pré-confirmado
        pag.goto(f"{BASE}/#/assessoria")
        aviso_cvm = pag.locator(".limite-regulatorio")
        expect(aviso_cvm).to_be_visible()
        expect(aviso_cvm).to_contain_text("não é recomendação CVM")
        exemplo = pag.get_by_text("não são seus", exact=False)
        expect(exemplo).to_be_visible()
        pag.screenshot(path=f"{CAPTURAS}/assessoria-exemplo.png")
        salvar = pag.get_by_role("button", name="Salvar plano")
        confere(salvar.is_disabled(), "Assessoria abre marcada como exemplo e não salva o plano do exemplo")
        # UX19: uma pergunta por vez
        entrada = pag.locator(".entrada-assessoria")
        expect(entrada).to_contain_text("Pergunta 1 de 6")
        confere(pag.get_by_role("button", name="Conservador").is_hidden(), "a Assessoria pergunta uma coisa por vez")
        entrada.get_by_role("button", name="Próxima").click()
        entrada.get_by_role("button", name="Próxima").click()
        expect(entrada).to_contain_text("Pergunta 3 de 6")
        perfis_marcados = pag.locator("[aria-label='Perfil'] button[aria-pressed='true']").count()
        confere(perfis_marcados == 0, "nenhum perfil vem pré-confirmado antes da escolha explícita (V2-22)")
        pag.get_by_role("button", name="Conservador").click()
        expect(exemplo).to_have_count(0)
        expect(aviso_cvm).to_be_visible()
        expect(salvar).to_be_enabled()
        entrada.get_by_role("button", name="Ver todas as perguntas").click()
        confere(entrada.locator(".pergunta:visible").count() == 6, "\"Ver todas as perguntas\" mostra o formulário inteiro")
        # UX22: comparação com a carteira de verdade
        comparacao = pag.locator("section", has=pag.get_by_role("heading", name="Sua carteira hoje e a sugestão"))
        expect(comparacao.locator("table.comparacao")).to_be_visible()
        confere(comparacao.locator("tbody tr").count() >= 2 and "Ações Brasil" in comparacao.inner_text(),
                "a Assessoria compara a sugestão com a carteira de hoje")
        # UX20: modo simples esconde os detalhes, mas mantém o aviso regulatório persistente (V2-22)
        pag.get_by_role("button", name="Simples", exact=True).click()
        confere(comparacao.is_hidden() and pag.get_by_role("heading", name="Distribuição simulada dos investimentos").is_hidden(),
                "o modo simples esconde o ajuste fino e os detalhes")
        expect(aviso_cvm).to_be_visible()
        pag.screenshot(path=f"{CAPTURAS}/assessoria-simples.png", full_page=True)
        pag.get_by_role("button", name="Detalhado", exact=True).click()
        expect(comparacao).to_be_visible()
        # UX43, UX49 e UX46
        pag.goto(f"{BASE}/#/carteira")
        atalhos = pag.locator("nav.nav-interna")
        atalhos.get_by_role("button", name="Exportar dados").click()
        confere(atalhos.get_by_role("button").count() >= 3
                and pag.evaluate("document.activeElement.tagName + ':' + document.activeElement.textContent") == "H2:Exportar dados",
                "a Carteira tem atalhos para as seções, que levam o foco ao título")
        papeis = pag.locator("details.papeis")
        papeis.locator("summary").click()
        expect(papeis).to_contain_text("Editor:")
        borda = pag.evaluate("getComputedStyle(document.querySelector('main input[type=email]')).borderTopColor")
        pag.goto(f"{BASE}/#/proventos")
        tab = pag.locator("details.tabela-grafico").first
        tab.locator("summary").click()
        expect(tab.locator("table")).to_be_visible()
        confere(borda == "rgb(123, 138, 151)", f"papéis explicados, gráfico com tabela e borda de campo com contraste 3,5:1 ({borda})")

        # S30: a página de privacidade abre pelo rodapé, sem script e sem erro
        pag.locator("footer.rodape").get_by_role("link", name="Privacidade").click()
        expect(pag.locator("h1")).to_have_text("Privacidade")
        expect(pag.get_by_role("heading", name="Seus direitos (LGPD)")).to_be_visible()
        confere(pag.locator("script").count() == 0, "página de privacidade abre pelo rodapé, estática")
        pag.goto(f"{BASE}/#/painel")
        pag.locator("footer.rodape").get_by_role("link", name="Ajuda").click()
        expect(pag.locator("h1")).to_have_text("Central de ajuda")
        confere(pag.locator("script").count() == 0 and pag.locator("details").count() >= 12,
                "a central de ajuda abre pelo rodapé, estática")
        pag.goto(f"{BASE}/#/painel")
        pag.locator("footer.rodape").get_by_role("link", name="Glossário").click()
        expect(pag.locator("h1")).to_have_text("Glossário")
        confere(pag.locator("script").count() == 0 and pag.locator("dt#darf").count() == 1 and pag.locator("dt").count() >= 30,
                "glossário abre pelo rodapé, estático, com âncora em cada termo")
        pag.goto(f"{BASE}/#/painel")

        # M24 e M22: resultado velho marcado depois de mudar os dados; memória de cálculo baixada em texto
        pag.goto(f"{BASE}/#/calculadoras")
        form = pag.locator("form.cartao")
        form.locator("[name=valor]").fill("10000")
        form.locator("[name=fim]").fill("2027-12-20")
        form.get_by_role("button", name="Calcular").click()
        expect(form.locator(".resultado-principal")).to_contain_text("Líquido")
        form.locator("[name=valor]").fill("20000")
        aviso = form.get_by_text("Calcule de novo.", exact=False)
        expect(aviso).to_be_visible()
        pag.screenshot(path=f"{CAPTURAS}/calculo-desatualizado.png")
        form.get_by_role("button", name="Calcular").click()
        expect(aviso).to_have_count(0)
        with pag.expect_download() as baixado:
            form.get_by_role("button", name="Baixar memória de cálculo").click()
        texto = open(baixado.value.path(), encoding="utf-8").read()
        confere(baixado.value.suggested_filename.startswith("memoria-renda_fixa-") and "MÉTODO" in texto
                and "Valor aplicado (R$): 20000" in texto and "PREMISSAS DE MERCADO" in texto,
                "calculadora marca o resultado velho e baixa a memória de cálculo do cálculo atual")
        confere(form.locator(".resultado-principal").inner_text().startswith("Líquido"), "o resultado principal aparece em destaque")
        barras = form.locator(".barras .barra-linha")
        confere(barras.count() == 3 and "Bruto" in barras.first.inner_text(), "o resultado compara bruto, IR e líquido em barras")
        pag.get_by_role("button", name="Quanto guardar por mês para chegar lá?").click()
        form = pag.locator("form.cartao")
        expect(form.locator("h2")).to_have_text("Aporte para uma meta")
        form.get_by_role("button", name="Preencher com um exemplo").click()
        form.get_by_role("button", name="Calcular").click()
        expect(form.locator(".resultado-principal")).to_contain_text("Aporte mensal necessário")
        confere(form.get_by_text("Nada por aqui ainda.").count() == 0, "resultado de um número só não mostra tabela vazia")
        confere(form.locator("[name=meta]").input_value() == "100000",
                "calculadoras por pergunta, com exemplo preenchido e o resultado principal em destaque")
        form.locator("[name=meta]").fill("0")
        form.get_by_role("button", name="Calcular").click()
        erro = form.locator("[data-campo=meta] .erro-campo")
        expect(erro).to_be_visible()
        confere(erro.inner_text() == "Use um valor maior que 0." and form.locator("[name=meta]").get_attribute("aria-invalid") == "true",
                "o erro do servidor aparece embaixo do campo, em português")
        pag.screenshot(path=f"{CAPTURAS}/calculadoras.png", full_page=True)

        # Apagar carteira (erro em produção: o campo do nome escondia a função confirmar())
        pag.goto(f"{BASE}/#/carteira")
        zona = pag.locator(".perigo-zona")
        zona.locator("input").fill("Família")
        zona.get_by_role("button", name="Apagar carteira e todos os dados").click()
        dlg = pag.locator("dialog[open]")
        expect(dlg).to_contain_text("sem volta")
        dlg.get_by_role("button", name="Apagar tudo").click()
        identidade = pag.locator("dialog[open]", has_text="Confirme que é você")
        apagada = pag.get_by_text("Carteira apagada.")
        expect(apagada.or_(identidade)).to_be_visible()  # o diálogo pode abrir um instante depois
        if identidade.count():  # login antigo: o servidor pede reautenticação antes de apagar
            identidade.get_by_role("button", name="Confirmar com o Google").click()
        expect(apagada).to_be_visible()
        confere(repo.obter_carteira(cid) is None, "apagar a carteira pede confirmação e apaga de verdade")

        # UX03: criada a carteira, o app pergunta por onde começar e já abre a origem certa
        expect(pag.locator("main h1, main h2").first).to_be_visible()
        if pag.get_by_label("Carteira", exact=True).count():  # sobrou outra carteira: cria pela opção "+ Nova carteira"
            pag.get_by_label("Carteira", exact=True).select_option("__nova")
        sem = pag.locator("form", has_text="Crie sua primeira carteira")
        sem.get_by_label("Nome da carteira").fill("Teste")
        sem.get_by_role("button", name="Criar carteira").click()
        expect(pag.get_by_role("heading", name="O que você quer fazer primeiro?")).to_be_visible()
        pag.get_by_role("link", name="Tenho notas de corretagem").click()
        expect(pag.locator(".guia-origem")).to_be_visible()
        confere(pag.get_by_label("De onde vem o arquivo").input_value() == "nota",
                "depois de criar a carteira, o caminho escolhido abre a importação na origem certa")
        # UX02: carteira de exemplo, com dados fictícios
        pag.get_by_label("Carteira", exact=True).select_option("__nova")
        pag.get_by_role("button", name="Criar carteira de exemplo").click()
        expect(pag.get_by_text("Carteira de exemplo criada", exact=False)).to_be_visible()
        expect(pag.locator("section.pendencias")).to_contain_text("DARF")
        ex_id = pag.get_by_label("Carteira", exact=True).input_value()
        exemplos = cli.chamar("GET", f"/api/carteiras/{ex_id}/registros/movimentacoes", dono)[1]
        pag.screenshot(path=f"{CAPTURAS}/carteira-exemplo.png", full_page=True)
        confere(pag.get_by_label("Carteira", exact=True).locator("option:checked").inner_text() == "Exemplo (dados fictícios)"
                and pag.locator(".kpi").count() == 4 and len(exemplos) == 5,
                "a carteira de exemplo nasce com operações, proventos e DARF, e abre no painel")
        # V2-23/24: metas por classe, aporte e riscos, no painel
        metas = pag.locator("#metas")
        expect(metas).to_contain_text("Riscos de concentração")
        metas.get_by_label("Meta de Ação (%)").fill("40")
        metas.get_by_label("Meta de FII/Fiagro (%)").fill("20")
        metas.get_by_label("Meta de ETF (%)").fill("10")
        metas.get_by_label("Meta de Renda fixa (%)").fill("30")
        expect(metas).to_contain_text("Soma: 100%")
        metas.get_by_role("button", name="Salvar metas").click()
        expect(metas.get_by_label("Quanto vai investir agora (R$)")).to_be_visible()
        metas.get_by_label("Quanto vai investir agora (R$)").fill("2.000,00")
        metas.get_by_role("button", name="Calcular o aporte").click()
        expect(metas.locator("th", has_text="Aportar")).to_be_visible()
        r = cli.chamar("POST", f"/api/carteiras/{ex_id}/rebalancear", dono, {"aporte": 2000})[1]
        confere(r["metas"]["alvos"] == {"acao": 40, "fii": 20, "etf": 10, "renda_fixa": 30}
                and round(sum(x["aportar"] for x in r["situacao"]["linhas"]), 2) == 2000,
                "as metas por classe ficam salvas e o aporte de R$ 2.000 se divide entre as classes abaixo da meta")
        pag.screenshot(path=f"{CAPTURAS}/metas-rebalanceamento.png", full_page=True)

        # UX57: 2 minutos antes de a sessão cair por falta de uso, um aviso com "Continuar conectado"
        pag.clock.install()
        pag.reload()
        expect(pag.locator("h1").first).to_be_visible()
        pag.clock.fast_forward("18:30")
        aviso = pag.get_by_text("Sua sessão termina em 2 minutos", exact=False)
        expect(aviso).to_be_visible()
        pag.get_by_role("button", name="Continuar conectado").click()
        expect(aviso).to_have_count(0)
        confere(pag.locator("h1").count() > 0, "aviso 2 minutos antes de a sessão cair, e continuar conectado tira o aviso")

        confere(not erros, f"sem erro de JavaScript na página {erros}")
        nav.close()
    print(f"\nE2E APROVADO: {len(ok)} verificações. Capturas em {CAPTURAS}")


if __name__ == "__main__":
    main()
