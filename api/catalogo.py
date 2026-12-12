"""V2-27: catálogo de referência de instrumentos B3 e instituições financeiras BR para autocomplete."""
from __future__ import annotations

INSTRUMENTOS: tuple[dict, ...] = (
    # Ações
    {"ticker": "ABEV3", "nome": "Ambev", "classe": "acao", "setor": "Consumo"},
    {"ticker": "CSAN3", "nome": "Cosan", "classe": "acao", "setor": "Energia"},
    {"ticker": "BBAS3", "nome": "Banco do Brasil", "classe": "acao", "setor": "Financeiro"},
    {"ticker": "BBDC4", "nome": "Bradesco PN", "classe": "acao", "setor": "Financeiro"},
    {"ticker": "BBSE3", "nome": "BB Seguridade", "classe": "acao", "setor": "Seguros"},
    {"ticker": "CMIG4", "nome": "Cemig PN", "classe": "acao", "setor": "Energia"},
    {"ticker": "CPLE6", "nome": "Copel PNB", "classe": "acao", "setor": "Energia"},
    {"ticker": "EGIE3", "nome": "Engie Brasil", "classe": "acao", "setor": "Energia"},
    {"ticker": "ELET3", "nome": "Eletrobras ON", "classe": "acao", "setor": "Energia"},
    {"ticker": "EMBR3", "nome": "Embraer", "classe": "acao", "setor": "Indústria"},
    {"ticker": "EQTL3", "nome": "Equatorial", "classe": "acao", "setor": "Energia"},
    {"ticker": "GGBR4", "nome": "Gerdau PN", "classe": "acao", "setor": "Siderurgia"},
    {"ticker": "ITSA4", "nome": "Itaúsa PN", "classe": "acao", "setor": "Financeiro"},
    {"ticker": "ITUB4", "nome": "Itaú Unibanco PN", "classe": "acao", "setor": "Financeiro"},
    {"ticker": "KLBN11", "nome": "Klabin Unit", "classe": "acao", "setor": "Papel e Celulose"},
    {"ticker": "LREN3", "nome": "Lojas Renner", "classe": "acao", "setor": "Varejo"},
    {"ticker": "PETR3", "nome": "Petrobras ON", "classe": "acao", "setor": "Petróleo e Gás"},
    {"ticker": "PETR4", "nome": "Petrobras PN", "classe": "acao", "setor": "Petróleo e Gás"},
    {"ticker": "PRIO3", "nome": "PRIO", "classe": "acao", "setor": "Petróleo e Gás"},
    {"ticker": "RADL3", "nome": "Raia Drogasil", "classe": "acao", "setor": "Saúde"},
    {"ticker": "RENT3", "nome": "Localiza", "classe": "acao", "setor": "Serviços"},
    {"ticker": "SANB11", "nome": "Santander Brasil Unit", "classe": "acao", "setor": "Financeiro"},
    {"ticker": "SBSP3", "nome": "Sabesp", "classe": "acao", "setor": "Saneamento"},
    {"ticker": "SUZB3", "nome": "Suzano", "classe": "acao", "setor": "Papel e Celulose"},
    {"ticker": "TAEE11", "nome": "Taesa Unit", "classe": "acao", "setor": "Energia"},
    {"ticker": "TOTS3", "nome": "Totvs", "classe": "acao", "setor": "Tecnologia"},
    {"ticker": "VALE3", "nome": "Vale", "classe": "acao", "setor": "Mineração"},
    {"ticker": "VIVT3", "nome": "Telefônica Brasil (Vivo)", "classe": "acao", "setor": "Telecom"},
    {"ticker": "WEGE3", "nome": "WEG", "classe": "acao", "setor": "Indústria"},
    # FIIs e Fiagros
    {"ticker": "ALZR11", "nome": "Alianza Trust Renda Imobiliária", "classe": "fii", "setor": "Híbrido"},
    {"ticker": "BTLG11", "nome": "BTG Pactual Logística", "classe": "fii", "setor": "Logística"},
    {"ticker": "CPTS11", "nome": "Capitânia Securities II", "classe": "fii", "setor": "Papel"},
    {"ticker": "HGLG11", "nome": "Pátria Logística", "classe": "fii", "setor": "Logística"},
    {"ticker": "HGRU11", "nome": "Pátria Renda Urbana", "classe": "fii", "setor": "Renda Urbana"},
    {"ticker": "KNCR11", "nome": "Kinea Rendimentos Imobiliários", "classe": "fii", "setor": "Papel"},
    {"ticker": "KNIP11", "nome": "Kinea Índices de Preços", "classe": "fii", "setor": "Papel"},
    {"ticker": "KNRI11", "nome": "Kinea Renda Imobiliária", "classe": "fii", "setor": "Híbrido"},
    {"ticker": "MXRF11", "nome": "Maxi Renda", "classe": "fii", "setor": "Papel"},
    {"ticker": "VISC11", "nome": "Vinci Shopping Centers", "classe": "fii", "setor": "Shoppings"},
    {"ticker": "XPML11", "nome": "XP Malls", "classe": "fii", "setor": "Shoppings"},
    {"ticker": "XPLG11", "nome": "XP Log", "classe": "fii", "setor": "Logística"},
    # ETFs
    {"ticker": "IRFM11", "nome": "It Now IRF-M P2", "classe": "etf", "setor": "Renda Fixa"},
    {"ticker": "BOVA11", "nome": "iShares Ibovespa", "classe": "etf", "setor": "Índice Brasil"},
    {"ticker": "DIVO11", "nome": "It Now IDIV", "classe": "etf", "setor": "Dividendos"},
    {"ticker": "HASH11", "nome": "Hashdex Nasdaq Crypto Index", "classe": "etf", "setor": "Cripto"},
    {"ticker": "IMAB11", "nome": "It Now IMA-B", "classe": "etf", "setor": "Renda Fixa"},
    {"ticker": "IVVB11", "nome": "iShares S&P 500", "classe": "etf", "setor": "Exterior"},
    {"ticker": "NASD11", "nome": "Trend ETF Nasdaq 100", "classe": "etf", "setor": "Exterior"},
    {"ticker": "SMAL11", "nome": "iShares Small Cap", "classe": "etf", "setor": "Small Caps"},
    {"ticker": "WRLD11", "nome": "Investo FTSE Global", "classe": "etf", "setor": "Exterior"},
    # BDRs
    {"ticker": "AAPL34", "nome": "Apple BDR", "classe": "bdr", "setor": "Tecnologia"},
    {"ticker": "AMZO34", "nome": "Amazon BDR", "classe": "bdr", "setor": "Tecnologia"},
    {"ticker": "GOGL34", "nome": "Alphabet (Google) BDR", "classe": "bdr", "setor": "Tecnologia"},
    {"ticker": "MSFT34", "nome": "Microsoft BDR", "classe": "bdr", "setor": "Tecnologia"},
    {"ticker": "NVDC34", "nome": "NVIDIA BDR", "classe": "bdr", "setor": "Tecnologia"},
)

