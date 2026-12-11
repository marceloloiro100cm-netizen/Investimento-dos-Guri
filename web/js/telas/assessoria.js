// Assessoria: você diz quanto e por quanto tempo, o app sugere a divisão e você ajusta à vontade.
// Toda conta e toda regra ficam na API (mesma lógica da skill); a tela só desenha e manda ajustes.
import { api } from "../api.js";
import { ajudaDaTela, avisar, caixa, confirmar, el, fmt, hojeIso, limpar, ocupado, rolagem, trocar } from "../ui.js";
import { comparacaoComCarteira, perguntasGuiadas, seletorDeModo } from "./assessoria_extras.js";

const ORDEM = ["pos_fixado", "inflacao", "prefixado", "multimercado", "fii", "acoes_brasil", "exterior"];
const COR = { pos_fixado: "#1d4e6f", inflacao: "#1f7a63", prefixado: "#4f8fb8", multimercado: "#7a8ea3",
  fii: "#b8902f", acoes_brasil: "#9b5d73", exterior: "#5e4b8b" };
const PRAZOS = [[0.5, "Até 6 meses"], [1, "1 ano"], [2, "2 anos"], [4, "3 a 5 anos"], [8, "5 a 10 anos"], [15, "Mais de 10 anos"]];
const PERFIS = [["conservador", "Conservador"], ["moderado", "Moderado"], ["agressivo", "Agressivo"]];
const NOME_PERFIL = Object.fromEntries(PERFIS);

const inteiro = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 2 });
const umaCasa = (v) => Math.round(v * 10) / 10;
const pctTxt = (v) => `${inteiro.format(umaCasa(v))}%`;
const lerNumero = (txt) => {
  const n = Number(String(txt).replace(/[^\d,]/g, "").replace(",", "."));
  return Number.isFinite(n) ? n : 0;
};
const textoPrazo = (a) => (a < 1 ? `${Math.round(a * 12)} meses` : a === 1 ? "1 ano" : `${inteiro.format(a)} anos`);

function textoLiquidez(d) {
  if (d >= 365) return "No vencimento";
  if (d >= 180) return "Após 6 meses";
  if (d === 0) return "No mesmo dia";
  return d === 1 ? "1 dia" : `${d} dias`;
}

const minuscula = (t) => t.charAt(0).toLowerCase() + t.slice(1);

function etiquetaGarantia(g, bancos) {
  if (g === "Tesouro") return el("span", { class: "etiqueta verde" }, "Garantia do Tesouro");
  if (g === "FGC") return el("span", { class: "etiqueta verde" }, bancos >= 2 ? `FGC: dividir em ${bancos} bancos` : "FGC até R$ 250 mil");
  return el("span", { class: "etiqueta" }, "Sem garantia");
}

// Grupo de botões que funciona como escolha única.
function chips(opcoes, atual, aoEscolher, rotulo) {
  const botoes = opcoes.map(([v, t]) => el("button", { type: "button", class: "chip", "aria-pressed": String(v === atual) }, t));
  botoes.forEach((b, i) => b.addEventListener("click", () => {
    marcar(opcoes[i][0]);
    aoEscolher(opcoes[i][0]);
  }));
  function marcar(v) {
    botoes.forEach((b, i) => b.setAttribute("aria-pressed", String(opcoes[i][0] === v)));
  }
  const grupo = el("div", { class: "chips", role: "group", "aria-label": rotulo }, botoes);
  grupo.marcar = marcar;
  return grupo;
}

function adiar(fn, ms) {
  let t;
  return (...a) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...a), ms);
  };
}

// Barra de controle (0 a 100%) com campo numérico ao lado.
function controlePct(rotulo, cor, aoMudar) {
  const faixa = el("input", { type: "range", min: 0, max: 100, step: 1, "aria-label": rotulo });
  const numero = el("input", { type: "number", min: 0, max: 100, step: 1, class: "pct", "aria-label": `${rotulo} (número)` });
  faixa.style.setProperty("--cor-faixa", cor);
  faixa.addEventListener("input", () => aoMudar(Number(faixa.value)));
  numero.addEventListener("change", () => aoMudar(Math.max(0, Math.min(100, Number(numero.value) || 0))));
  return {
    faixa, numero,
    mostrar(v) {
      faixa.value = String(Math.round(v));
      faixa.style.setProperty("--p", `${Math.max(0, Math.min(100, v))}%`);
      if (document.activeElement !== numero) numero.value = String(umaCasa(v));
    },
  };
}

// Distribui um total entre as chaves de "partes" proporcionalmente e devolve com uma casa decimal, somando o total.
function proporcional(partes, total) {
  const ks = Object.keys(partes);
  const soma = ks.reduce((a, k) => a + partes[k], 0);
  if (!ks.length) return {};
  const out = {};
  ks.forEach((k) => { out[k] = soma > 0 ? umaCasa((partes[k] / soma) * total) : umaCasa(total / ks.length); });
  const resto = umaCasa(total - ks.reduce((a, k) => a + out[k], 0));
  const maior = ks.reduce((a, k) => (out[k] > out[a] ? k : a), ks[0]);
  out[maior] = umaCasa(out[maior] + resto);
  return out;
}

