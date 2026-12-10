// Lançamentos manuais e consulta dos registros de cada tipo.
import { api } from "../api.js";
import { avisar, CLASSES, confirmar, el, fmt, hojeIso, limpar, ocupado, seletor, tabela, TIPOS_MOV, TIPOS_PROV, TIPOS_RF } from "../ui.js";
import { campoVisivel, rotuloDoCampo, validarLancamento } from "./regras_lancamento.js";

// Campo do formulário com o rótulo trocável e o lugar da mensagem de erro logo abaixo.
function campoComErro(rotulo, entrada) {
  return el("div", { dados: { campo: entrada.name, rotulo } },
    el("label", {}, el("span", { class: "rotulo-campo" }, rotulo), entrada),
    el("p", { class: "erro-campo", role: "alert", hidden: true }));
}

// Mostra só os campos que o tipo escolhido usa; campo escondido fica desligado e não é enviado.
function ajustarAoTipo(form, col) {
  const tipo = form.querySelector("select[name=tipo]")?.value;
  form.querySelectorAll("[data-campo]").forEach((w) => {
    const visivel = campoVisivel(col, tipo, w.dataset.campo);
    w.hidden = !visivel;
    w.querySelectorAll("input, select").forEach((i) => { i.disabled = !visivel; });
    w.querySelector(".rotulo-campo").textContent = rotuloDoCampo(col, tipo, w.dataset.campo) || w.dataset.rotulo;
  });
}

function mostrarErros(form, erros) {
  form.querySelectorAll("[data-campo]").forEach((w) => {
    const msg = erros[w.dataset.campo];
    const p = w.querySelector(".erro-campo");
    p.hidden = !msg;
    p.textContent = msg || "";
    w.querySelector("input, select").setAttribute("aria-invalid", msg ? "true" : "false");
  });
  form.querySelector("[aria-invalid=true]")?.focus();
}

// Erro de validação vindo da API: marca os campos que ela apontou.
function errosDaApi(form, e) {
  const detalhes = (e && e.dados && e.dados.detalhes) || [];
  return Object.fromEntries(detalhes.map((x) => [String(x.campo).split(".").pop(), "Valor não aceito. Confira este campo."])
    .filter(([k]) => form.querySelector(`[data-campo="${k}"]`)));
}

const SUB = { movimentacoes: "Compras e vendas", proventos: "Proventos", aplicacoes: "Renda fixa" };

function entradaNum(nome, attrs = {}) {
  return el("input", { type: "number", step: "any", name: nome, ...attrs });
}

function camposDoFormulario(col) {
  if (col === "movimentacoes") {
    return [
      ["Data", el("input", { type: "date", name: "data", valor: hojeIso(), required: true })],
      ["Código do ativo", el("input", { type: "text", name: "ticker", maxlength: 6, placeholder: "PETR4", required: true })],
      ["Classe", seletor(CLASSES, "acao", { name: "classe" })],
      ["Tipo", seletor(TIPOS_MOV, "C", { name: "tipo" })],
      ["Quantidade", entradaNum("qtd", { min: 0 })],
      ["Preço unitário (R$)", entradaNum("preco", { min: 0 })],
      ["Custos (R$)", entradaNum("custos", { min: 0, valor: 0 })],
      ["Fator (desdobramento/grupamento)", entradaNum("fator", { min: 0 })],
    ];
  }
  if (col === "proventos") {
    return [
      ["Código do ativo", el("input", { type: "text", name: "ticker", maxlength: 6, required: true })],
      ["Tipo", seletor(TIPOS_PROV, "dividendo", { name: "tipo" })],
      ["Data com", el("input", { type: "date", name: "data_com" })],
      ["Data de pagamento", el("input", { type: "date", name: "data_pagamento", required: true })],
      ["Valor por cota (R$)", entradaNum("valor_por_cota", { min: 0 })],
      ["Quantidade", entradaNum("qtd", { min: 0 })],
    ];
  }
  return [
    ["Nome", el("input", { type: "text", name: "nome", maxlength: 80, placeholder: "CDB Banco X 2028", required: true })],
    ["Emissor", el("input", { type: "text", name: "emissor", maxlength: 80 })],
    ["Tipo", seletor(TIPOS_RF, "pos", { name: "tipo" })],
    ["% do CDI (pós)", entradaNum("pct_cdi", { valor: 100 })],
    ["Taxa % ao ano (pré ou spread IPCA+)", entradaNum("taxa_pct")],
    ["Valor aplicado (R$)", entradaNum("valor", { min: 0 })],
    ["Início", el("input", { type: "date", name: "inicio", required: true })],
    ["Vencimento", el("input", { type: "date", name: "vencimento", required: true })],
    ["Custódia % ao ano", entradaNum("custodia_pct", { valor: 0 })],
  ];
}

