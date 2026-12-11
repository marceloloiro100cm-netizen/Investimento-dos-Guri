"""Importação que reconhece sozinha os relatórios da B3 e as planilhas de banco. Dados fictícios.

Os arquivos da B3 declaram a dimensão de cada aba como "A1"; o leitor rápido do openpyxl confiava
nisso e lia uma célula só, e nenhum relatório era reconhecido (nem os de Negociação e Movimentação)."""
import io
import re
import zipfile

import openpyxl

from importadores import interpretar
from importadores.arquivos import ler_arquivo
from importadores.b3 import quantidade
from servicos import sem_repetidos
from test_auditoria_qa import DONO, HASH_A, HASH_B, nova_carteira, registros


def xlsx(abas: dict[str, list[list]]) -> bytes:
    """Planilha com a dimensão de cada aba trocada por A1, como a B3 grava."""
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for nome, linhas in abas.items():
        ws = wb.create_sheet(nome)
        for l in linhas:
            ws.append(l)
    buf = io.BytesIO()
    wb.save(buf)
    entrada, saida = zipfile.ZipFile(io.BytesIO(buf.getvalue())), io.BytesIO()
    with zipfile.ZipFile(saida, "w", zipfile.ZIP_DEFLATED) as z:
        for item in entrada.infolist():
            dados = entrada.read(item.filename)
            if item.filename.startswith("xl/worksheets/sheet"):
                dados = re.sub(rb'<dimension ref="[^"]*"\s*/>', b'<dimension ref="A1"/>', dados)
            z.writestr(item, dados)
    return saida.getvalue()


def ler(conteudo: bytes) -> dict:
    return interpretar(*ler_arquivo(conteudo, 10_000_000, isolado=False))


