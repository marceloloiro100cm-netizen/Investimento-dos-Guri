// Casca do app: login, escolha de carteira, abas e saída por inatividade.
import { api, esquecerPainel } from "./api.js";
import { CONFIG } from "./config.js";
import { controleDeResposta } from "./rede.js";
import { ativarDemoLocal, desativarDemoLocal, emDemoLocal } from "./demo_local.js";
import { aoMudarSessao, entrar, sair } from "./sessao.js";

// S20: Sair corta o token no servidor antes de sair do navegador. Sem rede, o token vence sozinho.
async function encerrar() {
  try {
    await api.encerrarSessao();
  } catch { /* segue saindo */ }
  await sair();
}
import { avisar, caixa, el, esqueleto, haAlteracaoNaoSalva, limpar, marcarFormulario, ocultarValores, podeSair, valoresOcultos } from "./ui.js";
import { blocoExemplo, telaComecar } from "./telas/exemplo.js";
import { telaAssessoria } from "./telas/assessoria.js";
import { telaAtivo } from "./telas/ativo.js";
import { telaCalculadoras } from "./telas/calculadoras.js";
import { telaCarteira } from "./telas/carteira.js";
import { telaExploracao } from "./telas/exploracao.js";
import { telaImportar } from "./telas/importar.js";
import { telaImpostos } from "./telas/impostos.js";
import { telaLancamentos } from "./telas/lancamentos.js";
import { telaPainel } from "./telas/painel.js";
import { telaPatrimonio } from "./telas/patrimonio.js";
import { telaProventos } from "./telas/proventos.js";

const raiz = document.getElementById("app");
const estado = { eu: null, carteira: null };
const controleAba = controleDeResposta();
let avisoOffline = null;

function atualizarOffline() {
  const semRede = typeof navigator !== "undefined" && navigator.onLine === false;
  if (semRede && !avisoOffline) {
    avisoOffline = el("div", { class: "aviso alerta", role: "status", "aria-live": "polite" },
      "Sem conexão com a internet. Algumas ações precisam de rede para continuar.");
    document.getElementById("avisos")?.prepend(avisoOffline);
  } else if (!semRede && avisoOffline) {
    avisoOffline.remove();
    avisoOffline = null;
  }
}
window.addEventListener("offline", atualizarOffline);
window.addEventListener("online", atualizarOffline);

const ABAS = [
  ["painel", "Painel", telaPainel],
  ["assessoria", "Assessoria", telaAssessoria],
  ["importar", "Importar", telaImportar],
  ["lancamentos", "Lançamentos", telaLancamentos],
  ["impostos", "Impostos", telaImpostos],
  ["proventos", "Proventos", telaProventos],
  ["calculadoras", "Calculadoras", telaCalculadoras],
  ["exploracao", "Exploração", telaExploracao],
  ["patrimonio", "Patrimônio", telaPatrimonio],
  ["carteira", "Carteira", telaCarteira],
];

// --- inatividade ---------------------------------------------------------------
let relogio;
let relogioAviso;
let avisoSessao = null;
const AVISO_ANTES_MS = 2 * 60 * 1000; // UX57: avisa 2 minutos antes de encerrar

function tirarAvisoSessao() {
  if (avisoSessao) avisoSessao.remove();
  avisoSessao = null;
}

function mostrarAvisoSessao() {
  tirarAvisoSessao();
  const continuar = el("button", { type: "button", class: "fino" }, "Continuar conectado");
  avisoSessao = el("div", { class: "aviso alerta", role: "alert" },
    "Sua sessão termina em 2 minutos por falta de uso. O que não foi salvo será perdido. ", continuar);
  continuar.addEventListener("click", reiniciarRelogio); // o clique já conta como uso
  document.getElementById("avisos").append(avisoSessao);
}

