// Cliente da API. Toda chamada leva o token do login e o do App Check.
// Se a API pedir login recente (ações sensíveis), pede a confirmação num diálogo e repete uma vez.
import { ErroRede, requisitar } from "./rede.js";
import { chamarDemo, emDemoLocal } from "./demo_local.js";
import { reautenticar, tokens } from "./sessao.js";
import { confirmarIdentidade } from "./ui.js";

export class ErroApi extends Error {
  constructor(mensagem, status, dados) {
    super(mensagem);
    this.status = status;
    this.dados = dados;
  }
}

async function chamar(metodo, caminho, { json, arquivo, cabecalhos = {}, baixar = false } = {}, tentativa = 0) {
  if (emDemoLocal()) return chamarDemo(metodo, caminho, { json, arquivo, cabecalhos, baixar });
  // só leem: analisar um arquivo, rebalancear e consultar IA educativa não mudam o que o painel mostra
  if (metodo !== "GET" && !/\/(analisar|rebalancear|ia-educativa\/explicar)$/.test(caminho)) esquecerPainel();
  const t = await tokens();
  const h = { Authorization: `Bearer ${t.id}`, "X-Firebase-AppCheck": t.appCheck, ...cabecalhos };
  let corpo;
  if (json !== undefined) {
    h["Content-Type"] = "application/json";
    corpo = JSON.stringify(json);
  } else if (arquivo) {
    h["Content-Type"] = "application/octet-stream";
    corpo = arquivo;
  }
  let r;
  let corpoLido;
  const prazoMs = arquivo ? 45000 : 20000;
  try {
    ({ r, corpoLido } = await requisitar(async (signal) => {
      const resp = await fetch(caminho, { method: metodo, headers: h, body: corpo, credentials: "omit", cache: "no-store", signal });
      if (baixar && resp.ok) return { r: resp, corpoLido: await resp.blob() };
      const tipo = resp.headers.get("content-type") || "";
      return { r: resp, corpoLido: tipo.includes("json") ? await resp.json() : null };
    }, { prazoMs }));
  } catch (e) {
    if (e instanceof ErroRede) throw new ErroApi(e.message, 0, { tipo: e.tipo });
    throw new ErroApi("Sem conexão com o servidor. Confira a internet e tente de novo.", 0, { tipo: "rede" });
  }
  if (baixar && r.ok) return corpoLido;
  const dados = corpoLido;
  if (r.ok) return dados;
  if (r.status === 401 && dados && dados.codigo === "reautenticar" && tentativa === 0) {
    await confirmarIdentidade(reautenticar);
    return chamar(metodo, caminho, { json, arquivo, cabecalhos, baixar }, 1);
  }
  if (r.status === 401 && dados && dados.codigo === "login") {
    // S20: o servidor encerrou a sessão (expirada ou revogada): volta para a tela de entrada
    window.dispatchEvent(new CustomEvent("guri:sessao-encerrada", { detail: dados.erro }));
  }
  if (r.status === 503 && dados && dados.codigo === "manutencao") {
    // V2-09: modo manutenção ativo; mostra aviso claro sem perder dados
    window.dispatchEvent(new CustomEvent("guri:manutencao", {
      detail: { mensagem: dados.erro, previsao: dados.previsao || "" },
    }));
  }
  throw new ErroApi(mensagemDoErro(r.status, dados), r.status, dados);
}

// UX55: a mensagem diz que tipo de problema foi (permissão, dados, excesso, servidor) e o que fazer.
export function mensagemDoErro(status, dados) {
  const texto = String((dados && dados.erro) || "").replace(/\.$/, "");
  if (dados && dados.detalhes) {
    const campos = [...new Set(dados.detalhes.map((d) => String(d.campo).split(".").pop()))].join(", ");
    return `Dados não aceitos: confira ${campos}.`;
  }
  if (status === 401) return texto || "Sua sessão expirou; entre de novo.";
  if (status === 403) return `Sem permissão: ${texto || "seu papel nesta carteira não permite esta ação"}.`;
  if (status === 404) return texto ? `Não encontrado: ${texto}.` : "Não encontrado: pode ter sido apagado por outra pessoa. Recarregue a página.";
  if (status === 409) return `${texto || "Conflito com outra alteração"}. Recarregue a página e tente de novo.`;
  if (status === 413) return texto || "Arquivo ou pedido grande demais.";
  if (status === 429) return "Muitos pedidos seguidos. Espere um minuto e tente de novo.";
  if (status === 503 && dados && dados.codigo === "manutencao") {
    const base = texto || "Sistema em manutenção programada. Seus dados estão seguros; tente de novo em alguns minutos";
    return dados.previsao ? `${base}. Previsão de retorno: ${dados.previsao}.` : `${base}.`;
  }
  if (status >= 500) return `${texto ? texto[0].toUpperCase() + texto.slice(1) : "O servidor teve um problema"}. Tente de novo em alguns minutos; se continuar, avise o administrador.`;
  return texto ? texto[0].toUpperCase() + texto.slice(1) : `Erro ${status}`;
}

