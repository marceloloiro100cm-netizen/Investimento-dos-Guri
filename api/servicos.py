"""Regras de negócio: carteiras, membros, registros cifrados e painel."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
import re
import secrets
import sys
import time
from collections import defaultdict
from datetime import date

from fuso import hoje as hoje_brasilia

from calculos import consultor as A
from calculos import exploracao as EX
from calculos import ia_educativa as IA
from calculos import objetivos as OBJ
from calculos import patrimonio_ampliado as PA
from calculos import livro_canonico as LC
from calculos import rebalanceamento as RB
from calculos import retornos as RT
from calculos import risco_garantias as RG
from calculos.indicadores import INDICADORES, premissas_desatualizadas
from cripto import Cofre, aad_registro
import repositorio
from esquemas import SaldosIniciais
from repositorio import Repositorio
from seguranca import Identidade, Proibido, exigir, validar_mudanca_de_papel
from seguranca.emails import Emails
from seguranca.exclusoes import montar_lapide


class NaoEncontrado(Exception):
    pass


class ExportacaoExpirada(Exception):
    pass


class IAOptInRequerido(Exception):
    pass


class IADesativada(Exception):
    pass


def novo_id() -> str:
    return secrets.token_hex(12)


def id_valido(valor: str) -> bool:
    """Ids gerados pela API: 24 caracteres hexadecimais. Barra ids forjados antes de chegarem ao Firestore."""
    return bool(valor) and re.fullmatch(r"[0-9a-f]{24}", valor) is not None


def hash_email(email: str) -> str:
    """Chave dos convites de antes da cifra dos e-mails (S30); só serve para achá-los."""
    return hashlib.sha256(email.encode()).hexdigest()[:16]


# Campos que identificam o mesmo lançamento em dois extratos (descrição e classe ficam de fora:
# mudam de um formato de arquivo para outro sem mudar o negócio). Custos e day trade também: o
# extrato da B3 vem sem custos e a nota vem com eles, e o day trade é apurado pelas operações.
CHAVE_LOGICA = {
    "movimentacoes": ("titular_id", "corretora", "data", "ticker", "tipo", "qtd", "preco", "fator"),
    "proventos": ("ticker", "tipo", "data_pagamento", "valor_por_cota", "qtd"),
    "aplicacoes": ("nome", "tipo", "valor", "inicio", "vencimento", "taxa_aa", "pct_cdi"),
}
PADROES_CHAVE = {"titular_id": None, "corretora": None, "fator": None, "taxa_aa": 0, "pct_cdi": 100}
CONVITE_VALIDADE_S = 14 * 86_400  # convite não aceito em 14 dias vence; reenviar renova o prazo
def espelhar_auditoria(evento: dict) -> None:
    """S29: cópia de cada evento de auditoria no registro do Cloud Run (uma linha JSON na saída
    padrão). Um coletor de registros leva essas linhas para um bucket com retenção travada, que a
    conta da API não consegue apagar nem alterar. A falha aqui nunca derruba a ação."""
    try:
        linha = {"severity": "NOTICE", "message": f"auditoria {evento['acao']}",
                 "guri_auditoria": {**evento, "em": time.time()}}
        sys.stdout.write(json.dumps(linha, ensure_ascii=False, default=str) + "\n")
        sys.stdout.flush()
    except Exception:
        log.warning("não foi possível copiar o evento de auditoria para o registro")


RESERVA_IMPORTACAO_S = 10 * 60  # S26: importação parada há mais de 10 minutos não segura mais o arquivo
EXPORTACAO_VALIDADE_S = 15 * 60  # V2-28: job de exportação expira em 15 minutos
log = logging.getLogger("guri")
RECEBIDOS_MAX = 600  # proventos recebidos devolvidos pelo painel (24 meses)


def convite_vencido(enviado_em: float | None, agora: float | None = None) -> bool:
    return (agora or time.time()) - float(enviado_em or 0) > CONVITE_VALIDADE_S


def chave_logica(reg: dict, colecao: str) -> str:
    valores = []
    for campo in CHAVE_LOGICA[colecao]:
        v = reg.get(campo, PADROES_CHAVE.get(campo))
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            v = round(float(v), 6)
        elif isinstance(v, str):
            v = v.strip().upper()
        valores.append(v)
    return json.dumps(valores, default=str)


def sem_repetidos(existentes: list[dict], novos: list[dict], colecao: str) -> tuple[list[dict], list[tuple[dict, dict]]]:
    """Tira do arquivo novo o que a carteira já tem, contando ocorrências: se o extrato acumulado
    traz 3 linhas iguais e a carteira já tem 2, entra 1. Assim duas compras legítimas iguais no
    mesmo dia continuam valendo, e reimportar jan a dez depois de jan a nov só traz dezembro.
    Devolve as linhas novas e os pares (registro que a carteira já tem, linha repetida do arquivo)."""
    ja_tem: dict[str, list[dict]] = defaultdict(list)
    for r in existentes:
        ja_tem[chave_logica(r, colecao)].append(r)
    aceitos, pares = [], []
    for r in novos:
        fila = ja_tem[chave_logica(r, colecao)]
        if fila:  # linha com custos casa primeiro com um registro que ainda não tem custos
            i = next((n for n, e in enumerate(fila) if r.get("custos") and not e.get("custos")), 0)
            pares.append((fila.pop(i), r))
        else:
            aceitos.append(r)
    return aceitos, pares


def custos_a_completar(pares: list[tuple[dict, dict]]) -> list[dict]:
    """Negócio que já está na carteira sem custos (extrato da B3) e chegou de novo com custos (nota):
    os custos da nota completam o registro existente."""
    return [{"id": antigo["id"], "antes": float(antigo.get("custos") or 0), "depois": float(novo["custos"])}
            for antigo, novo in pares if not antigo.get("custos") and novo.get("custos")]


def mes_de(reg: dict, colecao: str) -> str:
    campo = {"movimentacoes": "data", "proventos": "data_pagamento", "aplicacoes": "inicio", "planos": "data"}.get(colecao)
    v = str(reg.get(campo, "") if campo else "")
    return v[:7]


def _renda_fixa_para_risco(painel: dict) -> list[dict]:
    # Concentração e metas usam o patrimônio líquido. O FGC considera o crédito bruto.
    return [{"nome": r["nome"], "emissor": r["emissor"], "valor": r["liquido_hoje"],
             "bruto_hoje": r["bruto_hoje"]} for r in painel["renda_fixa"]]


class Servicos:
    def __init__(self, repo: Repositorio, cofre: Cofre, admins: frozenset[str],
                 ia_provedor: str = "local", provedor_ia=None):
        self.repo, self.cofre, self.admins = repo, cofre, admins
        self.ia_provedor = ia_provedor
        self.provedor_ia = provedor_ia
        self.emails = Emails(cofre, repo)

    # e-mails cifrados (S30) -------------------------------------------------
    # O banco guarda o e-mail cifrado e um índice (HMAC) para a busca. Documento de antes, com o
    # e-mail em claro, continua valendo e é migrado na primeira leitura.
    def _abrir_acesso(self, chave: str, a: dict) -> dict:
        onde = f"acesso:{chave}"
        return {**a, "email": self.emails.abrir(a.get("email"), onde),
                **({"liberado_por": self.emails.abrir(a["liberado_por"], onde)} if a.get("liberado_por") else {})}

    def _acesso_cifrado(self, email: str, dados: dict) -> dict:
        onde = f"acesso:{self.emails.indice(email)}"
        cifrados = {**dados, "email": self.emails.fechar(email, onde)}
        if dados.get("liberado_por"):
            cifrados["liberado_por"] = self.emails.fechar(dados["liberado_por"], onde)
        return cifrados

    def obter_acesso(self, email: str) -> dict | None:
        idx = self.emails.indice(email)
        a = self.repo.obter_acesso(idx)
        if a is None:
            antigo = self.repo.obter_acesso(email)
            if antigo is None:
                return None
            aberto = self._abrir_acesso(email, antigo)  # em claro: abrir devolve como está
            if not self.repo.mover_acesso(email, idx, self._acesso_cifrado(email, aberto)):
                a = self.repo.obter_acesso(idx)  # outra requisição migrou ou revogou no meio
                return self._abrir_acesso(idx, a) if a else None
            return aberto
        return self._abrir_acesso(idx, a)

    def salvar_acesso(self, email: str, dados: dict) -> None:
        self.repo.salvar_acesso(self.emails.indice(email), self._acesso_cifrado(email, dados))

    def remover_acesso(self, email: str) -> None:
        self.repo.remover_acesso(self.emails.indice(email))
        self.repo.remover_acesso(email)  # documento de antes da cifra, se ainda houver

    def listar_acessos(self) -> list[dict]:
        abertos = (self._abrir_acesso(a["_id"], {k: v for k, v in a.items() if k != "_id"}) for a in self.repo.listar_acessos())
        return sorted(abertos, key=lambda a: a["email"])

    def uid_por_email(self, email: str) -> str | None:
        return self.repo.uid_por_email(self.emails.indice(email), "email_idx") or self.repo.uid_por_email(email)

    def carteiras_com_convite(self, email: str) -> list[dict]:
        achadas = {c["id"]: c for c in self.repo.carteiras_com_convite(email)}
        achadas.update({c["id"]: c for c in self.repo.carteiras_com_convite(self.emails.indice(email), "convites_idx")})
        return list(achadas.values())

    def _emails_de(self, c: dict) -> dict[str, str]:
        return {uid: self.emails.abrir(v, f"membro:{c['id']}") for uid, v in (c.get("emails") or {}).items()}

    def _convite_de(self, c: dict, email: str) -> tuple[str | None, dict | None]:
        convites = c.get("convites") or {}
        for chave in (self.emails.indice(email), hash_email(email)):
            if chave in convites:
                return chave, convites[chave]
        return None, None

    def _lista_de_convites(self, a: dict, email: str, incluir: bool) -> dict:
        idx = set(a.get("convites_idx", [])) - {self.emails.indice(email)}
        if incluir:
            idx.add(self.emails.indice(email))
        # a lista antiga, com e-mails em claro, só perde itens; os novos entram no índice
        return {"convites_idx": sorted(idx), "convites_emails": sorted(set(a.get("convites_emails", [])) - {email})}

    def _migrar_carteira(self, c: dict) -> None:
        """Carteira de antes da cifra: e-mails de membros e convites passam a ser guardados cifrados."""
        cif = self.emails.cifrado
        if not (c.get("convites_emails") or any(v and not cif(v) for v in (c.get("emails") or {}).values())
                or any(not cif(v.get("email")) for v in (c.get("convites") or {}).values())):
            return

        def migrar(a):
            emails = {u: v if not v or cif(v) else self.emails.fechar(v, f"membro:{c['id']}") for u, v in (a.get("emails") or {}).items()}
            convites, idx = {}, set(a.get("convites_idx", []))
            for k, v in (a.get("convites") or {}).items():
                if cif(v.get("email")):
                    convites[k] = v
                    continue
                e = v.get("email", "")
                onde = f"convite:{c['id']}"
                convites[self.emails.indice(e)] = {**v, "email": self.emails.fechar(e, onde), "por": self.emails.fechar(v.get("por"), onde)}
                idx.add(self.emails.indice(e))
            return {"emails": emails, "convites": convites, "convites_idx": sorted(idx), "convites_emails": []}
        self.repo.alterar_carteira(c["id"], migrar)

    # sessão (S20) --------------------------------------------------------------
    def encerrar_sessao(self, ident: Identidade) -> None:
        """Sair corta o token de agora no servidor: vale para todos os aparelhos que entraram antes."""
        self.repo.salvar_usuario(ident.uid, {"sessao_encerrada_em": int(time.time())})
        self.auditar(ident, "sessao_encerrada")

    def sessao_encerrada(self, ident: Identidade) -> bool:
        u = self.repo.obter_usuario(ident.uid) or {}
        # <=: o token do mesmo segundo do clique em Sair também cai (entrar de novo leva mais que isso)
        return ident.auth_time <= int(u.get("sessao_encerrada_em") or 0)

    # acesso ----------------------------------------------------------------
    def liberado(self, ident: Identidade) -> bool:
        if ident.email in self.admins:
            return True
        acesso = self.obter_acesso(ident.email)
        if acesso is None:
            return False
        if acesso.get("origem") != "convite" or acesso.get("aceito_em") or not convite_vencido(acesso.get("em")):
            return True
        # acesso vindo de convite, sem marca de aceite e fora do prazo: só segue se a pessoa já é membro
        # de alguma carteira (dado de antes do prazo existir); nesse caso a marca é gravada agora
        if self.repo.carteiras_do_usuario(ident.uid):
            self.salvar_acesso(ident.email, {**acesso, "aceito_em": time.time()})
            return True
        return False

    def eh_admin(self, ident: Identidade) -> bool:
        return ident.email in self.admins

    def revisar_acesso_de_convite(self, ident: Identidade, email: str, uid: str | None = None,
                                  cid: str | None = None) -> bool:
        """Depois de cancelar um convite, remover alguém ou apagar uma carteira: se o acesso ao app veio
        de um convite e a pessoa não tem mais nenhuma carteira nem convite pendente, o acesso cai.
        Quem já tem carteira própria continua entrando (o administrador revoga em Acessos, se quiser)."""
        if not email or email in self.admins:
            return False
        acesso = self.obter_acesso(email)
        if not acesso or acesso.get("origem") != "convite":
            return False
        if self.carteiras_com_convite(email):
            return False
        uid = uid or self.uid_por_email(email)
        if uid and self.repo.carteiras_do_usuario(uid):
            return False
        self.remover_acesso(email)
        self.auditar(ident, "acesso_revogado", cid, email=self.emails.pseudonimo(email), motivo="sem carteira nem convite")
        return True

    def auditar(self, ident: Identidade | None, acao: str, carteira: str | None = None, **detalhe) -> None:
        evento = {"uid": ident.uid if ident else None, "acao": acao, "carteira": carteira,
                  "detalhe": {k: v for k, v in detalhe.items() if v is not None}}
        self.repo.registrar_auditoria(evento)
        espelhar_auditoria(evento)

    def entrar(self, ident: Identidade) -> dict:
        """Registra o acesso e aceita convites pendentes para o e-mail da pessoa."""
        onde = f"usuario:{ident.uid}"
        self.repo.salvar_usuario(ident.uid, {"email": self.emails.fechar(ident.email, onde), "email_idx": self.emails.indice(ident.email),
                                             "nome": self.emails.fechar(ident.nome, onde), "ultimo_acesso": time.time()})
        aceitou = False
        for c in self.carteiras_com_convite(ident.email):
            if self.repo.obter_exclusao(c["id"]):
                self.cofre.esquecer(c["id"])
                continue
            _, convite = self._convite_de(c, ident.email)
            if not convite or convite_vencido(convite.get("em")):
                continue

            def aceitar(atual, email=ident.email):
                chave, convite = self._convite_de(atual, email)
                if not convite or convite_vencido(convite.get("em")) or ident.uid in atual.get("membros_uids", []):
                    return None
                convites = dict(atual.get("convites") or {})
                convites.pop(chave)
                return {"papeis": {**atual.get("papeis", {}), ident.uid: convite["papel"]},
                        "emails": {**atual.get("emails", {}), ident.uid: self.emails.fechar(email, f"membro:{atual['id']}")},
                        "membros_uids": sorted(set(atual.get("membros_uids", [])) | {ident.uid}),
                        "convites": convites, **self._lista_de_convites(atual, email, incluir=False)}
            self.repo.alterar_carteira(c["id"], aceitar)
            self.auditar(ident, "convite_aceito", c["id"])
            aceitou = True
        if aceitou:
            acesso = self.obter_acesso(ident.email)
            if acesso and acesso.get("origem") == "convite" and not acesso.get("aceito_em"):
                self.salvar_acesso(ident.email, {**acesso, "aceito_em": time.time()})
        minhas = [c for c in self.repo.carteiras_do_usuario(ident.uid) if not self.repo.obter_exclusao(c["id"])]
        for c in minhas:
            self._migrar_carteira(c)
        carteiras = [{"id": c["id"], "nome": c.get("nome", ""), "papel": c["papeis"][ident.uid]} for c in minhas]
        return {"email": ident.email, "nome": ident.nome, "admin": self.eh_admin(ident),
                "carteiras": sorted(carteiras, key=lambda c: c["nome"].lower())}

    # carteiras -------------------------------------------------------------
    def carteira(self, cid: str, ident: Identidade, acao: str) -> tuple[dict, str]:
        if id_valido(cid) and self.repo.obter_exclusao(cid):
            self.cofre.esquecer(cid)
            raise Proibido("carteira não encontrada")
        c = self.repo.obter_carteira(cid) if id_valido(cid) else None
        papel = exigir(c, ident.uid, acao)
        return c, papel

    def criar_carteira(self, ident: Identidade, nome: str) -> dict:
        if len(self.repo.carteiras_do_usuario(ident.uid)) >= 20:
            raise Proibido("limite de 20 carteiras por pessoa")
        cid = novo_id()
        while self.repo.obter_exclusao(cid):
            cid = novo_id()
        _, dek_cifrada, kms_versao = self.cofre.nova_dek_com_versao(cid)
        self.repo.criar_carteira(cid, {"nome": nome, "criado_em": time.time(), "criado_por": ident.uid,
                                       "papeis": {ident.uid: "dono"}, "emails": {ident.uid: self.emails.fechar(ident.email, f"membro:{cid}")},
                                       "membros_uids": [ident.uid], "convites": {}, "convites_idx": [],
                                       "dek_cifrada": dek_cifrada, "kms_versao": kms_versao, "versao": 1, "versao_livro": 0})
        self.auditar(ident, "carteira_criada", cid)
        return {"id": cid, "nome": nome, "papel": "dono"}

    def reembrulhar_chave_carteira(self, ident: Identidade, cid: str, forcar: bool = False) -> dict:
        """V2-06: re-embrulha a DEK da carteira para a versão primária atual do KMS sem alterar registros."""
        c, _ = self.carteira(cid, ident, "gerenciar")
        dek_anterior = c.get("dek_cifrada")
        if not dek_anterior:
            raise NaoEncontrado("carteira sem chave")
        nova_dek, nova_versao, reembrulhada = self.cofre.reembrulhar_dek(cid, dek_anterior, forcar=forcar)
        if not reembrulhada:
            return {"reembrulhada": False, "kms_versao": nova_versao or c.get("kms_versao", "")}

        def atualizar(atual):
            if atual.get("dek_cifrada") != dek_anterior:
                return None  # outra rotação já atualizou no meio
            return {"dek_cifrada": nova_dek, "kms_versao": nova_versao, "dek_reembrulhada_em": time.time()}

        self._alterar_como(ident, cid, "gerenciar", atualizar)
        self.auditar(ident, "dek_reembrulhada", cid, kms_versao=nova_versao or None)
        return {"reembrulhada": True, "kms_versao": nova_versao}

    def _alterar_como(self, ident, cid, acao: str, fn):
        """S09: confere o papel de quem age dentro da mesma transação que grava. Se o papel caiu
        entre a primeira conferência e a gravação (outra aba, outro dono), nada é gravado."""
        def com_conferencia(atual):
            exigir(atual, ident.uid, acao)
            return fn(atual)
        return self.repo.alterar_carteira(cid, com_conferencia)

    def renomear(self, ident, cid, nome):
        self.carteira(cid, ident, "gerenciar")
        self._alterar_como(ident, cid, "gerenciar", lambda _: {"nome": nome})
        self.auditar(ident, "carteira_renomeada", cid)

    def apagar_carteira(self, ident, cid, confirmar: str):
        c, _ = self.carteira(cid, ident, "gerenciar")
        if confirmar != c.get("nome"):
            raise Proibido("digite o nome exato da carteira para confirmar")
        lapide = montar_lapide(cid, por_marca=self.emails.pseudonimo(ident.uid))
        self.repo.registrar_exclusao(cid, lapide)
        self.cofre.esquecer(cid)
        self.repo.apagar_carteira(cid)
        self.auditar(ident, "carteira_apagada", cid, lapide={"tipo": "carteira", "id": cid, "apagada_em": lapide["apagada_em"]})
        for uid, email in self._emails_de(c).items():
            if uid != ident.uid:
                self.revisar_acesso_de_convite(ident, email, uid)
        for convite in (c.get("convites") or {}).values():
            self.revisar_acesso_de_convite(ident, self.emails.abrir(convite.get("email"), f"convite:{cid}"))

    def membros(self, ident, cid):
        c, papel = self.carteira(cid, ident, "ler")
        emails = self._emails_de(c)
        out = {"membros": [{"uid": u, "email": emails.get(u, ""), "papel": p, "voce": u == ident.uid}
                           for u, p in sorted(c["papeis"].items(), key=lambda x: emails.get(x[0], ""))],
               "convites": []}
        if papel == "dono":
            agora = time.time()
            onde = f"convite:{cid}"
            out["convites"] = sorted(({**v, "email": self.emails.abrir(v.get("email"), onde), "por": self.emails.abrir(v.get("por"), onde),
                                       "vence_em": float(v.get("em") or 0) + CONVITE_VALIDADE_S,
                                       "vencido": convite_vencido(v.get("em"), agora)}
                                      for v in (c.get("convites") or {}).values()), key=lambda v: v["email"])
        return out

    def convidar(self, ident, cid, email: str, papel: str):
        c, _ = self.carteira(cid, ident, "gerenciar")
        if email in self._emails_de(c).values():
            raise Proibido("essa pessoa já é membro")
        if len(c.get("convites") or {}) >= 20:
            raise Proibido("limite de 20 convites pendentes")
        def incluir(a):
            if email in self._emails_de(a).values():
                raise Proibido("essa pessoa já é membro")
            antiga, _ = self._convite_de(a, email)
            convites = {k: v for k, v in (a.get("convites") or {}).items() if k != antiga}
            if not antiga and len(convites) >= 20:
                raise Proibido("limite de 20 convites pendentes")
            onde = f"convite:{cid}"
            convites[self.emails.indice(email)] = {"email": self.emails.fechar(email, onde), "papel": papel,
                                                   "por": self.emails.fechar(ident.email, onde), "em": time.time()}
            return {"convites": convites, **self._lista_de_convites(a, email, incluir=True)}
        self._alterar_como(ident, cid, "gerenciar", incluir)
        acesso = self.obter_acesso(email)
        if acesso is None or (acesso.get("origem") == "convite" and not acesso.get("aceito_em")):
            # convite novo ou reenviado: o prazo de 14 dias começa agora
            self.salvar_acesso(email, {"liberado_por": ident.email, "origem": "convite", "carteira": cid,
                                       "em": time.time()})
        self.auditar(ident, "convite_enviado", cid, papel=papel, convidado=self.emails.pseudonimo(email))

    def cancelar_convite(self, ident, cid, email: str) -> dict:
        self.carteira(cid, ident, "gerenciar")

        def tirar(a):
            convites = dict(a.get("convites") or {})
            for chave in (self.emails.indice(email), hash_email(email)):
                convites.pop(chave, None)
            return {"convites": convites, **self._lista_de_convites(a, email, incluir=False)}
        self._alterar_como(ident, cid, "gerenciar", tirar)
        self.auditar(ident, "convite_cancelado", cid, convidado=self.emails.pseudonimo(email))
        return {"acesso_revogado": self.revisar_acesso_de_convite(ident, email, cid=cid)}

    def mudar_papel(self, ident, cid, alvo: str, papel: str | None) -> dict:
        """papel None = remover. Qualquer membro pode sair; mudar outros exige ser dono."""
        c, meu = self.carteira(cid, ident, "ler")
        if alvo not in c["papeis"]:
            raise NaoEncontrado("membro não encontrado")
        if not (alvo == ident.uid and papel is None) and meu != "dono":
            raise Proibido("só o dono muda papéis ou remove pessoas")

        sair_sozinho = alvo == ident.uid and papel is None

        def aplicar(a):
            exigir(a, ident.uid, "ler" if sair_sozinho else "gerenciar")  # S09: papel de agora, não o lido antes
            if alvo not in (a.get("papeis") or {}):
                raise NaoEncontrado("membro não encontrado")
            validar_mudanca_de_papel(a, alvo, papel)
            papeis, emails = dict(a["papeis"]), dict(a["emails"])
            if papel is None:
                papeis.pop(alvo)
                emails.pop(alvo, None)
            else:
                papeis[alvo] = papel
            return {"papeis": papeis, "emails": emails, "membros_uids": sorted(papeis)}
        self.repo.alterar_carteira(cid, aplicar)
        self.auditar(ident, "membro_removido" if papel is None else "papel_alterado", cid, alvo=alvo, papel=papel)
        if papel is None:
            return {"acesso_revogado": self.revisar_acesso_de_convite(ident, self._emails_de(c).get(alvo, ""), alvo, cid)}
        return {"acesso_revogado": False}

    # registros cifrados ------------------------------------------------------
    def _dek(self, c):
        if not c.get("dek_cifrada"):
            raise NaoEncontrado("carteira sem chave")
        return self.cofre.abrir_dek(c["id"], c["dek_cifrada"])

    def _avancar_versao_livro(self, c) -> int:
        atual = self.repo.alterar_carteira(c["id"], lambda a: {"versao_livro": int(a.get("versao_livro") or 0) + 1})
        versao = int(atual.get("versao_livro") or 0)
        c["versao_livro"] = versao
        return versao

    def gravar(self, ident, c, colecao: str, registros: list[dict], importacao: str | None = None) -> list[str]:
        dek = self._dek(c)
        docs, ids = [], []
        for r in registros:
            rid = novo_id()
            docs.append({"id": rid, "mes": mes_de(r, colecao), "importacao": importacao, "criado_em": time.time(),
                         "criado_por": ident.uid, "dados": self.cofre.cifrar(dek, aad_registro(c["id"], colecao, rid), r)})
            ids.append(rid)
        self.repo.inserir_registros(c["id"], colecao, docs)
        if colecao in ("movimentacoes", "proventos", "aplicacoes"):
            self._avancar_versao_livro(c)
        return ids

    def ler(self, c, colecao: str) -> list[dict]:
        dek = self._dek(c)
        out = []
        for d in self.repo.listar_registros(c["id"], colecao):
            reg = self.cofre.decifrar(dek, aad_registro(c["id"], colecao, d["id"]), d["dados"])
            out.append({**reg, "id": d["id"], "importacao": d.get("importacao")})
        return out

    def ler_pagina(self, c, colecao: str, limite: int, cursor: str | None = None) -> dict:
        dek = self._dek(c)
        brutos, proximo = self.repo.pagina_registros(c["id"], colecao, limite, cursor)
        itens = [{**self.cofre.decifrar(dek, aad_registro(c["id"], colecao, d["id"]), d["dados"]),
                  "id": d["id"], "importacao": d.get("importacao")} for d in brutos]
        return {"itens": itens, "proximo_cursor": proximo}

    def editar_registro(self, ident, c, colecao: str, rid: str, reg: dict) -> None:
        """Troca o conteúdo de um lançamento mantendo id, origem (importação) e criação."""
        atual = self.repo.obter_registro(c["id"], colecao, rid) if id_valido(rid) else None
        if not atual:
            raise NaoEncontrado("registro não encontrado")
        dados = self.cofre.cifrar(self._dek(c), aad_registro(c["id"], colecao, rid), reg)
        self.repo.inserir_registros(c["id"], colecao, [{**atual, "mes": mes_de(reg, colecao), "dados": dados,
                                                        "editado_em": time.time(), "editado_por": ident.uid}])
        if colecao in ("movimentacoes", "proventos", "aplicacoes"):
            self._avancar_versao_livro(c)
        self.auditar(ident, "registro_editado", c["id"], colecao=colecao)

    def apagar_registro(self, ident, c, colecao: str, rid: str) -> int:
        if not id_valido(rid):
            raise NaoEncontrado("registro não encontrado")
        n = self.repo.apagar_registros(c["id"], colecao, [rid])
        if n and colecao in ("movimentacoes", "proventos", "aplicacoes"):
            self._avancar_versao_livro(c)
        self.auditar(ident, "registro_apagado", c["id"], colecao=colecao)
        return n

    def confirmar_proventos(self, ident, c, ate: str) -> int:
        """Marca como recebidos os proventos com pagamento até `ate` que ainda não estavam confirmados."""
        dek, col = self._dek(c), "proventos"
        trocados = []
        for d in self.repo.listar_registros(c["id"], col):
            aad = aad_registro(c["id"], col, d["id"])
            reg = self.cofre.decifrar(dek, aad, d["dados"])
            if reg.get("confirmado") or reg["data_pagamento"] > ate:
                continue
            trocados.append({**d, "dados": self.cofre.cifrar(dek, aad, {**reg, "confirmado": True}),
                             "editado_em": time.time(), "editado_por": ident.uid})
        if trocados:
            self.repo.inserir_registros(c["id"], col, trocados)
            self._avancar_versao_livro(c)
            self.auditar(ident, "proventos_confirmados", c["id"], quantidade=len(trocados), ate=ate)
        return len(trocados)

    # documentos únicos da carteira (classe de cada ativo, DARFs pagos), cifrados na coleção "ativos"
    def _documento(self, c, nome: str) -> dict:
        doc = self.repo.obter_registro(c["id"], "ativos", nome)
        if not doc:
            return {}
        return self.cofre.decifrar(self._dek(c), aad_registro(c["id"], "ativos", nome), doc["dados"])

    def _salvar_documento(self, ident, c, nome: str, conteudo: dict) -> None:
        dados = self.cofre.cifrar(self._dek(c), aad_registro(c["id"], "ativos", nome), conteudo)
        self.repo.inserir_registros(c["id"], "ativos", [{"id": nome, "mes": "", "importacao": None,
                                                          "criado_em": time.time(), "criado_por": ident.uid,
                                                          "dados": dados}])

    def classes(self, c) -> dict:
        return self._documento(c, "classes")

    def salvar_classes(self, ident, c, novas: dict):
        atuais = {**self.classes(c), **novas}
        self._salvar_documento(ident, c, "classes", atuais)
        self._avancar_versao_livro(c)
        return atuais

    def instrumentos(self, c) -> dict:
        return self._documento(c, "instrumentos")

    def salvar_instrumentos(self, ident, c, novos: dict) -> dict:
        atuais = {**self.instrumentos(c), **novos}
        self._salvar_documento(ident, c, "instrumentos", atuais)
        self.auditar(ident, "instrumentos", c["id"], total=len(atuais))
        return atuais

    def saldos_iniciais(self, c) -> dict:
        return self._documento(c, "saldos")

    def salvar_saldos(self, ident, c, saldos: dict) -> None:
        self._salvar_documento(ident, c, "saldos", saldos)
        self._avancar_versao_livro(c)
        self.auditar(ident, "saldos_iniciais", c["id"])

    def metas(self, c) -> dict:
        return self._documento(c, "metas")

    def salvar_metas(self, ident, c, metas: dict) -> None:
        self._salvar_documento(ident, c, "metas", metas)
        self.auditar(ident, "metas", c["id"])

    def objetivos(self, c) -> dict:
        return self._documento(c, "objetivos")

    def salvar_objetivos(self, ident, c, plano: dict) -> None:
        self._salvar_documento(ident, c, "objetivos", plano)
        self.auditar(ident, "objetivos_atualizados", c["id"], quantidade=len(plano.get("objetivos") or []))

    def avaliar_objetivos(self, c, buscar_cotacoes=None, hoje: date | None = None) -> dict:
        p = self.painel(c, hoje)
        cot = {}
        if buscar_cotacoes and p["posicoes"]:
            try:
                cot = buscar_cotacoes([x["ticker"] for x in p["posicoes"]])
            except Exception:
                log.warning("cotações indisponíveis nos objetivos")
        rv_total = sum(
            round(x["qtd"] * cot[x["ticker"]]["preco"], 2) if cot.get(x["ticker"], {}).get("preco") else x["custo_total"]
            for x in p["posicoes"]
        )
        patrimonio = round(rv_total + p["valor_rf_hoje"], 2)
        return OBJ.avaliar_plano(self.objetivos(c), patrimonio)

    def config_exploracao(self, c) -> dict:
        doc = self._documento(c, "exploracao")
        return {"favoritos": list(doc.get("favoritos") or []),
                "alertas_consentimento": bool(doc.get("alertas_consentimento", False))}

    def salvar_exploracao(self, ident, c, dados: dict) -> None:
        # Deduplica favoritos por ticker (último vence)
        por_ticker = {f["ticker"]: f for f in (dados.get("favoritos") or [])}
        normalizado = {"favoritos": sorted(por_ticker.values(), key=lambda x: x["ticker"]),
                       "alertas_consentimento": bool(dados.get("alertas_consentimento", False))}
        self._salvar_documento(ident, c, "exploracao", normalizado)
        self.auditar(ident, "exploracao_atualizada", c["id"],
                     favoritos=len(normalizado["favoritos"]),
                     alertas=normalizado["alertas_consentimento"])

    def exploracao(self, c, buscar_cotacoes=None, hoje: date | None = None, mes: str | None = None,
                   classe: str | None = None, apenas_favoritos: bool = False, preco_max: float | None = None) -> dict:
        hoje = hoje or hoje_brasilia()
        p = self.painel(c, hoje)
        cfg = self.config_exploracao(c)
        favoritos = cfg["favoritos"]
        consentimento = cfg["alertas_consentimento"]
        tickers = sorted({x["ticker"] for x in p["posicoes"]} | {f["ticker"] for f in favoritos})
        cot = {}
        if buscar_cotacoes and tickers:
            try:
                cot = buscar_cotacoes(tickers[:60])
            except Exception:
                log.warning("cotações indisponíveis na exploração")
        mes_ref = mes or hoje.isoformat()[:7]
        movs = self.ler(c, "movimentacoes")
        provs = self.ler(c, "proventos")
        return {
            "favoritos": favoritos,
            "alertas_consentimento": consentimento,
            "alertas": EX.avaliar_alertas(favoritos, cot, consentimento),
            "screener": EX.filtrar_screener(p["posicoes"], favoritos, cot, classe=classe,
                                            apenas_favoritos=apenas_favoritos, preco_max=preco_max),
            "fechamento_mensal": EX.fechamento_mensal(mes_ref, movs, provs, p["apuracao"], p["darfs"], hoje),
        }

    # patrimônio ampliado e IA educativa (V2-35) ----------------------------------
    def config_patrimonio_ampliado(self, c) -> dict:
        doc = self._documento(c, "patrimonio_ampliado")
        return {
            "bens": list(doc.get("bens") or []),
            "passivos": list(doc.get("passivos") or []),
            "ia_educativa_opt_in": bool(doc.get("ia_educativa_opt_in", False)),
        }

    def salvar_patrimonio_ampliado(self, ident, c, dados: dict) -> dict:
        bens = []
        for b in dados.get("bens") or []:
            item = dict(b)
            if not item.get("id"):
                item["id"] = novo_id()
            bens.append(item)
        passivos = []
        for p in dados.get("passivos") or []:
            item = dict(p)
            if not item.get("id"):
                item["id"] = novo_id()
            passivos.append(item)
        opt_in = bool(dados.get("ia_educativa_opt_in", False))
        normalizado = {"bens": bens, "passivos": passivos, "ia_educativa_opt_in": opt_in}
        self._salvar_documento(ident, c, "patrimonio_ampliado", normalizado)
        self.auditar(
            ident,
            "patrimonio_ampliado_atualizado",
            c["id"],
            bens=len(bens),
            passivos=len(passivos),
            ia_educativa_opt_in=opt_in,
        )
        return {"ok": True, "bens": len(bens), "passivos": len(passivos), "ia_educativa_opt_in": opt_in}

    def patrimonio_ampliado(self, c, buscar_cotacoes=None, hoje: date | None = None) -> dict:
        hoje_ref = hoje or hoje_brasilia()
        p = self.painel(c, hoje_ref)
        cot = {}
        if buscar_cotacoes and p["posicoes"]:
            try:
                cot = buscar_cotacoes([x["ticker"] for x in p["posicoes"]])
            except Exception:
                log.warning("cotações indisponíveis no patrimônio ampliado")
        cfg = self.config_patrimonio_ampliado(c)
        consolidado = PA.consolidar_patrimonio(
            p["posicoes"], p["valor_rf_hoje"], cfg["bens"], cfg["passivos"], cotacoes=cot, hoje=hoje_ref
        )
        return {
            "bens": cfg["bens"],
            "passivos": cfg["passivos"],
            "ia_educativa_opt_in": cfg["ia_educativa_opt_in"],
            "consolidado": consolidado,
            "ia_educativa": {
                "disponivel": self.ia_provedor == "local",
                "provedor": "local_deterministico" if self.ia_provedor == "local" else "desativado",
                "opt_in": cfg["ia_educativa_opt_in"],
                "envio_externo": False,
                "limite_regulatorio": dict(IA.LIMITE_REGULATORIO_IA),
            },
        }

    def explicar_ia_educativa(
        self,
        ident,
        c,
        topico: IA.TopicoIA,
        pergunta: str | None = None,
        buscar_cotacoes=None,
        hoje: date | None = None,
        provedor: IA.ProvedorIAEducativa | None = None,
    ) -> dict:
        if self.ia_provedor != "local":
            raise IADesativada("O assistente educativo está desativado na configuração do servidor.")
        cfg = self.config_patrimonio_ampliado(c)
        if not cfg["ia_educativa_opt_in"]:
            raise IAOptInRequerido("Ative o assistente educativo nas opções desta carteira antes de consultar.")
        pat = self.patrimonio_ampliado(c, buscar_cotacoes=buscar_cotacoes, hoje=hoje)
        res = IA.executar_explicacao_educativa(
            pat["consolidado"], topico, pergunta, provedor=provedor or self.provedor_ia
        )
        self.auditar(
            ident,
            "ia_educativa_consulta",
            c["id"],
            modo=res["modo"],
            topico=topico,
            bloqueado_regulatorio=bool(res["bloqueado_regulatorio"]),
        )
        return res

    def rebalancear(self, c, aporte: float, buscar_cotacoes=None, hoje: date | None = None) -> dict:
        """V2-23/24: carteira atual contra as metas, quanto do aporte vai para cada classe e os riscos
        de concentração e de FGC. Renda variável pelo valor de mercado quando há cotação; sem cotação,
        pelo custo (o ativo é listado à parte)."""
        p = self.painel(c, hoje)
        cot = {}
        if buscar_cotacoes and p["posicoes"]:
            try:
                cot = buscar_cotacoes([x["ticker"] for x in p["posicoes"]])
            except Exception:  # sem cotação a conta segue pelo custo
                log.warning("cotações indisponíveis no rebalanceamento")
        posicoes, sem_cotacao = [], []
        for x in p["posicoes"]:
            preco = (cot.get(x["ticker"]) or {}).get("preco")
            if not preco:
                sem_cotacao.append(x["ticker"])
            posicoes.append({"ticker": x["ticker"], "classe": x["classe"],
                             "valor": round(x["qtd"] * preco, 2) if preco else x["custo_total"]})
        atual: dict[str, float] = {}
        for x in posicoes:
            atual[x["classe"]] = atual.get(x["classe"], 0.0) + x["valor"]
        rf = _renda_fixa_para_risco(p)
        if rf:
            atual["renda_fixa"] = sum(r["valor"] for r in rf)
        metas = self.metas(c)
        limite = metas.get("limite_concentracao_pct", RB.LIMITE_CONCENTRACAO_PCT)
        return {"metas": {"alvos": metas.get("alvos", {}), "limite_concentracao_pct": limite},
                "situacao": RB.situacao(atual, metas.get("alvos", {}), aporte),
                "riscos": RB.riscos(posicoes, rf, limite_pct=limite), "sem_cotacao": sem_cotacao,
                "com_cotacao": bool(cot)}

    def darfs_pagos(self, c) -> dict:
        """{"AAAA-MM": {"pago_em": "AAAA-MM-DD", "valor": float}}: o que a pessoa marcou como pago."""
        return self._documento(c, "darfs")

    def marcar_darf(self, ident, c, mes: str, pago_em: str, valor: float) -> None:
        self._salvar_documento(ident, c, "darfs", {**self.darfs_pagos(c), mes: {"pago_em": pago_em, "valor": round(valor, 2)}})
        self._avancar_versao_livro(c)
        self.auditar(ident, "darf_paga", c["id"], mes=mes)

    def desmarcar_darf(self, ident, c, mes: str) -> None:
        pagos = self.darfs_pagos(c)
        if mes not in pagos:
            raise NaoEncontrado("esse DARF não estava marcado como pago")
        self._salvar_documento(ident, c, "darfs", {k: v for k, v in pagos.items() if k != mes})
        self._avancar_versao_livro(c)
        self.auditar(ident, "darf_desmarcada", c["id"], mes=mes)

    # fiscal (V2-21) ------------------------------------------------------------
    def relatorio_fiscal_anual(self, ident, c, ano: int) -> dict:
        """Relatório fiscal anual auxiliar (PROVISÓRIO) sobre as movimentações da carteira."""
        movs, saldos = self._movs_fiscais(c), SaldosIniciais(**self.saldos_iniciais(c)).para_apuracao()
        relatorio = A.relatorio_fiscal_anual(movs, ano, saldos)
        self.auditar(ident, "relatorio_fiscal_anual", c["id"], ano=ano)
        return relatorio

    def simular_venda(self, c, venda: dict) -> dict:
        """Simulação pré-operação de venda, sem gravar nada."""
        movs, saldos = self._movs_fiscais(c), SaldosIniciais(**self.saldos_iniciais(c)).para_apuracao()
        return A.simular_venda(movs, venda, saldos)

    def _movs_fiscais(self, c) -> list[dict]:
        classes = self.classes(c)
        movs = self.ler(c, "movimentacoes")
        for m in movs:
            m["classe"] = classes.get(m["ticker"], m.get("classe") or "acao")
        return movs

    # importações -------------------------------------------------------------
    def confirmar_importacao(self, ident, cid, dados) -> dict:
        """Grava em dois estágios: primeiro a importação como "pendente", depois os registros, por fim
        "concluida". Se algo falhar no meio, o que entrou é apagado; se nem isso der, a importação fica
        pendente na tela e o botão Desfazer limpa tudo pelo id."""
        c, _ = self.carteira(cid, ident, "editar")
        marca = self._reservar_importacao(cid, dados.hash, ident.uid)
        try:
            return self._confirmar_reservada(ident, c, dados)
        finally:
            self._liberar_importacao(cid, marca)

    def _reservar_importacao(self, cid, hash_arquivo: str, uid: str) -> str:
        """S26: o mesmo arquivo enviado duas vezes ao mesmo tempo não pode entrar em dobro. A
        reserva é gravada numa transação na própria carteira, então vale entre instâncias; no
        documento fica só um resumo do hash. Reserva velha (queda no meio) vence sozinha."""
        marca = hashlib.sha256(f"{cid}:{hash_arquivo}".encode()).hexdigest()[:32]
        agora = time.time()

        def reservar(a):
            exigir(a, uid, "editar")  # S09: quem perdeu o papel de editor no meio não começa a gravar
            ativas = {k: v for k, v in (a.get("importando") or {}).items() if agora - float(v) < RESERVA_IMPORTACAO_S}
            if marca in ativas:
                raise Proibido("este arquivo já está sendo importado nesta carteira; aguarde terminar")
            return {"importando": {**ativas, marca: agora}}
        self.repo.alterar_carteira(cid, reservar)
        return marca

    def _liberar_importacao(self, cid, marca: str) -> None:
        def liberar(a):
            ativas = dict(a.get("importando") or {})
            if marca not in ativas:
                return None
            ativas.pop(marca)
            return {"importando": ativas}
        try:
            self.repo.alterar_carteira(cid, liberar)
        except Exception:  # a reserva vence sozinha; não esconder o resultado da importação
            log.warning("não foi possível liberar a reserva de importação da carteira")

    def _confirmar_reservada(self, ident, c, dados) -> dict:
        cid = c["id"]
        anteriores = self.ler(c, "importacoes")
        if any(i.get("hash") == dados.hash for i in anteriores):
            raise Proibido("este arquivo já foi importado nesta carteira; desfaça a importação anterior se quiser repetir")
        iid = novo_id()
        rejeitados = [r.model_dump(mode="json") for r in getattr(dados, "rejeitados", [])]
        meta = {"nome_arquivo": dados.nome_arquivo, "hash": dados.hash, "formato": dados.formato, "status": "pendente",
                "contagem": {}, "repetidos": {}, "custos_completados": [], "rejeitados": rejeitados,
                "checkpoints": [{"etapa": "reservada", "em": time.time()}], "em": time.time(), "por": ident.email}
        self._salvar_meta_importacao(ident, c, iid, meta)
        try:
            self._gravar_importacao(ident, c, iid, dados, meta)
            meta["status"] = "concluida"
            meta["checkpoints"].append({"etapa": "concluida", "em": time.time(),
                                        "contagem": dict(meta["contagem"]), "rejeitados": len(rejeitados)})
            self._salvar_meta_importacao(ident, c, iid, meta)
        except Exception:
            try:
                self._apagar_importacao(c, iid)
            except Exception:  # fica "pendente" e o Desfazer da tela resolve
                pass
            raise
        completados = len(meta["custos_completados"])
        self.auditar(ident, "importacao", cid, formato=dados.formato, **meta["contagem"],
                     repetidos=sum(meta["repetidos"].values()), custos_completados=completados,
                     rejeitados=len(rejeitados))
        return {"id": iid, **meta["contagem"], "repetidos": meta["repetidos"], "custos_completados": completados,
                "proventos_confirmados": meta.get("proventos_confirmados", 0),
                "rejeitados": len(rejeitados), "checkpoints": [cp["etapa"] for cp in meta["checkpoints"]]}

    def _gravar_importacao(self, ident, c, iid, dados, meta) -> None:
        for col in ("movimentacoes", "proventos", "aplicacoes"):
            itens = [m.model_dump(mode="json") for m in getattr(dados, col)]
            pares = []
            if itens:
                existentes = self.ler(c, col)
                itens, pares = sem_repetidos(existentes, itens, col)
                if len(existentes) + len(itens) > repositorio.MAX_REGISTROS:
                    raise repositorio.CarteiraGrandeDemais(col)
            if col == "movimentacoes" and custos_a_completar(pares):
                meta["custos_completados"] = custos_a_completar(pares)
                meta["checkpoints"].append({"etapa": "custos_planejados", "em": time.time(),
                                            "qtd": len(meta["custos_completados"])})
                self._salvar_meta_importacao(ident, c, iid, meta)  # anotado antes de mexer: o Desfazer devolve
                for x in meta["custos_completados"]:
                    self._trocar_custos(c, x["id"], x["antes"], x["depois"])
            if col == "proventos":
                # provento que estava na agenda ("a receber") e chegou agora num extrato do que foi pago
                a_confirmar = [antigo["id"] for antigo, novo in pares if novo.get("confirmado") and not antigo.get("confirmado")]
                meta["proventos_confirmados"] = sum(1 for rid in a_confirmar if self._confirmar_provento(c, rid))
            if itens:
                self.gravar(ident, c, col, itens, importacao=iid)
            meta["contagem"][col], meta["repetidos"][col] = len(itens), len(pares)
            meta["checkpoints"].append({"etapa": f"gravado_{col}", "em": time.time(),
                                        "novos": len(itens), "repetidos": len(pares)})
        if dados.classes:
            self.salvar_classes(ident, c, dados.classes)
        elif meta["custos_completados"] or meta.get("proventos_confirmados"):
            self._avancar_versao_livro(c)

    def _confirmar_provento(self, c, rid: str) -> bool:
        atual = self.repo.obter_registro(c["id"], "proventos", rid)
        if not atual:
            return False
        aad = aad_registro(c["id"], "proventos", rid)
        reg = self.cofre.decifrar(self._dek(c), aad, atual["dados"])
        if reg.get("confirmado"):
            return False
        dados = self.cofre.cifrar(self._dek(c), aad, {**reg, "confirmado": True})
        self.repo.inserir_registros(c["id"], "proventos", [{**atual, "dados": dados}])
        return True

    def _trocar_custos(self, c, rid: str, de: float, para: float) -> bool:
        """Regrava os custos de uma compra ou venda, só se ainda estiverem em `de`: uma edição feita
        depois pela pessoa não é desfeita."""
        atual = self.repo.obter_registro(c["id"], "movimentacoes", rid)
        if not atual:
            return False
        aad = aad_registro(c["id"], "movimentacoes", rid)
        reg = self.cofre.decifrar(self._dek(c), aad, atual["dados"])
        if abs(float(reg.get("custos") or 0) - de) > 1e-9:
            return False
        dados = self.cofre.cifrar(self._dek(c), aad, {**reg, "custos": para})
        self.repo.inserir_registros(c["id"], "movimentacoes", [{**atual, "dados": dados}])
        return True

    def _salvar_meta_importacao(self, ident, c, iid, meta):
        cid = c["id"]
        self.repo.inserir_registros(cid, "importacoes", [{
            "id": iid, "mes": hoje_brasilia().isoformat()[:7], "importacao": iid, "criado_em": time.time(),
            "criado_por": ident.uid, "dados": self.cofre.cifrar(self._dek(c), aad_registro(cid, "importacoes", iid), meta)}])

    def _apagar_importacao(self, c, iid) -> int:
        cid = c["id"]
        doc = self.repo.obter_registro(cid, "importacoes", iid)
        if doc:  # devolve os custos que esta importação completou em registros de outra
            meta = self.cofre.decifrar(self._dek(c), aad_registro(cid, "importacoes", iid), doc["dados"])
            for x in meta.get("custos_completados") or []:
                self._trocar_custos(c, x["id"], x["depois"], x["antes"])
        total = 0
        for col in ("movimentacoes", "proventos", "aplicacoes"):
            total += self.repo.apagar_registros(cid, col, self.repo.ids_por_importacao(cid, col, iid))
        self.repo.apagar_registros(cid, "importacoes", [iid])
        if total or doc:
            self._avancar_versao_livro(c)
        return total

    def desfazer_importacao(self, ident, cid, iid):
        c, _ = self.carteira(cid, ident, "editar")
        if not id_valido(iid) or not self.repo.obter_registro(cid, "importacoes", iid):
            raise NaoEncontrado("importação não encontrada")
        total = self._apagar_importacao(c, iid)
        self.auditar(ident, "importacao_desfeita", cid, registros=total)
        return total

    # painel (V2-18: projeção cifrada por versão do livro) ----------------------
    PROJECAO_DOC = "projecao_painel"

    def _ler_projecao(self, c) -> dict | None:
        doc = self.repo.obter_registro(c["id"], "ativos", self.PROJECAO_DOC)
        if not doc:
            return None
        try:
            return self.cofre.decifrar(self._dek(c), aad_registro(c["id"], "ativos", self.PROJECAO_DOC), doc["dados"])
        except Exception:
            return None

    def _salvar_projecao(self, c, versao_livro: int, data_ref: str, painel: dict) -> None:
        payload = {"versao_livro": versao_livro, "data_ref": data_ref,
                   "indicadores_ref": INDICADORES["data_referencia"], "painel": painel}
        dados = self.cofre.cifrar(self._dek(c), aad_registro(c["id"], "ativos", self.PROJECAO_DOC), payload)
        self.repo.inserir_registros(c["id"], "ativos", [{
            "id": self.PROJECAO_DOC, "mes": "", "importacao": None,
            "criado_em": time.time(), "criado_por": None, "dados": dados,
        }])

    def painel(self, c, hoje: date | None = None, usar_projecao: bool = True) -> dict:
        hoje = hoje or hoje_brasilia()
        versao_livro = int(c.get("versao_livro") or 0)
        data_ref = hoje.isoformat()
        if usar_projecao:
            proj = self._ler_projecao(c)
            if (proj and proj.get("versao_livro") == versao_livro and proj.get("data_ref") == data_ref
                    and proj.get("indicadores_ref") == INDICADORES["data_referencia"]
                    and isinstance(proj.get("painel"), dict)
                    and all("bruto_hoje" in r for r in proj["painel"].get("renda_fixa", []))):
                return {**proj["painel"], "versao_livro": versao_livro}
        resultado = self._calcular_painel(c, hoje)
        if usar_projecao:
            self._salvar_projecao(c, versao_livro, data_ref, resultado)
        return {**resultado, "versao_livro": versao_livro}

    def conciliar_painel(self, c, hoje: date | None = None) -> dict:
        """Compara a projeção cifrada com o recálculo integral do livro."""
        hoje = hoje or hoje_brasilia()
        em_cache = self.painel(c, hoje, usar_projecao=True)
        integral = self.painel(c, hoje, usar_projecao=False)
        chaves = sorted(set(em_cache) | set(integral))
        diferencas = [k for k in chaves if em_cache.get(k) != integral.get(k)]
        return {"ok": not diferencas, "versao_livro": int(c.get("versao_livro") or 0), "diferencas": diferencas}

    def _calcular_painel(self, c, hoje: date) -> dict:
        classes = self.classes(c)
        instrumentos = self.instrumentos(c)
        movs = self.ler(c, "movimentacoes")
        provs = self.ler(c, "proventos")
        aplic = self.ler(c, "aplicacoes")
        for m in movs:
            m["classe"] = classes.get(m["ticker"], m.get("classe") or "acao")
        saldos = self.saldos_iniciais(c)
        saldos_ap = SaldosIniciais(**saldos).para_apuracao()
        movs_com_cap = movs + _capital_devolvido(provs, movs, hoje)
        titulares_mov = sorted({str(m.get("titular_id") or LC.TITULAR_PADRAO) for m in movs_com_cap})
        titulares_prov = sorted({str(p.get("titular_id") or LC.TITULAR_PADRAO) for p in provs})
        titulares_todos = sorted(set(titulares_mov) | set(titulares_prov) | {LC.TITULAR_PADRAO})
        if movs_com_cap and (instrumentos or len(titulares_mov) > 1):
            ap_tit = LC.apurar_por_titular(
                movs_com_cap,
                saldos_por_titular={titulares_mov[0]: saldos_ap} if len(titulares_mov) == 1 else {},
                instrumentos=instrumentos,
            )
            por_titular_rv = ap_tit["por_titular"]
            bloqueio_fiscal = ap_tit["bloqueio_fiscal"]
            if len(titulares_mov) == 1:
                unico = por_titular_rv[titulares_mov[0]]
                rv = {"meses": unico["meses"], "posicoes": unico["posicoes"], "pendencias": unico["pendencias"]}
            else:
                pos_comb: dict[str, dict] = {}
                for td in por_titular_rv.values():
                    for t, pd in td["posicoes"].items():
                        cur = pos_comb.get(t)
                        if cur:
                            qtd_s = cur["qtd"] + pd["qtd"]
                            custo_s = round(cur["custo_total"] + pd["custo_total"], 2)
                            pos_comb[t] = {**cur, "qtd": qtd_s, "custo_total": custo_s,
                                           "preco_medio": round(custo_s / qtd_s, 4) if qtd_s else 0.0}
                        else:
                            pos_comb[t] = dict(pd)
                rv = {"meses": [m for td in por_titular_rv.values() for m in td["meses"]],
                      "posicoes": pos_comb, "pendencias": ap_tit["pendencias"]}
        elif movs:
            rv = A.apurar_renda_variavel(movs_com_cap, saldos_ap)
            por_titular_rv = None
            bloqueio_fiscal = LC.avaliar_lacunas(movs, rv["pendencias"])
        else:
            rv = {"meses": [], "posicoes": {}, "pendencias": []}
            por_titular_rv = None
            bloqueio_fiscal = LC.avaliar_lacunas([], [])
        classe_por_ticker = {m["ticker"]: m["classe"] for m in movs}
        for inst in instrumentos.values():
            for tr in inst.get("historico_tickers") or []:
                classe_por_ticker[str(tr["ticker"]).upper()] = inst.get("classe", "acao")
        posicoes = sorted(({"ticker": t, "classe": classe_por_ticker.get(t, "acao"), **p} for t, p in rv["posicoes"].items()),
                          key=lambda p: -p["custo_total"])
        por_classe: dict[str, float] = {}
        for p in posicoes:
            por_classe[p["classe"]] = round(por_classe.get(p["classe"], 0) + p["custo_total"], 2)
        rf = []
        for a in aplic:
            ini, venc = date.fromisoformat(a["inicio"]), date.fromisoformat(a["vencimento"])
            kw = dict(tipo=a["tipo"], pct_cdi=a.get("pct_cdi", 100), cdi_aa=INDICADORES["cdi_aa"],
                      taxa_pre_aa=a.get("taxa_aa", 0), ipca_aa=INDICADORES["ipca_12m"], spread_aa=a.get("taxa_aa", 0),
                      isento=a.get("isento", False), custodia_aa=a.get("custodia_aa", 0))
            ate = min(hoje, venc)
            hoje_r = A.simular_renda_fixa(a["valor"], ini, ate, **kw) if ate > ini else None
            venc_r = A.simular_renda_fixa(a["valor"], ini, venc, **kw)
            rf.append({"id": a["id"], "nome": a["nome"], "emissor": a.get("emissor", ""), "tipo": a["tipo"],
                       "valor": a["valor"], "inicio": a["inicio"], "vencimento": a["vencimento"], "isento": a.get("isento", False),
                       "bruto_hoje": round(hoje_r.bruto, 2) if hoje_r else a["valor"],
                       "liquido_hoje": round(hoje_r.liquido, 2) if hoje_r else a["valor"],
                       "liquido_vencimento": round(venc_r.liquido, 2), "aliquota_ir_vencimento": venc_r.aliquota_ir})
        agenda = A.agenda_pagamentos(provs, hoje=hoje) if provs else {"itens": [], "por_mes": {}, "alertas": []}
        projecao_12m = A.projecao_proventos_12m(provs, hoje=hoje) if provs else None
        por_status: dict[str, dict] = {}
        um_ano = date(hoje.year - 1, hoje.month, min(hoje.day, 28)).isoformat()
        dois_anos = date(hoje.year - 2, hoje.month, min(hoje.day, 28)).isoformat()
        recebido_12m = capital_12m = 0.0
        for i in agenda["itens"]:
            if i["natureza"] == "capital":
                if i["status"] == "recebido" and i["data_pagamento"] > um_ano:
                    capital_12m += i["liquido"]
                continue
            m = por_status.setdefault(i["data_pagamento"][:7], {"recebido": 0.0, "a_receber": 0.0})
            chave = "recebido" if i["status"] == "recebido" else "a_receber"  # a confirmar ainda não entrou
            m[chave] = round(m[chave] + i["liquido"], 2)
            if chave == "recebido" and i["data_pagamento"] > um_ano:
                recebido_12m += i["liquido"]
        darfs = situacao_darfs(rv["meses"], self.darfs_pagos(c), hoje.isoformat())
        return {"posicoes": posicoes, "por_classe": por_classe,
                "custo_rv": round(sum(p["custo_total"] for p in posicoes), 2),
                "renda_fixa": rf, "valor_rf_hoje": round(sum(r["liquido_hoje"] for r in rf), 2),
                "apuracao": rv["meses"][-24:], "darfs": darfs, "saldos_iniciais": saldos, "pendencias": rv["pendencias"][-50:],
                "proventos": {"por_mes": agenda["por_mes"], "alertas": agenda["alertas"],
                              "projecao_12m": projecao_12m,
                              "por_mes_status": dict(sorted(por_status.items())), "recebido_12m": round(recebido_12m, 2),
                              "capital_devolvido_12m": round(capital_12m, 2),
                              "proximos": [i for i in agenda["itens"] if i["status"] == "a receber"][:20],
                              "a_confirmar": [i for i in agenda["itens"] if i["status"] == "a confirmar"][-100:],
                              # UX37: a tela filtra por ativo e período dentro de 24 meses
                              "recebidos": [i for i in agenda["itens"] if i["status"] == "recebido"
                                            and i["data_pagamento"] > dois_anos][-RECEBIDOS_MAX:]},
                "premissas": INDICADORES, "premissas_desatualizadas": premissas_desatualizadas(hoje),
                "bloqueio_fiscal": bloqueio_fiscal, "politica_titular": dict(LC.POLITICA_TITULAR),
                "titulares_detectados": titulares_todos, "instrumentos": instrumentos,
                **({"apuracao_por_titular": por_titular_rv} if por_titular_rv else {}),
                "contagem": {"movimentacoes": len(movs), "proventos": len(provs), "aplicacoes": len(aplic)}}

    def retornos(self, c, buscar_cotacoes=None, hoje: date | None = None) -> dict:
        """V2-19: XIRR, TWR mensal e comparação com benchmarks da carteira."""
        hoje = hoje or hoje_brasilia()
        p = self.painel(c, hoje)
        cot = {}
        if buscar_cotacoes and p["posicoes"]:
            try:
                cot = buscar_cotacoes([x["ticker"] for x in p["posicoes"]])
            except Exception:
                log.warning("cotações indisponíveis nos retornos")
        movs = self.ler(c, "movimentacoes")
        provs = self.ler(c, "proventos")
        aplic = self.ler(c, "aplicacoes")
        return RT.calcular_retornos(movs, provs, aplic, p["posicoes"], p["renda_fixa"], cot, hoje)

    def risco_garantias(self, c, buscar_cotacoes=None, hoje: date | None = None) -> dict:
        """V2-23: drawdown máximo, volatilidade anualizada, estresse sintético e garantia ordinária FGC."""
        hoje_ref = hoje or hoje_brasilia()
        p = self.painel(c, hoje_ref)
        cot = {}
        if buscar_cotacoes and p["posicoes"]:
            try:
                cot = buscar_cotacoes([x["ticker"] for x in p["posicoes"]])
            except Exception:
                log.warning("cotações indisponíveis em risco e garantias")
        posicoes, sem_cotacao = [], []
        for x in p["posicoes"]:
            preco = (cot.get(x["ticker"]) or {}).get("preco")
            if not preco:
                sem_cotacao.append(x["ticker"])
            posicoes.append({
                "ticker": x["ticker"],
                "classe": x["classe"],
                "valor": round(x["qtd"] * preco, 2) if preco else x["custo_total"],
            })
        rf = _renda_fixa_para_risco(p)
        valor_total = round(sum(x["valor"] for x in posicoes) + sum(r["valor"] for r in rf), 2)
        movs = self.ler(c, "movimentacoes")
        provs = self.ler(c, "proventos")
        aplic = self.ler(c, "aplicacoes")
        ret = RT.calcular_retornos(movs, provs, aplic, p["posicoes"], p["renda_fixa"], cot, hoje_ref)
        rets_mensais = [
            float(s["retorno"])
            for s in (ret.get("evolucao_mensal") or [])
            if not s.get("sem_base") and s.get("retorno") is not None
        ]
        metas = self.metas(c)
        limite = metas.get("limite_concentracao_pct", RB.LIMITE_CONCENTRACAO_PCT)
        analise = RG.analisar_risco_carteira(
            posicoes, rf, rets_mensais, valor_total, hoje=hoje_ref, limite_pct=limite
        )
        return {**analise, "com_cotacao": bool(cot), "sem_cotacao": sem_cotacao}

    def detalhe_ativo(self, c, ticker: str, buscar_cotacoes=None, hoje: date | None = None) -> dict:
        """V2-19: visão completa de um único ativo da carteira."""
        hoje = hoje or hoje_brasilia()
        ticker = ticker.strip().upper()
        p = self.painel(c, hoje)
        cot = {}
        if buscar_cotacoes:
            try:
                cot = buscar_cotacoes([ticker])
            except Exception:
                log.warning("cotações indisponíveis no detalhe do ativo")
        movs = self.ler(c, "movimentacoes")
        provs = self.ler(c, "proventos")
        res = RT.detalhe_ativo(ticker, movs, provs, p["posicoes"], cot, hoje)
        if res is None:
            raise NaoEncontrado("ativo não encontrado nesta carteira")
        return res

    # exportação ------------------------------------------------------------------
    def _dados_exportacao(self, c) -> tuple[dict, dict, dict, dict, dict, dict, dict]:
        dados = {col: self.ler(c, col) for col in ("movimentacoes", "proventos", "aplicacoes", "planos")}
        classes, pagos, saldos, metas = self.classes(c), self.darfs_pagos(c), self.saldos_iniciais(c), self.metas(c)
        patrimonio = self.config_patrimonio_ampliado(c)
        contagens = {**{col: len(regs) for col, regs in dados.items()},
                     "classes": len(classes), "darfs_pagos": len(pagos),
                     "bens_fora_b3": len(patrimonio["bens"]), "passivos": len(patrimonio["passivos"])}
        return dados, classes, pagos, saldos, metas, patrimonio, contagens

    def _formatar_exportacao(
        self, c, formato: str, pacote_dados: tuple[dict, dict, dict, dict, dict, dict, dict]
    ) -> tuple[str, str]:
        dados, classes, pagos, saldos, metas, patrimonio, contagens = pacote_dados
        if formato == "json":
            return "application/json", json.dumps({"carteira": c.get("nome"), "versao_backup": 2,
                                                   "gerado_em": time.time(), "contagens": contagens, **dados,
                                                   "classes": classes, "darfs_pagos": pagos, "saldos_iniciais": saldos,
                                                   "metas": metas, "patrimonio_ampliado": patrimonio},
                                                  ensure_ascii=False, indent=1)
        saida = io.StringIO()
        w = csv.writer(saida, delimiter=";")
        w.writerow(["# contagens"])
        w.writerow(["colecao", "quantidade"])
        for col, qtd in sorted(contagens.items()):
            w.writerow([_celula_segura(col), qtd])
        w.writerow([])
        for col, regs in dados.items():
            if not regs:
                continue
            campos = sorted({k for r in regs for k in r if k not in ("id", "importacao")})
            w.writerow([f"# {col}"])
            w.writerow(campos)
            for r in regs:
                w.writerow([_celula_segura(_texto_celula(r.get(k))) for k in campos])
            w.writerow([])
        if classes:
            w.writerow(["# classes"])
            w.writerow(["ticker", "classe"])
            for ticker, classe in sorted(classes.items()):
                w.writerow([_celula_segura(ticker), _celula_segura(classe)])
            w.writerow([])
        if saldos:
            w.writerow(["# saldos_iniciais"])
            w.writerow(sorted(saldos))
            w.writerow([_texto_celula(saldos[k]) for k in sorted(saldos)])
            w.writerow([])
        if pagos:
            w.writerow(["# darfs_pagos"])
            w.writerow(["mes", "pago_em", "valor"])
            for mes, pg in sorted(pagos.items()):
                w.writerow([mes, pg["pago_em"], _texto_celula(pg["valor"])])
            w.writerow([])
        for secao, lista in (("bens_fora_b3", patrimonio["bens"]), ("passivos", patrimonio["passivos"])):
            if not lista:
                continue
            campos = sorted({k for item in lista for k in item if k != "id"})
            w.writerow([f"# {secao}"])
            w.writerow(campos)
            for item in lista:
                w.writerow([_celula_segura(_texto_celula(item.get(k))) for k in campos])
            w.writerow([])
        return "text/csv; charset=utf-8", saida.getvalue()

    def exportar(self, c, formato: str) -> tuple[str, str]:
        """Backup completo: lançamentos, planos da Assessoria, classes e contagens de conferência."""
        return self._formatar_exportacao(c, formato, self._dados_exportacao(c))

    def criar_exportacao(self, ident: Identidade, c, formato: str, validade_s: int = EXPORTACAO_VALIDADE_S) -> dict:
        """V2-28: gera a exportação como trabalho cifrado com prazo de expiração e resumo de integridade."""
        pacote_dados = self._dados_exportacao(c)
        contagens = pacote_dados[6]
        tipo, conteudo = self._formatar_exportacao(c, formato, pacote_dados)
        conteudo_bytes = conteudo.encode("utf-8")
        sha256 = hashlib.sha256(conteudo_bytes).hexdigest()
        agora = time.time()
        expira_em = agora + validade_s
        jid = novo_id()
        pacote = {"formato": formato, "tipo": tipo, "conteudo": conteudo, "sha256": sha256,
                  "contagens": contagens, "tamanho_bytes": len(conteudo_bytes),
                  "criado_em": agora, "expira_em": expira_em, "criado_por": ident.uid}
        dados_cifrados = self.cofre.cifrar(self._dek(c), aad_registro(c["id"], "exportacoes", jid), pacote)
        self.repo.inserir_registros(c["id"], "exportacoes", [{
            "id": jid, "mes": hoje_brasilia().isoformat()[:7], "importacao": None,
            "criado_em": agora, "criado_por": ident.uid, "expira_em": expira_em, "dados": dados_cifrados,
        }])
        self.auditar(ident, "exportacao_criada", c["id"], formato=formato, tamanho_bytes=len(conteudo_bytes))
        return {"id": jid, "formato": formato, "status": "pronto", "criado_em": agora, "expira_em": expira_em,
                "ttl_s": validade_s, "contagens": contagens, "sha256": sha256, "tamanho_bytes": len(conteudo_bytes)}

    def listar_exportacoes(self, ident: Identidade, c, agora: float | None = None) -> list[dict]:
        """Lista os jobs ativos do solicitante e descarta os vencidos."""
        t = agora if agora is not None else time.time()
        dek = self._dek(c)
        ativos, expirados = [], []
        for d in self.repo.listar_registros(c["id"], "exportacoes"):
            pacote = self.cofre.decifrar(dek, aad_registro(c["id"], "exportacoes", d["id"]), d["dados"])
            if t > float(pacote.get("expira_em") or 0):
                expirados.append(d["id"])
                continue
            if pacote.get("criado_por") != ident.uid:
                continue
            ativos.append({"id": d["id"], "formato": pacote["formato"], "status": "pronto",
                           "criado_em": pacote["criado_em"], "expira_em": pacote["expira_em"],
                           "contagens": pacote["contagens"], "sha256": pacote["sha256"],
                           "tamanho_bytes": pacote["tamanho_bytes"]})
        if expirados:
            self.repo.apagar_registros(c["id"], "exportacoes", expirados)
        return sorted(ativos, key=lambda x: -x["criado_em"])

    def baixar_exportacao(self, ident: Identidade, c, jid: str, agora: float | None = None) -> tuple[str, bytes, dict]:
        """Baixa o arquivo de um job válido; se venceu, remove o artefato e responde expirada."""
        if not id_valido(jid):
            raise NaoEncontrado("exportação não encontrada")
        doc = self.repo.obter_registro(c["id"], "exportacoes", jid)
        if not doc:
            raise NaoEncontrado("exportação não encontrada")
        pacote = self.cofre.decifrar(self._dek(c), aad_registro(c["id"], "exportacoes", jid), doc["dados"])
        if pacote.get("criado_por") != ident.uid:
            raise Proibido("esta exportação foi gerada por outro usuário")
        t = agora if agora is not None else time.time()
        if t > float(pacote.get("expira_em") or 0):
            self.repo.apagar_registros(c["id"], "exportacoes", [jid])
            raise ExportacaoExpirada("esta exportação expirou; gere uma nova")
        self.auditar(ident, "exportacao_baixada", c["id"], formato=pacote["formato"])
        return pacote["tipo"], pacote["conteudo"].encode("utf-8"), {
            "formato": pacote["formato"], "sha256": pacote["sha256"], "contagens": pacote["contagens"],
        }

    def apagar_exportacao(self, ident: Identidade, c, jid: str) -> bool:
        if not id_valido(jid):
            raise NaoEncontrado("exportação não encontrada")
        doc = self.repo.obter_registro(c["id"], "exportacoes", jid)
        if not doc:
            raise NaoEncontrado("exportação não encontrada")
        pacote = self.cofre.decifrar(self._dek(c), aad_registro(c["id"], "exportacoes", jid), doc["dados"])
        if pacote.get("criado_por") != ident.uid:
            raise Proibido("esta exportação foi gerada por outro usuário")
        self.repo.apagar_registros(c["id"], "exportacoes", [jid])
        self.auditar(ident, "exportacao_apagada", c["id"])
        return True


def _texto_celula(v):
    """Listas e dicionários (os produtos de um plano, por exemplo) viram JSON legível na célula."""
    return json.dumps(v, ensure_ascii=False, sort_keys=True) if isinstance(v, (dict, list)) else v


def _capital_devolvido(provs: list[dict], movs: list[dict], hoje: date) -> list[dict]:
    """Amortizações e devoluções de capital já recebidas viram eventos R da apuração: reduzem o custo."""
    classes = {m["ticker"]: m.get("classe", "acao") for m in movs}
    return [{"data": p["data_pagamento"], "ticker": p["ticker"], "classe": classes[p["ticker"]], "tipo": "R",
             "valor": float(p["valor_por_cota"]) * float(p["qtd"])}
            for p in provs if p["tipo"] in A.TIPOS_CAPITAL and p["ticker"] in classes and p.get("confirmado")
            and p["data_pagamento"] <= hoje.isoformat()]


def situacao_darfs(meses: list[dict], pagos: dict, hoje: str) -> list[dict]:
    """DARFs com situação: paga (marcada), a pagar (vence hoje ou depois) ou vencida. Mostra os 12 últimos e,
    além deles, todo vencido sem pagamento, para nenhum sumir da tela."""
    out = []
    for m in meses:
        if not m.get("darf"):
            continue
        pg = pagos.get(m["mes"])
        if pg:
            d = {**m, "situacao": "paga", "pago_em": pg["pago_em"], "valor_pago": pg["valor"],
                 "valor_diferente": abs(pg["valor"] - m["darf"]) >= 0.01}
        else:
            d = {**m, "situacao": "a pagar" if m["vencimento"] >= hoje else "vencida"}
        out.append(d)
    recentes = {d["mes"] for d in out[-12:]}
    return [d for d in out if d["mes"] in recentes or d["situacao"] == "vencida"]


def _celula_segura(v) -> str:
    """Evita injeção de fórmula ao abrir o CSV no Excel."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t", "\r") else s