NEGOCIACAO = {"Negociação": [
    ["Data do Negócio", "Tipo de Movimentação", "Mercado", "Prazo/Vencimento", "Instituição", "Código de Negociação", "Quantidade", "Preço", "Valor"],
    ["05/11/2026", "Compra", "Mercado Fracionário", "-", "CORRETORA X", "ABCD3F", 7, 21.5, 150.5],
    ["06/11/2026", "Compra", "Mercado à Vista", "-", "CORRETORA X", "IMOB11", 10, 98.4, 984.0],
]}
CAB_MOV = ["Entrada/Saída", "Data", "Movimentação", "Produto", "Instituição", "Quantidade", "Preço unitário", "Valor da Operação"]
MOVIMENTACAO = {"Movimentação": [
    CAB_MOV,
    ["Credito", "10/11/2026", "Juros Sobre Capital Próprio", "EFGH4 - EMPRESA FICTICIA SA", "CORRETORA X", 100, 0.9947, 82.07],
    ["Credito", "14/11/2026", "Rendimento", "IMOB11 - FUNDO FICTICIO FII", "CORRETORA X", 10, 0.8, 8.0],
    ["Debito", "20/11/2026", "Transferência - Liquidação", "ABCD3 - EMPRESA A SA", "CORRETORA X", 7, 21.5, 150.5],
]}
CAB_REC = ["Produto", "Pagamento", "Tipo de Evento", "Instituição", "Quantidade", "Preço unitário", "Valor líquido"]
RECEBIDOS = {"Proventos Recebidos": [
    CAB_REC,
    ["EFGH4 - EMPRESA FICTICIA SA", "10/11/2026", "Juros Sobre Capital Próprio", "CORRETORA X", "100", 1.0, 82.07],
    ["IMOB11 - FUNDO FICTICIO FII", "14/11/2026", "Rendimento", "CORRETORA X", "10", 0.8, 8.0],
    ["", "", "", "", "", "", 90.07],  # linha de total
]}
EVENTOS = {"Proventos a Receber": [
    ["Produto", "Tipo", "Tipo de Evento", "Previsão de pagamento", "Instituição", "Conta", "Quantidade", "Preço unitário", "Valor líquido"],
    ["IMOB11 - FUNDO FICTICIO FII", "Fundo", "RENDIMENTO", "15/12/2026", "CORRETORA X", "000000", "10", 0.82, 8.2],
    ["EFGH4 - EMPRESA FICTICIA SA", "PN", "JUROS SOBRE CAPITAL PRÓPRIO", "-", "CORRETORA X", "000000", "100", 0.5, 41.25],
    ["ABCD3 - EMPRESA A SA", "ON", "LEILÃO DE FRAÇÕES", "20/12/2026", "CORRETORA X", "000000", "0,5", 20.0, 10.0],
    ["", "", "", "", "", "", "", "Total líquido", 8.2],
]}
POSICAO = {
    "Acoes": [["Produto", "Instituição", "Conta", "Código de Negociação", "CNPJ da Empresa", "Código ISIN / Distribuição", "Tipo",
               "Escriturador", "Quantidade", "Quantidade Disponível", "Quantidade Indisponível", "Motivo", "Preço de Fechamento", "Valor Atualizado"],
              ["ABCD3 - EMPRESA A SA", "CORRETORA X", "000000", "ABCD3", "00.000.000/0001-00", "BRABCDACNOR0", "ON", "BANCO", 7, 7, "-", "-", 22.0, 154.0],
              ["ABCD3 - EMPRESA A SA", "CORRETORA Y", "000001", "ABCD3", "00.000.000/0001-00", "BRABCDACNOR0", "ON", "BANCO", 3, 3, "-", "-", 22.0, 66.0],
              ["", "", "", "", "", "", "", "", "", "", "", "", "Total", 220.0]],
    "BDR": [["Produto", "Instituição", "Conta", "Código de Negociação", "Código ISIN / Distribuição", "Tipo", "Escriturador", "Quantidade",
             "Quantidade Disponível", "Quantidade Indisponível", "Motivo", "Preço de Fechamento", "Valor Atualizado"],
            ["WXYZ34 - EMPRESA EXTERIOR", "CORRETORA X", "000000", "WXYZ34", "BRWXYZBDR000", "BDR", "BANCO", 4, 4, "-", "-", 50.0, 200.0]],
    "Fundo de Investimento": [["Produto", "Instituição", "Conta", "Código de Negociação", "CNPJ do Fundo", "Código ISIN / Distribuição", "Tipo",
                               "Administrador", "Quantidade", "Quantidade Disponível", "Quantidade Indisponível", "Motivo", "Preço de Fechamento", "Valor Atualizado"],
                              ["IMOB11 - FUNDO FICTICIO", "CORRETORA X", "000000", "IMOB11", "00.000.000/0001-01", "BRIMOBCTF000", "Cotas", "ADM", "1.000", 1000, "-", "-", 98.0, 98000.0]],
    "Renda Fixa": [["Produto", "Instituição", "Emissor", "Código", "Indexador", "Tipo de regime", "Data de Emissão", "Vencimento", "Quantidade",
                    "Quantidade Disponível", "Quantidade Indisponível", "Motivo", "Contraparte", "Preço Atualizado MTM", "Valor Atualizado MTM",
                    "Preço Atualizado CURVA", "Valor Atualizado CURVA", "Preço Atualizado FECHAMENTO", "Valor Atualizado FECHAMENTO"],
                   ["CDB - BANCO FICTICIO", "CORRETORA X", "BANCO FICTICIO", "CDB0000AAAA", "DI", "-", "01/02/2025", "01/02/2028", 1, 1,
                    "-", "-", "-", "-", "-", 1100.0, 1100.0, "-", "-"]],
}


def test_le_todas_as_linhas_mesmo_com_a_dimensao_errada_da_b3():
    tipo, lido = ler_arquivo(xlsx(NEGOCIACAO), 10_000_000, isolado=False)
    assert len([l for l in lido["linhas"] if any(l)]) == 3
    r = interpretar(tipo, lido)
    assert r["formato"] == "b3_negociacao" and [x["ticker"] for x in r["registros"]] == ["ABCD3", "IMOB11"]


def test_proventos_recebidos_pula_o_total_e_guarda_o_jcp_bruto():
    r = ler(xlsx(RECEBIDOS))
    assert r["formato"] == "b3_proventos_recebidos" and len(r["registros"]) == 2
    jcp = next(x for x in r["registros"] if x["tipo"] == "jcp")
    # 82,07 líquidos de 100 ações com 17,5% de IR: 0,9948 bruto por ação
    assert abs(jcp["valor_por_cota"] * 100 * 0.825 - 82.07) < 0.005 and jcp["confirmado"] is True


def test_o_mesmo_provento_na_movimentacao_e_nos_recebidos_nao_repete():
    mov = ler(xlsx(MOVIMENTACAO))
    rec = ler(xlsx(RECEBIDOS))
    assert mov["formato"] == "b3_movimentacao" and len(mov["proventos"]) == 2
    novos, pares = sem_repetidos([{**x, "id": str(i)} for i, x in enumerate(mov["proventos"])], rec["registros"], "proventos")
    assert (len(novos), len(pares)) == (0, 2)  # o preço unitário difere entre os relatórios; o líquido não


