// V2-35: Patrimônio Ampliado (bens fora da B3 + passivos) e Assistente Educativo local (opt-in).
import { api } from "../api.js";
import { composicao } from "../graficos.js";
import { ajudaDaTela, avisar, caixa, campo, dinheiro, el, entradaDecimal, fmt, hojeIso, lerNumero, ocupado, seletor, tabela, trocar } from "../ui.js";

const CATEGORIAS_BEM = {
  imovel: "Imóvel",
  previdencia: "Previdência (PGBL/VGBL)",
  exterior: "Exterior",
  outros_bens: "Outros bens",
};

const MOEDAS = {
  BRL: "Real (BRL)",
  USD: "Dólar (USD)",
  EUR: "Euro (EUR)",
  GBP: "Libra (GBP)",
};

const LIQUIDEZ = {
  alta: "Alta",
  media: "Média",
  baixa: "Baixa",
};

const CATEGORIAS_PASSIVO = {
  financiamento_imobiliario: "Financiamento imobiliário",
  financiamento_veiculo: "Financiamento de veículo",
  emprestimo: "Empréstimo",
  cartao_parcelado: "Cartão parcelado",
  outro_passivo: "Outro passivo",
};

const TOPICOS_IA = {
  resumo_patrimonio: "Resumo educativo do patrimônio",
  diversificacao_e_liquidez: "Diversificação e liquidez",
  passivos_e_endividamento: "Passivos e endividamento",
  previdencia_pgbl_vgbl: "Previdência (PGBL vs. VGBL)",
  exposicao_exterior: "Exposição ao exterior e câmbio",
  duvida_conceito: "Dúvida sobre conceito financeiro",
};

