// Calculadoras: o formulário é montado a partir do catálogo da API.
import { api } from "../api.js";
import { ajudaDaTela, avisar, baixar, caixa, el, entradaDecimal, fmt, hojeIso, lerNumero, limpar, mensagemDeCampo, numeroNoCampo, ocupado, seletor, tabela, trocar } from "../ui.js";

const ROTULOS_OPCAO = { pos: "Pós (% do CDI)", pre: "Prefixado", ipca: "IPCA+", price: "Price", sac: "SAC",
  servidor: "Servidor público", clt: "CLT", autonomo: "Autônomo", empresario: "Empresário", PGBL: "PGBL", VGBL: "VGBL",
  cdi: "% do CDI", aa: "% ao ano" };

// Memória de cálculo em texto simples, para guardar ou mandar a alguém refazer a conta (M22).
export function textoDaMemoria(m, campos) {
  const rotulo = Object.fromEntries(campos.map((c) => [c.nome, c.rotulo]));
  const valor = (v) => (v === true ? "sim" : v === false ? "não" : ROTULOS_OPCAO[v] || String(v));
  const pct = (v) => `${(v * 100).toFixed(2).replace(".", ",")}% ao ano`;
  const p = m.premissas;
  return [
    `Memória de cálculo: ${m.titulo}`,
    `Gerada em ${m.gerado_em} (UTC) pela versão ${m.versao} do Investimento dos Guri.`,
    "", "MÉTODO", m.metodo,
    "", "ENTRADAS", ...Object.entries(m.entradas).map(([k, v]) => `- ${rotulo[k] || k}: ${valor(v)}`),
    "", `PREMISSAS DE MERCADO (referência ${p.data_referencia})`,
    `- CDI: ${pct(p.cdi_aa)} (${p.fontes.cdi_aa})`,
    `- Selic meta: ${pct(p.selic_meta)} (${p.fontes.selic_meta})`,
    `- IPCA 12 meses: ${pct(p.ipca_12m)} (${p.fontes.ipca_12m})`,
    ...(p.desatualizadas ? ["- Atenção: premissas com mais de 45 dias; confira os valores atuais."] : []),
    "", "RESULTADO", ...Object.entries(m.resultado).map(([k, v]) => `- ${k}: ${v}`),
    "", "Estimativa para planejamento. Não é recomendação nem promessa de rentabilidade; o extrato da instituição é a fonte oficial.",
  ].join("\n");
}

// UX38: as calculadoras pela pergunta que a pessoa tem, não pelo nome técnico.
export const OBJETIVOS = [
  ["Onde aplicar", { renda_fixa: "Quanto rende um CDB, LCI ou Tesouro?", equivalencia: "Isento ou tributado: qual paga mais?" }],
  ["Juntar dinheiro", { aportes: "Quanto vou ter investindo todo mês?", meta: "Quanto guardar por mês para chegar lá?",
    reserva: "De quanto deve ser a reserva de emergência?", independencia: "Quanto preciso para viver de renda?" }],
  ["Impostos e previdência", { irpf_mensal: "Quanto de IR sai do salário?", pgbl_vgbl: "PGBL ou VGBL?",
    previdencia: "Quanto sobra da previdência depois do IR?" }],
  ["Dívidas", { financiamento: "Quanto fica a prestação do financiamento?" }],
];

// UX40: o número que responde à pergunta, em destaque acima da tabela.
export const PRINCIPAL = {
  renda_fixa: "Líquido", equivalencia: "Taxa tributada equivalente", aportes: "Saldo final", meta: "Aporte mensal necessário",
  irpf_mensal: "IR retido no mês", pgbl_vgbl: "Melhor opção", previdencia: "Líquido", financiamento: "Primeira prestação",
  independencia: "Patrimônio necessário", reserva: "Valor sugerido",
};

// UX63: um caso típico para cada calculadora, para ver como funciona antes de usar os próprios números.
function daqui(anos) {
  const [a, m, d] = hojeIso().split("-");
  return `${Number(a) + anos}-${m}-${d === "29" && m === "02" ? "28" : d}`;
}
export const EXEMPLOS = {
  renda_fixa: () => ({ valor: 10000, inicio: hojeIso(), fim: daqui(2), tipo: "pos", pct_cdi: 105 }),
  equivalencia: () => ({ taxa_isenta: 92, unidade: "cdi", dias: 720 }),
  aportes: () => ({ inicial: 5000, mensal: 500, taxa_aa: 10, meses: 120 }),
  meta: () => ({ meta: 100000, inicial: 10000, taxa_aa: 10, meses: 60 }),
  irpf_mensal: () => ({ rendimento_tributavel: 8000, dependentes: 1 }),
  pgbl_vgbl: () => ({ renda_bruta_anual: 150000, aporte_anual: 12000, anos: 20 }),
  previdencia: () => ({ aporte: 50000, anos: 15, retorno_bruto_aa: 10 }),
  financiamento: () => ({ principal: 300000, taxa_am: 0.9, meses: 360, sistema: "sac" }),
  independencia: () => ({ gasto_mensal: 10000, patrimonio_atual: 200000, aporte_mensal: 3000 }),
  reserva: () => ({ despesa_mensal: 6000, vinculo: "clt", dependentes: 1 }),
};

