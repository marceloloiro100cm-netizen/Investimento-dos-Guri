"""Correções da auditoria técnica de dez/2026 (QA-03 a QA-10). O QA-02 está em test_api.py."""
from datetime import date, datetime, timezone

import pytest

from conftest import ADMIN, token

DONO = token("u1", ADMIN)
HASH_A, HASH_B, HASH_C = "a" * 64, "b" * 64, "c" * 64


def nova_carteira(cli, nome="Família"):
    s, j, _, _ = cli.chamar("POST", "/api/carteiras", DONO, {"nome": nome})
    assert s == 201, j
    return j["id"]


def mov(data, ticker="PETR4", tipo="C", qtd=100, preco=34.2, **extra):
    return {"data": data, "ticker": ticker, "classe": "acao", "tipo": tipo, "qtd": qtd, "preco": preco, **extra}


def prov(pagamento, ticker="HGLG11", valor=1.1, qtd=50):
    return {"ticker": ticker, "tipo": "rendimento_fii", "data_pagamento": pagamento, "valor_por_cota": valor, "qtd": qtd}


def importar(cli, cid, hash_, movs=(), provs=(), nome="extrato.xlsx"):
    return cli.chamar("POST", f"/api/carteiras/{cid}/importacoes", DONO,
                      {"nome_arquivo": nome, "hash": hash_, "formato": "b3_negociacao",
                       "movimentacoes": list(movs), "proventos": list(provs)})


def registros(cli, cid, col):
    s, j, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/registros/{col}", DONO)
    assert s == 200, j
    return j


