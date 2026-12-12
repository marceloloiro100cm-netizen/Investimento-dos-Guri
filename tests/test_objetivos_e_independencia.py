"""V2-24: múltiplos objetivos com recursos isolados, independência financeira ligada à carteira e diário."""
from conftest import token
from test_auditoria_qa import DONO, nova_carteira


def test_objetivos_multiplos_independencia_e_diario_na_api(ambiente):
    cli, repo, *_ = ambiente
    cid = nova_carteira(cli)
    # Cria patrimônio fictício de R$ 100.000 em renda fixa e ações.
    assert cli.chamar("POST", f"/api/carteiras/{cid}/registros/movimentacoes", DONO, {
        "data": "2026-01-05", "ticker": "ABCD3", "classe": "acao", "tipo": "C", "qtd": 1000, "preco": 100.0,
    })[0] == 201

    plano = {
        "objetivos": [
            {"nome": "Reserva", "valor_alvo": 50_000, "valor_alocado": 50_000, "prazo_meses": 12, "prioridade": "alta"},
            {"nome": "Trocar carro", "valor_alvo": 80_000, "valor_alocado": 30_000, "prazo_meses": 24, "prioridade": "media"},
        ],
        "independencia": {
            "gasto_mensal": 5_000, "taxa_retirada_aa": 0.04, "aporte_mensal": 3_000,
            "taxa_real_aa": 0.04, "descontar_objetivos": True,
        },
        "diario": [
            {"data": "2026-06-01", "titulo": "Separei reserva", "motivo": "Isolar 50 mil antes de investir em ações."},
        ],
    }
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/objetivos", DONO, plano)[0] == 200

    # Armazenado cifrado no repositório.
    bruto = repo.obter_registro(cid, "ativos", "objetivos")
    assert bruto is not None and "Trocar carro" not in str(bruto["dados"])

    s, r, *_ = cli.chamar("GET", f"/api/carteiras/{cid}/objetivos", DONO)
    assert s == 200
    assert r["patrimonio_total"] == 100_000.0
    assert r["total_alocado"] == 80_000.0
    assert r["patrimonio_livre"] == 20_000.0
    assert r["excesso_alocacao"] == 0.0 and r["alerta_alocacao"] is None
    assert r["objetivos"][0]["atingido"] is True and r["objetivos"][0]["aporte_necessario"] == 0.0
    assert r["objetivos"][1]["atingido"] is False and r["objetivos"][1]["aporte_necessario"] > 0
    assert r["independencia"]["patrimonio_base"] == 20_000.0
    assert r["independencia"]["patrimonio_alvo"] == 1_500_000.0
    assert r["independencia"]["anos"] is not None and r["independencia"]["anos"] > 0
    assert len(r["diario"]) == 1


def test_alerta_quando_objetivos_excedem_patrimonio_e_permissoes(ambiente):
    cli, *_ = ambiente
    cid = nova_carteira(cli)
    plano = {
        "objetivos": [{"nome": "Casa", "valor_alvo": 300_000, "valor_alocado": 50_000, "prazo_meses": 36}],
    }
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/objetivos", DONO, plano)[0] == 200
    s, r, *_ = cli.chamar("GET", f"/api/carteiras/{cid}/objetivos", DONO)
    assert s == 200 and r["excesso_alocacao"] == 50_000.0 and r["alerta_alocacao"] is not None

    # Leitor pode ler mas não alterar.
    leitor = token("u2", "leitor@exemplo.com")
    cli.chamar("POST", f"/api/carteiras/{cid}/convites", DONO, {"email": "leitor@exemplo.com", "papel": "leitor"})
    cli.chamar("GET", "/api/eu", leitor)
    assert cli.chamar("GET", f"/api/carteiras/{cid}/objetivos", leitor)[0] == 200
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/objetivos", leitor, plano)[0] == 403

    # Validação de dados inválidos -> 422.
    assert cli.chamar("PUT", f"/api/carteiras/{cid}/objetivos", DONO, {
        "objetivos": [{"nome": "Ruim", "valor_alvo": -10, "prazo_meses": 0}],
    })[0] == 422
