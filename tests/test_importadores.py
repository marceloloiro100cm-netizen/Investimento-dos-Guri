"""Reconhecimento de formatos de bancos, B3 e notas de corretagem."""
from importadores.formatos import (amostra_para_mapeamento, classe_sugerida, data_iso, interpretar, nota_corretagem,
                                   numero)


def test_numeros_e_datas_brasileiros():
    assert numero("1.234,56") == 1234.56
    assert numero("R$ 10,50") == 10.5
    assert numero("(2,00)") == -2.0
    assert numero("12,5%") == 12.5
    assert numero("1,234.56") == 1234.56
    assert numero("-") is None
    assert data_iso("15/03/2026") == "2026-03-15"
    assert data_iso("2026-03-15 00:00:00") == "2026-03-15"
    assert data_iso("31/02/2026") is None


def test_classe_sugerida():
    assert classe_sugerida("PETR4") == "acao"
    assert classe_sugerida("AAPL34") == "bdr"
    assert classe_sugerida("XPML11", "FII XP MALLS") == "fii"
    assert classe_sugerida("BOVA11", "ISHARES BOVA") == "etf"
    assert classe_sugerida("TAEE11") is None  # unit ou fundo: a pessoa escolhe


def test_b3_movimentacao_proventos_e_eventos():
    linhas = [["Entrada/Saída", "Data", "Movimentação", "Produto", "Instituição", "Quantidade", "Preço unitário", "Valor da Operação"],
              ["Credito", "20/12/2026", "Dividendo", "PETR4 - PETROLEO BRASILEIRO S.A. PETROBRAS", "X", "100", "0,45", "45,00"],
              ["Credito", "02/01/2027", "Juros Sobre Capital Próprio", "ITUB4 - ITAU UNIBANCO", "X", "1000", "0,0294", "29,40"],
              ["Credito", "15/12/2026", "Rendimento", "XPML11 - FII XP MALLS", "X", "50", "0,92", "46,00"],
              ["Credito", "10/05/2026", "Desdobro", "ITSA4 - ITAUSA", "X", "100", "", ""],
              ["Credito", "10/05/2026", "Bonificação em Ativos", "BBAS3 - BRASIL", "X", "5", "", ""],
              ["Credito", "11/05/2026", "Transferência - Liquidação", "PETR4 - PETROLEO", "X", "100", "38", "3800"]]
    r = interpretar("csv", {"linhas": linhas})
    assert r["formato"] == "b3_movimentacao" and r["destino"] == "misto"
    assert [p["tipo"] for p in r["proventos"]] == ["dividendo", "jcp", "rendimento_fii"]
    assert r["proventos"][0]["valor_por_cota"] == 0.45
    desd = next(m for m in r["movimentacoes"] if m["ticker"] == "ITSA4")
    assert desd["tipo"] == "B" and desd["preco"] == 0.0
    assert any("BBAS3" in x for x in r["revisar"])
    assert any("transferencia" in a for a in r["avisos"])
    assert any("JCP" in a for a in r["avisos"])


def test_modelos_do_app_movimentacoes_e_aplicacoes():
    r = interpretar("csv", {"linhas": [["data", "ticker", "classe", "tipo", "qtd", "preco", "custos", "day_trade"],
                                       ["2026-01-10", "PETR4", "acao", "C", "200", "38.00", "0", "0"]]})
    assert r["formato"] == "modelo_movimentacoes" and r["registros"][0]["qtd"] == 200
    r = interpretar("csv", {"linhas": [["nome", "emissor", "tipo", "pct_cdi", "taxa_aa", "valor", "inicio", "vencimento", "isento"],
                                       ["CDB", "Banco X", "pre", "", "12,5", "10000", "02/01/2026", "02/01/2028", "nao"]]})
    assert r["formato"] == "modelo_aplicacoes" and r["registros"][0]["taxa_aa"] == 0.125


def test_desconhecido_pede_mapeamento_sem_colunas_sensiveis():
    linhas = [["Extrato do cliente"], ["Agência", "Conta", "Data", "Papel", "C/V", "Qtde", "Preço"],
              ["0001", "12345-6", "05/03/2026", "WEGE3", "C", "10", "40,00"]]
    # com os nomes conhecidos, o app reconhece sozinho, sem usar agência nem conta
    r = interpretar("csv", {"linhas": linhas})
    assert r["formato"] == "automatico" and set(r["mapa"]["colunas"].values()) == {2, 3, 4, 5, 6}
    # sem reconhecer (nomes que não dizem nada), pede o mapeamento e esconde as colunas sensíveis
    sem_nome = [linhas[0], ["Agência", "Conta", "Quando", "Papel", "Lado", "Qtde", "Valor"], linhas[2]]
    r = interpretar("csv", {"linhas": sem_nome})
    assert r["formato"] == "desconhecido"
    nomes = [c["nome"] for c in r["mapeamento"]["colunas"]]
    assert "Conta" not in nomes and "Agência" not in nomes and "Papel" in nomes
    mapa = {"destino": "movimentacoes", "linha_cabecalho": 1,
            "colunas": {"data": 2, "ticker": 3, "tipo": 4, "qtd": 5, "preco": 6}}
    r = interpretar("csv", {"linhas": linhas}, mapa)
    assert r["registros"] == [{"data": "2026-03-05", "ticker": "WEGE3", "classe": "acao", "tipo": "C", "qtd": 10.0,
                               "preco": 40.0, "custos": 0.0, "day_trade": 0}]
    assert amostra_para_mapeamento([])["colunas"] == []


NOTA = """NOTA DE CORRETAGEM
Nr. nota Folha Data pregão
123456 1 15/03/2026
Negócios realizados
Q Negociação C/V Tipo mercado Prazo Especificação do título Obs. (*) Quantidade Preço / Ajuste Valor Operação / Ajuste D/C
1-BOVESPA C VISTA PETROBRAS PN N2 100 38,00 3.800,00 D
1-BOVESPA C VISTA FII XP MALLS XPML11 CI 10 100,00 1.000,00 D
1-BOVESPA V VISTA PETROBRAS PN N2 100 39,00 3.900,00 C
1-BOVESPA C OPCAO DE COMPRA PETRC400 PN 100 1,00 100,00 D
Resumo Financeiro
Taxa de liquidação 2,15 D
Emolumentos 0,43 D
Corretagem 0,00 D
"""


def test_nota_de_corretagem_sinacor():
    r = nota_corretagem([NOTA])
    assert r["formato"] == "nota_corretagem"
    regs = r["registros"]
    assert len(regs) == 3 and all(x["data"] == "2026-03-15" for x in regs)
    xp = next(x for x in regs if x["ticker"] == "XPML11")
    assert xp["classe"] == "fii" and xp["qtd"] == 10 and xp["day_trade"] == 0
    sem_ticker = [x for x in regs if x["ticker"] is None]
    assert len(sem_ticker) == 2 and all(x["day_trade"] == 1 for x in sem_ticker)
    assert abs(sum(x["custos"] for x in regs) - 2.58 * 8700 / 8800) < 0.02  # parte da opção fica de fora
    assert any("PETROBRAS" in x for x in r["revisar"])
    assert any("opcao" in a for a in r["avisos"])