const RE_REFERENCIA_INTERNA = /^(?:glossario\.html(?:#[a-z0-9-]+)?|#\/[a-z0-9/_-]+)$/;

function limparBem(b) {
  const out = {
    categoria: b.categoria,
    nome: b.nome,
    valor_original: Number(b.valor_original),
    moeda: b.moeda || "BRL",
    data_avaliacao: b.data_avaliacao,
    liquidez: b.liquidez || "baixa",
    instituicao: b.instituicao || "",
    observacao: b.observacao || "",
  };
  if (b.id) out.id = b.id;
  if (out.moeda !== "BRL") out.cambio_brl = Number(b.cambio_brl);
  if (out.categoria === "previdencia") {
    out.subtipo_previdencia = b.subtipo_previdencia;
    if (b.regime_tributario) out.regime_tributario = b.regime_tributario;
  }
  return out;
}

function limparPassivo(p) {
  const out = {
    categoria: p.categoria,
    nome: p.nome,
    saldo_devedor: Number(p.saldo_devedor),
    instituicao: p.instituicao || "",
    data_referencia: p.data_referencia,
    observacao: p.observacao || "",
  };
  if (p.id) out.id = p.id;
  if (p.taxa_juros_aa !== null && p.taxa_juros_aa !== undefined) out.taxa_juros_aa = Number(p.taxa_juros_aa);
  if (p.parcela_mensal !== null && p.parcela_mensal !== undefined) out.parcela_mensal = Number(p.parcela_mensal);
  if (p.vencimento_final) out.vencimento_final = p.vencimento_final;
  if (p.bem_vinculado_id) out.bem_vinculado_id = p.bem_vinculado_id;
  return out;
}

function kpi(rotulo, valor, nota, detalhe) {
  return el("div", { class: "cartao kpi" },
    el("div", { class: "rotulo" }, rotulo),
    el("div", { class: "valor" }, valor),
    nota ? el("div", { class: "nota" }, nota) : null,
    detalhe ? el("details", { class: "kpi-detalhe" }, el("summary", {}, "Como chegou"), detalhe) : null);
}

function fmtPctDireto(v) {
  if (v === null || v === undefined) return "—";
  return `${Number(v).toFixed(2).replace(".", ",")}%`;
}

export async function telaPatrimonio({ carteira }) {
  const podeEditar = carteira.papel !== "leitor";
  const area = el("div", {});
  let ultimaRespostaIA = null;

  async function carregar() {
    const dados = await api.patrimonioAmpliado(carteira.id);
    const cons = dados.consolidado;
    const bens = dados.bens || [];
    const passivos = dados.passivos || [];
    const avaliadosPorId = new Map((cons.bens_avaliados || []).map((b) => [b.id, b]));
    const optIn = Boolean(dados.ia_educativa_opt_in);
    const iaDisp = dados.ia_educativa ? dados.ia_educativa.disponivel !== false : true;
    const textoLimite = dados.ia_educativa?.limite_regulatorio?.texto
      || "Explicação educativa e resumo descritivo dos dados informados; não é consultoria nem recomendação (Res. CVM 19/2021).";

    const como = cons.como_chegou || {};
    const detalheLiquido = el("div", {},
      el("p", { class: "pequeno" }, como.origem_precos || ""),
      el("ul", { class: "lista-valores" },
        el("li", {}, el("span", {}, "Carteira financeira (B3 + RF)"), dinheiro(cons.carteira_financeira)),
        el("li", {}, el("span", {}, "Bens fora da B3"), dinheiro(cons.total_bens_fora_b3)),
        el("li", {}, el("span", {}, "(-) Passivos"), dinheiro(cons.total_passivos)),
        el("li", {}, el("strong", {}, "Patrimônio líquido"), dinheiro(cons.patrimonio_liquido))));

    const kpis = el("div", { class: "grade grade-4" },
      kpi("Patrimônio líquido", fmt.brl(cons.patrimonio_liquido),
        cons.patrimonio_liquido < 0 ? "Passivos acima dos ativos" : "Bruto menos passivos", detalheLiquido),
      kpi("Patrimônio bruto", fmt.brl(cons.patrimonio_bruto),
        `Carteira ${fmt.brl(cons.carteira_financeira)} + bens ${fmt.brl(cons.total_bens_fora_b3)}`),
      kpi("Passivos", fmt.brl(cons.total_passivos),
        cons.indice_endividamento_pct !== null ? `Endividamento: ${fmtPctDireto(cons.indice_endividamento_pct)}` : "Sem patrimônio bruto positivo"),
      kpi("Exposição exterior", fmtPctDireto(cons.exposicao_cambial_pct),
        cons.alerta_moeda_manual ? "Câmbio informado manualmente" : "Sem moeda estrangeira"));

    const alertasConsolidado = [];
    if (cons.alerta_moeda_manual && cons.aviso_moeda_manual) {
      alertasConsolidado.push(caixa("alerta", cons.aviso_moeda_manual));
    }
    if ((cons.itens_desatualizados || []).length) {
      const listaDes = cons.itens_desatualizados.map((x) => `${x.nome} (${x.dias} dias)`).join(", ");
      alertasConsolidado.push(caixa("alerta", `Itens avaliados há mais de 180 dias: ${listaDes}.`));
    }

    const tabelaComposicao = (cons.composicao_bruta || []).length
      ? el("details", { class: "tabela-grafico" },
        el("summary", {}, "Ver composição em tabela"),
        tabela([
          { titulo: "Bloco", valor: (x) => x.rotulo },
          { titulo: "Valor (R$)", num: true, valor: (x) => fmt.brl(x.valor) },
          { titulo: "Participação", num: true, valor: (x) => fmtPctDireto(x.pct) },
        ], cons.composicao_bruta))
      : null;

    const blocoVinculados = (cons.bens_vinculados || []).length
      ? el("div", {},
        el("h3", {}, "Bens com passivo vinculado"),
        tabela([
          { titulo: "Bem", valor: (x) => x.nome },
          { titulo: "Valor bruto", num: true, valor: (x) => fmt.brl(x.valor_brl) },
          { titulo: "Saldo devedor", num: true, valor: (x) => fmt.brl(x.saldo_devedor_vinculado) },
          { titulo: "Valor líquido", num: true, valor: (x) => fmt.brl(x.valor_liquido_bem) },
        ], cons.bens_vinculados))
      : null;

    // --- Cartão 2: Formulários e tabelas de Bens fora da B3 e Passivos ---
    const formBem = (() => {
      if (!podeEditar) return null;
      const cat = seletor(CATEGORIAS_BEM, "imovel", { "aria-label": "Categoria do bem" });
      const nome = el("input", { type: "text", maxlength: 80, required: true, placeholder: "Ex.: Apartamento Centro" });
      const valor = entradaDecimal("valor_original", { required: true, placeholder: "250.000,00" });
      const moeda = seletor(MOEDAS, "BRL", { "aria-label": "Moeda do bem" });
      const cambio = entradaDecimal("cambio_brl", { placeholder: "5,50" });
      const blocoCambio = campo("Câmbio de referência (R$)", cambio);
      const dataAv = el("input", { type: "date", valor: hojeIso(), required: true });
      const liq = seletor(LIQUIDEZ, "baixa", { "aria-label": "Liquidez do bem" });
      const subPrev = seletor({ pgbl: "PGBL", vgbl: "VGBL" }, "pgbl", { "aria-label": "Subtipo de previdência" });
      const regPrev = seletor({ "": "Não informado", regressivo: "Regressivo", progressivo: "Progressivo" }, "",
        { "aria-label": "Regime tributário" });
      const blocoSubPrev = campo("Tipo de previdência", subPrev);
      const blocoRegPrev = campo("Regime tributário", regPrev);
      const inst = el("input", { type: "text", maxlength: 60, placeholder: "Opcional" });
      const obs = el("input", { type: "text", maxlength: 160, placeholder: "Opcional" });
      const btn = el("button", { type: "submit" }, "Adicionar bem");

      const atualizarCondicionais = () => {
        const ehPrev = cat.value === "previdencia";
        blocoSubPrev.hidden = !ehPrev;
        blocoRegPrev.hidden = !ehPrev;
        const ehExt = moeda.value !== "BRL";
        blocoCambio.hidden = !ehExt;
        cambio.required = ehExt;
      };
      cat.addEventListener("change", atualizarCondicionais);
      moeda.addEventListener("change", atualizarCondicionais);
      atualizarCondicionais();

      const form = el("form", {},
        el("h3", {}, "Novo bem fora da B3"),
        el("div", { class: "campos" },
          campo("Categoria", cat),
          campo("Nome", nome),
          campo("Valor na moeda", valor),
          campo("Moeda", moeda),
          blocoCambio,
          campo("Data da avaliação", dataAv),
          campo("Liquidez", liq),
          blocoSubPrev,
          blocoRegPrev,
          campo("Instituição", inst),
          campo("Observação", obs)),
        el("p", { class: "pequeno suave" }, "Evite colocar CPF, endereço completo ou dados pessoais de terceiros."),
        el("div", { class: "acoes" }, btn));

      form.addEventListener("submit", (ev) => {
        ev.preventDefault();
        const vNum = lerNumero(valor.value);
        if (!vNum || Number.isNaN(vNum) || vNum <= 0) {
          avisar("Informe um valor maior que zero para o bem.", "erro");
          return;
        }
        const cNum = moeda.value === "BRL" ? null : lerNumero(cambio.value);
        if (moeda.value !== "BRL" && (!cNum || Number.isNaN(cNum) || cNum <= 0)) {
          avisar("Informe o câmbio de referência em reais para moeda estrangeira.", "erro");
          return;
        }
        ocupado(btn, async () => {
          const novo = {
            categoria: cat.value,
            nome: nome.value.trim(),
            valor_original: vNum,
            moeda: moeda.value,
            data_avaliacao: dataAv.value,
            liquidez: liq.value,
            instituicao: inst.value.trim(),
            observacao: obs.value.trim(),
          };
          if (moeda.value !== "BRL") novo.cambio_brl = cNum;
          if (cat.value === "previdencia") {
            novo.subtipo_previdencia = subPrev.value;
            if (regPrev.value) novo.regime_tributario = regPrev.value;
          }
          await api.salvarPatrimonioAmpliado(carteira.id, {
            bens: [...bens.map(limparBem), novo],
            passivos: passivos.map(limparPassivo),
            ia_educativa_opt_in: optIn,
          });
          avisar("Bem salvo com sucesso.", "ok");
          await carregar();
        });
      });
      return form;
    })();

    const formPassivo = (() => {
      if (!podeEditar) return null;
      const cat = seletor(CATEGORIAS_PASSIVO, "financiamento_imobiliario", { "aria-label": "Categoria do passivo" });
      const nome = el("input", { type: "text", maxlength: 80, required: true, placeholder: "Ex.: Financiamento imóvel" });
      const saldo = entradaDecimal("saldo_devedor", { required: true, placeholder: "120.000,00" });
      const taxa = entradaDecimal("taxa_juros_aa", { placeholder: "Ex.: 10,5 (% a.a.)" });
      const parcela = entradaDecimal("parcela_mensal", { placeholder: "Opcional" });
      const dataRef = el("input", { type: "date", valor: hojeIso(), required: true });
      const opcoesBem = { "": "Sem vínculo", ...Object.fromEntries(bens.filter((b) => b.id).map((b) => [b.id, b.nome])) };
      const bemVinc = seletor(opcoesBem, "", { "aria-label": "Bem vinculado" });
      const inst = el("input", { type: "text", maxlength: 60, placeholder: "Opcional" });
      const obs = el("input", { type: "text", maxlength: 160, placeholder: "Opcional" });
      const btn = el("button", { type: "submit" }, "Adicionar passivo");

      const form = el("form", {},
        el("h3", {}, "Novo passivo / financiamento"),
        el("div", { class: "campos" },
          campo("Categoria", cat),
          campo("Nome", nome),
          campo("Saldo devedor (R$)", saldo),
          campo("Juros (% a.a., opcional)", taxa),
          campo("Parcela mensal (R$, opcional)", parcela),
          campo("Data de referência", dataRef),
          campo("Bem vinculado (opcional)", bemVinc),
          campo("Instituição", inst),
          campo("Observação", obs)),
        el("div", { class: "acoes" }, btn));

      form.addEventListener("submit", (ev) => {
        ev.preventDefault();
        const sNum = lerNumero(saldo.value);
        if (!sNum || Number.isNaN(sNum) || sNum <= 0) {
          avisar("Informe um saldo devedor maior que zero.", "erro");
          return;
        }
        const tPct = lerNumero(taxa.value);
        const pNum = lerNumero(parcela.value);
        ocupado(btn, async () => {
          const novo = {
            categoria: cat.value,
            nome: nome.value.trim(),
            saldo_devedor: sNum,
            data_referencia: dataRef.value,
            instituicao: inst.value.trim(),
            observacao: obs.value.trim(),
          };
          if (tPct !== null && !Number.isNaN(tPct) && tPct >= 0) novo.taxa_juros_aa = Math.round((tPct / 100) * 1e6) / 1e6;
          if (pNum !== null && !Number.isNaN(pNum) && pNum > 0) novo.parcela_mensal = pNum;
          if (bemVinc.value) novo.bem_vinculado_id = bemVinc.value;
          await api.salvarPatrimonioAmpliado(carteira.id, {
            bens: bens.map(limparBem),
            passivos: [...passivos.map(limparPassivo), novo],
            ia_educativa_opt_in: optIn,
          });
          avisar("Passivo salvo com sucesso.", "ok");
          await carregar();
        });
      });
      return form;
    })();

    // --- Cartão 3: Assistente Educativo (Opcional / Opt-in) ---
    const bannerCVM = el("div", { class: "aviso info limite-regulatorio", role: "note" },
      el("strong", {}, "Limite regulatório (CVM): "), textoLimite);

    const chkOptIn = el("input", { type: "checkbox", name: "ia_educativa_opt_in", disabled: !podeEditar });
    chkOptIn.checked = optIn;
    chkOptIn.addEventListener("change", async () => {
      try {
        await api.salvarPatrimonioAmpliado(carteira.id, {
          bens: bens.map(limparBem),
          passivos: passivos.map(limparPassivo),
          ia_educativa_opt_in: chkOptIn.checked,
        });
        if (!chkOptIn.checked) ultimaRespostaIA = null;
        avisar(chkOptIn.checked ? "Assistente educativo local ativado." : "Assistente educativo desativado.", "ok");
        await carregar();
      } catch (e) {
        chkOptIn.checked = optIn;
        avisar(e.message || String(e), "erro");
      }
    });

    const podeConsultarIA = optIn && iaDisp;
    const selTopico = seletor(TOPICOS_IA, "resumo_patrimonio", { "aria-label": "Tópico educativo", disabled: !podeConsultarIA });
    const inpPergunta = el("input", {
      type: "text",
      maxlength: 240,
      disabled: !podeConsultarIA,
      placeholder: "Ex.: O que é liquidez? (opcional)",
      "aria-label": "Dúvida conceitual opcional",
    });
    const btnExplicar = el("button", { type: "submit", disabled: !podeConsultarIA }, "Explicar");
    const boxResposta = el("div", { "aria-live": "polite" });

    const renderRespostaIA = (resp) => {
      if (!resp) {
        trocar(boxResposta);
        return;
      }
      const bloco = resp.bloqueado_regulatorio
        ? caixa("alerta", el("strong", {}, `${resp.titulo}: `), resp.resumo)
        : el("div", { class: "aviso ok" }, el("strong", {}, resp.titulo), el("p", {}, resp.resumo));
      const listaPontos = (resp.pontos_educativos || []).length
        ? el("ul", {}, resp.pontos_educativos.map((pt) => el("li", {}, pt)))
        : null;
      const refsSeguras = (resp.referencias_internas || []).filter(
        (href) => typeof href === "string" && RE_REFERENCIA_INTERNA.test(href),
      );
      const refs = refsSeguras.length
        ? el("p", { class: "pequeno" }, "Referências internas: ",
          refsSeguras.map((href, idx) => [idx ? " · " : "", el("a", { href }, href)]))
        : null;
      trocar(boxResposta, bloco, listaPontos, refs);
    };
    renderRespostaIA(ultimaRespostaIA);

    const formIA = el("form", {},
      el("div", { class: "campos" },
        campo("Tópico", selTopico),
        campo("Dúvida conceitual (opcional)", inpPergunta)),
      el("div", { class: "acoes" }, btnExplicar));

    formIA.addEventListener("submit", (ev) => {
      ev.preventDefault();
      if (!podeConsultarIA) return;
      ocupado(btnExplicar, async () => {
        const pedido = { topico: selTopico.value };
        const txt = inpPergunta.value.trim();
        if (txt) pedido.pergunta = txt;
        ultimaRespostaIA = await api.explicarIAEducativa(carteira.id, pedido);
        renderRespostaIA(ultimaRespostaIA);
      });
    });

    trocar(area,
      el("section", { class: "cartao" },
        el("h2", {}, "Patrimônio consolidado"),
        kpis,
        alertasConsolidado,
        composicao(cons.composicao_bruta || []),
        tabelaComposicao,
        blocoVinculados),
      el("section", { class: "cartao" },
        el("h2", {}, "Bens fora da B3"),
        tabela([
          { titulo: "Nome", valor: (b) => b.nome },
          { titulo: "Categoria", valor: (b) => CATEGORIAS_BEM[b.categoria] || b.categoria },
          { titulo: "Moeda", valor: (b) => (b.moeda === "BRL" ? "BRL" : `${b.moeda} (× ${b.cambio_brl})`) },
          { titulo: "Valor em R$", num: true, valor: (b) => fmt.brl(avaliadosPorId.get(b.id)?.valor_brl ?? b.valor_original) },
          { titulo: "Liquidez", valor: (b) => LIQUIDEZ[b.liquidez] || b.liquidez },
          { titulo: "Avaliação", valor: (b) => fmt.data(b.data_avaliacao) },
          ...(podeEditar ? [{
            titulo: "", valor: (b) => {
              const rm = el("button", { type: "button", class: "fino secundario" }, "Remover");
              rm.addEventListener("click", () => ocupado(rm, async () => {
                const bensRestantes = bens.filter((x) => x.id !== b.id).map(limparBem);
                const passivosAjustados = passivos.map((p) => {
                  const cp = limparPassivo(p);
                  if (cp.bem_vinculado_id === b.id) delete cp.bem_vinculado_id;
                  return cp;
                });
                await api.salvarPatrimonioAmpliado(carteira.id, {
                  bens: bensRestantes,
                  passivos: passivosAjustados,
                  ia_educativa_opt_in: optIn,
                });
                avisar("Bem removido.", "ok");
                await carregar();
              }));
              return rm;
            },
          }] : []),
        ], bens, { vazio: "Nenhum bem fora da B3 cadastrado ainda." }),
        formBem,
        el("h2", {}, "Passivos e financiamentos"),
        tabela([
          { titulo: "Nome", valor: (p) => p.nome },
          { titulo: "Categoria", valor: (p) => CATEGORIAS_PASSIVO[p.categoria] || p.categoria },
          { titulo: "Saldo devedor", num: true, valor: (p) => fmt.brl(p.saldo_devedor) },
          { titulo: "Juros a.a.", num: true, valor: (p) => (p.taxa_juros_aa != null ? fmtPctDireto(p.taxa_juros_aa * 100) : "—") },
          { titulo: "Referência", valor: (p) => fmt.data(p.data_referencia) },
          ...(podeEditar ? [{
            titulo: "", valor: (p) => {
              const rm = el("button", { type: "button", class: "fino secundario" }, "Remover");
              rm.addEventListener("click", () => ocupado(rm, async () => {
                await api.salvarPatrimonioAmpliado(carteira.id, {
                  bens: bens.map(limparBem),
                  passivos: passivos.filter((x) => x.id !== p.id).map(limparPassivo),
                  ia_educativa_opt_in: optIn,
                });
                avisar("Passivo removido.", "ok");
                await carregar();
              }));
              return rm;
            },
          }] : []),
        ], passivos, { vazio: "Nenhum passivo cadastrado." }),
        formPassivo),
      el("section", { class: "cartao" },
        el("h2", {}, "Assistente educativo (opcional)"),
        bannerCVM,
        el("label", { class: "check" }, chkOptIn, "Autorizo ativar explicações educativas locais (nenhum dado sai do aplicativo)"),
        podeConsultarIA
          ? el("p", { class: "pequeno suave" }, "Modo local (offline) · Zero envio externo")
          : el("p", { class: "pequeno suave" }, !iaDisp
            ? "O assistente educativo está desativado na configuração do servidor."
            : "Desligado por padrão. Ative a autorização acima para consultar explicações educativas locais."),
        formIA,
        boxResposta));
  }

  await carregar();
  return el("div", {},
    el("h1", {}, "Patrimônio ampliado"),
    ajudaDaTela([
      "Consolide imóveis, previdência (PGBL/VGBL), bens no exterior e passivos junto da carteira financeira.",
      "O câmbio de bens no exterior é informado manualmente e todos os dados ficam cifrados na carteira.",
      "O assistente educativo é opcional, roda localmente sem envio externo e não faz recomendações de investimento.",
    ], [["pgbl-vgbl", "PGBL e VGBL"], ["reserva", "Reserva de emergência"]]),
    area);
}