export async function telaAssessoria({ carteira }) {
  const podeEditar = carteira.papel !== "leitor";
  const st = {
    valor: 100000, prazo: 4, perfil: "moderado", temReserva: true, gasto: null, rendaModo: "nao", renda: null, rendaGasto: "preservar", isencao: false,
    cat: null, sug: null, avSug: null, av: null, prod: {}, classes: {}, pesos: {}, seq: 0, seqAv: 0,
    exemplo: true, // UX18: até a pessoa mexer, o resultado é de um exemplo, não dela
    perfilConfirmado: false, // V2-22: perfil não vem pré-confirmado como escolha pessoal
  };
  const avisoRegulatorio = caixa("info",
    el("strong", {}, "Simulação educativa (não é recomendação CVM). "),
    "Esta tela usa regras gerais e premissas fixas para estudo. Não conhece sua situação completa, não executa ordens e não substitui profissional autorizado pela CVM.");
  avisoRegulatorio.classList.add("limite-regulatorio");
  avisoRegulatorio.setAttribute("role", "note");
  const avisoRegulatorioResultado = caixa("info",
    el("strong", {}, "Limite desta simulação: "),
    "conteúdo educativo com premissas fixas; não constitui consultoria ou recomendação individual de valores mobiliários.");
  avisoRegulatorioResultado.classList.add("limite-regulatorio-resultado");
  avisoRegulatorioResultado.setAttribute("role", "note");
  const avisoExemplo = caixa("alerta", el("strong", {}, "Exemplo. "),
    "Os números abaixo (R$ 100 mil, 4 anos, perfil moderado apenas de exemplo, reserva já separada) não são seus: troque pelos seus dados e confirme seu perfil para simular.");
  const seloExemplo = caixa("alerta", el("strong", {}, "Resultado do exemplo, "), "não dos seus números. Mude qualquer resposta acima e confirme seu perfil para personalizar.");
  const avisoPerfil = el("p", { class: "suave pequeno aviso-perfil" },
    "Escolha seu perfil acima (ou use \"Não sei meu perfil\") para confirmar esta simulação.");
  function atualizarEstadoSalvar() {
    const liberado = !st.exemplo && st.perfilConfirmado;
    const motivo = st.exemplo
      ? "Troque o exemplo pelos seus números antes de salvar"
      : !st.perfilConfirmado
        ? "Confirme seu perfil antes de salvar o plano"
        : null;
    document.querySelectorAll(".so-com-dados").forEach((e) => {
      e.disabled = !liberado;
      if (motivo) e.setAttribute("title", motivo);
      else e.removeAttribute("title");
    });
    avisoPerfil.hidden = st.perfilConfirmado;
  }
  function sairDoExemplo() {
    if (!st.exemplo) return;
    st.exemplo = false;
    avisoExemplo.remove();
    seloExemplo.remove();
    atualizarEstadoSalvar();
  }

  // ---- 1. entrada --------------------------------------------------------------
  const campoValor = el("input", { type: "text", inputmode: "decimal", autocomplete: "off", valor: inteiro.format(st.valor), "aria-label": "Valor em reais" });
  const erroValor = el("p", { class: "erro-campo", hidden: true }, "Digite um valor entre R$ 100 e R$ 1 bilhão.");
  const campoAnos = el("input", { type: "number", min: 0.25, max: 40, step: 0.5, valor: st.prazo, class: "anos", "aria-label": "Prazo em anos" });
  const campoGasto = el("input", { type: "text", inputmode: "decimal", autocomplete: "off", placeholder: "Ex.: 8.000", "aria-label": "Gasto mensal da família" });
  const blocoGasto = el("div", { class: "gasto", hidden: true },
    el("label", {}, "Quanto a família gasta por mês? (opcional)", campoGasto),
    el("p", { class: "suave pequeno" }, "Com isso o app separa 6 meses de gasto como reserva. Sem esse número, separa 20% do valor."));

  const chipsPrazo = chips(PRAZOS, st.prazo, (v) => {
    st.prazo = v;
    campoAnos.value = String(v);
    sugerir();
  }, "Prazo");
  const chipsPerfil = chips(PERFIS, null, (v) => {
    st.perfil = v;
    st.perfilConfirmado = true;
    sairDoExemplo();
    atualizarEstadoSalvar();
    sugerir();
  }, "Perfil");
  const chipsReserva = chips([[true, "Já tenho"], [false, "Ainda não tenho"]], true, (v) => {
    st.temReserva = v;
    blocoGasto.hidden = v;
    sugerir();
  }, "Reserva de emergência");
  const campoRenda = el("input", { type: "text", inputmode: "decimal", autocomplete: "off", placeholder: "Ex.: 3.000", "aria-label": "Mesada desejada por mês" });
  const chipsGasto = chips([["preservar", "Não: reinvisto a inflação"], ["consumir", "Sim: gasto todo o rendimento"]], "preservar", (v) => {
    st.rendaGasto = v;
    if (st.renda) sugerir();
  }, "Gastar todo o rendimento");
  const blocoGastoRenda = el("div", { class: "gasto-renda" }, el("p", { class: "pequeno" }, "Vai gastar todo o rendimento?"), chipsGasto);
  const blocoRenda = el("div", { class: "gasto", hidden: true },
    el("label", {}, "Quanto por mês, em valores de hoje?", campoRenda),
    el("p", { class: "suave pequeno" }, "É o seu salário dos investimentos. O app diz se este valor sustenta a mesada e, se não, quanto falta."),
    blocoGastoRenda);
  const chipsRenda = chips([["nao", "Não"], ["agora", "Sim, já"], ["depois", "Sim, depois do prazo"]], "nao", (v) => {
    st.rendaModo = v;
    blocoRenda.hidden = v === "nao";
    blocoGastoRenda.hidden = v !== "agora";
    if (v === "nao" || st.renda) sugerir();
    else campoRenda.focus();
  }, "Mesada");
  const chipsIsencao = chips([[false, "O que render mais"], [true, "Prefiro isentos"]], false, (v) => {
    st.isencao = v;
    sugerir();
  }, "Isenção de IR");
  const btnNaoSei = el("button", { type: "button", class: "link" }, "Não sei meu perfil");
  btnNaoSei.addEventListener("click", () => questionario((p) => {
    st.perfil = p;
    st.perfilConfirmado = true;
    sairDoExemplo();
    atualizarEstadoSalvar();
    chipsPerfil.marcar(p);
    sugerir();
  }));

  const sugerirAdiado = adiar(() => sugerir(), 600);
  campoValor.addEventListener("input", () => {
    st.valor = lerNumero(campoValor.value);
    const ok = st.valor >= 100 && st.valor <= 1e9;
    erroValor.hidden = ok;
    if (ok) sugerirAdiado();
  });
  campoValor.addEventListener("blur", () => { if (st.valor) campoValor.value = inteiro.format(st.valor); });
  campoAnos.addEventListener("change", () => {
    const v = Math.max(0.25, Math.min(40, Number(campoAnos.value) || 1));
    campoAnos.value = String(v);
    st.prazo = v;
    chipsPrazo.marcar(v);
    sugerir();
  });
  campoGasto.addEventListener("input", () => {
    const g = lerNumero(campoGasto.value);
    st.gasto = g > 0 ? g : null;
    sugerirAdiado();
  });
  campoGasto.addEventListener("blur", () => { if (st.gasto) campoGasto.value = inteiro.format(st.gasto); });
  campoRenda.addEventListener("input", () => {
    const r = lerNumero(campoRenda.value);
    st.renda = r > 0 ? r : null;
    sugerirAdiado();
  });
  campoRenda.addEventListener("blur", () => { if (st.renda) campoRenda.value = inteiro.format(st.renda); });

  const entrada = el("section", { class: "cartao entrada-assessoria" },
    el("div", { class: "pergunta" }, el("h3", {}, "Quanto quer investir?"),
      el("div", { class: "campo-moeda" }, el("span", {}, "R$"), campoValor), erroValor),
    el("div", { class: "pergunta" }, el("h3", {}, "Por quanto tempo pode deixar aplicado?"), chipsPrazo,
      el("label", { class: "anos-linha" }, "ou digite os anos:", campoAnos)),
    el("div", { class: "pergunta" }, el("h3", {}, "Qual o seu perfil?"), chipsPerfil, btnNaoSei, avisoPerfil),
    el("div", { class: "pergunta" }, el("h3", {}, "Já tem reserva de emergência separada?"), chipsReserva, blocoGasto),
    el("div", { class: "pergunta" }, el("h3", {}, "Quer tirar uma mesada todo mês?"), chipsRenda, blocoRenda),
    el("div", { class: "pergunta" }, el("h3", {}, "Prefere investimentos isentos de IR?"), chipsIsencao,
      el("p", { class: "suave pequeno dica" }, "LCI, LCA, debêntures incentivadas, CRI, CRA, fundos imobiliários e dividendos. O app mostra se isso rende mais ou menos.")));
  entrada.append(perguntasGuiadas(entrada));

  // ---- 2. resultado ------------------------------------------------------------
  const kpis = el("div", { class: "grade grade-4" });
  const avisosSugestao = el("div", {});
  const barra = el("div", { class: "barra-composicao", role: "img", "aria-label": "Divisão do valor por classe" });
  const linhas = el("div", { class: "classes" });
  const seloAjuste = el("span", { class: "etiqueta ouro", hidden: true }, "Ajustado por você");
  const btnVoltar = el("button", { type: "button", class: "secundario fino", disabled: true }, "Voltar à sugestão");
  btnVoltar.addEventListener("click", () => {
    voltarSugestao();
    st.av = st.avSug;
    atualizarLocal();
    mostrarAvaliacao();
  });
  const alertas = el("div", {});
  const cartaoRenda = el("section", { class: "cartao" });
  const cartaoHistorico = el("section", { class: "cartao" });
  const compras = el("div", {});
  const explicacao = el("div", {});
  const controles = {};
  // UX22: a carteira de verdade, lida uma vez, para comparar com a divisão da tela
  const painelReal = carteira.papel ? await api.painel(carteira.id).catch(() => null) : null;
  const corpoComparacao = el("div", {});
  const cartaoComparacao = el("section", { class: "cartao so-avancado", hidden: true },
    el("h2", {}, "Sua carteira hoje e a sugestão"), corpoComparacao);
  function mostrarComparacao() {
    const tab = painelReal && st.cat ? comparacaoComCarteira(painelReal, st.classes, st.cat.classes) : null;
    cartaoComparacao.hidden = !tab;
    if (tab) trocar(corpoComparacao, tab);
  }

  const resultados = el("div", { class: "resultados" },
    avisoRegulatorioResultado, seloExemplo, kpis, avisosSugestao,
    el("div", { class: "grade grade-2 corretor so-avancado" }, cartaoRenda, cartaoHistorico),
    el("section", { class: "cartao" },
      el("div", { class: "titulo-linha" }, el("h2", {}, "Como dividir"), el("div", { class: "acoes" }, seloAjuste, btnVoltar)),
      el("p", { class: "suave pequeno" }, "Arraste para ajustar. O que você tira de uma classe vai para Pós-fixado; o que você põe sai primeiro de lá. Toque em Produtos para escolher onde aplicar."),
      barra, el("div", { class: "so-avancado" }, linhas)),
    el("section", { class: "cartao" }, el("h2", {}, "O que observar"), alertas),
    cartaoComparacao,
    el("section", { class: "cartao so-avancado" }, el("h2", {}, "Distribuição simulada dos investimentos"), compras),
    blocoPlanos(),
    el("details", { class: "cartao explicacao so-avancado" }, el("summary", {}, "Como o app chegou nessa sugestão"), explicacao));

  // ---- estado ----------------------------------------------------------------------
  function pedido() {
    return {
      valor: st.valor, prazo_anos: st.prazo, perfil: st.perfil, tem_reserva: st.temReserva, gasto_mensal: st.temReserva ? null : st.gasto,
      renda_mensal: st.rendaModo !== "nao" && st.renda ? st.renda : null, renda_quando: st.rendaModo === "depois" ? "depois" : "agora",
      renda_modo: st.rendaGasto,
      isencao: st.isencao,
    };
  }

  function voltarSugestao() {
    aplicarProdutos(st.sug.produtos);
  }

  function aplicarProdutos(produtos) {
    st.classes = Object.fromEntries(ORDEM.map((c) => [c, 0]));
    st.pesos = Object.fromEntries(ORDEM.map((c) => [c, {}]));
    for (const [pid, pct] of Object.entries(produtos)) {
      const p = st.prod[pid];
      if (!p || pct <= 0) continue;
      st.classes[p.classe] += pct;
    }
    for (const [pid, pct] of Object.entries(produtos)) {
      const p = st.prod[pid];
      if (!p || pct <= 0) continue;
      st.pesos[p.classe][pid] = (pct / st.classes[p.classe]) * 100;
    }
    ORDEM.forEach((c) => { st.classes[c] = umaCasa(st.classes[c]); });
  }

  function produtosDaClasse(c) {
    return st.cat.produtos.filter((p) => p.classe === c);
  }

  // Produtos que o app usaria numa classe que você ligou: os da sugestão, ou o melhor permitido.
  function pesosPadrao(c) {
    const daSug = Object.entries(st.sug.produtos).filter(([pid]) => st.prod[pid].classe === c);
    if (daSug.length) return proporcional(Object.fromEntries(daSug), 100);
    const opcoes = produtosDaClasse(c);
    const livres = opcoes.filter((p) => !p.bloqueio);
    const melhor = (livres.length ? livres : opcoes).reduce((a, p) => (p.retorno_liquido_aa > a.retorno_liquido_aa ? p : a));
    return { [melhor.id]: 100 };
  }

  function ajustar(c, v) {
    const cls = st.classes;
    v = umaCasa(Math.max(0, Math.min(100, v)));
    let delta = v - cls[c];
    cls[c] = v;
    if (c !== "pos_fixado") {
      const tira = Math.min(delta, cls.pos_fixado);
      cls.pos_fixado = umaCasa(cls.pos_fixado - tira);
      delta -= tira;
    }
    if (delta > 1e-9) {
      const outros = Object.fromEntries(ORDEM.filter((x) => x !== c && cls[x] > 0).map((x) => [x, cls[x]]));
      Object.assign(cls, proporcional(outros, umaCasa(Object.values(outros).reduce((a, b) => a + b, 0) - delta)));
    } else if (delta < -1e-9) {
      let base = Object.fromEntries(ORDEM.filter((x) => x !== c && cls[x] > 0).map((x) => [x, cls[x]]));
      if (!Object.keys(base).length) base = Object.fromEntries(ORDEM.filter((x) => x !== c && st.sug.classes[x] > 0).map((x) => [x, st.sug.classes[x]]));
      if (!Object.keys(base).length) base = { prefixado: 1 };
      const atual = Object.keys(base).reduce((a, x) => a + cls[x], 0);
      Object.assign(cls, proporcional(Object.fromEntries(Object.keys(base).map((x) => [x, cls[x] || base[x] / 1000])), atual - delta));
    }
    const soma = ORDEM.reduce((a, x) => a + cls[x], 0);
    if (Math.abs(soma - 100) > 1e-6) {
      const alvo = ORDEM.filter((x) => x !== c).reduce((a, x) => (cls[x] > cls[a] ? x : a), ORDEM.find((x) => x !== c));
      cls[alvo] = umaCasa(Math.max(0, cls[alvo] + 100 - soma));
    }
    ORDEM.forEach((x) => {
      if (cls[x] > 0 && !Object.keys(st.pesos[x]).length) st.pesos[x] = pesosPadrao(x);
    });
  }

  function produtosTotais() {
    const out = {};
    for (const c of ORDEM) {
      if (st.classes[c] <= 0) continue;
      for (const [pid, w] of Object.entries(st.pesos[c])) {
        const v = Math.round(st.classes[c] * w * 100) / 10000;
        if (v > 0) out[pid] = v;
      }
    }
    const ks = Object.keys(out);
    const resto = Math.round((100 - ks.reduce((a, k) => a + out[k], 0)) * 10000) / 10000;
    if (ks.length && resto) {
      const maior = ks.reduce((a, k) => (out[k] > out[a] ? k : a), ks[0]);
      out[maior] = Math.round((out[maior] + resto) * 10000) / 10000;
    }
    return out;
  }

  function ajustado() {
    const a = produtosTotais();
    const b = st.sug.produtos;
    const ids = new Set([...Object.keys(a), ...Object.keys(b)]);
    return [...ids].some((k) => Math.abs((a[k] || 0) - (b[k] || 0)) > 0.05);
  }

  // ---- conversa com a API --------------------------------------------------------
  async function sugerir(manter) {
    if (!(st.valor >= 100 && st.valor <= 1e9)) return;
    const seq = ++st.seq;
    st.seqAv++;
    resultados.classList.add("atualizando");
    try {
      const r = await api.sugerirAssessoria(pedido());
      if (seq !== st.seq) return;
      st.cat = r;
      st.sug = r.sugestao;
      st.avSug = r.avaliacao;
      st.prod = Object.fromEntries(r.produtos.map((p) => [p.id, p]));
      if (manter) aplicarProdutos(manter);
      else voltarSugestao();
      st.av = manter ? null : r.avaliacao;
      montarLinhas();
      atualizarLocal();
      mostrarAvaliacao();
      mostrarExplicacao();
      if (manter) avaliar();
    } catch (e) {
      avisar(e.message || String(e), "erro", 8000);
    } finally {
      if (seq === st.seq) resultados.classList.remove("atualizando");
    }
  }

  async function avaliar() {
    const seq = ++st.seqAv;
    try {
      const r = await api.avaliarAssessoria({ ...pedido(), produtos: produtosTotais() });
      if (seq !== st.seqAv) return;
      st.av = r;
      mostrarAvaliacao();
    } catch (e) {
      avisar(e.message || String(e), "erro", 8000);
    }
  }
  const avaliarAdiado = adiar(avaliar, 350);

  function mudou(c, v) {
    ajustar(c, v);
    atualizarLocal();
    avaliarAdiado();
  }

  // ---- desenho -----------------------------------------------------------------------
  function montarLinhas() {
    limpar(linhas);
    for (const cl of st.cat.classes) {
      const c = cl.id;
      const ctl = controlePct(`Parte em ${cl.nome}`, COR[c], (v) => mudou(c, v));
      const valor = el("span", { class: "valor-classe num" });
      const sugerido = el("span", { class: "sugerido" });
      const prods = el("div", { class: "produtos-escolhidos" });
      const bloqueio = el("p", { class: "erro-campo", hidden: true });
      const btn = el("button", { type: "button", class: "secundario fino" }, "Produtos");
      btn.addEventListener("click", () => dialogoProdutos(c));
      const ponto = el("span", { class: "ponto" });
      ponto.style.setProperty("--cor", COR[c]);
      const linha = el("div", { class: "classe-linha" },
        el("div", { class: "classe-cab" }, ponto, el("strong", {}, cl.nome), sugerido),
        el("p", { class: "suave pequeno classe-ajuda" }, cl.ajuda),
        el("div", { class: "classe-controle" }, ctl.faixa, el("span", { class: "pct-caixa" }, ctl.numero, "%"), valor),
        el("div", { class: "classe-rodape" }, prods, btn), bloqueio);
      controles[c] = { ...ctl, valor, sugerido, prods, bloqueio, linha };
      linhas.append(linha);
    }
  }

  function atualizarLocal() {
    const totais = produtosTotais();
    limpar(barra);
    for (const c of ORDEM) {
      const v = st.classes[c];
      const k = controles[c];
      k.mostrar(v);
      k.valor.textContent = fmt.brl((st.valor * v) / 100);
      k.sugerido.textContent = `sugestão ${pctTxt(st.sug.classes[c])}`;
      k.linha.classList.toggle("zerada", v <= 0);
      limpar(k.prods);
      const escolhidos = Object.keys(st.pesos[c]).filter((pid) => totais[pid] > 0);
      if (v > 0) {
        escolhidos.forEach((pid) => k.prods.append(el("span", { class: "etiqueta" }, `${st.prod[pid].nome} ${pctTxt(st.pesos[c][pid])}`)));
      } else {
        k.prods.append(el("span", { class: "suave pequeno" }, "Nada aplicado aqui."));
      }
      const bloqueados = escolhidos.filter((pid) => st.prod[pid].bloqueio);
      k.bloqueio.hidden = !bloqueados.length;
      k.bloqueio.textContent = bloqueados.map((pid) => `${st.prod[pid].nome}: ${st.prod[pid].bloqueio}.`).join(" ");
      if (v > 0) {
        const seg = el("span", { title: `${st.cat.classes.find((x) => x.id === c).nome}: ${pctTxt(v)}` }, v >= 8 ? pctTxt(v) : "");
        seg.style.setProperty("--w", String(v));
        seg.style.setProperty("--cor", COR[c]);
        barra.append(seg);
      }
    }
    const mexeu = ajustado();
    seloAjuste.hidden = !mexeu;
    btnVoltar.disabled = !mexeu;
    mostrarCompras(totais);
    mostrarComparacao();
  }

  function kpi(rotulo, valor, nota, extra) {
    return el("div", { class: "cartao kpi" }, el("div", { class: "rotulo" }, rotulo), el("div", { class: "valor" }, valor),
      nota ? el("div", { class: "nota" }, nota) : null, extra || null);
  }

  function mostrarAvaliacao() {
    const a = st.av;
    limpar(kpis);
    limpar(alertas);
    if (!a) {
      kpis.append(el("div", { class: "carregando" }, "Calculando…"));
      return;
    }
    const dif = (a.retorno_liquido_aa - a.cdb_100_aa) * 100;
    const osc = a.volatilidade_aa < 0.03 ? "Baixa" : a.volatilidade_aa < 0.08 ? "Média" : "Alta";
    kpis.append(
      kpi(`Em ${textoPrazo(st.prazo)} você teria`, fmt.brl(a.valor_final), `Num período ruim: ${fmt.brl(a.cenario_ruim)}. Já sem IR e custos.`),
      kpi("Rende ao ano, líquido", fmt.pct(a.retorno_liquido_aa), `CDB 100% do CDI: ${fmt.pct(a.cdb_100_aa)}. ${fmt.pct(a.isento)} isento de IR`,
        el("span", { class: `etiqueta ${dif >= 0 ? "verde" : ""}` }, `${dif >= 0 ? "+" : ""}${inteiro.format(Math.round(dif * 100) / 100)} p.p. ao ano`)),
      kpi("Oscilação", osc, `${fmt.pct(a.renda_variavel)} em renda variável; limite do seu perfil: ${fmt.pct(a.limite_rv)}`),
      kpi("Resgate em 1 dia", fmt.pct(a.liquidez_1_dia), `${fmt.pct(a.garantido)} com garantia do Tesouro ou do FGC`));
    for (const al of a.alertas) alertas.append(caixa(al.nivel, al.texto));
    mostrarCompras(produtosTotais());
    mostrarRenda(a.renda);
    mostrarHistorico(a.historico_12m);
  }

  function numeroCorretor(rotulo, valor, nota) {
    return el("div", { class: "numero-corretor" }, el("div", { class: "suave pequeno" }, rotulo), el("div", { class: "valor-corretor" }, valor),
      nota ? el("div", { class: "suave pequeno" }, nota) : null);
  }

  function mostrarRenda(r) {
    limpar(cartaoRenda).append(el("h2", {}, "Seu salário dos investimentos"),
      el("div", { class: "numeros-corretor" },
        numeroCorretor("Cai na conta por mês", fmt.brl(r.caixa_mes), `média dos próximos 12 meses, sem IR; o mais fraco: ${fmt.brl(r.caixa_menor_mes)}`),
        numeroCorretor("Sem perder poder de compra", fmt.brl(r.caixa_preserva), `${fmt.brl(r.correcao_inflacao)} por mês é correção da inflação`),
        numeroCorretor(`Depois de ${textoPrazo(st.prazo)}, por mês`, fmt.brl(r.depois), "em valores de hoje, sem gastar o principal")),
      graficoMeses(r.calendario));
    if (r.desejada) {
      const quando = r.quando === "agora" ? "a partir de já" : "depois do prazo";
      const texto = r.atende ? (r.no_limite ? "cabe, no limite" : "cabe") : "ainda não cabe";
      cartaoRenda.append(el("p", {}, el("span", { class: `etiqueta ${r.atende && !r.no_limite ? "verde" : "ouro"}` },
        `Mesada de ${fmt.brl(r.desejada)} ${quando}: ${texto}`)));
      if (!r.atende && r.patrimonio_necessario) {
        const extra = r.quando === "agora"
          ? `Tirando ${fmt.brl(r.desejada)} por mês, os ${fmt.brl(st.valor)} duram cerca de ${inteiro.format(r.dura_anos)} anos.`
          : `Aportando cerca de ${fmt.brl(r.aporte_mensal)} por mês até lá, você chega.`;
        cartaoRenda.append(el("p", { class: "pequeno" }, `Para essa mesada sem gastar o principal, seriam precisos ${fmt.brl(r.patrimonio_necessario)} investidos. ${extra}`));
      }
    }
    if (r.sem_renda > 0) cartaoRenda.append(el("p", { class: "pequeno" }, `${fmt.pct(r.sem_renda)} da carteira não paga nada até vencer ou ser vendida.`));
    cartaoRenda.append(el("p", { class: "suave pequeno" }, "Cai na conta: juros, cupons, rendimentos de FII, dividendos e o rendimento sacado do pós-fixado, já sem IR (calendário de renda da skill). Sem perder poder de compra: o mesmo, menos a correção da inflação do que não é corrigido pelo IPCA."));
  }

  function graficoMeses(calendario) {
    const NS = "http://www.w3.org/2000/svg";
    const s = (tag, attrs, ...filhos) => {
      const e = document.createElementNS(NS, tag);
      for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
      filhos.forEach((f) => e.append(f instanceof Node ? f : document.createTextNode(String(f))));
      return e;
    };
    const W = 600, H = 150, base = 118, topo = 8;
    const max = Math.max(...calendario.map((m) => m.liquido), 1);
    const media = calendario.reduce((a, m) => a + m.liquido, 0) / calendario.length;
    const passo = W / calendario.length;
    const y = (v) => base - (v / max) * (base - topo);
    const nomes = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"];
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Quanto cai na conta em cada um dos próximos 12 meses" });
    calendario.forEach((m, i) => {
      const barra = s("rect", { x: i * passo + passo * 0.18, y: y(m.liquido), width: passo * 0.64, height: Math.max(base - y(m.liquido), 0), rx: 3,
        fill: m.liquido > 1.5 * media ? "#1d4e6f" : "#b9c4cf" });
      barra.append(s("title", {}, `${nomes[Number(m.mes.slice(5)) - 1]}/${m.mes.slice(2, 4)}: ${fmt.brl(m.liquido)} (IR ${fmt.brl(m.ir)})`));
      svg.append(barra, s("text", { x: i * passo + passo / 2, y: H - 10, "text-anchor": "middle", "font-size": 18, fill: "#5b6b7a" }, nomes[Number(m.mes.slice(5)) - 1]));
    });
    svg.append(s("line", { x1: 0, x2: W, y1: y(media), y2: y(media), stroke: "#7a8ea3", "stroke-dasharray": "6 4" }));
    return el("div", { class: "grafico" }, svg, el("p", { class: "suave pequeno" }, "Cada barra é um mês; a linha tracejada é a média. Os meses abaixo dela saem do colchão de liquidez."));
  }

  function mostrarHistorico(h) {
    const sinal = (x) => (x >= 0 ? "+" : "") + fmt.pct(x);
    limpar(cartaoHistorico).append(el("h2", {}, "Se tivesse investido há 12 meses"),
      el("p", { class: "suave pequeno" }, `${h.periodo}, mês a mês, antes de IR e custos.`),
      el("div", { class: "numeros-corretor" },
        numeroCorretor("Teria virado", fmt.brl(h.curva[h.curva.length - 1]), `${sinal(h.retorno)}; CDI ${sinal(h.retorno_cdi)}`),
        numeroCorretor("Maior queda no caminho", fmt.pct(h.maior_queda), h.maior_queda_rs > 0 ? `${fmt.brl(h.maior_queda_rs)} abaixo do topo` : "não caiu"),
        numeroCorretor("Pior mês", sinal(h.pior_mes.retorno), h.pior_mes.mes),
        numeroCorretor("Meses no vermelho", `${h.meses_negativos} de 12`, `oscilação de ${fmt.pct(h.volatilidade)} ao ano`)),
      graficoLinhas(h), el("p", { class: "suave pequeno" }, `Índices: CDI, IMA-B, IRF-M, IDA, IHFA, IFIX, Ibovespa e S&P 500 em reais. Fonte: ${h.fonte}.`));
  }

  function graficoLinhas(h) {
    const NS = "http://www.w3.org/2000/svg";
    const s = (tag, attrs, ...filhos) => {
      const e = document.createElementNS(NS, tag);
      for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, String(v));
      filhos.forEach((f) => e.append(f instanceof Node ? f : document.createTextNode(String(f))));
      return e;
    };
    const W = 600, H = 200, esq = 6, dir = 6, topo = 10, base = 166;
    const todos = [...h.curva, ...h.curva_cdi];
    let min = Math.min(...todos), max = Math.max(...todos);
    const folga = (max - min) * 0.08 || 1;
    min -= folga; max += folga;
    const x = (i) => esq + (i * (W - esq - dir)) / (h.curva.length - 1);
    const y = (v) => topo + ((max - v) * (base - topo)) / (max - min);
    const pontos = (c) => c.map((v, i) => `${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(" ");
    const svg = s("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Saldo da carteira e do CDI nos últimos 12 meses" },
      s("line", { x1: esq, x2: W - dir, y1: y(h.curva[0]), y2: y(h.curva[0]), stroke: "#dde3e8", "stroke-dasharray": "4 4" }),
      s("polyline", { points: pontos(h.curva_cdi), fill: "none", stroke: "#7a8ea3", "stroke-width": 2, "stroke-dasharray": "6 4" }),
      s("polyline", { points: pontos(h.curva), fill: "none", stroke: "#1d4e6f", "stroke-width": 2.6, "stroke-linejoin": "round" }));
    h.curva.forEach((v, i) => {
      if (i === 0) return;
      const ponto = s("circle", { cx: x(i), cy: y(v), r: 3, fill: "#1d4e6f" });
      ponto.append(s("title", {}, `${h.meses[i - 1]}: ${fmt.brl(v)} (CDI ${fmt.brl(h.curva_cdi[i])})`));
      svg.append(ponto);
      if (i % 3 === 1 || i === h.curva.length - 1) {
        svg.append(s("text", { x: x(i), y: H - 8, "text-anchor": i === h.curva.length - 1 ? "end" : "middle", "font-size": 18, fill: "#5b6b7a" }, h.meses[i - 1]));
      }
    });
    const item = (cor, texto) => {
      const sp = el("span", {}, texto);
      sp.style.setProperty("--cor", cor);
      return sp;
    };
    return el("div", { class: "grafico" }, svg, el("div", { class: "legenda" }, item("#1d4e6f", "Esta carteira"), item("#7a8ea3", "CDI")));
  }

  function mostrarCompras(totais) {
    limpar(compras);
    const retorno = (pid) => st.av?.retornos_produtos?.[pid] ?? st.prod[pid].retorno_liquido_aa;
    const bancos = (pid) => st.av?.fgc?.produtos?.[pid] || 1;
    const ids = Object.keys(totais).sort((x, y) => ORDEM.indexOf(st.prod[x].classe) - ORDEM.indexOf(st.prod[y].classe) || totais[y] - totais[x]);
    const linhasTab = ids.map((pid) => {
      const p = st.prod[pid];
      return el("tr", {},
        el("td", {}, el("strong", {}, p.nome), el("div", { class: "suave pequeno" }, `${st.cat.classes.find((c) => c.id === p.classe).nome} · paga: ${minuscula(p.pagamento)}`)),
        el("td", { class: "num" }, pctTxt(totais[pid])),
        el("td", { class: "num" }, fmt.brl((st.valor * totais[pid]) / 100)),
        el("td", { class: "num" }, fmt.pct(retorno(pid))),
        el("td", {}, textoLiquidez(p.liquidez_dias)),
        el("td", {}, etiquetaGarantia(p.garantia, bancos(pid))));
    });
    const listaCelular = el("ul", { class: "compras-lista so-celular" }, ids.map((pid) => {
      const p = st.prod[pid];
      return el("li", {},
        el("div", { class: "compra-topo" }, el("strong", {}, p.nome), el("span", { class: "num" }, fmt.brl((st.valor * totais[pid]) / 100))),
        el("div", { class: "suave pequeno" }, `${pctTxt(totais[pid])} do total · rende ~${fmt.pct(retorno(pid))} ao ano · paga: ${minuscula(p.pagamento)}`),
        etiquetaGarantia(p.garantia, bancos(pid)));
    }));
    compras.append(listaCelular, el("div", { class: "tabela-rolagem so-desktop" }, el("table", {},
      el("thead", {}, el("tr", {}, ["Produto", "Parte", "Valor", "Rende ao ano*", "Resgate", "Garantia"].map((t, i) =>
        el("th", { scope: "col", class: i >= 1 && i <= 3 ? "num" : undefined }, t)))),
      el("tbody", {}, linhasTab),
      el("tfoot", {}, el("tr", {}, el("th", { scope: "row" }, "Total"), el("td", { class: "num" }, "100%"),
        el("td", { class: "num" }, fmt.brl(st.valor)), el("td", {}), el("td", {}), el("td", {}))))),
    el("p", { class: "suave pequeno" }, "* Estimativa líquida de IR e custos para o seu prazo, com as premissas abaixo. Não é promessa de rentabilidade."));
  }

  function mostrarExplicacao() {
    limpar(avisosSugestao);
    if (st.sug.reserva > 0) {
      avisosSugestao.append(caixa("info", `${fmt.brl(st.sug.reserva)} deste valor formam a sua reserva de emergência, em Tesouro Selic e CDB com resgate diário. Ela fica dentro de Pós-fixado e só deve ser usada para imprevistos.`));
    }
    st.sug.avisos.forEach((t) => avisosSugestao.append(caixa("info", t)));
    const pr = st.cat.premissas;
    limpar(explicacao).append(
      el("ul", { class: "lista-simples" }, st.sug.explicacao.map((t) => el("li", {}, t))),
      el("p", { class: "pequeno" }, `Premissas de ${fmt.data(pr.data)}: CDI médio esperado de ${fmt.pct(pr.cdi_medio)} ao ano no seu prazo, `,
        `inflação média de ${fmt.pct(pr.ipca_medio)}, Tesouro IPCA+ pagando ${fmt.pct(pr.ipca_real)} acima da inflação e prefixado a ${fmt.pct(pr.prefixado)}. `,
        `Fonte: ${pr.fonte}.`),
      el("p", { class: "pequeno suave" }, "Regras usadas: reserva primeiro; dinheiro para até 2 anos fora da renda variável; vencimento casado com o prazo; ",
        "limite de renda variável por perfil (conservador 10%, moderado 40%, agressivo 75%, menor em prazos curtos); crédito privado no máximo 15% e nunca no perfil conservador; ",
        "limite do FGC de R$ 250 mil por banco. A sugestão foi conferida com uma análise independente em 105 cenários de R$ 100 mil."),
      el("p", { class: "pequeno suave" }, "Isto é informação e cálculo para a sua decisão, não recomendação individual de investimento."));
  }

  // ---- caixa de produtos ---------------------------------------------------------------
  function dialogoProdutos(c) {
    const cl = st.cat.classes.find((x) => x.id === c);
    const opcoes = produtosDaClasse(c);
    const sugeridos = new Set(Object.keys(st.sug.produtos).filter((pid) => st.prod[pid].classe === c));
    let pesos = { ...st.pesos[c] };
    if (!Object.keys(pesos).length) pesos = pesosPadrao(c);
    let parte = st.classes[c];
    const itens = {};

    const ctlParte = controlePct(`Parte do total em ${cl.nome}`, COR[c], (v) => {
      parte = umaCasa(v);
      ctlParte.mostrar(parte);
      resumoParte.textContent = `${pctTxt(parte)} do total, ${fmt.brl((st.valor * parte) / 100)}`;
    });
    const resumoParte = el("span", { class: "suave pequeno" });
    const total = el("p", { class: "pequeno total-dialogo" });

    function redistribuir(pid, v) {
      const outros = Object.fromEntries(Object.keys(pesos).filter((k) => k !== pid).map((k) => [k, pesos[k]]));
      if (!Object.keys(outros).length) {
        pesos = { [pid]: 100 };
      } else {
        pesos = { ...proporcional(Object.fromEntries(Object.keys(outros).map((k) => [k, outros[k] || 1])), 100 - v), [pid]: v };
      }
      mostrarItens();
    }

    function mostrarItens() {
      for (const p of opcoes) {
        const it = itens[p.id];
        const marcado = p.id in pesos;
        it.check.checked = marcado;
        it.peso.hidden = !marcado;
        it.cartao.classList.toggle("marcado", marcado);
        if (marcado) it.ctl.mostrar(pesos[p.id]);
      }
      const n = Object.keys(pesos).length;
      total.textContent = n ? `${n} produto${n > 1 ? "s" : ""} escolhido${n > 1 ? "s" : ""}, somando 100% desta classe.` : "Marque pelo menos um produto.";
      pronto.disabled = !n && parte > 0;
    }

    const lista = el("div", { class: "lista-produtos" }, opcoes.map((p) => {
      const check = el("input", { type: "checkbox", "aria-label": `Usar ${p.nome}` });
      const ctl = controlePct(`Parte de ${p.nome} nesta classe`, COR[c], (v) => redistribuir(p.id, umaCasa(v)));
      const peso = el("div", { class: "produto-peso" }, el("span", { class: "suave pequeno" }, "Quanto desta classe:"), ctl.faixa, el("span", { class: "pct-caixa" }, ctl.numero, "%"));
      check.addEventListener("change", () => {
        if (check.checked) {
          const n = Object.keys(pesos).length + 1;
          pesos = { ...proporcional(pesos, 100 - 100 / n), [p.id]: umaCasa(100 / n) };
        } else {
          delete pesos[p.id];
          pesos = Object.keys(pesos).length ? proporcional(pesos, 100) : {};
        }
        mostrarItens();
      });
      const cartao = el("div", { class: `produto${p.bloqueio ? " bloqueado" : ""}` },
        el("label", { class: "produto-topo" }, check, el("strong", {}, p.nome),
          sugeridos.has(p.id) ? el("span", { class: "etiqueta ouro" }, "Sugerido") : null),
        el("div", { class: "etiquetas" },
          el("span", { class: "etiqueta verde" }, `Rende ~${fmt.pct(p.retorno_liquido_aa)} ao ano líquido`),
          etiquetaGarantia(p.garantia),
          el("span", { class: `etiqueta${p.ir === "Isento" ? " ouro" : ""}` }, p.ir === "Isento" ? "Isento de IR" : `IR: ${p.ir}`),
          el("span", { class: "etiqueta" }, `Resgate: ${textoLiquidez(p.liquidez_dias)}`),
          el("span", { class: "etiqueta" }, `Risco ${p.risco} de 5`),
          el("span", { class: "etiqueta" }, `Paga: ${p.pagamento}`),
          el("span", { class: "etiqueta" }, `Mínimo prático ${fmt.brl(p.minimo).replace(",00", "")}`)),
        el("p", { class: "suave pequeno" }, p.descricao),
        p.bloqueio ? el("p", { class: "erro-campo" }, `Não indicado para você agora: ${p.bloqueio}.`) : null,
        peso);
      itens[p.id] = { check, ctl, peso, cartao };
      return cartao;
    }));

    const igual = el("button", { type: "button", class: "secundario fino" }, "Dividir igual");
    igual.addEventListener("click", () => {
      pesos = proporcional(Object.fromEntries(Object.keys(pesos).map((k) => [k, 1])), 100);
      mostrarItens();
    });
    const usarSug = el("button", { type: "button", class: "secundario fino" }, "Usar sugestão");
    usarSug.addEventListener("click", () => {
      pesos = pesosPadrao(c);
      parte = st.sug.classes[c] || parte;
      ctlParte.mostrar(parte);
      resumoParte.textContent = `${pctTxt(parte)} do total, ${fmt.brl((st.valor * parte) / 100)}`;
      mostrarItens();
    });
    const cancelar = el("button", { type: "button", class: "secundario" }, "Cancelar");
    const pronto = el("button", { type: "button" }, "Pronto");
    const dlg = el("dialog", { class: "dialogo", "aria-label": `Produtos de ${cl.nome}` },
      el("div", { class: "dialogo-cab" }, el("h2", {}, `Produtos de ${cl.nome}`), el("p", { class: "suave pequeno" }, cl.ajuda)),
      el("div", { class: "dialogo-corpo" },
        el("div", { class: "parte-classe" }, el("strong", {}, "Quanto do total vai para esta classe"),
          el("div", { class: "classe-controle" }, ctlParte.faixa, el("span", { class: "pct-caixa" }, ctlParte.numero, "%")), resumoParte),
        el("p", { class: "pequeno" }, "Marque os produtos que quer usar. Ao mexer em um, os outros se ajustam para somar 100%."),
        lista, total),
      el("div", { class: "dialogo-pe" }, igual, usarSug, el("div", { class: "espaco" }), cancelar, pronto));
    cancelar.addEventListener("click", () => dlg.close());
    pronto.addEventListener("click", () => {
      st.pesos[c] = Object.keys(pesos).length ? proporcional(pesos, 100) : {};
      ajustar(c, Object.keys(pesos).length ? parte : 0);
      dlg.close();
      atualizarLocal();
      avaliar();
    });
    dlg.addEventListener("close", () => dlg.remove());
    ctlParte.mostrar(parte);
    resumoParte.textContent = `${pctTxt(parte)} do total, ${fmt.brl((st.valor * parte) / 100)}`;
    mostrarItens();
    document.body.append(dlg);
    dlg.showModal();
  }

  // ---- questionário de perfil -----------------------------------------------------------
  function questionario(aoConcluir) {
    const perguntas = [
      ["Se seus investimentos caíssem 15% em um mês, você...", ["Venderia tudo para não perder mais", "Esperaria recuperar", "Aproveitaria para comprar mais"]],
      ["Sua experiência com investimentos:", ["Só poupança ou CDB", "Já usei Tesouro, fundos ou algumas ações", "Invisto em ações, FIIs ou exterior há anos"]],
      ["O que mais importa para este dinheiro?", ["Não perder nada", "Crescer, aceitando alguma oscilação", "Crescer o máximo no longo prazo"]],
      ["Este valor é que parte do seu patrimônio?", ["Quase tudo", "Uma parte importante", "Uma parte pequena"]],
      ["Sua renda mensal é:", ["Instável", "Estável", "Estável e sobra todo mês"]],
      ["Quanto tempo consegue ficar sem mexer nele?", ["Posso precisar a qualquer hora", "Alguns anos", "Muitos anos"]],
    ];
    const respostas = perguntas.map(() => null);
    const resultado = el("p", { class: "aviso info", hidden: true });
    const usar = el("button", { type: "button", disabled: true }, "Usar este perfil");
    const cancelar = el("button", { type: "button", class: "secundario" }, "Cancelar");
    let perfil = null;
    function calcular() {
      if (respostas.some((r) => r === null)) return;
      const pontos = respostas.reduce((a, r) => a + r * 2, 0);
      perfil = pontos <= 8 ? "conservador" : pontos <= 16 ? "moderado" : "agressivo";
      if (respostas[0] === 0) perfil = "conservador"; // quem venderia na queda não deve ter muita bolsa
      resultado.hidden = false;
      resultado.textContent = `Seu perfil parece ${NOME_PERFIL[perfil].toLowerCase()}.`;
      usar.disabled = false;
    }
    const blocos = perguntas.map(([q, ops], i) => el("fieldset", { class: "questao" }, el("legend", {}, q),
      ops.map((o, j) => {
        const r = el("input", { type: "radio", name: `q${i}`, value: j });
        r.addEventListener("change", () => {
          respostas[i] = j;
          calcular();
        });
        return el("label", { class: "check" }, r, o);
      })));
    const dlg = el("dialog", { class: "dialogo", "aria-label": "Descobrir meu perfil" },
      el("div", { class: "dialogo-cab" }, el("h2", {}, "Descobrir meu perfil"), el("p", { class: "suave pequeno" }, "Seis perguntas rápidas. Responda pensando neste dinheiro.")),
      el("div", { class: "dialogo-corpo" }, blocos, resultado),
      el("div", { class: "dialogo-pe" }, el("div", { class: "espaco" }), cancelar, usar));
    cancelar.addEventListener("click", () => dlg.close());
    usar.addEventListener("click", () => {
      dlg.close();
      aoConcluir(perfil);
    });
    dlg.addEventListener("close", () => dlg.remove());
    document.body.append(dlg);
    dlg.showModal();
  }

  // ---- planos salvos ------------------------------------------------------------------------
  function blocoPlanos() {
    const nome = el("input", { type: "text", maxlength: 60, placeholder: "Ex.: Faculdade da Ana", "aria-label": "Nome do plano" });
    const salvar = el("button", { type: "button", class: "so-com-dados", disabled: st.exemplo || !st.perfilConfirmado,
      title: st.exemplo
        ? "Troque o exemplo pelos seus números antes de salvar"
        : !st.perfilConfirmado
          ? "Confirme seu perfil antes de salvar o plano"
          : undefined }, "Salvar plano");
    const lista = el("div", {});
    salvar.addEventListener("click", () => ocupado(salvar, async () => {
      const n = nome.value.trim() || `Plano de ${fmt.data(hojeIso())}`;
      await api.incluir(carteira.id, "planos", { nome: n, data: hojeIso(), ...pedido(), produtos: produtosTotais() });
      nome.value = "";
      avisar("Plano salvo.", "ok");
      await listar();
    }));
    async function listar() {
      const planos = (await api.registros(carteira.id, "planos")).sort((a, b) => String(b.data).localeCompare(String(a.data)));
      limpar(lista);
      if (!planos.length) {
        lista.append(el("p", { class: "vazio" }, "Nenhum plano salvo ainda."));
        return;
      }
      lista.append(el("ul", { class: "planos" }, planos.map((p) => {
        const abrir = el("button", { type: "button", class: "secundario fino" }, "Abrir");
        abrir.addEventListener("click", () => abrirPlano(p));
        const apagar = podeEditar ? el("button", { type: "button", class: "secundario fino" }, "Excluir") : null;
        apagar?.addEventListener("click", () => ocupado(apagar, async () => {
          if (!(await confirmar(`Excluir o plano "${p.nome}"?`, { botao: "Excluir", perigo: true }))) return;
          await api.excluir(carteira.id, "planos", p.id);
          await listar();
        }));
        return el("li", {}, el("div", {}, el("strong", {}, p.nome),
          el("div", { class: "suave pequeno" }, `${fmt.brl(p.valor)} · ${textoPrazo(p.prazo_anos)} · ${NOME_PERFIL[p.perfil]} · ${fmt.data(p.data)}`)),
        el("div", { class: "acoes" }, abrir, apagar));
      })));
    }
    listar().catch((e) => lista.append(caixa("erro", e.message)));
    return el("section", { class: "cartao" }, el("h2", {}, "Planos"),
      el("p", { class: "suave pequeno" }, "Guarde a divisão para comparar depois ou mostrar para a família. Fica cifrada na carteira."),
      podeEditar ? el("div", { class: "linha-salvar" }, nome, salvar) : null, lista);
  }

  function abrirPlano(p) {
    st.perfilConfirmado = true;
    sairDoExemplo();
    atualizarEstadoSalvar();
    st.valor = p.valor;
    st.prazo = p.prazo_anos;
    st.perfil = p.perfil;
    st.temReserva = p.tem_reserva;
    st.gasto = p.gasto_mensal || null;
    campoValor.value = inteiro.format(p.valor);
    campoAnos.value = String(p.prazo_anos);
    campoGasto.value = st.gasto ? inteiro.format(st.gasto) : "";
    chipsPrazo.marcar(p.prazo_anos);
    chipsPerfil.marcar(p.perfil);
    chipsReserva.marcar(p.tem_reserva);
    blocoGasto.hidden = p.tem_reserva;
    st.renda = p.renda_mensal || null;
    st.rendaModo = st.renda ? (p.renda_quando || "agora") : "nao";
    st.isencao = Boolean(p.isencao);
    campoRenda.value = st.renda ? inteiro.format(st.renda) : "";
    chipsRenda.marcar(st.rendaModo);
    st.rendaGasto = p.renda_modo || "preservar";
    chipsGasto.marcar(st.rendaGasto);
    blocoGastoRenda.hidden = st.rendaModo !== "agora";
    blocoRenda.hidden = st.rendaModo === "nao";
    chipsIsencao.marcar(st.isencao);
    sugerir(p.produtos);
    window.scrollTo({ top: 0, behavior: rolagem() });
  }

  // qualquer resposta dada pela pessoa tira o rótulo de exemplo
  entrada.addEventListener("input", sairDoExemplo);
  entrada.addEventListener("click", (ev) => { if (ev.target.closest(".chip")) sairDoExemplo(); });
  await sugerir();
  const raiz = el("div", { class: "assessoria" });
  raiz.append(
    el("div", { class: "titulo-linha" }, el("h1", {}, "Assessoria"), seletorDeModo(raiz)),
    el("p", { class: "suave" }, "Diga quanto quer investir e por quanto tempo. O app sugere como dividir e você ajusta à vontade, vendo na hora o efeito."),
    ajudaDaTela([
      "Responda as seis perguntas; o resultado embaixo muda a cada resposta.",
      "\"Simples\" mostra só a divisão e os alertas; \"Detalhado\" mostra o ajuste fino, os produtos e o histórico.",
      "Arraste as barras de \"Como dividir\" para mudar a divisão; \"Voltar à sugestão\" desfaz.",
      "É uma simulação educativa, não recomendação individual de investimento.",
    ], [["perfil", "Perfil"], ["reserva", "Reserva de emergência"], ["ipca", "IPCA+"], ["cdi", "CDI"]]),
    avisoRegulatorio, avisoExemplo, entrada, resultados);
  return raiz;
}
