// Ajudantes de tela. Todo texto entra por textContent ou atributos: nada de HTML montado com dados.

export function el(tag, attrs = {}, ...filhos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs || {})) {
    if (v === undefined || v === null || v === false) continue;
    if (k === "class") e.className = v;
    else if (k.startsWith("on") && typeof v === "function") e.addEventListener(k.slice(2), v);
    else if (k === "dados") Object.assign(e.dataset, v);
    else if (k === "valor") e.value = v;
    else if (v === true) e.setAttribute(k, "");
    else e.setAttribute(k, String(v));
  }
  for (const f of filhos.flat(Infinity)) {
    if (f === null || f === undefined || f === false) continue;
    e.append(f instanceof Node ? f : document.createTextNode(String(f)));
  }
  return e;
}

export function limpar(no) {
  no.replaceChildren();
  return no;
}

// Troca o conteúdo do nó. Como em el(): listas são expandidas e null, undefined e false são ignorados
// (o append do DOM escreveria "null" ou "[object HTMLLIElement]" na tela).
export function trocar(no, ...filhos) {
  no.replaceChildren(...filhos.flat(Infinity).filter((f) => f !== null && f !== undefined && f !== false));
  return no;
}

const moeda = new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" });
const numero = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 8 });
const porc = new Intl.NumberFormat("pt-BR", { style: "percent", minimumFractionDigits: 2, maximumFractionDigits: 2 });

export const fmt = {
  brl: (v) => (v === null || v === undefined || v === "" ? "" : moeda.format(Number(v))),
  num: (v) => (v === null || v === undefined || v === "" ? "" : numero.format(Number(v))),
  pct: (v) => porc.format(Number(v || 0)),
  data: (iso) => {
    if (!iso) return "";
    const [a, m, d] = String(iso).slice(0, 10).split("-");
    return d ? `${d}/${m}/${a}` : String(iso);
  },
  mes: (iso) => {
    const nomes = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
    const [a, m] = String(iso).split("-");
    return `${nomes[Number(m) - 1] || m}/${String(a).slice(2)}`;
  },
  quando: (seg) => new Date(Number(seg) * 1000).toLocaleString("pt-BR"),
};

// Valor em reais dentro de um texto: fica borrado quando a pessoa pede "Ocultar valores" (UX10).
// Células numéricas de tabela e os números grandes dos cartões são borrados pelo CSS.
export function dinheiro(v) {
  return el("span", { class: "sensivel" }, fmt.brl(v));
}

const OCULTAR = "guri.ocultar-valores";
export function valoresOcultos() {
  return sessionStorage.getItem(OCULTAR) === "1";
}
export function ocultarValores(sim) {
  if (sim) sessionStorage.setItem(OCULTAR, "1");
  else sessionStorage.removeItem(OCULTAR);
  document.body.classList.toggle("valores-ocultos", sim);
}

// Mensagem da validação do servidor (em inglês, do pydantic) traduzida para mostrar junto ao campo (UX39).
export function mensagemDeCampo(msg) {
  const t = String(msg || "");
  const limite = (re, texto) => {
    const m = t.match(re);
    return m ? `${texto} ${String(m[1]).replace(".", ",")}.` : null;
  };
  return limite(/greater than or equal to ([\d.e+-]+)/i, "Use um valor a partir de")
    || limite(/greater than ([\d.e+-]+)/i, "Use um valor maior que")
    || limite(/less than or equal to ([\d.e+-]+)/i, "Use no máximo")
    || limite(/less than ([\d.e+-]+)/i, "Use um valor menor que")
    || (/required/i.test(t) ? "Preencha este campo."
      : /date/i.test(t) ? "Data não reconhecida."
        : /number|integer|float/i.test(t) ? "Número não reconhecido. Use, por exemplo, 1.234,56 ou 12,5."
          : "Valor não aceito. Confira este campo.");
}

export const CLASSES = { acao: "Ação", etf: "ETF", fii: "FII/Fiagro", bdr: "BDR" };
export const TIPOS_MOV = { C: "Compra", V: "Venda", B: "Bonificação/desdobro", D: "Desdobramento (fator)", G: "Grupamento (fator)" };
export const TIPOS_PROV = { dividendo: "Dividendo", jcp: "JCP", rendimento_fii: "Rendimento FII", cupom: "Cupom", amortizacao: "Amortização", restituicao_capital: "Devolução de capital", vencimento: "Vencimento" };
export const TIPOS_RF = { pos: "Pós (% CDI)", pre: "Prefixado", ipca: "IPCA+" };
export const PAPEIS = { dono: "Dono", editor: "Editor", leitor: "Leitor" };

