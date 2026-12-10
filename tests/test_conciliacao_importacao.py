"""O mesmo negócio vindo do extrato da B3 (sem custos) e da nota de corretagem (com custos) é um só.

Plano Diretor V2, pacote 13 (importação conciliada). Antes, os custos faziam parte da chave que
reconhece repetidos, e importar as duas fontes dobrava a posição."""
from test_auditoria_qa import DONO, HASH_A, HASH_B, importar, mov, nova_carteira, registros


def importar_nota(cli, cid, hash_, movs):
    return cli.chamar("POST", f"/api/carteiras/{cid}/importacoes", DONO,
                      {"nome_arquivo": "nota.pdf", "hash": hash_, "formato": "nota_corretagem",
                       "movimentacoes": list(movs), "proventos": []})


def test_nota_depois_do_extrato_completa_os_custos_sem_duplicar(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    assert importar(cli, cid, HASH_A, [mov("2026-03-10", custos=0)])[0] == 201

    s, j, _, _ = importar_nota(cli, cid, HASH_B, [mov("2026-03-10", custos=4.35, day_trade=1)])
    assert s == 201, j
    assert (j["movimentacoes"], j["repetidos"]["movimentacoes"], j["custos_completados"]) == (0, 1, 1)
    regs = registros(cli, cid, "movimentacoes")
    assert len(regs) == 1 and regs[0]["custos"] == 4.35


def test_extrato_depois_da_nota_nao_duplica_e_mantem_os_custos(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    assert importar_nota(cli, cid, HASH_A, [mov("2026-03-10", custos=4.35)])[0] == 201

    s, j, _, _ = importar(cli, cid, HASH_B, [mov("2026-03-10", custos=0)])
    assert (j["movimentacoes"], j["repetidos"]["movimentacoes"], j["custos_completados"]) == (0, 1, 0)
    regs = registros(cli, cid, "movimentacoes")
    assert len(regs) == 1 and regs[0]["custos"] == 4.35


def test_desfazer_a_nota_devolve_os_custos_ao_que_eram(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    importar(cli, cid, HASH_A, [mov("2026-03-10", custos=0)])
    _, j, _, _ = importar_nota(cli, cid, HASH_B, [mov("2026-03-10", custos=4.35)])

    s, _, _, _ = cli.chamar("DELETE", f"/api/carteiras/{cid}/importacoes/{j['id']}", DONO)
    assert s == 200
    regs = registros(cli, cid, "movimentacoes")
    assert len(regs) == 1 and regs[0]["custos"] == 0


def test_nota_completa_o_registro_que_esta_sem_custos(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    importar_nota(cli, cid, HASH_A, [mov("2026-03-10", custos=1.5)])
    importar(cli, cid, "c" * 64, [mov("2026-03-10"), mov("2026-03-10")])  # extrato traz a segunda, sem custos
    _, j, _, _ = importar_nota(cli, cid, HASH_B, [mov("2026-03-10", custos=2.0)])
    assert (j["movimentacoes"], j["custos_completados"]) == (0, 1)
    assert sorted(r["custos"] for r in registros(cli, cid, "movimentacoes")) == [1.5, 2.0]


def test_duas_compras_iguais_no_extrato_e_na_nota_continuam_duas(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    importar(cli, cid, HASH_A, [mov("2026-03-10"), mov("2026-03-10")])
    _, j, _, _ = importar_nota(cli, cid, HASH_B, [mov("2026-03-10", custos=2.0), mov("2026-03-10", custos=2.0)])
    assert (j["movimentacoes"], j["custos_completados"]) == (0, 2)
    assert sorted(r["custos"] for r in registros(cli, cid, "movimentacoes")) == [2.0, 2.0]
