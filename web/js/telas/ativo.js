// V2-19: página de detalhe de um ativo (posição, cotações, TIR/XIRR, proventos e histórico).
import { api } from "../api.js";
import { ajudaDaTela, caixa, CLASSES, el, fmt, tabela, TIPOS_MOV, TIPOS_PROV } from "../ui.js";

function sinal(v, texto) {
  return el("span", { class: v > 0 ? "resultado-pos" : v < 0 ? "resultado-neg" : "" }, texto);
}

function blocoResumo(rotulo, valor, nota) {
  return el("div", { class: "cartao" },
    el("div", { class: "rotulo suave pequeno" }, rotulo),
    el("div", { class: "valor" }, valor),
    nota ? el("div", { class: "nota suave pequeno" }, nota) : null);
}

export async function telaAtivo({ carteira, ticker }) {
  const d = await api.ativo(carteira.id, ticker);
  const pos = d.posicao;
  const xirrTexto = d.xirr && d.xirr.taxa !== null
    ? `${fmt.pct(d.xirr.taxa)} ao ano`
    : "Sem base";
  const xirrNota = d.xirr && d.xirr.aviso
    ? d.xirr.aviso
    : (d.xirr && d.xirr.motivo ? d.xirr.motivo : "TIR ponderada pelas datas de compra, venda e proventos recebidos.");
  return el("div", {},
    el("div", { class: "titulo-linha" },
      el("h1", {}, `${d.ticker} · ${CLASSES[d.classe] || d.classe}`),
      el("a", { href: "#/painel", class: "botao fino secundario" }, "Voltar ao painel")),
    ajudaDaTela([
      "Reúne a posição atual, o valor de mercado (quando há cotação), os proventos confirmados e todas as operações deste ativo.",
      "A TIR anual (XIRR) considera as datas reais de cada compra, venda, provento recebido e o valor atual.",
    ], [["preco-medio", "Preço médio"], ["tir", "TIR (XIRR)"]]),
    el("div", { class: "grade grade-4" },
      blocoResumo("Posição atual", `${fmt.num(pos.qtd)} un.`, `Preço médio: ${fmt.brl(pos.preco_medio)}`),
      blocoResumo("Custo total", fmt.brl(pos.custo_total),
        pos.valor_mercado !== null
          ? el("span", {}, "Mercado: ", sinal(pos.resultado, `${fmt.brl(pos.valor_mercado)} (${fmt.pct(pos.resultado_pct || 0)})`))
          : "Sem cotação disponível"),
      blocoResumo("Proventos recebidos", fmt.brl(d.proventos_recebidos_total),
        d.proventos_a_receber_count ? `${d.proventos_a_receber_count} pagamento(s) a receber/confirmar` : "Nenhum pendente"),
      blocoResumo("TIR do ativo (XIRR)", xirrTexto, xirrNota)),
    d.xirr && d.xirr.aviso ? caixa("alerta", d.xirr.aviso) : null,
    el("div", { class: "cartao" }, el("h2", {}, "Operações registradas"),
      tabela([
        { titulo: "Data", valor: (m) => fmt.data(m.data) },
        { titulo: "Tipo", valor: (m) => TIPOS_MOV[m.tipo] || m.tipo },
        { titulo: "Quantidade", num: true, valor: (m) => fmt.num(m.qtd) },
        { titulo: "Preço", num: true, valor: (m) => (m.preco ? fmt.brl(m.preco) : "—") },
        { titulo: "Custos", num: true, valor: (m) => (m.custos ? fmt.brl(m.custos) : "—") },
      ], d.movimentacoes, { vazio: "Nenhuma operação registrada para este ativo." })),
    el("div", { class: "cartao" }, el("h2", {}, "Proventos do ativo"),
      tabela([
        { titulo: "Pagamento", valor: (p) => fmt.data(p.data_pagamento) },
        { titulo: "Tipo", valor: (p) => TIPOS_PROV[p.tipo] || p.tipo },
        { titulo: "Situação", valor: (p) => p.status },
        { titulo: "Bruto", num: true, valor: (p) => fmt.brl(p.bruto) },
        { titulo: "Líquido", num: true, valor: (p) => fmt.brl(p.liquido) },
      ], d.proventos, { vazio: "Nenhum provento registrado para este ativo." })),
  );
}
