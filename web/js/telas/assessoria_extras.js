// Partes da Assessoria que não mexem no cálculo: modo guiado (UX19), modo simples (UX20)
// e a comparação da sugestão com a carteira de verdade (UX22).
import { dinheiro, el, fmt } from "../ui.js";

const CHAVE_GUIADO = "guri.assessoria.guiado";
const CHAVE_MODO = "guri.assessoria.modo";

// UX19: uma pergunta por vez, com Voltar e Próxima. "Ver todas" mostra o formulário inteiro.
export function perguntasGuiadas(entrada) {
  const perguntas = [...entrada.querySelectorAll(":scope > .pergunta")];
  let k = 0;
  let guiado = sessionStorage.getItem(CHAVE_GUIADO) !== "0";
  const contador = el("span", { class: "suave pequeno", "aria-live": "polite" });
  const voltar = el("button", { type: "button", class: "secundario" }, "Voltar");
  const proxima = el("button", { type: "button" }, "Próxima");
  const alternar = el("button", { type: "button", class: "link" });
  const passos = el("div", { class: "guiado-nav" }, contador, el("div", { class: "espaco" }), voltar, proxima);
  const barra = el("div", { class: "guiado" }, passos, alternar);

  const mostrar = (focar) => {
    perguntas.forEach((p, i) => { p.hidden = guiado && i !== k; });
    passos.hidden = !guiado;
    contador.textContent = `Pergunta ${k + 1} de ${perguntas.length}`;
    voltar.disabled = k === 0;
    proxima.textContent = k === perguntas.length - 1 ? "Ver o resultado" : "Próxima";
    alternar.textContent = guiado ? "Ver todas as perguntas" : "Responder uma pergunta por vez";
    if (focar && guiado) perguntas[k].querySelector("h3").focus();
  };
  perguntas.forEach((p) => p.querySelector("h3").setAttribute("tabindex", "-1"));
  voltar.addEventListener("click", () => { k = Math.max(0, k - 1); mostrar(true); });
  proxima.addEventListener("click", () => {
    if (k === perguntas.length - 1) {
      document.querySelector(".resultados")?.scrollIntoView({ block: "start" });
      return;
    }
    k += 1;
    mostrar(true);
  });
  alternar.addEventListener("click", () => {
    guiado = !guiado;
    sessionStorage.setItem(CHAVE_GUIADO, guiado ? "1" : "0");
    mostrar(false);
  });
  mostrar(false);
  return barra;
}

// UX20: "Simples" esconde o que é detalhe (.so-avancado): ajuste fino, produtos, histórico e explicação.
export function seletorDeModo(raiz) {
  const opcoes = [["simples", "Simples"], ["detalhado", "Detalhado"]];
  let modo = sessionStorage.getItem(CHAVE_MODO) === "simples" ? "simples" : "detalhado";
  const botoes = opcoes.map(([v, rotulo]) => {
    const b = el("button", { type: "button", class: "chip" }, rotulo);
    b.addEventListener("click", () => { modo = v; sessionStorage.setItem(CHAVE_MODO, v); aplicar(); });
    return [v, b];
  });
  const aplicar = () => {
    raiz.classList.toggle("modo-simples", modo === "simples");
    botoes.forEach(([v, b]) => b.setAttribute("aria-pressed", String(v === modo)));
  };
  aplicar();
  return el("div", { class: "modo-assessoria", role: "group", "aria-label": "Quanto detalhe mostrar" },
    el("span", { class: "suave pequeno" }, "Mostrar:"), botoes.map(([, b]) => b));
}

// UX22: classe da carteira (renda variável por tipo de ativo, renda fixa por indexador) -> classe da assessoria.
const RV_PARA = { acao: "acoes_brasil", etf: "acoes_brasil", bdr: "exterior", fii: "fii" };
const RF_PARA = { pos: "pos_fixado", ipca: "inflacao", pre: "prefixado" };

export function carteiraPorClasse(painel) {
  const total = {};
  const somar = (c, v) => { if (c && v > 0) total[c] = (total[c] || 0) + v; };
  Object.entries(painel.por_classe || {}).forEach(([c, v]) => somar(RV_PARA[c], v));
  (painel.renda_fixa || []).forEach((a) => somar(RF_PARA[a.tipo], a.liquido_hoje));
  return total;
}

// Tabela: hoje (R$ e %) contra a divisão sugerida (ou ajustada), com a diferença em pontos.
export function comparacaoComCarteira(painel, pctSugerido, classes) {
  const reais = carteiraPorClasse(painel);
  const soma = Object.values(reais).reduce((a, v) => a + v, 0);
  if (!soma) return null;
  const linhas = classes.map(({ id, nome }) => {
    const hoje = ((reais[id] || 0) / soma) * 100;
    const sug = pctSugerido[id] || 0;
    return { nome, valor: reais[id] || 0, hoje, sug, dif: sug - hoje };
  }).filter((x) => x.valor > 0 || x.sug > 0);
  const p = (v) => `${fmt.num(Math.round(v * 10) / 10)}%`;
  const maior = [...linhas].sort((a, b) => Math.abs(b.dif) - Math.abs(a.dif))[0];
  return el("div", {},
    el("p", { class: "suave pequeno" }, "A carteira de hoje pelo custo das ações e fundos e pelo líquido estimado da renda fixa. ",
      "Ações e ETFs entram em Ações Brasil; BDRs em Exterior. Multimercado não é lido da carteira."),
    el("div", { class: "tabela-rolagem" }, el("table", { class: "comparacao" },
      el("thead", {}, el("tr", {}, el("th", { scope: "col" }, "Classe"), el("th", { scope: "col", class: "num" }, "Hoje"),
        el("th", { scope: "col", class: "num" }, "%"), el("th", { scope: "col", class: "num" }, "Sugestão"),
        el("th", { scope: "col", class: "num" }, "Diferença"))),
      el("tbody", {}, linhas.map((x) => el("tr", {}, el("th", { scope: "row" }, x.nome),
        el("td", { class: "num" }, dinheiro(x.valor)), el("td", { class: "num" }, p(x.hoje)), el("td", { class: "num" }, p(x.sug)),
        el("td", { class: `num ${x.dif > 0.5 ? "positivo" : x.dif < -0.5 ? "negativo" : ""}` },
          `${x.dif > 0 ? "+" : x.dif < 0 ? "−" : ""}${p(Math.abs(x.dif))}`)))))),
    maior && Math.abs(maior.dif) >= 5
      ? el("p", { class: "pequeno" }, `A maior distância está em ${maior.nome}: ${maior.dif > 0 ? "a sugestão tem" : "a carteira tem"} `,
        `${p(Math.abs(maior.dif))} a mais. Novos aportes podem ir para onde está faltando, sem precisar vender.`)
      : el("p", { class: "pequeno" }, "A carteira de hoje já está perto da divisão sugerida."));
}