export function avisar(texto, tipo = "info", ms = 5000) {
  const caixa = document.getElementById("avisos");
  const a = el("div", { class: `aviso ${tipo}` }, texto);
  caixa.append(a);
  setTimeout(() => a.remove(), ms);
}

export function caixa(tipo, ...conteudo) {
  return el("div", { class: `aviso ${tipo}` }, ...conteudo);
}

// chave (opcional): dá a cada linha um data-id, para a tela voltar a ela depois de editar (UX14).
export function tabela(colunas, linhas, { vazio = "Nada por aqui ainda.", chave } = {}) {
  if (!linhas.length) return el("p", { class: "vazio" }, vazio);
  const cab = el("tr", {}, colunas.map((c) => el("th", { class: c.num ? "num" : undefined, scope: "col" }, c.titulo)));
  const corpo = linhas.map((l) => el("tr", { dados: chave ? { id: chave(l) } : undefined }, colunas.map((c) => {
    const v = c.valor(l);
    return el("td", { class: c.num ? "num" : undefined }, v instanceof Node ? v : (v ?? ""));
  })));
  return el("div", { class: "tabela-rolagem" }, el("table", {}, el("thead", {}, cab), el("tbody", {}, corpo)));
}

export function campo(rotulo, entrada) {
  return el("div", {}, el("label", {}, rotulo, entrada));
}

export function seletor(opcoes, valor, attrs = {}) {
  return el("select", attrs, Object.entries(opcoes).map(([k, v]) => el("option", { value: k, selected: k === valor }, v)));
}

// Número digitado do jeito brasileiro (UX12): "1.234,56", "12,5", "R$ 10", "15%" e também "12.5".
// Com vírgula, os pontos são de milhar; sem vírgula, "1.234" e "1.234.567" são milhar e "12.5" é decimal.
// Vazio dá null; o que não é número dá NaN.
export function lerNumero(texto) {
  let t = String(texto ?? "").replace(/R\$|%|\s/g, "");
  if (!t) return null;
  if (t.includes(",")) t = t.replace(/\./g, "").replace(",", ".");
  else if (/^-?\d{1,3}(\.\d{3})+$/.test(t)) t = t.replace(/\./g, "");
  return /^-?\d*\.?\d+$/.test(t) ? Number(t) : NaN;
}

// Mostra um número no campo com vírgula decimal.
export function numeroNoCampo(v) {
  return v === null || v === undefined || v === "" ? "" : String(v).replace(".", ",");
}

// Campo de número que aceita vírgula e colar valores formatados.
export function entradaDecimal(nome, attrs = {}) {
  const { valor, ...resto } = attrs;
  return el("input", { type: "text", inputmode: "decimal", autocomplete: "off", name: nome, dados: { numero: "1" },
    valor: numeroNoCampo(valor), ...resto });
}

// Formulário com alteração não salva (UX16): a tela registra aqui como saber se há algo a perder.
let formularioSujo = null;
export function marcarFormulario(fn) {
  formularioSujo = fn;
}
export function haAlteracaoNaoSalva() {
  return Boolean(formularioSujo && formularioSujo());
}
// Pergunta antes de sair de um formulário com alteração; true quando pode seguir.
export async function podeSair() {
  if (!haAlteracaoNaoSalva()) return true;
  const ok = await confirmar("O que você digitou neste formulário ainda não foi salvo e será perdido.",
    { titulo: "Sair sem salvar?", botao: "Descartar e sair", perigo: true });
  if (ok) formularioSujo = null;
  return ok;
}

export async function ocupado(botao, fn) {
  const texto = botao.textContent;
  botao.disabled = true;
  botao.textContent = "Aguarde…";
  try {
    return await fn();
  } catch (e) {
    avisar(e.message || String(e), "erro", 8000);
    return undefined;
  } finally {
    botao.disabled = false;
    botao.textContent = texto;
  }
}

// Rolagem "smooth" só para quem não pediu menos movimento (UX52).
export function rolagem() {
  return window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth";
}

