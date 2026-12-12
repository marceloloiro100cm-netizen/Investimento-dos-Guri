// Lançamentos manuais e consulta dos registros de cada tipo.
import { api } from "../api.js";
import { classeSugeridaParaTicker, combinarInstituicoes, combinarInstrumentos } from "../catalogo_ui.js";
import { ajudaDaTela, avisar, CLASSES, confirmar, el, entradaDecimal, fmt, hojeIso, lerNumero, limpar, marcarFormulario, mensagemDeCampo, numeroNoCampo, ocupado, podeSair, rolagem, seletor, tabela, TIPOS_MOV, TIPOS_PROV, TIPOS_RF, trocar } from "../ui.js";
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
  return Object.fromEntries(detalhes.map((x) => [String(x.campo).split(".").pop(), mensagemDeCampo(x.msg)])
    .filter(([k]) => form.querySelector(`[data-campo="${k}"]`)));
}

const SUB = { movimentacoes: "Compras e vendas", proventos: "Proventos", aplicacoes: "Renda fixa" };

function entradaNum(nome, attrs = {}) {
  const { min, ...resto } = attrs; // o mínimo é conferido em regras_lancamento.js
  return entradaDecimal(nome, resto);
}

const POR_PAGINA = 50;

// Texto em que a busca procura: código, nome, emissor, tipo e data como aparece na tela.
function textoDeBusca(x) {
  return [x.ticker, x.nome, x.emissor, TIPOS_MOV[x.tipo], TIPOS_PROV[x.tipo], TIPOS_RF[x.tipo], CLASSES[x.classe],
    fmt.data(x.data || x.data_pagamento || x.inicio)].filter(Boolean).join(" ").toLowerCase();
}

// UX17 + V2-27: códigos da carteira + catálogo de referência de instrumentos e instituições.
const LISTA_ATIVOS = "ativos-conhecidos";
const LISTA_INSTITUICOES = "instituicoes-conhecidas";

export function listaDeAtivos(classes, regs, catalogoInstrumentos = []) {
  const itens = combinarInstrumentos(classes, regs, catalogoInstrumentos);
  return el("datalist", { id: LISTA_ATIVOS }, itens.map((item) => el("option", { value: item.ticker },
    [CLASSES[item.classe] || item.classe, item.nome].filter(Boolean).join(" · "))));
}

export function listaDeInstituicoes(regs, catalogoInstituicoes = []) {
  const itens = combinarInstituicoes(regs, catalogoInstituicoes);
  return el("datalist", { id: LISTA_INSTITUICOES }, itens.map((inst) => el("option", { value: inst.nome },
    inst.fgc ? `${inst.conglomerado} · FGC` : inst.conglomerado)));
}

