// Vários arquivos de uma vez: o nome de cada formato reconhecido, a lista do que entrou e a
// conferência das quantidades com a Posição da B3 (que não vira lançamento: não traz preço médio).
import { caixa, el, fmt, tabela } from "../ui.js";
import { formPosicaoDeAntes, formRendaFixa } from "./lancar_da_b3.js";

export const MAX_ARQUIVOS = 10;

export const NOMES_FORMATO = {
  b3_negociacao: "Negociação da B3",
  b3_movimentacao: "Movimentação da B3",
  b3_proventos_recebidos: "Proventos recebidos da B3",
  b3_eventos: "Proventos a receber da B3",
  b3_posicao: "Posição da B3",
  nota_corretagem: "Nota de corretagem",
  automatico: "Planilha reconhecida pelas colunas",
  generico: "Planilha com as colunas que você indicou",
  modelo_movimentacoes: "Modelo do app: compras e vendas",
  modelo_proventos: "Modelo do app: proventos",
  modelo_aplicacoes: "Modelo do app: renda fixa",
};
export const nomeDoFormato = (f) => NOMES_FORMATO[f] || f;

const plural = (n, um, varios) => `${fmt.num(n)} ${n === 1 ? um : varios}`;

// "4 compras e vendas, 34 proventos" a partir da resposta da análise
export function conteudoDoArquivo(r) {
  if (r.formato === "b3_posicao") {
    return `${plural((r.posicao || []).length, "ativo", "ativos")} para conferir` +
      ((r.renda_fixa_b3 || []).length ? ` e ${plural(r.renda_fixa_b3.length, "título", "títulos")} de renda fixa` : "");
  }
  const movs = r.movimentacoes || (r.destino === "movimentacoes" ? r.registros : []);
  const provs = r.proventos || (r.destino === "proventos" ? r.registros : []);
  const aplics = r.destino === "aplicacoes" ? r.registros : [];
  const partes = [
    movs.length ? plural(movs.length, "compra, venda ou evento", "compras, vendas e eventos") : null,
    provs.length ? plural(provs.length, "provento", "proventos") : null,
    aplics.length ? plural(aplics.length, "aplicação", "aplicações") : null,
  ].filter(Boolean);
  return partes.length ? partes.join(", ") : "nada para importar";
}

export function listaDeArquivos(itens, { semFormato = [], falhas = [] } = {}) {
  return el("div", {},
    el("ul", { class: "lista-arquivos" }, itens.map(({ arquivo, r }) => el("li", {},
      el("strong", {}, arquivo.name), el("span", { class: "etiqueta verde" }, nomeDoFormato(r.formato)),
      el("span", { class: "suave" }, conteudoDoArquivo(r))))),
    semFormato.length ? caixa("alerta", el("strong", {}, "Não reconheci: "), semFormato.map((x) => x.arquivo.name).join(", "),
      ". Você pode dizer o que cada coluna significa.") : null,
    falhas.length ? caixa("erro", el("strong", {}, "Não consegui ler: "),
      falhas.map((x) => `${x.arquivo.name} (${x.erro})`).join("; ")) : null);
}

// Mesma chave que o servidor usa para reconhecer repetidos (CHAVE_LOGICA em api/servicos.py).
const CHAVES = {
  movimentacoes: ["data", "ticker", "tipo", "qtd", "preco", "fator"],
  proventos: ["ticker", "tipo", "data_pagamento", "valor_por_cota", "qtd"],
  aplicacoes: ["nome", "tipo", "valor", "inicio", "vencimento", "taxa_aa", "pct_cdi"],
};
const PADRAO = { fator: null, taxa_aa: 0, pct_cdi: 100 };
const chave = (x, campos) => JSON.stringify(campos.map((c) => {
  const v = x[c] ?? PADRAO[c] ?? null;
  return typeof v === "number" ? Number(v.toFixed(6)) : typeof v === "string" ? v.trim().toUpperCase() : v;
}));

// A linha que aparece em dois arquivos do lote (Movimentação e Proventos recebidos, por exemplo)
// fica só na do primeiro; linhas iguais dentro do mesmo arquivo continuam valendo. Se a repetida
// diz que o provento já foi pago, a que ficou passa a dizer também. Devolve [linhas, quantas saíram].
export function semRepetidosNoLote(linhas, colecao) {
  const campos = CHAVES[colecao];
  const vistas = new Map(); // chave -> linhas de arquivos anteriores ainda sem par
  const ficam = [];
  let tirados = 0;
  for (const k of [...new Set(linhas.map((x) => x._i))]) {
    const doArquivo = linhas.filter((x) => x._i === k);
    const novas = [];
    for (const x of doArquivo) {
      const fila = vistas.get(chave(x, campos)) || [];
      if (fila.length) {
        const par = fila.shift();
        if (x.confirmado && !par.confirmado) par.confirmado = true;
        tirados += 1;
      } else novas.push(x);
    }
    novas.forEach((x) => { const c = chave(x, campos); vistas.set(c, [...(vistas.get(c) || []), x]); });
    ficam.push(...novas);
  }
  return [ficam, tirados];
}

