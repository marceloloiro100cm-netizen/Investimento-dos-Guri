// Metas por classe e rebalanceamento (V2-23) e riscos de concentração e FGC (V2-24).
// O cálculo é do servidor (POST /rebalancear); a tela só mostra e manda a meta e o aporte.
import { api } from "../api.js";
import { avisar, caixa, campo, CLASSES, el, entradaDecimal, fmt, lerNumero, ocupado, tabela } from "../ui.js";

export const CLASSES_META = { ...CLASSES, renda_fixa: "Renda fixa" };
const pct = (v) => (v === null || v === undefined ? "" : fmt.pct(v / 100));

function desvio(v) {
  if (v === null || v === undefined) return "";
  const texto = `${v > 0 ? "+" : ""}${String(v.toFixed(1)).replace(".", ",")} p.p.`;
  return el("span", { class: Math.abs(v) >= 5 ? "resultado-neg" : "suave" }, texto);
}

function tabelaSituacao(s, comMetas) {
  return tabela([
    { titulo: "Classe", valor: (x) => CLASSES_META[x.classe] || x.classe },
    { titulo: "Valor hoje", num: true, valor: (x) => fmt.brl(x.valor) },
    { titulo: "% hoje", num: true, valor: (x) => pct(x.pct) },
    ...(comMetas ? [
      { titulo: "Meta", num: true, valor: (x) => (x.meta_pct ? pct(x.meta_pct) : "sem meta") },
      { titulo: "Desvio", num: true, valor: (x) => desvio(x.desvio_pct) },
    ] : []),
    ...(comMetas && s.aporte ? [
      { titulo: "Aportar", num: true, valor: (x) => (x.aportar ? el("strong", {}, fmt.brl(x.aportar)) : "—") },
      { titulo: "% depois", num: true, valor: (x) => pct(x.pct_depois) },
    ] : []),
  ], s.linhas, { vazio: "Nada lançado ainda: importe ou lance operações para ver a divisão por classe." });
}

function formMetas(carteira, metas, aoSalvar) {
  const entradas = Object.fromEntries(Object.entries(CLASSES_META).map(([k, rotulo]) => [k,
    entradaDecimal(`meta_${k}`, { valor: metas.alvos[k] || "", "aria-label": `Meta de ${rotulo} (%)` })]));
  const limite = entradaDecimal("limite_concentracao", { valor: metas.limite_concentracao_pct,
    "aria-label": "Limite de concentração (%)" });
  const soma = el("p", { class: "pequeno", "aria-live": "polite" });
  const somar = () => {
    const total = Object.values(entradas).reduce((a, e) => a + (lerNumero(e.value) || 0), 0);
    soma.textContent = `Soma: ${String(Math.round(total * 100) / 100).replace(".", ",")}% (precisa dar 100%, ou tudo vazio para tirar as metas).`;
    soma.className = `pequeno ${Math.abs(total - 100) > 0.01 && total ? "resultado-neg" : "suave"}`;
  };
  Object.values(entradas).forEach((e) => e.addEventListener("input", somar));
  somar();
  const salvar = el("button", { type: "submit" }, "Salvar metas");
  const form = el("form", { class: "metas-form" },
    el("div", { class: "campos" }, Object.entries(CLASSES_META).map(([k, rotulo]) => campo(`${rotulo} (%)`, entradas[k])),
      campo("Alerta de concentração acima de (%)", limite)),
    soma, el("div", { class: "acoes" }, salvar));
  form.addEventListener("submit", (ev) => {
    ev.preventDefault();
    ocupado(salvar, async () => {
      const alvos = {};
      for (const [k, e] of Object.entries(entradas)) {
        const v = lerNumero(e.value);
        if (Number.isNaN(v) || (v !== null && (v < 0 || v > 100))) { e.focus(); throw new Error(`Confira a meta de ${CLASSES_META[k]}.`); }
        if (v) alvos[k] = v;
      }
      const lim = lerNumero(limite.value);
      await api.salvarMetas(carteira.id, { alvos, limite_concentracao_pct: lim === null || Number.isNaN(lim) ? 20 : lim });
      avisar("Metas salvas.", "ok");
      await aoSalvar();
    });
  });
  return el("details", { class: "metas-editar", open: !Object.keys(metas.alvos).length },
    el("summary", {}, Object.keys(metas.alvos).length ? "Mudar as metas" : "Definir as metas"), form);
}

