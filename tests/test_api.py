"""Fluxos da API de ponta a ponta, com foco em autenticação e autorização."""
import io

import openpyxl

from conftest import ADMIN, token

DONO = token("u1", ADMIN)
ESTRANHO = token("u9", "estranho@exemplo.com")


def planilha_b3_negociacao():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Data do Negócio", "Tipo de Movimentação", "Mercado", "Prazo/Vencimento", "Instituição",
               "Código de Negociação", "Quantidade", "Preço", "Valor"])
    ws.append(["10/01/2026", "Compra", "Mercado à Vista", "-", "CORRETORA X", "PETR4", 200, 38.0, 7600.0])
    ws.append(["15/02/2026", "Venda", "Mercado à Vista", "-", "CORRETORA X", "PETR4", 100, 42.0, 4200.0])
    ws.append(["05/03/2026", "Compra", "Mercado Fracionário", "-", "CORRETORA X", "VALE3F", 30, 60.0, 1800.0])
    ws.append(["06/03/2026", "Compra", "Opção de Compra", "-", "CORRETORA X", "PETRC400", 100, 1.0, 100.0])
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def nova_carteira(cli, tok=DONO, nome="Família"):
    s, j, _, _ = cli.chamar("POST", "/api/carteiras", tok, {"nome": nome})
    assert s == 201, j
    return j["id"]


def test_historico_da_carteira_com_datas_gravadas_pelo_firestore(ambiente):
    """Em produção o Firestore devolve datas como objetos (em, expira_em); a resposta tem de virar JSON."""
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    s, j, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/auditoria", DONO)
    assert s == 200, j
    assert j, "criar a carteira deveria registrar um evento"
    for evento in j:
        assert isinstance(evento["em"], (int, float))
        assert isinstance(evento["expira_em"], (int, float))


def test_saude_publica_e_cabecalhos(ambiente):
    cli, *_ = ambiente
    s, j, h, _ = cli.chamar("GET", "/api/saude")
    assert s == 200 and j == {"ok": True}
    assert h["cache-control"] == "no-store" and h["x-content-type-options"] == "nosniff"


def test_autenticacao_recusa_tudo_que_nao_e_login_google_valido(ambiente):
    cli, *_ = ambiente
    assert cli.chamar("GET", "/api/eu")[0] == 401
    assert cli.chamar("GET", "/api/eu", "lixo")[0] == 401
    assert cli.chamar("GET", "/api/eu", DONO, app_check=None)[0] == 401
    assert cli.chamar("GET", "/api/eu", DONO, app_check="falso")[0] == 401
    assert cli.chamar("GET", "/api/eu", token("u1", ADMIN, prov="password"))[0] == 401
    assert cli.chamar("GET", "/api/eu", token("u1", ADMIN, verificado=False))[0] == 401


def test_sem_convite_nao_entra(ambiente):
    cli, *_ = ambiente
    s, j, _, _ = cli.chamar("GET", "/api/eu", ESTRANHO)
    assert s == 403 and "convite" in j["erro"]


def test_admin_entra_e_cria_carteira(ambiente):
    cli, *_ = ambiente
    s, j, _, _ = cli.chamar("GET", "/api/eu", DONO)
    assert s == 200 and j["admin"] is True and j["carteiras"] == []
    cid = nova_carteira(cli)
    s, j, _, _ = cli.chamar("GET", "/api/eu", DONO)
    assert j["carteiras"][0]["id"] == cid and j["carteiras"][0]["papel"] == "dono"


def test_origem_estranha_e_rota_inexistente(ambiente):
    cli, *_ = ambiente
    assert cli.chamar("POST", "/api/carteiras", DONO, {"nome": "x"}, origem="https://mal.exemplo")[0] == 403
    assert cli.chamar("GET", "/api/nada", DONO)[0] == 404