function reiniciarRelogio() {
  clearTimeout(relogio);
  clearTimeout(relogioAviso);
  tirarAvisoSessao();
  if (!estado.eu) return;
  const total = (CONFIG.inatividadeMinutos || 20) * 60 * 1000;
  if (total > AVISO_ANTES_MS * 2) relogioAviso = setTimeout(mostrarAvisoSessao, total - AVISO_ANTES_MS);
  relogio = setTimeout(async () => {
    tirarAvisoSessao();
    marcarFormulario(null);
    await encerrar();
    avisar("Sessão encerrada por inatividade.", "info", 8000);
  }, total);
}
["click", "keydown", "touchstart", "scroll"].forEach((ev) => window.addEventListener(ev, reiniciarRelogio, { passive: true }));

// --- telas ----------------------------------------------------------------------
function telaManutencao(detalhe = {}) {
  const mensagem = detalhe.mensagem || "Sistema em manutenção programada. Seus dados estão seguros; tente de novo em alguns minutos.";
  const botao = el("button", { type: "button" }, "Tentar de novo");
  botao.addEventListener("click", async () => {
    botao.disabled = true;
    try {
      const st = await api.estado();
      if (st && st.manutencao) {
        telaManutencao(st);
        return;
      }
      location.reload();
    } finally {
      botao.disabled = false;
    }
  });
  raiz.classList.remove("com-menu");
  limpar(raiz).append(el("div", { class: "entrada" }, el("div", { class: "cartao", role: "status" },
    el("img", { src: "img/guri.svg", alt: "" }),
    el("h1", {}, "Investimento dos Guri"),
    el("h2", {}, "Sistema em manutenção"),
    el("p", {}, mensagem),
    detalhe.previsao ? el("p", { class: "suave" }, `Previsão de retorno: ${detalhe.previsao}`) : null,
    el("p", { class: "pequeno" }, "Nenhum dado foi alterado ou apagado. Assim que a manutenção terminar, o acesso volta ao normal."),
    el("div", { class: "acoes" }, botao),
  )));
}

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
  const btnDemo = el("button", { type: "button", class: "secundario" }, "Explorar demonstração local (sem login)");
  btnDemo.addEventListener("click", async () => {
    ativarDemoLocal();
    esquecerPainel();
    history.replaceState(null, "", "#/painel");
    await carregar();
    avisar("Modo demonstração local ativado: dados fictícios, nada é gravado no servidor.", "info", 7000);
  });
  raiz.classList.remove("com-menu");
  limpar(raiz).append(el("div", { class: "entrada" }, el("div", { class: "cartao" },
    el("img", { src: "img/guri.svg", alt: "" }),
    el("h1", {}, "Investimento dos Guri"),
    el("p", { class: "suave" }, "Carteira, impostos e proventos da família, num só lugar."),
    el("p", { class: "pequeno" }, "Para quem investe na bolsa e em renda fixa e quer o preço médio, o DARF do mês e os proventos ",
      "calculados sem planilha, e para quem da família ajuda a acompanhar."),
    mensagem ? caixa("erro", mensagem) : null,
    el("div", { class: "acoes" }, botao, btnDemo),
    el("h2", { class: "pequeno" }, "Como começar"),
    el("ol", { class: "como-comecar" },
      el("li", {}, "Peça ao administrador da família que libere o seu e-mail do Google."),
      el("li", {}, "Entre com esse e-mail e crie a sua carteira."),
      el("li", {}, "Importe o extrato da B3 ou lance as operações à mão: o painel e os impostos se montam sozinhos.")),
    el("ul", {},
      el("li", {}, "Acesso só por convite."),
      el("li", {}, "Dados financeiros cifrados no servidor."),
      el("li", {}, "A sessão termina ao fechar a aba ou após inatividade.")),
    el("p", { class: "pequeno" }, el("a", { href: "privacidade.html" }, "Como seus dados são tratados")),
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
      history.replaceState(null, "", "#/comecar"); // UX03: pergunta por onde começar
      await carregar();
    } catch (e) {
      avisar(e.message, "erro");
    } finally {
      botao.disabled = false;
    }
  });
  const ambienteLocal = typeof location !== "undefined" && /^(127\.0\.0\.1|localhost)$/.test(location.hostname);
  const permitirNoServidor = CONFIG.permitirExemploNoServidor ?? ambienteLocal;
  const abrirDemoLocal = async () => {
    ativarDemoLocal();
    esquecerPainel();
    history.replaceState(null, "", "#/painel");
    await carregar();
    avisar("Modo demonstração local ativado: dados fictícios, nada é gravado no servidor.", "info", 7000);
  };
  return el("div", {}, form, blocoExemplo(async (c) => {
    sessionStorage.setItem("guri.carteira", c.id);
    history.replaceState(null, "", "#/painel");
    await carregar();
    avisar("Carteira de exemplo criada, com dados fictícios.", "ok", 6000);
  }, { aoAbrirLocal: abrirDemoLocal, permitirNoServidor }));
}

