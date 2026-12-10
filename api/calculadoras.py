"""Calculadoras expostas pela API. Lista fechada: o nome escolhe uma entrada deste registro,
nunca uma função arbitrária. Entradas em porcentagem na tela viram decimal aqui."""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import Field

from calculos import consultor as A
from calculos import calc as C
from calculos.indicadores import INDICADORES
from esquemas import Base

PCT = dict(ge=-99, le=1000)


def _r(v, n=2):
    return round(float(v), n)


def _pct(v, casas=2):
    return f"{float(v) * 100:.{casas}f}%".replace(".", ",")


class RendaFixa(Base):
    valor: float = Field(gt=0, le=1e10, title="Valor aplicado (R$)")
    inicio: date = Field(title="Data da aplicação")
    fim: date = Field(title="Data do resgate")
    tipo: Literal["pos", "pre", "ipca"] = Field(default="pos", title="Tipo")
    pct_cdi: float = Field(default=100, ge=0, le=300, title="% do CDI (pós)")
    cdi_aa: float = Field(default=INDICADORES["cdi_aa"] * 100, title="CDI % ao ano", **PCT)
    taxa_aa: float = Field(default=0, title="Taxa pré ou spread do IPCA+ (% ao ano)", **PCT)
    ipca_aa: float = Field(default=INDICADORES["ipca_12m"] * 100, title="IPCA % ao ano", **PCT)
    isento: bool = Field(default=False, title="Isento de IR (LCI, LCA, debênture incentivada)")
    custodia_aa: float = Field(default=0, ge=0, le=5, title="Custódia % ao ano (Tesouro: 0,2)")
    tesouro_selic: bool = Field(default=False, title="É Tesouro Selic (custódia isenta até R$ 10 mil por CPF)")


def renda_fixa(p: RendaFixa):
    if p.fim <= p.inicio:
        raise ValueError("o resgate deve ser depois da aplicação")
    r = A.simular_renda_fixa(p.valor, p.inicio, p.fim, tipo=p.tipo, pct_cdi=p.pct_cdi, cdi_aa=p.cdi_aa / 100,
                             taxa_pre_aa=p.taxa_aa / 100, ipca_aa=p.ipca_aa / 100, spread_aa=p.taxa_aa / 100,
                             isento=p.isento, custodia_aa=p.custodia_aa / 100,
                             custodia_isento_ate=A.TESOURO_SELIC_ISENCAO_CUSTODIA if p.tesouro_selic else 0.0)
    custodia = {"Custódia descontada (sobre o saldo)": _r(r.custodia)} if r.custodia else {}
    return {"Bruto": _r(r.bruto), **custodia, "Rendimento": _r(r.rendimento), "IOF": _r(r.iof),
            "Alíquota de IR": _pct(r.aliquota_ir, 1), "IR": _r(r.ir), "Líquido": _r(r.liquido),
            "Dias corridos": r.dias_corridos, "Dias úteis": r.dias_uteis,
            "Rentabilidade líquida no período": _pct(r.rent_liquida_periodo),
            "Rentabilidade líquida ao ano": _pct(r.rent_liquida_aa)}


class Equivalencia(Base):
    taxa_isenta: float = Field(gt=0, le=1000, title="Taxa do isento")
    unidade: Literal["cdi", "aa"] = Field(default="cdi", title="A taxa é")
    dias: int = Field(ge=1, le=20000, title="Prazo em dias corridos")
    cdi_aa: float = Field(default=INDICADORES["cdi_aa"] * 100, title="CDI % ao ano (para % do CDI)", **PCT)


def equivalencia(p: Equivalencia):
    eq = A.taxa_equivalente_tributada(p.taxa_isenta, p.dias, unidade=p.unidade, cdi_aa=p.cdi_aa / 100)
    unidade = "% do CDI" if p.unidade == "cdi" else "% ao ano"
    return {"Alíquota de IR no prazo": _pct(A.aliquota_ir_renda_fixa(p.dias), 1),
            "Taxa tributada equivalente": f"{eq:.2f}".replace(".", ",") + f" {unidade}",
            "Como foi calculado": "Taxa que um CDB precisa pagar para o resgate líquido, depois do IR, empatar com o do isento no mesmo prazo, com juros compostos."}


class Aportes(Base):
    inicial: float = Field(default=0, ge=0, le=1e10, title="Valor inicial (R$)")
    mensal: float = Field(default=0, ge=0, le=1e8, title="Aporte mensal (R$)")
    taxa_aa: float = Field(title="Rentabilidade % ao ano", **PCT)
    meses: int = Field(ge=1, le=1200, title="Prazo em meses")
    inflacao_aa: float = Field(default=INDICADORES["ipca_12m"] * 100, title="Inflação % ao ano", **PCT)


