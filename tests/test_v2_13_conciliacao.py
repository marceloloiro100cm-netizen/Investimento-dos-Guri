"""V2-13: conciliação B3 x corretora, checkpoints determinísticos, rejeitados persistidos e filtro 'Opções'."""
from conftest import ADMIN, token
from importadores import formatos as F

DONO = token("u1", ADMIN)
HASH_B3 = "1" * 64
HASH_NOTA = "2" * 64


def test_f13_rej_01_opcoes_plural_e_linha_incompleta_geram_rejeitados_estruturados():
    linhas = [
        ["Data do Negócio", "Tipo de Movimentação", "Mercado", "Código de Negociação", "Quantidade", "Preço", "Valor"],
        ["10/03/2026", "Compra", "Mercado à Vista", "FICT3", "100", "20,00", "2000,00"],
        ["10/03/2026", "Compra", "Mercado de Opções", "FICTA20", "100", "1,50", "150,00"],
        ["10/03/2026", "Compra", "Mercado à Vista", "FICT4", "", "15,00", "0,00"],
    ]
    res = F.b3_negociacao(linhas)
    assert len(res["registros"]) == 1
    assert res["registros"][0]["ticker"] == "FICT3"
    assert len(res["revisar"]) == 1
    assert any("opções" in a.lower() for a in res["avisos"])
    assert len(res["rejeitados"]) == 2
    codigos = {r["motivo_codigo"] for r in res["rejeitados"]}
    assert codigos == {"derivativo_fora_escopo", "dados_incompletos"}
    for rej in res["rejeitados"]:
        assert {"linha", "motivo_codigo", "mensagem", "acao_sugerida"} <= set(rej)


def test_f13_conc_01_e_chk_01_conciliacao_b3_nota_checkpoints_e_reprocesso(ambiente):
    cli, *_ = ambiente
    cid = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "Conciliação"})[1]["id"]

    mov_b3 = {
        "data": "2026-03-10", "ticker": "FICT3", "classe": "acao", "tipo": "C",
        "qtd": 100, "preco": 20.0, "custos": 0.0, "day_trade": 0,
        "titular_id": "TIT_FICT_A", "corretora": "CORR_FICT_A",
    }
    rejeitado = {
        "linha": 4, "motivo_codigo": "dados_incompletos",
        "mensagem": "linha 4: quantidade ausente", "acao_sugerida": "Conferir extrato original.",
    }
    s1, r1, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/importacoes", DONO, {
        "nome_arquivo": "b3_negociacao.xlsx", "hash": HASH_B3, "formato": "b3_negociacao",
        "movimentacoes": [mov_b3], "rejeitados": [rejeitado],
    })
    assert s1 == 201 and r1["movimentacoes"] == 1 and r1["rejeitados"] == 1
    assert "reservada" in r1["checkpoints"] and "concluida" in r1["checkpoints"]

    # Nota SINACOR do mesmo negócio com custos R$ 4,35 concilia sem duplicar (F13-CONC-01)
    mov_nota = {**mov_b3, "custos": 4.35}
    s2, r2, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/importacoes", DONO, {
        "nome_arquivo": "nota_sinacor.pdf", "hash": HASH_NOTA, "formato": "nota_corretagem",
        "movimentacoes": [mov_nota],
    })
    assert s2 == 201 and r2["movimentacoes"] == 0 and r2["repetidos"]["movimentacoes"] == 1
    assert r2["custos_completados"] == 1
    assert "custos_planejados" in r2["checkpoints"]

    regs = cli.chamar("GET", f"/api/carteiras/{cid}/registros/movimentacoes", DONO)[1]
    assert len(regs) == 1 and regs[0]["custos"] == 4.35
    painel = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)[1]
    assert painel["posicoes"][0]["custo_total"] == 2004.35

    # Desfazer a nota devolve custo 0,00 sem perder o lançamento da B3 (F13-CHK-01)
    assert cli.chamar("DELETE", f"/api/carteiras/{cid}/importacoes/{r2['id']}", DONO)[0] == 200
    regs_apos = cli.chamar("GET", f"/api/carteiras/{cid}/registros/movimentacoes", DONO)[1]
    assert len(regs_apos) == 1 and regs_apos[0]["custos"] == 0.0
    painel_apos = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)[1]
    assert painel_apos["posicoes"][0]["custo_total"] == 2000.0

    # Reprocessamento determinístico da nota após desfazer reproduz exatamente o mesmo estado
    s3, r3, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/importacoes", DONO, {
        "nome_arquivo": "nota_sinacor.pdf", "hash": HASH_NOTA, "formato": "nota_corretagem",
        "movimentacoes": [mov_nota],
    })
    assert s3 == 201 and r3["custos_completados"] == 1 and r3["movimentacoes"] == 0

    # Rejeitados e checkpoints ficaram persistidos no histórico cifrado de importações
    imps = cli.chamar("GET", f"/api/carteiras/{cid}/importacoes", DONO)[1]
    lote_b3 = next(i for i in imps if i["hash"] == HASH_B3)
    assert len(lote_b3["rejeitados"]) == 1 and lote_b3["rejeitados"][0]["motivo_codigo"] == "dados_incompletos"
    assert len(lote_b3["checkpoints"]) >= 2
