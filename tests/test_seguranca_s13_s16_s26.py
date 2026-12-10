"""Itens de segurança do relatório V2 corrigidos depois da conferência de 10/12/2026.

S16: o limite por IP não pode ser driblado inventando o começo do X-Forwarded-For.
S13: uma leitura de arquivo por vez em cada instância (cada uma pode usar 768 MiB de 1 GiB).
S26: o mesmo arquivo enviado duas vezes ao mesmo tempo não entra em dobro.
"""
import hashlib
import time

import pytest
from conftest import ADMIN, ORIGEM, Cliente, VerificadorFalso
from test_auditoria_qa import DONO, HASH_A, importar, mov, nova_carteira, registros

import importadores.arquivos as arquivos
from config import carregar
from cripto import Cofre, KmsLocal
from importadores import ArquivoRecusado, ler_arquivo
from main import criar_app
from repositorio import RepositorioMemoria
from seguranca import ip_do_cliente

CLIENTE = "186.10.20.30"  # endereço de documentação não serve: o teste precisa de um IP público
HOSTING = "66.102.8.98"   # proxy do Firebase Hosting visto nos registros do Cloud Run


# ---- S16 --------------------------------------------------------------------------------------
@pytest.mark.parametrize("xff, esperado", [
    (f"{CLIENTE}, {HOSTING}", CLIENTE),                      # pelo site
    (f"9.9.9.9, {CLIENTE}, {HOSTING}", CLIENTE),             # pelo site, com começo inventado
    (f"9.9.9.9, {CLIENTE}", CLIENTE),                        # direto no Cloud Run, com começo inventado
    (f"{CLIENTE}, 74.125.210.37, 192.178.1.2", CLIENTE),     # mais de um proxy do Google
    (f"2804:14c::1, 2607:f8b0:4001::5", "2804:14c::1"),      # IPv6
    (f"{CLIENTE}, lixo, {HOSTING}", CLIENTE),                # lixo no meio é ignorado
])
def test_ip_vem_da_direita_pulando_os_proxies_do_google(xff, esperado):
    assert ip_do_cliente(xff, "10.0.0.1") == esperado


def test_sem_cabecalho_usa_o_endereco_da_conexao():
    assert ip_do_cliente("", "10.0.0.1") == "10.0.0.1"
    assert ip_do_cliente("lixo", None) == "?"
    assert ip_do_cliente(HOSTING, "10.0.0.1") == "10.0.0.1"


def test_inventar_o_comeco_do_cabecalho_nao_renova_o_limite_por_ip():
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM, "GURI_LIMITE_REQ_MIN": "2"})
    cli = Cliente(criar_app(cfg, repo=RepositorioMemoria(), cofre=Cofre(KmsLocal()), verificador=VerificadorFalso(),
                            ler_isolado=False))
    estados = [cli.chamar("GET", "/api/saude", cabecalhos={"x-forwarded-for": f"9.9.9.{i}, {CLIENTE}, {HOSTING}"})[0]
               for i in range(5)]
    assert estados == [200, 200, 200, 200, 429]  # limite por IP é o dobro do por usuário
    outro = cli.chamar("GET", "/api/saude", cabecalhos={"x-forwarded-for": f"186.99.1.1, {HOSTING}"})[0]
    assert outro == 200  # quem é outra pessoa continua entrando


# ---- S13 --------------------------------------------------------------------------------------
CSV = "Data,Ativo\n01/02/2026,PETR4\n".encode()


def test_segunda_leitura_simultanea_espera_e_recebe_aviso_claro(monkeypatch):
    monkeypatch.setattr(arquivos, "ESPERA_FILA_S", 0.05)
    monkeypatch.setattr(arquivos, "_ler_isolado", lambda tipo, conteudo: {"ok": True})
    assert arquivos._LEITURA.acquire(timeout=1)  # outra leitura em andamento
    try:
        with pytest.raises(ArquivoRecusado, match="outro arquivo está sendo lido"):
            ler_arquivo(CSV, 1_000_000, isolado=True)
    finally:
        arquivos._LEITURA.release()
    assert ler_arquivo(CSV, 1_000_000, isolado=True)[1] == {"ok": True}  # livre de novo


def test_leitura_que_falha_libera_a_vez(monkeypatch):
    def quebra(tipo, conteudo):
        raise ArquivoRecusado("arquivo corrompido")
    monkeypatch.setattr(arquivos, "_ler_isolado", quebra)
    with pytest.raises(ArquivoRecusado, match="corrompido"):
        ler_arquivo(CSV, 1_000_000, isolado=True)
    assert arquivos._LEITURA.acquire(timeout=0)
    arquivos._LEITURA.release()


# ---- S26 --------------------------------------------------------------------------------------
def _marca(cid, hash_):
    return hashlib.sha256(f"{cid}:{hash_}".encode()).hexdigest()[:32]


def test_mesmo_arquivo_ao_mesmo_tempo_nao_entra_em_dobro(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    repo.alterar_carteira(cid, lambda a: {"importando": {_marca(cid, HASH_A): time.time()}})  # a outra aba no meio

    s, j, _, _ = importar(cli, cid, HASH_A, [mov("2026-03-10")])
    assert s == 403 and "já está sendo importado" in j["erro"]
    assert registros(cli, cid, "movimentacoes") == []
    assert _marca(cid, HASH_A) in repo.obter_carteira(cid)["importando"]  # a reserva da outra continua


def test_reserva_velha_nao_trava_e_importacao_libera_a_sua(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    repo.alterar_carteira(cid, lambda a: {"importando": {_marca(cid, HASH_A): time.time() - 3600}})  # queda antiga

    assert importar(cli, cid, HASH_A, [mov("2026-03-10")])[0] == 201
    assert repo.obter_carteira(cid)["importando"] == {}
    s, j, _, _ = importar(cli, cid, HASH_A, [mov("2026-03-10")])  # repetido depois: recusa de sempre
    assert s == 403 and "já foi importado" in j["erro"]
    assert repo.obter_carteira(cid)["importando"] == {}  # recusa também libera
