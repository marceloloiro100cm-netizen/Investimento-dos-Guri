// Calculadoras: o formulário é montado a partir do catálogo da API.
import { api } from "../api.js";
import { el, fmt, hojeIso, limpar, ocupado, seletor, tabela } from "../ui.js";

const ROTULOS_OPCAO = { pos: "Pós (% do CDI)", pre: "Prefixado", ipca: "IPCA+", price: "Price", sac: "SAC",
  servidor: "Servidor público", clt: "CLT", autonomo: "Autônomo", empresario: "Empresário", PGBL: "PGBL", VGBL: "VGBL",
  cdi: "% do CDI", aa: "% ao ano" };

function entrada(c) {
  if (c.tipo === "booleano") return el("input", { type: "checkbox", name: c.nome, checked: c.padrao === true });
  if (c.tipo === "opcao") return seletor(Object.fromEntries(c.opcoes.map((o) => [o, ROTULOS_OPCAO[o] || o])), c.padrao, { name: c.nome });
  if (c.tipo === "data") return el("input", { type: "date", name: c.nome, valor: c.padrao || (c.nome === "inicio" ? hojeIso() : "") });
  return el("input", { type: "number", step: c.tipo === "inteiro" ? "1" : "any", name: c.nome, valor: c.padrao ?? "" });
}

export async function telaCalculadoras() {
  const catalogo = await api.calculadoras();
  const area = el("div", {});
  const botoes = catalogo.map((calc) => {
    const b = el("button", { type: "button", "aria-pressed": "false" }, calc.titulo);
    b.addEventListener("click", () => {
      botoes.forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      abrir(calc);
    });
    return b;
  });
  abrir(catalogo[0]);
  botoes[0].setAttribute("aria-pressed", "true");
  return el("div", {}, el("h1", {}, "Calculadoras"),
    el("p", { class: "suave" }, "As mesmas contas da skill Consultor de Investimentos, com as regras de 2026. Nada aqui é gravado."),
    el("div", { class: "calc-lista" }, botoes), area);

  function abrir(calc) {
    const resultado = el("div", {});
    const botao = el("button", { type: "submit" }, "Calcular");
    const form = el("form", { class: "cartao" }, el("h2", {}, calc.titulo),
      el("div", { class: "campos" }, calc.campos.map((c) => (c.tipo === "booleano"
        ? el("label", { class: "check" }, entrada(c), c.rotulo)
        : el("div", {}, el("label", {}, c.rotulo, entrada(c)))))),
      el("div", { class: "acoes" }, botao), resultado);
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      ocupado(botao, async () => {
        const dados = {};
        calc.campos.forEach((c) => {
          const i = form.querySelector(`[name="${c.nome}"]`);
          if (c.tipo === "booleano") dados[c.nome] = i.checked;
          else if (i.value === "") return;
          else dados[c.nome] = c.tipo === "numero" || c.tipo === "inteiro" ? Number(i.value) : i.value;
        });
        const r = await api.calcular(calc.nome, dados);
        limpar(resultado).append(el("h3", {}, "Resultado"), tabela(
          [{ titulo: "Item", valor: (x) => x[0] }, { titulo: "Valor", num: true, valor: (x) => (typeof x[1] === "number" && !/Dias|Meses|Prazo/.test(x[0]) ? fmt.brl(x[1]) : String(x[1])) }],
          Object.entries(r)));
      });
    });
    limpar(area).append(form);
  }
}
