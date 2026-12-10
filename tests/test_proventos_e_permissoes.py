"""Itens 1.6 a 1.10 do plano V2: JCP pela data, dividendos acima de R$ 50 mil, provento confirmado,
meta já atingida e exportação só do dono (M07, M08, M09, M15 e S10 do Plano Diretor V2)."""
import os
import sys
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "api", "calculos"))
import consultor as A  # noqa: E402
from conftest import token  # noqa: E402
from test_auditoria_qa import DONO, HASH_A, nova_carteira  # noqa: E402

HOJE = date(2026, 12, 10)


def prov(tipo, pagamento, valor=1.0, qtd=1000, ticker="ITUB4", **extra):
    return {"ticker": ticker, "tipo": tipo, "data_pagamento": pagamento, "valor_por_cota": valor, "qtd": qtd, **extra}


def item(agenda, pagamento):
    return next(i for i in agenda["itens"] if i["data_pagamento"] == pagamento)


# --- 1.6 JCP: 15% até 2025, 17,5% a partir de 2026 -------------------------------------------
def test_jcp_usa_a_aliquota_da_data_do_pagamento():
    ag = A.agenda_pagamentos([prov("jcp", "2025-12-30"), prov("jcp", "2026-01-02")], hoje=HOJE)
    assert item(ag, "2025-12-30")["liquido"] == 850.00
    assert item(ag, "2026-01-02")["liquido"] == 825.00


# --- 1.7 dividendos acima de R$ 50 mil no mês, da mesma empresa ------------------------------
def test_dividendos_acima_de_50_mil_descontam_10_por_cento_no_liquido():
    ag = A.agenda_pagamentos([prov("dividendo", "2026-05-10", valor=40, qtd=1000),
                              prov("dividendo", "2026-05-25", valor=20, qtd=1000)], hoje=HOJE)
    assert item(ag, "2026-05-10")["liquido"] == 36_000.00
    assert item(ag, "2026-05-25")["liquido"] == 18_000.00
    assert ag["por_mes"]["2026-05"]["liquido"] == 54_000.00
    assert ag["alertas"] and "descontad" in ag["alertas"][0]


def test_dividendos_ate_50_mil_e_de_empresas_diferentes_nao_retem():
    ag = A.agenda_pagamentos([prov("dividendo", "2026-05-10", valor=50, qtd=1000),
                              prov("dividendo", "2026-05-12", valor=40, qtd=1000, ticker="PETR4")], hoje=HOJE)
    assert ag["por_mes"]["2026-05"]["liquido"] == 90_000.00
    assert not ag["alertas"]


def test_dividendos_de_2025_nao_tem_retencao():
    ag = A.agenda_pagamentos([prov("dividendo", "2025-05-10", valor=60, qtd=1000)], hoje=HOJE)
    assert ag["por_mes"]["2025-05"]["liquido"] == 60_000.00


# --- 1.8 provento só é "recebido" quando confirmado ------------------------------------------
def test_data_passada_sem_confirmacao_fica_a_confirmar():
    ag = A.agenda_pagamentos([prov("dividendo", "2026-11-10"),
                              prov("dividendo", "2026-11-11", confirmado=True),
                              prov("dividendo", "2026-12-20")], hoje=HOJE)
    assert item(ag, "2026-11-10")["status"] == "a confirmar"
    assert item(ag, "2026-11-11")["status"] == "recebido"
    assert item(ag, "2026-12-20")["status"] == "a receber"


def test_extrato_de_movimentacao_da_b3_ja_vem_confirmado():
    from importadores.formatos import b3_movimentacao
    linhas = [["Entrada/Saída", "Data", "Movimentação", "Produto", "Instituição", "Quantidade", "Preço unitário", "Valor da Operação"],
              ["Credito", "10/11/2026", "Dividendo", "ITUB4 - ITAU UNIBANCO", "CORRETORA X", "100", "0,50", "50,00"]]
    r = b3_movimentacao(linhas)
    assert r["registros"][0]["confirmado"] is True