function blocoRiscos(r) {
  const nota = el("p", { class: "suave pequeno" },
    "O FGC garante até R$ 250 mil por CPF em cada conglomerado financeiro (bancos do mesmo grupo contam juntos) ",
    "e até R$ 1 milhão a cada 4 anos. Tesouro Direto não depende do FGC. CRI, CRA e debêntures não têm FGC.");
  return el("div", { class: "metas-riscos" },
    el("h3", {}, "Riscos de concentração"),
    r.alertas.length ? r.alertas.map((a) => caixa("alerta", a.texto))
      : el("p", { class: "pequeno" }, "Nenhum ativo ou emissor acima do limite, e nenhum banco acima da garantia do FGC."),
    r.emissores.length ? tabela([
      { titulo: "Emissor", valor: (x) => x.emissor },
      { titulo: "Valor hoje", num: true, valor: (x) => fmt.brl(x.valor) },
      { titulo: "% carteira", num: true, valor: (x) => pct(x.pct) },
      { titulo: "Garantia", valor: (x) => (x.tesouro ? "Tesouro" : x.sem_fgc && !x.com_fgc ? "sem FGC"
        : x.sem_fgc ? "parte sem FGC" : "FGC") },
      { titulo: "Acima do FGC", num: true, valor: (x) => (x.acima_fgc ? el("strong", { class: "resultado-neg" }, fmt.brl(x.acima_fgc)) : "") },
    ], r.emissores) : null,
    r.emissores.length ? nota : null);
}

// Cartão do painel: aparece com "Calculando…" e se completa quando o servidor responde.
export function cartaoMetas(carteira, papel) {
  const corpo = el("div", {}, el("p", { class: "suave pequeno" }, "Calculando a divisão da carteira…"));
  const cartao = el("div", { class: "cartao", id: "metas" }, el("h2", {}, "Metas e rebalanceamento"), corpo);
  const aporte = entradaDecimal("aporte", { "aria-label": "Quanto vai investir agora (R$)" });
  const calcular = el("button", { type: "submit" }, "Calcular o aporte");

  const desenhar = (r) => {
    const comMetas = Object.keys(r.metas.alvos).length > 0;
    const formAporte = el("form", { class: "metas-aporte" },
      el("div", { class: "campos" }, campo("Quanto vai investir agora (R$)", aporte)), el("div", { class: "acoes" }, calcular));
    formAporte.addEventListener("submit", (ev) => {
      ev.preventDefault();
      ocupado(calcular, async () => {
        const v = lerNumero(aporte.value);
        if (v === null || Number.isNaN(v) || v <= 0) { aporte.focus(); throw new Error("Informe quanto vai investir."); }
        desenhar(await api.rebalancear(carteira.id, v));
      });
    });
    const s = r.situacao;
    corpo.replaceChildren(
      el("p", { class: "suave pequeno" }, `Carteira de ${fmt.brl(s.total)}: `,
        r.com_cotacao ? "renda variável pelo valor de mercado" : "renda variável pelo custo de compra",
        r.sem_cotacao.length && r.com_cotacao ? ` (sem cotação, pelo custo: ${r.sem_cotacao.join(", ")})` : "",
        "; renda fixa pelo líquido estimado hoje."),
      tabelaSituacao(s, comMetas),
      comMetas ? formAporte : el("p", { class: "pequeno" }, papel === "leitor"
        ? "Esta carteira ainda não tem metas por classe." : "Defina quanto quer em cada classe para o app dizer onde pôr o próximo aporte."),
      comMetas && s.aporte ? el("p", { class: "pequeno" }, "O aporte vai para as classes abaixo da meta, na proporção do que falta; ",
        "nada é vendido. Escolher os ativos dentro de cada classe continua com você.") : null,
      papel === "leitor" ? null : formMetas(carteira, r.metas, async () => desenhar(await api.rebalancear(carteira.id, lerNumero(aporte.value) || 0))),
      blocoRiscos(r.riscos));
  };

  api.rebalancear(carteira.id, 0).then(desenhar).catch((e) => {
    corpo.replaceChildren(caixa("alerta", `Não foi possível calcular as metas agora: ${e.message || e}`));
  });
  return cartao;
}