function lerFormulario(form, col) {
  const d = {};
  form.querySelectorAll("input, select").forEach((i) => {
    if (!i.name || i.disabled) return;
    if (i.type === "checkbox") d[i.name] = i.checked;
    else if (i.type === "number") { if (i.value !== "") d[i.name] = Number(i.value); }
    else if (i.value !== "") d[i.name] = i.name === "ticker" ? i.value.trim().toUpperCase() : i.value;
  });
  if (col === "aplicacoes") {
    d.taxa_aa = (d.taxa_pct || 0) / 100;
    d.custodia_aa = (d.custodia_pct || 0) / 100;
    delete d.taxa_pct;
    delete d.custodia_pct;
  }
  return d;
}

// Campos que o formulário não mostra, mas que o lançamento pode ter (vindos da importação).
const PRESERVAR_AO_EDITAR = { movimentacoes: ["day_trade", "descricao"], proventos: ["confirmado"], aplicacoes: [] };

function preencher(form, col, reg) {
  const valores = { ...reg };
  if (col === "aplicacoes") {
    valores.taxa_pct = reg.taxa_aa != null ? Math.round(reg.taxa_aa * 1e6) / 1e4 : "";
    valores.custodia_pct = reg.custodia_aa != null ? Math.round(reg.custodia_aa * 1e6) / 1e4 : 0;
  }
  form.querySelectorAll("input, select").forEach((i) => {
    if (!i.name) return;
    if (i.type === "checkbox") i.checked = Boolean(valores[i.name]);
    else i.value = valores[i.name] ?? "";
  });
}

