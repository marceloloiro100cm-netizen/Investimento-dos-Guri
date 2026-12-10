// Apuração mensal de renda variável e DARFs.
import { api } from "../api.js";
import { caixa, el, fmt, hojeIso, tabela } from "../ui.js";

// Vendas sem compra no histórico: o lucro delas ficou de fora e o DARF do mês é provisório.
export function avisoPendencias(pendencias) {
  if (!pendencias || !pendencias.length) return null;
  const lista = pendencias.slice(0, 3).map((x) => `${x.ticker} (${fmt.num(x.faltam)} vendidas em ${fmt.data(x.data)})`).join(", ");
  const resto = pendencias.length > 3 ? ` e mais ${pendencias.length - 3}` : "";
  return caixa("alerta", `Faltam compras no histórico: ${lista}${resto}. `,
    "O lucro dessas vendas ficou de fora e o DARF do mês está provisório. ",
    "Lance a compra em Lançamentos ou importe o extrato da B3 desde a primeira compra.");
}

export async function telaImpostos({ carteira }) {
  const p = await api.painel(carteira.id);
  const hoje = hojeIso();
  const meses = [...p.apuracao].reverse();
  const ultimo = p.apuracao[p.apuracao.length - 1];
  const situacao = (m) => {
    if (m.incompleto) return el("span", { class: "etiqueta ouro" }, "provisório");
    return el("span", { class: m.vencimento >= hoje ? "etiqueta ouro" : "etiqueta" }, m.vencimento >= hoje ? "a pagar" : "vencido ou pago");
  };
  return el("div", {},
    el("h1", {}, "Impostos de renda variável"),
    avisoPendencias(p.pendencias),
    caixa("info", "Ações, ETFs, BDRs e FIIs: o imposto sai por DARF (código 6015) até o último dia útil do mês seguinte à venda. ",
      "Vendas de ações até R$ 20 mil no mês (fora day trade) são isentas; ETFs, FIIs e BDRs não têm essa isenção. ",
      "Valores abaixo de R$ 10 acumulam para o mês seguinte."),
    el("div", { class: "cartao" }, el("h2", {}, "DARFs"),
      tabela([
        { titulo: "Mês da venda", valor: (m) => fmt.mes(m.mes) },
        { titulo: "Valor", num: true, valor: (m) => fmt.brl(m.darf) },
        { titulo: "Vencimento", valor: (m) => fmt.data(m.vencimento) },
        { titulo: "Situação", valor: situacao },
      ], [...p.darfs].reverse(), { vazio: "Nenhum DARF gerado pelas operações lançadas." }),
      el("p", { class: "suave pequeno" }, "O app não sabe se você já pagou: confira no seu controle ou no e-CAC.")),
    el("div", { class: "cartao" }, el("h2", {}, "Apuração mês a mês"),
      tabela([
        { titulo: "Mês", valor: (m) => (m.incompleto ? `${fmt.mes(m.mes)} (provisório)` : fmt.mes(m.mes)) },
        { titulo: "Lucro isento (ações até 20 mil)", num: true, valor: (m) => fmt.brl(m.isento_acoes) },
        { titulo: "Base comum", num: true, valor: (m) => fmt.brl(m.base_comum_swing) },
        { titulo: "Base day trade", num: true, valor: (m) => fmt.brl(m.base_comum_day) },
        { titulo: "Base FII", num: true, valor: (m) => fmt.brl(m.base_fii) },
        { titulo: "IR retido abatido", num: true, valor: (m) => fmt.brl(m.irrf_abatido) },
        { titulo: "DARF", num: true, valor: (m) => fmt.brl(m.darf) },
      ], meses, { vazio: "Sem vendas lançadas." })),
    ultimo ? el("div", { class: "cartao" }, el("h2", {}, "Prejuízo a compensar (após o último mês)"),
      tabela([{ titulo: "Grupo", valor: (x) => x[0] }, { titulo: "Saldo", num: true, valor: (x) => fmt.brl(x[1]) }],
        Object.entries(ultimo.prejuizo_a_compensar).map(([k, v]) => [{ comum_swing: "Operações comuns", comum_day: "Day trade", fii: "FII" }[k] || k, v])),
      el("p", { class: "suave pequeno" }, "Prejuízo só compensa lucro do mesmo grupo, sem prazo de validade.")) : null,
  );
}
