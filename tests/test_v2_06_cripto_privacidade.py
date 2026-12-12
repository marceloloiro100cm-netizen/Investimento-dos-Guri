"""V2-06: inventário LGPD, exclusão durável anti-ressurreição e versões KMS / cache de DEK.

Todos os dados, carteiras, e-mails e lançamentos abaixo são fictícios.
"""
import copy
import json
import os
import time

import pytest

from config import carregar
from conftest import ADMIN, ORIGEM, Cliente, VerificadorFalso, token
from cripto import Cofre, ErroCripto, KmsLocal, aad_registro
from main import criar_app
from repositorio import RepositorioMemoria
from seguranca import Identidade
from seguranca.exclusoes import RETENCAO_LAPIDE_S, extrair_lapides_auditoria, reaplicar_exclusoes

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DONO = token("u1", ADMIN)


def _ambiente_v206(ttl_s: float = 300, max_cache: int = 64):
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM, "GURI_LIMITE_REQ_MIN": "1000"})
    kms = KmsLocal()
    cofre = Cofre(kms, ttl_s=ttl_s, max_cache=max_cache)
    repo = RepositorioMemoria()
    app = criar_app(cfg, repo=repo, cofre=cofre, verificador=VerificadorFalso(), ler_isolado=False)
    return Cliente(app), repo, cofre, kms


# --- Versões KMS e re-wrap de DEK --------------------------------------------------------------
def test_rotacao_kms_e_rewrap_preservam_dados_quando_versao_antiga_desativada():
    cli, repo, cofre, kms = _ambiente_v206()
    cid_rewrap = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "Carteira Rotacionada"})[1]["id"]
    cid_antiga = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "Carteira Sem Rewrap"})[1]["id"]

    assert repo.carteiras[cid_rewrap]["kms_versao"] == "local/cryptoKeyVersions/1"
    assert repo.sistema["emails"]["kms_versao"] == "local/cryptoKeyVersions/1"

    mov = {"data": "2026-02-10", "ticker": "PETR4", "classe": "acao", "tipo": "C", "qtd": 10, "preco": 35.0}
    assert cli.chamar("POST", f"/api/carteiras/{cid_rewrap}/registros/movimentacoes", DONO, mov)[0] == 201
    assert cli.chamar("POST", f"/api/carteiras/{cid_antiga}/registros/movimentacoes", DONO, mov)[0] == 201

    # Rotação do KMS para v2 (equivalente à rotação de 90 dias no Cloud KMS)
    nova_v = kms.rotacionar()
    assert nova_v == "local/cryptoKeyVersions/2"

    # Antes do re-wrap, registros antigos continuam legíveis via v1
    cofre.limpar_cache()
    assert len(cli.chamar("GET", f"/api/carteiras/{cid_rewrap}/registros/movimentacoes", DONO)[1]) == 1

    # Re-embrulha a DEK da primeira carteira e a do subsistema de e-mails
    sv = cli.app.state.servicos
    ident = Identidade(uid="u1", email=ADMIN, nome="marcelo", auth_time=int(time.time()))
    res = sv.reembrulhar_chave_carteira(ident, cid_rewrap)
    assert res == {"reembrulhada": True, "kms_versao": "local/cryptoKeyVersions/2"}
    assert repo.carteiras[cid_rewrap]["kms_versao"] == "local/cryptoKeyVersions/2"
    # Segunda chamada é no-op pois já está na versão primária
    assert sv.reembrulhar_chave_carteira(ident, cid_rewrap)["reembrulhada"] is False
    ver_email, mudou_email = sv.emails.reembrulhar_chave()
    assert mudou_email is True and ver_email == "local/cryptoKeyVersions/2"

    # Desativa a v1 no KMS e limpa cache: carteira re-embrulhada abre normalmente; a antiga falha fechado
    kms.desativar_versao(1)
    cofre.limpar_cache()

    s_ok, regs, _, _ = cli.chamar("GET", f"/api/carteiras/{cid_rewrap}/registros/movimentacoes", DONO)
    assert s_ok == 200 and len(regs) == 1 and regs[0]["ticker"] == "PETR4"

    s_fail, j_fail, _, _ = cli.chamar("GET", f"/api/carteiras/{cid_antiga}/registros/movimentacoes", DONO)
    assert s_fail == 500 and "abrir os dados" in j_fail["erro"]


# --- Cache de DEK endurecido (digest + TTL + LRU + limites) ------------------------------------
def test_prontidao_apos_rotacao_nao_altera_cache_de_deks():
    cli, _, cofre, kms = _ambiente_v206()
    cofre.nova_dek_com_versao("carteira-teste")
    kms.rotacionar()
    antes = cofre.cache_info()
    assert antes["tamanho"] > 0
    s, j, _, _ = cli.chamar("GET", "/api/saude/pronto", DONO)
    assert s == 200 and j["dependencias"] == {"banco": "ok", "kms": "ok"}
    assert cofre.cache_info() == antes


