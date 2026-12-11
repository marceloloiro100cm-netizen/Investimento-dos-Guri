"""UX37: a tela de proventos filtra por ativo e período, então o painel devolve todos os
recebidos dos últimos 24 meses, e não só os 20 últimos."""
from datetime import date, timedelta

from test_auditoria_qa import DONO, HASH_A, nova_carteira
from test_proventos_e_permissoes import prov


def test_painel_devolve_os_recebidos_de_24_meses(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    hoje = date.today()
    # um pagamento confirmado a cada 20 dias, de 3 anos atrás até ontem: mais de 20 dentro de 24 meses
    datas = [(hoje - timedelta(days=d)).isoformat() for d in range(1, 3 * 365, 20)]
    proventos = [prov("dividendo", d, ticker="ITUB4" if k % 2 else "BBAS3", qtd=10, confirmado=True)
                 for k, d in enumerate(datas)]
    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/importacoes", DONO,
                            {"nome_arquivo": "p.csv", "hash": HASH_A, "formato": "modelo", "movimentacoes": [],
                             "proventos": proventos})
    assert s == 201, j
    p = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)[1]["proventos"]
    corte = date(hoje.year - 2, hoje.month, min(hoje.day, 28)).isoformat()
    esperadas = sorted(d for d in datas if d > corte)
    assert len(esperadas) > 20
    assert [x["data_pagamento"] for x in p["recebidos"]] == esperadas
    assert {x["ticker"] for x in p["recebidos"]} == {"ITUB4", "BBAS3"}
    assert all("liquido" in x and "bruto" in x for x in p["recebidos"])