def aportes(p: Aportes):
    f = A.simular_aportes(p.inicial, p.mensal, p.taxa_aa / 100, p.meses, p.inflacao_aa / 100)[-1]
    return {"Saldo final": _r(f["saldo"]), "Total investido": _r(f["investido"]),
            "Juros acumulados": _r(f["juros_acumulados"]), "Saldo em valores de hoje": _r(f["saldo_real"])}


class Meta(Base):
    meta: float = Field(gt=0, le=1e11, title="Meta (R$)")
    inicial: float = Field(default=0, ge=0, le=1e10, title="Valor inicial (R$)")
    taxa_aa: float = Field(title="Rentabilidade % ao ano", **PCT)
    meses: int = Field(ge=1, le=1200, title="Prazo em meses")


def meta(p: Meta):
    aporte = A.aporte_necessario(p.meta, p.inicial, p.taxa_aa / 100, p.meses)
    out = {"Aporte mensal necessário": _r(aporte)}
    if aporte == 0:
        out["Situação"] = "Você já atinge a meta com o valor inicial, sem aportes."
    return out


class IrpfMensal(Base):
    rendimento_tributavel: float = Field(ge=0, le=1e7, title="Salário bruto do mês (R$)")
    dependentes: int = Field(default=0, ge=0, le=20, title="Dependentes")
    pensao: float = Field(default=0, ge=0, le=1e7, title="Pensão alimentícia (R$)")
    previdencia_privada: float = Field(default=0, ge=0, le=1e7, title="Contribuição PGBL ou fundo de pensão (R$)")


def irpf_mensal(p: IrpfMensal):
    r = C.ir_mensal_2026(p.rendimento_tributavel, p.dependentes, pensao=p.pensao, previdencia_privada=p.previdencia_privada)
    return {"INSS": _r(r["inss"]), "Dedução usada": _r(r["deducao_usada"]), "Base de cálculo": _r(r["base"]),
            "Imposto pela tabela": _r(r["imposto_tabela"]), "Redução da Lei 15.270": _r(r["reducao"]),
            "IR retido no mês": _r(r["irrf"]), "Alíquota efetiva": _pct(r['aliquota_efetiva'])}


class PgblVgbl(Base):
    renda_bruta_anual: float = Field(gt=0, le=1e9, title="Renda bruta tributável no ano (R$)")
    aporte_anual: float = Field(gt=0, le=1e8, title="Aporte por ano (R$)")
    anos: int = Field(ge=1, le=60, title="Prazo em anos")
    retorno_aa: float = Field(default=10, title="Rentabilidade % ao ano", **PCT)
    modelo_completo: bool = Field(default=True, title="Declara no modelo completo")
    contribui_inss: bool = Field(default=True, title="Contribui para o INSS ou regime próprio")


def pgbl_vgbl(p: PgblVgbl):
    r = C.pgbl_vs_vgbl(p.renda_bruta_anual, p.aporte_anual, p.anos, p.retorno_aa / 100,
                       modelo_completo=p.modelo_completo, contribui_inss=p.contribui_inss)
    return {"Parte dedutível por ano": _r(r["parte_dedutivel_ano"]), "Restituição por ano": _r(r["restituicao_ano"]),
            "PGBL líquido no fim": _r(r["pgbl_liquido"]), "VGBL líquido no fim": _r(r["vgbl_liquido"]),
            "IR médio no resgate (cada aporte pela própria idade)": _pct(r["aliquota_efetiva_resgate"], 1),
            "Melhor opção": r["melhor"], "Observação": r["observacao"]}


class Financiamento(Base):
    principal: float = Field(gt=0, le=1e10, title="Valor financiado (R$)")
    taxa_am: float = Field(ge=0, le=50, title="Juros % ao mês")
    meses: int = Field(ge=1, le=600, title="Prazo em meses")
    sistema: Literal["price", "sac"] = Field(default="price", title="Sistema")


def financiamento(p: Financiamento):
    t = (C.tabela_price if p.sistema == "price" else C.tabela_sac)(p.principal, p.taxa_am / 100, p.meses)
    return {"Primeira prestação": _r(t["linhas"][0]["prestacao"]), "Última prestação": _r(t["linhas"][-1]["prestacao"]),
            "Total pago": _r(t["total_pago"]), "Total de juros": _r(t["total_juros"])}


