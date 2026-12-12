"""V2-17: testes offline dos adaptadores BCB, IBGE, CVM e Tesouro Transparente com dados fictícios."""
import io
import json
import urllib.error
from datetime import date

import pytest
from conftest import ADMIN, Cliente, VerificadorFalso, token
from fontes_mercado import (
    AVISO_INFORMATIVO,
    MAX_RESPOSTA,
    AdaptadorBCB,
    AdaptadorCVM,
    AdaptadorIBGE,
    AdaptadorTesouro,
    CentralFontesMercado,
    painel_fontes_mercado,
)

DONO = token("u1", ADMIN)
T0 = 1_796_990_400.0  # 2026-12-11T12:00:00Z (fictício determinístico)


class TransporteFalso:
    """Simula respostas HTTP offline para os quatro adaptadores."""

    def __init__(self, respostas: dict[str, bytes | Exception] | None = None, padrao: bytes | Exception | None = None):
        self.respostas = dict(respostas or {})
        self.padrao = padrao
        self.pedidos: list = []

    def __call__(self, req, timeout):
        self.pedidos.append((req, timeout))
        alvo = None
        for trecho, valor in self.respostas.items():
            if trecho in req.full_url:
                alvo = valor
                break
        if alvo is None:
            alvo = self.padrao
        if isinstance(alvo, BaseException):
            raise alvo
        if callable(alvo):
            alvo = alvo(req)
        return io.BytesIO(alvo if isinstance(alvo, bytes) else b"")


def _app_com_fontes(ambiente, central):
    from main import criar_app

    _, repo, cofre, cfg = ambiente
    return Cliente(
        criar_app(
            cfg,
            repo=repo,
            cofre=cofre,
            verificador=VerificadorFalso(),
            ler_isolado=False,
            fontes_mercado=central,
        )
    )


# --- Sucesso com dados fictícios (4 adaptadores) ------------------------------------------------
def test_bcb_sucesso_metadados_e_ordenacao():
    corpo = json.dumps([
        {"data": "05/01/2026", "valor": "0.0521"},
        {"data": "02/01/2026", "valor": "0,0510"},
        {"data": "data-ruim", "valor": "0.99"},
    ]).encode()
    t = TransporteFalso(padrao=corpo)
    ad = AdaptadorBCB(abrir=t, relogio=lambda: T0, ttl_segundos=3600)

    r = ad.buscar_serie(9999, "2026-01-01", "2026-01-31")
    assert r.disponivel is True
    assert r.motivo_indisponivel is None
    assert r.chave == "bcb" and r.fonte == "BCB (SGS)"
    assert r.aviso == AVISO_INFORMATIVO and r.natureza == "historico_realizado"
    assert r.status_licenca == "a_confirmar" and r.redistribuicao_habilitada is False
    assert r.data_referencia == "2026-01-05"
    assert r.coletado_em == "2026-12-11T12:00:00Z"
    assert r.expira_em == "2026-12-11T13:00:00Z"
    assert r.em_cache is False
    assert [x["data"] for x in r.dados] == ["2026-01-02", "2026-01-05"]
    assert [x["valor"] for x in r.dados] == [0.051, 0.0521]
    assert len(t.pedidos) == 1
    url = t.pedidos[0][0].full_url
    assert url == "https://api.bcb.gov.br/dados/serie/bcdata.sgs.9999/dados?formato=json&dataInicial=01/01/2026&dataFinal=31/01/2026"


def test_ibge_sucesso_e_descarte_de_sentinelas():
    corpo = json.dumps([
        {
            "id": "99",
            "resultados": [
                {
                    "series": [
                        {
                            "serie": {
                                "202609": "0.42",
                                "202608": "0.31",
                                "202610": "...",
                                "202611": "-",
                            }
                        }
                    ]
                }
            ],
        }
    ]).encode()
    t = TransporteFalso(padrao=corpo)
    ad = AdaptadorIBGE(abrir=t, relogio=lambda: T0)

    r = ad.buscar_agregado(9999, 99, "-4")
    assert r.disponivel is True
    assert r.fonte == "IBGE (SIDRA)" and r.status_licenca == "nao_confirmado"
    assert r.redistribuicao_habilitada is False
    assert r.data_referencia == "2026-09"
    assert [(x["periodo"], x["valor"]) for x in r.dados] == [("2026-08", 0.31), ("2026-09", 0.42)]
    assert t.pedidos[0][0].full_url.startswith("https://servicodados.ibge.gov.br/api/v3/agregados/9999/periodos/-4/variaveis/99")


