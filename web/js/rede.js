// V2-29: timeout, detecção de offline e descarte de respostas obsoletas no cliente.

export class ErroRede extends Error {
  constructor(mensagem, tipo, causa) {
    super(mensagem);
    this.tipo = tipo;
    if (causa !== undefined) this.cause = causa;
  }
}

export async function requisitar(fn, { prazoMs = 15000, online } = {}) {
  const estaOnline = online !== undefined
    ? Boolean(online)
    : (typeof navigator === "undefined" || navigator.onLine !== false);
  if (!estaOnline) {
    throw new ErroRede("Você está sem conexão com a internet. Confira a rede e tente de novo.", "offline");
  }
  const controle = new AbortController();
  let temporizador = null;
  const prazo = new Promise((_, rejeitar) => {
    temporizador = setTimeout(() => {
      const erroTimeout = new ErroRede("O servidor demorou para responder. Tente de novo em instantes.", "timeout");
      controle.abort(erroTimeout);
      rejeitar(erroTimeout);
    }, prazoMs);
  });
  try {
    return await Promise.race([Promise.resolve().then(() => fn(controle.signal)), prazo]);
  } catch (erro) {
    if (erro instanceof ErroRede) throw erro;
    if (controle.signal.aborted && controle.signal.reason instanceof ErroRede) throw controle.signal.reason;
    if (erro && erro.name === "AbortError") {
      throw new ErroRede("O servidor demorou para responder. Tente de novo em instantes.", "timeout", erro);
    }
    if (erro instanceof TypeError) {
      throw new ErroRede("Sem conexão com o servidor. Confira a internet e tente de novo.", "rede", erro);
    }
    throw erro;
  } finally {
    if (temporizador !== null) clearTimeout(temporizador);
  }
}

export function controleDeResposta() {
  let atual = 0;
  return {
    iniciar() {
      const minha = ++atual;
      return () => minha === atual;
    },
    invalidar() {
      atual += 1;
    },
  };
}
