"""V2-18: projeção cifrada do painel por versão do livro, invalidação de cache e conciliação integral."""
from datetime import date

from test_auditoria_qa import DONO, nova_carteira


def _incluir_mov(cli, cid, ticker="ABCD3", qtd=10, preco=20.0, data="2026-01-10", tipo="C"):
    s, j, *_ = cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, {
        "data": data, "ticker": ticker, "classe": "acao", "tipo": tipo, "qtd": qtd, "preco": preco,
    })
    assert s == 201
    return j["id"]


def test_projecao_cifrada_reduz_leituras_e_concilia_com_calculo_integral(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    _incluir_mov(cli, cid, ticker="ABCD3", qtd=50, preco=12.5)

    leituras = []
    original = repo.listar_registros

    def contar(c_id, col):
        leituras.append(col)
        return original(c_id, col)

    repo.listar_registros = contar

    s1, p1, h1, _ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s1 == 200
    assert h1.get("x-guri-versao-livro") == str(p1["versao_livro"])
    assert p1["versao_livro"] == 1
    assert len(leituras) == 3  # movimentacoes, proventos, aplicacoes

    # A projeção está cifrada no repositório: sem ticker nem valor em claro.
    doc_bruto = repo.obter_registro(cid, "ativos", "projecao_painel")
    assert doc_bruto is not None
    assert "ABCD3" not in str(doc_bruto["dados"])
    assert "625" not in str(doc_bruto["dados"])

    # Segunda leitura na mesma versão usa a projeção sem varrer coleções do livro.
    leituras.clear()
    s2, p2, h2, _ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s2 == 200
    assert leituras == []
    assert p2 == p1
    assert h2.get("x-guri-versao-livro") == "1"

    # Conciliação integral confirma igualdade exata.
    sv = cli.app.state.servicos
    c = repo.obter_carteira(cid)
    conc = sv.conciliar_painel(c)
    assert conc == {"ok": True, "versao_livro": 1, "diferencas": []}


def test_toda_gravacao_invalida_projecao_e_dois_dispositivos_veem_versao_nova(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    rid = _incluir_mov(cli, cid, ticker="EFGH4", qtd=10, preco=30.0)

    s, p1, *_ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s == 200 and p1["custo_rv"] == 300.0 and p1["versao_livro"] == 1

    # Edição avança versão do livro e invalida projeção.
    s, *_ = cli.chamar("PATCH", f"/api/carteiras/{cid}/registros/movimentacoes/{rid}", DONO, {
        "data": "2026-01-10", "ticker": "EFGH4", "classe": "acao", "tipo": "C", "qtd": 20, "preco": 30.0,
    })
    assert s == 200
    s, p2, *_ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s == 200 and p2["custo_rv"] == 600.0 and p2["versao_livro"] == 2

    # Alterar classe avança versão e aparece imediatamente.
    s, *_ = cli.chamar("PUT", f"/api/carteiras/{cid}/ativos", DONO, {"classes": {"EFGH4": "fii"}})
    assert s == 200
    s, p3, *_ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s == 200 and p3["posicoes"][0]["classe"] == "fii" and p3["versao_livro"] == 3

    # Apagar registro avança versão e zera posição.
    s, *_ = cli.chamar("DELETE", f"/api/carteiras/{cid}/registros/movimentacoes/{rid}", DONO)
    assert s == 200
    s, p4, *_ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    assert s == 200 and p4["custo_rv"] == 0.0 and p4["versao_livro"] == 4


def test_virada_de_data_invalida_projecao_para_recalcular_renda_fixa(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    s, *_ = cli.chamar("POST", f"/api/carteiras/{cid}/registros/aplicacoes", DONO, {
        "nome": "CDB Teste", "emissor": "Banco Exemplo", "tipo": "pre", "taxa_aa": 0.12,
        "valor": 10_000, "inicio": "2026-01-02", "vencimento": "2028-01-02",
    })
    assert s == 201
    sv = cli.app.state.servicos
    c = repo.obter_carteira(cid)
    p_jan = sv.painel(c, hoje=date(2026, 2, 1))
    p_jun = sv.painel(c, hoje=date(2026, 7, 1))
    assert p_jun["valor_rf_hoje"] > p_jan["valor_rf_hoje"]