export async function telaLancamentos({ carteira }) {
  const podeEditar = carteira.papel !== "leitor";
  let atual = "movimentacoes";
  let formulario = null; // formulário de lançamento em uso
  let editando = null; // registro em edição, ou null para lançamento novo
  const conteudo = el("div", {});
  const botoes = Object.entries(SUB).map(([k, v]) => {
    const b = el("button", { type: "button", class: "secundario", "aria-pressed": String(k === atual) }, v);
    b.addEventListener("click", () => { atual = k; botoes.forEach((x) => x.setAttribute("aria-pressed", String(x === b))); desenhar(); });
    return b;
  });
  const raiz = el("div", {}, el("h1", {}, "Lançamentos"), el("div", { class: "acoes calc-lista" }, botoes), conteudo);
  await desenhar();
  return raiz;

  async function desenhar() {
    limpar(conteudo).append(el("p", { class: "carregando" }, "Carregando…"));
    const regs = await api.registros(carteira.id, atual);
    const excluir = (x) => {
      if (!podeEditar) return "";
      const e = el("button", { type: "button", class: "fino secundario", "aria-label": "Editar registro" }, "Editar");
      e.addEventListener("click", () => editar(x));
      const b = el("button", { type: "button", class: "fino secundario", "aria-label": "Apagar registro" }, "Apagar");
      b.addEventListener("click", () => ocupado(b, async () => {
        if (!(await confirmar("Apagar este registro?", { botao: "Apagar", perigo: true }))) return;
        await api.excluir(carteira.id, atual, x.id);
        await desenhar();
      }));
      return el("span", { class: "acoes-linha" }, e, b);
    };
    const colunas = {
      movimentacoes: [
        { titulo: "Data", valor: (x) => fmt.data(x.data) }, { titulo: "Ativo", valor: (x) => x.ticker },
        { titulo: "Classe", valor: (x) => CLASSES[x.classe] || x.classe }, { titulo: "Tipo", valor: (x) => TIPOS_MOV[x.tipo] || x.tipo },
        { titulo: "Qtd.", num: true, valor: (x) => fmt.num(x.qtd) }, { titulo: "Preço", num: true, valor: (x) => fmt.brl(x.preco) },
        { titulo: "Custos", num: true, valor: (x) => fmt.brl(x.custos) }, { titulo: "Origem", valor: (x) => (x.importacao ? "importado" : "manual") },
        { titulo: "", valor: excluir },
      ],
      proventos: [
        { titulo: "Pagamento", valor: (x) => fmt.data(x.data_pagamento) }, { titulo: "Ativo", valor: (x) => x.ticker },
        { titulo: "Tipo", valor: (x) => TIPOS_PROV[x.tipo] || x.tipo }, { titulo: "Qtd.", num: true, valor: (x) => fmt.num(x.qtd) },
        { titulo: "Por cota", num: true, valor: (x) => fmt.brl(x.valor_por_cota) },
        { titulo: "Bruto", num: true, valor: (x) => fmt.brl(x.valor_por_cota * x.qtd) }, { titulo: "", valor: excluir },
      ],
      aplicacoes: [
        { titulo: "Nome", valor: (x) => x.nome }, { titulo: "Tipo", valor: (x) => TIPOS_RF[x.tipo] },
        { titulo: "Taxa", valor: (x) => (x.tipo === "pos" ? `${fmt.num(x.pct_cdi)}% CDI` : fmt.pct(x.taxa_aa)) },
        { titulo: "Valor", num: true, valor: (x) => fmt.brl(x.valor) }, { titulo: "Início", valor: (x) => fmt.data(x.inicio) },
        { titulo: "Vencimento", valor: (x) => fmt.data(x.vencimento) }, { titulo: "Isento", valor: (x) => (x.isento ? "sim" : "não") },
        { titulo: "", valor: excluir },
      ],
    }[atual];
    const ordem = { movimentacoes: "data", proventos: "data_pagamento", aplicacoes: "inicio" }[atual];
    regs.sort((a, b) => String(b[ordem]).localeCompare(String(a[ordem])));
    limpar(conteudo);
    if (podeEditar) conteudo.append(formulario = novoForm());
    conteudo.append(el("div", { class: "cartao" }, el("h2", {}, `${SUB[atual]} (${regs.length})`), tabela(colunas, regs)));
  }

  function editar(reg) {
    if (!formulario) return;
    editando = reg;
    preencher(formulario, atual, reg);
    ajustarAoTipo(formulario, atual);
    mostrarErros(formulario, {});
    formulario.querySelector("h2").textContent = "Editar lançamento";
    formulario.querySelector("button[type=submit]").textContent = "Salvar alteração";
    formulario.querySelector(".cancelar-edicao").hidden = false;
    formulario.scrollIntoView({ behavior: "smooth", block: "start" });
    formulario.querySelector("input, select").focus({ preventScroll: true });
  }

  function novoForm() {
    editando = null;
    const campos = camposDoFormulario(atual);
    const extras = atual === "aplicacoes" ? [el("label", { class: "check" }, el("input", { type: "checkbox", name: "isento" }), "Isento de IR (LCI, LCA, debênture incentivada)")] : [];
    const botao = el("button", { type: "submit" }, "Lançar");
    const cancelar = el("button", { type: "button", class: "secundario cancelar-edicao", hidden: true }, "Cancelar edição");
    cancelar.addEventListener("click", () => desenhar());
    const form = el("form", { class: "cartao", novalidate: true }, el("h2", {}, "Novo lançamento"),
      el("div", { class: "campos" }, campos.map(([r, i]) => campoComErro(r, i)), extras),
      el("div", { class: "acoes" }, botao, cancelar));
    form.querySelector("select[name=tipo]")?.addEventListener("change", () => { ajustarAoTipo(form, atual); mostrarErros(form, {}); });
    ajustarAoTipo(form, atual);
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      ocupado(botao, async () => {
        const d = lerFormulario(form, atual);
        if (atual === "movimentacoes" && !d.fator) delete d.fator;
        const erros = validarLancamento(atual, d);
        mostrarErros(form, erros);
        if (Object.keys(erros).length) return;
        try {
          if (editando) {
            PRESERVAR_AO_EDITAR[atual].forEach((k) => { if (editando[k] != null && d[k] === undefined) d[k] = editando[k]; });
            await api.editar(carteira.id, atual, editando.id, d);
            avisar("Alteração salva.", "ok");
          } else {
            await api.incluir(carteira.id, atual, d);
            avisar("Lançado.", "ok");
          }
        } catch (e) {
          mostrarErros(form, errosDaApi(form, e));
          throw e;
        }
        await desenhar();
      });
    });
    return form;
  }
}
