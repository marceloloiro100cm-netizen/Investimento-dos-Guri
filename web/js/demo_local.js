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
    patrimonio_ampliado: {
      bens: [
        {
          id: "demo-imovel-1",
          categoria: "imovel",
          nome: "Apartamento Exemplo (fictício)",
          valor_original: 320000,
          moeda: "BRL",
          data_avaliacao: hoje,
          liquidez: "baixa",
          instituicao: "",
          observacao: "Valor ilustrativo",
        },
        {
          id: "demo-ext-1",
          categoria: "exterior",
          nome: "ETF Global Fictício",
          valor_original: 5000,
          moeda: "USD",
          cambio_brl: 5.5,
          data_avaliacao: hoje,
          liquidez: "alta",
          instituicao: "Corretora Exemplo",
          observacao: "",
        },
      ],
      passivos: [
        {
          id: "demo-fin-1",
          categoria: "financiamento_imobiliario",
          nome: "Financiamento Exemplo",
          saldo_devedor: 90000,
          taxa_juros_aa: 0.095,
          bem_vinculado_id: "demo-imovel-1",
          data_referencia: hoje,
          instituicao: "Banco Exemplo",
          observacao: "",
        },
      ],
      ia_educativa_opt_in: false,
    },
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
  if (caminho === `${base}/patrimonio-ampliado` && metodo === "GET") {
    const p = calcularPainelDemo(d);
    const pa = d.patrimonio_ampliado;
    const bensAval = pa.bens.map((b) => ({
      id: b.id, nome: b.nome, categoria: b.categoria, moeda: b.moeda,
      cambio_efetivo: b.moeda === "BRL" ? 1 : Number(b.cambio_brl || 1),
      valor_brl: Math.round(Number(b.valor_original) * (b.moeda === "BRL" ? 1 : Number(b.cambio_brl || 1)) * 100) / 100,
    }));
    const porCat = { imovel: 0, previdencia: 0, exterior: 0, outros_bens: 0 };
    let expCambial = 0;
    let alertaMoeda = false;
    for (const b of bensAval) {
      porCat[b.categoria] = Math.round(((porCat[b.categoria] || 0) + b.valor_brl) * 100) / 100;
      if (b.moeda !== "BRL") { expCambial = Math.round((expCambial + b.valor_brl) * 100) / 100; alertaMoeda = true; }
    }
    const totalBens = Math.round(bensAval.reduce((a, b) => a + b.valor_brl, 0) * 100) / 100;
    const totalPassivos = Math.round(pa.passivos.reduce((a, x) => a + Number(x.saldo_devedor), 0) * 100) / 100;
    const cartFin = Math.round((p.custo_rv + p.valor_rf_hoje) * 100) / 100;
    const bruto = Math.round((cartFin + totalBens) * 100) / 100;
    const liq = Math.round((bruto - totalPassivos) * 100) / 100;
    const blocos = [
      ["renda_variavel_b3", "Renda variável (B3)", p.custo_rv],
      ["renda_fixa_br", "Renda fixa", p.valor_rf_hoje],
      ["imovel", "Imóveis", porCat.imovel],
      ["previdencia", "Previdência (PGBL/VGBL)", porCat.previdencia],
      ["exterior", "Exterior", porCat.exterior],
      ["outros_bens", "Outros bens", porCat.outros_bens],
    ].filter(([, , v]) => v > 0).sort((a, b) => b[2] - a[2]).map(([bloco, rotulo, valor]) => ({
      bloco, rotulo, valor, pct: bruto > 0 ? Math.round((valor / bruto) * 10000) / 100 : 0,
    }));
    const bensVinculados = bensAval.map((b) => {
      const sd = Math.round(pa.passivos.filter((x) => x.bem_vinculado_id === b.id).reduce((a, x) => a + Number(x.saldo_devedor), 0) * 100) / 100;
      return sd > 0 ? { bem_id: b.id, nome: b.nome, categoria: b.categoria, valor_brl: b.valor_brl, saldo_devedor_vinculado: sd, valor_liquido_bem: Math.round((b.valor_brl - sd) * 100) / 100 } : null;
    }).filter(Boolean);
    const limiteReg = {
      tipo: "explicacao_educativa",
      escopo_cvm: "descritivo_educativo_res_cvm_19_art_1_par_2",
      parecer_juridico_cvm: "pendente",
      nao_e_recomendacao: true,
      nao_executa_ordens: true,
      envio_externo_padrao: false,
      texto: "Explicação educativa e resumo descritivo dos dados informados; não é consultoria nem recomendação individual de investimento (Res. CVM 19/2021).",
      dossie: "docs/DOSSIE_CVM_ASSESSORIA.md",
    };
    return {
      bens: structuredClone(pa.bens),
      passivos: structuredClone(pa.passivos),
      ia_educativa_opt_in: Boolean(pa.ia_educativa_opt_in),
      consolidado: {
        valor_rv: p.custo_rv, valor_rf_hoje: p.valor_rf_hoje, carteira_financeira: cartFin,
        total_bens_fora_b3: totalBens, patrimonio_bruto: bruto, total_passivos: totalPassivos, patrimonio_liquido: liq,
        por_categoria: porCat, previdencia_resumo: { pgbl: 0, vgbl: 0, total: 0 },
        bens_avaliados: bensAval, bens_vinculados: bensVinculados, composicao_bruta: blocos,
        indice_endividamento_pct: bruto > 0 ? Math.round((totalPassivos / bruto) * 10000) / 100 : null,
        exposicao_cambial_brl: expCambial, exposicao_cambial_pct: bruto > 0 ? Math.round((expCambial / bruto) * 10000) / 100 : 0,
        alerta_moeda_manual: alertaMoeda,
        aviso_moeda_manual: alertaMoeda ? "O câmbio dos bens em moeda estrangeira foi informado manualmente na demonstração." : null,
        liquidez_bens_fora_b3: { alta: 0, media: 0, baixa: totalBens },
        itens_desatualizados: [], sem_cotacao: [], com_cotacao: false,
        como_chegou: { valor_rv: p.custo_rv, valor_rf_hoje: p.valor_rf_hoje, carteira_financeira: cartFin, total_bens_fora_b3: totalBens, total_passivos: totalPassivos, patrimonio_bruto: bruto, patrimonio_liquido: liq, sem_cotacao: [], origem_precos: "Dados fictícios de demonstração local." },
      },
      ia_educativa: { disponivel: true, provedor: "local_deterministico", opt_in: Boolean(pa.ia_educativa_opt_in), envio_externo: false, limite_regulatorio: limiteReg },
    };
  }
  if (caminho === `${base}/patrimonio-ampliado` && metodo === "PUT") {
    const bens = (json?.bens || []).map((b) => ({ ...b, id: b.id || novoIdLocal() }));
    const passivos = (json?.passivos || []).map((p) => ({ ...p, id: p.id || novoIdLocal() }));
    d.patrimonio_ampliado = { bens, passivos, ia_educativa_opt_in: Boolean(json?.ia_educativa_opt_in) };
    return { ok: true, bens: bens.length, passivos: passivos.length, ia_educativa_opt_in: d.patrimonio_ampliado.ia_educativa_opt_in };
  }
  if (caminho === `${base}/ia-educativa/explicar` && metodo === "POST") {
    if (!d.patrimonio_ampliado.ia_educativa_opt_in) {
      const err = new Error("Ative o assistente educativo nas opções desta carteira antes de consultar.");
      err.status = 403;
      err.dados = { codigo: "ia_opt_in_requerido" };
      throw err;
    }
    const q = String(json?.pergunta || "").normalize("NFKD").replace(/[\u0300-\u036f]/g, "").toLowerCase();
    const bloqueado = /\b(devo|vale a pena|indique|recomende|melhor|onde investir|como investir|retorno garantido)\b/.test(q);
    return {
      modo: "local_deterministico",
      enviou_dados_externos: false,
      topico: json?.topico || "resumo_patrimonio",
      bloqueado_regulatorio: bloqueado,
      titulo: bloqueado ? "Pedido fora do escopo educativo" : "Explicação educativa (demonstração local)",
      resumo: bloqueado
        ? "Este assistente oferece apenas explicações educativas e não recomenda compra, venda ou alocação personalizada (Res. CVM 19/2021)."
        : "Resumo descritivo local sobre composição patrimonial, liquidez e passivos fictícios, sem envio de dados externos.",
      pontos_educativos: ["Patrimônio líquido é o total de ativos menos o saldo devedor de passivos."],
      referencias_internas: ["glossario.html#reserva", "#/calculadoras"],
      contexto_utilizado: {},
      limite_regulatorio: { tipo: "explicacao_educativa", nao_e_recomendacao: true, envio_externo_padrao: false },
    };
  }
  return { ok: true };
}
