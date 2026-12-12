// V2-26: modo demonstração 100% local (fora da produção), sem gravar nem chamar o servidor.
import { dadosDeExemplo, NOME_EXEMPLO } from "./dados_exemplo.js";
import { hojeIso } from "./ui.js";

export const DEMO_ID = "__demo_local__";
const CHAVE_STORAGE = "guri.demo-local";

let estadoDemo = null;

function novoIdLocal() {
  return Array.from({ length: 24 }, () => Math.floor(Math.random() * 16).toString(16)).join("");
}

export function criarEstadoDemo(hoje = hojeIso()) {
  const base = dadosDeExemplo(hoje);
  return {
    hoje,
    carteira: { id: DEMO_ID, nome: `${NOME_EXEMPLO} · local`, papel: "dono" },
    movimentacoes: base.movimentacoes.map((m) => ({ ...m, id: novoIdLocal(), importacao: "demo" })),
    proventos: base.proventos.map((p) => ({ ...p, id: novoIdLocal(), importacao: "demo" })),
    aplicacoes: base.aplicacoes.map((a) => ({ ...a, id: novoIdLocal(), importacao: "demo" })),
    planos: [],
    classes: { ...base.classes },
    metas: { alvos: { acao: 35, fii: 20, etf: 15, renda_fixa: 30 }, limite_concentracao_pct: 20 },
  };
}

export function emDemoLocal() {
  if (estadoDemo) return true;
  if (typeof sessionStorage !== "undefined" && sessionStorage.getItem(CHAVE_STORAGE) === "1") {
    estadoDemo = criarEstadoDemo();
    return true;
  }
  return false;
}

export function ativarDemoLocal(hoje = hojeIso()) {
  estadoDemo = criarEstadoDemo(hoje);
  if (typeof sessionStorage !== "undefined") sessionStorage.setItem(CHAVE_STORAGE, "1");
  return estadoDemo.carteira;
}

export function desativarDemoLocal() {
  estadoDemo = null;
  if (typeof sessionStorage !== "undefined") sessionStorage.removeItem(CHAVE_STORAGE);
}

function calcularPainelDemo(d) {
  const porTicker = new Map();
  for (const m of d.movimentacoes) {
    const cur = porTicker.get(m.ticker) || { ticker: m.ticker, classe: d.classes[m.ticker] || m.classe || "acao", qtd: 0, custo_total: 0 };
    if (m.tipo === "C") {
      cur.qtd += Number(m.qtd);
      cur.custo_total += Number(m.qtd) * Number(m.preco) + Number(m.custos || 0);
    } else if (m.tipo === "V" && cur.qtd > 0) {
      const pm = cur.custo_total / cur.qtd;
      cur.qtd = Math.max(0, cur.qtd - Number(m.qtd));
      cur.custo_total = cur.qtd * pm;
    }
    porTicker.set(m.ticker, cur);
  }
  const posicoes = [...porTicker.values()].filter((p) => p.qtd > 0).map((p) => ({
    ...p,
    custo_total: Math.round(p.custo_total * 100) / 100,
    preco_medio: Math.round((p.custo_total / p.qtd) * 100) / 100,
  }));
  const por_classe = {};
  for (const p of posicoes) por_classe[p.classe] = Math.round(((por_classe[p.classe] || 0) + p.custo_total) * 100) / 100;
  const renda_fixa = d.aplicacoes.map((a) => ({
    ...a,
    // Premissas fictícias do demo: ganho líquido de 7%, IR de 15% sobre o ganho se tributável.
    bruto_hoje: Math.round(Number(a.valor) * (1 + 0.07 / (a.isento ? 1 : 0.85)) * 100) / 100,
    liquido_hoje: Math.round(Number(a.valor) * 1.07 * 100) / 100,
    liquido_vencimento: Math.round(Number(a.valor) * 1.24 * 100) / 100,
    aliquota_ir_vencimento: a.isento ? 0 : 0.15,
  }));
  const por_mes = {};
  const por_mes_status = {};
  const proximos = [];
  const recebidos = [];
  let recebido_12m = 0;
  for (const p of d.proventos) {
    const bruto = Math.round(Number(p.valor_por_cota) * Number(p.qtd) * 100) / 100;
    const liquido = p.tipo === "jcp" ? Math.round(bruto * 0.85 * 100) / 100 : bruto;
    const mes = String(p.data_pagamento).slice(0, 7);
    const status = p.confirmado ? "recebido" : (p.data_pagamento > d.hoje ? "a receber" : "a confirmar");
    const item = { ...p, bruto, liquido, status, natureza: "renda" };
    por_mes[mes] = Math.round(((por_mes[mes] || 0) + liquido) * 100) / 100;
    const st = por_mes_status[mes] || { recebido: 0, a_receber: 0 };
    if (status === "recebido") { st.recebido = Math.round((st.recebido + liquido) * 100) / 100; recebido_12m += liquido; recebidos.push(item); }
    else { st.a_receber = Math.round((st.a_receber + liquido) * 100) / 100; if (status === "a receber") proximos.push(item); }
    por_mes_status[mes] = st;
  }
  return {
    nome: d.carteira.nome,
    papel: "dono",
    posicoes,
    por_classe,
    custo_rv: Math.round(posicoes.reduce((a, x) => a + x.custo_total, 0) * 100) / 100,
    renda_fixa,
    valor_rf_hoje: Math.round(renda_fixa.reduce((a, x) => a + x.liquido_hoje, 0) * 100) / 100,
    apuracao: [],
    darfs: [],
    saldos_iniciais: {},
    pendencias: [],
    proventos: {
      por_mes, alertas: [], por_mes_status, recebido_12m: Math.round(recebido_12m * 100) / 100,
      capital_devolvido_12m: 0, proximos, a_confirmar: [], recebidos,
    },
    premissas: { cdi_aa: 0.141, ipca_12m: 0.045, data_referencia: d.hoje },
    premissas_desatualizadas: false,
    contagem: { movimentacoes: d.movimentacoes.length, proventos: d.proventos.length, aplicacoes: d.aplicacoes.length },
  };
}

