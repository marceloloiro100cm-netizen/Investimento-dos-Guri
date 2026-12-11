// Apuração mensal de renda variável e DARFs.
import { api } from "../api.js";
import { ajudaDaTela, avisar, caixa, dinheiro, el, fmt, hojeIso, ocupado, seletor, tabela, trocar } from "../ui.js";
import { cartaoAntesDoApp } from "./saldos.js";

// Situação do DARF: paga (marcada por alguém), a pagar, vencida; provisório quando faltam compras no histórico.
function situacao(m) {
  if (m.situacao === "paga") {
    return el("span", {}, el("span", { class: "etiqueta verde" }, `paga em ${fmt.data(m.pago_em)}`),
      m.valor_diferente ? el("div", { class: "suave pequeno" }, `pago ${fmt.brl(m.valor_pago)}; o cálculo mudou depois, confira`) : null);
  }
  if (m.incompleto) return el("span", { class: "etiqueta ouro" }, "provisório");
  return m.situacao === "vencida" ? el("span", { class: "etiqueta vermelha" }, "vencida")
    : el("span", { class: "etiqueta ouro" }, "a pagar");
}

function botaoDarf(carteira, m, recarregar) {
  const paga = m.situacao === "paga";
  const b = el("button", { type: "button", class: "fino secundario" }, paga ? "Desfazer" : "Paguei");
  b.addEventListener("click", () => ocupado(b, async () => {
    if (paga) await api.desmarcarDarf(carteira.id, m.mes);
    else await api.marcarDarf(carteira.id, m.mes, hojeIso(), m.darf);
    avisar(paga ? "Marcação desfeita." : "DARF marcado como pago.", "ok");
    await recarregar();
  }));
  return b;
}

// Vendas sem compra no histórico: o lucro delas ficou de fora e o DARF do mês é provisório.
export function avisoPendencias(pendencias) {
  if (!pendencias || !pendencias.length) return null;
  const lista = pendencias.slice(0, 3).map((x) => `${x.ticker} (${fmt.num(x.faltam)} vendidas em ${fmt.data(x.data)})`).join(", ");
  const resto = pendencias.length > 3 ? ` e mais ${pendencias.length - 3}` : "";
  return caixa("alerta", `Faltam compras no histórico: ${lista}${resto}. `,
    "O lucro dessas vendas ficou de fora e o DARF do mês está provisório. ",
    "Lance a compra em Lançamentos ou importe o extrato da B3 desde a primeira compra.");
}

const GRUPOS = [
  ["comum_swing", "Operações comuns (ações, ETFs e BDRs)", 0.15],
  ["comum_day", "Day trade", 0.20],
  ["fii", "FIIs e Fiagros", 0.20],
];
const NOME_GRUPO = { comum_swing: "operações comuns", comum_day: "day trade", fii: "FII" };

function diasAte(iso) {
  return Math.round((new Date(`${iso}T12:00:00`) - new Date(`${hojeIso()}T12:00:00`)) / 86400000);
}

// UX31: a próxima coisa a pagar, em destaque no topo.
export function cartaoProximaObrigacao(darfs) {
  const vencidos = darfs.filter((d) => d.situacao === "vencida");
  const proximo = darfs.filter((d) => d.situacao === "a pagar").sort((a, b) => a.vencimento.localeCompare(b.vencimento))[0];
  let corpo;
  if (proximo) {
    const dias = diasAte(proximo.vencimento);
    corpo = el("p", { class: "obrigacao" }, el("strong", {}, "DARF de ", dinheiro(proximo.darf)),
      ` das vendas de ${fmt.mes(proximo.mes)}, código 6015, vence em ${fmt.data(proximo.vencimento)}`,
      dias === 0 ? " (hoje)." : dias > 0 ? ` (${dias === 1 ? "amanhã" : `em ${dias} dias`}).` : ".",
      proximo.incompleto ? " Valor provisório: faltam compras no histórico." : "");
  } else {
    corpo = el("p", {}, "Nenhum DARF a pagar agora.");
  }
  return el("section", { class: `cartao proxima-obrigacao${vencidos.length ? " urgente" : ""}`, "aria-labelledby": "titulo-obrigacao" },
    el("h2", { id: "titulo-obrigacao" }, "Próxima obrigação"), corpo,
    vencidos.length ? caixa("alerta", `${vencidos.length === 1 ? "Há 1 DARF vencido" : `Há ${vencidos.length} DARFs vencidos`} sem pagamento marcado `,
      `(${vencidos.map((d) => fmt.mes(d.mes)).join(", ")}). Se já pagou, marque na tabela abaixo; se não, o Sicalc da Receita calcula multa e juros.`) : null);
}