// UX41: números do resultado lado a lado, em barras, para comparar de olho.
export const COMPARAR = {
  renda_fixa: ["Bruto", "IR", "Líquido"],
  aportes: ["Total investido", "Juros acumulados", "Saldo final"],
  pgbl_vgbl: ["PGBL líquido no fim", "VGBL líquido no fim"],
  previdencia: ["Saldo bruto", "IR", "Líquido"],
  financiamento: ["Total pago", "Total de juros"],
};

export function barrasDeComparacao(nome, r) {
  const itens = (COMPARAR[nome] || []).filter((k) => typeof r[k] === "number").map((k) => [k, r[k]]);
  const maior = Math.max(...itens.map(([, v]) => Math.abs(v)), 0);
  if (itens.length < 2 || !maior) return null;
  return el("div", { class: "barras", role: "group", "aria-label": "Comparação" }, itens.map(([k, v]) => {
    const barra = el("span", { class: "barra" });
    barra.style.setProperty("--p", `${(Math.abs(v) / maior) * 100}%`);
    return el("div", { class: "barra-linha" }, el("span", { class: "barra-rotulo" }, k), barra, el("span", { class: "num sensivel" }, fmt.brl(v)));
  }));
}

function valorDoResultado(chave, v) {
  return typeof v === "number" && !/Dias|Meses|Prazo/.test(chave) ? fmt.brl(v) : String(v);
}

function entrada(c) {
  if (c.tipo === "booleano") return el("input", { type: "checkbox", name: c.nome, checked: c.padrao === true });
  if (c.tipo === "opcao") return seletor(Object.fromEntries(c.opcoes.map((o) => [o, ROTULOS_OPCAO[o] || o])), c.padrao, { name: c.nome });
  if (c.tipo === "data") return el("input", { type: "date", name: c.nome, valor: c.padrao || (c.nome === "inicio" ? hojeIso() : "") });
  if (c.tipo === "inteiro") return el("input", { type: "number", step: "1", name: c.nome, valor: c.padrao ?? "" });
  return entradaDecimal(c.nome, { valor: c.padrao ?? "" });
}