def test_cache_dek_chaveado_por_digest_pega_adulteracao_e_respeita_ttl_lru():
    kms = KmsLocal()
    chamadas = {"decifrar": 0}
    original = kms.decifrar_com_info

    def contar(cifrado, aad):
        chamadas["decifrar"] += 1
        return original(cifrado, aad)

    kms.decifrar_com_info = contar
    cofre = Cofre(kms, ttl_s=60, max_cache=2)
    dek1, dek1_b64, _ = cofre.nova_dek_com_versao("c1")

    # Acerto no cache (zero chamadas ao KMS)
    assert cofre.abrir_dek("c1", dek1_b64) == dek1
    assert chamadas["decifrar"] == 0 and cofre.cache_info()["acertos"] == 1

    # Adulterar dek_cifrada causa MISS imediato no cache e falha fechado no KMS
    adulterada = dek1_b64[:-4] + ("AAAA" if not dek1_b64.endswith("AAAA") else "BBBB")
    with pytest.raises(ErroCripto):
        cofre.abrir_dek("c1", adulterada)
    assert chamadas["decifrar"] == 1

    # LRU com max_cache=2: c1 é tocada, c2 entra, c3 expulsa c2 (c1 permanece pois foi usada por último)
    _, dek2_b64, _ = cofre.nova_dek_com_versao("c2")
    assert cofre.abrir_dek("c1", dek1_b64) == dek1  # renova c1 como mais recente
    _, dek3_b64, _ = cofre.nova_dek_com_versao("c3")
    assert cofre.cache_info()["tamanho"] == 2
    antes = chamadas["decifrar"]
    assert cofre.abrir_dek("c1", dek1_b64) == dek1
    assert chamadas["decifrar"] == antes  # c1 ainda no cache
    cofre.abrir_dek("c2", dek2_b64)
    assert chamadas["decifrar"] == antes + 1  # c2 tinha sido expulsa

    # TTL curto expira e força nova consulta ao KMS
    cofre_curto = Cofre(kms, ttl_s=0.02, max_cache=4)
    _, d_b64, _ = cofre_curto.nova_dek_com_versao("cx")
    time.sleep(0.05)
    antes_ttl = chamadas["decifrar"]
    cofre_curto.abrir_dek("cx", d_b64)
    assert chamadas["decifrar"] == antes_ttl + 1
    assert cofre_curto.cache_info()["expiracoes"] >= 1

    # Falha fechada em parâmetros inválidos
    with pytest.raises(ValueError):
        Cofre(kms, ttl_s=0)
    with pytest.raises(ValueError):
        Cofre(kms, max_cache=-1)


