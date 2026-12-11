// Importação em três passos: escolher arquivo, revisar (e mapear colunas se preciso), confirmar.
import { api } from "../api.js";
import { cartaoConferencia, listaDeArquivos, MAX_ARQUIVOS, nomeDoFormato, semRepetidosNoLote } from "./importar_lote.js";
import { ajudaDaTela, avisar, caixa, CLASSES, confirmar, dinheiro, el, fmt, limpar, ocupado, seletor, tabela, TIPOS_MOV, TIPOS_PROV, trocar } from "../ui.js";

const ROTULOS_CAMPOS = {
  data: "Data", ticker: "Código do ativo", tipo: "Compra/venda ou tipo", qtd: "Quantidade", preco: "Preço",
  custos: "Custos", classe: "Classe", data_pagamento: "Data de pagamento", valor_por_cota: "Valor por cota",
  data_com: "Data com", valor_total: "Valor total", nome: "Nome", emissor: "Emissor", pct_cdi: "% do CDI",
  taxa_aa: "Taxa % a.a.", valor: "Valor aplicado", inicio: "Início", vencimento: "Vencimento",
};
const CAMPOS_DESTINO = {
  movimentacoes: ["data", "ticker", "tipo", "qtd", "preco", "custos", "classe"],
  proventos: ["ticker", "tipo", "data_pagamento", "valor_por_cota", "qtd", "valor_total", "data_com"],
  aplicacoes: ["nome", "emissor", "tipo", "pct_cdi", "taxa_aa", "valor", "inicio", "vencimento"],
};

// UX25 e UX26: o caminho para conseguir o arquivo, conforme a origem.
const MODELO = (arquivo, rotulo) => el("a", { href: `modelos/${arquivo}`, download: true }, rotulo);
export const ORIGENS = {
  b3: ["B3 (Área do Investidor)", () => [
    "Entre na Área do Investidor da B3 com o seu CPF.",
    "Em Extratos, baixe em Excel a Negociação (compras e vendas, desde a primeira compra) e a Movimentação (dividendos, JCP, rendimentos, desdobramentos e bonificações).",
    "Se quiser, baixe também Proventos recebidos, Eventos (proventos a receber) e a Posição de hoje: a Posição serve para conferir as quantidades.",
    "Escolha ou arraste todos os arquivos de uma vez aqui. O app reconhece cada um, e o que aparece em dois relatórios não entra repetido.",
    "O extrato de Negociação não traz custos (corretagem e taxas). Se quiser o preço médio exato, importe também as notas de corretagem.",
  ]],
  nota: ["Nota de corretagem (PDF)", () => [
    "No site ou aplicativo da corretora, procure Notas de corretagem.",
    "Baixe o PDF de cada dia em que houve compra ou venda (o padrão SINACOR, usado pela maioria das corretoras).",
    "Se o PDF pedir senha, abra-o e salve uma cópia sem senha: o app não lê arquivo protegido.",
    "Importe aqui. A nota traz os custos; a compra que veio antes pelo extrato da B3 sem custos recebe os custos da nota.",
  ]],
  banco: ["Outro banco ou corretora (planilha)", () => [
    "No site do banco ou da corretora, exporte o extrato de investimentos em CSV ou Excel.",
    "Importe aqui, junto com os da B3 se quiser. O app reconhece as colunas pelo nome (data, ativo, quantidade, preço; ou produto, valor aplicado, vencimento e taxa).",
    "Se não reconhecer, mostra as colunas e você diz qual é cada uma.",
    "Colunas como conta, agência e CPF são ignoradas: o app não guarda esses dados.",
  ]],
  rf: ["Renda fixa (CDB, Tesouro, LCI)", () => [
    el("span", {}, "Baixe o modelo de ", MODELO("renda-fixa.csv", "renda fixa"), " e preencha uma linha por aplicação: nome, emissor, tipo, taxa, valor, início e vencimento."),
    "Os dados estão na nota de aplicação ou no extrato do banco; no Tesouro Direto, no extrato do site do Tesouro.",
    "Importe aqui. Para uma ou duas aplicações, é mais rápido lançar à mão em Lançamentos › Renda fixa.",
  ]],
  modelo: ["Planilha própria", () => [
    el("span", {}, "Baixe o modelo de ", MODELO("movimentacoes.csv", "compras e vendas"), " ou de ", MODELO("proventos.csv", "proventos"), "."),
    "Copie os seus dados para o modelo, uma operação por linha, no mesmo formato das linhas de exemplo (data como 2026-01-10 e ponto nos decimais).",
    "Importe aqui e confira a revisão antes de confirmar.",
  ]],
};

