import { api } from "../api.js";
import { colunasMensais, composicao } from "../graficos.js";
import { CLASSES, caixa, el, fmt, tabela, TIPOS_PROV, TIPOS_RF } from "../ui.js";
import { avisoPendencias } from "./impostos.js";

function kpi(rotulo, valor, nota) {
  return el("div", { class: "cartao kpi" }, el("div", { class: "rotulo" }, rotulo), el("div", { class: "valor" }, valor),
    nota ? el("div", { class: "nota" }, nota) : null);
}

// Carteira vazia: o que fazer primeiro, com atalho para cada caminho.
function primeirosPassos(papel) {
  if (papel === "leitor") return caixa("info", "Ainda não há lançamentos nesta carteira.");
  const passo = (titulo, texto, href, rotulo, secundario) => el("li", {},
    el("strong", {}, titulo), el("p", { class: "suave" }, texto),
    el("a", { class: secundario ? "botao secundario" : "botao", href }, rotulo));
  return el("div", { class: "cartao" }, el("h2", {}, "Primeiros passos"),
    el("ol", { class: "primeiros-passos" },
      passo("Importe o extrato da B3",
        "Na Área do Investidor da B3, em Extratos, baixe Negociação (compras e vendas) e Movimentação (dividendos, JCP, desdobros) em Excel, desde a primeira compra que você tiver.",
        "#/importar", "Importar extrato"),
      passo("Tinha ações antes desse extrato?",
        "Lance a posição pelo preço médio e o prejuízo a compensar no cartão \"Antes do app\", na aba Impostos.",
        "#/impostos", "Lançar saldos de antes", true),
      passo("Renda fixa e o que não está na B3",
        "CDB, Tesouro, LCI e operações avulsas entram à mão, em Lançamentos.",
        "#/lancamentos", "Lançar à mão", true)));
}

export async function telaPainel({ carteira }) {
  const p = await api.painel(carteira.id);
  const meses = Object.entries(p.proventos.por_mes_status).slice(-14);
  const darfsAbertos = p.darfs.filter((d) => d.situacao === "a pagar");
  const darfsVencidos = p.darfs.filter((d) => d.situacao === "vencida");
  const comp = [
    ...Object.entries(p.por_classe).map(([k, v]) => ({ rotulo: CLASSES[k] || k, valor: v })),
    ...(p.valor_rf_hoje ? [{ rotulo: "Renda fixa", valor: p.valor_rf_hoje }] : []),
  ].sort((a, b) => b.valor - a.valor);

  const vazio = !p.contagem.movimentacoes && !p.contagem.proventos && !p.contagem.aplicacoes;
  return el("div", {},
    el("div", { class: "titulo-linha" }, el("h1", {}, p.nome),
      el("span", { class: "suave pequeno" }, `Seu papel: ${p.papel}`)),
    vazio ? primeirosPassos(p.papel) : null,
    avisoPendencias(p.pendencias),
    el("div", { class: "grade grade-4" },
      kpi("Renda variável (custo)", fmt.brl(p.custo_rv), `${p.posicoes.length} ativos em carteira`),
      kpi("Renda fixa (líquido estimado hoje)", fmt.brl(p.valor_rf_hoje), `${p.renda_fixa.length} aplicações`),
      kpi("Proventos líquidos em 12 meses", fmt.brl(p.proventos.recebido_12m), p.proventos.proximos.length ? `${p.proventos.proximos.length} pagamentos a receber` : null),
      kpi("DARFs a vencer", fmt.brl(darfsAbertos.reduce((a, d) => a + d.darf, 0)),
        [darfsAbertos.length ? `próximo em ${fmt.data(darfsAbertos[0].vencimento)}` : "nenhum a vencer",
          darfsVencidos.length ? `${darfsVencidos.length} vencido${darfsVencidos.length > 1 ? "s" : ""} sem pagamento marcado` : null]
          .filter(Boolean).join("; "))),
    el("div", { class: "grade grade-2" },
      el("div", { class: "cartao" }, el("h2", {}, "Composição"), composicao(comp),
        el("p", { class: "suave pequeno" }, "Renda variável pelo custo de compra; renda fixa pelo líquido estimado.")),
      el("div", { class: "cartao" }, el("h2", {}, "Proventos por mês"),
        colunasMensais(meses.map(([m, v]) => ({ mes: m, recebido: v.recebido, aReceber: v.a_receber }))))),
    p.proventos.alertas.map((a) => caixa("alerta", a)),
    el("div", { class: "cartao" }, el("h2", {}, "Posições em renda variável"),
      tabela([
        { titulo: "Ativo", valor: (x) => x.ticker },
        { titulo: "Classe", valor: (x) => CLASSES[x.classe] || x.classe },
        { titulo: "Quantidade", num: true, valor: (x) => fmt.num(x.qtd) },
        { titulo: "Preço médio", num: true, valor: (x) => fmt.brl(x.preco_medio) },
        { titulo: "Custo total", num: true, valor: (x) => fmt.brl(x.custo_total) },
      ], p.posicoes, { vazio: "Nenhuma posição. Importe o extrato de negociação da B3." })),
    el("div", { class: "cartao" }, el("h2", {}, "Renda fixa"),
      tabela([
        { titulo: "Aplicação", valor: (x) => x.nome + (x.emissor ? ` · ${x.emissor}` : "") },
        { titulo: "Tipo", valor: (x) => TIPOS_RF[x.tipo] + (x.isento ? " · isento" : "") },
        { titulo: "Aplicado", num: true, valor: (x) => fmt.brl(x.valor) },
        { titulo: "Líquido hoje", num: true, valor: (x) => fmt.brl(x.liquido_hoje) },
        { titulo: "Líquido no vencimento", num: true, valor: (x) => fmt.brl(x.liquido_vencimento) },
        { titulo: "Vencimento", valor: (x) => fmt.data(x.vencimento) },
      ], p.renda_fixa, { vazio: "Nenhuma aplicação de renda fixa lançada." }),
      el("p", { class: "suave pequeno" }, `Estimativa com CDI de ${fmt.pct(p.premissas.cdi_aa)} e IPCA de ${fmt.pct(p.premissas.ipca_12m)} ao ano `,
        `(referência ${fmt.data(p.premissas.data_referencia)}), já descontando IR e IOF. O extrato do banco é a fonte oficial.`)),
    el("div", { class: "cartao" }, el("h2", {}, "Próximos proventos"),
      tabela([
        { titulo: "Pagamento", valor: (x) => fmt.data(x.data_pagamento) },
        { titulo: "Ativo", valor: (x) => x.ticker },
        { titulo: "Tipo", valor: (x) => TIPOS_PROV[x.tipo] || x.tipo },
        { titulo: "Bruto", num: true, valor: (x) => fmt.brl(x.bruto) },
        { titulo: "Líquido", num: true, valor: (x) => fmt.brl(x.liquido) },
      ], p.proventos.proximos, { vazio: "Nenhum provento a receber registrado." })),
  );
}
