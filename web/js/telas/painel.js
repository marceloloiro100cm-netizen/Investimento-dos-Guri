import { api } from "../api.js";
import { colunasMensais, composicao } from "../graficos.js";
import { ajudaDaTela, CLASSES, caixa, dinheiro, el, fmt, seletor, tabela, TIPOS_PROV, TIPOS_RF, trocar } from "../ui.js";
import { iniciarTour } from "../tour.js";
import { cartaoPosicoes } from "./mercado.js";
import { cartaoMetas, cartaoObjetivos, cartaoRiscoGarantias } from "./metas.js";

// UX08: cada indicador abre "Como chegou", com a conta e as parcelas.
function kpi(rotulo, valor, nota, detalhe) {
  return el("div", { class: "cartao kpi" }, el("div", { class: "rotulo" }, rotulo), el("div", { class: "valor" }, valor),
    nota ? el("div", { class: "nota" }, nota) : null,
    detalhe ? el("details", { class: "kpi-detalhe" }, el("summary", {}, "Como chegou"), detalhe) : null);
}

function listaValores(itens, vazio) {
  if (!itens.length) return el("p", { class: "pequeno suave" }, vazio);
  return el("ul", { class: "lista-valores" }, itens.map(([rotulo, v]) => el("li", {}, el("span", {}, rotulo), dinheiro(v))));
}

export function detalhesDosIndicadores(p, darfsAbertos) {
  const porClasse = Object.entries(p.por_classe).sort((a, b) => b[1] - a[1]).map(([k, v]) => [CLASSES[k] || k, v]);
  const rf = [...p.renda_fixa].sort((a, b) => b.liquido_hoje - a.liquido_hoje);
  const meses = Object.entries(p.proventos.por_mes_status).filter(([, v]) => v.recebido > 0).slice(-12).reverse()
    .map(([m, v]) => [fmt.mes(m), v.recebido]);
  return {
    rv: el("div", {}, el("p", { class: "pequeno" }, "Soma do custo de compra (preço médio × quantidade) das posições abertas. A conta pelas cotações do dia fica no cartão Posições."),
      listaValores(porClasse, "Nenhuma posição aberta.")),
    rf: el("div", {}, el("p", { class: "pequeno" }, "Cada aplicação corrigida pelas premissas de CDI e IPCA até hoje, já sem IR e IOF de um resgate hoje."),
      listaValores(rf.slice(0, 6).map((x) => [x.nome, x.liquido_hoje]), "Nenhuma aplicação."),
      rf.length > 6 ? el("p", { class: "pequeno suave" }, `e mais ${rf.length - 6}.`) : null),
    proventos: el("div", {}, el("p", { class: "pequeno" }, "Proventos líquidos recebidos (confirmados) nos últimos 12 meses. Amortizações e devoluções de capital não entram."),
      listaValores(meses, "Nada recebido em 12 meses.")),
    darfs: el("div", {}, el("p", { class: "pequeno" }, "Soma dos DARFs ainda não pagos com vencimento de hoje em diante."),
      listaValores(darfsAbertos.map((d) => [`${fmt.mes(d.mes)} · vence ${fmt.data(d.vencimento)}`, d.darf]), "Nenhum DARF a vencer.")),
  };
}

// UX09: o gráfico de proventos com o período escolhido.
export function proventosPorPeriodo(porMesStatus, padrao, colunasMensais) {
  const periodo = seletor({ 6: "6 meses", 12: "12 meses", 24: "24 meses" }, String(padrao), { "aria-label": "Período do gráfico" });
  const area = el("div", {});
  const desenhar = () => trocar(area, colunasMensais(Object.entries(porMesStatus).slice(-Number(periodo.value))
    .map(([m, v]) => ({ mes: m, recebido: v.recebido, aReceber: v.a_receber }))));
  periodo.addEventListener("change", desenhar);
  desenhar();
  return { periodo, area };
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
        "#/lancamentos", "Lançar à mão", true)),
    el("p", { class: "pequeno suave" }, "Quer ver o app funcionando antes? Crie uma carteira de exemplo, com dados fictícios, no seletor de carteira (+ Nova carteira)."));
}

const plural = (n, um, varios) => `${n} ${n === 1 ? um : varios}`;