const PRIORIDADES = { alta: "Alta", media: "Média", baixa: "Baixa" };

// V2-24: múltiplos objetivos simultâneos com recursos isolados, independência financeira ligada à carteira e diário.
export function cartaoObjetivos(carteira, papel) {
  const corpo = el("div", {}, el("p", { class: "suave pequeno" }, "Carregando objetivos e independência financeira…"));
  const cartao = el("section", { class: "cartao", id: "objetivos" }, el("h2", {}, "Objetivos e independência financeira"), corpo);

  const desenhar = (dados) => {
    const podeEditar = papel !== "leitor";
    const objetivosAtuais = (dados.objetivos || []).map((o) => ({
      nome: o.nome, valor_alvo: o.valor_alvo, valor_alocado: o.valor_alocado,
      prazo_meses: o.prazo_meses, taxa_real_aa: o.taxa_real_aa ?? 0.04, prioridade: o.prioridade || "media",
    }));
    const diarioAtual = (dados.diario || []).map((d) => ({ data: d.data, titulo: d.titulo, motivo: d.motivo }));
    const indAtual = dados.independencia ? {
      gasto_mensal: dados.independencia.gasto_mensal,
      taxa_retirada_aa: dados.independencia.taxa_retirada_aa,
      aporte_mensal: dados.independencia.aporte_mensal,
      taxa_real_aa: dados.independencia.taxa_real_aa,
      descontar_objetivos: Boolean(dados.independencia.descontar_objetivos),
    } : null;

    const persistir = async (novoPlano, msg) => {
      await api.salvarObjetivos(carteira.id, novoPlano);
      avisar(msg, "ok");
      desenhar(await api.objetivos(carteira.id));
    };

    const formObjetivo = (() => {
      if (!podeEditar) return null;
      const nome = el("input", { type: "text", maxlength: 60, required: true, placeholder: "Ex.: Reserva, Viagem, Casa" });
      const alvo = entradaDecimal("valor_alvo", { required: true });
      const alocado = entradaDecimal("valor_alocado", { valor: 0 });
      const prazo = el("input", { type: "number", min: 1, max: 600, valor: 24, required: true });
      const prio = el("select", {}, Object.entries(PRIORIDADES).map(([k, v]) => el("option", { value: k, selected: k === "media" }, v)));
      const btn = el("button", { type: "submit" }, "Adicionar objetivo");
      const form = el("form", {},
        el("div", { class: "campos" },
          campo("Nome do objetivo", nome), campo("Valor alvo (R$)", alvo),
          campo("Já reservado (R$)", alocado), campo("Prazo (meses)", prazo), campo("Prioridade", prio)),
        el("div", { class: "acoes" }, btn));
      form.addEventListener("submit", (ev) => {
        ev.preventDefault();
        ocupado(btn, async () => {
          const vAlvo = lerNumero(alvo.value);
          const vAloc = lerNumero(alocado.value) || 0;
          if (!vAlvo || vAlvo <= 0) { alvo.focus(); throw new Error("Informe um valor alvo maior que zero."); }
          await persistir({
            objetivos: [...objetivosAtuais, {
              nome: nome.value.trim(), valor_alvo: vAlvo, valor_alocado: vAloc,
              prazo_meses: Number(prazo.value) || 12, taxa_real_aa: 0.04, prioridade: prio.value,
            }],
            independencia: indAtual, diario: diarioAtual,
          }, "Objetivo salvo.");
        });
      });
      return el("details", { open: !objetivosAtuais.length }, el("summary", {}, "Adicionar objetivo"), form);
    })();

    const formInd = (() => {
      if (!podeEditar) return null;
      const gasto = entradaDecimal("gasto_mensal", { valor: indAtual?.gasto_mensal || "" });
      const aporte = entradaDecimal("aporte_mensal_if", { valor: indAtual?.aporte_mensal || "" });
      const retirada = entradaDecimal("taxa_retirada", { valor: indAtual ? indAtual.taxa_retirada_aa * 100 : 4 });
      const descontar = el("input", { type: "checkbox" });
      descontar.checked = Boolean(indAtual?.descontar_objetivos);
      const btn = el("button", { type: "submit" }, "Salvar plano de independência");
      const form = el("form", {},
        el("div", { class: "campos" },
          campo("Renda mensal desejada (R$)", gasto), campo("Aporte mensal (R$)", aporte),
          campo("Retirada anual sustentável (%)", retirada),
          el("label", { class: "check" }, descontar, "Descontar valor reservado nos objetivos")),
        el("div", { class: "acoes" }, btn));
      form.addEventListener("submit", (ev) => {
        ev.preventDefault();
        ocupado(btn, async () => {
          const g = lerNumero(gasto.value);
          if (!g || g <= 0) { gasto.focus(); throw new Error("Informe a renda mensal desejada."); }
          const ret = (lerNumero(retirada.value) || 4) / 100;
          await persistir({
            objetivos: objetivosAtuais,
            independencia: {
              gasto_mensal: g, taxa_retirada_aa: ret,
              aporte_mensal: lerNumero(aporte.value) || 0, taxa_real_aa: 0.04,
              descontar_objetivos: descontar.checked,
            },
            diario: diarioAtual,
          }, "Independência financeira atualizada.");
        });
      });
      return el("details", {}, el("summary", {}, indAtual ? "Ajustar independência financeira" : "Configurar independência financeira"), form);
    })();

    const ind = dados.independencia;
    corpo.replaceChildren(
      el("p", { class: "suave pequeno" }, `Patrimônio atual: ${fmt.brl(dados.patrimonio_total)} · `
        + `Reservado em objetivos: ${fmt.brl(dados.total_alocado)} · Livre: ${fmt.brl(dados.patrimonio_livre)}.`),
      dados.alerta_alocacao ? caixa("alerta", dados.alerta_alocacao) : null,
      tabela([
        { titulo: "Objetivo", valor: (o) => o.nome },
        { titulo: "Prioridade", valor: (o) => PRIORIDADES[o.prioridade] || o.prioridade },
        { titulo: "Reservado", num: true, valor: (o) => fmt.brl(o.valor_alocado) },
        { titulo: "Alvo", num: true, valor: (o) => fmt.brl(o.valor_alvo) },
        { titulo: "Progresso", num: true, valor: (o) => pct(o.progresso_pct) },
        { titulo: "Aporte/mês est.", num: true, valor: (o) => (o.atingido ? "Atingido" : fmt.brl(o.aporte_necessario)) },
        ...(podeEditar ? [{
          titulo: "", valor: (o) => {
            const b = el("button", { type: "button", class: "fino secundario" }, "Remover");
            b.addEventListener("click", () => ocupado(b, async () => {
              await persistir({
                objetivos: objetivosAtuais.filter((x) => x.nome !== o.nome || x.valor_alvo !== o.valor_alvo),
                independencia: indAtual, diario: diarioAtual,
              }, "Objetivo removido.");
            }));
            return b;
          },
        }] : []),
      ], dados.objetivos || [], { vazio: "Nenhum objetivo cadastrado ainda." }),
      formObjetivo,
      el("h3", {}, "Independência financeira"),
      ind ? el("p", { class: "pequeno" },
        `Alvo para ${fmt.brl(ind.gasto_mensal)}/mês: `, el("strong", {}, fmt.brl(ind.patrimonio_alvo)),
        ` · Base na carteira: ${fmt.brl(ind.patrimonio_base)} (${pct(ind.progresso_pct)}) · `,
        ind.atingido ? "Meta já alcançada."
          : ind.anos !== null ? `Prazo estimado: ${String(ind.anos).replace(".", ",")} anos.`
            : "Não alcança com os aportes atuais.")
        : el("p", { class: "suave pequeno" }, "Configure quanto quer de renda mensal para acompanhar o progresso com o patrimônio real da carteira."),
      formInd,
    );
  };

  api.objetivos(carteira.id).then(desenhar).catch((e) => {
    corpo.replaceChildren(caixa("alerta", `Não foi possível carregar os objetivos agora: ${e.message || e}`));
  });
  return cartao;
}

