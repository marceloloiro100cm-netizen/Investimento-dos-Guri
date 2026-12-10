// Casca do app: login, escolha de carteira, abas e saída por inatividade.
import { api, esquecerPainel } from "./api.js";
import { CONFIG } from "./config.js";
import { aoMudarSessao, entrar, sair } from "./sessao.js";
import { avisar, caixa, el, limpar } from "./ui.js";
import { telaAssessoria } from "./telas/assessoria.js";
import { telaCalculadoras } from "./telas/calculadoras.js";
import { telaCarteira } from "./telas/carteira.js";
import { telaImportar } from "./telas/importar.js";
import { telaImpostos } from "./telas/impostos.js";
import { telaLancamentos } from "./telas/lancamentos.js";
import { telaPainel } from "./telas/painel.js";
import { telaProventos } from "./telas/proventos.js";

const raiz = document.getElementById("app");
const estado = { eu: null, carteira: null };

const ABAS = [
  ["painel", "Painel", telaPainel],
  ["assessoria", "Assessoria", telaAssessoria],
  ["importar", "Importar", telaImportar],
  ["lancamentos", "Lançamentos", telaLancamentos],
  ["impostos", "Impostos", telaImpostos],
  ["proventos", "Proventos", telaProventos],
  ["calculadoras", "Calculadoras", telaCalculadoras],
  ["carteira", "Carteira", telaCarteira],
];

// --- inatividade ---------------------------------------------------------------
let relogio;
function reiniciarRelogio() {
  clearTimeout(relogio);
  relogio = setTimeout(async () => {
    await sair();
    avisar("Sessão encerrada por inatividade.", "info", 8000);
  }, (CONFIG.inatividadeMinutos || 20) * 60 * 1000);
}
["click", "keydown", "touchstart", "scroll"].forEach((ev) => window.addEventListener(ev, reiniciarRelogio, { passive: true }));

// --- telas ----------------------------------------------------------------------
function telaEntrada(mensagem) {
  const botao = el("button", { type: "button" }, "Entrar com Google");
  botao.addEventListener("click", async () => {
    botao.disabled = true;
    try {
      await entrar();
    } catch (e) {
      if (e && e.code !== "auth/popup-closed-by-user") avisar("Não foi possível entrar: " + (e.message || e), "erro", 8000);
    } finally {
      botao.disabled = false;
    }
  });
  raiz.classList.remove("com-menu");
  limpar(raiz).append(el("div", { class: "entrada" }, el("div", { class: "cartao" },
    el("img", { src: "img/guri.svg", alt: "" }),
    el("h1", {}, "Investimento dos Guri"),
    el("p", { class: "suave" }, "Carteira, impostos e proventos da família, num só lugar."),
    mensagem ? caixa("erro", mensagem) : null,
    botao,
    el("ul", {},
      el("li", {}, "Acesso só por convite."),
      el("li", {}, "Dados financeiros cifrados no servidor."),
      el("li", {}, "A sessão termina ao fechar a aba ou após inatividade.")),
  )));
}

function telaSemCarteira() {
  const nome = el("input", { type: "text", maxlength: 60, placeholder: "Ex.: Meus investimentos", required: true });
  const botao = el("button", { type: "submit" }, "Criar carteira");
  const form = el("form", { class: "cartao" },
    el("h2", {}, "Crie sua primeira carteira"),
    el("p", { class: "suave" }, "Cada carteira é de uma pessoa (um CPF): o imposto e a isenção de R$ 20 mil por mês são apurados por pessoa. ",
      "Se alguém da família ajuda a lançar ou só quer acompanhar, convide como editor ou leitor; quem investe em nome próprio cria a carteira dele."),
    el("label", {}, "Nome da carteira", nome), el("div", { class: "acoes" }, botao));
  form.addEventListener("submit", async (ev) => {
    ev.preventDefault();
    botao.disabled = true;
    try {
      const c = await api.criarCarteira(nome.value.trim());
      sessionStorage.setItem("guri.carteira", c.id);
      await carregar();
    } catch (e) {
      avisar(e.message, "erro");
    } finally {
      botao.disabled = false;
    }
  });
  return form;
}