const c = (cid) => `/api/carteiras/${encodeURIComponent(cid)}`;

// Painel, Impostos e Proventos usam a mesma resposta: guardada aqui por alguns minutos, a troca de aba
// fica instantânea e o servidor não relê nem decifra tudo de novo. Qualquer gravação limpa o guardado,
// e cada tela recebe uma cópia (nada que ela mude volta para o guardado). Só vive na memória da aba.
const PAINEL_VALIDADE_MS = 3 * 60 * 1000;
const guardados = new Map();

export function esquecerPainel(cid) {
  if (cid === undefined) guardados.clear();
  else guardados.delete(cid);
}

async function painelGuardado(cid, { forcar = false } = {}) {
  const g = guardados.get(cid);
  if (!forcar && g && Date.now() - g.em < PAINEL_VALIDADE_MS) return structuredClone(await g.promessa);
  const promessa = chamar("GET", `${c(cid)}/painel`);
  guardados.set(cid, { promessa, em: Date.now(), versao: null });
  try {
    const dados = await promessa;
    const atual = guardados.get(cid);
    if (atual && atual.promessa === promessa) atual.versao = dados?.versao_livro ?? null;
    return structuredClone(dados);
  } catch (e) {
    if (guardados.get(cid)?.promessa === promessa) guardados.delete(cid);
    throw e;
  }
}

async function consultarEstado() {
  try {
    const r = await fetch("/api/estado", { method: "GET", credentials: "omit", cache: "no-store" });
    const tipo = r.headers.get("content-type") || "";
    if (!r.ok || !tipo.includes("json")) return { manutencao: false };
    return await r.json();
  } catch {
    return { manutencao: false };
  }
}

export function versaoDoPainel(cid) {
  return guardados.get(cid)?.versao ?? null;
}