# --- QA-03: extrato acumulado não duplica, e importação é tudo ou nada ----------------------------
def test_extrato_acumulado_da_b3_so_traz_o_que_falta(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    jan_nov = [mov("2026-01-10"), mov("2026-01-10"), mov("2026-05-02", "VALE3", qtd=10, preco=60), mov("2026-11-20", tipo="V", preco=40)]
    s, j, _, _ = importar(cli, cid, HASH_A, jan_nov, [prov("2026-03-14")], nome="jan-nov.xlsx")
    assert s == 201 and j["movimentacoes"] == 4 and j["proventos"] == 1  # duas compras iguais no mesmo dia valem as duas

    jan_dez = jan_nov + [mov("2026-12-03", "ITSA4", qtd=200, preco=10.5)]
    s, j, _, _ = importar(cli, cid, HASH_B, jan_dez, [prov("2026-03-14"), prov("2026-12-14")], nome="jan-dez.xlsx")
    assert s == 201, j
    assert (j["movimentacoes"], j["proventos"]) == (1, 1)
    assert j["repetidos"] == {"movimentacoes": 4, "proventos": 1, "aplicacoes": 0}
    assert len(registros(cli, cid, "movimentacoes")) == 5
    assert len(registros(cli, cid, "proventos")) == 2

    # um terceiro arquivo com três compras iguais naquele dia (a carteira tem duas): entra só uma
    s, j, _, _ = importar(cli, cid, HASH_C, [mov("2026-01-10")] * 3)
    assert (j["movimentacoes"], j["repetidos"]["movimentacoes"]) == (1, 2)

    # o mesmo arquivo de novo continua barrado pelo hash
    s, j, _, _ = importar(cli, cid, HASH_A, jan_nov)
    assert s == 403 and "já foi importado" in j["erro"]


def test_lancamento_manual_igual_ao_do_extrato_nao_duplica(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, mov("2026-02-02", qtd=100.0))[0] == 201
    s, j, _, _ = importar(cli, cid, HASH_A, [mov("2026-02-02", qtd=100, descricao="PETROBRAS PN")])
    assert (j["movimentacoes"], j["repetidos"]["movimentacoes"]) == (0, 1)


def test_falha_no_meio_da_importacao_nao_deixa_registro_orfao(ambiente, monkeypatch):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    original = repo.inserir_registros

    def falha_nos_proventos(c, colecao, docs):
        if colecao == "proventos":
            raise RuntimeError("Firestore caiu")
        return original(c, colecao, docs)

    monkeypatch.setattr(repo, "inserir_registros", falha_nos_proventos)
    s, j, _, _ = importar(cli, cid, HASH_A, [mov("2026-01-10")], [prov("2026-03-14")])
    assert s == 500
    assert registros(cli, cid, "movimentacoes") == []
    assert cli.chamar("GET", f"/api/carteiras/{cid}/importacoes", DONO)[1] == []


def test_importacao_que_nao_conseguiu_se_desfazer_fica_pendente_e_o_desfazer_limpa(ambiente, monkeypatch):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    inserir, apagar = repo.inserir_registros, repo.apagar_registros

    def falha_nos_proventos(c, colecao, docs):
        if colecao == "proventos":
            raise RuntimeError("Firestore caiu")
        return inserir(c, colecao, docs)

    def apagar_tambem_falha(*a, **k):
        raise RuntimeError("Firestore caiu de novo")

    monkeypatch.setattr(repo, "inserir_registros", falha_nos_proventos)
    monkeypatch.setattr(repo, "apagar_registros", apagar_tambem_falha)
    assert importar(cli, cid, HASH_A, [mov("2026-01-10")], [prov("2026-03-14")])[0] == 500
    monkeypatch.setattr(repo, "inserir_registros", inserir)
    monkeypatch.setattr(repo, "apagar_registros", apagar)

    lista = cli.chamar("GET", f"/api/carteiras/{cid}/importacoes", DONO)[1]
    assert len(lista) == 1 and lista[0]["status"] == "pendente"
    assert len(registros(cli, cid, "movimentacoes")) == 1  # o órfão que ficou
    s, j, _, _ = cli.chamar("DELETE", f"/api/carteiras/{cid}/importacoes/{lista[0]['id']}", DONO)
    assert s == 200 and j["apagados"] == 1
    assert registros(cli, cid, "movimentacoes") == []


# --- QA-04: "hoje" é o de Brasília, também às 23h -------------------------------------------------
def test_hoje_e_o_dia_de_brasilia_mesmo_depois_das_21h():
    import fuso

    as_22h30_de_10_dez = datetime(2026, 12, 11, 1, 30, tzinfo=timezone.utc)
    assert fuso.hoje(as_22h30_de_10_dez) == date(2026, 12, 10)
    assert fuso.hoje(datetime(2026, 12, 11, 3, 30, tzinfo=timezone.utc)) == date(2026, 12, 11)


def test_painel_usa_o_dia_de_brasilia(ambiente, monkeypatch):
    import main

    cli, *_ = ambiente
    cid = nova_carteira(cli)
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/proventos", DONO, prov("2026-12-11"))[0] == 201
    monkeypatch.setattr(main, "hoje", lambda: date(2026, 12, 10))  # 22h30 em Brasília, já dia 11 em UTC
    p = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)[1]
    assert [i["status"] for i in p["proventos"]["proximos"]] == ["a receber"]
    monkeypatch.setattr(main, "hoje", lambda: date(2026, 12, 12))
    p = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)[1]
    # passou a data: sai de "a receber" e espera confirmação (M09: data passada não prova que o crédito caiu)
    assert p["proventos"]["proximos"] == [] and [i["status"] for i in p["proventos"]["a_confirmar"]] == ["a confirmar"]