function normalizar(texto) {
  return String(texto || "").normalize("NFD").replace(/[\u0300-\u036f]/g, "").trim().replace(/\s+/g, " ").toUpperCase();
}

// Grupos compartilhados no catálogo local. Sem consulta externa ou histórico de garantias.
const gruposDemo = new Map([
  ["BANCO PAN", "BTG PACTUAL"], ["ORAMA / BTG", "BTG PACTUAL"],
  ["BANCO XP", "XP"], ["XP INVESTIMENTOS", "XP"], ["RICO", "XP"], ["CLEAR", "XP"],
  ["AGORA INVESTIMENTOS", "BRADESCO"], ["ITAU UNIBANCO", "ITAU"], ["CAIXA ECONOMICA FEDERAL", "CAIXA"],
  ["NUBANK (NU FINANCEIRA)", "NUBANK"], ["PAGBANK (BANCO SEGURO)", "PAGBANK"],
]);

function garantiaDemo(aplicacoes) {
  const grupos = new Map();
  let inelegivel = 0, elegivel = 0, aposGrupos = 0;
  for (const a of aplicacoes) {
    const nome = normalizar(a.nome);
    const emissor = normalizar(a.emissor);
    const centavos = Math.round(a.bruto_hoje * 100);
    if (!(centavos > 0)) continue;
    const termos = nome.match(/[A-Z]+/g) || [];
    const tesouro = nome.includes("TESOURO") || emissor.includes("TESOURO") || /^(LTN|LFT|NTN)/.test(nome);
    const excluido = termos.some(t => /^(LF|LFS|LIG|CRI|CRA|DEBENTURES?|COE|FIDC|CCB|CDCA|FUNDO)$/.test(t));
    if (tesouro || excluido || !termos.some(t => /^(CDB|RDB|LCI|LCA|POUPANCA|LC|LCD|DPGE)$/.test(t))) {
      inelegivel += centavos;
      continue;
    }
    const grupo = gruposDemo.get(emissor) || emissor.replace(/^BANCO (?!DO BRASIL$)/, "") || "Não informado";
    grupos.set(grupo, (grupos.get(grupo) || 0) + centavos);
    elegivel += centavos;
  }
  const por_conglomerado = Array.from(grupos, ([conglomerado, valor]) => {
    const coberto = Math.min(valor, 25_000_000);
    aposGrupos += coberto;
    return { conglomerado, elegivel: valor / 100, coberto_grupo: coberto / 100, excesso_grupo: (valor - coberto) / 100 };
  });
  const garantia = Math.min(aposGrupos, 100_000_000);
  return {
    elegivel: elegivel / 100, inelegivel: inelegivel / 100, excesso_grupo: (elegivel - aposGrupos) / 100,
    excesso_global: (aposGrupos - garantia) / 100, garantia_bruta: garantia / 100, por_conglomerado,
    estimativa_incompleta: true, status_confirmacao: "NAO_CONFIRMADO",
    aviso: "NÃO CONFIRMADO: simulação local para um titular, sem confirmação de grupos ou histórico de garantias.",
  };
}

