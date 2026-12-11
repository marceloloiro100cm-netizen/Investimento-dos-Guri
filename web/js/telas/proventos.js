// Agenda de proventos: o que entrou, o que falta confirmar e o que vai entrar.
import { api } from "../api.js";
import { colunasMensais } from "../graficos.js";
import { ajudaDaTela, avisar, caixa, dinheiro, el, fmt, hojeIso, limpar, ocupado, seletor, tabela, TIPOS_PROV, trocar } from "../ui.js";
import { proventosPorPeriodo } from "./painel.js";

const CAMPOS_PROVENTO = ["ticker", "tipo", "data_com", "data_pagamento", "valor_por_cota", "qtd"];

const COLUNAS = [
  { titulo: "Pagamento", valor: (x) => fmt.data(x.data_pagamento) },
  { titulo: "Ativo", valor: (x) => x.ticker },
  { titulo: "Tipo", valor: (x) => TIPOS_PROV[x.tipo] || x.tipo },
  { titulo: "Qtd.", num: true, valor: (x) => fmt.num(x.qtd) },
  { titulo: "Bruto", num: true, valor: (x) => fmt.brl(x.bruto) },
  { titulo: "Líquido", num: true, valor: (x) => fmt.brl(x.liquido) },
];

// Pagamentos com data passada que ninguém confirmou: não entram no "recebido" até alguém dizer que caíram.
function cartaoAConfirmar(carteira, itens, recarregar) {
  if (!itens.length) return null;
  const podeEditar = carteira.papel !== "leitor";
  const recebi = (x) => {
    const b = el("button", { type: "button", class: "secundario" }, "Recebi");
    b.addEventListener("click", () => ocupado(b, async () => {
      const corpo = Object.fromEntries(CAMPOS_PROVENTO.map((k) => [k, x[k] ?? null]));
      await api.editar(carteira.id, "proventos", x.id, { ...corpo, confirmado: true });
      avisar("Provento confirmado.", "ok");
      await recarregar();
    }));
    return b;
  };
  const todos = el("button", { type: "button" }, "Confirmar todos até hoje");
  todos.addEventListener("click", () => ocupado(todos, async () => {
    const r = await api.confirmarProventos(carteira.id, hojeIso());
    avisar(`${r.confirmados} proventos confirmados.`, "ok");
    await recarregar();
  }));
  return el("div", { class: "cartao" }, el("h2", {}, "A confirmar"),
    el("p", { class: "suave" }, "A data de pagamento já passou, mas o crédito não apareceu em extrato. Confira na corretora e marque o que caiu."),
    tabela(podeEditar ? [...COLUNAS, { titulo: "", valor: recebi }] : COLUNAS, [...itens].reverse()),
    podeEditar ? el("div", { class: "acoes" }, todos) : null);
}

// UX35: os próximos pagamentos agrupados por mês e dia, como uma agenda.
export function calendario(itens) {
  if (!itens.length) return el("p", { class: "vazio" }, "Nada a receber registrado.");
  const porMes = new Map();
  [...itens].sort((a, b) => a.data_pagamento.localeCompare(b.data_pagamento)).forEach((x) => {
    const m = x.data_pagamento.slice(0, 7);
    porMes.set(m, [...(porMes.get(m) || []), x]);
  });
  return el("div", { class: "calendario" }, [...porMes].map(([mes, lista]) => el("section", { class: "calendario-mes" },
    el("h3", {}, `${fmt.mes(mes)} · `, dinheiro(lista.reduce((a, x) => a + x.liquido, 0))),
    el("ul", {}, lista.map((x) => el("li", {},
      el("span", { class: "calendario-dia" }, x.data_pagamento.slice(8, 10)),
      el("span", {}, el("strong", {}, x.ticker), ` · ${TIPOS_PROV[x.tipo] || x.tipo}`),
      el("span", { class: "num sensivel" }, fmt.brl(x.liquido))))))));
}

// "AAAA-MM-DD" de n meses atrás, a partir de hoje em Brasília.
export function mesesAtras(n, hoje = hojeIso()) {
  const [a, m, d] = hoje.split("-").map(Number);
  const total = a * 12 + (m - 1) - n;
  return `${Math.floor(total / 12)}-${String((total % 12) + 1).padStart(2, "0")}-${String(Math.min(d, 28)).padStart(2, "0")}`;
}