def test_convite_exige_login_recente_e_isola_papeis(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    velho = token("u1", ADMIN, idade_s=3600)
    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/convites", velho, {"email": "Esposa@Exemplo.com", "papel": "leitor"})
    assert s == 401 and j["codigo"] == "reautenticar"
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "Esposa@Exemplo.com", "papel": "leitor"})[0] == 201
    esposa = token("u2", "esposa@exemplo.com")
    s, j, _, _ = cli.chamar("GET", "/api/eu", esposa)
    assert s == 200 and j["carteiras"] == [{"id": cid, "nome": "Família", "papel": "leitor"}]
    # leitor lê mas não grava
    assert cli.chamar("GET", f"/api/carteiras/{cid}/painel", esposa)[0] == 200
    mov = {"data": "2026-01-10", "ticker": "ITSA4", "classe": "acao", "tipo": "C", "qtd": 10, "preco": 10}
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", esposa, mov)[0] == 403
    # promovida a editora, grava
    assert cli.chamar("PATCH", f"/api/carteiras/{cid}/membros/u2", DONO, {"papel": "editor"})[0] == 200
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", esposa, mov)[0] == 201
    # editora não convida nem muda papéis
    assert cli.chamar("POST", f"/api/carteiras/{cid}/convites", esposa, {"email": "x@exemplo.com"})[0] == 403
    assert cli.chamar("PATCH", f"/api/carteiras/{cid}/membros/u1", esposa, {"papel": "leitor"})[0] == 403
    # quem não é membro não descobre que a carteira existe
    repo.salvar_acesso("estranho@exemplo.com", {"origem": "admin"})
    s, j, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", ESTRANHO)
    assert s == 403 and j["erro"] == "carteira não encontrada"
    s2, j2, _, _ = cli.chamar("GET", "/api/carteiras/nao-existe/painel", ESTRANHO)
    assert (s2, j2) == (s, j)


def test_ultimo_dono_nao_sai_e_carteira_apagada_some(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    s, j, _, _ = cli.chamar("DELETE", f"/api/carteiras/{cid}/membros/u1", DONO)
    assert s == 403 and "dono" in j["erro"]
    assert cli.chamar("POST", f"/api/carteiras/{cid}/apagar", DONO, {"confirmar": "outro"})[0] == 403
    assert cli.chamar("POST", f"/api/carteiras/{cid}/apagar", DONO, {"confirmar": "Família"})[0] == 200
    assert repo.obter_carteira(cid) is None


def test_importacao_b3_ponta_a_ponta_com_dados_cifrados(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    s, an, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/importacoes/analisar", DONO, planilha_b3_negociacao(),
                             cabecalhos={"x-arquivo-nome": "negociacao.xlsx"})
    assert s == 200, an
    assert an["formato"] == "b3_negociacao" and len(an["registros"]) == 3
    assert any("opções" in a for a in an["avisos"])
    vale = next(r for r in an["registros"] if r["ticker"] == "VALE3")  # fracionário vira o código cheio
    assert vale["classe"] == "acao"
    corpo = {"nome_arquivo": "negociacao.xlsx", "hash": an["hash"], "formato": an["formato"],
             "movimentacoes": an["registros"]}
    s, j, _, _ = cli.chamar("POST", f"/api/carteiras/{cid}/importacoes", DONO, corpo)
    assert s == 201 and j["movimentacoes"] == 3
    # repetir o mesmo arquivo é barrado
    assert cli.chamar("POST", f"/api/carteiras/{cid}/importacoes", DONO, corpo)[0] == 403
    # nada legível no banco
    for (c, col), docs in repo.registros.items():
        for d in docs.values():
            assert "PETR4" not in str(d) and "negociacao" not in str(d)
    s, p, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)
    pos = {x["ticker"]: x for x in p["posicoes"]}
    assert pos["PETR4"]["qtd"] == 100 and pos["PETR4"]["preco_medio"] == 38.0
    assert p["apuracao"][0]["mes"] == "2026-02" and p["apuracao"][0]["isento_acoes"] == 400.0
    # desfazer apaga tudo da importação
    s, lista, _, _ = cli.chamar("GET", f"/api/carteiras/{cid}/importacoes", DONO)
    s, j, _, _ = cli.chamar("DELETE", f"/api/carteiras/{cid}/importacoes/{lista[0]['id']}", DONO)
    assert s == 200 and j["apagados"] == 3
    assert cli.chamar("GET", f"/api/carteiras/{cid}/painel", DONO)[1]["posicoes"] == []