def test_cvm_sucesso_com_filtro_cnpj_e_bom():
    csv_ficticio = (
        "\ufeffCNPJ_FUNDO;DT_COMPTC;VL_QUOTA;VL_PATRIM_LIQ\n"
        "00.000.000/0001-91;2026-11-02;12,3456;1000000,50\n"
        "11.111.111/0001-11;2026-11-03;9,8765;500000,00\n"
        "00.000.000/0001-91;2026-11-01;12,3000;999000,00\n"
        "00.000.000/0001-91;2026-11-04;-5,00;100,00\n"
    ).encode()
    t = TransporteFalso(padrao=csv_ficticio)
    ad = AdaptadorCVM(abrir=t, relogio=lambda: T0)

    r = ad.buscar_informe_diario("dados/FI/DOC/INF_DIARIO/DADOS/inf_diario_fi_202611.csv", cnpj="00.000.000/0001-91")
    assert r.disponivel is True
    assert r.status_licenca == "permitido_com_atribuicao"
    assert r.redistribuicao_habilitada is False
    assert r.data_referencia == "2026-11-02"
    assert len(r.dados) == 2
    assert r.dados[0] == {
        "cnpj": "00000000000191",
        "data": "2026-11-01",
        "valor_cota": 12.3,
        "patrimonio_liquido": 999000.0,
    }
    assert r.dados[1]["valor_cota"] == 12.3456


def test_tesouro_sucesso_cabecalho_acentuado_e_filtro():
    csv_ficticio = (
        "Tipo Título;Data Vencimento;Data Base;Taxa Compra Manhã;Taxa Venda Manhã;PU Base Manhã\n"
        "Tesouro IPCA+;15/05/2035;09/12/2026;6,42;6,54;3.412,85\n"
        "Tesouro Prefixado;01/01/2031;08/12/2026;13,10;13,22;645,10\n"
        "Tesouro IPCA+;15/05/2035;10/12/2026;6,40;6,52;3.420,15\n"
    ).encode()
    t = TransporteFalso(padrao=csv_ficticio)
    ad = AdaptadorTesouro(abrir=t, relogio=lambda: T0)

    r = ad.buscar_taxas("ckan/dataset/taxas_ficticio.csv", tipo_titulo="ipca+")
    assert r.disponivel is True
    assert r.status_licenca == "permitido_com_atribuicao"
    assert r.redistribuicao_habilitada is False
    assert "Secretaria do Tesouro Nacional" in r.atribuicao
    assert r.data_referencia == "2026-12-10"
    assert len(r.dados) == 2
    assert r.dados[0]["pu_base"] == 3412.85 and r.dados[0]["taxa_compra"] == 6.42
    assert r.dados[1]["pu_base"] == 3420.15


# --- TTL, expiração, isolamento de cache e cache negativo ---------------------------------------
def test_ttl_hit_expiracao_e_isolamento_do_cache():
    agora = [T0]
    contador = [0]

    def gerar(_req):
        contador[0] += 1
        return json.dumps([{"data": "10/12/2026", "valor": str(10 + contador[0])}]).encode()

    t = TransporteFalso(padrao=gerar)
    ad = AdaptadorBCB(abrir=t, relogio=lambda: agora[0], ttl_segundos=600)

    r1 = ad.buscar_serie(12, "2026-12-01", "2026-12-10")
    assert r1.disponivel is True and r1.em_cache is False and r1.dados[0]["valor"] == 11.0
    copia = r1.para_dict()
    copia["dados"][0]["valor"] = 9999.0  # mutação do consumidor não corrompe o cache

    agora[0] += 599
    r2 = ad.buscar_serie(12, "2026-12-01", "2026-12-10")
    assert r2.em_cache is True and r2.dados[0]["valor"] == 11.0
    assert len(t.pedidos) == 1

    agora[0] += 1  # atingiu TTL exatamente (600s)
    r3 = ad.buscar_serie(12, "2026-12-01", "2026-12-10")
    assert r3.em_cache is False and r3.dados[0]["valor"] == 12.0
    assert len(t.pedidos) == 2


