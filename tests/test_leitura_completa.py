"""A carteira é lida inteira, em páginas, sem o corte silencioso em 20 mil registros (Plano Diretor V2, M04).

Antes, uma importação aceitava 50 mil linhas, mas a leitura parava em 20 mil sem avisar: impostos,
posições e exportação saíam calculados com parte dos dados. Passar do teto agora dá erro claro."""
import pytest

import repositorio as R
from test_auditoria_qa import DONO, HASH_A, HASH_B, importar, mov, nova_carteira


def doc(i, mes="2026-01"):
    return {"id": f"{i:024x}", "mes": mes, "importacao": None, "dados": f"d{i}"}


def test_memoria_devolve_mais_de_20_mil():
    repo = R.RepositorioMemoria()
    repo.inserir_registros("c1", "movimentacoes", [doc(i) for i in range(20_001)])
    assert len(repo.listar_registros("c1", "movimentacoes")) == 20_001


# --- Firestore: só o encadeamento de consultas que a leitura usa ------------------------------
class Foto:
    def __init__(self, id_, dados):
        self.id, self._dados = id_, dados

    def to_dict(self):
        return dict(self._dados)


class Consulta:
    def __init__(self, docs, depois=None, limite=None):
        self.docs, self.depois, self.limite = docs, depois, limite

    def order_by(self, campo):
        assert campo == "__name__"
        return Consulta(sorted(self.docs, key=lambda f: f.id))

    def limit(self, n):
        return Consulta(self.docs, self.depois, n)

    def start_after(self, foto):
        if isinstance(foto, dict):
            alvo = foto["__name__"]
            chave = alvo.id if hasattr(alvo, "id") else alvo
        elif isinstance(foto, (list, tuple)):
            alvo = foto[0]
            chave = alvo.id if hasattr(alvo, "id") else alvo
        else:
            chave = foto.id
        return Consulta(self.docs, chave, self.limite)

    def stream(self):
        docs = [f for f in self.docs if self.depois is None or f.id > self.depois]
        return iter(docs[: self.limite] if self.limite else docs)


class BancoRegistros:
    def __init__(self, docs):
        self.docs = docs

    def document(self, _id):
        return self

    def collection(self, nome):
        return Consulta([Foto(d["id"], d) for d in self.docs]) if nome == "movimentacoes" else self


def firestore_falso(docs):
    repo = object.__new__(R.RepositorioFirestore)
    repo.db = BancoRegistros(docs)
    return repo


def test_firestore_le_todas_as_paginas_sem_repetir():
    docs = [doc(i) for i in range(2 * R.PAGINA + 345)]
    lidos = firestore_falso(docs).listar_registros("c1", "movimentacoes")
    assert len(lidos) == len(docs)
    assert len({d["id"] for d in lidos}) == len(docs)


def test_firestore_pagina_exata_termina():
    lidos = firestore_falso([doc(i) for i in range(R.PAGINA)]).listar_registros("c1", "movimentacoes")
    assert len(lidos) == R.PAGINA


def test_passar_do_teto_da_erro_em_vez_de_cortar(monkeypatch):
    monkeypatch.setattr(R, "MAX_REGISTROS", 10)
    repo = R.RepositorioMemoria()
    repo.inserir_registros("c1", "movimentacoes", [doc(i) for i in range(11)])
    with pytest.raises(R.CarteiraGrandeDemais):
        repo.listar_registros("c1", "movimentacoes")
    with pytest.raises(R.CarteiraGrandeDemais):
        firestore_falso([doc(i) for i in range(11)]).listar_registros("c1", "movimentacoes")


# --- ponta a ponta: o painel soma tudo -------------------------------------------------------
def test_painel_conta_os_20_001_lancamentos(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    s, j, _, _ = importar(cli, cid, HASH_A, [mov("2026-01-05", qtd=1, preco=10)] * 20_001)
    assert s == 201 and j["movimentacoes"] == 20_001
    s, p, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s == 200
    assert p["contagem"]["movimentacoes"] == 20_001
    assert next(x for x in p["posicoes"] if x["ticker"] == "PETR4")["qtd"] == 20_001


def test_importacao_que_passaria_do_teto_e_recusada_sem_gravar(ambiente, monkeypatch):
    cli, repo, *_ = ambiente
    monkeypatch.setattr(R, "MAX_REGISTROS", 5)
    cid = nova_carteira(cli)
    assert importar(cli, cid, HASH_A, [mov("2026-01-05", qtd=i + 1) for i in range(4)])[0] == 201
    s, j, _, _ = importar(cli, cid, HASH_B, [mov("2026-02-05", qtd=i + 1) for i in range(2)])
    assert s == 422 and "limite" in j["erro"]
    assert len(repo.listar_registros(cid, "movimentacoes")) == 4
