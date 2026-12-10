"""Item 2.3 do plano V2 (V2-21 do Plano Diretor): marcar DARF como paga e separar paga, a pagar e vencida."""
import json
from datetime import date

from conftest import token
from test_auditoria_qa import DONO, mov, nova_carteira

HOJE = date(2026, 12, 10)


def carteira_com_dois_darfs(cli, monkeypatch):
    """Venda grande em abril (DARF vencido em maio) e em novembro (DARF a pagar até 31/12)."""
    import main
    monkeypatch.setattr(main, "hoje", lambda: HOJE)
    cid = nova_carteira(cli)
    for corpo in (mov("2026-03-10", qtd=200, preco=10), mov("2026-04-06", tipo="V", qtd=100, preco=300),
                  mov("2026-11-05", tipo="V", qtd=100, preco=300)):
        assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, corpo)[0] == 201
    return cid


def darfs(cli, cid, quem=DONO):
    return {d["mes"]: d for d in cli.chamar("GET", f"/api/carteiras/{cid}/painel", quem)[1]["darfs"]}


def test_sem_marcacao_separa_vencida_de_a_pagar(ambiente, monkeypatch):
    cli, *_ = ambiente
    cid = carteira_com_dois_darfs(cli, monkeypatch)
    d = darfs(cli, cid)
    assert d["2026-04"]["situacao"] == "vencida"
    assert d["2026-11"]["situacao"] == "a pagar"


def test_marcar_paga_e_desfazer(ambiente, monkeypatch):
    cli, *_ = ambiente
    cid = carteira_com_dois_darfs(cli, monkeypatch)
    valor = darfs(cli, cid)["2026-04"]["darf"]
    s, j, _, _ = cli.chamar("PUT", f"/api/carteiras/{cid}/darfs/2026-04", DONO, {"pago_em": "2026-05-20", "valor": valor})
    assert s == 200, j
    d = darfs(cli, cid)["2026-04"]
    assert d["situacao"] == "paga" and d["pago_em"] == "2026-05-20" and d["valor_pago"] == valor
    assert not d.get("valor_diferente")
    assert cli.chamar("DELETE", f"/api/carteiras/{cid}/darfs/2026-04", DONO)[0] == 200
    assert darfs(cli, cid)["2026-04"]["situacao"] == "vencida"


def test_paga_com_valor_diferente_avisa(ambiente, monkeypatch):
    """Lançamento novo depois do pagamento muda o DARF do mês: a marca fica, com aviso de diferença."""
    cli, *_ = ambiente
    cid = carteira_com_dois_darfs(cli, monkeypatch)
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/darfs/2026-04", DONO, {"pago_em": "2026-05-20", "valor": 10})[0] == 200
    d = darfs(cli, cid)["2026-04"]
    assert d["situacao"] == "paga" and d["valor_diferente"] is True


def test_vencida_antiga_continua_na_lista(ambiente, monkeypatch):
    """O painel mostra os 12 últimos DARFs, mas nenhum vencido sem pagamento some da lista."""
    import main
    cli, *_ = ambiente
    monkeypatch.setattr(main, "hoje", lambda: HOJE)
    cid = nova_carteira(cli)
    corpos = [mov("2024-01-10", qtd=1400, preco=10)]
    corpos += [mov(f"{a}-{m:02d}-05", tipo="V", qtd=100, preco=300) for a in (2024, 2025) for m in range(2, 9)]
    for corpo in corpos:
        assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, corpo)[0] == 201
    d = darfs(cli, cid)
    assert len(d) == 14 and "2024-02" in d


def test_mes_invalido_e_leitor(ambiente, monkeypatch):
    cli, *_ = ambiente
    cid = carteira_com_dois_darfs(cli, monkeypatch)
    corpo = {"pago_em": "2026-05-20", "valor": 1}
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/darfs/abril", DONO, corpo)[0] == 422
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/darfs/2026-13", DONO, corpo)[0] == 422
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "leitora@exemplo.com", "papel": "leitor"})[0] == 201
    leitora = token("u2", "leitora@exemplo.com")
    assert cli.chamar("GET", "/api/eu", leitora)[0] == 200
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/darfs/2026-04", leitora, corpo)[0] == 403


def test_backup_leva_os_pagamentos(ambiente, monkeypatch):
    cli, *_ = ambiente
    cid = carteira_com_dois_darfs(cli, monkeypatch)
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/darfs/2026-04", DONO, {"pago_em": "2026-05-20", "valor": 10})[0] == 200
    s, _, _, corpo = cli.chamar("GET", f"/api/carteiras/{cid}/exportar?formato=json", DONO)
    assert s == 200
    assert json.loads(corpo)["darfs_pagos"] == {"2026-04": {"pago_em": "2026-05-20", "valor": 10.0}}
