// Gráficos simples em SVG, sem bibliotecas externas.
import { el, fmt, tabela } from "./ui.js";

const NS = "http://www.w3.org/2000/svg";
export const CORES = ["#1d4e6f", "#1f7a63", "#b8902f", "#7a8ea3", "#9b5d73", "#4f8fb8"];

function s(tag, attrs = {}, ...filhos) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
  for (const f of filhos) e.append(f instanceof Node ? f : document.createTextNode(String(f)));
  return e;
}

// Barra empilhada horizontal: partes de um todo (composição da carteira).
export function composicao(itens) {
  const total = itens.reduce((a, i) => a + i.valor, 0);
  if (!total) return el("p", { class: "vazio" }, "Sem posições ainda.");
  const svg = s("svg", { viewBox: "0 0 600 34", role: "img", "aria-label": "Composição da carteira" });
  let x = 0;
  itens.forEach((i, k) => {
    const w = (i.valor / total) * 600;
    const r = s("rect", { x, y: 4, width: Math.max(w - 2, 0), height: 26, rx: 4, fill: CORES[k % CORES.length] });
    r.append(s("title", {}, `${i.rotulo}: ${fmt.brl(i.valor)} (${fmt.pct(i.valor / total)})`));
    svg.append(r);
    x += w;
  });
  const legenda = el("div", { class: "legenda" }, itens.map((i, k) => {
    const sp = el("span", {}, `${i.rotulo}: ${fmt.brl(i.valor)} (${fmt.pct(i.valor / total)})`);
    sp.style.setProperty("--cor", CORES[k % CORES.length]);
    return sp;
  }));
  return el("div", { class: "grafico" }, svg, legenda);
}

// Colunas por mês (proventos líquidos), com o recebido embaixo e o a receber em cima.
export function colunasMensais(pares) {
  if (!pares.length) return el("p", { class: "vazio" }, "Sem proventos registrados.");
  const W = 600, H = 190, base = 160, topo = 14;
  const max = Math.max(...pares.map((p) => p.recebido + p.aReceber), 1);
  const passo = W / pares.length;
  const largura = Math.min(passo * 0.64, 56);
  const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Proventos líquidos por mês" });
  svg.append(s("line", { x1: 0, x2: W, y1: base, y2: base, stroke: "currentColor", "stroke-opacity": 0.35 }));
  pares.forEach((p, k) => {
    const x = k * passo + (passo - largura) / 2;
    let y = base;
    [["recebido", "#1f7a63", "recebido"], ["aReceber", "#b8902f", "a receber"]].forEach(([chave, cor, nome]) => {
      if (!p[chave]) return;
      const h = ((base - topo) * p[chave]) / max;
      y -= h;
      const r = s("rect", { x, y, width: largura, height: Math.max(h - 1, 1), rx: 3, fill: cor });
      r.append(s("title", {}, `${fmt.mes(p.mes)}: ${fmt.brl(p[chave])} ${nome}`));
      svg.append(r);
    });
    if (pares.length <= 14 || k % 2 === 0) {
      svg.append(s("text", { x: x + largura / 2, y: base + 18, "text-anchor": "middle", "font-size": 11, fill: "currentColor" }, fmt.mes(p.mes)));
    }
  });
  svg.append(s("text", { x: 2, y: 11, "font-size": 11, fill: "currentColor" }, `máx. ${fmt.brl(max)}`));
  const legenda = el("div", { class: "legenda" });
  const a = el("span", {}, "Recebido");
  a.style.setProperty("--cor", "#1f7a63");
  const b = el("span", {}, "A receber");
  b.style.setProperty("--cor", "#b8902f");
  legenda.append(a, b);
  const valores = el("details", { class: "tabela-grafico" }, el("summary", {}, "Ver os valores em tabela"),
    tabela([{ titulo: "Mês", valor: (p) => fmt.mes(p.mes) },
      { titulo: "Recebido", num: true, valor: (p) => fmt.brl(p.recebido) },
      { titulo: "A receber", num: true, valor: (p) => fmt.brl(p.aReceber) }], pares));
  return el("div", { class: "grafico" }, svg, legenda, valores);
}
