// Agenda de proventos: o que entrou e o que vai entrar.
import { api } from "../api.js";
import { colunasMensais } from "../graficos.js";
import { caixa, el, fmt, tabela, TIPOS_PROV } from "../ui.js";

export async function telaProventos({ carteira }) {
  const p = await api.painel(carteira.id);
  const meses = Object.entries(p.proventos.por_mes_status);
  const colunas = [
    { titulo: "Pagamento", valor: (x) => fmt.data(x.data_pagamento) },
    { titulo: "Ativo", valor: (x) => x.ticker },
    { titulo: "Tipo", valor: (x) => TIPOS_PROV[x.tipo] || x.tipo },
    { titulo: "Qtd.", num: true, valor: (x) => fmt.num(x.qtd) },
    { titulo: "Bruto", num: true, valor: (x) => fmt.brl(x.bruto) },
    { titulo: "Líquido", num: true, valor: (x) => fmt.brl(x.liquido) },
  ];
  return el("div", {},
    el("h1", {}, "Proventos"),
    p.proventos.alertas.map((a) => caixa("alerta", a)),
    el("div", { class: "cartao" }, el("h2", {}, "Por mês (líquido)"),
      colunasMensais(meses.slice(-24).map(([m, v]) => ({ mes: m, recebido: v.recebido, aReceber: v.a_receber }))),
      el("p", { class: "suave pequeno" }, "JCP com 17,5% de IR na fonte (2026). Dividendos isentos até R$ 50 mil por mês da mesma empresa; acima disso, 10% retidos.")),
    el("div", { class: "cartao" }, el("h2", {}, "A receber"), tabela(colunas, p.proventos.proximos, { vazio: "Nada a receber registrado." })),
    el("div", { class: "cartao" }, el("h2", {}, "Últimos recebidos"), tabela(colunas, [...p.proventos.ultimos].reverse(), { vazio: "Nada recebido registrado." })),
  );
}