// UX33: o caminho do lucro do mês até o DARF, em passos.
export function passoAPasso(m, anterior) {
  const passos = [];
  if (m.isento_acoes > 0) passos.push(el("li", {}, "Lucro de ações com vendas de até R$ 20 mil no mês: ", dinheiro(m.isento_acoes), ", isento."));
  let imposto = 0;
  GRUPOS.forEach(([g, nome, aliq]) => {
    const base = m[`base_${g}`] || 0;
    if (base <= 0) return;
    const ir = m[`ir_${g}`] ?? base * aliq;
    imposto += ir;
    passos.push(el("li", {}, `${nome}: lucro de `, dinheiro(base), ` (já descontado o prejuízo anterior) × ${fmt.pct(aliq).replace(",00", "")} = `, dinheiro(ir), "."));
  });
  if (!imposto) passos.push(el("li", {}, "Nenhum lucro tributável no mês: houve prejuízo, só vendas isentas, ou o prejuízo de meses anteriores cobriu o lucro."));
  else passos.push(el("li", {}, "Imposto do mês: ", dinheiro(imposto), "."));
  if (m.irrf_abatido > 0) passos.push(el("li", {}, "Menos o IR retido na fonte pela corretora (o \"dedo-duro\"): − ", dinheiro(m.irrf_abatido), "."));
  const veio = anterior && anterior.acumulado_para_proximo_mes;
  if (veio) passos.push(el("li", {}, "Mais o saldo abaixo de R$ 10 que veio do mês anterior: + ", dinheiro(veio), "."));
  if (m.darf > 0) passos.push(el("li", { class: "resultado" }, el("strong", {}, "DARF: ", dinheiro(m.darf)), `, código 6015, até ${fmt.data(m.vencimento)}.`));
  else if (m.acumulado_para_proximo_mes) passos.push(el("li", { class: "resultado" }, "Total de ", dinheiro(m.acumulado_para_proximo_mes), " ficou abaixo de R$ 10: não se paga agora, passa para o mês seguinte."));
  else passos.push(el("li", { class: "resultado" }, "Nada a pagar neste mês."));
  if (m.irrf_a_compensar > 0) passos.push(el("li", {}, "IR retido que sobrou para abater nos próximos meses do ano: ", dinheiro(m.irrf_a_compensar), "."));
  const prejuizos = Object.entries(m.prejuizo_a_compensar || {}).filter(([, v]) => v > 0);
  if (prejuizos.length) {
    passos.push(el("li", {}, "Prejuízo que fica para compensar depois: ",
      prejuizos.map(([g, v], k) => [k ? "; " : "", `${NOME_GRUPO[g] || g} `, dinheiro(v)]), "."));
  }
  return el("ol", { class: "passo-a-passo" }, passos);
}

// UX34: um mês de cada vez, escolhido numa lista, em vez de uma tabela larga.
function cartaoDetalheDoMes(apuracao) {
  if (!apuracao.length) return null;
  const opcoes = Object.fromEntries([...apuracao].reverse().map((m) => [m.mes, fmt.mes(m.mes) + (m.darf > 0 ? ` · DARF ${fmt.brl(m.darf)}` : "")]));
  const comDarf = [...apuracao].reverse().find((m) => m.darf > 0);
  const escolha = seletor(opcoes, (comDarf || apuracao[apuracao.length - 1]).mes, { "aria-label": "Mês" });
  const area = el("div", {});
  const mostrar = () => {
    const k = apuracao.findIndex((m) => m.mes === escolha.value);
    const m = apuracao[k];
    trocar(area, m.incompleto ? caixa("alerta", "Mês provisório: há venda sem compra no histórico, e o lucro dela ficou de fora.") : null,
      passoAPasso(m, k > 0 ? apuracao[k - 1] : null));
  };
  escolha.addEventListener("change", mostrar);
  mostrar();
  return el("div", { class: "cartao" }, el("h2", {}, "Como o DARF foi calculado"),
    el("label", { class: "linha-rotulo" }, "Mês da venda ", escolha), area);
}

