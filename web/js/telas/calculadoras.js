// Calculadoras: o formulário é montado a partir do catálogo da API.
import { api } from "../api.js";
import { baixar, caixa, el, entradaDecimal, fmt, hojeIso, lerNumero, limpar, ocupado, seletor, tabela } from "../ui.js";

const ROTULOS_OPCAO = { pos: "Pós (% do CDI)", pre: "Prefixado", ipca: "IPCA+", price: "Price", sac: "SAC",
  servidor: "Servidor público", clt: "CLT", autonomo: "Autônomo", empresario: "Empresário", PGBL: "PGBL", VGBL: "VGBL",
  cdi: "% do CDI", aa: "% ao ano" };

// Memória de cálculo em texto simples, para guardar ou mandar a alguém refazer a conta (M22).
export function textoDaMemoria(m, campos) {
  const rotulo = Object.fromEntries(campos.map((c) => [c.nome, c.rotulo]));
  const valor = (v) => (v === true ? "sim" : v === false ? "não" : ROTULOS_OPCAO[v] || String(v));
  const pct = (v) => `${(v * 100).toFixed(2).replace(".", ",")}% ao ano`;
  const p = m.premissas;
  return [
    `Memória de cálculo: ${m.titulo}`,
    `Gerada em ${m.gerado_em} (UTC) pela versão ${m.versao} do Investimento dos Guri.`,
    "", "MÉTODO", m.metodo,
    "", "ENTRADAS", ...Object.entries(m.entradas).map(([k, v]) => `- ${rotulo[k] || k}: ${valor(v)}`),
    "", `PREMISSAS DE MERCADO (referência ${p.data_referencia})`,
    `- CDI: ${pct(p.cdi_aa)} (${p.fontes.cdi_aa})`,
    `- Selic meta: ${pct(p.selic_meta)} (${p.fontes.selic_meta})`,
    `- IPCA 12 meses: ${pct(p.ipca_12m)} (${p.fontes.ipca_12m})`,
    ...(p.desatualizadas ? ["- Atenção: premissas com mais de 45 dias; confira os valores atuais."] : []),
    "", "RESULTADO", ...Object.entries(m.resultado).map(([k, v]) => `- ${k}: ${v}`),
    "", "Estimativa para planejamento. Não é recomendação nem promessa de rentabilidade; o extrato da instituição é a fonte oficial.",
  ].join("\n");
}

function entrada(c) {
  if (c.tipo === "booleano") return el("input", { type: "checkbox", name: c.nome, checked: c.padrao === true });
  if (c.tipo === "opcao") return seletor(Object.fromEntries(c.opcoes.map((o) => [o, ROTULOS_OPCAO[o] || o])), c.padrao, { name: c.nome });
  if (c.tipo === "data") return el("input", { type: "date", name: c.nome, valor: c.padrao || (c.nome === "inicio" ? hojeIso() : "") });
  if (c.tipo === "inteiro") return el("input", { type: "number", step: "1", name: c.nome, valor: c.padrao ?? "" });
  return entradaDecimal(c.nome, { valor: c.padrao ?? "" });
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
    let pedido = 0;        // só a resposta do último pedido aparece (M24)
    let calculado = null;  // dados do resultado na tela
    const form = el("form", { class: "cartao" }, el("h2", {}, calc.titulo),
      el("div", { class: "campos" }, calc.campos.map((c) => (c.tipo === "booleano"
        ? el("label", { class: "check" }, entrada(c), c.rotulo)
        : el("div", {}, el("label", {}, c.rotulo, entrada(c)))))),
      el("div", { class: "acoes" }, botao), resultado);
    const lerDados = () => {
      const dados = {};
      calc.campos.forEach((c) => {
        const i = form.querySelector(`[name="${c.nome}"]`);
        if (c.tipo === "booleano") dados[c.nome] = i.checked;
        else if (i.value === "") return;
        else dados[c.nome] = c.tipo === "numero" ? lerNumero(i.value) : c.tipo === "inteiro" ? Number(i.value) : i.value;
      });
      return dados;
    };
    form.addEventListener("input", () => {
      if (!calculado || resultado.classList.contains("desatualizado")) return;
      resultado.classList.add("desatualizado");
      resultado.prepend(caixa("alerta", "Você mudou os dados depois do cálculo: este resultado é dos dados anteriores. Calcule de novo."));
    });
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const meu = ++pedido;
      ocupado(botao, async () => {
        const dados = lerDados();
        const ruins = calc.campos.filter((c) => Number.isNaN(dados[c.nome])).map((c) => c.rotulo);
        if (ruins.length) throw new Error(`Número não reconhecido em: ${ruins.join(", ")}. Use, por exemplo, 1.234,56 ou 12,5.`);
        const r = await api.calcular(calc.nome, dados);
        if (meu !== pedido) return;  // chegou depois de um pedido mais novo
        calculado = dados;
        const memoria = el("button", { type: "button", class: "secundario" }, "Baixar memória de cálculo");
        memoria.addEventListener("click", () => ocupado(memoria, async () => {
          const m = await api.memoriaDeCalculo(calc.nome, calculado);
          baixar(new Blob([textoDaMemoria(m, calc.campos)], { type: "text/plain;charset=utf-8" }), `memoria-${calc.nome}-${hojeIso()}.txt`);
        }));
        resultado.classList.remove("desatualizado");
        limpar(resultado).append(el("h3", {}, "Resultado"), tabela(
          [{ titulo: "Item", valor: (x) => x[0] }, { titulo: "Valor", num: true, valor: (x) => (typeof x[1] === "number" && !/Dias|Meses|Prazo/.test(x[0]) ? fmt.brl(x[1]) : String(x[1])) }],
          Object.entries(r)), el("div", { class: "acoes" }, memoria));
      });
    });
    limpar(area).append(form);
  }
}