export function baixar(blob, nome) {
  const url = URL.createObjectURL(blob);
  const a = el("a", { href: url, download: nome });
  document.body.append(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}

// "Hoje" em Brasília (AAAA-MM-DD), mesmo com o celular em outro fuso ou depois das 21h.
// toISOString() daria a data em UTC, que vira o dia seguinte às 21h.
const FORMATO_DIA_BR = new Intl.DateTimeFormat("en-CA", { timeZone: "America/Sao_Paulo", year: "numeric", month: "2-digit", day: "2-digit" });
export function hojeIso(quando = new Date()) {
  return FORMATO_DIA_BR.format(quando);
}

// Confirmação em <dialog> (no lugar do confirm() do navegador): acessível, com o visual do app,
// e "Cancelar" com o foco por padrão. Responde true ou false.
export function confirmar(mensagem, { titulo = "Confirme", botao = "Confirmar", perigo = false } = {}) {
  return new Promise((resolve) => {
    const sim = el("button", { type: "button", class: perigo ? "perigo" : undefined }, botao);
    const nao = el("button", { type: "button", class: "secundario" }, "Cancelar");
    const dlg = el("dialog", { class: "dialogo dialogo-curto", role: "alertdialog", "aria-label": titulo },
      el("div", { class: "dialogo-cab" }, el("h2", {}, titulo)),
      el("div", { class: "dialogo-corpo" }, el("p", {}, mensagem)),
      el("div", { class: "dialogo-pe" }, el("div", { class: "espaco" }), nao, sim));
    let resposta = false;
    sim.addEventListener("click", () => { resposta = true; dlg.close(); });
    nao.addEventListener("click", () => dlg.close());
    const origem = document.activeElement;
    dlg.addEventListener("close", () => { dlg.remove(); if (origem && origem.isConnected) origem.focus(); resolve(resposta); });
    document.body.append(dlg);
    dlg.showModal();
    nao.focus();
  });
}

// Ações sensíveis pedem login recente. O Google abre no toque do botão deste diálogo, e não depois
// de uma chamada à API: Safari e navegadores de celular bloqueiam popup aberto fora do toque.
export function confirmarIdentidade(acao) {
  return new Promise((resolve, reject) => {
    const erro = el("p", { class: "erro-campo", role: "alert", hidden: true });
    const sim = el("button", { type: "button" }, "Confirmar com o Google");
    const nao = el("button", { type: "button", class: "secundario" }, "Cancelar");
    const dlg = el("dialog", { class: "dialogo dialogo-curto", "aria-label": "Confirme que é você" },
      el("div", { class: "dialogo-cab" }, el("h2", {}, "Confirme que é você")),
      el("div", { class: "dialogo-corpo" },
        el("p", {}, "Por segurança, esta ação pede que você entre de novo com a sua conta Google. A confirmação vale por 10 minutos."),
        erro),
      el("div", { class: "dialogo-pe" }, el("div", { class: "espaco" }), nao, sim));
    let feito = false;
    sim.addEventListener("click", () => {
      sim.disabled = true;
      erro.hidden = true;
      acao().then(() => { feito = true; dlg.close(); }).catch((e) => {
        sim.disabled = false;
        erro.textContent = e && e.code === "auth/popup-closed-by-user"
          ? "A janela do Google foi fechada antes de terminar. Toque em confirmar de novo."
          : `Não deu certo: ${(e && e.message) || e}`;
        erro.hidden = false;
      });
    });
    nao.addEventListener("click", () => dlg.close());
    dlg.addEventListener("close", () => {
      dlg.remove();
      if (feito) resolve();
      else reject(new Error("Ação cancelada: a confirmação da conta Google não foi feita."));
    });
    document.body.append(dlg);
    dlg.showModal();
    sim.focus();
  });
}

// UX54: enquanto a tela carrega, a forma dela (cartões e linhas cinza), não só a palavra "Carregando".
// O texto continua lá para o leitor de tela.
export function esqueleto(texto = "Carregando…") {
  const linha = (w) => {
    const e = el("span", { class: "esq-linha" });
    e.style.width = `${w}%`;
    return e;
  };
  const cartao = (...ws) => el("div", { class: "cartao esq-cartao" }, ws.map(linha));
  return el("div", { class: "esqueleto", "aria-busy": "true" },
    el("p", { class: "so-leitor", role: "status" }, texto),
    el("span", { class: "esq-titulo" }),
    el("div", { class: "grade grade-4" }, cartao(60, 80), cartao(55, 70), cartao(65, 75), cartao(50, 85)),
    cartao(35, 100, 92, 96, 70));
}

// UX60: "Como usar esta tela", fechado por padrão, logo abaixo do título.
export function ajudaDaTela(itens, termos = []) {
  return el("details", { class: "ajuda-tela" }, el("summary", {}, "Como usar esta tela"),
    el("ul", {}, itens.map((t) => el("li", {}, t))),
    termos.length ? el("p", { class: "pequeno" }, "Termos: ",
      termos.map(([id, rotulo], k) => [k ? " · " : "", el("a", { href: `glossario.html#${id}` }, rotulo)]),
      " · ", el("a", { href: "ajuda.html" }, "Central de ajuda")) : null);
}