def test_cache_negativo_em_falha_e_recuperacao_apos_ttl_erro():
    agora = [T0]
    estado = {"falhar": True}

    def responder(_req):
        if estado["falhar"]:
            raise urllib.error.URLError("offline")
        return json.dumps([{"data": "10/12/2026", "valor": "0.05"}]).encode()

    t = TransporteFalso(padrao=responder)
    ad = AdaptadorBCB(abrir=t, relogio=lambda: agora[0], ttl_segundos=3600, ttl_erro_segundos=120)

    r1 = ad.buscar_serie(12, "2026-12-01", "2026-12-10")
    assert r1.disponivel is False and r1.motivo_indisponivel == "rede_indisponivel" and r1.dados == ()
    assert r1.ttl_segundos == 120 and r1.em_cache is False

    agora[0] += 60
    r2 = ad.buscar_serie(12, "2026-12-01", "2026-12-10")
    assert r2.disponivel is False and r2.em_cache is True
    assert len(t.pedidos) == 1  # não martela fonte fora do ar

    estado["falhar"] = False
    agora[0] += 61
    r3 = ad.buscar_serie(12, "2026-12-01", "2026-12-10")
    assert r3.disponivel is True and r3.em_cache is False and r3.dados[0]["valor"] == 0.05
    assert len(t.pedidos) == 2


# --- Falhas offline, HTTP, payloads inválidos e guardas de segurança ----------------------------
@pytest.mark.parametrize(
    "erro_simulado,motivo_esperado",
    [
        (urllib.error.URLError("sem rede"), "rede_indisponivel"),
        (TimeoutError("tempo esgotado"), "rede_indisponivel"),
        (urllib.error.HTTPError("https://api.bcb.gov.br/x", 503, "Unavailable", {}, io.BytesIO(b"")), "http_503"),
        (urllib.error.HTTPError("https://api.bcb.gov.br/x", 403, "Forbidden", {}, io.BytesIO(b"")), "http_403"),
    ],
)
def test_falhas_offline_e_http_degradam_sem_virar_zero(erro_simulado, motivo_esperado):
    t = TransporteFalso(padrao=erro_simulado)
    r = AdaptadorBCB(abrir=t, relogio=lambda: T0).buscar_serie(12, "2026-12-01", "2026-12-10")
    assert r.disponivel is False
    assert r.motivo_indisponivel == motivo_esperado
    assert r.dados == () and r.data_referencia is None


@pytest.mark.parametrize("corpo", [b"{invalido", b"{}", b'[{"data":"10/12/2026","valor":"NaN"}]', b'[{"data":"10/12/2026","valor":"inf"}]'])
def test_bcb_dados_invalidos(corpo):
    r = AdaptadorBCB(abrir=TransporteFalso(padrao=corpo), relogio=lambda: T0).buscar_serie(12, "2026-12-01", "2026-12-10")
    assert r.disponivel is False and r.motivo_indisponivel == "dados_invalidos" and r.dados == ()


