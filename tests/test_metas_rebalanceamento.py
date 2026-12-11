"""V2-23/24: metas por classe, aporte que aproxima das metas e riscos de concentração e de FGC."""
import pytest

from calculos import rebalanceamento as RB
from conftest import Cliente, VerificadorFalso, token
from test_auditoria_qa import DONO, mov, nova_carteira

LEITOR = token("u7", "leitor@exemplo.com")


# --- cálculo ------------------------------------------------------------------------------------
def test_aporte_vai_para_as_classes_abaixo_da_meta_na_proporcao_do_que_falta():
    atual = {"acao": 60_000, "fii": 20_000, "renda_fixa": 20_000}
    alvos = {"acao": 40, "fii": 30, "renda_fixa": 30}
    # total depois = 110 mil: ação já passa da meta (44 mil); FII e RF faltam 13 mil cada
    assert RB.distribuir_aporte(atual, alvos, 10_000) == {"acao": 0.0, "fii": 5_000.0, "renda_fixa": 5_000.0}


def test_aporte_soma_exatamente_o_valor_informado():
    partes = RB.distribuir_aporte({"acao": 1000, "fii": 333.33}, {"acao": 33.3, "fii": 33.3, "etf": 33.4}, 1000.01)
    assert round(sum(partes.values()), 2) == 1000.01 and all(v >= 0 for v in partes.values())


def test_carteira_ja_nas_metas_segue_as_metas():
    assert RB.distribuir_aporte({"acao": 50, "fii": 50}, {"acao": 50, "fii": 50}, 100) == {"acao": 50.0, "fii": 50.0}


def test_situacao_mostra_desvio_e_percentual_depois():
    s = RB.situacao({"acao": 75, "renda_fixa": 25}, {"acao": 50, "renda_fixa": 50}, 50)
    rf = next(x for x in s["linhas"] if x["classe"] == "renda_fixa")
    assert (s["total"], rf["pct"], rf["desvio_pct"], rf["aportar"], rf["pct_depois"]) == (100, 25, -25, 50, 50)


@pytest.mark.parametrize("nome,emissor,esperado", [
    ("CDB BANCO X", "Banco X", "fgc"), ("LCI - BANCO FICTICIO", "", "fgc"), ("LCA Agro", "Banco Y", "fgc"),
    ("Tesouro IPCA+ 2035", "", "tesouro"), ("NTN-B 2030", "", "tesouro"),
    ("CRI Imobiliária", "Securitizadora", "sem_fgc"), ("Debênture Incentivada", "Empresa", "sem_fgc"),
    ("Título qualquer", "", "sem_fgc"),
])
def test_cobertura_do_fgc_pelo_nome(nome, emissor, esperado):
    assert RB.cobertura_fgc(nome, emissor) == esperado


def test_riscos_somam_por_emissor_e_avisam_acima_do_fgc():
    rf = [{"nome": "CDB 1", "emissor": "Banco X", "valor": 200_000}, {"nome": "LCI 2", "emissor": "BANCO X ", "valor": 100_000},
          {"nome": "Tesouro Selic", "emissor": "", "valor": 400_000}, {"nome": "CRA Usina", "emissor": "Usina", "valor": 10_000}]
    r = RB.riscos([{"ticker": "ITSA4", "valor": 290_000}], rf)
    x = next(e for e in r["emissores"] if e["emissor"] == "Banco X")
    assert x["valor"] == 300_000 and x["acima_fgc"] == 50_000
    tipos = {(a["tipo"], a["nome"]) for a in r["alertas"]}
    assert ("fgc", "Banco X") in tipos and ("sem_fgc", "Usina") in tipos and ("concentracao_ativo", "ITSA4") in tipos
    assert not any(a["nome"] == "Tesouro Nacional" for a in r["alertas"])  # Tesouro não depende do FGC


def test_carteira_vazia_nao_tem_riscos():
    assert RB.riscos([], []) == {"total": 0.0, "emissores": [], "alertas": []}


# --- rotas --------------------------------------------------------------------------------------
class CotacoesFalsas:
    nome = "teste"

    def __init__(self, precos):
        self.precos = precos

    def buscar(self, tickers):
        return {t: {"preco": self.precos[t], "quando": "2026-12-10T18:00:00-03:00"} for t in tickers if t in self.precos}


def com_cotacoes(ambiente, precos):
    from main import criar_app
    _, repo, cofre, cfg = ambiente
    return Cliente(criar_app(cfg, repo=repo, cofre=cofre, verificador=VerificadorFalso(), ler_isolado=False,
                             cotacoes=CotacoesFalsas(precos)))


def montar(cli):
    cid = nova_carteira(cli)
    movs = (mov("2026-01-05", "ITSA4", qtd=1000, preco=10), {**mov("2026-01-05", "HGLG11", qtd=100, preco=100), "classe": "fii"})
    for m in movs:
        assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, m)[0] == 201
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/aplicacoes", DONO,
                      {"nome": "CDB BANCO FICTICIO", "emissor": "Banco Fictício", "tipo": "pos", "pct_cdi": 100, "valor": 300_000,
                       "inicio": "2026-01-02", "vencimento": "2028-01-02"})[0] == 201
    return cid


def test_rota_usa_valor_de_mercado_e_distribui_o_aporte(ambiente):
    cli = com_cotacoes(ambiente, {"ITSA4": 12.0})  # HGLG11 sem cotação: vai pelo custo
    cid = montar(cli)
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/metas", DONO,
                      {"alvos": {"acao": 20, "fii": 20, "renda_fixa": 60}, "limite_concentracao_pct": 25})[0] == 200
    s, r, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/rebalancear", DONO, {"aporte": 50_000})
    assert s == 200, r
    linhas = {x["classe"]: x for x in r["situacao"]["linhas"]}
    assert linhas["acao"]["valor"] == 12_000 and linhas["fii"]["valor"] == 10_000 and r["sem_cotacao"] == ["HGLG11"]
    assert round(sum(x["aportar"] for x in linhas.values()), 2) == 50_000
    assert linhas["acao"]["aportar"] > 0 and linhas["fii"]["aportar"] > 0
    assert any(a["tipo"] == "fgc" for a in r["riscos"]["alertas"]) and r["metas"]["limite_concentracao_pct"] == 25


def test_metas_precisam_somar_100_e_leitor_nao_muda(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    s, j, _, _ = cli.chamar("PUT", f"/api/carteiras/{cid}/metas", DONO, {"alvos": {"acao": 50, "fii": 30}})
    assert s in (400, 422) and "100%" in str(j)
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/metas", DONO, {"alvos": {"cripto": 100}})[0] in (400, 422)
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/metas", DONO, {"alvos": {}})[0] == 200  # tudo vazio tira as metas
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "leitor@exemplo.com", "papel": "leitor"})[0] == 201
    assert cli.chamar("GET", "/api/eu", LEITOR)[0] == 200
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/metas", LEITOR, {"alvos": {"acao": 100}})[0] == 403
    assert cli.chamar("POST", f"/api/carteiras/{cid}/rebalancear", LEITOR, {"aporte": 0})[0] == 200


def test_metas_ficam_cifradas_e_vao_no_backup(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/metas", DONO, {"alvos": {"acao": 70, "renda_fixa": 30}})[0] == 200
    assert "renda_fixa" not in str(repo.registros)
    s, _, _, corpo = cli.chamar("GET", f"/api/carteiras/{cid}/exportar?formato=json", DONO)
    texto = corpo.decode() if isinstance(corpo, bytes) else corpo
    assert s == 200 and '"renda_fixa": 30' in texto
