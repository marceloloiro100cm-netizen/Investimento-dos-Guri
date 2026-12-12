"""Acesso aos dados. Só a API fala com o Firestore (as regras negam o navegador).

`RepositorioFirestore` é o de produção; `RepositorioMemoria` serve aos testes e tem o
mesmo comportamento observável.
"""
from __future__ import annotations

import copy
import threading
import time
from typing import Callable, Protocol

COLECOES = ("movimentacoes", "proventos", "aplicacoes", "importacoes", "ativos", "planos", "exportacoes")
LOTE = 400  # o Firestore aceita até 500 operações por lote
PAGINA = 5000  # leitura de uma coleção da carteira, página a página, até o fim
MAX_PAGINA_CLIENTE = 1000  # teto por página quando o cliente usa cursor
MAX_REGISTROS = 200_000  # por coleção; acima disso a carteira dá erro claro em vez de ser cortada


class CarteiraGrandeDemais(ValueError):
    def __init__(self, colecao: str):
        super().__init__(f"a carteira passou do limite de {MAX_REGISTROS:,} registros em {colecao}".replace(",", "."))


class Repositorio(Protocol):
    def obter_acesso(self, email: str) -> dict | None: ...
    def salvar_acesso(self, email: str, dados: dict) -> None: ...
    def remover_acesso(self, email: str) -> None: ...
    def mover_acesso(self, de: str, para: str, dados: dict) -> bool: ...
    def listar_acessos(self) -> list[dict]: ...
    def salvar_usuario(self, uid: str, dados: dict) -> None: ...
    def obter_usuario(self, uid: str) -> dict | None: ...
    def uid_por_email(self, valor: str, campo: str = "email") -> str | None: ...
    def obter_sistema(self, nome: str) -> dict | None: ...
    def criar_sistema_se_faltar(self, nome: str, dados: dict) -> dict: ...
    def atualizar_sistema(self, nome: str, dados: dict) -> None: ...
    def consumir_cota(self, chave: str, custo: int, limite: int, expira_em: float) -> bool: ...
    def consumir_teto_custo(self, chave: str, custo: int, limite: int, expira_em: float) -> bool: ...
    def consumir_janela(self, chave: str, custo: int, limite: int, janela_s: int, agora: float, expira_em: float) -> bool: ...
    def criar_carteira(self, cid: str, dados: dict) -> None: ...
    def obter_carteira(self, cid: str) -> dict | None: ...
    def alterar_carteira(self, cid: str, fn: Callable[[dict], dict | None]) -> dict: ...
    def carteiras_do_usuario(self, uid: str) -> list[dict]: ...
    def carteiras_com_convite(self, valor: str, campo: str = "convites_emails") -> list[dict]: ...
    def apagar_carteira(self, cid: str) -> None: ...
    def inserir_registros(self, cid: str, colecao: str, docs: list[dict]) -> None: ...
    def listar_registros(self, cid: str, colecao: str) -> list[dict]: ...
    def pagina_registros(self, cid: str, colecao: str, limite: int, cursor: str | None = None) -> tuple[list[dict], str | None]: ...
    def obter_registro(self, cid: str, colecao: str, doc_id: str) -> dict | None: ...
    def apagar_registros(self, cid: str, colecao: str, ids: list[str]) -> int: ...
    def ids_por_importacao(self, cid: str, colecao: str, importacao: str) -> list[str]: ...
    def registrar_auditoria(self, evento: dict) -> None: ...
    def listar_auditoria(self, cid: str, limite: int = 100) -> list[dict]: ...
    def registrar_exclusao(self, cid: str, dados: dict) -> None: ...
    def obter_exclusao(self, cid: str) -> dict | None: ...
    def listar_exclusoes(self, limite: int = 1000) -> list[dict]: ...
    def verificar_saude(self) -> bool: ...


def _checar_colecao(colecao: str) -> None:
    if colecao not in COLECOES:
        raise ValueError("coleção inválida")


AUDITORIA_DIAS = 730  # a política de TTL do Firestore apaga eventos com mais de 2 anos


def _expiracao_auditoria():
    from datetime import datetime, timedelta, timezone
    return datetime.now(timezone.utc) + timedelta(days=AUDITORIA_DIAS)


def _datas_em_numero(evento: dict) -> dict:
    """Datas (datetime do Python ou do Firestore) viram segundos desde 1970, que cabem em JSON."""
    return {k: (v.timestamp() if hasattr(v, "timestamp") else v) for k, v in evento.items()}


