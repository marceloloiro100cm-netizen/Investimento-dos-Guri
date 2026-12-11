"""S30 (e-mails cifrados no banco), S20 (Sair corta o token no servidor) e S17 (cota diária por pessoa)."""
import json

from config import carregar
from conftest import ADMIN, ORIGEM, Cliente, VerificadorFalso, token
from cripto import Cofre, KmsLocal
from main import criar_app
from repositorio import RepositorioMemoria
from servicos import hash_email
from test_api import planilha_b3_negociacao

DONO = token("u1", ADMIN)
TIO = token("u5", "tio@exemplo.com")


def nova_carteira(cli, tok=DONO, nome="Família"):
    return cli.chamar("POST", "/api/carteiras", tok, {"nome": nome})[1]["id"]


def banco_em_texto(repo) -> str:
    """Tudo o que o banco guarda sobre pessoas, como texto (chaves e valores)."""
    return json.dumps({"acessos": repo.acessos, "usuarios": repo.usuarios, "carteiras": repo.carteiras}, default=str)


def test_banco_nao_guarda_email_em_claro(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "tio@exemplo.com", "papel": "leitor"})[0] == 201
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "prima@exemplo.com", "papel": "leitor"})[0] == 201
    assert cli.chamar("GET", "/api/eu", TIO)[0] == 200  # aceita o convite

    texto = banco_em_texto(repo)
    assert "@exemplo.com" not in texto and hash_email("prima@exemplo.com") not in texto
    # a tela continua vendo os e-mails
    j = cli.chamar("GET", f"/api/carteiras/{cid}/membros", DONO)[1]
    assert sorted(m["email"] for m in j["membros"]) == [ADMIN, "tio@exemplo.com"]
    assert [(c["email"], c["por"]) for c in j["convites"]] == [("prima@exemplo.com", ADMIN)]
    assert [a["email"] for a in cli.chamar("GET", "/api/acessos", DONO)[1]] == ["prima@exemplo.com", "tio@exemplo.com"]