def test_eventos_a_receber_ficam_na_agenda_e_o_que_nao_tem_data_fica_de_fora():
    r = ler(xlsx(EVENTOS))
    assert r["formato"] == "b3_eventos"
    assert [(x["ticker"], x["confirmado"], x["data_pagamento"]) for x in r["registros"]] == [("IMOB11", False, "2026-12-15")]
    assert any("sem data de pagamento" in a for a in r["avisos"]) and any("leilão de frações" in a for a in r["avisos"])


def test_posicao_soma_as_corretoras_e_diz_a_classe_de_cada_ativo():
    r = ler(xlsx(POSICAO))
    assert r["formato"] == "b3_posicao" and r["destino"] == "conferencia" and r["registros"] == []
    pos = {p["ticker"]: (p["qtd"], p["classe"]) for p in r["posicao"]}
    assert pos == {"ABCD3": (10, "acao"), "WXYZ34": (4, "bdr"), "IMOB11": (1000, "fii")}
    rf = r["renda_fixa_b3"][0]
    assert (rf["indexador"], rf["emissao"], rf["vencimento"]) == ("DI", "2025-02-01", "2028-02-01")


def test_quantidade_com_ponto_de_milhar():
    assert (quantidade("1.000"), quantidade("12.345.678"), quantidade("9,5"), quantidade("1.5")) == (1000, 12345678, 9.5, 1.5)


def csv(linhas):
    return "\n".join(";".join(map(str, l)) for l in linhas).encode("utf-8")


def test_planilha_de_corretora_reconhecida_pelo_nome_das_colunas():
    r = ler(csv([["Extrato de operações"], [],
                 ["Data da operação", "Ativo", "C/V", "Quantidade", "Preço", "Taxas", "Conta"],
                 ["03/11/2026", "ABCD3", "C", "100", "21,50", "4,90", "12345-6"],
                 ["10/11/2026", "ABCD3", "V", "100", "25,00", "4,90", "12345-6"]]))
    assert r["formato"] == "automatico" and r["destino"] == "movimentacoes"
    assert [(x["tipo"], x["qtd"], x["preco"], x["custos"]) for x in r["registros"]] == [("C", 100, 21.5, 4.9), ("V", 100, 25.0, 4.9)]
    assert "Conta" not in r["avisos"][0]  # coluna sensível não é usada


def test_extrato_de_renda_fixa_do_banco_vira_aplicacao():
    r = ler(csv([["Produto", "Emissor", "Rentabilidade", "Valor aplicado", "Data de aplicação", "Vencimento"],
                 ["LCI 2028", "Banco Ficticio", "92% do CDI", "10.000,00", "02/01/2026", "02/01/2028"],
                 ["CDB Pré", "Banco Ficticio", "Pré 12,5% a.a.", "5.000,00", "02/01/2026", "02/01/2027"],
                 ["Tesouro IPCA+ 2035", "Tesouro Nacional", "IPCA + 6,8%", "3.000,00", "02/01/2026", "15/05/2035"]]))
    assert r["formato"] == "automatico" and r["destino"] == "aplicacoes"
    assert [(x["tipo"], x["pct_cdi"], x["taxa_aa"], x["isento"]) for x in r["registros"]] == [
        ("pos", 92, 0, True), ("pre", 100, 0.125, False), ("ipca", 100, 0.068, False)]


def test_planilha_sem_colunas_conhecidas_pede_o_mapeamento():
    r = ler(csv([["Coluna A", "Coluna B", "Coluna C"], ["1", "2", "3"]]))
    assert r["formato"] == "desconhecido" and r["mapeamento"]["colunas"]


def test_provento_a_receber_vira_recebido_quando_chega_no_extrato(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    base = {"ticker": "IMOB11", "tipo": "rendimento_fii", "data_pagamento": "2026-12-15", "valor_por_cota": 0.82, "qtd": 10}
    corpo = {"nome_arquivo": "eventos.xlsx", "formato": "b3_eventos", "movimentacoes": []}
    s, _, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/importacoes", DONO, {**corpo, "hash": HASH_A, "proventos": [{**base, "confirmado": False}]})
    assert s == 201
    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/importacoes", DONO,
                            {**corpo, "nome_arquivo": "recebidos.xlsx", "formato": "b3_proventos_recebidos", "hash": HASH_B,
                             "proventos": [{**base, "confirmado": True}]})
    assert s == 201 and (j["proventos"], j["proventos_confirmados"]) == (0, 1)
    regs = registros(cli, cid, "proventos")
    assert len(regs) == 1 and regs[0]["confirmado"] is True
