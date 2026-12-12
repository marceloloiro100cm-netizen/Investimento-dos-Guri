"""API do Investimento dos Guri (Cloud Run).

O Firebase Hosting encaminha /api/** para cá, na mesma origem do site. Toda rota,
menos /api/saude, exige login Google válido, App Check e acesso liberado.
"""
from __future__ import annotations

import hashlib
import json
import logging
import re
import time

from pydantic import ValidationError
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route

import assessoria
import calculadoras
import catalogo as catalogo_ref
from calculos import fiscal_vigencia
from config import Config, carregar
from cripto import Cofre, ErroCripto, KmsGoogle, KmsLocal
from fontes_mercado import AVISO_INFORMATIVO, painel_fontes_mercado
from fuso import hoje
from esquemas import (MES, MODELOS_REGISTRO, TICKER, ApagarCarteira, AvaliarAssessoria, CancelarConvite, Classes,
                      ConfigExploracao, ConfigPatrimonioAmpliado, ConfirmarImportacao, ConfirmarProventos, Convite,
                      Metas, PagamentoDarf, PedidoExportacao, PedidoIAEducativa, PlanoObjetivos, Rebalancear,
                      SaldosIniciais, Mapa, MapaInstrumentos, MudarPapel, NovaCarteira, NovoAcesso, PedidoAssessoria,
                      RenomearCarteira)
from importadores import ArquivoRecusado, interpretar, ler_arquivo
from esquemas import AnoFiscal, VendaSimulada
from repositorio import RepositorioFirestore, RepositorioMemoria
from seguranca import (ControladorBackpressure, LimiteExcedido, Limitador, LimitadorDistribuido,
                       MfaObrigatorio, NaoAutenticado, Proibido, Sobrecarga, TetoCustoExcedido,
                       autenticar, ip_do_cliente)
from servicos import ExportacaoExpirada, IADesativada, IAOptInRequerido, NaoEncontrado, Servicos, id_valido

log = logging.getLogger("guri")
MAX_JSON = 12 * 1024 * 1024
CABECALHOS = {
    "Cache-Control": "no-store",
    "X-Content-Type-Options": "nosniff",
    "Content-Security-Policy": "default-src 'none'; frame-ancestors 'none'",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}


class Reautenticar(Exception):
    pass


class Corpo(Exception):
    pass


def resposta(dados, status=200, cabecalhos=None):
    h = {**CABECALHOS, **(cabecalhos or {})}
    return JSONResponse(dados, status_code=status, headers=h)


def erro(msg, status, codigo=None, cabecalhos=None):
    return resposta({"erro": msg, **({"codigo": codigo} if codigo else {})}, status, cabecalhos=cabecalhos)


async def ler_corpo(request: Request, limite: int) -> bytes:
    declarado = request.headers.get("content-length")
    if declarado and declarado.isdigit() and int(declarado) > limite:
        raise Corpo(f"envio maior que {limite // (1024 * 1024)} MB")
    partes, total = [], 0
    async for pedaco in request.stream():
        total += len(pedaco)
        if total > limite:
            raise Corpo(f"envio maior que {limite // (1024 * 1024)} MB")
        partes.append(pedaco)
    return b"".join(partes)


async def ler_json(request: Request) -> dict:
    if "application/json" not in request.headers.get("content-type", ""):
        raise Corpo("envie JSON")
    bruto = await ler_corpo(request, MAX_JSON)
    try:
        dados = json.loads(bruto or b"{}")
    except ValueError as e:
        raise Corpo("JSON inválido") from e
    if not isinstance(dados, dict):
        raise Corpo("JSON inválido")
    return dados


MAX_COTACOES = 60
SEP_TICKERS = re.compile(r"\s*,\s*")