def test_dados_de_antes_da_cifra_continuam_valendo_e_sao_migrados(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    # como o banco estava antes: acesso pelo e-mail, convite pela chave antiga e lista de e-mails em claro
    repo.salvar_acesso("tio@exemplo.com", {"liberado_por": ADMIN, "origem": "convite", "carteira": cid, "em": 1e12})
    repo.alterar_carteira(cid, lambda c: {
        "emails": {"u1": ADMIN},
        "convites": {hash_email("tio@exemplo.com"): {"email": "tio@exemplo.com", "papel": "leitor", "por": ADMIN, "em": 1e12}},
        "convites_emails": ["tio@exemplo.com"]})

    s, j, _, _ = cli.chamar("GET", "/api/eu", TIO)
    assert s == 200 and [c["id"] for c in j["carteiras"]] == [cid]
    assert cli.chamar("GET", "/api/eu", DONO)[0] == 200  # o dono entra e a carteira dele é migrada

    assert "@exemplo.com" not in banco_em_texto(repo)
    membros = cli.chamar("GET", f"/api/carteiras/{cid}/membros", DONO)[1]["membros"]
    assert sorted(m["email"] for m in membros) == [ADMIN, "tio@exemplo.com"]


def test_convite_antigo_pendente_e_migrado_e_ainda_pode_ser_aceito(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    repo.salvar_acesso("tio@exemplo.com", {"liberado_por": ADMIN, "origem": "convite", "carteira": cid, "em": 1e12})
    repo.alterar_carteira(cid, lambda c: {
        "emails": {"u1": ADMIN},
        "convites": {hash_email("tio@exemplo.com"): {"email": "tio@exemplo.com", "papel": "editor", "por": ADMIN, "em": 1e12}},
        "convites_emails": ["tio@exemplo.com"]})
    assert cli.chamar("GET", "/api/eu", DONO)[0] == 200  # migra antes de o convidado entrar
    assert "@exemplo.com" not in json.dumps(repo.carteiras, default=str)

    s, j, _, _ = cli.chamar("GET", "/api/eu", TIO)
    assert s == 200 and j["carteiras"] == [{"id": cid, "nome": "Família", "papel": "editor"}]
    assert "@exemplo.com" not in banco_em_texto(repo)


def test_cancelar_convite_antigo_tira_o_acesso(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    repo.salvar_acesso("tio@exemplo.com", {"liberado_por": ADMIN, "origem": "convite", "carteira": cid, "em": 1e12})
    repo.alterar_carteira(cid, lambda c: {
        "convites": {hash_email("tio@exemplo.com"): {"email": "tio@exemplo.com", "papel": "leitor", "por": ADMIN, "em": 1e12}},
        "convites_emails": ["tio@exemplo.com"]})
    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/convites/cancelar", DONO, {"email": "tio@exemplo.com"})
    assert s == 200 and j["acesso_revogado"] is True
    assert cli.chamar("GET", "/api/eu", TIO)[0] == 403


def test_sair_corta_o_token_no_servidor(ambiente):
    cli, *_ = ambiente
    antes = token("u1", ADMIN, idade_s=30)
    assert cli.chamar("GET", "/api/eu", antes)[0] == 200
    assert cli.chamar("POST", "/api/sessao/sair", antes)[0] == 200
    s, j, _, _ = cli.chamar("GET", "/api/eu", antes)
    assert s == 401 and j["codigo"] == "login"
    depois = token("u1", ADMIN, idade_s=-2)  # entrou de novo
    assert cli.chamar("GET", "/api/eu", depois)[0] == 200


def test_cota_diaria_vale_para_rotas_caras(ambiente):
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM, "GURI_LIMITE_REQ_MIN": "1000",
                    "GURI_COTA_DIARIA": "10"})
    repo = RepositorioMemoria()
    cli = Cliente(criar_app(cfg, repo=repo, cofre=Cofre(KmsLocal()), verificador=VerificadorFalso(), ler_isolado=False))
    cid = nova_carteira(cli)
    analisar = lambda tok=DONO: cli.chamar("POST", f"/api/carteiras/{cid}/importacoes/analisar", tok, planilha_b3_negociacao(),
                                           {"x-arquivo-nome": "b3.xlsx"})[0]
    assert [analisar(), analisar()] == [200, 200]
    assert analisar() == 429
    assert cli.chamar("GET", f"/api/carteiras/{cid}/registros/movimentacoes", DONO)[0] == 200  # rota barata segue
    assert len(repo.cotas) == 1 and next(iter(repo.cotas)).startswith("u1_")


# --- correções da revisão de segurança --------------------------------------------------------
def test_instancia_que_perde_a_corrida_usa_a_chave_gravada():
    """Duas instâncias criam a chave dos e-mails ao mesmo tempo: a que grava depois descarta a sua."""
    from seguranca.emails import Emails
    kms, repo = KmsLocal(), RepositorioMemoria()
    vencedora = Emails(Cofre(kms), repo)
    indice_certo = vencedora.indice("tio@exemplo.com")  # grava a chave em repo.sistema
    gravada = repo.sistema.pop("emails")
    original = repo.criar_sistema_se_faltar

    def criar_depois_da_outra(nome, dados):  # a perdedora leu vazio, mas a vencedora gravou antes dela
        repo.sistema[nome] = gravada
        return original(nome, dados)
    repo.criar_sistema_se_faltar = criar_depois_da_outra
    perdedora = Emails(Cofre(kms), repo)
    assert perdedora.indice("tio@exemplo.com") == indice_certo


def test_migracao_nao_ressuscita_acesso_revogado_no_meio(ambiente):
    cli, repo, *_ = ambiente
    sv = cli.app.state.servicos
    repo.salvar_acesso("tio@exemplo.com", {"liberado_por": ADMIN, "origem": "admin", "em": 1e12})
    ler_antes = repo.obter_acesso

    def ler(chave):
        a = ler_antes(chave)
        if chave == "tio@exemplo.com" and a:
            repo.remover_acesso("tio@exemplo.com")  # o administrador revoga entre a leitura e a migração
        return a
    repo.obter_acesso = ler
    assert sv.obter_acesso("tio@exemplo.com") is None
    repo.obter_acesso = ler_antes
    assert cli.chamar("GET", "/api/eu", TIO)[0] == 403


def test_email_cifrado_copiado_para_outra_carteira_nao_abre(ambiente):
    cli, repo, *_ = ambiente
    a, b = nova_carteira(cli), nova_carteira(cli, nome="Outra")
    repo.alterar_carteira(b, lambda c: {"emails": {"u1": repo.carteiras[a]["emails"]["u1"]}})
    membros = cli.chamar("GET", f"/api/carteiras/{b}/membros", DONO)[1]["membros"]
    assert [m["email"] for m in membros] == ["(e-mail ilegível)"]


def test_auditoria_usa_marca_secreta_e_nao_o_hash_do_email(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "tio@exemplo.com", "papel": "leitor"})
    evento = next(e for e in repo.auditoria if e["acao"] == "convite_enviado")
    marca = evento["detalhe"]["convidado"]
    assert marca != hash_email("tio@exemplo.com") and marca == cli.app.state.servicos.emails.pseudonimo("tio@exemplo.com")


def test_reautenticacao_pedida_nao_gasta_cota(ambiente):
    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": ORIGEM, "GURI_LIMITE_REQ_MIN": "1000",
                    "GURI_COTA_DIARIA": "10"})
    repo = RepositorioMemoria()
    cli = Cliente(criar_app(cfg, repo=repo, cofre=Cofre(KmsLocal()), verificador=VerificadorFalso(), ler_isolado=False))
    cid = nova_carteira(cli)
    velho = token("u1", ADMIN, idade_s=3600)
    for _ in range(5):
        assert cli.chamar("GET", f"/api/carteiras/{cid}/exportar?formato=csv", velho)[0] == 401
    assert repo.cotas == {}