function topo(abaAtual) {
  const sel = el("select", { "aria-label": "Carteira" },
    estado.eu.carteiras.map((c) => el("option", { value: c.id, selected: c.id === estado.carteira?.id }, c.nome)),
    el("option", { value: "__nova" }, "+ Nova carteira"));
  sel.addEventListener("change", async () => {
    if (!(await podeSair())) {
      sel.value = estado.carteira?.id || "";
      return;
    }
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
  const btnSair = el("button", { type: "button", class: "fino" }, emDemoLocal() ? "Sair da demo" : "Sair");
  const btnOcultar = el("button", { type: "button", class: "fino secundario", "aria-pressed": String(valoresOcultos()),
    title: "Borra os valores em reais na tela, para usar perto de outras pessoas" }, "Ocultar valores");
  btnOcultar.addEventListener("click", () => {
    const sim = !valoresOcultos();
    ocultarValores(sim);
    btnOcultar.setAttribute("aria-pressed", String(sim));
  });
  btnSair.addEventListener("click", () => {
    if (emDemoLocal()) {
      desativarDemoLocal();
      esquecerPainel();
      estado.eu = null;
      estado.carteira = null;
      telaEntrada("Você saiu do modo demonstração local.");
      return;
    }
    encerrar();
  });
  const abas = el("nav", { class: "abas", "aria-label": "Seções" },
    ABAS.map(([id, rotulo]) => el("a", { href: `#/${id}`, "aria-current": id === abaAtual ? "page" : undefined }, rotulo)));
  return el("header", { class: "topo" },
    el("div", { class: "topo-linha" },
      el("div", { class: "logo" }, el("img", { src: "img/guri.svg", alt: "" }), el("span", { class: "logo-nome" }, "Investimento dos Guri")),
      estado.eu.carteiras.length ? sel : null,
      el("div", { class: "espaco" }),
      el("span", { class: "usuario", title: estado.eu.email }, estado.eu.email),
      estado.carteira ? btnOcultar : null,
      btnSair),
    estado.carteira ? abas : null);
}

async function desenhar(aba) {
  const atual = controleAba.iniciar();
  const id = aba || (location.hash.replace("#/", "") || "painel");
  estado.aba = id;
  marcarFormulario(null); // cada tela registra o próprio formulário
  const conteudo = el("main", { id: "conteudo" });
  raiz.classList.toggle("com-menu", Boolean(estado.carteira)); // no computador, as seções viram menu lateral
  const faixaDemo = emDemoLocal()
    ? caixa("info", "Modo demonstração local · dados fictícios · nada é gravado no servidor de produção.")
    : null;
  limpar(raiz).append(topo(id), faixaDemo, conteudo,
    el("footer", { class: "rodape" }, "Investimento dos Guri · informação e cálculo para sua decisão, não recomendação. ",
      "Estimativas usam as premissas indicadas em cada tela. ", el("a", { href: "ajuda.html" }, "Ajuda"), " · ",
      el("a", { href: "glossario.html" }, "Glossário"), " · ",
      el("a", { href: "privacidade.html" }, "Privacidade")));
  if (id === "nova" || !estado.carteira) {
    conteudo.append(telaSemCarteira());
    return;
  }
  if (id === "comecar") {
    conteudo.append(telaComecar());
    return;
  }
  if (id.startsWith("ativo/")) {
    const ticker = decodeURIComponent(id.slice("ativo/".length)).trim().toUpperCase();
    conteudo.append(esqueleto());
    try {
      const no = await telaAtivo({ carteira: estado.carteira, eu: estado.eu, ticker });
      limpar(conteudo).append(no);
    } catch (e) {
      const denovo = el("button", { type: "button", class: "fino" }, "Tentar de novo");
      denovo.addEventListener("click", () => desenhar(id));
      limpar(conteudo).append(caixa("erro", e.message || String(e), " ", e.status === 403 ? null : denovo));
    }
    return;
  }
  const entrada = ABAS.find((a) => a[0] === id) || ABAS[0];
  conteudo.append(esqueleto());
  try {
    const no = await entrada[2]({ carteira: estado.carteira, eu: estado.eu, recarregar: carregar });
    if (!atual()) return; // resposta obsoleta descartada ao trocar de aba/carteira
    limpar(conteudo).append(no);
  } catch (e) {
    if (!atual()) return;
    const denovo = el("button", { type: "button", class: "fino" }, "Tentar de novo");
    denovo.addEventListener("click", () => desenhar(id));
    limpar(conteudo).append(caixa("erro", e.message || String(e), " ", e.status === 403 ? null : denovo));
  }
}

async function carregar() {
  estado.eu = await api.eu();
  const salvo = sessionStorage.getItem("guri.carteira");
  estado.carteira = estado.eu.carteiras.find((c) => c.id === salvo) || estado.eu.carteiras[0] || null;
  await desenhar();
}

// UX16: trocar de seção com formulário não salvo pergunta antes; "Cancelar" volta o endereço.
window.addEventListener("hashchange", async () => {
  if (!estado.eu) return;
  if (haAlteracaoNaoSalva()) {
    const destino = location.hash;
    history.replaceState(null, "", `#/${estado.aba || "painel"}`);
    if (!(await podeSair())) return;
    history.pushState(null, "", destino);
  }
  desenhar();
});
window.addEventListener("beforeunload", (ev) => {
  if (haAlteracaoNaoSalva()) ev.preventDefault();
});

let mensagemPendente = null;
window.addEventListener("guri:sessao-encerrada", async (ev) => {
  if (!estado.eu) return; // já saindo
  mensagemPendente = ev.detail || "Sua sessão expirou; entre de novo.";
  await sair();
});
window.addEventListener("guri:manutencao", (ev) => {
  telaManutencao(ev.detail || {});
});

ocultarValores(valoresOcultos()); // a escolha vale para a aba inteira (UX10)

aoMudarSessao(async (usuario) => {
  esquecerPainel(); // nada da sessão anterior fica guardado na aba
  const st = await api.estado();
  if (st && st.manutencao) {
    telaManutencao(st);
    return;
  }
  if (!usuario) {
    estado.eu = null;
    ocultarValores(false);
    reiniciarRelogio(); // sem ninguém logado, só desarma os relógios
    sessionStorage.removeItem("guri.carteira");
    telaEntrada(mensagemPendente);
    mensagemPendente = null;
    return;
  }
  try {
    await carregar();
    reiniciarRelogio(); // depois de carregar: o relógio só conta com alguém logado (estado.eu)
  } catch (e) {
    if (e.status === 403 || e.status === 401) {
      mensagemPendente = e.message;
      await sair();
    } else {
      limpar(raiz).append(el("main", {}, caixa("erro", "Não foi possível carregar: " + e.message)));
    }
  }
});
