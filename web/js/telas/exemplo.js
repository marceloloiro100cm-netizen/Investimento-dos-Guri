// UX02: carteira de exemplo, com dados fictícios, para ver o app funcionando antes de lançar os seus.
// UX03: depois de criar a carteira, "o que você quer fazer primeiro?" leva ao caminho certo.
import { api } from "../api.js";
import { dadosDeExemplo, NOME_EXEMPLO } from "../dados_exemplo.js";
import { el, ocupado } from "../ui.js";
import { iniciarTour } from "../tour.js";

export { dadosDeExemplo, NOME_EXEMPLO };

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

export function blocoExemplo(aoCriar, { aoAbrirLocal = null, permitirNoServidor = false } = {}) {
  const acoes = [];
  if (aoAbrirLocal) {
    const bLocal = el("button", { type: "button" }, "Explorar demonstração local (sem gravar)");
    bLocal.addEventListener("click", () => ocupado(bLocal, aoAbrirLocal));
    acoes.push(bLocal);
  }
  if (permitirNoServidor) {
    const b = el("button", { type: "button", class: "secundario" }, "Criar carteira de exemplo");
    b.addEventListener("click", () => ocupado(b, async () => aoCriar(await criarCarteiraDeExemplo())));
    acoes.push(b);
  }
  return el("div", { class: "cartao" }, el("h2", {}, "Quer ver como fica antes?"),
    el("p", { class: "suave" }, "Explore a demonstração local com operações, proventos e renda fixa inventados, ",
      "100% no navegador e sem gravar nada no servidor de produção."),
    el("div", { class: "acoes" }, acoes));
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