export const api = {
  estado: () => consultarEstado(),
  eu: () => chamar("GET", "/api/eu"),
  encerrarSessao: () => chamar("POST", "/api/sessao/sair"),
  criarCarteira: (nome) => chamar("POST", "/api/carteiras", { json: { nome } }),
  renomear: (cid, nome) => chamar("PATCH", c(cid), { json: { nome } }),
  apagarCarteira: (cid, confirmar) => chamar("POST", `${c(cid)}/apagar`, { json: { confirmar } }),
  painel: (cid, opcoes) => painelGuardado(cid, opcoes),
  retornos: (cid) => chamar("GET", `${c(cid)}/retornos`),
  riscoGarantias: (cid) => chamar("GET", `${c(cid)}/risco-garantias`),
  ativo: (cid, ticker) => chamar("GET", `${c(cid)}/ativos/${encodeURIComponent(ticker)}`),
  cotacoes: (tickers) => chamar("GET", `/api/cotacoes?tickers=${encodeURIComponent(tickers.join(","))}`),
  membros: (cid) => chamar("GET", `${c(cid)}/membros`),
  convidar: (cid, email, papel) => chamar("POST", `${c(cid)}/convites`, { json: { email, papel } }),
  cancelarConvite: (cid, email) => chamar("POST", `${c(cid)}/convites/cancelar`, { json: { email } }),
  mudarPapel: (cid, uid, papel) => chamar("PATCH", `${c(cid)}/membros/${encodeURIComponent(uid)}`, { json: { papel } }),
  removerMembro: (cid, uid) => chamar("DELETE", `${c(cid)}/membros/${encodeURIComponent(uid)}`),
  analisar: (cid, arquivo, mapa) => chamar("POST", `${c(cid)}/importacoes/analisar`, {
    arquivo, cabecalhos: mapa ? { "X-Guri-Mapa": JSON.stringify(mapa) } : {},
  }),
  confirmar: (cid, dados) => chamar("POST", `${c(cid)}/importacoes`, { json: dados }),
  importacoes: (cid) => chamar("GET", `${c(cid)}/importacoes`),
  desfazer: (cid, iid) => chamar("DELETE", `${c(cid)}/importacoes/${encodeURIComponent(iid)}`),
  registros: (cid, col) => chamar("GET", `${c(cid)}/registros/${col}`),
  incluir: (cid, col, reg) => chamar("POST", `${c(cid)}/registros/${col}`, { json: reg }),
  editar: (cid, col, rid, reg) => chamar("PATCH", `${c(cid)}/registros/${col}/${encodeURIComponent(rid)}`, { json: reg }),
  excluir: (cid, col, rid) => chamar("DELETE", `${c(cid)}/registros/${col}/${encodeURIComponent(rid)}`),
  salvarSaldos: (cid, saldos) => chamar("PUT", `${c(cid)}/saldos`, { json: saldos }),
  salvarMetas: (cid, metas) => chamar("PUT", `${c(cid)}/metas`, { json: metas }),
  objetivos: (cid) => chamar("GET", `${c(cid)}/objetivos`),
  salvarObjetivos: (cid, plano) => chamar("PUT", `${c(cid)}/objetivos`, { json: plano }),
  rebalancear: (cid, aporte = 0) => chamar("POST", `${c(cid)}/rebalancear`, { json: { aporte } }),
  exploracao: (cid, params = {}) => {
    const qs = new URLSearchParams(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== "")).toString();
    return chamar("GET", `${c(cid)}/exploracao${qs ? `?${qs}` : ""}`);
  },
  salvarExploracao: (cid, dados) => chamar("PUT", `${c(cid)}/exploracao`, { json: dados }),
  patrimonioAmpliado: (cid) => chamar("GET", `${c(cid)}/patrimonio-ampliado`),
  salvarPatrimonioAmpliado: (cid, dados) => chamar("PUT", `${c(cid)}/patrimonio-ampliado`, { json: dados }),
  explicarIAEducativa: (cid, dados) => chamar("POST", `${c(cid)}/ia-educativa/explicar`, { json: dados }),
  marcarDarf: (cid, mes, pagoEm, valor) => chamar("PUT", `${c(cid)}/darfs/${encodeURIComponent(mes)}`, { json: { pago_em: pagoEm, valor } }),
  desmarcarDarf: (cid, mes) => chamar("DELETE", `${c(cid)}/darfs/${encodeURIComponent(mes)}`),
  confirmarProventos: (cid, ate) => chamar("POST", `${c(cid)}/proventos/confirmar`, { json: { ate } }),
  classes: (cid) => chamar("GET", `${c(cid)}/ativos`),
  salvarClasses: (cid, classes) => chamar("PUT", `${c(cid)}/ativos`, { json: { classes } }),
  exportar: (cid, formato) => chamar("GET", `${c(cid)}/exportar?formato=${formato}`, { baixar: true }),
  criarExportacao: (cid, formato) => chamar("POST", `${c(cid)}/exportacoes`, { json: { formato } }),
  exportacoes: (cid) => chamar("GET", `${c(cid)}/exportacoes`),
  baixarExportacao: (cid, jid) => chamar("GET", `${c(cid)}/exportacoes/${encodeURIComponent(jid)}`, { baixar: true }),
  apagarExportacao: (cid, jid) => chamar("DELETE", `${c(cid)}/exportacoes/${encodeURIComponent(jid)}`),
  auditoria: (cid) => chamar("GET", `${c(cid)}/auditoria`),
  catalogo: (q = "") => chamar("GET", q ? `/api/catalogo?q=${encodeURIComponent(q)}` : "/api/catalogo"),
  calculadoras: () => chamar("GET", "/api/calculadoras"),
  calcular: (nome, entrada) => chamar("POST", `/api/calculadoras/${encodeURIComponent(nome)}`, { json: entrada }),
  memoriaDeCalculo: (nome, entrada) => chamar("POST", `/api/calculadoras/${encodeURIComponent(nome)}/memoria`, { json: entrada }),
  sugerirAssessoria: (dados) => chamar("POST", "/api/assessoria/sugerir", { json: dados }),
  avaliarAssessoria: (dados) => chamar("POST", "/api/assessoria/avaliar", { json: dados }),
  acessos: () => chamar("GET", "/api/acessos"),
  liberar: (email) => chamar("POST", "/api/acessos", { json: { email } }),
  revogar: (email) => chamar("POST", "/api/acessos/revogar", { json: { email } }),
};
