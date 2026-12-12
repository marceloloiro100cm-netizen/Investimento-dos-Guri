// Valor de mercado da renda variável (item 2.4): cotação x quantidade, comparado com o custo.
// Ativo sem cotação nunca vira zero: fica fora do total de mercado e é listado à parte.
import { api } from "../api.js";
import { caixa, el, fmt, tabela, CLASSES } from "../ui.js";

export function valorDeMercado(posicoes, cotacoes) {
  const linhas = posicoes.map((p) => {
    const cot = cotacoes[p.ticker];
    if (!cot) return { ...p, cotacao: null, valor_mercado: null, resultado: null, resultado_pct: null };
    const valor = Math.round(p.qtd * cot.preco * 100) / 100;
    const resultado = Math.round((valor - p.custo_total) * 100) / 100;
    return { ...p, cotacao: cot.preco, quando: cot.quando, valor_mercado: valor, resultado,
      resultado_pct: p.custo_total > 0 ? resultado / p.custo_total : null };
  });
  const cotadas = linhas.filter((l) => l.cotacao !== null);
  const soma = (xs, k) => Math.round(xs.reduce((a, x) => a + x[k], 0) * 100) / 100;
  const custo = soma(cotadas, "custo_total");
  const mercado = soma(cotadas, "valor_mercado");
  return {
    linhas, mercado, custo, resultado: Math.round((mercado - custo) * 100) / 100,
    resultado_pct: custo > 0 ? (mercado - custo) / custo : null,
    sem_cotacao: linhas.filter((l) => l.cotacao === null).map((l) => l.ticker),
  };
}

function comSinal(v, texto) {
  return el("span", { class: v > 0 ? "resultado-pos" : v < 0 ? "resultado-neg" : "" }, texto);
}

function horario(quando) {
  const d = quando ? new Date(quando) : null;
  return d && !Number.isNaN(d.getTime())
    ? d.toLocaleString("pt-BR", { timeZone: "America/Sao_Paulo", day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })
    : "";
}

function tabelaPosicoes(linhas) {
  return tabela([
    { titulo: "Ativo", valor: (x) => el("a", { href: `#/ativo/${encodeURIComponent(x.ticker)}` }, x.ticker) },
    { titulo: "Classe", valor: (x) => CLASSES[x.classe] || x.classe },
    { titulo: "Quantidade", num: true, valor: (x) => fmt.num(x.qtd) },
    { titulo: "Preço médio", num: true, valor: (x) => fmt.brl(x.preco_medio) },
    { titulo: "Custo total", num: true, valor: (x) => fmt.brl(x.custo_total) },
    { titulo: "Cotação", num: true, valor: (x) => (x.cotacao === undefined ? "…" : x.cotacao === null
      ? el("span", { class: "suave" }, "sem cotação") : fmt.brl(x.cotacao)) },
    { titulo: "Valor de mercado", num: true, valor: (x) => (x.valor_mercado ? fmt.brl(x.valor_mercado) : "") },
    { titulo: "Resultado", num: true, valor: (x) => (x.resultado === null || x.resultado === undefined ? ""
      : comSinal(x.resultado, `${fmt.brl(x.resultado)}${x.resultado_pct === null ? "" : ` (${fmt.pct(x.resultado_pct)})`}`)) },
  ], linhas, { vazio: "Nenhuma posição. Importe o extrato de negociação da B3." });
}

// Cartão das posições: aparece na hora pelo custo e completa com as cotações quando elas chegam.
export function cartaoPosicoes(posicoes, notaKpi) {
  const resumo = el("p", { class: "suave pequeno" }, posicoes.length ? "Buscando cotações…" : "");
  const corpo = el("div", {}, tabelaPosicoes(posicoes));
  const cartao = el("div", { class: "cartao" }, el("h2", {}, "Posições em renda variável"), resumo, corpo);
  if (!posicoes.length) return cartao;
  api.cotacoes(posicoes.map((p) => p.ticker)).then((r) => {
    if (!r.ativo) {
      resumo.textContent = "Cotações desligadas: o valor aparece só pelo custo de compra.";
      corpo.replaceChildren(tabelaPosicoes(posicoes.map((p) => ({ ...p, cotacao: null }))));
      return;
    }
    const m = valorDeMercado(posicoes, r.cotacoes);
    corpo.replaceChildren(tabelaPosicoes(m.linhas));
    const quando = horario(m.linhas.find((l) => l.quando)?.quando);
    resumo.replaceChildren(
      "Valor de mercado: ", el("strong", {}, fmt.brl(m.mercado)), " · resultado não realizado: ",
      comSinal(m.resultado, `${fmt.brl(m.resultado)}${m.resultado_pct === null ? "" : ` (${fmt.pct(m.resultado_pct)})`}`),
      `. Cotação da ${r.fonte}${quando ? `, de ${quando}` : ""}.`,
      m.sem_cotacao.length ? ` Sem cotação, fora da conta: ${m.sem_cotacao.join(", ")}.` : "");
    if (notaKpi && m.linhas.some((l) => l.cotacao !== null)) {
      notaKpi.replaceChildren("Mercado: ", comSinal(m.resultado, `${fmt.brl(m.mercado)} (${m.resultado >= 0 ? "+" : ""}${fmt.pct(m.resultado_pct || 0)})`));
    }
  }).catch(() => {
    resumo.replaceChildren(caixa("alerta", "Não foi possível buscar as cotações agora. O valor aparece pelo custo."));
  });
  return cartao;
}