export function chamarDemo(metodo, caminho, { json } = {}) {
  if (!estadoDemo) estadoDemo = criarEstadoDemo();
  const d = estadoDemo;
  if (caminho === "/api/eu") {
    return { email: "demo.local@ficticio.invalid", nome: "Modo Demonstração (local)", admin: false, carteiras: [d.carteira] };
  }
  if (caminho.startsWith("/api/cotacoes")) {
    return {
      ativo: true, fonte: "demonstração local (fictícia)",
      cotacoes: {
        EFGH4: { preco: 38.5, quando: `${d.hoje}T15:00:00Z` },
        IMOB11: { preco: 102.0, quando: `${d.hoje}T15:00:00Z` },
        INDX11: { preco: 126.0, quando: `${d.hoje}T15:00:00Z` },
      },
      sem_cotacao: [],
    };
  }
  const base = `/api/carteiras/${DEMO_ID}`;
  if (caminho === `${base}/painel` && metodo === "GET") return calcularPainelDemo(d);
  if (caminho === `${base}/ativos` && metodo === "GET") return { ...d.classes };
  if (caminho === `${base}/membros` && metodo === "GET") {
    return { membros: [{ uid: "demo", email: "demo.local@ficticio.invalid", papel: "dono", voce: true }], convites: [] };
  }
  if (caminho === `${base}/auditoria` && metodo === "GET") return [];
  if (caminho === `${base}/importacoes` && metodo === "GET") return [];
  if (caminho === `${base}/rebalancear` && metodo === "POST") {
    const p = calcularPainelDemo(d);
    const total = p.custo_rv + p.valor_rf_hoje;
    const linhas = [
      ...Object.entries(p.por_classe).map(([classe, valor]) => ({
        classe, valor, pct: total ? Math.round((valor / total) * 1000) / 10 : 0,
        meta_pct: d.metas.alvos[classe] || 0, desvio_pct: 0, aportar: 0, pct_depois: 0,
      })),
      { classe: "renda_fixa", valor: p.valor_rf_hoje, pct: total ? Math.round((p.valor_rf_hoje / total) * 1000) / 10 : 0,
        meta_pct: d.metas.alvos.renda_fixa || 0, desvio_pct: 0, aportar: 0, pct_depois: 0 },
    ];
    return { metas: d.metas, situacao: { total, aporte: Number(json?.aporte || 0), linhas },
      riscos: { alertas: [], emissores: [] }, sem_cotacao: [], com_cotacao: false };
  }
  const mCol = caminho.match(new RegExp(`^${base}/registros/(movimentacoes|proventos|aplicacoes|planos)$`));
  if (mCol) {
    const col = mCol[1];
    if (metodo === "GET") return structuredClone(d[col] || []);
    if (metodo === "POST") {
      const id = novoIdLocal();
      d[col].push({ ...json, id, importacao: null });
      return { id };
    }
  }
  if (caminho === `${base}/metas` && metodo === "PUT") {
    d.metas = { ...d.metas, ...json };
    return { ok: true };
  }
  if (caminho === `${base}/risco-garantias` && metodo === "GET") {
    const p = calcularPainelDemo(d);
    const total = Math.round((p.custo_rv + p.valor_rf_hoje) * 100) / 100;
    const baseVal = Math.max(total, 10000);
    // Fatores exatos do motor em décimos de milionésimo, arredondando só no centavo final.
    const baseC = BigInt(Math.round(baseVal * 100));
    const aplicar = fator => Number((baseC * fator + 5_000_000n) / 10_000_000n) / 100;
    return {
      valor_total: total,
      com_cotacao: false,
      sem_cotacao: [],
      metricas_carteira: {
        observacoes: 0,
        dados_insuficientes: true,
        retorno_acumulado: null,
        drawdown_maximo: null,
        volatilidade_anual: null,
        aviso: "Demonstração local sem histórico mensal real suficiente para volatilidade.",
      },
      estresse_anos_ruins: [
        { id: "choque_inicial", nome: "Choque inicial e recuperação parcial (sintético)", sintetico: true,
          valor_base: baseVal, saldo_final: aplicar(7_500_000n),
          retorno_acumulado: -0.25, drawdown_maximo: -0.4, maior_queda: aplicar(4_000_000n), volatilidade_anual: 0.490593 },
        { id: "crise_credito_2008", nome: "Crise de crédito estilizada (formato 2008, sintético)", sintetico: true,
          valor_base: baseVal, saldo_final: aplicar(7_144_929n),
          retorno_acumulado: -0.285507, drawdown_maximo: -0.40951, maior_queda: aplicar(4_504_610n), volatilidade_anual: 0.261116 },
        { id: "recuperacao_v_2020", nome: "Choque e recuperação em V estilizados (formato 2020, sintético)", sintetico: true,
          valor_base: baseVal, saldo_final: baseVal,
          retorno_acumulado: 0, drawdown_maximo: -0.36, maior_queda: aplicar(3_600_000n), volatilidade_anual: 0.47194 },
      ],
      garantia_fgc: garantiaDemo(p.renda_fixa),
      concentracao: { total, emissores: [], alertas: [] },
    };
  }
  return { ok: true };
}