def test_painel_separa_recebido_de_a_confirmar(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/importacoes", DONO,
                            {"nome_arquivo": "p.csv", "hash": HASH_A, "formato": "modelo", "movimentacoes": [],
                             "proventos": [prov("rendimento_fii", "2026-11-10", ticker="HGLG11", qtd=10),
                                           prov("rendimento_fii", "2026-11-12", ticker="HGLG11", qtd=10, confirmado=True)]})
    assert s == 201, j
    p = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)[1]["proventos"]
    assert p["recebido_12m"] == 10.0
    assert [x["data_pagamento"] for x in p["a_confirmar"]] == ["2026-11-10"]
    # "Recebi": a edição marca como confirmado
    regs = cli.chamar("GET", f"/api/carteiras/{cid}/registros/proventos", DONO)[1]
    alvo = next(r for r in regs if r["data_pagamento"] == "2026-11-10")
    corpo = {k: alvo[k] for k in ("ticker", "tipo", "data_pagamento", "valor_por_cota", "qtd")} | {"confirmado": True}
    assert cli.chamar("PATCH", f"/api/carteiras/{cid}/registros/proventos/{alvo['id']}", DONO, corpo)[0] == 200
    p = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)[1]["proventos"]
    assert p["recebido_12m"] == 20.0 and p["a_confirmar"] == []


# --- 1.9 meta já atingida --------------------------------------------------------------------
def test_meta_ja_atingida_pede_aporte_zero():
    assert A.aporte_necessario(10_000, 12_000, 0.12, 12) == 0.0


def test_calculadora_de_meta_avisa_que_ja_atinge(ambiente):
    cli, *_ = ambiente
    s, j, _, _ = cli.chamar("POST", "/api/calculadoras/meta", DONO,
                            {"meta": 10_000, "inicial": 12_000, "taxa_aa": 12, "meses": 12})
    assert s == 200, j
    assert j["Aporte mensal necessário"] == 0
    assert "já" in j["Situação"]


# --- 1.10 exportar é só do dono --------------------------------------------------------------
def test_editor_nao_exporta(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "editora@exemplo.com", "papel": "editor"})[0] == 201
    editora = token("u2", "editora@exemplo.com")
    assert cli.chamar("GET", "/api/eu", editora)[0] == 200  # aceita o convite
    s, j, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/exportar?formato=json", editora)
    assert s == 403, j
    assert cli.chamar("GET", f"/api/carteiras/{cid}/exportar?formato=json", DONO)[0] == 200


def test_confirmar_em_lote_os_pagamentos_ate_uma_data(ambiente):
    """Carteiras antigas: os proventos já gravados não têm a marca; um clique confirma tudo até a data."""
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    provs = [prov("rendimento_fii", d, ticker="HGLG11", qtd=10) for d in ("2026-10-10", "2026-11-10", "2026-12-20")]
    assert cli.chamar("POST", f"/api/carteiras/{cid}/importacoes", DONO,
                      {"nome_arquivo": "p.csv", "hash": HASH_A, "formato": "modelo", "movimentacoes": [],
                       "proventos": provs})[0] == 201
    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/proventos/confirmar", DONO, {"ate": "2026-11-30"})
    assert s == 200 and j["confirmados"] == 2, j
    regs = cli.chamar("GET", f"/api/carteiras/{cid}/registros/proventos", DONO)[1]
    assert sorted(r["data_pagamento"] for r in regs if r.get("confirmado")) == ["2026-10-10", "2026-11-10"]
    # repetir não confirma de novo
    assert cli.chamar("POST", f"/api/carteiras/{cid}/proventos/confirmar", DONO, {"ate": "2026-11-30"})[1]["confirmados"] == 0


def test_leitor_nao_confirma_proventos(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "leitora@exemplo.com", "papel": "leitor"})[0] == 201
    leitora = token("u2", "leitora@exemplo.com")
    assert cli.chamar("GET", "/api/eu", leitora)[0] == 200
    assert cli.chamar("POST", f"/api/carteiras/{cid}/proventos/confirmar", leitora, {"ate": "2026-11-30"})[0] == 403