export async function telaCalculadoras() {
  const catalogo = await api.calculadoras();
  const area = el("div", {});
  const porNome = Object.fromEntries(catalogo.map((c) => [c.nome, c]));
  const conhecidas = new Set(OBJETIVOS.flatMap(([, itens]) => Object.keys(itens)));
  const grupos = [...OBJETIVOS, ["Outras", Object.fromEntries(catalogo.filter((c) => !conhecidas.has(c.nome)).map((c) => [c.nome, c.titulo]))]]
    .map(([titulo, itens]) => [titulo, Object.entries(itens).filter(([nome]) => porNome[nome])])
    .filter(([, itens]) => itens.length);
  const botoes = [];
  const lista = el("div", { class: "calc-objetivos" }, grupos.map(([titulo, itens]) => el("section", {},
    el("h2", { class: "pequeno" }, titulo),
    el("div", { class: "calc-lista" }, itens.map(([nome, pergunta]) => {
      const calc = porNome[nome];
      const b = el("button", { type: "button", class: "calc-botao", "aria-pressed": "false" },
        pergunta, pergunta !== calc.titulo ? el("span", { class: "calc-nome" }, calc.titulo) : null);
      b.addEventListener("click", () => {
        botoes.forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
        abrir(calc);
        area.scrollIntoView({ block: "nearest" });
      });
      botoes.push(b);
      return b;
    })))));
  abrir(porNome[grupos[0][1][0][0]]);
  botoes[0].setAttribute("aria-pressed", "true");
  return el("div", {}, el("h1", {}, "Calculadoras"),
    el("p", { class: "suave" }, "Escolha a pergunta. As contas usam as regras de 2026; nada aqui é gravado."),
    ajudaDaTela([
      "Não sabe o que pôr? \"Preencher com um exemplo\" mostra um caso típico; depois troque pelos seus números.",
      "Taxas vão em porcentagem: 10 é 10% ao ano. Valores aceitam 1.234,56.",
      "\"Baixar memória de cálculo\" gera um texto com entradas, premissas e resultado, para conferir ou mostrar a alguém.",
    ], [["cdi", "CDI"], ["tabela-regressiva", "Tabela regressiva"], ["pgbl-vgbl", "PGBL e VGBL"], ["rentabilidade-real", "Rentabilidade real"]]),
    lista, area);

  function abrir(calc) {
    const resultado = el("div", {});
    const botao = el("button", { type: "submit" }, "Calcular");
    let pedido = 0;        // só a resposta do último pedido aparece (M24)
    let calculado = null;  // dados do resultado na tela
    const exemplo = EXEMPLOS[calc.nome] ? el("button", { type: "button", class: "secundario" }, "Preencher com um exemplo") : null;
    const form = el("form", { class: "cartao", novalidate: true }, el("h2", {}, calc.titulo),
      el("div", { class: "campos" }, calc.campos.map((c) => (c.tipo === "booleano"
        ? el("label", { class: "check" }, entrada(c), c.rotulo)
        : el("div", { dados: { campo: c.nome } }, el("label", {}, c.rotulo, entrada(c)),
          el("p", { class: "erro-campo", role: "alert", hidden: true }))))),
      el("div", { class: "acoes" }, botao, exemplo), resultado);
    // UX39: o erro aparece embaixo do campo que precisa mudar.
    const marcarErros = (erros) => {
      form.querySelectorAll("[data-campo]").forEach((w) => {
        const msg = erros[w.dataset.campo];
        const p = w.querySelector(".erro-campo");
        p.hidden = !msg;
        p.textContent = msg || "";
        w.querySelector("input, select").setAttribute("aria-invalid", msg ? "true" : "false");
      });
      form.querySelector("[aria-invalid=true]")?.focus();
    };
    exemplo?.addEventListener("click", () => {
      const valores = EXEMPLOS[calc.nome]();
      calc.campos.forEach((c) => {
        const i = form.querySelector(`[name="${c.nome}"]`);
        if (!i) return;
        const v = c.nome in valores ? valores[c.nome] : c.padrao;
        if (c.tipo === "booleano") i.checked = v === true;
        else if (i.dataset.numero) i.value = numeroNoCampo(v ?? "");
        else i.value = v ?? "";
      });
      marcarErros({});
      form.dispatchEvent(new Event("input"));
      avisar("Exemplo preenchido: troque pelos seus números e calcule.", "info", 4000);
    });
    const lerDados = () => {
      const dados = {};
      calc.campos.forEach((c) => {
        const i = form.querySelector(`[name="${c.nome}"]`);
        if (c.tipo === "booleano") dados[c.nome] = i.checked;
        else if (i.value === "") return;
        else dados[c.nome] = c.tipo === "numero" ? lerNumero(i.value) : c.tipo === "inteiro" ? Number(i.value) : i.value;
      });
      return dados;
    };
    form.addEventListener("input", () => {
      if (!calculado || resultado.classList.contains("desatualizado")) return;
      resultado.classList.add("desatualizado");
      resultado.prepend(caixa("alerta", "Você mudou os dados depois do cálculo: este resultado é dos dados anteriores. Calcule de novo."));
    });
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      const meu = ++pedido;
      ocupado(botao, async () => {
        const dados = lerDados();
        const ruins = Object.fromEntries(calc.campos.filter((c) => Number.isNaN(dados[c.nome]))
          .map((c) => [c.nome, "Número não reconhecido. Use, por exemplo, 1.234,56 ou 12,5."]));
        marcarErros(ruins);
        if (Object.keys(ruins).length) return;
        let r;
        try {
          r = await api.calcular(calc.nome, dados);
        } catch (e) {
          const detalhes = (e && e.dados && e.dados.detalhes) || [];
          const erros = Object.fromEntries(detalhes.map((x) => [String(x.campo).split(".").pop(), mensagemDeCampo(x.msg)])
            .filter(([k]) => form.querySelector(`[data-campo="${k}"]`)));
          marcarErros(erros);
          if (Object.keys(erros).length) return;
          throw e;
        }
        if (meu !== pedido) return;  // chegou depois de um pedido mais novo
        calculado = dados;
        const memoria = el("button", { type: "button", class: "secundario" }, "Baixar memória de cálculo");
        memoria.addEventListener("click", () => ocupado(memoria, async () => {
          const m = await api.memoriaDeCalculo(calc.nome, calculado);
          baixar(new Blob([textoDaMemoria(m, calc.campos)], { type: "text/plain;charset=utf-8" }), `memoria-${calc.nome}-${hojeIso()}.txt`);
        }));
        resultado.classList.remove("desatualizado");
        const chave = PRINCIPAL[calc.nome];
        const destaque = chave && chave in r ? el("div", { class: "resultado-principal", role: "status" },
          el("span", { class: "rotulo" }, chave), el("span", { class: "valor" }, valorDoResultado(chave, r[chave]))) : null;
        const resto = Object.entries(r).filter(([k]) => !destaque || k !== chave);
        trocar(resultado, el("h3", {}, "Resultado"), destaque, barrasDeComparacao(calc.nome, r), resto.length ? tabela(
          [{ titulo: "Item", valor: (x) => x[0] }, { titulo: "Valor", num: true, valor: (x) => valorDoResultado(x[0], x[1]) }],
          resto) : null, el("div", { class: "acoes" }, memoria));
      });
    });
    limpar(area).append(form);
  }
}