function camposDoFormulario(col) {
  if (col === "movimentacoes") {
    return [
      ["Data", el("input", { type: "date", name: "data", valor: hojeIso(), required: true })],
      ["Código do ativo", el("input", { type: "text", name: "ticker", maxlength: 6, placeholder: "PETR4", required: true, list: LISTA_ATIVOS, autocomplete: "off" })],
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
      ["Código do ativo", el("input", { type: "text", name: "ticker", maxlength: 6, required: true, list: LISTA_ATIVOS, autocomplete: "off" })],
      ["Tipo", seletor(TIPOS_PROV, "dividendo", { name: "tipo" })],
      ["Data com", el("input", { type: "date", name: "data_com" })],
      ["Data de pagamento", el("input", { type: "date", name: "data_pagamento", required: true })],
      ["Valor por cota (R$)", entradaNum("valor_por_cota", { min: 0 })],
      ["Quantidade", entradaNum("qtd", { min: 0 })],
    ];
  }
  return [
    ["Nome", el("input", { type: "text", name: "nome", maxlength: 80, placeholder: "CDB Banco X 2028", required: true })],
    ["Emissor", el("input", { type: "text", name: "emissor", maxlength: 80, list: LISTA_INSTITUICOES, autocomplete: "off" })],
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
    else if (i.dataset.numero) { const n = lerNumero(i.value); if (n !== null) d[i.name] = n; }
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

// UX15: o que vai ser gravado, em uma frase, antes de clicar em Lançar.
export function previaDoLancamento(col, d) {
  const num = (v) => typeof v === "number" && Number.isFinite(v);
  if (col === "movimentacoes") {
    if (!d.ticker || !d.tipo) return "";
    if (d.tipo === "D" || d.tipo === "G") {
      return num(d.fator) ? `${TIPOS_MOV[d.tipo]} de ${d.ticker} em ${fmt.data(d.data)}: a quantidade ${d.tipo === "D" ? "multiplica" : "divide"} por ${fmt.num(d.fator)}.` : "";
    }
    if (!num(d.qtd) || !num(d.preco)) return "";
    const bruto = d.qtd * d.preco;
    const custos = num(d.custos) ? d.custos : 0;
    if (d.tipo === "B") return `Bonificação de ${fmt.num(d.qtd)} ${d.ticker} em ${fmt.data(d.data)}, com custo de ${fmt.brl(bruto)} somado ao preço médio.`;
    const total = d.tipo === "V" ? bruto - custos : bruto + custos;
    return `${TIPOS_MOV[d.tipo]} de ${fmt.num(d.qtd)} ${d.ticker} a ${fmt.brl(d.preco)} em ${fmt.data(d.data)}`
      + (custos ? `, ${d.tipo === "V" ? "menos" : "mais"} ${fmt.brl(custos)} de custos` : "")
      + `: ${fmt.brl(total)} ${d.tipo === "V" ? "líquidos" : "no total"}.`;
  }
  if (col === "proventos") {
    if (!d.ticker || !num(d.qtd) || !num(d.valor_por_cota)) return "";
    return `${TIPOS_PROV[d.tipo] || d.tipo} de ${d.ticker}: ${fmt.num(d.qtd)} × ${fmt.brl(d.valor_por_cota)} = ${fmt.brl(d.qtd * d.valor_por_cota)} brutos`
      + (d.data_pagamento ? `, pago em ${fmt.data(d.data_pagamento)}.` : ".");
  }
  if (!d.nome || !num(d.valor)) return "";
  const taxa = d.tipo === "pos" ? `${fmt.num(d.pct_cdi ?? 100)}% do CDI` : d.tipo === "pre" ? `${fmt.pct(d.taxa_aa || 0)} ao ano` : `IPCA + ${fmt.pct(d.taxa_aa || 0)}`;
  return `${d.nome}: ${fmt.brl(d.valor)} a ${taxa}` + (d.inicio && d.vencimento ? `, de ${fmt.data(d.inicio)} a ${fmt.data(d.vencimento)}` : "")
    + (d.isento ? ", isento de IR." : ".");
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
    else if (i.dataset.numero) i.value = numeroNoCampo(valores[i.name]);
    else i.value = valores[i.name] ?? "";
  });
}