export function guiaDaOrigem() {
  const pedida = sessionStorage.getItem("guri.origem"); // escolhida em "O que você quer fazer primeiro?" (UX03)
  sessionStorage.removeItem("guri.origem");
  const escolha = seletor(Object.fromEntries(Object.entries(ORIGENS).map(([k, [rotulo]]) => [k, rotulo])),
    ORIGENS[pedida] ? pedida : "b3", { "aria-label": "De onde vem o arquivo" });
  const passos = el("ol", { class: "passo-a-passo" });
  const mostrar = () => trocar(passos, ORIGENS[escolha.value][1]().map((t) => el("li", {}, t)));
  escolha.addEventListener("change", mostrar);
  mostrar();
  return el("div", { class: "guia-origem" }, el("label", { class: "linha-rotulo" }, "De onde vem o arquivo? ", escolha), passos);
}

// UX30: o que o arquivo traz, em números, antes e depois de confirmar.
export function resumoDaImportacao(movs, provs, aplics) {
  const datas = [...movs.map((x) => x.data), ...provs.map((x) => x.data_pagamento), ...aplics.map((x) => x.inicio)].filter(Boolean).sort();
  const soma = (lista, f) => lista.reduce((a, x) => a + (f(x) || 0), 0);
  const compras = movs.filter((x) => x.tipo === "C");
  const vendas = movs.filter((x) => x.tipo === "V");
  const eventos = movs.length - compras.length - vendas.length;
  const n = (k, um, varios) => `${k} ${k === 1 ? um : varios}`;
  const itens = [
    datas.length ? el("li", {}, `Período: ${fmt.data(datas[0])} a ${fmt.data(datas[datas.length - 1])}.`) : null,
    compras.length ? el("li", {}, `${n(compras.length, "compra", "compras")}: `, dinheiro(soma(compras, (x) => x.qtd * x.preco)), ".") : null,
    vendas.length ? el("li", {}, `${n(vendas.length, "venda", "vendas")}: `, dinheiro(soma(vendas, (x) => x.qtd * x.preco)), ".") : null,
    eventos ? el("li", {}, `${n(eventos, "evento", "eventos")} (desdobramento, grupamento ou bonificação).`) : null,
    provs.length ? el("li", {}, `${n(provs.length, "provento", "proventos")}: `, dinheiro(soma(provs, (x) => x.qtd * x.valor_por_cota)), " brutos.") : null,
    aplics.length ? el("li", {}, `${n(aplics.length, "aplicação", "aplicações")} de renda fixa: `, dinheiro(soma(aplics, (x) => x.valor)), ".") : null,
  ].filter(Boolean);
  return itens.length ? el("ul", { class: "resumo-importacao" }, itens) : null;
}

// UX29: tabelas longas da revisão em páginas de 50 linhas.
const POR_PAGINA_REVISAO = 50;
function paginada(construir, linhas) {
  const caixaTabela = el("div", {});
  let limite = POR_PAGINA_REVISAO;
  const desenhar = () => {
    const mais = el("button", { type: "button", class: "secundario" }, `Mostrar mais ${Math.min(POR_PAGINA_REVISAO, linhas.length - limite)}`);
    mais.addEventListener("click", () => { limite += POR_PAGINA_REVISAO; desenhar(); });
    trocar(caixaTabela, construir(linhas.slice(0, limite)), linhas.length > limite
      ? el("div", { class: "acoes" }, el("span", { class: "suave pequeno" }, `Mostrando ${limite} de ${linhas.length} linhas.`), mais) : null);
  };
  desenhar();
  return { caixa: caixaTabela, desenhar, tudo: () => { limite = linhas.length; desenhar(); } };
}