export async function telaImpostos({ carteira, recarregar }) {
  const p = await api.painel(carteira.id);
  const meses = [...p.apuracao].reverse();
  const ultimo = p.apuracao[p.apuracao.length - 1];
  const colunasDarf = [
    { titulo: "Mês da venda", valor: (m) => fmt.mes(m.mes) },
    { titulo: "Valor", num: true, valor: (m) => fmt.brl(m.darf) },
    { titulo: "Vencimento", valor: (m) => fmt.data(m.vencimento) },
    { titulo: "Situação", valor: situacao },
    ...(carteira.papel !== "leitor" ? [{ titulo: "", valor: (m) => botaoDarf(carteira, m, recarregar) }] : []),
  ];
  return el("div", {},
    el("h1", {}, "Impostos de renda variável"),
    ajudaDaTela([
      "O app calcula o DARF de cada mês com as vendas lançadas; ele não emite a guia. Gere no Sicalc da Receita com o código 6015 e o valor daqui.",
      "Depois de pagar, marque \"Paguei\" na tabela de DARFs: o app guarda a data e avisa se o cálculo mudar depois.",
      "\"Como o DARF foi calculado\" mostra a conta de um mês de cada vez.",
      "Se você tinha ações ou prejuízo antes de usar o app, lance no cartão \"Antes do app\", no fim da tela.",
    ], [["darf", "DARF"], ["isencao-20-mil", "Isenção de R$ 20 mil"], ["prejuizo", "Prejuízo a compensar"], ["irrf", "Dedo-duro"]]),
    cartaoProximaObrigacao(p.darfs),
    avisoPendencias(p.pendencias),
    caixa("info", "Ações, ETFs, BDRs e FIIs: o imposto sai por DARF (código 6015) até o último dia útil do mês seguinte à venda. ",
      "Vendas de ações até R$ 20 mil no mês (fora day trade) são isentas; ETFs, FIIs e BDRs não têm essa isenção. ",
      "Valores abaixo de R$ 10 acumulam para o mês seguinte. ", el("a", { href: "glossario.html#darf" }, "O que é cada termo")),
    el("div", { class: "cartao" }, el("h2", {}, "DARFs"),
      tabela(colunasDarf, [...p.darfs].reverse(), { vazio: "Nenhum DARF gerado pelas operações lançadas." }),
      el("p", { class: "suave pequeno" }, "Marque cada DARF como pago depois de pagar. O app não consulta a Receita: na dúvida, confira no e-CAC. DARF vencido paga multa e juros; o Sicalc da Receita calcula o valor atualizado.")),
    el("div", { class: "cartao" }, el("h2", {}, "Apuração mês a mês"),
      tabela([
        { titulo: "Mês", valor: (m) => (m.incompleto ? `${fmt.mes(m.mes)} (provisório)` : fmt.mes(m.mes)) },
        { titulo: "Lucro isento (ações até 20 mil)", num: true, valor: (m) => fmt.brl(m.isento_acoes) },
        { titulo: "Base comum", num: true, valor: (m) => fmt.brl(m.base_comum_swing) },
        { titulo: "Base day trade", num: true, valor: (m) => fmt.brl(m.base_comum_day) },
        { titulo: "Base FII", num: true, valor: (m) => fmt.brl(m.base_fii) },
        { titulo: "IR retido abatido", num: true, valor: (m) => fmt.brl(m.irrf_abatido) },
        { titulo: "DARF", num: true, valor: (m) => fmt.brl(m.darf) },
      ], meses, { vazio: "Sem vendas lançadas." })),
    cartaoDetalheDoMes(p.apuracao),
    ultimo ? el("div", { class: "cartao" }, el("h2", {}, "Prejuízo a compensar (após o último mês)"),
      tabela([{ titulo: "Grupo", valor: (x) => x[0] }, { titulo: "Saldo", num: true, valor: (x) => fmt.brl(x[1]) }],
        Object.entries(ultimo.prejuizo_a_compensar).map(([k, v]) => [{ comum_swing: "Operações comuns", comum_day: "Day trade", fii: "FII" }[k] || k, v])),
      el("p", { class: "suave pequeno" }, "Prejuízo só compensa lucro do mesmo grupo, sem prazo de validade.")) : null,
    cartaoAntesDoApp(carteira, p.saldos_iniciais, recarregar),
  );
}