# --- QA-07: backup completo ------------------------------------------------------------------------
def test_backup_leva_planos_e_classes(ambiente):
    import json

    cli, *_ = ambiente
    cid = nova_carteira(cli)
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, mov("2026-01-10"))[0] == 201
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/ativos", DONO, {"classes": {"PETR4": "acao", "HGLG11": "fii"}})[0] == 200
    plano = {"nome": "Mesada da vó", "data": "2026-12-10", "valor": 400000, "prazo_anos": 10, "perfil": "moderado",
             "produtos": {"tesouro_ipca_juros": 40.0, "cdb_liquidez": 60.0}}
    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/registros/planos", DONO, plano)
    assert s == 201, j

    s, _, _, corpo = cli.chamar("GET", f"/api/carteiras/{cid}/exportar?formato=json", DONO)
    b = json.loads(corpo)
    assert s == 200 and b["versao_backup"] == 2
    assert [p["nome"] for p in b["planos"]] == ["Mesada da vó"] and b["planos"][0]["produtos"]["cdb_liquidez"] == 60.0
    assert b["classes"] == {"PETR4": "acao", "HGLG11": "fii"} and len(b["movimentacoes"]) == 1

    s, _, _, corpo = cli.chamar("GET", f"/api/carteiras/{cid}/exportar?formato=csv", DONO)
    texto = corpo.decode()
    assert "# planos" in texto and '""cdb_liquidez"": 60.0' in texto  # JSON dentro da célula, aspas dobradas pelo CSV
    assert "# classes" in texto and "HGLG11;fii" in texto


# --- QA-09: limitador não zera todo mundo ----------------------------------------------------------
def test_limitador_nao_zera_quem_esta_no_limite_quando_enche():
    from seguranca import LimiteExcedido, Limitador

    lim = Limitador(por_minuto=3, max_chaves=4)
    for _ in range(3):
        lim.consumir("abusado", agora=100.0)
    with pytest.raises(LimiteExcedido):
        lim.consumir("abusado", agora=100.0)
    for i in range(10):  # enxurrada de chaves novas no mesmo minuto
        lim.consumir(f"ip{i}", agora=101.0)
        with pytest.raises(LimiteExcedido):
            lim.consumir("abusado", agora=101.0)  # usada agora: nunca é a escolhida para sair
    assert len(lim._hist) <= 4
    lim.consumir("abusado", agora=170.0)  # passou o minuto: volta a poder


def test_limitador_descarta_primeiro_as_chaves_vencidas():
    from seguranca import Limitador

    lim = Limitador(por_minuto=5, max_chaves=3)
    lim.consumir("velha1", agora=0.0)
    lim.consumir("velha2", agora=0.0)
    lim.consumir("ativa", agora=50.0)
    lim.consumir("nova", agora=90.0)  # velha1 e velha2 já saíram da janela
    assert set(lim._hist) == {"ativa", "nova"}


# --- QA-10: editar lançamento sem apagar e recriar -------------------------------------------------
def test_editar_lancamento_mantem_id_e_origem(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    s, j, _, _ = importar(cli, cid, HASH_A, [mov("2026-01-10", preco=34.2)])
    iid = j["id"]
    reg = registros(cli, cid, "movimentacoes")[0]
    rid = reg["id"]
    corrigido = mov("2026-01-10", preco=32.4, custos=4.9)
    s, j, _, _ = cli.chamar("PATCH", f"/api/carteiras/{cid}/registros/movimentacoes/{rid}", DONO, corrigido)
    assert s == 200, j
    depois = registros(cli, cid, "movimentacoes")
    assert len(depois) == 1 and depois[0]["id"] == rid and depois[0]["preco"] == 32.4 and depois[0]["custos"] == 4.9
    assert depois[0]["importacao"] == iid  # desfazer a importação ainda leva o registro editado
    # validação estrita, papel e id forjado
    assert cli.chamar("PATCH", f"/api/carteiras/{cid}/registros/movimentacoes/{rid}", DONO, {**corrigido, "qtd": -1})[0] == 422
    assert cli.chamar("PATCH", f"/api/carteiras/{cid}/registros/movimentacoes/{'f' * 24}", DONO, corrigido)[0] == 404
    assert cli.chamar("PATCH", f"/api/carteiras/{cid}/registros/movimentacoes/../x", DONO, corrigido)[0] in (403, 404)
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "leitora@exemplo.com", "papel": "leitor"})[0] == 201
    leitora = token("u8", "leitora@exemplo.com")
    assert cli.chamar("GET", "/api/eu", leitora)[0] == 200
    assert cli.chamar("PATCH", f"/api/carteiras/{cid}/registros/movimentacoes/{rid}", leitora, corrigido)[0] == 403
