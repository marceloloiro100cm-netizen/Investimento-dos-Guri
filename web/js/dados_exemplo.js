// Dados fictícios compartilhados pelo modo demonstração local e pela carteira de exemplo (sem dependência de rede).
import { hojeIso } from "./ui.js";

export const NOME_EXEMPLO = "Exemplo (dados fictícios)";

function dia(n, hoje) {
  const d = new Date(`${hoje}T12:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}

export function dadosDeExemplo(hoje = hojeIso()) {
  return {
    movimentacoes: [
      { data: dia(-420, hoje), ticker: "ABCD3", classe: "acao", tipo: "C", qtd: 400, preco: 21.5, custos: 4.9 },
      { data: dia(-300, hoje), ticker: "EFGH4", classe: "acao", tipo: "C", qtd: 300, preco: 34.2, custos: 4.9 },
      { data: dia(-250, hoje), ticker: "IMOB11", classe: "fii", tipo: "C", qtd: 120, preco: 98.4, custos: 0 },
      { data: dia(-200, hoje), ticker: "INDX11", classe: "etf", tipo: "C", qtd: 150, preco: 118.0, custos: 0 },
      { data: dia(-35, hoje), ticker: "ABCD3", classe: "acao", tipo: "V", qtd: 400, preco: 58.0, custos: 4.9 },
    ],
    proventos: [
      { ticker: "EFGH4", tipo: "dividendo", data_pagamento: dia(-150, hoje), valor_por_cota: 0.82, qtd: 300, confirmado: true },
      { ticker: "EFGH4", tipo: "jcp", data_pagamento: dia(-60, hoje), valor_por_cota: 0.41, qtd: 300, confirmado: true },
      ...[-180, -150, -120, -90, -60, -30].map((n) => ({
        ticker: "IMOB11", tipo: "rendimento_fii", data_pagamento: dia(n, hoje), valor_por_cota: 0.78, qtd: 120, confirmado: true,
      })),
      { ticker: "IMOB11", tipo: "rendimento_fii", data_pagamento: dia(12, hoje), valor_por_cota: 0.8, qtd: 120 },
    ],
    aplicacoes: [
      { nome: "CDB liquidez diária", emissor: "Banco Exemplo", tipo: "pos", pct_cdi: 100, valor: 15000, inicio: dia(-365, hoje), vencimento: dia(730, hoje) },
      { nome: "LCA 2 anos", emissor: "Banco Fictício", tipo: "pos", pct_cdi: 92, valor: 10000, inicio: dia(-180, hoje), vencimento: dia(550, hoje), isento: true },
    ],
    classes: { ABCD3: "acao", EFGH4: "acao", IMOB11: "fii", INDX11: "etf" },
  };
}
