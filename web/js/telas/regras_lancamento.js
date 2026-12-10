// Regras do formulário de lançamento: que campos cada tipo usa e o que conferir antes de enviar.
// Espelham os esquemas da API (Movimentacao, Provento, Aplicacao), com mensagens em português.
const TICKER = /^[A-Z]{4}\d{1,2}$/;

// Campos que só alguns tipos usam; os que não aparecem aqui valem para todos.
const POR_TIPO = {
  movimentacoes: { C: ["qtd", "preco", "custos"], V: ["qtd", "preco", "custos"], B: ["qtd", "preco"], D: ["fator"], G: ["fator"] },
  aplicacoes: { pos: ["pct_cdi"], pre: ["taxa_pct"], ipca: ["taxa_pct"] },
};

const ROTULOS = {
  movimentacoes: { B: { qtd: "Ações recebidas", preco: "Custo unitário atribuído (R$)" } },
  aplicacoes: { pre: { taxa_pct: "Taxa prefixada (% ao ano)" }, ipca: { taxa_pct: "Taxa acima do IPCA (% ao ano)" } },
};

export function campoVisivel(col, tipo, campo) {
  const regras = POR_TIPO[col];
  if (!regras) return true;
  const condicionais = new Set(Object.values(regras).flat());
  return !condicionais.has(campo) || (regras[tipo] || []).includes(campo);
}

export function rotuloDoCampo(col, tipo, campo) {
  return ((ROTULOS[col] || {})[tipo] || {})[campo] || null;
}

function conferirMovimentacao(d, erro) {
  if (!d.data) erro("data", "Informe a data.");
  if (!TICKER.test(d.ticker || "")) erro("ticker", "Use o código da B3, como PETR4 ou HGLG11.");
  if (["C", "V", "B"].includes(d.tipo) && !(d.qtd > 0)) erro("qtd", "Informe a quantidade.");
  if (["C", "V"].includes(d.tipo) && !(d.preco > 0)) erro("preco", "Informe o preço unitário.");
  if (d.tipo === "D" && !(d.fator > 1)) erro("fator", "No desdobramento o fator é maior que 1: 2 quando cada ação vira duas.");
  if (d.tipo === "G" && !(d.fator > 0 && d.fator < 1)) erro("fator", "No grupamento o fator fica entre 0 e 1: 0,1 quando dez ações viram uma.");
  if (d.custos < 0) erro("custos", "Custos não podem ser negativos.");
}

function conferirProvento(d, erro) {
  if (!TICKER.test(d.ticker || "")) erro("ticker", "Use o código da B3, como ITUB4 ou HGLG11.");
  if (!d.data_pagamento) erro("data_pagamento", "Informe a data de pagamento.");
  if (d.data_com && d.data_pagamento && d.data_com > d.data_pagamento) erro("data_com", "A data com vem antes do pagamento.");
  if (!(d.valor_por_cota > 0)) erro("valor_por_cota", "Informe o valor por cota.");
  if (!(d.qtd > 0)) erro("qtd", "Informe a quantidade.");
}

function conferirAplicacao(d, erro) {
  if (!d.nome) erro("nome", "Dê um nome à aplicação, como CDB Banco X 2028.");
  if (!(d.valor > 0)) erro("valor", "Informe o valor aplicado.");
  if (!d.inicio) erro("inicio", "Informe a data de início.");
  if (!d.vencimento) erro("vencimento", "Informe o vencimento.");
  else if (d.inicio && d.vencimento <= d.inicio) erro("vencimento", "O vencimento vem depois do início.");
  if (d.tipo === "pos" && !(d.pct_cdi > 0)) erro("pct_cdi", "Informe o percentual do CDI, como 100.");
}

// Devolve { campo: mensagem } com o que falta ou está errado; vazio quando dá para enviar.
export function validarLancamento(col, d) {
  const erros = {};
  const erro = (campo, msg) => { if (!erros[campo]) erros[campo] = msg; };
  ({ movimentacoes: conferirMovimentacao, proventos: conferirProvento, aplicacoes: conferirAplicacao }[col])(d, erro);
  return erros;
}