export async function telaImportar({ carteira }) {
  const podeEditar = carteira.papel !== "leitor";
  const area = el("div", {});
  const historico = el("div", { class: "cartao" });
  const raiz = el("div", {}, el("h1", {}, "Importar"),
    ajudaDaTela([
      "Pode mandar vários arquivos de uma vez (B3, notas, planilha do banco): o app reconhece cada um e junta tudo numa revisão só.",
      "Na revisão, nada é gravado ainda: complete o que falta (código, classe ou fator) e confira o resumo.",
      "O que já está na carteira não entra repetido. Importou errado? Use Desfazer em \"Importações feitas\".",
    ], [["custos", "Custos"], ["desdobramento", "Desdobramento"], ["data-com", "Data com"]]),
    area, historico);
  if (!podeEditar) {
    area.append(caixa("info", "Seu papel nesta carteira é leitor: você vê as importações, mas não pode importar."));
  } else {
    passoArquivo();
  }
  await desenharHistorico();
  return raiz;

  async function desenharHistorico() {
    const lista = await api.importacoes(carteira.id);
    limpar(historico).append(el("h2", {}, "Importações feitas"), tabela([
      { titulo: "Quando", valor: (i) => fmt.quando(i.em) },
      { titulo: "Arquivo", valor: (i) => i.nome_arquivo },
      { titulo: "Formato", valor: (i) => nomeDoFormato(i.formato) },
      {
        titulo: "Registros", num: true, valor: (i) => {
          const n = Object.values(i.contagem || {}).reduce((a, b) => a + b, 0);
          const rep = Object.values(i.repetidos || {}).reduce((a, b) => a + b, 0);
          if (i.status === "pendente") return el("span", { class: "etiqueta ouro", title: "A importação parou no meio. Use Desfazer e importe de novo." }, "incompleta: desfaça");
          return rep ? `${fmt.num(n)} (+${fmt.num(rep)} já existiam)` : fmt.num(n);
        },
      },
      { titulo: "Por", valor: (i) => i.por },
      {
        titulo: "", valor: (i) => {
          if (!podeEditar) return "";
          const b = el("button", { type: "button", class: "fino secundario" }, "Desfazer");
          b.addEventListener("click", () => ocupado(b, async () => {
            if (!(await confirmar(`Apagar os registros que vieram de "${i.nome_arquivo}"?`, { titulo: "Desfazer importação", botao: "Desfazer", perigo: true }))) return;
            const r = await api.desfazer(carteira.id, i.id);
            avisar(`${r.apagados} registros apagados.`, "ok");
            await desenharHistorico();
          }));
          return b;
        },
      },
    ], lista, { vazio: "Nenhuma importação ainda." }));
  }

  function passos(n) {
    return el("div", { class: "passos" }, ["1. Arquivo", "2. Revisar", "3. Pronto"].map((t, k) => el("span", { class: k === n ? "ativo" : undefined }, t)));
  }

  function passoArquivo() {
    const entrada = el("input", { type: "file", accept: ".csv,.txt,.xlsx,.xls,.pdf", id: "arquivo", multiple: true });
    const zona = el("div", { class: "zona-arquivo" },
      el("p", {}, el("strong", {}, "Escolha ou arraste os arquivos"), " (pode ser vários de uma vez)"), entrada,
      el("p", { class: "suave pequeno" }, `CSV, XLSX, XLS ou PDF, até 10 MB cada e ${MAX_ARQUIVOS} por vez. Os arquivos são lidos no servidor e não ficam guardados: só os registros que você confirmar.`));
    zona.addEventListener("dragover", (e) => { e.preventDefault(); zona.classList.add("sobre"); });
    zona.addEventListener("dragleave", () => zona.classList.remove("sobre"));
    zona.addEventListener("drop", (e) => {
      e.preventDefault();
      zona.classList.remove("sobre");
      if (e.dataTransfer.files.length) analisarVarios([...e.dataTransfer.files]);
    });
    entrada.addEventListener("change", () => entrada.files.length && analisarVarios([...entrada.files]));
    limpar(area).append(el("div", { class: "cartao" }, passos(0), zona,
      el("h3", {}, "Como conseguir o arquivo"),
      guiaDaOrigem(),
      el("p", { class: "pequeno" }, "Modelos para preencher: ",
        el("a", { href: "modelos/movimentacoes.csv", download: true }, "compras e vendas"), " · ",
        el("a", { href: "modelos/proventos.csv", download: true }, "proventos"), " · ",
        el("a", { href: "modelos/renda-fixa.csv", download: true }, "renda fixa"))));
  }

  async function analisar(arquivo, mapa) {
    if (arquivo.size > 10 * 1024 * 1024) {
      avisar("Arquivo maior que 10 MB.", "erro");
      return;
    }
    limpar(area).append(el("div", { class: "cartao" }, passos(1), el("p", { class: "carregando" }, `Lendo ${arquivo.name}…`, el("br"), el("progress", { "aria-label": "Lendo o arquivo" }))));
    try {
      const r = await api.analisar(carteira.id, arquivo, mapa);
      if (r.formato === "desconhecido") passoMapear(arquivo, r);
      else passoRevisar([{ arquivo, r }]);
    } catch (e) {
      limpar(area).append(el("div", { class: "cartao" }, passos(0), caixa("erro", e.message)));
      const b = el("button", { type: "button", class: "secundario" }, "Escolher outro arquivo");
      b.addEventListener("click", passoArquivo);
      area.firstChild.append(b);
    }
  }

  // Vários arquivos: lê um por um, junta os reconhecidos numa revisão só e deixa os outros para depois.
  async function analisarVarios(arquivos) {
    const grandes = arquivos.filter((a) => a.size > 10 * 1024 * 1024);
    if (grandes.length) avisar(`Maior que 10 MB, ficou de fora: ${grandes.map((a) => a.name).join(", ")}.`, "erro");
    if (arquivos.length > MAX_ARQUIVOS) avisar(`Até ${MAX_ARQUIVOS} arquivos por vez: os outros ficaram de fora.`, "erro");
    const lista = arquivos.filter((a) => a.size <= 10 * 1024 * 1024).slice(0, MAX_ARQUIVOS);
    if (lista.length <= 1) {
      if (lista.length) analisar(lista[0]);
      return;
    }
    const texto = el("p", { class: "carregando", role: "status" });
    const barra = el("progress", { max: lista.length, value: 0, "aria-label": "Lendo os arquivos" });
    limpar(area).append(el("div", { class: "cartao" }, passos(1), texto, barra));
    const lidos = [];
    const falhas = [];
    for (const [k, arquivo] of lista.entries()) {
      texto.textContent = `Lendo ${k + 1} de ${lista.length}: ${arquivo.name}…`;
      try {
        lidos.push({ arquivo, r: await api.analisar(carteira.id, arquivo) });
      } catch (e) {
        falhas.push({ arquivo, erro: e.message });
      }
      barra.value = k + 1;
    }
    passoRevisar(lidos.filter((x) => x.r.formato !== "desconhecido"),
      { semFormato: lidos.filter((x) => x.r.formato === "desconhecido"), falhas });
  }

  function passoMapear(arquivo, r) {
    const m = r.mapeamento;
    const destino = seletor({ movimentacoes: "Compras e vendas", proventos: "Proventos", aplicacoes: "Renda fixa" }, "movimentacoes");
    const camposBox = el("div", { class: "campos" });
    const opcoes = { "": "(não usar)" };
    m.colunas.forEach((c) => { opcoes[String(c.indice)] = c.nome; });
    function desenharCampos() {
      limpar(camposBox).append(CAMPOS_DESTINO[destino.value].map((cp) => el("div", {},
        el("label", {}, ROTULOS_CAMPOS[cp], seletor(opcoes, "", { dados: { campo: cp } })))));
    }
    destino.addEventListener("change", desenharCampos);
    desenharCampos();
    const botao = el("button", { type: "button" }, "Ler com este mapeamento");
    botao.addEventListener("click", () => {
      const colunas = {};
      camposBox.querySelectorAll("select").forEach((s) => { if (s.value !== "") colunas[s.dataset.campo] = Number(s.value); });
      analisar(arquivo, { destino: destino.value, linha_cabecalho: m.linha_cabecalho, colunas });
    });
    const voltar = el("button", { type: "button", class: "secundario" }, "Outro arquivo");
    voltar.addEventListener("click", passoArquivo);
    limpar(area).append(el("div", { class: "cartao" }, passos(1),
      caixa("info", `Não reconheci o formato de "${arquivo.name}". Diga o que cada coluna significa. Colunas como conta, agência e CPF não aparecem: o app não guarda esses dados.`),
      el("label", {}, "O que este arquivo traz?", destino), el("h3", {}, "Colunas"), camposBox,
      el("h3", {}, "Primeiras linhas"),
      tabela(m.colunas.map((c, k) => ({ titulo: c.nome, valor: (l) => l[k] })), m.exemplos),
      el("div", { class: "acoes" }, botao, voltar)));
  }

  function passoRevisar(itens, { semFormato = [], falhas = [] } = {}) {
    const deArquivo = (r) => ({
      movs: r.movimentacoes || (r.destino === "movimentacoes" ? r.registros : []),
      provs: r.proventos || (r.destino === "proventos" ? r.registros : []),
      aplics: r.destino === "aplicacoes" ? r.registros : [],
    });
    // a Posição da B3 diz a classe de cada ativo: completa as linhas que vieram sem
    const posicao = itens.filter((x) => x.r.formato === "b3_posicao").pop();
    const classesB3 = posicao ? posicao.r.classes || {} : {};
    const [movs, movsRepetidas] = semRepetidosNoLote(itens.flatMap(({ r }, k) => deArquivo(r).movs
      .map((x) => ({ ...x, classe: x.classe || classesB3[x.ticker] || null, _i: k }))), "movimentacoes");
    const [provs, provsRepetidos] = semRepetidosNoLote(itens.flatMap(({ r }, k) => deArquivo(r).provs.map((x) => ({ ...x, _i: k }))), "proventos");
    const [aplics, aplicsRepetidas] = semRepetidosNoLote(itens.flatMap(({ r }, k) => deArquivo(r).aplics.map((x) => ({ ...x, _i: k }))), "aplicacoes");
    const repetidasNoLote = movsRepetidas + provsRepetidos + aplicsRepetidas;
    const varios = itens.length > 1;
    if (!itens.length) {
      const voltar = el("button", { type: "button", class: "secundario" }, "Escolher outros arquivos");
      voltar.addEventListener("click", passoArquivo);
      const mapear = semFormato.map(({ arquivo, r }) => {
        const b = el("button", { type: "button" }, `Dizer as colunas de ${arquivo.name}`);
        b.addEventListener("click", () => passoMapear(arquivo, r));
        return b;
      });
      limpar(area).append(el("div", { class: "cartao" }, passos(1), listaDeArquivos([], { semFormato, falhas }),
        el("div", { class: "acoes" }, mapear, voltar)));
      return;
    }
    const deQuem = (k) => (varios ? el("strong", {}, `${nomeDoFormato(itens[k].r.formato)}: `) : null);
    const controles = new WeakMap(); // linha -> { campo: elemento }, para marcar o que falta
    const guardar = (obj, chave, e) => {
      controles.set(obj, { ...(controles.get(obj) || {}), [chave]: e });
      e.setAttribute("aria-label", `${chave === "ticker" ? "Código do ativo" : chave === "classe" ? "Classe" : chave} da linha de ${fmt.data(obj.data || obj.data_pagamento)}`);
      e.addEventListener("change", () => e.removeAttribute("aria-invalid"));
      return e;
    };
    const editavel = (obj, chave, tipo = "text") => {
      const i = el("input", { type: tipo, valor: obj[chave] ?? "", step: tipo === "number" ? "any" : undefined });
      i.addEventListener("change", () => { obj[chave] = tipo === "number" ? Number(i.value) : i.value.trim().toUpperCase(); });
      return guardar(obj, chave, i);
    };
    // UX28: escolher a classe de uma linha preenche as outras linhas sem classe do mesmo ativo
    const selClasse = (obj) => {
      const s = seletor({ "": "escolha…", ...CLASSES }, obj.classe || "");
      s.addEventListener("change", () => {
        obj.classe = s.value || null;
        if (!obj.classe || !obj.ticker) return;
        movs.filter((o) => o !== obj && o.ticker === obj.ticker && !o.classe).forEach((o) => {
          o.classe = obj.classe;
          const outro = (controles.get(o) || {}).classe;
          if (outro) { outro.value = obj.classe; outro.removeAttribute("aria-invalid"); }
        });
        atualizarLote();
      });
      return guardar(obj, "classe", s);
    };
    const classeLote = seletor({ "": "escolha…", ...CLASSES }, "", { "aria-label": "Classe para as linhas sem classe" });
    const aplicarLote = el("button", { type: "button", class: "secundario fino" }, "Aplicar");
    const textoLote = el("span", {});
    const lote = el("div", { class: "lote" }, textoLote, classeLote, aplicarLote);
    function atualizarLote() {
      const sem = movs.filter((x) => !x.classe).length;
      lote.hidden = !sem;
      textoLote.textContent = `${sem} ${sem === 1 ? "linha está" : "linhas estão"} sem classe. Classe para todas elas: `;
    }
    aplicarLote.addEventListener("click", () => {
      if (!classeLote.value) { classeLote.focus(); return; }
      movs.filter((x) => !x.classe).forEach((x) => { x.classe = classeLote.value; });
      pagMov.desenhar();
      atualizarLote();
      avisar("Classe aplicada às linhas que estavam sem.", "ok", 3000);
    });
    const faltas = el("div", {});
    const colunasMov = [
      { titulo: "Data", valor: (x) => fmt.data(x.data) },
      { titulo: "Ativo", valor: (x) => (x.ticker ? x.ticker : editavel(x, "ticker")) },
      { titulo: "Classe", valor: (x) => selClasse(x) },
      { titulo: "Tipo", valor: (x) => TIPOS_MOV[x.tipo] || x.tipo },
      { titulo: "Qtd.", num: true, valor: (x) => fmt.num(x.qtd) },
      { titulo: "Preço", num: true, valor: (x) => fmt.brl(x.preco) },
      { titulo: "Custos", valor: (x) => editavel(x, "custos", "number") },
      { titulo: "Fator", valor: (x) => (x.tipo === "D" || x.tipo === "G" ? editavel(x, "fator", "number") : "") },
    ];
    const pagMov = paginada((ls) => tabela(colunasMov, ls, { vazio: "Sem compras e vendas." }), movs);
    atualizarLote();
    const colunasProv = [
      { titulo: "Pagamento", valor: (x) => fmt.data(x.data_pagamento) },
      { titulo: "Ativo", valor: (x) => x.ticker },
      { titulo: "Tipo", valor: (x) => TIPOS_PROV[x.tipo] || x.tipo },
      { titulo: "Qtd.", num: true, valor: (x) => fmt.num(x.qtd) },
      { titulo: "Valor por cota", valor: (x) => editavel(x, "valor_por_cota", "number") },
    ];
    const pagProv = paginada((ls) => tabela(colunasProv, ls, { vazio: "Sem proventos." }), provs);
    const colunasRf = [
      { titulo: "Nome", valor: (x) => x.nome }, { titulo: "Tipo", valor: (x) => x.tipo },
      { titulo: "Valor", num: true, valor: (x) => fmt.brl(x.valor) },
      { titulo: "Início", valor: (x) => fmt.data(x.inicio) }, { titulo: "Vencimento", valor: (x) => fmt.data(x.vencimento) },
    ];
    const pagRf = paginada((ls) => tabela(colunasRf, ls, { vazio: "" }), aplics);

    const temRegistros = movs.length + provs.length + aplics.length > 0;
    const botao = el("button", { type: "button" }, temRegistros ? "Confirmar importação" : "Conferir com a carteira");
    botao.addEventListener("click", () => ocupado(botao, async () => {
      const falta = (x) => [!x.ticker && "ticker", !x.classe && "classe", (x.tipo === "D" || x.tipo === "G") && !x.fator && "fator"].filter(Boolean);
      const faltando = movs.filter((x) => falta(x).length);
      if (faltando.length) {
        pagMov.tudo(); // as linhas com falta podem estar além da primeira página
        const marcados = faltando.flatMap((x) => falta(x).map((c) => (controles.get(x) || {})[c]).filter(Boolean));
        marcados.forEach((e) => e.setAttribute("aria-invalid", "true"));
        const ir = el("button", { type: "button", class: "fino" }, "Ir para a próxima");
        ir.addEventListener("click", () => {
          const prox = marcados.find((e) => e.getAttribute("aria-invalid") === "true");
          if (prox) prox.focus();
        });
        limpar(faltas).append(caixa("alerta", `${faltando.length} linha(s) precisam de código do ativo, classe ou fator. `,
          "Os campos estão marcados em vermelho na tabela de compras e vendas. ", ir));
        marcados[0]?.focus();
        return;
      }
      limpar(faltas);
      const limparMov = ({ descricao, _i, ...resto }) => ({ ...resto, descricao: descricao || undefined, fator: resto.fator || undefined });
      const semOrigem = ({ _i, ...resto }) => resto;
      const feitos = [];
      for (const [k, { arquivo, r }] of itens.entries()) {
        const m = movs.filter((x) => x._i === k);
        const p = provs.filter((x) => x._i === k);
        const a = aplics.filter((x) => x._i === k);
        if (!m.length && !p.length && !a.length) { // a Posição só confere; o resto já veio em outro arquivo do lote
          feitos.push({ arquivo, r, nota: r.formato === "b3_posicao" ? "usada para conferir as quantidades" : "tudo já veio em outro arquivo deste lote" });
          continue;
        }
        const classes = Object.fromEntries(m.map((x) => [x.ticker, x.classe]));
        try {
          feitos.push({ arquivo, r, res: await api.confirmar(carteira.id, {
            nome_arquivo: arquivo.name.slice(0, 120), hash: r.hash, formato: r.formato,
            movimentacoes: m.map(limparMov), proventos: p.map(semOrigem), aplicacoes: a.map(semOrigem), classes,
          }) });
        } catch (e) {
          feitos.push({ arquivo, r, erro: e.message });
        }
      }
      const gravados = feitos.filter((x) => x.res);
      const soma = (campo) => gravados.reduce((t, x) => t + ((x.res && x.res[campo]) || 0), 0);
      const repetidos = gravados.reduce((t, x) => t + Object.values((x.res && x.res.repetidos) || {}).reduce((a, b) => a + b, 0), 0);
      const erros = feitos.filter((x) => x.erro);
      // a conferência se redesenha depois de cada lançamento feito por ela
      const lancadas = new Set();
      let conferencia = null;
      const desenharConferencia = async () => {
        const novo = cartaoConferencia(posicao.r.posicao || [], (await api.painel(carteira.id)).posicoes, posicao.r.renda_fixa_b3 || [],
          { carteira, aoLancar: desenharConferencia, lancadas });
        if (conferencia) conferencia.replaceWith(novo);
        conferencia = novo;
      };
      if (posicao) await desenharConferencia();
      const mapear = semFormato.map(({ arquivo, r }) => {
        const b = el("button", { type: "button", class: "secundario" }, `Dizer as colunas de ${arquivo.name}`);
        b.addEventListener("click", () => passoMapear(arquivo, r));
        return b;
      });
      limpar(area).append(el("div", { class: "cartao" }, passos(2),
        temRegistros ? caixa(gravados.length ? "ok" : "erro",
          `Importado: ${soma("movimentacoes")} movimentações, ${soma("proventos")} proventos, ${soma("aplicacoes")} aplicações.`) : null,
        varios ? el("ul", { class: "lista-arquivos" }, feitos.map((x) => el("li", {}, el("strong", {}, x.arquivo.name),
          x.erro ? el("span", { class: "negativo" }, `não entrou: ${x.erro}`)
            : el("span", { class: "suave" }, `${nomeDoFormato(x.r.formato)}: ${x.nota || `${x.res.movimentacoes + x.res.proventos + x.res.aplicacoes} novos`}`)))) : null,
        !varios && erros.length ? caixa("erro", erros[0].erro) : null,
        temRegistros ? [el("h3", {}, varios ? "O que os arquivos trouxeram" : "O que o arquivo trouxe"), resumoDaImportacao(movs, provs, aplics)] : null,
        repetidos ? caixa("info", `${repetidos} linha(s) já estavam na carteira (de um extrato anterior, de outro relatório deste lote ou lançadas à mão) e não foram repetidas.`) : null,
        soma("custos_completados") ? caixa("info", `${soma("custos_completados")} compra(s) ou venda(s) que vieram sem custos (extrato da B3) receberam os custos deste arquivo.`) : null,
        soma("proventos_confirmados") ? caixa("info", `${soma("proventos_confirmados")} provento(s) que estavam a receber foram confirmados como pagos.`) : null,
        mapear.length ? [caixa("alerta", "Faltam os arquivos que não reconheci: diga o que cada coluna significa."), el("div", { class: "acoes" }, mapear)] : null,
        el("div", { class: "acoes" }, el("a", { href: "#/painel" }, "Ver o painel"))), conferencia);
      const outro = el("button", { type: "button", class: "secundario" }, "Importar outro arquivo");
      outro.addEventListener("click", passoArquivo);
      area.firstChild.append(outro);
      await desenharHistorico();
    }));
    const cancelar = el("button", { type: "button", class: "secundario" }, "Cancelar");
    cancelar.addEventListener("click", passoArquivo);
    const revisar = itens.flatMap(({ r }, k) => r.revisar.map((t) => (varios ? `${nomeDoFormato(r.formato)}, ${t}` : t)));
    limpar(area).append(el("div", { class: "cartao" }, passos(1),
      listaDeArquivos(itens, { semFormato, falhas }),
      repetidasNoLote ? caixa("info", `${repetidasNoLote} linha(s) apareciam em mais de um arquivo e vão entrar uma vez só.`) : null,
      itens.flatMap(({ r }, k) => r.avisos.map((a) => caixa("info", deQuem(k), a))),
      revisar.length ? caixa("alerta", el("strong", {}, `Precisa de atenção (${revisar.length}): `), revisar.slice(0, 12).join("; "),
        revisar.length > 12 ? el("details", {}, el("summary", {}, `Ver todas as ${revisar.length}`),
          el("ul", {}, revisar.map((t) => el("li", {}, t)))) : null) : null,
      temRegistros ? [el("h3", {}, "Resumo"), resumoDaImportacao(movs, provs, aplics)] : null,
      faltas,
      movs.length ? [el("h2", {}, `Compras, vendas e eventos (${movs.length})`), lote, pagMov.caixa] : null,
      provs.length ? [el("h2", {}, `Proventos (${provs.length})`), pagProv.caixa] : null,
      aplics.length ? [el("h2", {}, `Renda fixa (${aplics.length})`), pagRf.caixa] : null,
      el("div", { class: "acoes" }, botao, cancelar)));
  }
}