def test_bcb_lista_vazia_e_limites_de_parametro_e_janela():
    t = TransporteFalso(padrao=b"[]")
    ad = AdaptadorBCB(abrir=t, relogio=lambda: T0)

    r_vazio = ad.buscar_serie(12, "2026-12-01", "2026-12-10")
    assert r_vazio.disponivel is False and r_vazio.motivo_indisponivel == "sem_registros"

    r_janela = ad.buscar_serie(12, date(2010, 1, 1), date(2026, 12, 1))
    assert r_janela.disponivel is False and r_janela.motivo_indisponivel == "janela_excedida"

    r_inv = ad.buscar_serie(12, "2026-12-10", "2026-12-01")
    assert r_inv.disponivel is False and r_inv.motivo_indisponivel == "parametro_invalido"

    r_bool = ad.buscar_serie(True, "2026-12-01", "2026-12-10")
    assert r_bool.disponivel is False and r_bool.motivo_indisponivel == "parametro_invalido"
    assert len(t.pedidos) == 1  # só o pedido válido (vazio) bateu no transporte


def test_ibge_dados_invalidos_e_bloqueio_injecao():
    t = TransporteFalso(padrao=b'[{"resultados":[{"series":[{"serie":{"202601":"..."}}]}]}]')
    ad = AdaptadorIBGE(abrir=t, relogio=lambda: T0)

    assert ad.buscar_agregado(1737, 63, "../etc/passwd").motivo_indisponivel == "parametro_invalido"
    assert len(t.pedidos) == 0

    r = ad.buscar_agregado(1737, 63, "-1")
    assert r.disponivel is False and r.motivo_indisponivel == "dados_invalidos"


def test_cvm_e_tesouro_invalidos_path_traversal_e_limite_de_tamanho():
    t = TransporteFalso(padrao=b"x" * (MAX_RESPOSTA + 10))
    cvm = AdaptadorCVM(abrir=t, relogio=lambda: T0)
    tes = AdaptadorTesouro(abrir=t, relogio=lambda: T0)

    assert cvm.buscar_informe_diario("dados/../segredo.csv").motivo_indisponivel == "parametro_invalido"
    assert cvm.buscar_informe_diario("outro/arquivo.csv").motivo_indisponivel == "parametro_invalido"
    assert cvm.buscar_informe_diario("dados/ok.csv", cnpj="123").motivo_indisponivel == "parametro_invalido"
    assert tes.buscar_taxas("../etc/passwd.csv").motivo_indisponivel == "parametro_invalido"
    assert len(t.pedidos) == 0

    r_grande = cvm.buscar_informe_diario("dados/grande.csv")
    assert r_grande.disponivel is False and r_grande.motivo_indisponivel == "resposta_grande_demais"

    cvm_corrompido = AdaptadorCVM(abrir=TransporteFalso(padrao=b"A;B\x00;C\n1;2;3\n"), relogio=lambda: T0)
    assert cvm_corrompido.buscar_informe_diario("dados/corrompido.csv").motivo_indisponivel == "dados_invalidos"

    tes_sem_cols = AdaptadorTesouro(abrir=TransporteFalso(padrao=b"ColunaA;ColunaB\n1;2\n"), relogio=lambda: T0)
    assert tes_sem_cols.buscar_taxas("taxas.csv").motivo_indisponivel == "dados_invalidos"


def test_guarda_de_licenca_e_url_permitida():
    with pytest.raises(ValueError, match="licença pendente"):
        AdaptadorBCB(redistribuicao_habilitada=True)
    with pytest.raises(ValueError, match="licença pendente"):
        AdaptadorIBGE(redistribuicao_habilitada=True)

    ad = AdaptadorBCB()
    assert ad._validar_url("https://api.bcb.gov.br/dados/serie/bcdata.sgs.12/dados") is True
    assert ad._validar_url("http://api.bcb.gov.br/dados/serie/bcdata.sgs.12/dados") is False
    assert ad._validar_url("https://evil.example/dados") is False
    assert ad._validar_url("https://user:pass@api.bcb.gov.br/dados") is False


def test_painel_separa_historico_realizado_de_projecao_futura():
    resumo = painel_fontes_mercado(hoje=date(2026, 12, 11))
    assert resumo["ativo"] is False
    assert resumo["aviso"] == AVISO_INFORMATIVO
    assert [f["chave"] for f in resumo["fontes_historicas"]] == ["bcb", "ibge", "cvm", "tesouro"]
    assert all(f["natureza"] == "historico_realizado" for f in resumo["fontes_historicas"])
    assert all(f["redistribuicao_habilitada"] is False for f in resumo["fontes_historicas"])
    assert resumo["projecao_premissas"]["natureza"] == "projecao_futura"
    assert resumo["projecao_premissas"]["desatualizadas"] is False