class Independencia(Base):
    gasto_mensal: float = Field(gt=0, le=1e8, title="Gasto mensal desejado, valores de hoje (R$)")
    taxa_retirada: float = Field(default=4, gt=0, le=20, title="Retirada anual sustentável (%)")
    patrimonio_atual: float = Field(default=0, ge=0, le=1e11, title="Patrimônio atual (R$)")
    aporte_mensal: float = Field(default=0, ge=0, le=1e8, title="Aporte mensal (R$)")
    taxa_real_aa: float = Field(default=4, title="Rentabilidade real % ao ano", **PCT)


def independencia(p: Independencia):
    r = C.independencia_financeira(p.gasto_mensal, p.taxa_retirada / 100, p.patrimonio_atual, p.aporte_mensal,
                                   p.taxa_real_aa / 100)
    return {"Patrimônio necessário": _r(r["patrimonio_alvo"]),
            "Prazo estimado": "não alcança com esses números" if r["meses"] is None else f"{r['anos']:.1f} anos".replace(".", ",")}


class Previdencia(Base):
    aporte: float = Field(gt=0, le=1e10, title="Aporte único (R$)")
    anos: float = Field(gt=0, le=60, title="Prazo em anos")
    retorno_bruto_aa: float = Field(title="Rentabilidade bruta % ao ano", **PCT)
    carregamento: float = Field(default=0, ge=0, le=10, title="Taxa de carregamento (%)")
    taxa_adm: float = Field(default=1, ge=0, le=5, title="Taxa de administração % ao ano")
    plano: Literal["PGBL", "VGBL"] = Field(default="VGBL", title="Plano")


def previdencia(p: Previdencia):
    r = C.previdencia_valor_liquido(p.aporte, p.anos, p.retorno_bruto_aa / 100, carregamento=p.carregamento / 100,
                                    taxa_adm=p.taxa_adm / 100, plano=p.plano)
    return {"Saldo bruto": _r(r["saldo_bruto"]), "Base do IR": _r(r["base_ir"]),
            "Alíquota (regressivo)": _pct(r['aliquota'], 0), "IR": _r(r["ir"]), "Líquido": _r(r["liquido"])}


class Reserva(Base):
    despesa_mensal: float = Field(gt=0, le=1e8, title="Despesa mensal (R$)")
    vinculo: Literal["servidor", "clt", "autonomo", "empresario"] = Field(default="clt", title="Tipo de renda")
    dependentes: int = Field(default=0, ge=0, le=20, title="Dependentes")


def reserva(p: Reserva):
    r = C.reserva_emergencia(p.despesa_mensal, p.vinculo, p.dependentes)
    return {"Meses sugeridos": r["meses_sugeridos"], "Valor sugerido": _r(r["valor_sugerido"]), "Onde guardar": r["onde"]}


REGISTRO = {
    "renda_fixa": ("Renda fixa líquida (CDB, LCI, Tesouro)", RendaFixa, renda_fixa),
    "equivalencia": ("Isento x tributado", Equivalencia, equivalencia),
    "aportes": ("Aportes mensais", Aportes, aportes),
    "meta": ("Aporte para uma meta", Meta, meta),
    "irpf_mensal": ("IR do salário em 2026", IrpfMensal, irpf_mensal),
    "pgbl_vgbl": ("PGBL x VGBL", PgblVgbl, pgbl_vgbl),
    "previdencia": ("Previdência: saldo e IR", Previdencia, previdencia),
    "financiamento": ("Financiamento Price ou SAC", Financiamento, financiamento),
    "independencia": ("Independência financeira", Independencia, independencia),
    "reserva": ("Reserva de emergência", Reserva, reserva),
}


def catalogo() -> list[dict]:
    out = []
    for nome, (titulo, modelo, _) in REGISTRO.items():
        campos = []
        for k, f in modelo.model_fields.items():
            anot = f.annotation
            tipo = ("data" if anot is date else "booleano" if anot is bool else
                    "opcao" if getattr(anot, "__origin__", None) is Literal else
                    "inteiro" if anot is int else "numero")
            campos.append({"nome": k, "rotulo": f.title or k, "tipo": tipo,
                           "padrao": None if f.is_required() else (f.default.isoformat() if isinstance(f.default, date) else f.default),
                           "opcoes": list(anot.__args__) if tipo == "opcao" else None})
        out.append({"nome": nome, "titulo": titulo, "campos": campos})
    return out


def calcular(nome: str, entrada: dict) -> dict:
    if nome not in REGISTRO:
        raise KeyError(nome)
    _, modelo, fn = REGISTRO[nome]
    return fn(modelo.model_validate(entrada))