// UX07: tudo o que pede ação, num lugar só, com o atalho para a tela que resolve.
export function centralDePendencias(p) {
  const darfsVencidos = p.darfs.filter((d) => d.situacao === "vencida");
  const proximoDarf = p.darfs.filter((d) => d.situacao === "a pagar")
    .sort((a, b) => a.vencimento.localeCompare(b.vencimento))[0];
  const aConfirmar = (p.proventos.a_confirmar || []).length;
  const ativosFaltando = [...new Set((p.pendencias || []).map((x) => x.ticker))];
  const itens = [
    darfsVencidos.length ? [`${plural(darfsVencidos.length, "DARF vencido", "DARFs vencidos")} sem pagamento marcado. `
      + "Se já pagou, marque; se não, o Sicalc da Receita calcula multa e juros.", "#/impostos", "Ver DARFs", true] : null,
    proximoDarf ? [el("span", {}, "DARF de ", dinheiro(proximoDarf.darf), ` vence em ${fmt.data(proximoDarf.vencimento)}.`),
      "#/impostos", "Ver DARF"] : null,
    ativosFaltando.length ? [`Faltam compras no histórico de ${plural(ativosFaltando.length, "ativo", "ativos")}: `
      + `${ativosFaltando.slice(0, 4).join(", ")}${ativosFaltando.length > 4 ? "…" : ""}. O DARF desses meses está provisório.`,
    "#/lancamentos", "Lançar compras", true] : null,
    aConfirmar ? [`${plural(aConfirmar, "provento", "proventos")} com data de pagamento passada, a confirmar.`,
      "#/proventos", "Confirmar"] : null,
  ].filter(Boolean);
  if (!itens.length) return null;
  return el("section", { class: "cartao pendencias", "aria-labelledby": "titulo-pendencias" },
    el("h2", { id: "titulo-pendencias" }, `Precisa da sua atenção (${itens.length})`),
    el("ul", {}, itens.map(([texto, href, rotulo, urgente]) => el("li", { class: urgente ? "urgente" : undefined },
      el("span", {}, texto), el("a", { class: "botao fino secundario", href }, rotulo)))));
}

// UX64: a carteira em poucas frases, para quem não quer ler tabela.
export function resumoEmTexto(p, comp) {
  const total = comp.reduce((a, c) => a + c.valor, 0);
  const maior = comp[0];
  const proximoDarf = p.darfs.filter((d) => d.situacao === "a pagar")
    .sort((a, b) => a.vencimento.localeCompare(b.vencimento))[0];
  const vencidos = p.darfs.filter((d) => d.situacao === "vencida").length;
  const frases = [
    p.posicoes.length ? el("span", {}, `Em renda variável, ${plural(p.posicoes.length, "ativo", "ativos")} com custo de compra de `,
      dinheiro(p.custo_rv), ". ") : null,
    p.renda_fixa.length ? el("span", {}, `Em renda fixa, ${plural(p.renda_fixa.length, "aplicação", "aplicações")} que valem cerca de `,
      dinheiro(p.valor_rf_hoje), " líquidos hoje. ") : null,
    total && maior ? `A maior parte está em ${maior.rotulo} (${fmt.pct(maior.valor / total)}). ` : null,
    el("span", {}, "Nos últimos 12 meses entraram ", dinheiro(p.proventos.recebido_12m), " de proventos líquidos",
      p.proventos.proximos.length ? `, e há ${plural(p.proventos.proximos.length, "pagamento", "pagamentos")} a receber. ` : ". "),
    vencidos ? `${plural(vencidos, "DARF está vencido", "DARFs estão vencidos")} sem pagamento marcado.`
      : proximoDarf ? el("span", {}, "O próximo DARF, de ", dinheiro(proximoDarf.darf), `, vence em ${fmt.data(proximoDarf.vencimento)}.`)
        : "Nenhum DARF a pagar.",
  ];
  return el("p", { class: "resumo-texto" }, frases);
}

function ajudaPainel() {
  const tour = el("button", { type: "button", class: "link" }, "Fazer um tour pelo app");
  tour.addEventListener("click", iniciarTour);
  return el("div", {}, ajudaDaTela([
    "O cartão \"Precisa da sua atenção\" junta o que pede ação, com o atalho para a tela que resolve.",
    "Cada número grande abre \"Como chegou\", com a conta e as parcelas.",
    "Renda variável aparece pelo custo de compra; o valor de mercado fica no cartão Posições.",
    el("span", {}, "Primeira vez aqui? ", tour, "."),
  ], [["preco-medio", "Preço médio"], ["darf", "DARF"], ["a-confirmar", "A confirmar"]]));
}