# --- Integração na rota HTTP /api/fontes-mercado ------------------------------------------------
def test_rota_fontes_mercado_exige_login_e_funciona_desativada_por_padrao(ambiente):
    cli, *_ = ambiente
    assert cli.chamar("GET", "/api/fontes-mercado")[0] == 401

    s, j, _, _ = cli.chamar("GET", "/api/fontes-mercado", DONO)
    assert s == 200 and j["ativo"] is False and len(j["fontes_historicas"]) == 4

    s, j, _, _ = cli.chamar("GET", "/api/fontes-mercado?fonte=bcb&serie=12&inicio=2026-12-01&fim=2026-12-10", DONO)
    assert s == 200 and j["ativo"] is False and j["disponivel"] is False and j["motivo_indisponivel"] == "adaptador_desativado"

    assert cli.chamar("GET", "/api/fontes-mercado?fonte=desconhecida", DONO)[0] == 422


def test_rota_fontes_mercado_integrada_com_central_offline(ambiente):
    transporte = TransporteFalso(
        respostas={
            "api.bcb.gov.br": json.dumps([{"data": "10/12/2026", "valor": "0.0512"}]).encode(),
            "servicodados.ibge.gov.br": json.dumps([{"resultados": [{"series": [{"serie": {"202611": "0.39"}}]}]}]).encode(),
            "dados.cvm.gov.br": b"CNPJ_FUNDO;DT_COMPTC;VL_QUOTA\n00.000.000/0001-91;2026-12-10;15,50\n",
            "www.tesourotransparente.gov.br": (
                b"Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;PU Base Manha\n"
                b"Tesouro Selic;01/03/2029;10/12/2026;0,12;15.400,25\n"
            ),
        }
    )
    central = CentralFontesMercado(abrir=transporte, relogio=lambda: T0, ttl_segundos=3600)
    cli = _app_com_fontes(ambiente, central)

    s, j, _, _ = cli.chamar("GET", "/api/fontes-mercado?fonte=bcb&serie=12&inicio=2026-12-01&fim=2026-12-10", DONO)
    assert s == 200 and j["ativo"] is True and j["disponivel"] is True and j["em_cache"] is False
    assert j["dados"][0]["valor"] == 0.0512

    # segunda chamada dentro do TTL vem do cache
    s, j2, _, _ = cli.chamar("GET", "/api/fontes-mercado?fonte=bcb&serie=12&inicio=2026-12-01&fim=2026-12-10", DONO)
    assert s == 200 and j2["em_cache"] is True

    s, jibge, _, _ = cli.chamar("GET", "/api/fontes-mercado?fonte=ibge&agregado=1737&variavel=63&periodo=-1", DONO)
    assert s == 200 and jibge["disponivel"] is True and jibge["data_referencia"] == "2026-11"

    s, jcvm, _, _ = cli.chamar("GET", "/api/fontes-mercado?fonte=cvm&caminho=dados/inf_202612.csv", DONO)
    assert s == 200 and jcvm["disponivel"] is True and jcvm["dados"][0]["valor_cota"] == 15.5

    s, jtes, _, _ = cli.chamar("GET", "/api/fontes-mercado?fonte=tesouro&caminho=taxas.csv&tipo=selic", DONO)
    assert s == 200 and jtes["disponivel"] is True and jtes["dados"][0]["pu_base"] == 15400.25

    # parâmetros inválidos na rota devolvem 422
    assert cli.chamar("GET", "/api/fontes-mercado?fonte=bcb&serie=12&inicio=2010-01-01&fim=2026-12-10", DONO)[0] == 422
    assert cli.chamar("GET", "/api/fontes-mercado?fonte=cvm&caminho=dados/../segredo.csv", DONO)[0] == 422