class RepositorioMemoria:
    def __init__(self):
        self.acessos: dict[str, dict] = {}
        self.usuarios: dict[str, dict] = {}
        self.carteiras: dict[str, dict] = {}
        self.registros: dict[tuple[str, str], dict[str, dict]] = {}
        self.auditoria: list[dict] = []
        self.sistema: dict[str, dict] = {}
        self.cotas: dict[str, int] = {}
        self.tetos_custo: dict[str, int] = {}
        self.limites_taxa: dict[str, dict] = {}
        self.exclusoes: dict[str, dict] = {}
        self._trava = threading.Lock()

    def obter_acesso(self, email):
        return copy.deepcopy(self.acessos.get(email))

    def salvar_acesso(self, email, dados):
        self.acessos[email] = {"email": email, **dados}

    def remover_acesso(self, email):
        self.acessos.pop(email, None)

    def mover_acesso(self, de, para, dados):
        with self._trava:
            if de not in self.acessos:
                return False
            del self.acessos[de]
            self.acessos[para] = copy.deepcopy(dados)
            return True

    def listar_acessos(self):
        return [{**copy.deepcopy(v), "_id": k} for k, v in sorted(self.acessos.items())]

    def salvar_usuario(self, uid, dados):
        self.usuarios[uid] = {**self.usuarios.get(uid, {}), **dados}

    def obter_usuario(self, uid):
        return copy.deepcopy(self.usuarios.get(uid))

    def uid_por_email(self, valor, campo="email"):
        return next((uid for uid, u in sorted(self.usuarios.items()) if u.get(campo) == valor), None)

    def obter_sistema(self, nome):
        return copy.deepcopy(self.sistema.get(nome))

    def criar_sistema_se_faltar(self, nome, dados):
        with self._trava:
            return copy.deepcopy(self.sistema.setdefault(nome, copy.deepcopy(dados)))

    def atualizar_sistema(self, nome, dados):
        with self._trava:
            self.sistema[nome] = {**self.sistema.get(nome, {}), **copy.deepcopy(dados)}

    def consumir_cota(self, chave, custo, limite, expira_em):
        with self._trava:
            usado = self.cotas.get(chave, 0)
            if usado + custo > limite:
                return False
            self.cotas[chave] = usado + custo
            return True

    def consumir_teto_custo(self, chave, custo, limite, expira_em):
        with self._trava:
            usado = self.tetos_custo.get(chave, 0)
            if usado + custo > limite:
                return False
            self.tetos_custo[chave] = usado + custo
            return True

    def consumir_janela(self, chave, custo, limite, janela_s, agora, expira_em):
        balde = int(agora // janela_s)
        frac = (agora % janela_s) / float(janela_s)
        with self._trava:
            doc = self.limites_taxa.get(chave) or {}
            j_ant = doc.get("janela")
            if j_ant == balde:
                atual, anterior = int(doc.get("atual", 0)), int(doc.get("anterior", 0))
            elif j_ant == balde - 1:
                atual, anterior = 0, int(doc.get("atual", 0))
            else:
                atual, anterior = 0, 0
            efetivo = anterior * (1.0 - frac) + atual
            if efetivo + custo > limite:
                return False
            self.limites_taxa[chave] = {"janela": balde, "atual": atual + custo, "anterior": anterior, "expira_em": expira_em}
            return True

    def criar_carteira(self, cid, dados):
        with self._trava:
            if cid in self.carteiras:
                raise ValueError("carteira já existe")
            self.carteiras[cid] = copy.deepcopy(dados)

    def obter_carteira(self, cid):
        c = self.carteiras.get(cid)
        return {**copy.deepcopy(c), "id": cid} if c else None

    def alterar_carteira(self, cid, fn):
        with self._trava:
            atual = self.carteiras.get(cid)
            if atual is None:
                raise KeyError(cid)
            novos = fn({**copy.deepcopy(atual), "id": cid})
            if novos:
                atual.update(copy.deepcopy(novos))
            return {**copy.deepcopy(atual), "id": cid}

    def carteiras_do_usuario(self, uid):
        return [{**copy.deepcopy(c), "id": k} for k, c in self.carteiras.items() if uid in c.get("membros_uids", [])]

    def carteiras_com_convite(self, valor, campo="convites_emails"):
        return [{**copy.deepcopy(c), "id": k} for k, c in self.carteiras.items() if valor in c.get(campo, [])]

    def apagar_carteira(self, cid):
        with self._trava:
            self.carteiras.pop(cid, None)
            for k in [k for k in self.registros if k[0] == cid]:
                self.registros.pop(k)

    def inserir_registros(self, cid, colecao, docs):
        _checar_colecao(colecao)
        alvo = self.registros.setdefault((cid, colecao), {})
        for d in docs:
            alvo[d["id"]] = copy.deepcopy(d)

    def listar_registros(self, cid, colecao):
        _checar_colecao(colecao)
        docs = list(self.registros.get((cid, colecao), {}).values())
        if len(docs) > MAX_REGISTROS:
            raise CarteiraGrandeDemais(colecao)
        return [copy.deepcopy(d) for d in sorted(docs, key=lambda d: (d.get("mes", ""), d["id"]))]

    def pagina_registros(self, cid, colecao, limite, cursor=None):
        _checar_colecao(colecao)
        if limite < 1 or limite > MAX_PAGINA_CLIENTE:
            raise ValueError(f"limite deve ficar entre 1 e {MAX_PAGINA_CLIENTE}")
        docs = sorted(self.registros.get((cid, colecao), {}).values(), key=lambda d: d["id"])
        if cursor is not None:
            docs = [d for d in docs if d["id"] > cursor]
        itens = [copy.deepcopy(d) for d in docs[:limite]]
        proximo = itens[-1]["id"] if len(docs) > limite else None
        return itens, proximo

    def obter_registro(self, cid, colecao, doc_id):
        _checar_colecao(colecao)
        d = self.registros.get((cid, colecao), {}).get(doc_id)
        return copy.deepcopy(d) if d else None

    def apagar_registros(self, cid, colecao, ids):
        _checar_colecao(colecao)
        alvo = self.registros.get((cid, colecao), {})
        n = 0
        for i in ids:
            if alvo.pop(i, None) is not None:
                n += 1
        return n

    def ids_por_importacao(self, cid, colecao, importacao):
        _checar_colecao(colecao)
        return [k for k, d in self.registros.get((cid, colecao), {}).items() if d.get("importacao") == importacao]

    def registrar_auditoria(self, evento):
        # expira_em como objeto de data, igual ao que o Firestore guarda e devolve
        self.auditoria.append({**evento, "em": evento.get("em", time.time()), "expira_em": _expiracao_auditoria()})

    def listar_auditoria(self, cid, limite=100):
        return [_datas_em_numero(e) for e in reversed(self.auditoria) if e.get("carteira") == cid][:limite]

    def registrar_exclusao(self, cid, dados):
        with self._trava:
            self.exclusoes[cid] = {**copy.deepcopy(dados), "id": cid}

    def obter_exclusao(self, cid):
        with self._trava:
            d = self.exclusoes.get(cid)
            return copy.deepcopy(d) if d else None

    def listar_exclusoes(self, limite=1000):
        with self._trava:
            return [copy.deepcopy(v) for _, v in sorted(self.exclusoes.items())][:limite]

    def verificar_saude(self) -> bool:
        return True


class RepositorioFirestore:
    def __init__(self, projeto: str):
        import firebase_admin
        from firebase_admin import firestore

        if not firebase_admin._apps:
            firebase_admin.initialize_app(options={"projectId": projeto})
        self._fs = firestore
        self.db = firestore.client()

    # acessos e usuários --------------------------------------------------
    def obter_acesso(self, email):
        s = self.db.collection("acessos").document(email).get()
        return s.to_dict() if s.exists else None

    def salvar_acesso(self, email, dados):
        self.db.collection("acessos").document(email).set({"email": email, **dados})

    def remover_acesso(self, email):
        self.db.collection("acessos").document(email).delete()

    def mover_acesso(self, de, para, dados):
        """Só grava o novo se o antigo ainda existir, na mesma transação que o apaga: uma revogação
        feita no meio não é desfeita pela migração."""
        antigo, novo = self.db.collection("acessos").document(de), self.db.collection("acessos").document(para)
        transacao = self.db.transaction()

        @self._fs.transactional
        def _rodar(t):
            if not antigo.get(transaction=t).exists:
                return False
            t.set(novo, dados)
            t.delete(antigo)
            return True
        return _rodar(transacao)

    def listar_acessos(self):
        return [{**d.to_dict(), "_id": d.id} for d in self.db.collection("acessos").limit(500).stream()]

    def salvar_usuario(self, uid, dados):
        self.db.collection("usuarios").document(uid).set(dados, merge=True)

    def obter_usuario(self, uid):
        s = self.db.collection("usuarios").document(uid).get()
        return s.to_dict() if s.exists else None

    def uid_por_email(self, valor, campo="email"):
        q = self.db.collection("usuarios").where(filter=self._fs.FieldFilter(campo, "==", valor)).limit(1)
        return next((d.id for d in q.stream()), None)

    def obter_sistema(self, nome):
        s = self.db.collection("sistema").document(nome).get()
        return s.to_dict() if s.exists else None

    def criar_sistema_se_faltar(self, nome, dados):
        ref = self.db.collection("sistema").document(nome)
        from google.api_core.exceptions import AlreadyExists
        try:
            ref.create(dados)
        except AlreadyExists:  # outra instância criou antes; vale a dela
            pass
        return ref.get().to_dict()

    def atualizar_sistema(self, nome, dados):
        self.db.collection("sistema").document(nome).set(dados, merge=True)

    def consumir_cota(self, chave, custo, limite, expira_em):
        return self._consumir_contador("cotas", chave, custo, limite, expira_em)

    def consumir_teto_custo(self, chave, custo, limite, expira_em):
        return self._consumir_contador("tetos_custo", chave, custo, limite, expira_em)

    def _consumir_contador(self, colecao, chave, custo, limite, expira_em):
        from datetime import datetime, timezone
        ref = self.db.collection(colecao).document(chave)
        transacao = self.db.transaction()

        @self._fs.transactional
        def _rodar(t):
            s = ref.get(transaction=t)
            usado = (s.to_dict() or {}).get("usado", 0) if s.exists else 0
            if usado + custo > limite:
                return False
            # expira_em: a política de TTL do Firestore apaga contadores vencidos depois
            t.set(ref, {"usado": usado + custo, "expira_em": datetime.fromtimestamp(expira_em, timezone.utc)})
            return True
        return _rodar(transacao)

    def consumir_janela(self, chave, custo, limite, janela_s, agora, expira_em):
        """V2-07: contador deslizante de dois baldes em transação no Firestore (TTL automático)."""
        from datetime import datetime, timezone
        ref = self.db.collection("limites_taxa").document(chave)
        balde = int(agora // janela_s)
        frac = (agora % janela_s) / float(janela_s)
        transacao = self.db.transaction()

        @self._fs.transactional
        def _rodar(t):
            s = ref.get(transaction=t)
            doc = (s.to_dict() or {}) if s.exists else {}
            j_ant = doc.get("janela")
            if j_ant == balde:
                atual, anterior = int(doc.get("atual", 0)), int(doc.get("anterior", 0))
            elif j_ant == balde - 1:
                atual, anterior = 0, int(doc.get("atual", 0))
            else:
                atual, anterior = 0, 0
            efetivo = anterior * (1.0 - frac) + atual
            if efetivo + custo > limite:
                return False
            t.set(ref, {"janela": balde, "atual": atual + custo, "anterior": anterior,
                        "expira_em": datetime.fromtimestamp(expira_em, timezone.utc)})
            return True
        return _rodar(transacao)

    # carteiras -----------------------------------------------------------
    def _ref(self, cid):
        return self.db.collection("carteiras").document(cid)

    def criar_carteira(self, cid, dados):
        self._ref(cid).create(dados)  # falha se já existir

    def obter_carteira(self, cid):
        s = self._ref(cid).get()
        return {**s.to_dict(), "id": cid} if s.exists else None

    def alterar_carteira(self, cid, fn):
        ref = self._ref(cid)
        transacao = self.db.transaction()

        @self._fs.transactional
        def _rodar(t):
            s = ref.get(transaction=t)
            if not s.exists:
                raise KeyError(cid)
            atual = {**s.to_dict(), "id": cid}
            novos = fn(dict(atual))
            if novos:
                t.update(ref, novos)
                atual.update(novos)
            return atual

        return _rodar(transacao)

    def carteiras_do_usuario(self, uid):
        q = self.db.collection("carteiras").where(filter=self._fs.FieldFilter("membros_uids", "array_contains", uid))
        return [{**d.to_dict(), "id": d.id} for d in q.limit(50).stream()]

    def carteiras_com_convite(self, valor, campo="convites_emails"):
        q = self.db.collection("carteiras").where(filter=self._fs.FieldFilter(campo, "array_contains", valor))
        return [{**d.to_dict(), "id": d.id} for d in q.limit(50).stream()]

    def apagar_carteira(self, cid):
        ref = self._ref(cid)
        # 1) some a chave de dados se o documento existir (o resto vira ilegível);
        # 2) apaga as subcoleções (inclusive órfãs em reconciliação pós-restore);
        # 3) apaga o documento da carteira.
        if ref.get().exists:
            ref.update({"dek_cifrada": self._fs.DELETE_FIELD})
        for col in COLECOES:
            while True:
                docs = list(ref.collection(col).limit(LOTE).stream())
                if not docs:
                    break
                lote = self.db.batch()
                for d in docs:
                    lote.delete(d.reference)
                lote.commit()
        ref.delete()

    # registros -----------------------------------------------------------
    def inserir_registros(self, cid, colecao, docs):
        _checar_colecao(colecao)
        col = self._ref(cid).collection(colecao)
        for i in range(0, len(docs), LOTE):
            lote = self.db.batch()
            for d in docs[i:i + LOTE]:
                lote.set(col.document(d["id"]), d)
            lote.commit()

    def listar_registros(self, cid, colecao):
        """Lê a coleção inteira em páginas ordenadas pelo id, cada uma continuando depois da última."""
        _checar_colecao(colecao)
        base = self._ref(cid).collection(colecao).order_by("__name__")
        out, ultimo = [], None
        while True:
            q = base.limit(PAGINA) if ultimo is None else base.start_after(ultimo).limit(PAGINA)
            pagina = list(q.stream())
            out.extend(d.to_dict() for d in pagina)
            if len(out) > MAX_REGISTROS:
                raise CarteiraGrandeDemais(colecao)
            if len(pagina) < PAGINA:
                return out
            ultimo = pagina[-1]

    def pagina_registros(self, cid, colecao, limite, cursor=None):
        """Lê uma página determinística ordenada por __name__, continuando após `cursor` mesmo se o doc sumiu."""
        _checar_colecao(colecao)
        if limite < 1 or limite > MAX_PAGINA_CLIENTE:
            raise ValueError(f"limite deve ficar entre 1 e {MAX_PAGINA_CLIENTE}")
        col = self._ref(cid).collection(colecao)
        q = col.order_by("__name__")
        if cursor is not None:
            alvo = col.document(cursor) if hasattr(col, "document") else cursor
            q = q.start_after({"__name__": alvo})
        pagina = list(q.limit(limite + 1).stream())
        tem_mais = len(pagina) > limite
        recorte = pagina[:limite]
        itens = [d.to_dict() for d in recorte]
        proximo = recorte[-1].id if tem_mais else None
        return itens, proximo

    def obter_registro(self, cid, colecao, doc_id):
        _checar_colecao(colecao)
        s = self._ref(cid).collection(colecao).document(doc_id).get()
        return s.to_dict() if s.exists else None

    def apagar_registros(self, cid, colecao, ids):
        _checar_colecao(colecao)
        col = self._ref(cid).collection(colecao)
        for i in range(0, len(ids), LOTE):
            lote = self.db.batch()
            for doc_id in ids[i:i + LOTE]:
                lote.delete(col.document(doc_id))
            lote.commit()
        return len(ids)

    def ids_por_importacao(self, cid, colecao, importacao):
        _checar_colecao(colecao)
        q = self._ref(cid).collection(colecao).where(filter=self._fs.FieldFilter("importacao", "==", importacao))
        return [d.id for d in q.select([]).stream()]

    # auditoria -----------------------------------------------------------
    def registrar_auditoria(self, evento):
        # expira_em: política de TTL do Firestore apaga eventos com mais de 2 anos
        self.db.collection("auditoria").add({**evento, "em": self._fs.SERVER_TIMESTAMP,
                                             "expira_em": _expiracao_auditoria()})

    def listar_auditoria(self, cid, limite=100):
        q = (self.db.collection("auditoria")
             .where(filter=self._fs.FieldFilter("carteira", "==", cid))
             .order_by("em", direction=self._fs.Query.DESCENDING).limit(limite))
        return [_datas_em_numero(d.to_dict()) for d in q.stream()]

    # lápides anti-ressurreição (V2-06) -----------------------------------
    def registrar_exclusao(self, cid, dados):
        from datetime import datetime, timezone
        doc = {**dados, "id": cid}
        if "retencao_ate" in doc and isinstance(doc["retencao_ate"], (int, float)):
            doc["expira_em"] = datetime.fromtimestamp(doc["retencao_ate"], timezone.utc)
        self.db.collection("exclusoes").document(cid).set(doc, merge=True)

    def obter_exclusao(self, cid):
        s = self.db.collection("exclusoes").document(cid).get()
        return _datas_em_numero(s.to_dict()) if s.exists else None

    def listar_exclusoes(self, limite=1000):
        return [_datas_em_numero({**d.to_dict(), "id": d.id})
                for d in self.db.collection("exclusoes").limit(limite).stream()]

    def verificar_saude(self) -> bool:
        """Leitura leve de prontidão num documento de sistema (não toca dados financeiros)."""
        self.db.collection("sistema").document("saude").get()
        return True
