// UX02: carteira de exemplo, com dados fictícios, para ver o app funcionando antes de lançar os seus.
// UX03: depois de criar a carteira, "o que você quer fazer primeiro?" leva ao caminho certo.
import { api } from "../api.js";
import { el, hojeIso, ocupado } from "../ui.js";
import { iniciarTour } from "../tour.js";

export const NOME_EXEMPLO = "Exemplo (dados fictícios)";

// "AAAA-MM-DD" a n dias de hoje (negativo: no passado).
function dia(n, hoje) {
  const d = new Date(`${hoje}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

// Dados inventados, com datas relativas a hoje: uma venda com lucro há pouco mais de um mês (gera DARF),
// proventos recebidos e um a receber, e duas aplicações de renda fixa.
export function dadosDeExemplo(hoje = hojeIso()) {
  return {
    movimentacoes: [
      { data: dia(-420, hoje), ticker: "ABCD3", classe: "acao", tipo: "C", qtd: 400, preco: 21.5, custos: 4.9 },
      { data: dia(-300, hoje), ticker: "EFGH4", classe: "acao", tipo: "C", qtd: 300, preco: 34.2, custos: 4.9 },
      { data: dia(-250, hoje), ticker: "IMOB11", classe: "fii", tipo: "C", qtd: 120, preco: 98.4, custos: 0 },
      { data: dia(-200, hoje), ticker: "INDX11", classe: "etf", tipo: "C", qtd: 150, preco: 118.0, custos: 0 },
      { data: dia(-35, hoje), ticker: "ABCD3", classe: "acao", tipo: "V", qtd: 400, preco: 58.0, custos: 4.9 },
    ],
    proventos: [
      { ticker: "EFGH4", tipo: "dividendo", data_pagamento: dia(-150, hoje), valor_por_cota: 0.82, qtd: 300, confirmado: true },
      { ticker: "EFGH4", tipo: "jcp", data_pagamento: dia(-60, hoje), valor_por_cota: 0.41, qtd: 300, confirmado: true },
      ...[-180, -150, -120, -90, -60, -30].map((n) => ({
        ticker: "IMOB11", tipo: "rendimento_fii", data_pagamento: dia(n, hoje), valor_por_cota: 0.78, qtd: 120, confirmado: true,
      })),
      { ticker: "IMOB11", tipo: "rendimento_fii", data_pagamento: dia(12, hoje), valor_por_cota: 0.8, qtd: 120 },
    ],
    aplicacoes: [
      { nome: "CDB liquidez diária", emissor: "Banco Exemplo", tipo: "pos", pct_cdi: 100, valor: 15000, inicio: dia(-365, hoje), vencimento: dia(730, hoje) },
      { nome: "LCA 2 anos", emissor: "Banco Fictício", tipo: "pos", pct_cdi: 92, valor: 10000, inicio: dia(-180, hoje), vencimento: dia(550, hoje), isento: true },
    ],
    classes: { ABCD3: "acao", EFGH4: "acao", IMOB11: "fii", INDX11: "etf" },
  };
}

async function sha256(texto) {
  const bytes = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(texto));
  return [...new Uint8Array(bytes)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

export async function criarCarteiraDeExemplo() {
  const c = await api.criarCarteira(NOME_EXEMPLO);
  await api.confirmar(c.id, {
    nome_arquivo: "exemplo-ficticio", hash: await sha256(`guri-exemplo:${c.id}`), formato: "exemplo", ...dadosDeExemplo(),
  });
  return c;
}

export function blocoExemplo(aoCriar) {
  const b = el("button", { type: "button", class: "secundario" }, "Criar carteira de exemplo");
  b.addEventListener("click", () => ocupado(b, async () => aoCriar(await criarCarteiraDeExemplo())));
  return el("div", { class: "cartao" }, el("h2", {}, "Quer ver como fica antes?"),
    el("p", { class: "suave" }, `Cria a carteira "${NOME_EXEMPLO}" com operações, proventos e renda fixa inventados, `,
      "para explorar o painel, os impostos e os proventos. Ela não se mistura com as suas e pode ser apagada na aba Carteira."),
    el("div", { class: "acoes" }, b));
}

const CAMINHOS = [
  ["b3", "Tenho o extrato da B3", "Importar o extrato de Negociação e o de Movimentação.", "#/importar"],
  ["nota", "Tenho notas de corretagem", "Importar os PDFs das notas, com os custos de cada operação.", "#/importar"],
  ["banco", "Uso outro banco ou corretora", "Importar a planilha do banco e dizer qual coluna é qual.", "#/importar"],
  [null, "Tenho poucas operações ou só renda fixa", "Lançar à mão, uma por uma.", "#/lancamentos"],
  [null, "Ainda não invisto: quero simular", "Ver como dividir um valor na Assessoria.", "#/assessoria"],
];

export function telaComecar() {
  const tour = el("button", { type: "button", class: "secundario" }, "Fazer um tour pelo app");
  tour.addEventListener("click", iniciarTour);
  return el("div", {}, el("h1", {}, "Carteira criada"),
    el("div", { class: "cartao" }, el("h2", {}, "O que você quer fazer primeiro?"),
      el("p", { class: "suave" }, "Escolha o caminho que mais parece com a sua situação. Dá para fazer os outros depois."),
      el("ul", { class: "caminhos" }, CAMINHOS.map(([origem, titulo, texto, href]) => {
        const a = el("a", { href, class: "caminho" }, el("strong", {}, titulo), el("span", { class: "suave pequeno" }, texto));
        if (origem) a.addEventListener("click", () => sessionStorage.setItem("guri.origem", origem));
        return el("li", {}, a);
      })),
      el("div", { class: "acoes" }, tour, el("a", { href: "#/painel", class: "botao secundario" }, "Pular e ir para o painel"))));
}
