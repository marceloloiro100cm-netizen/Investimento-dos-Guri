"""V2-28: exportação como job protegido (cifrado, reautenticação, expiração e contagens)."""
import hashlib
import json

from conftest import ADMIN, token
from test_auditoria_qa import DONO, nova_carteira


def _popular(cli, cid):
    s, *_ = cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, {
        "data": "2026-01-10", "ticker": "ABCD3", "classe": "acao", "tipo": "C", "qtd": 10, "preco": 25.0,
    })
    assert s == 201
    s, *_ = cli.chamar("POST", f"/api/carteiras/{cid}/registros/proventos", DONO, {
        "ticker": "ABCD3", "tipo": "dividendo", "data_pagamento": "2026-02-15", "valor_por_cota": 0.5, "qtd": 10,
    })
    assert s == 201


def test_job_exportacao_cifrado_com_contagens_sha256_e_download(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    _popular(cli, cid)

    s, job, *_ = cli.chamar("POST", f"/api/carteiras/{cid}/exportacoes", DONO, {"formato": "json"})
    assert s == 201
    assert job["status"] == "pronto"
    assert job["contagens"]["movimentacoes"] == 1
    assert job["contagens"]["proventos"] == 1
    assert job["expira_em"] > job["criado_em"]

    # Armazenado cifrado no repositório (sem ticker em claro).
    bruto = repo.obter_registro(cid, "exportacoes", job["id"])
    assert bruto is not None and "ABCD3" not in str(bruto["dados"])

    # Listagem mostra o job sem vazar o conteúdo.
    s, lista, *_ = cli.chamar("GET", f"/api/carteiras/{cid}/exportacoes", DONO)
    assert s == 200 and len(lista) == 1 and "conteudo" not in lista[0]

    # Download devolve o JSON exato com contagens e SHA-256 conferido.
    s, _, cab, corpo = cli.chamar("GET", f"/api/carteiras/{cid}/exportacoes/{job['id']}", DONO)
    assert s == 200
    assert cab.get("x-guri-sha256") == job["sha256"]
    assert hashlib.sha256(corpo).hexdigest() == job["sha256"]
    dados = json.loads(corpo.decode("utf-8"))
    assert dados["contagens"]["movimentacoes"] == 1 and dados["contagens"]["proventos"] == 1

    # CSV também inclui seção de contagens.
    s, job_csv, *_ = cli.chamar("POST", f"/api/carteiras/{cid}/exportacoes", DONO, {"formato": "csv"})
    assert s == 201
    s, _, _, corpo_csv = cli.chamar("GET", f"/api/carteiras/{cid}/exportacoes/{job_csv['id']}", DONO)
    assert s == 200 and "# contagens" in corpo_csv.decode("utf-8")


def test_job_expirado_responde_410_e_remove_artefato(ambiente, monkeypatch):
    import servicos as S

    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    _popular(cli, cid)

    s, job, *_ = cli.chamar("POST", f"/api/carteiras/{cid}/exportacoes", DONO, {"formato": "json"})
    assert s == 201

    futuro = job["expira_em"] + 5
    monkeypatch.setattr(S.time, "time", lambda: futuro)
    tok_recente = f"u1|{ADMIN}|{int(futuro - 5)}|google.com|1"
    s, j, *_ = cli.chamar("GET", f"/api/carteiras/{cid}/exportacoes/{job['id']}", tok_recente)
    assert s == 410 and j["codigo"] == "expirada"
    assert repo.obter_registro(cid, "exportacoes", job["id"]) is None


def test_job_exige_reautenticacao_dono_e_isolamento_por_usuario(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    _popular(cli, cid)

    # Login antigo (> 10 min) pede reautenticação.
    velho = token("u1", ADMIN, idade_s=3600)
    s, j, *_ = cli.chamar("POST", f"/api/carteiras/{cid}/exportacoes", velho, {"formato": "json"})
    assert s == 401 and j["codigo"] == "reautenticar"

    # Cria job com dono u1.
    s, job, *_ = cli.chamar("POST", f"/api/carteiras/{cid}/exportacoes", DONO, {"formato": "json"})
    assert s == 201

    # Segundo dono não baixa o job gerado por u1.
    outro = token("u2", "outro@exemplo.com")
    cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "outro@exemplo.com", "papel": "dono"})
    cli.chamar("GET", "/api/eu", outro)
    s, *_ = cli.chamar("GET", f"/api/carteiras/{cid}/exportacoes/{job['id']}", outro)
    assert s == 403

    # Editor não cria nem lista exportações.
    ed = token("u3", "editor@exemplo.com")
    cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "editor@exemplo.com", "papel": "editor"})
    cli.chamar("GET", "/api/eu", ed)
    assert cli.chamar("POST", f"/api/carteiras/{cid}/exportacoes", ed, {"formato": "json"})[0] == 403
    assert cli.chamar("GET", f"/api/carteiras/{cid}/exportacoes", ed)[0] == 403

    # Dono criador pode revogar o job manualmente.
    assert cli.chamar("DELETE", f"/api/carteiras/{cid}/exportacoes/{job['id']}", DONO)[0] == 200
    assert repo.obter_registro(cid, "exportacoes", job["id"]) is None