export async function telaLancamentos({ carteira }) {
  const podeEditar = carteira.papel !== "leitor";
  let atual = "movimentacoes";
  let formulario = null; // formulário de lançamento em uso
  let editando = null; // registro em edição, ou null para lançamento novo
  let sujo = false;    // formulário com alteração não salva (UX16)
  let voltarPara = null; // registro a mostrar depois de salvar ou cancelar a edição (UX14)
  marcarFormulario(() => sujo);
  const classes = await api.classes(carteira.id).catch(() => ({})); // só para sugerir; sem isso o formulário funciona
  const catalogo = await api.catalogo().catch(() => ({ instrumentos: [], instituicoes: [] }));
  let instrumentosCombinados = combinarInstrumentos(classes, [], catalogo.instrumentos);
  const conteudo = el("div", {});
  const botoes = Object.entries(SUB).map(([k, v]) => {
    const b = el("button", { type: "button", class: "secundario", "aria-pressed": String(k === atual) }, v);
    b.addEventListener("click", async () => {
      if (k === atual || !(await podeSair())) return;
      marcarFormulario(() => sujo);
      atual = k;
      botoes.forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      desenhar();
    });
    return b;
  });
  const raiz = el("div", {}, el("h1", {}, "Lançamentos"),
    ajudaDaTela([
      "Escolha o tipo (compras e vendas, proventos ou renda fixa) nos botões abaixo; o formulário mostra só os campos daquele tipo.",
      "Antes de lançar, a frase embaixo do formulário mostra o que vai ser gravado.",
      "Para corrigir, use Editar na linha: a tela sobe para o formulário e volta para a linha depois de salvar.",
      "Muitas operações? Importar o extrato é mais rápido do que lançar uma por uma.",
    ], [["preco-medio", "Preço médio"], ["custos", "Custos"], ["desdobramento", "Desdobramento"], ["bonificacao", "Bonificação"]]),
    el("div", { class: "acoes calc-lista" }, botoes), conteudo);
  await desenhar();
  return raiz;

  async function desenhar() {
    limpar(conteudo).append(el("p", { class: "carregando" }, "Carregando os lançamentos…", el("br"), el("progress", { "aria-label": "Carregando os lançamentos" })));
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
    sujo = false;
    limpar(conteudo);
    if (podeEditar) {
      instrumentosCombinados = combinarInstrumentos(classes, regs, catalogo.instrumentos);
      conteudo.append(
        listaDeAtivos(classes, regs, catalogo.instrumentos),
        listaDeInstituicoes(regs, catalogo.instituicoes),
        formulario = novoForm(),
      );
    }
    conteudo.append(cartaoRegistros(colunas, regs));
    if (voltarPara) voltarAoRegistro(voltarPara);
    voltarPara = null;
  }

  // UX14: depois de editar, a tela volta à linha do registro, destacada, com o foco no botão Editar.
  function voltarAoRegistro(id) {
    const linha = [...conteudo.querySelectorAll("tr[data-id]")].find((tr) => tr.dataset.id === id);
    if (!linha) return;
    linha.classList.add("destacada");
    linha.scrollIntoView({ behavior: rolagem(), block: "center" });
    linha.querySelector("button")?.focus({ preventScroll: true });
    setTimeout(() => linha.classList.remove("destacada"), 4000);
  }

  // UX13: busca por código, nome, tipo ou data, e 50 linhas por vez.
  function cartaoRegistros(colunas, regs) {
    const busca = el("input", { type: "search", placeholder: "Buscar por código, nome, tipo ou data (dd/mm/aaaa)",
      "aria-label": `Buscar em ${SUB[atual]}` });
    const titulo = el("h2", {});
    const lista = el("div", {});
    let mostrar = POR_PAGINA;
    const indice = regs.map((x) => [x, textoDeBusca(x)]);
    const filtrar = () => {
      const termos = busca.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
      const achados = indice.filter(([, t]) => termos.every((p) => t.includes(p))).map(([x]) => x);
      titulo.textContent = termos.length ? `${SUB[atual]} (${achados.length} de ${regs.length})` : `${SUB[atual]} (${regs.length})`;
      const mais = el("button", { type: "button", class: "secundario" }, `Mostrar mais ${Math.min(POR_PAGINA, achados.length - mostrar)}`);
      mais.addEventListener("click", () => { mostrar += POR_PAGINA; filtrar(); });
      const limparBusca = el("button", { type: "button", class: "secundario" }, "Limpar a busca");
      limparBusca.addEventListener("click", () => { busca.value = ""; filtrar(); busca.focus(); });
      trocar(lista,
        tabela(colunas, achados.slice(0, mostrar), { vazio: termos.length ? "Nada encontrado com essa busca." : "Nada por aqui ainda.", chave: (x) => x.id }),
        termos.length && !achados.length ? el("div", { class: "acoes" }, limparBusca) : null,
        achados.length > mostrar ? el("div", { class: "acoes" }, el("span", { class: "suave pequeno" }, `Mostrando ${mostrar} de ${achados.length}.`), mais) : null);
    };
    busca.addEventListener("input", () => { mostrar = POR_PAGINA; filtrar(); });
    filtrar();
    return el("div", { class: "cartao" }, titulo, regs.length ? el("div", { class: "busca" }, busca) : null, lista);
  }

  function editar(reg) {
    if (!formulario) return;
    editando = reg;
    sujo = false;
    preencher(formulario, atual, reg);
    ajustarAoTipo(formulario, atual);
    formulario.dispatchEvent(new Event("change")); // atualiza a prévia com o registro em edição
    mostrarErros(formulario, {});
    formulario.querySelector("h2").textContent = "Editar lançamento";
    formulario.querySelector("button[type=submit]").textContent = "Salvar alteração";
    formulario.querySelector(".cancelar-edicao").hidden = false;
    formulario.scrollIntoView({ behavior: rolagem(), block: "start" });
    formulario.querySelector("input, select").focus({ preventScroll: true });
  }

  function novoForm() {
    editando = null;
    const campos = camposDoFormulario(atual);
    const extras = atual === "aplicacoes" ? [el("label", { class: "check" }, el("input", { type: "checkbox", name: "isento" }), "Isento de IR (LCI, LCA, debênture incentivada)")] : [];
    const botao = el("button", { type: "submit" }, "Lançar");
    const cancelar = el("button", { type: "button", class: "secundario cancelar-edicao", hidden: true }, "Cancelar edição");
    cancelar.addEventListener("click", async () => {
      if (!(await podeSair())) return;
      voltarPara = editando && editando.id;
      desenhar();
    });
    const previa = el("p", { class: "previa", role: "status", "aria-live": "polite" });
    const form = el("form", { class: "cartao", novalidate: true }, el("h2", {}, "Novo lançamento"),
      el("div", { class: "campos" }, campos.map(([r, i]) => campoComErro(r, i)), extras),
      previa,
      el("div", { class: "acoes" }, botao, cancelar));
    const atualizarPrevia = () => {
      const d = lerFormulario(form, atual);
      previa.textContent = previaDoLancamento(atual, d);
      previa.hidden = !previa.textContent;
    };
    form.addEventListener("input", atualizarPrevia);
    form.addEventListener("change", atualizarPrevia);
    form.querySelector("select[name=tipo]")?.addEventListener("change", () => { ajustarAoTipo(form, atual); mostrarErros(form, {}); });
    const classe = form.querySelector("select[name=classe]");
    form.querySelector("input[name=ticker]")?.addEventListener("change", (ev) => {
      const codigo = ev.target.value.trim().toUpperCase();
      const conhecida = classes[codigo] || classeSugeridaParaTicker(codigo, instrumentosCombinados);
      if (classe && conhecida && CLASSES[conhecida]) classe.value = conhecida; // UX17 + V2-27: classe da carteira ou do catálogo
    });
    form.addEventListener("input", () => { sujo = true; });
    ajustarAoTipo(form, atual);
    atualizarPrevia();
    form.addEventListener("submit", (ev) => {
      ev.preventDefault();
      ocupado(botao, async () => {
        const d = lerFormulario(form, atual);
        if (atual === "movimentacoes" && !d.fator) delete d.fator;
        const naoNumeros = Object.fromEntries(Object.entries(d).filter(([, v]) => Number.isNaN(v))
          .map(([k]) => [k, "Número não reconhecido. Use, por exemplo, 1.234,56 ou 12,5."]));
        const erros = { ...validarLancamento(atual, d), ...naoNumeros };
        mostrarErros(form, erros);
        if (Object.keys(erros).length) return;
        try {
          if (editando) {
            PRESERVAR_AO_EDITAR[atual].forEach((k) => { if (editando[k] != null && d[k] === undefined) d[k] = editando[k]; });
            await api.editar(carteira.id, atual, editando.id, d);
            voltarPara = editando.id;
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