def test_ids_forjados_nao_chegam_ao_banco(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    assert cli.chamar("GET", "/api/carteiras/..%2F..%2Facessos/painel", DONO)[0] == 403
    assert cli.chamar("GET", "/api/carteiras/__x__/painel", DONO)[0] == 403
    assert cli.chamar("DELETE", f"/api/carteiras/{cid}/registros/movimentacoes/__nome__", DONO)[0] == 404
    assert cli.chamar("DELETE", f"/api/carteiras/{cid}/importacoes/..", DONO)[0] == 404


def test_validacao_estrita_dos_registros(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    url = f"/api/carteiras/{cid}/registros/movimentacoes"
    base = {"data": "2026-01-10", "ticker": "ITSA4", "classe": "acao", "tipo": "C", "qtd": 10, "preco": 10}
    assert cli.chamar("POST", url, DONO, {**base, "ticker": "<script>"})[0] == 422
    assert cli.chamar("POST", url, DONO, {**base, "extra": 1})[0] == 422
    assert cli.chamar("POST", url, DONO, {**base, "qtd": -1})[0] == 422
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/senhas", DONO, base)[0] == 404
    assert cli.chamar("POST", url, DONO, b"nao e json")[0] == 400


def test_exportacao_exige_login_recente_e_neutraliza_formulas(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    cli.chamar("POST", f"/api/carteiras/{cid}/registros/aplicacoes", DONO,
               {"nome": "=HYPERLINK(\"x\")", "tipo": "pos", "valor": 1000, "inicio": "2026-01-02", "vencimento": "2027-01-02"})
    assert cli.chamar("GET", f"/api/carteiras/{cid}/exportar?formato=csv", token("u1", ADMIN, idade_s=3600))[0] == 401
    s, _, h, corpo = cli.chamar("GET", f"/api/carteiras/{cid}/exportar?formato=csv", DONO)
    assert s == 200 and "attachment" in h["content-disposition"]
    assert "'=HYPERLINK" in corpo.decode()


def test_calculadoras(ambiente):
    cli, *_ = ambiente
    s, cat, _, _ = cli.chamar("GET", "/api/calculadoras", DONO)
    assert s == 200 and {c["nome"] for c in cat} >= {"renda_fixa", "irpf_mensal", "pgbl_vgbl"}
    s, r, _, _ = cli.chamar("POST", "/api/calculadoras/irpf_mensal", DONO, {"rendimento_tributavel": 5000})
    assert s == 200 and r["IR retido no mês"] == 0
    assert cli.chamar("POST", "/api/calculadoras/os_system", DONO, {})[0] == 404
    assert cli.chamar("POST", "/api/calculadoras/financiamento", DONO, {"principal": -1, "taxa_am": 1, "meses": 10})[0] == 422


def test_limite_de_requisicoes(ambiente):
    from conftest import Cliente, VerificadorFalso
    from config import carregar
    from cripto import Cofre, KmsLocal
    from main import criar_app
    from repositorio import RepositorioMemoria

    cfg = carregar({"GURI_MODO": "teste", "GURI_ADMINS": ADMIN, "GURI_ORIGENS": "https://a.b", "GURI_LIMITE_REQ_MIN": "5"})
    cli = Cliente(criar_app(cfg, RepositorioMemoria(), Cofre(KmsLocal()), VerificadorFalso(), ler_isolado=False))
    codigos = [cli.chamar("GET", "/api/eu", DONO)[0] for _ in range(7)]
    assert codigos[:5] == [200] * 5 and codigos[-1] == 429


def test_admin_libera_e_revoga_acesso(ambiente):
    cli, *_ = ambiente
    assert cli.chamar("POST", "/api/acessos", DONO, {"email": "filho@exemplo.com"})[0] == 201
    filho = token("u3", "filho@exemplo.com")
    assert cli.chamar("GET", "/api/eu", filho)[0] == 200
    assert cli.chamar("GET", "/api/acessos", filho)[0] == 403
    assert cli.chamar("POST", "/api/acessos/revogar", DONO, {"email": "filho@exemplo.com"})[0] == 200
    assert cli.chamar("GET", "/api/eu", filho)[0] == 403
    assert cli.chamar("POST", "/api/acessos/revogar", DONO, {"email": ADMIN})[0] == 403


def test_convite_cancelado_ou_membro_removido_perde_o_acesso_ao_app(ambiente):
    """QA-02: o acesso que veio de convite cai quando a pessoa fica sem carteira e sem convite."""
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    convidar = lambda c, email: cli.chamar("POST", f"/api/carteiras/{c}/convites", DONO, {"email": email, "papel": "leitor"})
    cancelar = lambda c, email: cli.chamar("POST", f"/api/carteiras/{c}/convites/cancelar", DONO, {"email": email})

    # convite por engano, cancelado antes do primeiro login: não entra mais
    assert convidar(cid, "engano@exemplo.com")[0] == 201
    assert cli.app.state.servicos.obter_acesso("engano@exemplo.com")
    s, j, _, _ = cancelar(cid, "engano@exemplo.com")
    assert s == 200 and j["acesso_revogado"] is True
    assert cli.app.state.servicos.obter_acesso("engano@exemplo.com") is None
    assert cli.chamar("GET", "/api/eu", token("u7", "engano@exemplo.com"))[0] == 403

    # convite pendente em outra carteira segura o acesso
    cid2 = nova_carteira(cli, nome="Outra")
    assert convidar(cid, "prima@exemplo.com")[0] == 201 and convidar(cid2, "prima@exemplo.com")[0] == 201
    assert cancelar(cid, "prima@exemplo.com")[1]["acesso_revogado"] is False
    s, j, _, _ = cli.chamar("GET", "/api/eu", token("u4", "prima@exemplo.com"))
    assert s == 200 and [c["id"] for c in j["carteiras"]] == [cid2]

    # membro removido que não tem outra carteira perde o acesso
    assert convidar(cid, "irmao@exemplo.com")[0] == 201
    irmao = token("u3", "irmao@exemplo.com")
    assert cli.chamar("GET", "/api/eu", irmao)[0] == 200
    s, j, _, _ = cli.chamar("DELETE", f"/api/carteiras/{cid}/membros/u3", DONO)
    assert s == 200 and j["acesso_revogado"] is True
    assert cli.chamar("GET", "/api/eu", irmao)[0] == 403

    # quem já tem carteira própria continua entrando (o administrador revoga em Acessos)
    assert convidar(cid, "tio@exemplo.com")[0] == 201
    tio = token("u5", "tio@exemplo.com")
    assert cli.chamar("GET", "/api/eu", tio)[0] == 200
    nova_carteira(cli, tio, "Do tio")
    assert cli.chamar("DELETE", f"/api/carteiras/{cid}/membros/u5", DONO)[1]["acesso_revogado"] is False
    assert cli.chamar("GET", "/api/eu", tio)[0] == 200

    # acesso liberado pelo administrador nunca cai sozinho
    repo.salvar_acesso("amigo@exemplo.com", {"origem": "admin"})
    assert convidar(cid, "amigo@exemplo.com")[0] == 201
    assert cancelar(cid, "amigo@exemplo.com")[1]["acesso_revogado"] is False
    assert cli.app.state.servicos.obter_acesso("amigo@exemplo.com")

    # apagar a carteira também limpa quem só tinha acesso por ela
    assert convidar(cid, "visita@exemplo.com")[0] == 201
    assert cli.chamar("POST", f"/api/carteiras/{cid}/apagar", DONO, {"confirmar": "Família"})[0] == 200
    assert cli.app.state.servicos.obter_acesso("visita@exemplo.com") is None