function topo(abaAtual) {
  const sel = el("select", { "aria-label": "Carteira" },
    estado.eu.carteiras.map((c) => el("option", { value: c.id, selected: c.id === estado.carteira?.id }, c.nome)),
    el("option", { value: "__nova" }, "+ Nova carteira"));
  sel.addEventListener("change", async () => {
    if (sel.value === "__nova") {
      estado.carteira = null;
      sessionStorage.removeItem("guri.carteira");
      desenhar("nova");
      return;
    }
    sessionStorage.setItem("guri.carteira", sel.value);
    estado.carteira = estado.eu.carteiras.find((c) => c.id === sel.value);
    desenhar(abaAtual);
  });
  const btnSair = el("button", { type: "button", class: "fino" }, "Sair");
  btnSair.addEventListener("click", () => sair());
  const abas = el("nav", { class: "abas", "aria-label": "Seções" },
    ABAS.map(([id, rotulo]) => el("a", { href: `#/${id}`, "aria-current": id === abaAtual ? "page" : undefined }, rotulo)));
  return el("header", { class: "topo" },
    el("div", { class: "topo-linha" },
      el("div", { class: "logo" }, el("img", { src: "img/guri.svg", alt: "" }), el("span", { class: "logo-nome" }, "Investimento dos Guri")),
      estado.eu.carteiras.length ? sel : null,
      el("div", { class: "espaco" }),
      el("span", { class: "usuario", title: estado.eu.email }, estado.eu.email),
      btnSair),
    estado.carteira ? abas : null);
}

async function desenhar(aba) {
  const id = aba || (location.hash.replace("#/", "") || "painel");
  const conteudo = el("main", { id: "conteudo" });
  raiz.classList.toggle("com-menu", Boolean(estado.carteira)); // no computador, as seções viram menu lateral
  limpar(raiz).append(topo(id), conteudo,
    el("footer", { class: "rodape" }, "Investimento dos Guri · informação e cálculo para sua decisão, não recomendação. ",
      "Estimativas usam as premissas indicadas em cada tela."));
  if (id === "nova" || !estado.carteira) {
    conteudo.append(telaSemCarteira());
    return;
  }
  const entrada = ABAS.find((a) => a[0] === id) || ABAS[0];
  conteudo.append(el("div", { class: "carregando" }, "Carregando…"));
  try {
    const no = await entrada[2]({ carteira: estado.carteira, eu: estado.eu, recarregar: carregar });
    limpar(conteudo).append(no);
  } catch (e) {
    limpar(conteudo).append(caixa("erro", e.message || String(e)));
  }
}

async function carregar() {
  estado.eu = await api.eu();
  const salvo = sessionStorage.getItem("guri.carteira");
  estado.carteira = estado.eu.carteiras.find((c) => c.id === salvo) || estado.eu.carteiras[0] || null;
  await desenhar();
}

window.addEventListener("hashchange", () => estado.eu && desenhar());

let mensagemPendente = null;

aoMudarSessao(async (usuario) => {
  esquecerPainel(); // nada da sessão anterior fica guardado na aba
  if (!usuario) {
    estado.eu = null;
    sessionStorage.removeItem("guri.carteira");
    telaEntrada(mensagemPendente);
    mensagemPendente = null;
    return;
  }
  reiniciarRelogio();
  try {
    await carregar();
  } catch (e) {
    if (e.status === 403 || e.status === 401) {
      mensagemPendente = e.message;
      await sair();
    } else {
      limpar(raiz).append(el("main", {}, caixa("erro", "Não foi possível carregar: " + e.message)));
    }
  }
});