# --- Exclusão durável anti-ressurreição (lápides + restore simulado) ---------------------------
def test_exclusao_duravel_impede_ressurreicao_apos_restore_de_backup(capsys):
    cli, repo, cofre, kms = _ambiente_v206()
    cid_apagar = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "Apagar"})[1]["id"]
    cid_manter = cli.chamar("POST", "/api/carteiras", DONO, {"nome": "Manter"})[1]["id"]

    mov = {"data": "2026-03-01", "ticker": "ITSA4", "classe": "acao", "tipo": "C", "qtd": 100, "preco": 10.5}
    assert cli.chamar("POST", f"/api/carteiras/{cid_apagar}/registros/movimentacoes", DONO, mov)[0] == 201
    assert cli.chamar("POST", f"/api/carteiras/{cid_manter}/registros/movimentacoes", DONO, mov)[0] == 201

    # Retrato de "backup" tirado ANTES da exclusão da primeira carteira
    backup_carteiras = copy.deepcopy(repo.carteiras)
    backup_registros = copy.deepcopy(repo.registros)
    backup_sistema = copy.deepcopy(repo.sistema)
    backup_usuarios = copy.deepcopy(repo.usuarios)
    capsys.readouterr()  # limpa logs anteriores

    # Dono apaga a primeira carteira
    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid_apagar}/apagar", DONO, {"confirmar": "Apagar"})
    assert s == 200 and j == {"ok": True}
    saida_auditoria = capsys.readouterr().out

    # Lápide gravada no banco sem PII/dados financeiros e com retenção >= 14 semanas (105 dias)
    lapide = repo.obter_exclusao(cid_apagar)
    assert lapide is not None
    assert lapide["id"] == cid_apagar and lapide["tipo"] == "carteira"
    assert lapide["retencao_ate"] - lapide["apagada_em"] == pytest.approx(RETENCAO_LAPIDE_S, abs=1)
    assert ADMIN not in json.dumps(lapide) and "Apagar" not in json.dumps(lapide)

    # Espelho de auditoria externo (bucket 400 dias) contém a lápide extraível
    lapides_extraidas = extrair_lapides_auditoria(saida_auditoria.splitlines() + ["lixo-ignorado", "{invalido"])
    assert len(lapides_extraidas) == 1 and lapides_extraidas[0]["id"] == cid_apagar

    # Simula RESTORE de backup antigo em um banco novo: a carteira apagada volta no snapshot!
    repo_restaurado = RepositorioMemoria()
    repo_restaurado.carteiras = copy.deepcopy(backup_carteiras)
    repo_restaurado.registros = copy.deepcopy(backup_registros)
    repo_restaurado.sistema = copy.deepcopy(backup_sistema)
    repo_restaurado.usuarios = copy.deepcopy(backup_usuarios)
    assert repo_restaurado.obter_carteira(cid_apagar) is not None  # ressuscitou no backup bruto

    # Camada 1 (falha fechada): se a lápide já existe em exclusoes, a API recusa e oculta mesmo antes da purga
    repo_restaurado.registrar_exclusao(cid_apagar, lapide)
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM, "GURI_LIMITE_REQ_MIN": "1000"})
    cofre_rest = Cofre(kms)
    cli_rest = Cliente(criar_app(cfg, repo=repo_restaurado, cofre=cofre_rest, verificador=VerificadorFalso(), ler_isolado=False))
    assert cli_rest.chamar("GET", f"/api/carteiras/{cid_apagar}", DONO)[0] == 403
    eu_ids = [c["id"] for c in cli_rest.chamar("GET", "/api/eu", DONO)[1]["carteiras"]]
    assert cid_apagar not in eu_ids and cid_manter in eu_ids

    # Camada 2 (reconciliação pós-restore via logs externos): purga definitiva e idempotente
    repo_restaurado.exclusoes.clear()  # simula backup anterior à criação da lápide
    rel1 = reaplicar_exclusoes(repo_restaurado, cofre_rest, lapides_extraidas)
    assert rel1["purgadas"] == [cid_apagar] and rel1["ja_ausentes"] == []
    assert repo_restaurado.obter_carteira(cid_apagar) is None
    assert repo_restaurado.listar_registros(cid_apagar, "movimentacoes") == []
    assert repo_restaurado.obter_exclusao(cid_apagar) is not None

    # Segunda execução é idempotente
    rel2 = reaplicar_exclusoes(repo_restaurado, cofre_rest, lapides_extraidas)
    assert rel2["purgadas"] == [] and rel2["ja_ausentes"] == [cid_apagar]

    # Carteira não excluída continua 100% íntegra e legível com AAD válido
    s_m, movs_m, _, _ = cli_rest.chamar("GET", f"/api/carteiras/{cid_manter}/registros/movimentacoes", DONO)
    assert s_m == 200 and len(movs_m) == 1 and movs_m[0]["ticker"] == "ITSA4"


def test_extrair_lapides_aceita_envelope_cloud_logging():
    cid = "a" * 24
    envelope = json.dumps({"jsonPayload": {"guri_auditoria": {
        "acao": "carteira_apagada", "carteira": cid, "em": 1700000000.0,
        "detalhe": {"lapide": {"tipo": "carteira", "id": cid, "apagada_em": 1700000000.0}},
    }}})
    lapides = extrair_lapides_auditoria([envelope])
    assert len(lapides) == 1 and lapides[0]["id"] == cid and lapides[0]["apagada_em"] == 1700000000.0


# --- Inventário LGPD e consistência documental -------------------------------------------------
def test_inventario_lgpd_e_docs_seguranca_coerentes_com_codigo():
    inv = open(os.path.join(RAIZ, "docs", "INVENTARIO_DADOS_LGPD.md"), encoding="utf-8").read()
    assert "Não é parecer jurídico" in inv
    for col in ("acessos", "usuarios", "carteiras", "movimentacoes", "proventos", "aplicacoes",
                "importacoes", "ativos", "planos", "auditoria", "cotas", "exclusoes", "sistema/emails"):
        assert col in inv, f"coleção ausente no inventário LGPD: {col}"

    seg = open(os.path.join(RAIZ, "docs", "SEGURANCA.md"), encoding="utf-8").read()
    assert "acessos/{email}" not in seg
    assert "exclusoes/{id}" in seg and "INVENTARIO_DADOS_LGPD.md" in seg

    priv = open(os.path.join(RAIZ, "web", "privacidade.html"), encoding="utf-8").read()
    assert "<script" not in priv.lower()
    assert "metadados da importação" in priv and "15 semanas" in priv


def test_script_reaplicar_exclusoes_roda_em_simulacao_por_padrao(tmp_path, capsys):
    import importlib.util
    spec = importlib.util.spec_from_file_location(
        "reaplicar_exclusoes_cli", os.path.join(RAIZ, "scripts", "reaplicar_exclusoes.py")
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    cid = "b" * 24
    log_arq = tmp_path / "auditoria.ndjson"
    log_arq.write_text(
        json.dumps({"guri_auditoria": {"acao": "carteira_apagada", "carteira": cid, "em": 1700000000.0}}) + "\n",
        encoding="utf-8",
    )
    assert mod.main(["--logs-auditoria", str(log_arq)]) == 0
    saida = json.loads(capsys.readouterr().out)
    assert saida == {"modo": "simulacao", "lapides_encontradas": 1, "ids": [cid]}
