"""V2-35: Camada de IA Educativa opt-in, 100% local/determinística, CVM-safe e LGPD-safe.

Regras obrigatórias:
- Opera exclusivamente na faixa descritiva/educativa (Res. CVM 19/2021, art. 1º, §2º).
- Anonimiza estruturalmente o contexto antes de passar a qualquer provedor (sem PII, nomes, tickers ou R$).
- Aplica guardrail CVM pré e pós-processamento para qualquer implementação de ProvedorIAEducativa.
- Provedor padrão 100% local, sem chamadas externas.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Any, Literal, Protocol

TopicoIA = Literal[
    "resumo_patrimonio",
    "diversificacao_e_liquidez",
    "passivos_e_endividamento",
    "previdencia_pgbl_vgbl",
    "exposicao_exterior",
    "duvida_conceito",
]

LIMITE_REGULATORIO_IA: dict[str, Any] = {
    "tipo": "explicacao_educativa",
    "escopo_cvm": "descritivo_educativo_res_cvm_19_art_1_par_2",
    "parecer_juridico_cvm": "pendente",
    "nao_e_recomendacao": True,
    "nao_executa_ordens": True,
    "envio_externo_padrao": False,
    "texto": (
        "Explicação educativa e resumo descritivo dos dados informados; não é consultoria, "
        "análise de valores mobiliários nem recomendação individual de investimento "
        "(Res. CVM 19/2021 e 20/2021) e não substitui profissional autorizado."
    ),
    "dossie": "docs/DOSSIE_CVM_ASSESSORIA.md",
}

TOPICOS_PERMITIDOS_TEXTO = [
    "Resumo descritivo da composição percentual do patrimônio",
    "Conceitos de diversificação e liquidez dos bens informados",
    "Diferença entre patrimônio bruto, passivos e índice de endividamento",
    "Diferenças gerais entre PGBL, VGBL e tabelas tributárias",
    "Conceito de exposição cambial e uso de câmbio manual",
    "Dúvidas sobre conceitos financeiros do glossário interno",
]

BLOCOS_COMPOSICAO = (
    "renda_variavel_b3",
    "renda_fixa_br",
    "imovel",
    "previdencia",
    "exterior",
    "outros_bens",
)

ROTULOS_BLOCO_EDUCATIVO = {
    "renda_variavel_b3": "renda variável (B3)",
    "renda_fixa_br": "renda fixa",
    "imovel": "imóveis",
    "previdencia": "previdência (PGBL/VGBL)",
    "exterior": "bens no exterior",
    "outros_bens": "outros bens",
}

_PRODUTOS_INVEST = (
    r"(?:acao|acoes|fii|fiis|etf|etfs|bdr|bdrs|fundo|fundos|cdb|cdbs|"
    r"lci|lcis|lca|lcas|cri|cris|cra|cras|debenture|debentures|"
    r"tesouro(?:\s+direto)?|pgbl|vgbl|previdencia|renda\s+fixa|renda\s+variavel|"
    r"titulo|titulos|ativo|ativos|investimento|investimentos|carteira)"
)

_VERBOS_OPERACAO = (
    r"(?:comprar|vender|resgatar|aplicar|investir|trocar|manter|"
    r"alocar|aportar|colocar|escolher|montar)"
)

_RE_REFERENCIA_INTERNA = re.compile(r"^(?:glossario\.html(?:#[a-z0-9-]+)?|#/[a-z0-9/_-]+)$")

# A mesma avaliação de conveniência ou momento é vedada na pergunta e na resposta.
_PADROES_CONVENIENCIA = (
    re.compile(rf"\b(?:vale a pena|compensa)\s+(?:{_VERBOS_OPERACAO}|entrar|sair)\b"),
    re.compile(
        r"\b(?:hora|momento)\s+(?:cert[oa]\s+|ideal\s+|boa\s+|bom\s+)?(?:de|para|pra)\s+"
        rf"(?:{_VERBOS_OPERACAO}|entrar|sair)\b"
    ),
    re.compile(
        rf"\b(?:vale a pena|compensa)\b.{{0,25}}\b(?:{_PRODUTOS_INVEST}|[a-z]{{4}}\d{{1,2}})\b"
    ),
    re.compile(
        rf"\b(?:{_PRODUTOS_INVEST}|[a-z]{{4}}\d{{1,2}})\b.{{0,20}}\b(?:vale a pena|compensa)\b"
    ),
)

_PADROES_RECOMENDACAO = (
    *_PADROES_CONVENIENCIA,
    re.compile(rf"\b(?:devo|preciso)\s+{_VERBOS_OPERACAO}\b"),
    re.compile(
        r"\b(?:quanto|como|onde)\s+(?:devo\s+|posso\s+|preciso\s+)?"
        r"(?:investir|aplicar|alocar|aportar|colocar|distribuir|dividir|escolher)\b"
    ),
    re.compile(
        r"\b(?:me\s+)?(?:recomend[ae]\w*|indica\w*|indique\w*|sugere\w*|sugir\w*)\b"
        rf".{{0,40}}\b(?:{_PRODUTOS_INVEST}|[a-z]{{4}}\d{{1,2}})\b"
    ),
    re.compile(
        r"\b(?:voce|vc|me)\s+(?:recomenda|recomendaria|recomendem?|indica|indicaria|indiquem?|"
        r"sugere|sugeriria|sugiram?)\b"
    ),
    re.compile(
        rf"\b(?:melhor|melhores)\b.{{0,35}}\b(?:{_PRODUTOS_INVEST}|[a-z]{{4}}\d{{1,2}})\b"
    ),
    re.compile(
        rf"\b(?:{_PRODUTOS_INVEST}|[a-z]{{4}}\d{{1,2}})\b.{{0,25}}\b(?:e\s+melhor|melhor\s+para\s+mim)\b"
    ),
    re.compile(rf"\b(?:qual|quais)\b.{{0,50}}\b{_VERBOS_OPERACAO}\b"),
    re.compile(
        rf"\b(?:qual|quais)\b.{{0,45}}\b{_PRODUTOS_INVEST}\b.{{0,25}}\b(?:para mim|escolho|compro|vendo|invisto|aplico)\b"
    ),
    re.compile(
        r"\b(?:monte|monta|montar|crie|cria|faca|faz|elabore)\s+(?:uma\s+|minha\s+|a\s+)?carteira\b"
    ),
    re.compile(
        r"\b(?:o que fazer com|vai subir|vai cair|previsao de preco|preco[\s-]alvo|"
        r"garante retorno|retorno garantido)\b"
    ),
    re.compile(r"\b(?:comprar|vender|trocar|manter|aplicar|investir|aportar)\b.{0,20}\b[a-z]{4}\d{1,2}\b"),
    re.compile(r"\b[a-z]{4}\d{1,2}\b.{0,20}\b(?:comprar|vender|trocar|manter)\b"),
)

_PADROES_SAIDA_PROIBIDOS = (
    *_PADROES_CONVENIENCIA,
    re.compile(
        rf"(?:^|[.;:!?]\s+|\s)(?:compre|venda)\s+"
        rf"(?:agora|ja|hoje|suas?|seus?|este|esta|esse|essa|o|a|os|as|"
        rf"\d[\d.,]*\s+(?:cotas?|acoes?|unidades?|titulos?|papeis)|"
        rf"{_PRODUTOS_INVEST}|[a-z]{{4}}\d{{1,2}})\b"
    ),
    re.compile(
        r"\b(?:recomendo|recomendamos|sugiro|sugerimos|indico|indicamos|aconselho|aconselhamos)\b"
        r"(?!\s+(?:consultar|conferir|verificar|ler|revisar|estudar|simular))"
    ),
    re.compile(
        r"\b(?:voce\s+)?(?:deve|deveria|precisa)\s+"
        r"(?:comprar|vender|resgatar|aplicar|investir|alocar|aportar|trocar|manter|migrar)\b"
    ),
    re.compile(
        r"(?:^|[.;:!?]\s+|\s)(?:aloque|aporte|aplique|invista|migre|rebalanceie)\s+"
        r"(?:(?:\d+(?:[.,]\d+)?\s*%|r\$\s*[\d.,]+|[\w-]+)\s+){0,3}(?:em|para|no|na|nos|nas)\b"
    ),
    re.compile(
        r"(?:^|[.;:!?]\s+|\s)troque\s+(?:(?:seu|sua|seus|suas|o|a|os|as)\s+)?"
        rf"(?:{_PRODUTOS_INVEST}|[a-z]{{4}}\d{{1,2}})\b"
    ),
    re.compile(r"\binvista em\b"),
    re.compile(r"\b(?:preco[\s-]alvo|retorno garantido|lucro garantido|rentabilidade garantida)\b"),
)

_CONCEITOS_CURADOS: list[tuple[tuple[str, ...], str, str, list[str], list[str]]] = [
    (
        ("patrimonio liquido", "patrimonio bruto"),
        "Patrimônio líquido",
        "Patrimônio líquido é o total de bens e investimentos (patrimônio bruto) menos o saldo devedor de dívidas e financiamentos (passivos).",
        [
            "Quando o saldo devedor supera o valor dos bens, o patrimônio líquido fica negativo.",
            "Avaliar bens fora da B3 com datas atualizadas ajuda a manter o retrato fiel.",
        ],
        ["glossario.html#reserva"],
    ),
    (
        ("liquidez",),
        "Liquidez",
        "Liquidez indica a facilidade e a rapidez com que um bem ou investimento pode ser convertido em dinheiro sem perda relevante de valor.",
        [
            "Alta liquidez permite resgate rápido (ex.: reserva de emergência); baixa liquidez exige mais tempo para conversão em dinheiro (ex.: imóveis).",
            "A classificação de liquidez dos bens fora da B3 neste app é informada pelo próprio usuário.",
        ],
        ["glossario.html#reserva"],
    ),
    (
        ("pgbl",),
        "PGBL (Plano Gerador de Benefício Livre)",
        "No PGBL, as contribuições podem abater até 12% da renda bruta tributável na declaração completa do IR, e o imposto no resgate incide sobre o valor total.",
        [
            "A escolha entre tabela progressiva e regressiva depende do prazo previsto e da renda tributável no resgate.",
            "Use a calculadora interna de PGBL vs. VGBL para simular cenários educativos.",
        ],
        ["glossario.html#pgbl-vgbl", "#/calculadoras"],
    ),
    (
        ("vgbl",),
        "VGBL (Vida Gerador de Benefício Livre)",
        "No VGBL não há dedução anual no IR, e no resgate o imposto incide apenas sobre o rendimento acumulado.",
        [
            "Costuma ser comparado ao PGBL por quem usa declaração simplificada ou já atingiu o limite de 12% da renda tributável.",
            "Use a calculadora interna de PGBL vs. VGBL para visualizar exemplos numéricos educativos.",
        ],
        ["glossario.html#pgbl-vgbl", "#/calculadoras"],
    ),
    (
        ("cambio", "cambial", "dolar", "exterior"),
        "Exposição cambial e câmbio manual",
        "Exposição cambial é a parcela do patrimônio vinculada a moedas estrangeiras, cujo valor em reais varia conforme a taxa de câmbio.",
        [
            "Na 1ª fatia do Patrimônio Ampliado, o câmbio dos bens no exterior é informado manualmente e não reflete cotação em tempo real.",
            "Atualizar periodicamente a taxa de referência evita distorções no retrato consolidado.",
        ],
        ["glossario.html#bdr"],
    ),
    (
        ("diversificacao", "concentracao"),
        "Diversificação",
        "Diversificação é a distribuição do patrimônio entre diferentes classes, prazos, emissores e moedas para reduzir a dependência de um único fator.",
        [
            "Analisar a composição percentual entre carteira financeira e bens fora da B3 ajuda a enxergar concentrações.",
            "A diversificação não elimina oscilações nem garante retorno.",
        ],
        ["glossario.html#perfil"],
    ),
    (
        ("fgc",),
        "FGC (Fundo Garantidor de Créditos)",
        "O FGC é uma entidade privada que garante depósitos e títulos elegíveis (como CDB, LCI e LCA) até limites regulamentares por CPF e por conglomerado financeiro.",
        [
            "Ações, FIIs, ETFs, Tesouro Direto, CRI, CRA e debêntures não contam com cobertura do FGC.",
            "Os limites vigentes devem sempre ser conferidos na fonte oficial do FGC.",
        ],
        ["glossario.html#lci-lca"],
    ),
    (
        ("preco medio",),
        "Preço médio",
        "Preço médio é o custo médio por unidade de um ativo na bolsa, somando os custos operacionais das compras e ajustado por eventos como desdobramentos e bonificações.",
        [
            "Ele serve de base para apurar lucro ou prejuízo nas vendas em renda variável.",
            "Vendas parciais não alteram o preço médio das unidades remanescentes.",
        ],
        ["glossario.html#preco-medio"],
    ),
    (
        ("darf",),
        "DARF",
        "DARF é o documento de arrecadação usado para recolher o IR sobre ganhos tributáveis em bolsa (código 6015), com vencimento no último dia útil do mês seguinte.",
        [
            "Valores abaixo de R$ 10 acumulam para o mês seguinte em que houver imposto devido.",
            "Vendas de ações até R$ 20 mil no mês em operações comuns têm regra própria de isenção; ETFs, FIIs, BDRs e day trade não.",
        ],
        ["glossario.html#darf"],
    ),
    (
        ("endividamento", "passivo", "financiamento"),
        "Passivos e índice de endividamento",
        "Passivos são saldos devedores de financiamentos e empréstimos; o índice de endividamento compara o total de passivos com o patrimônio bruto.",
        [
            "Quando um financiamento está vinculado a um imóvel, o valor líquido do bem é o valor estimado menos o saldo devedor.",
            "A calculadora de financiamento do app permite simular parcelas e juros de forma educativa.",
        ],
        ["#/calculadoras", "glossario.html#reserva"],
    ),
]


def _normalizar(texto: str | None) -> str:
    if not texto:
        return ""
    nfkd = unicodedata.normalize("NFKD", texto)
    sem_acentos = "".join(ch for ch in nfkd if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", sem_acentos.lower()).strip()


def _fmt_pct(valor: float) -> str:
    return f"{valor:.1f}%".replace(".", ",")


@dataclass(frozen=True)
class ContextoEducativoAnonimizado:
    """Contexto estruturalmente anonimizado: apenas flags, percentuais e contagens."""

    tem_patrimonio_positivo: bool
    tem_passivos: bool
    tem_bens_fora_b3: bool
    tem_exterior: bool
    tem_previdencia_pgbl: bool
    tem_previdencia_vgbl: bool
    composicao_pct: dict[str, float]
    liquidez_bens_pct: dict[str, float]
    indice_endividamento_pct: float | None
    exposicao_cambial_pct: float
    qtd_itens_desatualizados: int
    sem_cotacao_qtd: int

    def para_dict(self) -> dict[str, Any]:
        return {
            "tem_patrimonio_positivo": self.tem_patrimonio_positivo,
            "tem_passivos": self.tem_passivos,
            "tem_bens_fora_b3": self.tem_bens_fora_b3,
            "tem_exterior": self.tem_exterior,
            "tem_previdencia_pgbl": self.tem_previdencia_pgbl,
            "tem_previdencia_vgbl": self.tem_previdencia_vgbl,
            "composicao_pct": dict(self.composicao_pct),
            "liquidez_bens_pct": dict(self.liquidez_bens_pct),
            "indice_endividamento_pct": self.indice_endividamento_pct,
            "exposicao_cambial_pct": self.exposicao_cambial_pct,
            "qtd_itens_desatualizados": self.qtd_itens_desatualizados,
            "sem_cotacao_qtd": self.sem_cotacao_qtd,
        }


def anonimizar_contexto(consolidado: dict[str, Any]) -> ContextoEducativoAnonimizado:
    """Extrai exclusivamente percentuais, flags e contagens; descarta nomes, tickers e R$."""
    composicao_pct: dict[str, float] = {}
    for item in consolidado.get("composicao_bruta") or []:
        bloco = str(item.get("bloco") or "")
        if bloco in BLOCOS_COMPOSICAO:
            composicao_pct[bloco] = round(float(item.get("pct") or 0.0), 2)

    liq_bruta = consolidado.get("liquidez_bens_fora_b3") or {}
    total_bens = float(consolidado.get("total_bens_fora_b3") or 0.0)
    liquidez_bens_pct: dict[str, float] = {}
    for nivel in ("alta", "media", "baixa"):
        v = float(liq_bruta.get(nivel) or 0.0)
        liquidez_bens_pct[nivel] = round((v / total_bens) * 100.0, 2) if total_bens > 0 else 0.0

    prev = consolidado.get("previdencia_resumo") or {}
    indice = consolidado.get("indice_endividamento_pct")
    return ContextoEducativoAnonimizado(
        tem_patrimonio_positivo=float(consolidado.get("patrimonio_liquido") or 0.0) > 0,
        tem_passivos=float(consolidado.get("total_passivos") or 0.0) > 0,
        tem_bens_fora_b3=total_bens > 0,
        tem_exterior=bool(consolidado.get("alerta_moeda_manual")),
        tem_previdencia_pgbl=float(prev.get("pgbl") or 0.0) > 0,
        tem_previdencia_vgbl=float(prev.get("vgbl") or 0.0) > 0,
        composicao_pct=composicao_pct,
        liquidez_bens_pct=liquidez_bens_pct,
        indice_endividamento_pct=round(float(indice), 2) if indice is not None else None,
        exposicao_cambial_pct=round(float(consolidado.get("exposicao_cambial_pct") or 0.0), 2),
        qtd_itens_desatualizados=len(consolidado.get("itens_desatualizados") or []),
        sem_cotacao_qtd=len(consolidado.get("sem_cotacao") or []),
    )


def detectar_pedido_recomendacao(pergunta: str | None) -> bool:
    """Guardrail CVM pré-processamento: identifica pedidos de recomendação, indicação ou timing."""
    norm = _normalizar(pergunta)
    if not norm:
        return False
    return any(p.search(norm) for p in _PADROES_RECOMENDACAO)


def _resposta_bloqueio_cvm(
    contexto: ContextoEducativoAnonimizado,
    topico: TopicoIA,
    provedor_nome: str,
    enviou_externo: bool,
) -> dict[str, Any]:
    return {
        "modo": provedor_nome,
        "enviou_dados_externos": enviou_externo,
        "topico": topico,
        "bloqueado_regulatorio": True,
        "titulo": "Pedido fora do escopo educativo",
        "resumo": (
            "Este assistente oferece apenas explicações educativas e resumo descritivo da composição "
            "informada (Res. CVM 19/2021, art. 1º, §2º). Ele não recomenda compra, venda, troca, "
            "alocação personalizada nem previsão de preços."
        ),
        "pontos_educativos": list(TOPICOS_PERMITIDOS_TEXTO),
        "referencias_internas": ["glossario.html", "#/calculadoras"],
        "contexto_utilizado": contexto.para_dict(),
        "limite_regulatorio": dict(LIMITE_REGULATORIO_IA),
    }


class ProvedorIAEducativa(Protocol):
    nome: str
    envia_dados_externos: bool

    def explicar(
        self,
        contexto: ContextoEducativoAnonimizado,
        topico: TopicoIA,
        pergunta: str | None = None,
    ) -> dict[str, Any]: ...


class ProvedorLocalDeterministico:
    """Única implementação ativa na 1ª fatia: 100% local, determinística e sem rede."""

    nome: str = "local_deterministico"
    envia_dados_externos: bool = False

    def explicar(
        self,
        contexto: ContextoEducativoAnonimizado,
        topico: TopicoIA,
        pergunta: str | None = None,
    ) -> dict[str, Any]:
        if topico == "resumo_patrimonio":
            return self._resumo_patrimonio(contexto)
        if topico == "diversificacao_e_liquidez":
            return self._diversificacao_e_liquidez(contexto)
        if topico == "passivos_e_endividamento":
            return self._passivos_e_endividamento(contexto)
        if topico == "previdencia_pgbl_vgbl":
            return self._previdencia_pgbl_vgbl(contexto)
        if topico == "exposicao_exterior":
            return self._exposicao_exterior(contexto)
        return self._duvida_conceito(pergunta)

    def _resumo_patrimonio(self, ctx: ContextoEducativoAnonimizado) -> dict[str, Any]:
        fin_pct = round(
            ctx.composicao_pct.get("renda_variavel_b3", 0.0) + ctx.composicao_pct.get("renda_fixa_br", 0.0), 2
        )
        fora_pct = round(sum(ctx.composicao_pct.get(k, 0.0) for k in ("imovel", "previdencia", "exterior", "outros_bens")), 2)
        if not ctx.composicao_pct:
            resumo = (
                "Ainda não há ativos financeiros ou bens fora da B3 cadastrados nesta carteira para compor percentuais."
            )
        else:
            resumo = (
                f"Sua composição bruta atual combina {_fmt_pct(fin_pct)} na carteira financeira "
                f"e {_fmt_pct(fora_pct)} em bens informados fora da B3."
            )
        pontos = ["Patrimônio líquido é o total de ativos menos o saldo devedor de passivos."]
        if not ctx.tem_patrimonio_positivo and ctx.tem_passivos:
            pontos.append("Os passivos informados igualam ou superam os ativos brutos, gerando patrimônio líquido negativo ou zerado.")
        if ctx.tem_exterior:
            pontos.append(
                f"A parcela em moeda estrangeira representa {_fmt_pct(ctx.exposicao_cambial_pct)} do patrimônio bruto "
                "e usa câmbio manual informado."
            )
        if ctx.qtd_itens_desatualizados > 0:
            pontos.append(
                f"Há {ctx.qtd_itens_desatualizados} item(ns) avaliado(s) há mais de 180 dias; revisar periodicamente melhora a leitura do retrato."
            )
        if ctx.sem_cotacao_qtd > 0:
            pontos.append(
                f"{ctx.sem_cotacao_qtd} ativo(s) de renda variável está(ão) sem cotação recente e entra(m) pelo custo de compra."
            )
        return {
            "titulo": "Visão educativa do patrimônio consolidado",
            "resumo": resumo,
            "pontos_educativos": pontos,
            "referencias_internas": ["glossario.html#reserva", "#/calculadoras"],
        }

    def _diversificacao_e_liquidez(self, ctx: ContextoEducativoAnonimizado) -> dict[str, Any]:
        if not ctx.composicao_pct:
            resumo = "Sem ativos registrados ainda para descrever a distribuição percentual entre blocos."
        else:
            ordenados = sorted(ctx.composicao_pct.items(), key=lambda x: -x[1])
            maior_bloco, maior_pct = ordenados[0]
            rotulo = ROTULOS_BLOCO_EDUCATIVO.get(maior_bloco, maior_bloco)
            resumo = (
                f"Entre os {len(ordenados)} bloco(s) com saldo positivo, o maior peso está em {rotulo} "
                f"({_fmt_pct(maior_pct)} do patrimônio bruto)."
            )
        pontos = [
            "Liquidez mede a rapidez de conversão de um bem em dinheiro sem perda relevante de valor.",
            "Diversificação distribui exposição entre classes e prazos, mas não elimina riscos nem garante retorno.",
        ]
        if ctx.tem_bens_fora_b3:
            pontos.append(
                "Nos bens fora da B3, a liquidez informada se divide em "
                f"{_fmt_pct(ctx.liquidez_bens_pct.get('alta', 0.0))} alta, "
                f"{_fmt_pct(ctx.liquidez_bens_pct.get('media', 0.0))} média e "
                f"{_fmt_pct(ctx.liquidez_bens_pct.get('baixa', 0.0))} baixa."
            )
        return {
            "titulo": "Diversificação e liquidez (visão conceitual)",
            "resumo": resumo,
            "pontos_educativos": pontos,
            "referencias_internas": ["glossario.html#perfil", "glossario.html#reserva"],
        }

    def _passivos_e_endividamento(self, ctx: ContextoEducativoAnonimizado) -> dict[str, Any]:
        if not ctx.tem_passivos:
            resumo = (
                "Não há passivos cadastrados nesta carteira. Quando existirem financiamentos ou empréstimos, "
                "eles reduzem o patrimônio bruto para formar o patrimônio líquido."
            )
        elif ctx.indice_endividamento_pct is not None:
            resumo = (
                f"Os passivos informados correspondem a {_fmt_pct(ctx.indice_endividamento_pct)} do patrimônio bruto "
                "(índice de endividamento descritivo)."
            )
        else:
            resumo = (
                "Há passivos informados sem patrimônio bruto positivo correspondente; o índice percentual de "
                "endividamento só é calculado quando o patrimônio bruto é maior que zero."
            )
        pontos = [
            "Patrimônio bruto soma ativos financeiros e bens; patrimônio líquido desconta todos os saldos devedores.",
            "Passivos vinculados a um imóvel permitem visualizar o valor líquido estimado do bem.",
            "Use a calculadora de financiamento do app para entender parcelas, juros e amortização.",
        ]
        return {
            "titulo": "Passivos e índice de endividamento",
            "resumo": resumo,
            "pontos_educativos": pontos,
            "referencias_internas": ["#/calculadoras", "glossario.html#reserva"],
        }

    def _previdencia_pgbl_vgbl(self, ctx: ContextoEducativoAnonimizado) -> dict[str, Any]:
        partes = []
        if ctx.tem_previdencia_pgbl:
            partes.append("PGBL")
        if ctx.tem_previdencia_vgbl:
            partes.append("VGBL")
        detalhe = (
            f"Nesta carteira há registro de {' e '.join(partes)}."
            if partes
            else "Ainda não há planos de previdência cadastrados nesta carteira."
        )
        resumo = (
            "PGBL permite deduzir contribuições até 12% da renda tributável na declaração completa (com IR sobre o total "
            "no resgate); VGBL não deduz e cobra IR apenas sobre o rendimento. " + detalhe
        )
        pontos = [
            "Na tabela progressiva, a alíquota segue a faixa de renda no resgate; na regressiva, cai com o tempo de permanência até 10% após 10 anos.",
            "A escolha de plano e regime depende da situação fiscal individual; simule cenários educativos na calculadora pgbl_vgbl.",
        ]
        return {
            "titulo": "Previdência privada: PGBL, VGBL e regimes",
            "resumo": resumo,
            "pontos_educativos": pontos,
            "referencias_internas": ["glossario.html#pgbl-vgbl", "#/calculadoras"],
        }

    def _exposicao_exterior(self, ctx: ContextoEducativoAnonimizado) -> dict[str, Any]:
        if ctx.tem_exterior:
            resumo = (
                f"Os bens informados em moeda estrangeira somam {_fmt_pct(ctx.exposicao_cambial_pct)} do patrimônio bruto, "
                "convertidos pelo câmbio manual de referência informado."
            )
        else:
            resumo = (
                "Não há bens em moeda estrangeira cadastrados nesta carteira. A exposição cambial mede a fração "
                "do patrimônio sujeita à variação de moedas como USD, EUR ou GBP."
            )
        pontos = [
            "Oscilações cambiais alteram o valor em reais mesmo quando o preço na moeda de origem não muda.",
            "Nesta 1ª fatia, o câmbio é 100% manual/referência e não consulta cotações externas em tempo real.",
        ]
        return {
            "titulo": "Exposição cambial e bens no exterior",
            "resumo": resumo,
            "pontos_educativos": pontos,
            "referencias_internas": ["glossario.html#bdr"],
        }

    def _duvida_conceito(self, pergunta: str | None) -> dict[str, Any]:
        norm = _normalizar(pergunta)
        for chaves, titulo, resumo, pontos, refs in _CONCEITOS_CURADOS:
            if norm and any(chave in norm for chave in chaves):
                return {
                    "titulo": titulo,
                    "resumo": resumo,
                    "pontos_educativos": list(pontos),
                    "referencias_internas": list(refs),
                }
        nomes = ", ".join(item[1] for item in _CONCEITOS_CURADOS)
        return {
            "titulo": "Conceitos educativos disponíveis",
            "resumo": (
                "Não encontrei esse termo específico na base educativa local. Para não inventar resposta, "
                "consulte um dos conceitos cobertos abaixo ou o glossário completo do aplicativo."
            ),
            "pontos_educativos": [f"Conceitos cobertos: {nomes}."],
            "referencias_internas": ["glossario.html", "#/calculadoras"],
        }


def referencia_interna_segura(ref: Any) -> bool:
    """Allowlist estrita de rotas/âncoras internas aceitas em referencias_internas."""
    return isinstance(ref, str) and "\n" not in ref and "\r" not in ref and bool(_RE_REFERENCIA_INTERNA.match(ref))


def validar_saida_educativa(
    saida: dict[str, Any],
    contexto: ContextoEducativoAnonimizado,
    topico: TopicoIA,
    provedor: ProvedorIAEducativa,
) -> dict[str, Any]:
    """Guardrail CVM pós-processamento: garante ausência de recomendação imperativa e metadado fixo."""
    titulo = str(saida.get("titulo") or "")
    resumo = str(saida.get("resumo") or "")
    pontos = [str(p) for p in (saida.get("pontos_educativos") or [])]
    refs = [r for r in (saida.get("referencias_internas") or []) if referencia_interna_segura(r)]

    texto_verif = _normalizar(" ".join([titulo, resumo, *pontos]))
    if any(padrao.search(texto_verif) for padrao in _PADROES_SAIDA_PROIBIDOS):
        return _resposta_bloqueio_cvm(contexto, topico, provedor.nome, bool(provedor.envia_dados_externos))

    return {
        "modo": provedor.nome,
        "enviou_dados_externos": bool(provedor.envia_dados_externos),
        "topico": topico,
        "bloqueado_regulatorio": False,
        "titulo": titulo,
        "resumo": resumo,
        "pontos_educativos": pontos,
        "referencias_internas": refs,
        "contexto_utilizado": contexto.para_dict(),
        "limite_regulatorio": dict(LIMITE_REGULATORIO_IA),
    }


def executar_explicacao_educativa(
    consolidado: dict[str, Any],
    topico: TopicoIA,
    pergunta: str | None = None,
    provedor: ProvedorIAEducativa | None = None,
) -> dict[str, Any]:
    """Pipeline único: anonimiza -> guardrail CVM pré -> provedor -> guardrail CVM pós."""
    prov: ProvedorIAEducativa = provedor or ProvedorLocalDeterministico()
    ctx = anonimizar_contexto(consolidado)
    if detectar_pedido_recomendacao(pergunta):
        return _resposta_bloqueio_cvm(ctx, topico, prov.nome, bool(prov.envia_dados_externos))
    bruto = prov.explicar(ctx, topico, pergunta)
    return validar_saida_educativa(bruto, ctx, topico, prov)