// V2-19: cartão de rentabilidade (XIRR/TIR, TWR mensal e benchmarks), sem usar .kpi para preservar o layout principal.
export function cartaoRetornos(carteira) {
  const corpo = el("div", {}, el("p", { class: "suave pequeno" }, "Calculando XIRR e TWR da carteira…"));
  const cartao = el("section", { class: "cartao", id: "retornos" }, el("h2", {}, "Rentabilidade (XIRR e TWR)"), corpo);
  api.retornos(carteira.id).then((r) => {
    const xirrVal = r.xirr && r.xirr.taxa !== null ? `${fmt.pct(r.xirr.taxa)} ao ano` : "Sem base";
    const twrVal = r.twr_acumulado !== null ? fmt.pct(r.twr_acumulado) : "Sem base";
    const baseTxt = r.base === "mercado" ? "pelo valor de mercado" : r.base === "mista" ? "mista (mercado onde há cotação)" : "pelo custo de compra";
    const periodo = seletor({ 6: "6 meses", 12: "12 meses", 24: "24 meses", 36: "Até 36 meses" }, "12",
      { "aria-label": "Período da evolução mensal" });
    const areaTabela = el("div", {});
    const desenharSerie = () => {
      const fatia = (r.evolucao_mensal || []).slice(-Number(periodo.value));
      trocar(areaTabela, tabela([
        { titulo: "Mês", valor: (s) => fmt.mes(s.mes) },
        { titulo: "Aportes líq.", num: true, valor: (s) => fmt.brl(s.aportes) },
        { titulo: "Patrimônio fim", num: true, valor: (s) => fmt.brl(s.valor_fim) },
        { titulo: "Retorno mês (Dietz)", num: true, valor: (s) => (s.retorno === null ? "sem base" : fmt.pct(s.retorno)) },
        { titulo: "TWR acumulado", num: true, valor: (s) => fmt.pct(s.acumulado) },
      ], fatia, { vazio: "Sem meses suficientes para a série de evolução." }));
    };
    periodo.addEventListener("change", desenharSerie);
    desenharSerie();

    corpo.replaceChildren(
      el("p", { class: "pequeno" },
        el("strong", {}, "TIR anual (XIRR): "), xirrVal, " · ",
        el("strong", {}, "TWR acumulado: "), twrVal, ` · Base: ${baseTxt}.`),
      r.xirr && r.xirr.aviso ? caixa("alerta", r.xirr.aviso) : null,
      r.xirr && r.xirr.taxa === null && r.xirr.motivo ? el("p", { class: "suave pequeno" }, `TIR indisponível: ${r.xirr.motivo}.`) : null,
      r.benchmarks && r.benchmarks.length ? el("div", {},
        el("h3", {}, "Comparação com benchmarks (meses em comum)"),
        tabela([
          { titulo: "Índice", valor: (b) => b.nome },
          { titulo: "Meses", num: true, valor: (b) => String(b.meses) },
          { titulo: "Carteira", num: true, valor: (b) => fmt.pct(b.carteira) },
          { titulo: "Índice", num: true, valor: (b) => fmt.pct(b.benchmark) },
          { titulo: "Excesso", num: true, valor: (b) => fmt.pct(b.excesso) },
        ], r.benchmarks),
        el("p", { class: "suave pequeno" }, `Fonte dos índices: ${r.fonte_benchmarks}.`)) : null,
      el("div", { class: "titulo-linha" }, el("h3", {}, "Evolução mensal"), periodo),
      areaTabela,
      el("details", { class: "kpi-detalhe" }, el("summary", {}, "Como chegou"),
        el("p", { class: "pequeno" }, "XIRR considera as datas de cada compra, venda, aplicação em renda fixa, provento confirmado e o patrimônio atual. "
          + "TWR encadeia os retornos mensais (Modified Dietz) descontando o efeito do tamanho dos aportes.")),
    );
  }).catch((e) => {
    corpo.replaceChildren(caixa("alerta", `Não foi possível calcular a rentabilidade agora: ${e.message || e}`));
  });
  return cartao;
}