def criar_app(cfg: Config, repo=None, cofre: Cofre | None = None, verificador=None, ler_isolado: bool = True,
              cotacoes=None, fontes_mercado=None) -> Starlette:
    if repo is None:
        repo = RepositorioFirestore(cfg.projeto) if cfg.producao else RepositorioMemoria()
    if cofre is None:
        cofre = Cofre(KmsGoogle(cfg.chave_kms) if cfg.producao else KmsLocal())
    if verificador is None:
        from seguranca.autenticacao import VerificadorFirebase
        verificador = VerificadorFirebase(cfg.projeto)
    sv = Servicos(repo, cofre, cfg.admins, ia_provedor=cfg.ia_provedor)
    if cotacoes is None and cfg.brapi_token:
        from cotacoes import FonteBrapi
        cotacoes = FonteBrapi(cfg.brapi_token)
    lim_ip_local = Limitador(cfg.limite_req_min * 2)
    if cfg.rate_limit_distribuido:
        lim_usuario = LimitadorDistribuido(repo, cfg.limite_req_min)
        lim_ip_distribuido = LimitadorDistribuido(repo, cfg.limite_req_min * 2)
    else:
        lim_usuario = Limitador(cfg.limite_req_min)
        lim_ip_distribuido = None
    bp = ControladorBackpressure(cfg.max_em_voo, cfg.max_pesadas_em_voo)

    def ip_de(request: Request) -> str:
        # S16: o começo do X-Forwarded-For pode ser inventado; ver seguranca/origem.py
        return ip_do_cliente(request.headers.get("x-forwarded-for", ""), request.client.host if request.client else None)

    def rota(caminho, metodos, publica=False, reautenticar=False, custo=1, admin=False,
             permitir_em_manutencao=False):
        def decorador(fn):
            async def handler(request: Request):
                inicio = time.monotonic()
                pesada = custo > 1
                adquiriu_bp = False
                try:
                    if not publica:
                        bp.adquirir(pesada=pesada)
                        adquiriu_bp = True
                    if request.method not in ("GET", "HEAD"):
                        origem = request.headers.get("origin")
                        if origem and origem.lower() not in cfg.origens:
                            raise Proibido("origem não permitida")
                    chave_ip = "ip_" + hashlib.sha256(ip_de(request).encode()).hexdigest()[:16]
                    lim_ip_local.consumir(chave_ip, custo)
                    if cfg.manutencao and not permitir_em_manutencao:
                        corpo_man = {"erro": cfg.manutencao_mensagem, "codigo": "manutencao"}
                        if cfg.manutencao_ate:
                            corpo_man["previsao"] = cfg.manutencao_ate
                        return JSONResponse(corpo_man, status_code=503,
                                            headers={**CABECALHOS, "Retry-After": "300"})
                    # Sondas públicas e modo manutenção não dependem do Firestore.
                    if lim_ip_distribuido is not None and not publica:
                        await run_in_threadpool(lim_ip_distribuido.consumir, chave_ip, custo)
                    ident = None
                    if not publica:
                        ident = await run_in_threadpool(autenticar, request.headers, verificador, cfg.app_check_obrigatorio,
                                                    cfg.app_id)
                        await run_in_threadpool(lim_usuario.consumir, f"usr_{ident.uid}", custo)
                        if not ident.login_recente(cfg.sessao_max_s):
                            # S20: o navegador renova o token sozinho; o servidor põe um teto na sessão
                            raise NaoAutenticado("sua sessão expirou; entre de novo")
                        if not await run_in_threadpool(sv.liberado, ident):
                            raise Proibido("acesso não liberado; peça um convite ao administrador")
                        if await run_in_threadpool(sv.sessao_encerrada, ident):
                            # S20: quem clicou em Sair cortou este token no servidor
                            raise NaoAutenticado("sua sessão foi encerrada; entre de novo")
                        if admin and not sv.eh_admin(ident):
                            raise Proibido("só administradores")
                        if admin and cfg.mfa_admin_obrigatorio and not ident.mfa_valido(cfg.fatores_mfa_admin):
                            await run_in_threadpool(sv.auditar, ident, "admin_mfa_recusado", None,
                                                    rota=caminho, fator=ident.segundo_fator or "nenhum")
                            raise MfaObrigatorio("esta ação administrativa exige verificação em duas etapas (MFA)")
                        if reautenticar and not ident.login_recente(cfg.reautenticacao_s):
                            raise Reautenticar()
                        if custo > 1:
                            dia = hoje().isoformat()
                            expira = time.time() + 2 * 86_400
                            # V2-07: teto global diário de custo (todas as pessoas) antes de consumir cota individual
                            if not await run_in_threadpool(repo.consumir_teto_custo, f"global_{dia}", custo,
                                                           cfg.teto_custo_diario, expira):
                                await run_in_threadpool(sv.auditar, ident, "teto_custo_atingido", None,
                                                        escopo="global", rota=caminho)
                                raise TetoCustoExcedido("teto diário de operações pesadas do aplicativo atingido; tente amanhã")
                            # S17: cota diária por pessoa nas rotas caras, guardada no banco (vale para todas as instâncias).
                            # Vem depois das conferências de admin e de reautenticação, que não devem gastar cota.
                            if not await run_in_threadpool(repo.consumir_cota, f"{ident.uid}_{dia}", custo,
                                                           cfg.cota_diaria, expira):
                                raise LimiteExcedido("limite diário de importações e consultas atingido; tente amanhã")
                    return await fn(request, ident)
                except Sobrecarga as e:
                    return erro(str(e), 503, "sobrecarga", cabecalhos={"Retry-After": "5"})
                except NaoAutenticado as e:
                    return erro(str(e), 401, "login")
                except Reautenticar:
                    return erro("por segurança, entre de novo para confirmar esta ação", 401, "reautenticar")
                except MfaObrigatorio as e:
                    return erro(str(e), 403, "mfa_admin")
                except IAOptInRequerido as e:
                    return erro(str(e), 403, "ia_opt_in_requerido")
                except IADesativada as e:
                    return erro(str(e), 503, "ia_desativada")
                except Proibido as e:
                    return erro(str(e), 403)
                except NaoEncontrado as e:
                    return erro(str(e), 404)
                except TetoCustoExcedido as e:
                    return erro(str(e), 429, "teto_custo", cabecalhos={"Retry-After": "3600"})
                except ExportacaoExpirada as e:
                    return erro(str(e), 410, "expirada")
                except LimiteExcedido as e:
                    return erro(str(e), 429, cabecalhos={"Retry-After": "60"})
                except (Corpo, ArquivoRecusado) as e:
                    return erro(str(e), 400)
                except ValidationError as e:
                    detalhes = [{"campo": ".".join(str(x) for x in d["loc"]), "msg": d["msg"]} for d in e.errors()[:20]]
                    return resposta({"erro": "dados inválidos", "detalhes": detalhes}, 422)
                except ValueError as e:
                    return erro(str(e)[:200], 422)
                except ErroCripto:
                    log.error("falha de cifragem em %s", caminho)
                    return erro("não foi possível abrir os dados da carteira", 500)
                except Exception:
                    log.exception("erro inesperado em %s", caminho)
                    return erro("erro interno", 500)
                finally:
                    if adquiriu_bp:
                        bp.liberar(pesada=pesada)
                    log.info("%s %s %.0fms", request.method, caminho, (time.monotonic() - inicio) * 1000)
            return Route(caminho, handler, methods=metodos)
        return decorador

    rotas = []

    def registrar(*a, **k):
        def d(fn):
            rotas.append(rota(*a, **k)(fn))
            return fn
        return d

    # --- público ---------------------------------------------------------------
    @registrar("/api/saude", ["GET"], publica=True, permitir_em_manutencao=True)
    async def saude(request, ident):
        """Liveness: confirma apenas que o processo HTTP responde, sem chamar banco nem KMS."""
        return resposta({"ok": True})

    @registrar("/api/estado", ["GET"], publica=True, permitir_em_manutencao=True)
    async def estado_servico(request, ident):
        """V2-09: informa ao navegador se o modo manutenção está ativo, sem expor dados internos."""
        if not cfg.manutencao:
            return resposta({"manutencao": False})
        dados = {"manutencao": True, "mensagem": cfg.manutencao_mensagem}
        if cfg.manutencao_ate:
            dados["previsao"] = cfg.manutencao_ate
        return resposta(dados)

    @registrar("/api/saude/pronto", ["GET"], admin=True)
    async def saude_pronto(request, ident):
        """Readiness privada (V2-08): testa banco e KMS sem vazar detalhes internos; só administradores."""
        async def _checar(nome, fn):
            try:
                return "ok" if await run_in_threadpool(fn) else "falha"
            except Exception:
                log.warning("falha na verificação de prontidão: %s", nome)
                return "falha"

        banco = await _checar("banco", repo.verificar_saude)
        kms = await _checar("kms", cofre.verificar_saude)
        pronto = banco == "ok" and kms == "ok"
        return resposta({"ok": pronto, "tipo": "readiness", "dependencias": {"banco": banco, "kms": kms}},
                        200 if pronto else 503)

    # --- sessão ------------------------------------------------------------------
    @registrar("/api/sessao/sair", ["POST"])
    async def sair(request, ident):
        await run_in_threadpool(sv.encerrar_sessao, ident)
        return resposta({"ok": True})

    @registrar("/api/eu", ["GET"])
    async def eu(request, ident):
        return resposta(await run_in_threadpool(sv.entrar, ident))

    # --- carteiras -----------------------------------------------------------------
    @registrar("/api/carteiras", ["POST"])
    async def criar(request, ident):
        dados = NovaCarteira.model_validate(await ler_json(request))
        return resposta(await run_in_threadpool(sv.criar_carteira, ident, dados.nome), 201)

    @registrar("/api/carteiras/{cid}", ["GET"])
    async def obter(request, ident):
        c, papel = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        return resposta({"id": c["id"], "nome": c["nome"], "papel": papel})

    @registrar("/api/carteiras/{cid}", ["PATCH"])
    async def renomear(request, ident):
        dados = RenomearCarteira.model_validate(await ler_json(request))
        await run_in_threadpool(sv.renomear, ident, request.path_params["cid"], dados.nome)
        return resposta({"ok": True})

    @registrar("/api/carteiras/{cid}/apagar", ["POST"], reautenticar=True)
    async def apagar(request, ident):
        dados = ApagarCarteira.model_validate(await ler_json(request))
        await run_in_threadpool(sv.apagar_carteira, ident, request.path_params["cid"], dados.confirmar)
        return resposta({"ok": True})

    # --- membros e convites ----------------------------------------------------------
    @registrar("/api/carteiras/{cid}/membros", ["GET"])
    async def membros(request, ident):
        return resposta(await run_in_threadpool(sv.membros, ident, request.path_params["cid"]))

    @registrar("/api/carteiras/{cid}/convites", ["POST"], reautenticar=True)
    async def convidar(request, ident):
        dados = Convite.model_validate(await ler_json(request))
        await run_in_threadpool(sv.convidar, ident, request.path_params["cid"], dados.email, dados.papel)
        return resposta({"ok": True}, 201)

    @registrar("/api/carteiras/{cid}/convites/cancelar", ["POST"], reautenticar=True)
    async def cancelar_convite(request, ident):
        dados = CancelarConvite.model_validate(await ler_json(request))
        r = await run_in_threadpool(sv.cancelar_convite, ident, request.path_params["cid"], dados.email)
        return resposta({"ok": True, **r})

    @registrar("/api/carteiras/{cid}/membros/{uid}", ["PATCH"], reautenticar=True)
    async def mudar_papel(request, ident):
        dados = MudarPapel.model_validate(await ler_json(request))
        p = request.path_params
        await run_in_threadpool(sv.mudar_papel, ident, p["cid"], p["uid"], dados.papel)
        return resposta({"ok": True})

    @registrar("/api/carteiras/{cid}/membros/{uid}", ["DELETE"], reautenticar=True)
    async def remover_membro(request, ident):
        p = request.path_params
        r = await run_in_threadpool(sv.mudar_papel, ident, p["cid"], p["uid"], None)
        return resposta({"ok": True, **r})

    # --- importação ------------------------------------------------------------------
    @registrar("/api/carteiras/{cid}/importacoes/analisar", ["POST"], custo=5)
    async def analisar(request, ident):
        cid = request.path_params["cid"]
        c, _ = await run_in_threadpool(sv.carteira, cid, ident, "editar")
        mapa = None
        if request.headers.get("x-guri-mapa"):
            bruto_mapa = request.headers["x-guri-mapa"]
            if len(bruto_mapa) > 4000:
                raise Corpo("mapeamento grande demais")
            mapa = Mapa.model_validate(json.loads(bruto_mapa)).model_dump()
        conteudo = await ler_corpo(request, cfg.max_upload_bytes)
        tipo, lido = await run_in_threadpool(ler_arquivo, conteudo, cfg.max_upload_bytes, ler_isolado)
        r = await run_in_threadpool(interpretar, tipo, lido, mapa)
        classes = await run_in_threadpool(sv.classes, c)
        for col in ("registros", "movimentacoes"):
            for reg in r.get(col) or []:
                if "classe" in reg and reg.get("ticker") in classes:
                    reg["classe"] = classes[reg["ticker"]]
        r["hash"] = hashlib.sha256(conteudo).hexdigest()
        r["tipo_arquivo"] = tipo
        return resposta(r)

    @registrar("/api/carteiras/{cid}/importacoes", ["POST"], custo=5)
    async def confirmar(request, ident):
        dados = ConfirmarImportacao.model_validate(await ler_json(request))
        return resposta(await run_in_threadpool(sv.confirmar_importacao, ident, request.path_params["cid"], dados), 201)

    @registrar("/api/carteiras/{cid}/importacoes", ["GET"])
    async def importacoes(request, ident):
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        itens = await run_in_threadpool(sv.ler, c, "importacoes")
        return resposta(sorted(itens, key=lambda i: -i.get("em", 0)))

    @registrar("/api/carteiras/{cid}/importacoes/{iid}", ["DELETE"])
    async def desfazer(request, ident):
        p = request.path_params
        n = await run_in_threadpool(sv.desfazer_importacao, ident, p["cid"], p["iid"])
        return resposta({"apagados": n})

    # --- registros ---------------------------------------------------------------------
    def _colecao(request):
        col = request.path_params["colecao"]
        if col not in MODELOS_REGISTRO:
            raise NaoEncontrado("coleção inexistente")
        return col

    @registrar("/api/carteiras/{cid}/registros/{colecao}", ["GET"])
    async def listar(request, ident):
        col = _colecao(request)
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        qp = request.query_params
        if "limite" in qp or "cursor" in qp:
            bruto_lim = qp.get("limite", "100")
            try:
                limite = int(bruto_lim)
            except ValueError as e:
                raise ValueError("limite deve ser um número inteiro entre 1 e 1000") from e
            if limite < 1 or limite > 1000:
                raise ValueError("limite deve ficar entre 1 e 1000")
            cursor = None
            if "cursor" in qp:
                cursor = qp["cursor"]
                if not id_valido(cursor):
                    raise ValueError("cursor inválido")
            return resposta(await run_in_threadpool(sv.ler_pagina, c, col, limite, cursor))
        return resposta(await run_in_threadpool(sv.ler, c, col))

    @registrar("/api/carteiras/{cid}/registros/{colecao}", ["POST"])
    async def incluir(request, ident):
        col = _colecao(request)
        reg = MODELOS_REGISTRO[col].model_validate(await ler_json(request)).model_dump(mode="json")
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "editar")
        ids = await run_in_threadpool(sv.gravar, ident, c, col, [reg])
        await run_in_threadpool(sv.auditar, ident, "registro_incluido", c["id"], colecao=col)
        return resposta({"id": ids[0]}, 201)

    @registrar("/api/carteiras/{cid}/registros/{colecao}/{rid}", ["PATCH"])
    async def editar(request, ident):
        col = _colecao(request)
        reg = MODELOS_REGISTRO[col].model_validate(await ler_json(request)).model_dump(mode="json")
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "editar")
        await run_in_threadpool(sv.editar_registro, ident, c, col, request.path_params["rid"], reg)
        return resposta({"ok": True})

    @registrar("/api/carteiras/{cid}/registros/{colecao}/{rid}", ["DELETE"])
    async def excluir(request, ident):
        col = _colecao(request)
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "editar")
        n = await run_in_threadpool(sv.apagar_registro, ident, c, col, request.path_params["rid"])
        return resposta({"apagados": n})

    @registrar("/api/carteiras/{cid}/ativos", ["GET"])
    async def ativos(request, ident):
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        return resposta(await run_in_threadpool(sv.classes, c))

    @registrar("/api/carteiras/{cid}/proventos/confirmar", ["POST"], custo=3)
    async def confirmar_proventos(request, ident):
        dados = ConfirmarProventos.model_validate(await ler_json(request))
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "editar")
        n = await run_in_threadpool(sv.confirmar_proventos, ident, c, dados.ate.isoformat())
        return resposta({"confirmados": n})

    @registrar("/api/carteiras/{cid}/metas", ["PUT"])
    async def salvar_metas(request, ident):
        dados = Metas.model_validate(await ler_json(request))
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "editar")
        await run_in_threadpool(sv.salvar_metas, ident, c, dados.model_dump())
        return resposta({"ok": True})

    @registrar("/api/carteiras/{cid}/objetivos", ["GET"], custo=2)
    async def obter_objetivos(request, ident):
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        buscar = cotacoes.buscar if cotacoes else None
        return resposta(await run_in_threadpool(sv.avaliar_objetivos, c, buscar, hoje()))

    @registrar("/api/carteiras/{cid}/objetivos", ["PUT"])
    async def salvar_objetivos(request, ident):
        dados = PlanoObjetivos.model_validate(await ler_json(request))
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "editar")
        await run_in_threadpool(sv.salvar_objetivos, ident, c, dados.model_dump(mode="json"))
        return resposta({"ok": True})

    @registrar("/api/carteiras/{cid}/rebalancear", ["POST"], custo=3)
    async def rebalancear(request, ident):
        dados = Rebalancear.model_validate(await ler_json(request))
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        buscar = cotacoes.buscar if cotacoes else None
        return resposta(await run_in_threadpool(sv.rebalancear, c, dados.aporte, buscar, hoje()))

    @registrar("/api/carteiras/{cid}/exploracao", ["GET"], custo=2)
    async def obter_exploracao(request, ident):
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        qp = request.query_params
        mes = qp.get("mes") or None
        if mes and not re.fullmatch(MES, mes):
            raise ValueError("mês inválido: use AAAA-MM")
        classe = qp.get("classe") or None
        if classe and classe not in ("acao", "fii", "etf", "bdr"):
            raise ValueError("classe inválida")
        apenas_fav = qp.get("apenas_favoritos") in ("1", "true", "sim")
        preco_max = None
        if qp.get("preco_max"):
            try:
                preco_max = float(qp["preco_max"])
            except ValueError as e:
                raise ValueError("preco_max deve ser numérico") from e
            if preco_max <= 0:
                raise ValueError("preco_max deve ser maior que zero")
        buscar = cotacoes.buscar if cotacoes else None
        return resposta(await run_in_threadpool(
            sv.exploracao, c, buscar, hoje(), mes, classe, apenas_fav, preco_max
        ))

    @registrar("/api/carteiras/{cid}/exploracao", ["PUT"])
    async def salvar_exploracao(request, ident):
        dados = ConfigExploracao.model_validate(await ler_json(request))
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "editar")
        await run_in_threadpool(sv.salvar_exploracao, ident, c, dados.model_dump())
        return resposta({"ok": True})

    # --- patrimônio ampliado e IA educativa (V2-35) --------------------------------------
    @registrar("/api/carteiras/{cid}/patrimonio-ampliado", ["GET"], custo=2)
    async def obter_patrimonio_ampliado(request, ident):
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        buscar = cotacoes.buscar if cotacoes else None
        return resposta(await run_in_threadpool(sv.patrimonio_ampliado, c, buscar, hoje()))

    @registrar("/api/carteiras/{cid}/patrimonio-ampliado", ["PUT"])
    async def salvar_patrimonio_ampliado(request, ident):
        dados = ConfigPatrimonioAmpliado.model_validate(await ler_json(request))
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "editar")
        res = await run_in_threadpool(sv.salvar_patrimonio_ampliado, ident, c, dados.model_dump(mode="json"))
        return resposta(res)

    @registrar("/api/carteiras/{cid}/ia-educativa/explicar", ["POST"], custo=2)
    async def explicar_ia_educativa(request, ident):
        dados = PedidoIAEducativa.model_validate(await ler_json(request))
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        buscar = cotacoes.buscar if cotacoes else None
        return resposta(await run_in_threadpool(
            sv.explicar_ia_educativa, ident, c, dados.topico, dados.pergunta, buscar, hoje()
        ))

    @registrar("/api/carteiras/{cid}/saldos", ["PUT"])
    async def salvar_saldos(request, ident):
        dados = SaldosIniciais.model_validate(await ler_json(request))
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "editar")
        await run_in_threadpool(sv.salvar_saldos, ident, c, dados.model_dump())
        return resposta({"ok": True})

    def _mes_darf(request) -> str:
        mes = request.path_params["mes"]
        if not re.fullmatch(MES, mes):
            raise ValueError("mês inválido: use AAAA-MM")
        return mes

    @registrar("/api/carteiras/{cid}/darfs/{mes}", ["PUT"])
    async def marcar_darf(request, ident):
        mes = _mes_darf(request)
        dados = PagamentoDarf.model_validate(await ler_json(request))
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "editar")
        await run_in_threadpool(sv.marcar_darf, ident, c, mes, dados.pago_em.isoformat(), dados.valor)
        return resposta({"ok": True})

    @registrar("/api/carteiras/{cid}/darfs/{mes}", ["DELETE"])
    async def desmarcar_darf(request, ident):
        mes = _mes_darf(request)
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "editar")
        await run_in_threadpool(sv.desmarcar_darf, ident, c, mes)
        return resposta({"ok": True})

    @registrar("/api/carteiras/{cid}/ativos", ["PUT"])
    async def salvar_ativos(request, ident):
        dados = Classes.model_validate(await ler_json(request))
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "editar")
        return resposta(await run_in_threadpool(sv.salvar_classes, ident, c, dados.classes))

    # --- fiscal: relatório anual e simulação de venda (V2-21) ----------------------------
    @registrar("/api/carteiras/{cid}/fiscal/relatorio-anual", ["POST"], custo=3)
    async def relatorio_fiscal_anual_rota(request, ident):
        dados = AnoFiscal.model_validate(await ler_json(request))
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        return resposta(await run_in_threadpool(sv.relatorio_fiscal_anual, ident, c, dados.ano))

    @registrar("/api/carteiras/{cid}/fiscal/simular-venda", ["POST"], custo=2)
    async def simular_venda_rota(request, ident):
        dados = VendaSimulada.model_validate(await ler_json(request))
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        return resposta(await run_in_threadpool(sv.simular_venda, c, dados.model_dump()))

    @registrar("/api/carteiras/{cid}/instrumentos", ["GET"])
    async def listar_instrumentos(request, ident):
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        return resposta(await run_in_threadpool(sv.instrumentos, c))

    @registrar("/api/carteiras/{cid}/instrumentos", ["PUT"])
    async def salvar_instrumentos(request, ident):
        dados = MapaInstrumentos.model_validate(await ler_json(request))
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "editar")
        payload = {k: v.model_dump(mode="json") for k, v in dados.instrumentos.items()}
        return resposta(await run_in_threadpool(sv.salvar_instrumentos, ident, c, payload))

    # --- cotações (valor de mercado) -------------------------------------------------
    @registrar("/api/cotacoes", ["GET"], custo=2)
    async def cotacoes_rota(request, ident):
        bruto = request.query_params.get("tickers", "").strip().upper()
        tickers = sorted({t for t in SEP_TICKERS.split(bruto) if t})
        if not tickers or len(tickers) > MAX_COTACOES:
            raise ValueError(f"informe de 1 a {MAX_COTACOES} ativos")
        if any(not re.fullmatch(r"[A-Z0-9]{4,12}", t) for t in tickers):
            raise ValueError("código de ativo inválido")
        if cotacoes is not None:
            dia = hoje().isoformat()
            if not await run_in_threadpool(repo.consumir_teto_custo, f"cotacoes_{dia}", 1,
                                           cfg.teto_cotacoes_diario, time.time() + 2 * 86_400):
                await run_in_threadpool(sv.auditar, ident, "teto_custo_atingido", None,
                                        escopo="cotacoes", rota="/api/cotacoes")
                raise TetoCustoExcedido("teto diário de consultas de cotações atingido; tente amanhã")
        achados = await run_in_threadpool(cotacoes.buscar, tickers) if cotacoes else {}
        return resposta({"ativo": cotacoes is not None, "fonte": getattr(cotacoes, "nome", ""),
                         "cotacoes": achados, "sem_cotacao": [t for t in tickers if t not in achados]})

    @registrar("/api/fontes-mercado", ["GET"], custo=2)
    async def fontes_mercado_rota(request, ident):
        chave = request.query_params.get("fonte", "").strip().lower()
        if not chave:
            return resposta(painel_fontes_mercado(fontes_mercado, hoje()))
        if chave not in ("bcb", "ibge", "cvm", "tesouro"):
            raise ValueError("fonte de mercado inválida; use bcb, ibge, cvm ou tesouro")
        if fontes_mercado is None:
            return resposta({
                "ativo": False,
                "chave": chave,
                "disponivel": False,
                "motivo_indisponivel": "adaptador_desativado",
                "aviso": AVISO_INFORMATIVO,
                "dados": [],
            })
        qp = request.query_params
        res = await run_in_threadpool(
            fontes_mercado.consultar,
            chave,
            serie=qp.get("serie"),
            inicio=qp.get("inicio"),
            fim=qp.get("fim"),
            agregado=qp.get("agregado"),
            variavel=qp.get("variavel"),
            periodo=qp.get("periodo"),
            caminho=qp.get("caminho"),
            cnpj=qp.get("cnpj"),
            tipo=qp.get("tipo"),
        )
        if not res.disponivel and res.motivo_indisponivel in ("parametro_invalido", "janela_excedida"):
            raise ValueError(f"parâmetros inválidos para a fonte ({res.motivo_indisponivel})")
        return resposta({"ativo": True, **res.para_dict()})

    # --- painel, exportação e auditoria ------------------------------------------------
    @registrar("/api/carteiras/{cid}/painel", ["GET"], custo=3)
    async def painel(request, ident):
        c, papel = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        dados = await run_in_threadpool(sv.painel, c, hoje())
        return JSONResponse({**dados, "papel": papel, "nome": c["nome"]}, status_code=200,
                            headers={**CABECALHOS, "X-Guri-Versao-Livro": str(dados.get("versao_livro", 0))})

    @registrar("/api/carteiras/{cid}/retornos", ["GET"], custo=3)
    async def retornos(request, ident):
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        buscar = cotacoes.buscar if cotacoes else None
        return resposta(await run_in_threadpool(sv.retornos, c, buscar, hoje()))

    @registrar("/api/carteiras/{cid}/risco-garantias", ["GET"], custo=2)
    async def risco_garantias_rota(request, ident):
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        buscar = cotacoes.buscar if cotacoes else None
        return resposta(await run_in_threadpool(sv.risco_garantias, c, buscar, hoje()))

    @registrar("/api/carteiras/{cid}/ativos/{ticker}", ["GET"], custo=2)
    async def ativo_detalhe(request, ident):
        ticker = request.path_params["ticker"].strip().upper()
        if not re.fullmatch(TICKER, ticker):
            raise ValueError("código de ativo inválido")
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "ler")
        buscar = cotacoes.buscar if cotacoes else None
        return resposta(await run_in_threadpool(sv.detalhe_ativo, c, ticker, buscar, hoje()))

    @registrar("/api/carteiras/{cid}/exportar", ["GET"], reautenticar=True, custo=5)
    async def exportar(request, ident):
        formato = request.query_params.get("formato", "json")
        if formato not in ("json", "csv"):
            raise Corpo("formato deve ser json ou csv")
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "gerenciar")  # só o dono
        tipo, conteudo = await run_in_threadpool(sv.exportar, c, formato)
        await run_in_threadpool(sv.auditar, ident, "exportacao", c["id"], formato=formato)
        return Response(conteudo, media_type=tipo, headers={
            **CABECALHOS, "Content-Disposition": f'attachment; filename="guri-{hoje().isoformat()}.{formato}"'})

    @registrar("/api/carteiras/{cid}/exportacoes", ["POST"], reautenticar=True, custo=5)
    async def criar_exportacao(request, ident):
        dados = PedidoExportacao.model_validate(await ler_json(request))
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "gerenciar")
        return resposta(await run_in_threadpool(sv.criar_exportacao, ident, c, dados.formato), 201)

    @registrar("/api/carteiras/{cid}/exportacoes", ["GET"])
    async def listar_exportacoes(request, ident):
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "gerenciar")
        return resposta(await run_in_threadpool(sv.listar_exportacoes, ident, c))

    @registrar("/api/carteiras/{cid}/exportacoes/{jid}", ["GET"], reautenticar=True, custo=2)
    async def baixar_exportacao(request, ident):
        p = request.path_params
        c, _ = await run_in_threadpool(sv.carteira, p["cid"], ident, "gerenciar")
        tipo, conteudo, meta = await run_in_threadpool(sv.baixar_exportacao, ident, c, p["jid"])
        return Response(conteudo, media_type=tipo, headers={
            **CABECALHOS,
            "X-Guri-Sha256": meta["sha256"],
            "Content-Disposition": f'attachment; filename="guri-{hoje().isoformat()}.{meta["formato"]}"',
        })

    @registrar("/api/carteiras/{cid}/exportacoes/{jid}", ["DELETE"])
    async def apagar_exportacao(request, ident):
        p = request.path_params
        c, _ = await run_in_threadpool(sv.carteira, p["cid"], ident, "gerenciar")
        await run_in_threadpool(sv.apagar_exportacao, ident, c, p["jid"])
        return resposta({"ok": True})

    @registrar("/api/carteiras/{cid}/auditoria", ["GET"])
    async def auditoria(request, ident):
        c, _ = await run_in_threadpool(sv.carteira, request.path_params["cid"], ident, "gerenciar")
        return resposta(await run_in_threadpool(repo.listar_auditoria, c["id"], 100))

    # --- calculadoras ------------------------------------------------------------------
    @registrar("/api/catalogo", ["GET"])
    async def catalogo_instrumentos(request, ident):
        q = request.query_params.get("q", "")
        if len(q) > 60:
            raise ValueError("termo de busca grande demais")
        return resposta(catalogo_ref.buscar_catalogo(q))

    @registrar("/api/calculadoras", ["GET"])
    async def catalogo(request, ident):
        return resposta(calculadoras.catalogo())

    @registrar("/api/calculadoras/{nome}", ["POST"])
    async def calcular(request, ident):
        nome = request.path_params["nome"]
        if nome not in calculadoras.REGISTRO:
            raise NaoEncontrado("calculadora inexistente")
        return resposta(await run_in_threadpool(calculadoras.calcular, nome, await ler_json(request)))

    @registrar("/api/calculadoras/{nome}/memoria", ["POST"])
    async def memoria_de_calculo(request, ident):
        nome = request.path_params["nome"]
        if nome not in calculadoras.REGISTRO:
            raise NaoEncontrado("calculadora inexistente")
        return resposta(await run_in_threadpool(calculadoras.memoria, nome, await ler_json(request)))

    # --- fiscal: vigências e calendário (V2-15) -----------------------------------------
    @registrar("/api/fiscal/vigencias", ["GET"])
    async def fiscal_vigencias(request, ident):
        params = request.query_params
        data_fato = params.get("data_fato")
        if data_fato and not re.fullmatch(r"\d{4}-\d{2}-\d{2}", data_fato):
            raise ValueError("data_fato inválida: use AAAA-MM-DD")
        ano = params.get("ano")
        if ano is not None:
            if not re.fullmatch(r"\d{4}", ano):
                raise ValueError("ano inválido: use AAAA")
            ano = int(ano)
        return resposta(await run_in_threadpool(fiscal_vigencia.resumo, data_fato, ano))

    # --- assessoria ----------------------------------------------------------------------
    @registrar("/api/assessoria/sugerir", ["POST"], custo=2)
    async def sugerir(request, ident):
        p = PedidoAssessoria.model_validate(await ler_json(request))

        def montar():
            s = assessoria.sugerir(p.valor, p.prazo_anos, p.perfil, p.tem_reserva, p.gasto_mensal,
                                   renda_mensal=p.renda_mensal, renda_quando=p.renda_quando, isencao=p.isencao,
                                   renda_modo=p.renda_modo)
            av = assessoria.avaliar(p.valor, p.prazo_anos, p.perfil, s["produtos"], p.tem_reserva, p.gasto_mensal,
                                    p.renda_mensal, p.renda_quando, p.renda_modo)
            return {"sugestao": s, "avaliacao": av, **assessoria.catalogo(p.perfil, p.prazo_anos)}
        return resposta(await run_in_threadpool(montar))

    @registrar("/api/assessoria/avaliar", ["POST"])
    async def avaliar(request, ident):
        p = AvaliarAssessoria.model_validate(await ler_json(request))
        return resposta(await run_in_threadpool(assessoria.avaliar, p.valor, p.prazo_anos, p.perfil, p.produtos,
                                                p.tem_reserva, p.gasto_mensal, p.renda_mensal, p.renda_quando, p.renda_modo))

    # --- administração de acessos ----------------------------------------------------------
    @registrar("/api/acessos", ["GET"], admin=True)
    async def acessos(request, ident):
        return resposta(await run_in_threadpool(sv.listar_acessos))

    @registrar("/api/acessos", ["POST"], admin=True, reautenticar=True)
    async def liberar(request, ident):
        dados = NovoAcesso.model_validate(await ler_json(request))
        await run_in_threadpool(sv.salvar_acesso, dados.email, {"liberado_por": ident.email, "origem": "admin",
                                                                  "em": time.time()})
        await run_in_threadpool(sv.auditar, ident, "acesso_liberado", None, email=sv.emails.pseudonimo(dados.email))
        return resposta({"ok": True}, 201)

    @registrar("/api/acessos/revogar", ["POST"], admin=True, reautenticar=True)
    async def revogar(request, ident):
        dados = NovoAcesso.model_validate(await ler_json(request))
        if dados.email in cfg.admins:
            raise Proibido("administradores são definidos na configuração do servidor")
        await run_in_threadpool(sv.remover_acesso, dados.email)
        await run_in_threadpool(sv.auditar, ident, "acesso_revogado", None, email=sv.emails.pseudonimo(dados.email))
        return resposta({"ok": True})

    async def nao_existe(request):
        return erro("rota inexistente", 404)

    app = Starlette(routes=rotas)
    app.add_route("/api/{resto:path}", nao_existe, methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    app.state.servicos = sv  # os testes leem acessos como a API lê (e-mail cifrado)
    app.state.backpressure = bp
    return app


def fabrica():
    """Usado pelo uvicorn com --factory (ver Dockerfile). Lê a configuração do ambiente."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
    return criar_app(carregar())