INSTITUICOES: tuple[dict, ...] = (
    {"nome": "Tesouro Nacional", "conglomerado": "Tesouro Nacional", "tipo": "soberano", "fgc": False},
    {"nome": "Itaú Unibanco", "conglomerado": "Itaú", "tipo": "banco", "fgc": True},
    {"nome": "Bradesco", "conglomerado": "Bradesco", "tipo": "banco", "fgc": True},
    {"nome": "Banco do Brasil", "conglomerado": "Banco do Brasil", "tipo": "banco", "fgc": True},
    {"nome": "Caixa Econômica Federal", "conglomerado": "Caixa", "tipo": "banco", "fgc": True},
    {"nome": "Santander", "conglomerado": "Santander", "tipo": "banco", "fgc": True},
    {"nome": "BTG Pactual", "conglomerado": "BTG Pactual", "tipo": "banco", "fgc": True},
    {"nome": "Banco XP", "conglomerado": "XP", "tipo": "banco", "fgc": True},
    {"nome": "Nubank (Nu Financeira)", "conglomerado": "Nubank", "tipo": "banco", "fgc": True},
    {"nome": "Banco Inter", "conglomerado": "Inter", "tipo": "banco", "fgc": True},
    {"nome": "Banco C6", "conglomerado": "C6", "tipo": "banco", "fgc": True},
    {"nome": "PagBank (Banco Seguro)", "conglomerado": "PagBank", "tipo": "banco", "fgc": True},
    {"nome": "Banco Safra", "conglomerado": "Safra", "tipo": "banco", "fgc": True},
    {"nome": "Banco Daycoval", "conglomerado": "Daycoval", "tipo": "banco", "fgc": True},
    {"nome": "Banco Sofisa", "conglomerado": "Sofisa", "tipo": "banco", "fgc": True},
    {"nome": "Banco Pine", "conglomerado": "Pine", "tipo": "banco", "fgc": True},
    {"nome": "Banco BMG", "conglomerado": "BMG", "tipo": "banco", "fgc": True},
    {"nome": "Banco Pan", "conglomerado": "BTG Pactual", "tipo": "banco", "fgc": True},
    {"nome": "Banco ABC Brasil", "conglomerado": "ABC Brasil", "tipo": "banco", "fgc": True},
    {"nome": "Banco BV", "conglomerado": "BV", "tipo": "banco", "fgc": True},
    {"nome": "Banco Original", "conglomerado": "Original", "tipo": "banco", "fgc": True},
    {"nome": "Banrisul", "conglomerado": "Banrisul", "tipo": "banco", "fgc": True},
    {"nome": "Sicredi", "conglomerado": "Sicredi", "tipo": "cooperativa", "fgc": False},
    {"nome": "Sicoob", "conglomerado": "Sicoob", "tipo": "cooperativa", "fgc": False},
    {"nome": "XP Investimentos", "conglomerado": "XP", "tipo": "corretora", "fgc": False},
    {"nome": "Rico", "conglomerado": "XP", "tipo": "corretora", "fgc": False},
    {"nome": "Clear", "conglomerado": "XP", "tipo": "corretora", "fgc": False},
    {"nome": "Ágora Investimentos", "conglomerado": "Bradesco", "tipo": "corretora", "fgc": False},
    {"nome": "Genial Investimentos", "conglomerado": "Genial", "tipo": "corretora", "fgc": False},
    {"nome": "Órama / BTG", "conglomerado": "BTG Pactual", "tipo": "corretora", "fgc": False},
)


def _norm(texto: str) -> str:
    import unicodedata
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", texto or "") if not unicodedata.combining(c))
    return sem_acento.strip().lower()


def buscar_catalogo(q: str = "") -> dict:
    termo = _norm(q)
    if not termo:
        return {"instrumentos": [dict(x) for x in INSTRUMENTOS],
                "instituicoes": [dict(x) for x in INSTITUICOES]}
    inst = [dict(x) for x in INSTRUMENTOS
            if termo in _norm(x["ticker"]) or termo in _norm(x["nome"]) or termo in _norm(x["setor"])]
    bancos = [dict(x) for x in INSTITUICOES
              if termo in _norm(x["nome"]) or termo in _norm(x["conglomerado"]) or termo in _norm(x["tipo"])]
    return {"instrumentos": inst, "instituicoes": bancos}
