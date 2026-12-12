// V2-27: ajuda pura para combinar catálogo de instrumentos/instituições com os dados da carteira.

export function combinarInstrumentos(classes = {}, regs = [], catalogoInstrumentos = []) {
  const mapa = new Map();
  for (const item of catalogoInstrumentos || []) {
    if (!item || !item.ticker) continue;
    const t = String(item.ticker).toUpperCase();
    mapa.set(t, { ticker: t, nome: item.nome || "", classe: item.classe || "acao" });
  }
  for (const [ticker, classe] of Object.entries(classes || {})) {
    const t = String(ticker).toUpperCase();
    const existente = mapa.get(t);
    mapa.set(t, { ticker: t, nome: existente?.nome || "", classe: classe || existente?.classe || "acao" });
  }
  for (const r of regs || []) {
    if (!r || !r.ticker) continue;
    const t = String(r.ticker).toUpperCase();
    if (!mapa.has(t)) mapa.set(t, { ticker: t, nome: "", classe: r.classe || "acao" });
  }
  return [...mapa.values()].sort((a, b) => a.ticker.localeCompare(b.ticker));
}

export function combinarInstituicoes(regs = [], catalogoInstituicoes = []) {
  const mapa = new Map();
  for (const inst of catalogoInstituicoes || []) {
    if (!inst || !inst.nome) continue;
    mapa.set(inst.nome.toLowerCase(), {
      nome: inst.nome,
      conglomerado: inst.conglomerado || inst.nome,
      fgc: Boolean(inst.fgc),
    });
  }
  for (const r of regs || []) {
    const emissor = String(r?.emissor || "").trim();
    if (emissor && !mapa.has(emissor.toLowerCase())) {
      mapa.set(emissor.toLowerCase(), { nome: emissor, conglomerado: emissor, fgc: true });
    }
  }
  return [...mapa.values()].sort((a, b) => a.nome.localeCompare(b.nome, "pt-BR"));
}

export function classeSugeridaParaTicker(ticker, instrumentosCombinados = []) {
  const alvo = String(ticker || "").trim().toUpperCase();
  if (!alvo) return null;
  const achado = instrumentosCombinados.find((x) => x.ticker === alvo);
  return achado ? achado.classe : null;
}