// Diferenças de quantidade entre a Posição da B3 e o que o app calcula com os lançamentos.
export function conferirPosicao(b3, app) {
  const naB3 = Object.fromEntries(b3.map((p) => [p.ticker, p.qtd]));
  const noApp = Object.fromEntries(app.map((p) => [p.ticker, p.qtd]));
  const tickers = [...new Set([...Object.keys(naB3), ...Object.keys(noApp)])].sort();
  const diferentes = tickers.map((t) => ({ ticker: t, b3: naB3[t] || 0, app: noApp[t] || 0 }))
    .filter((x) => Math.abs(x.b3 - x.app) > 1e-6);
  return { iguais: tickers.length - diferentes.length, diferentes };
}

function motivo(x) {
  if (!x.app) return "Sem histórico no app: lance a posição de antes do app em Impostos ou importe a Negociação desde a primeira compra.";
  if (!x.b3) return "A B3 não mostra este ativo hoje: falta uma venda ou transferência nos arquivos.";
  if (x.b3 > x.app) return "Faltam compras, bonificações ou desdobramentos de antes do período dos arquivos.";
  return "Falta uma venda, transferência ou grupamento nos arquivos.";
}

// opcoes.carteira e opcoes.aoLancar ligam os atalhos de lançamento (quem só lê não vê);
// opcoes.lancadas guarda os títulos de renda fixa já lançados, para a tela redesenhada lembrar.
export function cartaoConferencia(posicaoB3, posicoesApp, rendaFixaB3 = [], { carteira, aoLancar, lancadas = new Set() } = {}) {
  const { iguais, diferentes } = conferirPosicao(posicaoB3, posicoesApp);
  const pode = Boolean(carteira && aoLancar && carteira.papel !== "leitor");
  const classeNaB3 = Object.fromEntries(posicaoB3.map((p) => [p.ticker, p.classe]));
  const formulario = el("div", { class: "formulario-conferencia" });
  const abrir = (form) => {
    formulario.replaceChildren(form);
    form.querySelector("input:not([type=hidden]), select")?.focus();
  };
  const acao = (x) => {
    if (!pode || x.b3 <= x.app) return "";
    const b = el("button", { type: "button", class: "secundario fino" }, "Lançar o que falta");
    b.addEventListener("click", () => abrir(formPosicaoDeAntes(carteira, { ticker: x.ticker, classe: classeNaB3[x.ticker],
      falta: Math.round((x.b3 - x.app) * 1e6) / 1e6 }, aoLancar)));
    return b;
  };
  const itemRf = (t, k) => {
    const texto = [`${t.nome}${t.indexador ? ` (${t.indexador})` : ""}`, t.vencimento ? `, vence em ${fmt.data(t.vencimento)}` : "",
      t.valor ? `, hoje ${fmt.brl(t.valor)}` : ""];
    if (lancadas.has(k)) return el("li", {}, texto, " ", el("span", { class: "etiqueta verde" }, "lançado"));
    if (!pode) return el("li", {}, texto);
    const lugar = el("div", {});
    const b = el("button", { type: "button", class: "secundario fino" }, "Lançar");
    b.addEventListener("click", () => {
      lugar.replaceChildren(formRendaFixa(carteira, t, async () => { lancadas.add(k); await aoLancar(); }));
      lugar.querySelector("input")?.focus();
    });
    return el("li", {}, texto, " ", b, lugar);
  };
  return el("section", { class: "cartao conferencia" }, el("h2", {}, "Conferência com a posição da B3"),
    diferentes.length
      ? [caixa("alerta", `${plural(diferentes.length, "ativo está", "ativos estão")} com quantidade diferente da B3`,
          iguais ? ` (${plural(iguais, "outro bate", "outros batem")}).` : ".",
          pode ? " Para o que falta, use \u201cLançar o que falta\u201d: a quantidade da B3 já vem preenchida." : ""),
        tabela([
          { titulo: "Ativo", valor: (x) => x.ticker },
          { titulo: "Na B3", num: true, valor: (x) => fmt.num(x.b3) },
          { titulo: "No app", num: true, valor: (x) => fmt.num(x.app) },
          { titulo: "O que pode ser", valor: motivo },
          ...(pode ? [{ titulo: "", valor: acao }] : []),
        ], diferentes), formulario]
      : caixa("ok", iguais === 1 ? "A quantidade do único ativo bate com a posição da B3."
        : `As quantidades dos ${fmt.num(iguais)} ativos batem com a posição da B3.`),
    rendaFixaB3.length ? [el("h3", {}, "Renda fixa na B3"),
      el("p", { class: "pequeno" }, "A B3 não informa o valor aplicado nem a taxa.",
        pode ? " Clique em Lançar: o resto já vem preenchido." : ""),
      el("ul", { class: "lista-simples" }, rendaFixaB3.map(itemRf))] : null);
}
