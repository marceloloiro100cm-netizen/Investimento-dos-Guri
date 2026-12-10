// Agenda de proventos: o que entrou, o que falta confirmar e o que vai entrar.
import { api } from "../api.js";
import { colunasMensais } from "../graficos.js";
import { avisar, caixa, el, fmt, hojeIso, ocupado, tabela, TIPOS_PROV } from "../ui.js";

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

export async function telaProventos({ carteira, recarregar }) {
  const p = await api.painel(carteira.id);
  const meses = Object.entries(p.proventos.por_mes_status);
  return el("div", {},
    el("h1", {}, "Proventos"),
    p.proventos.alertas.map((a) => caixa("alerta", a)),
    el("div", { class: "cartao" }, el("h2", {}, "Por mês (líquido)"),
      colunasMensais(meses.slice(-24).map(([m, v]) => ({ mes: m, recebido: v.recebido, aReceber: v.a_receber }))),
      el("p", { class: "suave pequeno" }, "JCP com 15% de IR na fonte até 2025 e 17,5% a partir de 2026. Dividendos isentos até R$ 50 mil por mês da mesma empresa; acima disso, 10% retidos sobre o total do mês.")),
    p.proventos.capital_devolvido_12m ? caixa("info", `Amortizações e devoluções de capital recebidas em 12 meses: ${fmt.brl(p.proventos.capital_devolvido_12m)}. `
      + "Não contam como renda: reduzem o custo de compra (preço médio) do ativo.") : null,
    cartaoAConfirmar(carteira, p.proventos.a_confirmar || [], recarregar),
    el("div", { class: "cartao" }, el("h2", {}, "A receber"), tabela(COLUNAS, p.proventos.proximos, { vazio: "Nada a receber registrado." })),
    el("div", { class: "cartao" }, el("h2", {}, "Últimos recebidos"), tabela(COLUNAS, [...p.proventos.ultimos].reverse(), { vazio: "Nada recebido registrado." })),
  );
}