// UX37: recebidos filtrados por ativo e período, com o total do que está na tela.
export function filtrarRecebidos(itens, ativo, meses, hoje = hojeIso()) {
  const desde = mesesAtras(meses, hoje);
  return itens.filter((x) => (!ativo || x.ticker === ativo) && x.data_pagamento > desde);
}

const POR_PAGINA = 50;

function cartaoRecebidos(itens) {
  const ativos = [...new Set(itens.map((x) => x.ticker))].sort();
  const ativo = seletor({ "": "Todos os ativos", ...Object.fromEntries(ativos.map((t) => [t, t])) }, "", { "aria-label": "Ativo" });
  const periodo = seletor({ 3: "3 meses", 6: "6 meses", 12: "12 meses", 24: "24 meses" }, "12", { "aria-label": "Período" });
  const total = el("p", { class: "total-filtro" });
  const lista = el("div", {});
  let mostrar = POR_PAGINA;
  const desenhar = () => {
    const achados = filtrarRecebidos(itens, ativo.value, Number(periodo.value)).reverse();
    const liquido = achados.reduce((a, x) => a + x.liquido, 0);
    const bruto = achados.reduce((a, x) => a + x.bruto, 0);
    limpar(total).append(`${achados.length} ${achados.length === 1 ? "pagamento" : "pagamentos"}: `,
      dinheiro(liquido), " líquidos (", dinheiro(bruto), " brutos).");
    const mais = el("button", { type: "button", class: "secundario" }, "Mostrar mais");
    mais.addEventListener("click", () => { mostrar += POR_PAGINA; desenhar(); });
    trocar(lista, tabela(COLUNAS, achados.slice(0, mostrar), { vazio: "Nada recebido nesse filtro." }),
      achados.length > mostrar ? el("div", { class: "acoes" }, el("span", { class: "suave pequeno" }, `Mostrando ${mostrar} de ${achados.length}.`), mais) : null);
  };
  [ativo, periodo].forEach((s) => s.addEventListener("change", () => { mostrar = POR_PAGINA; desenhar(); }));
  desenhar();
  return el("div", { class: "cartao" }, el("h2", {}, "Últimos recebidos"),
    itens.length ? el("div", { class: "filtros" }, el("label", {}, "Ativo", ativo), el("label", {}, "Período", periodo)) : null,
    itens.length ? total : null, lista,
    el("p", { class: "suave pequeno" }, "Mostra até 24 meses. Para períodos mais antigos, exporte os dados na aba Carteira."));
}

export async function telaProventos({ carteira, recarregar }) {
  const p = await api.painel(carteira.id);
  const grafico = proventosPorPeriodo(p.proventos.por_mes_status, 24, colunasMensais);
  return el("div", {},
    el("h1", {}, "Proventos"),
    ajudaDaTela([
      "\"A confirmar\": a data de pagamento passou e ninguém disse que o dinheiro caiu. Confira na corretora e marque \"Recebi\".",
      "\"A receber\" mostra a agenda dos próximos pagamentos; \"Últimos recebidos\" filtra por ativo e período.",
      "Os valores são líquidos: JCP e dividendos acima do limite já aparecem sem o IR retido.",
    ], [["jcp", "JCP"], ["dividendo", "Dividendo"], ["data-com", "Data com"], ["amortizacao", "Amortização"]]),
    p.proventos.alertas.map((a) => caixa("alerta", a)),
    el("div", { class: "cartao" }, el("div", { class: "titulo-linha" }, el("h2", {}, "Por mês (líquido)"), grafico.periodo),
      grafico.area,
      el("p", { class: "suave pequeno" }, "JCP com 15% de IR na fonte até 2025 e 17,5% a partir de 2026. Dividendos isentos até R$ 50 mil por mês da mesma empresa; acima disso, 10% retidos sobre o total do mês.")),
    p.proventos.capital_devolvido_12m ? caixa("info", `Amortizações e devoluções de capital recebidas em 12 meses: ${fmt.brl(p.proventos.capital_devolvido_12m)}. `
      + "Não contam como renda: reduzem o custo de compra (preço médio) do ativo.") : null,
    cartaoAConfirmar(carteira, p.proventos.a_confirmar || [], recarregar),
    el("div", { class: "cartao" }, el("h2", {}, "A receber"), calendario(p.proventos.proximos)),
    cartaoRecebidos(p.proventos.recebidos || []),
  );
}