// V2-23: estresse de anos ruins (cenários sintéticos), volatilidade/drawdown validados e FGC por conglomerado.
export function cartaoRiscoGarantias(carteira) {
  const corpo = el("div", {}, el("p", { class: "suave pequeno" }, "Calculando risco, estresse e garantias FGC…"));
  const cartao = el("section", { class: "cartao", id: "risco-garantias" }, el("h2", {}, "Risco, estresse e garantias (FGC)"), corpo);

  const desenhar = (d) => {
    const mc = d.metricas_carteira || {};
    const fgc = d.garantia_fgc || {};
    const resumoMetricas = mc.dados_insuficientes
      ? el("p", { class: "suave pequeno" }, mc.aviso || "Histórico insuficiente para volatilidade anualizada.")
      : el("p", { class: "pequeno" },
        `Histórico mensal (${mc.observacoes} meses): `,
        `retorno acumulado ${fmt.pct(mc.retorno_acumulado)} · `,
        `queda máxima (drawdown) ${fmt.pct(mc.drawdown_maximo)} · `,
        `volatilidade anual ${mc.volatilidade_anual !== null ? fmt.pct(mc.volatilidade_anual) : "—"}.`);

    const avisoFgc = fgc.estimativa_incompleta
      ? caixa("alerta", fgc.aviso || "NÃO CONFIRMADO: estimativa incompleta de garantia FGC.")
      : null;

    const resumoFgc = el("p", { class: "pequeno" },
      `Elegível ao FGC: ${fmt.brl(fgc.elegivel || 0)} · `,
      `Inelegível: ${fmt.brl(fgc.inelegivel || 0)} · `,
      `Acima de R$ 250 mil/conglomerado: ${fmt.brl(fgc.excesso_grupo || 0)} · `,
      `Acima do teto global (R$ 1 mi / 4 anos): ${fmt.brl(fgc.excesso_global || 0)} · `,
      `Garantia bruta simulada: ${fmt.brl(fgc.garantia_bruta || 0)}.`);

    const tabCong = (fgc.por_conglomerado || []).length
      ? tabela([
        { titulo: "Conglomerado", valor: (g) => g.conglomerado },
        { titulo: "Elegível", num: true, valor: (g) => fmt.brl(g.elegivel) },
        { titulo: "Coberto (até R$ 250 mil)", num: true, valor: (g) => fmt.brl(g.coberto_grupo) },
        { titulo: "Excesso local", num: true, valor: (g) => (g.excesso_grupo ? el("strong", { class: "resultado-neg" }, fmt.brl(g.excesso_grupo)) : "—") },
      ], fgc.por_conglomerado)
      : null;

    const tabEstresse = tabela([
      { titulo: "Cenário sintético", valor: (c) => c.nome },
      { titulo: "Saldo final", num: true, valor: (c) => fmt.brl(c.saldo_final) },
      { titulo: "Retorno", num: true, valor: (c) => fmt.pct(c.retorno_acumulado) },
      { titulo: "Queda máxima", num: true, valor: (c) => fmt.pct(c.drawdown_maximo) },
      { titulo: "Maior perda (R$)", num: true, valor: (c) => fmt.brl(c.maior_queda) },
      { titulo: "Volatilidade anual", num: true, valor: (c) => (c.volatilidade_anual !== null ? fmt.pct(c.volatilidade_anual) : "—") },
    ], d.estresse_anos_ruins || [], { vazio: "Sem cenários de estresse." });

    corpo.replaceChildren(
      resumoMetricas,
      el("h3", {}, "Estresse de anos ruins (cenários sintéticos educativos)"),
      tabEstresse,
      el("p", { class: "suave pequeno" }, "Cenários inteiramente sintéticos para visualizar drawdowns severos; não são previsão de retorno."),
      el("h3", {}, "Garantia ordinária do FGC por conglomerado"),
      avisoFgc,
      resumoFgc,
      tabCong);
  };

  api.riscoGarantias(carteira.id).then(desenhar).catch((e) => {
    corpo.replaceChildren(caixa("alerta", `Não foi possível calcular risco e garantias agora: ${e.message || e}`));
  });
  return cartao;
}