export async function telaPainel({ carteira }) {
  const p = await api.painel(carteira.id);
  const grafico = proventosPorPeriodo(p.proventos.por_mes_status, 12, colunasMensais);
  const darfsAbertos = p.darfs.filter((d) => d.situacao === "a pagar");
  const darfsVencidos = p.darfs.filter((d) => d.situacao === "vencida");
  const comp = [
    ...Object.entries(p.por_classe).map(([k, v]) => ({ rotulo: CLASSES[k] || k, valor: v })),
    ...(p.valor_rf_hoje ? [{ rotulo: "Renda fixa", valor: p.valor_rf_hoje }] : []),
  ].sort((a, b) => b.valor - a.valor);

  const vazio = !p.contagem.movimentacoes && !p.contagem.proventos && !p.contagem.aplicacoes;
  const det = detalhesDosIndicadores(p, darfsAbertos);
  const proj = p.proventos.projecao_12m;
  const kpiRv = kpi("Renda variável (custo)", fmt.brl(p.custo_rv), `${p.posicoes.length} ativos em carteira`, det.rv);
  const notaMercado = el("div", { class: "nota" });
  kpiRv.append(notaMercado);
  return el("div", {},
    el("div", { class: "titulo-linha" }, el("h1", {}, p.nome),
      el("span", { class: "suave pequeno" }, `Seu papel: ${p.papel}`)),
    ajudaPainel(),
    vazio ? primeirosPassos(p.papel) : null,
    centralDePendencias(p),
    vazio ? null : resumoEmTexto(p, comp),
    el("div", { class: "grade grade-4" },
      kpiRv,
      kpi("Renda fixa (líquido estimado hoje)", fmt.brl(p.valor_rf_hoje), `${p.renda_fixa.length} aplicações`, det.rf),
      kpi("Proventos líquidos em 12 meses", fmt.brl(p.proventos.recebido_12m), p.proventos.proximos.length ? `${p.proventos.proximos.length} pagamentos a receber` : null, det.proventos),
      kpi("DARFs a vencer", fmt.brl(darfsAbertos.reduce((a, d) => a + d.darf, 0)),
        [darfsAbertos.length ? `próximo em ${fmt.data(darfsAbertos[0].vencimento)}` : "nenhum a vencer",
          darfsVencidos.length ? `${darfsVencidos.length} vencido${darfsVencidos.length > 1 ? "s" : ""} sem pagamento marcado` : null]
          .filter(Boolean).join("; "), det.darfs)),
    el("div", { class: "grade grade-2" },
      el("div", { class: "cartao" }, el("h2", {}, "Composição"), composicao(comp),
        el("p", { class: "suave pequeno" }, "Renda variável pelo custo de compra; renda fixa pelo líquido estimado.")),
      el("div", { class: "cartao" }, el("div", { class: "titulo-linha" }, el("h2", {}, "Proventos por mês"), grafico.periodo),
        grafico.area,
        proj ? el("p", { class: "suave pequeno" },
          `Próximos 12 meses: ${fmt.brl(proj.anunciado_12m)} anunciados e ${fmt.brl(proj.estimado_12m)} estimados, total de ${fmt.brl(proj.total_12m)}`,
          proj.concentracao ? `. Maior fonte: ${proj.concentracao.ticker} (${fmt.pct(proj.concentracao.participacao_pct / 100)})` : "",
          ". O estimado repete o líquido recebido nos últimos 12 meses, sem contar duas vezes o já anunciado.") : null)),
    p.proventos.alertas.map((a) => caixa("alerta", a)),
    p.premissas_desatualizadas ? caixa("alerta", `As premissas de CDI e IPCA são de ${fmt.data(p.premissas.data_referencia)}, há mais de 45 dias. `
      + "As estimativas de renda fixa podem estar desatualizadas.") : null,
    cartaoPosicoes(p.posicoes, notaMercado),
    vazio ? null : cartaoRetornos(carteira),
    vazio ? null : cartaoMetas(carteira, p.papel),
    vazio ? null : cartaoRiscoGarantias(carteira),
    vazio ? null : cartaoObjetivos(carteira, p.papel),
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
