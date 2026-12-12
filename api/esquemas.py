"""Validação estrita de tudo que entra pela API (campos extras são recusados)."""
from __future__ import annotations

from datetime import date
import math
from typing import Literal

from typing import Annotated

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_validator

TICKER = r"^[A-Z]{4}\d{1,2}$"
ID_SIMPLES = r"^[A-Za-z0-9_.-]{1,40}$"
Classe = Literal["acao", "etf", "fii", "bdr"]
Papel = Literal["leitor", "editor", "dono"]
EmailStr = Annotated[str, Field(max_length=254, pattern=r"^[A-Za-z0-9._%+'-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$"),
                     AfterValidator(lambda v: v.strip().lower())]


class Base(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Movimentacao(Base):
    data: date
    ticker: str = Field(pattern=TICKER)
    classe: Classe
    tipo: Literal["C", "V", "B", "D", "G"]
    qtd: float = Field(default=0, ge=0, le=1e9)
    preco: float = Field(default=0, ge=0, le=1e7)
    custos: float = Field(default=0, ge=0, le=1e7)
    day_trade: Literal[0, 1] = 0
    fator: float | None = Field(default=None, gt=0, le=1000)
    descricao: str | None = Field(default=None, max_length=80)
    corretora: str | None = Field(default=None, max_length=60)
    titular_id: str | None = Field(default=None, pattern=ID_SIMPLES)
    conta_corretora: str | None = Field(default=None, max_length=60)
    instrumento_id: str | None = Field(default=None, pattern=ID_SIMPLES)

    @model_validator(mode="after")
    def _coerente(self):
        if self.tipo in ("C", "V", "B") and self.qtd <= 0:
            raise ValueError("quantidade deve ser maior que zero")
        if self.tipo in ("C", "V") and self.preco <= 0:
            raise ValueError("preço deve ser maior que zero")
        if self.tipo in ("D", "G") and not self.fator:
            raise ValueError("desdobramento e grupamento precisam do fator")
        if self.data > date(2100, 1, 1) or self.data < date(1990, 1, 1):
            raise ValueError("data fora do intervalo")
        return self


class Provento(Base):
    ticker: str = Field(pattern=TICKER)
    tipo: Literal["dividendo", "jcp", "rendimento_fii", "cupom", "amortizacao", "restituicao_capital", "vencimento"]
    data_com: date | None = None
    data_pagamento: date
    valor_por_cota: float = Field(ge=0, le=1e6)
    qtd: float = Field(gt=0, le=1e9)
    confirmado: bool = False  # crédito visto no extrato ou marcado "Recebi"; sem isso, data passada fica "a confirmar"
    titular_id: str | None = Field(default=None, pattern=ID_SIMPLES)
    instrumento_id: str | None = Field(default=None, pattern=ID_SIMPLES)


class Aplicacao(Base):
    nome: str = Field(min_length=1, max_length=80)
    emissor: str = Field(default="", max_length=80)
    tipo: Literal["pos", "pre", "ipca"]
    pct_cdi: float = Field(default=100, ge=0, le=300)
    taxa_aa: float = Field(default=0, ge=-0.5, le=1, description="decimal: 0,12 = 12% ao ano")
    valor: float = Field(gt=0, le=1e10)
    inicio: date
    vencimento: date
    isento: bool = False
    custodia_aa: float = Field(default=0, ge=0, le=0.05)

    @model_validator(mode="after")
    def _datas(self):
        if self.vencimento <= self.inicio:
            raise ValueError("vencimento deve ser depois do início")
        return self


class RegistroRejeitado(Base):
    linha: int = Field(ge=1, le=1_000_000)
    motivo_codigo: str = Field(min_length=1, max_length=60)
    mensagem: str = Field(min_length=1, max_length=240)
    acao_sugerida: str = Field(min_length=1, max_length=240)


class ConfirmarImportacao(Base):
    nome_arquivo: str = Field(min_length=1, max_length=120)
    hash: str = Field(pattern=r"^[0-9a-f]{64}$")
    formato: str = Field(max_length=40)
    movimentacoes: list[Movimentacao] = Field(default_factory=list, max_length=50_000)
    proventos: list[Provento] = Field(default_factory=list, max_length=50_000)
    aplicacoes: list[Aplicacao] = Field(default_factory=list, max_length=5_000)
    classes: dict[str, Classe] = Field(default_factory=dict, max_length=2_000)
    rejeitados: list[RegistroRejeitado] = Field(default_factory=list, max_length=10_000)

    @field_validator("classes")
    @classmethod
    def _tickers(cls, v):
        import re

        if any(not re.fullmatch(TICKER, k) for k in v):
            raise ValueError("código de ativo inválido")
        return v

    @model_validator(mode="after")
    def _nao_vazia(self):
        if not (self.movimentacoes or self.proventos or self.aplicacoes):
            raise ValueError("nada para importar")
        return self


class NovaCarteira(Base):
    nome: str = Field(min_length=1, max_length=60)


class RenomearCarteira(Base):
    nome: str = Field(min_length=1, max_length=60)


class ApagarCarteira(Base):
    confirmar: str = Field(max_length=60)


class Convite(Base):
    email: EmailStr
    papel: Papel = "leitor"


class CancelarConvite(Base):
    email: EmailStr


class MudarPapel(Base):
    papel: Papel


MES = r"^\d{4}-(0[1-9]|1[0-2])$"


class PagamentoDarf(Base):
    pago_em: date
    valor: float = Field(ge=0, le=1e9)


class AnoFiscal(Base):
    """V2-21: ano-calendário do relatório fiscal anual auxiliar."""
    ano: int = Field(ge=1990, le=2100)


class VendaSimulada(Base):
    """V2-21: venda candidata para simulação pré-operação, sem gravar nada."""
    ticker: str = Field(min_length=1, max_length=20)
    data: date
    qtd: int = Field(gt=0, le=1e9)
    preco: float = Field(gt=0, le=1e9)
    custos: float = Field(default=0, ge=0, le=1e8)
    classe: Literal["acao", "fii", "etf", "bdr"] = Field(default="acao")


ClasseMeta = Literal["acao", "fii", "etf", "bdr", "renda_fixa"]


class Metas(Base):
    """V2-23: percentual alvo por classe. Tudo zero apaga as metas; senão a soma é 100%."""
    alvos: dict[ClasseMeta, float] = Field(default_factory=dict)
    limite_concentracao_pct: float = Field(default=20, ge=5, le=100)

    @model_validator(mode="after")
    def _soma_100(self):
        if any(v < 0 or v > 100 for v in self.alvos.values()):
            raise ValueError("cada meta fica entre 0% e 100%")
        soma = sum(self.alvos.values())
        if soma and abs(soma - 100) > 0.01:
            raise ValueError(f"as metas somam {soma:.2f}%; precisam somar 100%")
        return self


class Rebalancear(Base):
    aporte: float = Field(default=0, ge=0, le=1e9)


class SaldosIniciais(Base):
    """De antes do primeiro lançamento no app: prejuízo a compensar por grupo e IRRF do ano ainda não abatido."""
    prejuizo_comum_swing: float = Field(default=0, ge=0, le=1e10)
    prejuizo_comum_day: float = Field(default=0, ge=0, le=1e10)
    prejuizo_fii: float = Field(default=0, ge=0, le=1e10)
    irrf_ano: int | None = Field(default=None, ge=1990, le=2100)
    irrf_valor: float = Field(default=0, ge=0, le=1e9)

    @model_validator(mode="after")
    def _irrf_com_ano(self):
        if self.irrf_valor and not self.irrf_ano:
            raise ValueError("informe o ano do IRRF a compensar")
        return self

    def para_apuracao(self) -> dict:
        return {"prejuizo": {"comum_swing": self.prejuizo_comum_swing, "comum_day": self.prejuizo_comum_day,
                             "fii": self.prejuizo_fii},
                "irrf": {"ano": self.irrf_ano, "valor": self.irrf_valor} if self.irrf_valor else {}}


class ConfirmarProventos(Base):
    ate: date  # confirma os pagamentos com data até este dia (inclusive)


class Classes(Base):
    classes: dict[str, Classe] = Field(max_length=2_000)

    @field_validator("classes")
    @classmethod
    def _tickers(cls, v):
        import re

        if any(not re.fullmatch(TICKER, k) for k in v):
            raise ValueError("código de ativo inválido")
        return v


class TrechoTicker(Base):
    ticker: str = Field(pattern=TICKER)
    inicio: date
    fim: date | None = None

    @model_validator(mode="after")
    def _ordem(self):
        if self.fim and self.fim < self.inicio:
            raise ValueError("fim do trecho de ticker não pode ser antes do início")
        return self


class InstrumentoCanonico(Base):
    classe: Classe
    nome: str = Field(default="", max_length=80)
    historico_tickers: list[TrechoTicker] = Field(min_length=1, max_length=20)


class MapaInstrumentos(Base):
    instrumentos: dict[str, InstrumentoCanonico] = Field(max_length=2_000)

    @field_validator("instrumentos")
    @classmethod
    def _ids(cls, v):
        import re

        if any(not re.fullmatch(ID_SIMPLES, k) for k in v):
            raise ValueError("identificador de instrumento inválido")
        return v


class Mapa(Base):
    destino: Literal["movimentacoes", "proventos", "aplicacoes"]
    linha_cabecalho: int = Field(ge=0, le=1000)
    colunas: dict[str, int | None] = Field(max_length=12)
    fixos: dict[str, str] = Field(default_factory=dict, max_length=12)


class NovoAcesso(Base):
    email: EmailStr


class PedidoAssessoria(Base):
    valor: float = Field(ge=100, le=1e9)
    prazo_anos: float = Field(ge=0.25, le=40)
    perfil: Literal["conservador", "moderado", "agressivo"]
    tem_reserva: bool = True
    gasto_mensal: float | None = Field(default=None, gt=0, le=1e7)
    renda_mensal: float | None = Field(default=None, gt=0, le=1e7)      # mesada desejada, em valores de hoje
    renda_quando: Literal["agora", "depois"] = "agora"
    renda_modo: Literal["preservar", "consumir"] = "preservar"
    isencao: bool = False


def _checar_produtos(v: dict[str, float]) -> dict[str, float]:
    from assessoria import PRODUTOS

    if any(k not in PRODUTOS for k in v):
        raise ValueError("produto desconhecido")
    if any(x < 0 or x > 100 for x in v.values()):
        raise ValueError("percentual fora de 0 a 100")
    total = sum(v.values())
    if not 99.0 <= total <= 101.0:
        raise ValueError(f"os percentuais somam {total:.1f}%, precisam somar 100%")
    return v


class AvaliarAssessoria(PedidoAssessoria):
    produtos: dict[str, float] = Field(max_length=30)

    @field_validator("produtos")
    @classmethod
    def _produtos(cls, v):
        return _checar_produtos(v)


class Plano(Base):
    nome: str = Field(min_length=1, max_length=60)
    data: date
    valor: float = Field(ge=100, le=1e9)
    prazo_anos: float = Field(ge=0.25, le=40)
    perfil: Literal["conservador", "moderado", "agressivo"]
    tem_reserva: bool = True
    gasto_mensal: float | None = Field(default=None, gt=0, le=1e7)
    renda_mensal: float | None = Field(default=None, gt=0, le=1e7)
    renda_quando: Literal["agora", "depois"] = "agora"
    renda_modo: Literal["preservar", "consumir"] = "preservar"
    isencao: bool = False
    produtos: dict[str, float] = Field(max_length=30)

    @field_validator("produtos")
    @classmethod
    def _produtos(cls, v):
        return _checar_produtos(v)


class ObjetivoFinanceiro(Base):
    nome: str = Field(min_length=1, max_length=60)
    valor_alvo: float = Field(gt=0, le=1e11)
    valor_alocado: float = Field(default=0, ge=0, le=1e11)
    prazo_meses: int = Field(ge=1, le=600)
    taxa_real_aa: float = Field(default=0.04, ge=0, le=0.5, description="decimal: 0,04 = 4% real ao ano")
    prioridade: Literal["alta", "media", "baixa"] = "media"


class PlanoIndependencia(Base):
    gasto_mensal: float = Field(gt=0, le=1e8)
    taxa_retirada_aa: float = Field(default=0.04, gt=0, le=0.2)
    aporte_mensal: float = Field(default=0, ge=0, le=1e8)
    taxa_real_aa: float = Field(default=0.04, ge=0, le=0.5)
    descontar_objetivos: bool = False


class DecisaoDiario(Base):
    data: date
    titulo: str = Field(min_length=1, max_length=80)
    motivo: str = Field(min_length=1, max_length=400)


class PlanoObjetivos(Base):
    objetivos: list[ObjetivoFinanceiro] = Field(default_factory=list, max_length=20)
    independencia: PlanoIndependencia | None = None
    diario: list[DecisaoDiario] = Field(default_factory=list, max_length=100)


class Favorito(Base):
    ticker: str = Field(pattern=TICKER)
    classe: Classe = "acao"
    preco_alvo_baixo: float | None = Field(default=None, gt=0, le=1e7)
    preco_alvo_alto: float | None = Field(default=None, gt=0, le=1e7)
    nota: str = Field(default="", max_length=160)

    @model_validator(mode="after")
    def _alvos(self):
        if self.preco_alvo_baixo and self.preco_alvo_alto and self.preco_alvo_baixo > self.preco_alvo_alto:
            raise ValueError("preço-alvo baixo não pode ser maior que o alto")
        return self


class ConfigExploracao(Base):
    favoritos: list[Favorito] = Field(default_factory=list, max_length=50)
    alertas_consentimento: bool = False


class PedidoExportacao(Base):
    formato: Literal["json", "csv"] = "json"


def _checar_finito(v: float | None) -> float | None:
    if v is not None and (math.isnan(v) or math.isinf(v)):
        raise ValueError("valor numérico inválido")
    return v


def _checar_data_intervalo(d: date | None) -> date | None:
    if d is not None and (d < date(1990, 1, 1) or d > date(2100, 1, 1)):
        raise ValueError("data fora do intervalo")
    return d


class BemForaB3(Base):
    """V2-35: bem patrimonial fora da B3 (imóvel, previdência, exterior, outros)."""
    id: str | None = Field(default=None, pattern=ID_SIMPLES)
    categoria: Literal["imovel", "previdencia", "exterior", "outros_bens"]
    nome: str = Field(min_length=1, max_length=80)
    valor_original: float = Field(gt=0, le=1e11)
    moeda: Literal["BRL", "USD", "EUR", "GBP"] = "BRL"
    cambio_brl: float | None = Field(default=None, gt=0, le=1000)
    data_avaliacao: date
    liquidez: Literal["alta", "media", "baixa"] = "baixa"
    subtipo_previdencia: Literal["pgbl", "vgbl"] | None = None
    regime_tributario: Literal["progressivo", "regressivo"] | None = None
    instituicao: str = Field(default="", max_length=60)
    observacao: str = Field(default="", max_length=160)

    @field_validator("valor_original", "cambio_brl", mode="before")
    @classmethod
    def _finito_antes(cls, v):
        if isinstance(v, float):
            return _checar_finito(v)
        return v

    @model_validator(mode="after")
    def _regras(self):
        _checar_finito(self.valor_original)
        _checar_finito(self.cambio_brl)
        _checar_data_intervalo(self.data_avaliacao)
        if self.moeda == "BRL":
            if self.cambio_brl is not None and abs(self.cambio_brl - 1.0) > 1e-9:
                raise ValueError("para moeda BRL, cambio_brl deve ser omitido ou igual a 1.0")
        elif self.cambio_brl is None:
            raise ValueError("cambio_brl é obrigatório para moeda diferente de BRL")
        if self.categoria == "previdencia":
            if self.subtipo_previdencia is None:
                raise ValueError("subtipo_previdencia é obrigatório para previdência")
        else:
            if self.subtipo_previdencia is not None:
                raise ValueError("subtipo_previdencia só é permitido para previdência")
            if self.regime_tributario is not None:
                raise ValueError("regime_tributario só é permitido para previdência")
        return self


class Passivo(Base):
    """V2-35: passivo ou financiamento informado pelo usuário."""
    id: str | None = Field(default=None, pattern=ID_SIMPLES)
    categoria: Literal["financiamento_imobiliario", "financiamento_veiculo", "emprestimo", "cartao_parcelado", "outro_passivo"]
    nome: str = Field(min_length=1, max_length=80)
    saldo_devedor: float = Field(gt=0, le=1e11)
    taxa_juros_aa: float | None = Field(default=None, ge=0, le=5.0)
    parcela_mensal: float | None = Field(default=None, gt=0, le=1e9)
    vencimento_final: date | None = None
    instituicao: str = Field(default="", max_length=60)
    bem_vinculado_id: str | None = Field(default=None, pattern=ID_SIMPLES)
    data_referencia: date
    observacao: str = Field(default="", max_length=160)

    @field_validator("saldo_devedor", "taxa_juros_aa", "parcela_mensal", mode="before")
    @classmethod
    def _finito_antes(cls, v):
        if isinstance(v, float):
            return _checar_finito(v)
        return v

    @model_validator(mode="after")
    def _regras(self):
        _checar_finito(self.saldo_devedor)
        _checar_finito(self.taxa_juros_aa)
        _checar_finito(self.parcela_mensal)
        _checar_data_intervalo(self.data_referencia)
        _checar_data_intervalo(self.vencimento_final)
        return self


class ConfigPatrimonioAmpliado(Base):
    """V2-35: bens fora da B3, passivos e opt-in explícito da IA educativa local."""
    bens: list[BemForaB3] = Field(default_factory=list, max_length=50)
    passivos: list[Passivo] = Field(default_factory=list, max_length=30)
    ia_educativa_opt_in: bool = False

    @model_validator(mode="after")
    def _integridade(self):
        ids_bens: set[str] = set()
        for b in self.bens:
            if b.id is not None:
                if b.id in ids_bens:
                    raise ValueError(f"id de bem duplicado: {b.id}")
                ids_bens.add(b.id)
        ids_passivos: set[str] = set()
        for p in self.passivos:
            if p.id is not None:
                if p.id in ids_passivos:
                    raise ValueError(f"id de passivo duplicado: {p.id}")
                ids_passivos.add(p.id)
            if p.bem_vinculado_id is not None and p.bem_vinculado_id not in ids_bens:
                raise ValueError(f"bem_vinculado_id inexistente: {p.bem_vinculado_id}")
        return self


class PedidoIAEducativa(Base):
    """V2-35: pedido de explicação educativa local (opt-in)."""
    topico: Literal[
        "resumo_patrimonio",
        "diversificacao_e_liquidez",
        "passivos_e_endividamento",
        "previdencia_pgbl_vgbl",
        "exposicao_exterior",
        "duvida_conceito",
    ]
    pergunta: str | None = Field(default=None, max_length=240)


MODELOS_REGISTRO = {"movimentacoes": Movimentacao, "proventos": Provento, "aplicacoes": Aplicacao, "planos": Plano}
