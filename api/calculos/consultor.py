"""
Investimento dos Guri: biblioteca de cálculo para investimentos de pessoa física no Brasil.

Somente bibliotecas padrão + pandas/numpy/scipy (opcionais em partes específicas).
Todas as regras tributárias estão em constantes no topo, com a data de referência,
para que sejam revisadas quando a lei mudar. Ver references/tributacao.md.

Uso rápido (CLI):
    python3 consultor.py renda-fixa --valor 10000 --inicio 2026-01-02 --fim 2028-01-03 --pct-cdi 110 --cdi 13.65
    python3 consultor.py equivalente --taxa-isenta 92 --dias 400
    python3 consultor.py aportes --inicial 5000 --mensal 1000 --taxa-aa 12 --meses 120
    python3 consultor.py rv --arquivo templates/movimentacoes_modelo.csv
    python3 consultor.py agenda --arquivo templates/proventos_modelo.csv
"""
from __future__ import annotations

import argparse
import csv
import math
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Iterable

# ---------------------------------------------------------------------------
# REGRAS VIGENTES (referência: dezembro de 2026). Revisar a cada mudança legal.
# ---------------------------------------------------------------------------
REGRAS_DATA_REFERENCIA = "2026-12-09"

# Tabela regressiva de IR: renda fixa, Tesouro, CDB, debêntures comuns, fundos de longo prazo
IR_REGRESSIVO = [(180, 0.225), (360, 0.20), (720, 0.175), (math.inf, 0.15)]
IR_FUNDO_CURTO_PRAZO = [(180, 0.225), (math.inf, 0.20)]
COME_COTAS_LONGO = 0.15  # maio e novembro
COME_COTAS_CURTO = 0.20

# IOF regressivo nos primeiros 29 dias (percentual do rendimento), índice = dias corridos
IOF_TABELA = [100, 96, 93, 90, 86, 83, 80, 76, 73, 70, 66, 63, 60, 56, 53, 50, 46, 43, 40,
              36, 33, 30, 26, 23, 20, 16, 13, 10, 6, 3, 0]

# Renda variável (apuração mensal, DARF código 6015 até o último dia útil do mês seguinte)
RV_ALIQ = {
    "acao_swing": 0.15, "acao_day": 0.20,
    "etf_swing": 0.15, "etf_day": 0.20,
    "bdr_swing": 0.15, "bdr_day": 0.20,
    "fii_swing": 0.20, "fii_day": 0.20,
}
RV_ISENCAO_VENDAS_ACOES_MES = 20_000.00  # só ações à vista, swing trade
IRRF_DEDO_DURO_SWING = 0.00005  # 0,005% sobre o valor de venda
IRRF_DEDO_DURO_DAY = 0.01       # 1% sobre o ganho
DARF_MINIMO = 10.00

# Proventos
JCP_ALIQ = 0.175                       # LC 224/2025, desde 01/01/2026
JCP_ALIQ_ATE_2025 = 0.15
VIGENCIA_REFORMA_2026 = date(2026, 1, 1)  # JCP a 17,5% e retenção de dividendos acima de R$ 50 mil
DIVIDENDO_LIMITE_MES_POR_FONTE = 50_000.00  # Lei 15.270/2025
TESOURO_SELIC_ISENCAO_CUSTODIA = 10_000.0  # B3: Tesouro Selic sem custódia até R$ 10 mil por CPF; 0,20% sobre o excedente
TIPOS_CAPITAL = frozenset({"amortizacao", "restituicao_capital"})  # devolvem capital: reduzem o custo, não são renda
DIVIDENDO_RETENCAO = 0.10              # sobre o total do mês, se passar do limite (efeito degrau)

# IRPF mínimo (Lei 15.270/2025): alíquota cresce linearmente de 0% (600 mil) a 10% (1,2 milhão)
IRPFM_INICIO = 600_000.00
IRPFM_TETO = 1_200_000.00

# Cripto (regime nacional, ganho de capital)
CRIPTO_ISENCAO_VENDAS_MES = 35_000.00
GANHO_CAPITAL_FAIXAS = [(5_000_000, 0.15), (10_000_000, 0.175), (30_000_000, 0.20), (math.inf, 0.225)]

# Aplicações financeiras no exterior (Lei 14.754/2023): 15% no ajuste anual
EXTERIOR_ALIQ = 0.15

# Previdência, regime regressivo (anos de cada aporte)
PREV_REGRESSIVO = [(2, 0.35), (4, 0.30), (6, 0.25), (8, 0.20), (10, 0.15), (math.inf, 0.10)]


# ---------------------------------------------------------------------------
# Calendário: feriados nacionais / ANBIMA e dias úteis
# ---------------------------------------------------------------------------
def _pascoa(ano: int) -> date:
    a = ano % 19; b = ano // 100; c = ano % 100
    d = b // 4; e = b % 4; f = (b + 8) // 25; g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i = c // 4; k = c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mes = (h + l - 7 * m + 114) // 31
    dia = ((h + l - 7 * m + 114) % 31) + 1
    return date(ano, mes, dia)


def feriados(ano: int) -> set[date]:
    p = _pascoa(ano)
    fs = {date(ano, 1, 1), date(ano, 4, 21), date(ano, 5, 1), date(ano, 9, 7),
          date(ano, 10, 12), date(ano, 11, 2), date(ano, 11, 15), date(ano, 12, 25),
          p - timedelta(days=48), p - timedelta(days=47),  # Carnaval
          p - timedelta(days=2),                           # Sexta-feira Santa
          p + timedelta(days=60)}                          # Corpus Christi
    if ano >= 2024:
        fs.add(date(ano, 11, 20))  # Consciência Negra (Lei 14.759/2023)
    return fs


_cache_feriados: dict[int, set[date]] = {}


def eh_dia_util(d: date) -> bool:
    if d.weekday() >= 5:
        return False
    if d.year not in _cache_feriados:
        _cache_feriados[d.year] = feriados(d.year)
    return d not in _cache_feriados[d.year]


def dias_uteis(inicio: date, fim: date) -> int:
    """Dias úteis no intervalo [inicio, fim) (convenção de mercado: conta o dia da aplicação, não o do resgate)."""
    n, d = 0, inicio
    while d < fim:
        if eh_dia_util(d):
            n += 1
        d += timedelta(days=1)
    return n


def ultimo_dia_util_do_mes(ano: int, mes: int) -> date:
    d = date(ano + (mes == 12), (mes % 12) + 1, 1) - timedelta(days=1)
    while not eh_dia_util(d):
        d -= timedelta(days=1)
    return d


def vencimento_darf(ano: int, mes: int) -> date:
    """DARF de renda variável/cripto: último dia útil do mês seguinte ao da operação."""
    return ultimo_dia_util_do_mes(ano + (mes == 12), (mes % 12) + 1)


# ---------------------------------------------------------------------------
# Taxas
# ---------------------------------------------------------------------------
def aa_para_am(taxa_aa: float) -> float:
    return (1 + taxa_aa) ** (1 / 12) - 1


def am_para_aa(taxa_am: float) -> float:
    return (1 + taxa_am) ** 12 - 1


def aa_para_du(taxa_aa: float) -> float:
    """Taxa ao dia útil, base 252."""
    return (1 + taxa_aa) ** (1 / 252) - 1


def acumular(taxas: Iterable[float]) -> float:
    f = 1.0
    for t in taxas:
        f *= 1 + t
    return f - 1


def taxa_real(nominal: float, inflacao: float) -> float:
    """Fisher: (1+n)/(1+i) - 1."""
    return (1 + nominal) / (1 + inflacao) - 1


# ---------------------------------------------------------------------------
# Tributação
# ---------------------------------------------------------------------------
def _faixa(tabela, x):
    for lim, aliq in tabela:
        if x <= lim:
            return aliq
    return tabela[-1][1]


def aliquota_ir_renda_fixa(dias_corridos: int) -> float:
    return _faixa(IR_REGRESSIVO, dias_corridos)


def aliquota_iof(dias_corridos: int) -> float:
    return 0.0 if dias_corridos >= 30 else IOF_TABELA[max(dias_corridos, 0)] / 100


def aliquota_previdencia_regressiva(anos: float) -> float:
    return _faixa(PREV_REGRESSIVO, anos)


def ir_ganho_capital(ganho: float) -> float:
    """IR progressivo de ganho de capital (cripto nacional, imóveis etc.), aplicado por faixa."""
    imposto, anterior = 0.0, 0.0
    for lim, aliq in GANHO_CAPITAL_FAIXAS:
        base = min(ganho, lim) - anterior
        if base <= 0:
            break
        imposto += base * aliq
        anterior = lim
    return imposto


def retencao_dividendos_mes(total_mes_mesma_empresa: float) -> float:
    """Lei 15.270/2025: 10% sobre o TOTAL se passar de R$ 50 mil no mês, mesma empresa, mesmo CPF."""
    return total_mes_mesma_empresa * DIVIDENDO_RETENCAO if total_mes_mesma_empresa > DIVIDENDO_LIMITE_MES_POR_FONTE else 0.0


def aliquota_irpfm(renda_anual_total: float) -> float:
    """Alíquota do imposto mínimo anual (antes de abater o IR já pago). Confirmar base de cálculo na lei."""
    if renda_anual_total <= IRPFM_INICIO:
        return 0.0
    if renda_anual_total >= IRPFM_TETO:
        return 0.10
    return 0.10 * (renda_anual_total - IRPFM_INICIO) / (IRPFM_TETO - IRPFM_INICIO)


def _fator_bruto(taxa: float, dias_corridos: int, unidade: str, cdi_aa: float) -> float:
    """Fator de crescimento no prazo. unidade 'aa': taxa em % ao ano, base 365 dias corridos;
    'cdi': taxa em % do CDI, base 252 (dias úteis estimados em 252/365 dos corridos)."""
    if unidade == "cdi":
        return (1 + aa_para_du(cdi_aa) * taxa / 100) ** (dias_corridos * 252 / 365)
    return (1 + taxa / 100) ** (dias_corridos / 365)


def _taxa_do_fator(fator: float, dias_corridos: int, unidade: str, cdi_aa: float) -> float:
    if unidade == "cdi":
        return (fator ** (365 / (dias_corridos * 252)) - 1) / aa_para_du(cdi_aa) * 100
    return (fator ** (365 / dias_corridos) - 1) * 100


def taxa_equivalente_tributada(taxa_isenta: float, dias_corridos: int, unidade: str = "aa",
                               cdi_aa: float = 0.1365) -> float:
    """Taxa que um título tributado (CDB) precisa pagar para o resgate líquido empatar com o de um isento
    (LCI/LCA/CRI/CRA/debênture incentivada) no mesmo prazo, com juros compostos. O IOF de prazo curto
    vale para os dois e se cancela. Devolve na mesma unidade da taxa informada."""
    ganho_isento = _fator_bruto(taxa_isenta, dias_corridos, unidade, cdi_aa) - 1
    ganho_bruto = ganho_isento / (1 - aliquota_ir_renda_fixa(dias_corridos))
    return _taxa_do_fator(1 + ganho_bruto, dias_corridos, unidade, cdi_aa)


def taxa_equivalente_isenta(taxa_tributada: float, dias_corridos: int, unidade: str = "aa",
                            cdi_aa: float = 0.1365) -> float:
    ganho_bruto = _fator_bruto(taxa_tributada, dias_corridos, unidade, cdi_aa) - 1
    ganho_liquido = ganho_bruto * (1 - aliquota_ir_renda_fixa(dias_corridos))
    return _taxa_do_fator(1 + ganho_liquido, dias_corridos, unidade, cdi_aa)


# ---------------------------------------------------------------------------
# Simulação de renda fixa
# ---------------------------------------------------------------------------
@dataclass
class ResultadoRF:
    valor: float
    bruto: float
    rendimento: float
    iof: float
    ir: float
    liquido: float
    dias_corridos: int
    dias_uteis: int
    aliquota_ir: float
    rent_liquida_periodo: float
    rent_liquida_aa: float
    custodia: float = 0.0

    def resumo(self) -> str:
        return (f"Aplicado {_fmt(self.valor)} por {self.dias_corridos} dias ({self.dias_uteis} úteis)\n"
                f"Bruto {_fmt(self.bruto)} | rendimento {_fmt(self.rendimento)}\n"
                f"IOF {_fmt(self.iof)} | IR ({self.aliquota_ir:.1%}) {_fmt(self.ir)}\n"
                f"Líquido {_fmt(self.liquido)} | {self.rent_liquida_periodo:.2%} no período, "
                f"{self.rent_liquida_aa:.2%} a.a. equivalente")


def _saldo_com_custodia_isenta(valor: float, fator: float, du: int, custodia_aa: float, isento: float) -> float:
    """Custódia dia a dia só sobre o que passa de `isento`. Sem isenção, dá o mesmo que a fórmula fechada."""
    if du <= 0:
        return valor
    cresce, taxa_dia, saldo = fator ** (1 / du), 1 - (1 + custodia_aa) ** (-1 / 252), valor
    for _ in range(du):
        saldo *= cresce
        saldo -= max(saldo - isento, 0.0) * taxa_dia
    return saldo


def simular_renda_fixa(valor: float, inicio: date, fim: date, *, tipo: str = "pos",
                       pct_cdi: float = 100.0, cdi_aa: float = 0.1365,
                       taxa_pre_aa: float = 0.0, ipca_aa: float = 0.045, spread_aa: float = 0.0,
                       isento: bool = False, custodia_aa: float = 0.0,
                       custodia_isento_ate: float = 0.0) -> ResultadoRF:
    """
    tipo='pos'  : % do CDI (cdi_aa constante, base 252)
    tipo='pre'  : taxa_pre_aa, base 252
    tipo='ipca' : (1+ipca)(1+spread) - 1, ipca e spread anuais, base 252 (aproximação)
    custodia_aa : ex.: 0.002 para a taxa B3 do Tesouro Direto, cobrada dia a dia sobre o saldo
                  (não sobre o valor aplicado); sai do rendimento antes do IR
    custodia_isento_ate : saldo sem custódia (Tesouro Selic: R$ 10 mil por CPF); cobra só sobre o excedente
    """
    du = dias_uteis(inicio, fim)
    dc = (fim - inicio).days
    if tipo == "pos":
        fator = (1 + aa_para_du(cdi_aa) * pct_cdi / 100) ** du
    elif tipo == "pre":
        fator = (1 + taxa_pre_aa) ** (du / 252)
    elif tipo == "ipca":
        fator = ((1 + ipca_aa) * (1 + spread_aa)) ** (du / 252)
    else:
        raise ValueError("tipo deve ser pos, pre ou ipca")
    sem_custodia = valor * fator
    if custodia_aa and custodia_isento_ate > 0:
        bruto = _saldo_com_custodia_isenta(valor, fator, du, custodia_aa, custodia_isento_ate)
    else:
        bruto = sem_custodia / (1 + custodia_aa) ** (du / 252) if custodia_aa else sem_custodia
    rend = bruto - valor
    iof = max(rend, 0) * aliquota_iof(dc)
    aliq = 0.0 if isento else aliquota_ir_renda_fixa(dc)
    ir = max(rend - iof, 0) * aliq
    liq = bruto - iof - ir
    rp = liq / valor - 1
    raa = (1 + rp) ** (252 / du) - 1 if du else 0.0
    return ResultadoRF(valor, bruto, rend, iof, ir, liq, dc, du, aliq, rp, raa, sem_custodia - bruto)


# ---------------------------------------------------------------------------
# Simulação de aportes e metas
# ---------------------------------------------------------------------------
def simular_aportes(inicial: float, mensal: float, taxa_aa: float, meses: int,
                    inflacao_aa: float = 0.0, reajuste_aporte_aa: float = 0.0):
    """Retorna lista de dicts mês a mês (nominal e real). Aporte no fim de cada mês."""
    tm = aa_para_am(taxa_aa)
    im = aa_para_am(inflacao_aa)
    saldo, investido, linhas = inicial, inicial, []
    aporte = mensal
    for m in range(1, meses + 1):
        saldo *= 1 + tm
        if m > 1 and (m - 1) % 12 == 0 and reajuste_aporte_aa:
            aporte *= 1 + reajuste_aporte_aa
        saldo += aporte
        investido += aporte
        real = saldo / (1 + im) ** m
        linhas.append({"mes": m, "aporte": aporte, "investido": investido, "saldo": saldo,
                       "juros_acumulados": saldo - investido, "saldo_real": real})
    return linhas


def aporte_necessario(meta: float, inicial: float, taxa_aa: float, meses: int) -> float:
    """Aporte mensal para chegar à meta. Zero quando o valor inicial já chega lá sozinho (nunca negativo)."""
    tm = aa_para_am(taxa_aa)
    fv_ini = inicial * (1 + tm) ** meses
    if fv_ini >= meta:
        return 0.0
    if tm == 0:
        return (meta - fv_ini) / meses
    return (meta - fv_ini) * tm / ((1 + tm) ** meses - 1)


def renda_passiva_sustentavel(patrimonio: float, taxa_real_aa: float) -> float:
    """Renda mensal que preserva o poder de compra (retira só o juro real)."""
    return patrimonio * aa_para_am(taxa_real_aa)


def monte_carlo(inicial: float, mensal: float, ret_aa: float, vol_aa: float, meses: int,
                n: int = 5000, seed: int = 42):
    import numpy as np
    rng = np.random.default_rng(seed)
    mu = math.log(1 + ret_aa) / 12
    sig = vol_aa / math.sqrt(12)
    r = np.exp(rng.normal(mu - sig ** 2 / 2, sig, size=(n, meses))) - 1
    saldo = np.full(n, float(inicial))
    for m in range(meses):
        saldo = saldo * (1 + r[:, m]) + mensal
    p = np.percentile(saldo, [5, 25, 50, 75, 95])
    return dict(zip(["p5", "p25", "p50", "p75", "p95"], p.round(2).tolist()))


# ---------------------------------------------------------------------------
# Rentabilidade de carteira
# ---------------------------------------------------------------------------
def xirr_detalhado(fluxos: list[tuple[date, float]]) -> dict:
    """TIR anualizada com datas irregulares (M18). Aportes negativos, resgates e saldo final positivos;
    a ordem dos fluxos não importa. Devolve todas as raízes e um aviso quando há mais de uma."""
    try:
        from calc import escolher_raiz, raizes_reais
    except ImportError:  # carregado como calculos.consultor pela API
        from calculos.calc import escolher_raiz, raizes_reais
    if not any(v < 0 for _, v in fluxos) or not any(v > 0 for _, v in fluxos):
        raise ValueError("a TIR precisa de ao menos um aporte e um resgate (ou saldo final)")
    t0 = min(d for d, _ in fluxos)
    if all(d == t0 for d, _ in fluxos):
        raise ValueError("todos os fluxos têm a mesma data: não há prazo para medir a taxa")

    def npv(r):
        return sum(v / (1 + r) ** ((d - t0).days / 365.0) for d, v in fluxos)
    raizes = raizes_reais(npv)
    taxa = escolher_raiz(raizes)
    aviso = None
    if len(raizes) > 1:
        lista = ", ".join(f"{r * 100:.2f}%".replace(".", ",") for r in raizes)
        aviso = f"Os fluxos trocam de sinal mais de uma vez e admitem {len(raizes)} taxas ({lista}); usada a mais perto de zero."
    return {"taxa": taxa, "raizes": raizes, "aviso": aviso}


def xirr(fluxos: list[tuple[date, float]]) -> float:
    """TIR anualizada; com várias raízes, a mais perto de zero (ver xirr_detalhado)."""
    return xirr_detalhado(fluxos)["taxa"]


def modified_dietz(v_ini: float, v_fim: float, fluxos: list[tuple[float, float]]) -> float | None:
    """Retorno do período. fluxos: (peso_tempo_restante 0..1, valor) com aporte positivo.
    Sem capital médio positivo (carteira vazia, ou retiradas maiores que o saldo) não há base: None."""
    liq = sum(v for _, v in fluxos)
    base = v_ini + sum(w * v for w, v in fluxos)
    if base <= 1e-9:
        return None
    return (v_fim - v_ini - liq) / base


def _pesos_do_mes(mes: str, fluxos: list[dict]) -> list[tuple[float, float]]:
    """Fluxos datados do mês viram (fração do mês que o dinheiro ficou aplicado, valor)."""
    ano, m = map(int, mes.split("-"))
    dias = ((date(ano + m // 12, m % 12 + 1, 1)) - date(ano, m, 1)).days
    out = []
    for f in fluxos:
        d = _data(f)
        out.append(((dias - d.day + 1) / dias, float(f["valor"])))
    return out


def twr_mensal(series: list[dict]) -> list[dict]:
    """
    series: [{'mes':'2026-01','valor_inicio':..,'valor_fim':..,'aportes':..}] com aportes líquidos no meio
    do mês, ou 'fluxos': [{'data':'2026-01-10','valor':..}] para pesar cada aporte pela data (M18).
    Retorna retorno mensal (Dietz) e acumulado encadeado (TWR). Mês sem base (carteira vazia) fica com
    retorno None e sem_base True, e não mexe no acumulado.
    """
    out, acum = [], 1.0
    for s in series:
        fl = _pesos_do_mes(s["mes"], s["fluxos"]) if s.get("fluxos") else [(0.5, s.get("aportes", 0.0))]
        r = modified_dietz(s["valor_inicio"], s["valor_fim"], fl)
        if r is not None:
            acum *= 1 + r
        out.append({**s, "retorno": r, "acumulado": acum - 1, "sem_base": r is None})
    return out


def comparar_benchmark(retornos: list[float], bench: list[float]) -> dict:
    c = acumular(retornos)
    b = acumular(bench)
    return {"carteira": c, "benchmark": b, "pct_do_benchmark": c / b if b else float("nan"),
            "excesso": (1 + c) / (1 + b) - 1}


# ---------------------------------------------------------------------------
# Renda variável: preço médio e apuração mensal (Decimal / centavos - V2-14)
# ---------------------------------------------------------------------------
_ZERO = Decimal("0")
_CENT = Decimal("0.01")
_EPS_DEC = Decimal("1e-9")


def _dec(valor) -> Decimal:
    """Converte entrada numérica para Decimal exato, rejeitando NaN, +Inf, -Inf e booleanos."""
    if isinstance(valor, bool):
        raise ValueError("valor numérico inválido (booleano)")
    if valor is None or valor == "":
        return _ZERO
    if isinstance(valor, Decimal):
        d = valor
    else:
        try:
            d = Decimal(str(valor).strip() if isinstance(valor, str) else str(valor))
        except InvalidOperation as exc:
            raise ValueError(f"valor numérico inválido: {valor!r}") from exc
    if not d.is_finite():
        raise ValueError("valor numérico inválido (NaN/Inf)")
    return d


def _cent(d: Decimal) -> Decimal:
    return d.quantize(_CENT, rounding=ROUND_HALF_UP)


def somar_centavos(valores: Iterable) -> int:
    """Soma valores em reais usando Decimal (ROUND_HALF_UP) e retorna centavos inteiros exatos."""
    total = sum((_dec(v) for v in valores), _ZERO)
    return int((_cent(total) * 100).to_integral_value(rounding=ROUND_HALF_UP))


@dataclass
class Posicao:
    qtd: Decimal = _ZERO
    custo: Decimal = _ZERO

    @property
    def pm(self) -> Decimal:
        return self.custo / self.qtd if self.qtd else _ZERO


def _categoria(classe: str, day: bool) -> str:
    return f"{classe}_{'day' if day else 'swing'}"


def _num(o: dict, campo: str) -> Decimal:
    return _dec(o.get(campo))


def _corretora_de(o: dict) -> str:
    return str(o.get("corretora") or "").strip().upper()


def _pregao(ops: list[dict], pz: Posicao, meses: dict, mes: str) -> Decimal:
    """Um papel num dia. Day trade é pareado por (dia, ativo, corretora), conforme Lei 9.959/2000
    art. 8º §1º I 'a' e II (redação Lei 12.350/2010), sem tocar no estoque anterior. Compras que
    sobram entram no estoque; eventos societários ajustam o estoque; vendas que sobram saem pelo
    preço médio (operação comum). Todo o cálculo interno usa Decimal para preservar centavos."""
    irrf_dt_aliq = _dec(IRRF_DEDO_DURO_DAY)
    irrf_sw_aliq = _dec(IRRF_DEDO_DURO_SWING)
    por_corr: dict[str, list[dict]] = defaultdict(list)
    for o in ops:
        t = o["tipo"].upper()
        if t in ("C", "V"):
            por_corr[_corretora_de(o)].append(o)

    vendas_sobra: list[tuple[Decimal, Decimal, Decimal, str]] = []
    for corr in sorted(por_corr):
        ops_c = por_corr[corr]
        compras = [o for o in ops_c if o["tipo"].upper() == "C"]
        vendas = [o for o in ops_c if o["tipo"].upper() == "V"]
        qc = sum((_num(o, "qtd") for o in compras), _ZERO)
        qv = sum((_num(o, "qtd") for o in vendas), _ZERO)
        custo_c = sum((_num(o, "qtd") * _num(o, "preco") + _num(o, "custos") for o in compras), _ZERO)
        bruto_v = sum((_num(o, "qtd") * _num(o, "preco") for o in vendas), _ZERO)
        liq_v = bruto_v - sum((_num(o, "custos") for o in vendas), _ZERO)
        classe = str(next((o.get("classe") for o in compras + vendas if o.get("classe")), "acao")).lower()
        qdt = min(qc, qv)
        if qdt > _ZERO:
            m = meses[mes]
            ganho = liq_v * qdt / qv - custo_c * qdt / qc
            cat = _categoria(classe, True)
            m[f"res_{cat}"] += ganho
            m[f"vendas_{cat}"] += bruto_v * qdt / qv
            if ganho > _ZERO:
                m["irrf_day"] += ganho * irrf_dt_aliq
        if qc > qdt:
            pz.qtd += qc - qdt
            pz.custo += custo_c * (qc - qdt) / qc
        if qv > qdt:
            q_sobra = qv - qdt
            vendas_sobra.append((q_sobra, bruto_v * q_sobra / qv, liq_v * q_sobra / qv, classe))

    for o in ops:
        t = o["tipo"].upper()
        if t in ("D", "G"):  # desdobramento ou grupamento: muda a quantidade, mantém o custo total
            fator = _dec(o.get("fator") if o.get("fator") is not None else o["qtd"])
            if fator <= _ZERO:
                raise ValueError("fator de desdobramento/grupamento deve ser positivo")
            pz.qtd *= fator
        elif t == "B":  # bonificação: entra a quantidade nova pelo custo atribuído pela empresa
            qb = _num(o, "qtd")
            pz.qtd += qb
            pz.custo += qb * _num(o, "preco")
        elif t == "R":  # capital devolvido: reduz o custo de aquisição, a quantidade não muda (M09)
            pz.custo = max(pz.custo - _num(o, "valor"), _ZERO)

    faltam_total = _ZERO
    for q, bruto_q, liq_q, classe in vendas_sobra:
        tem = min(q, max(pz.qtd, _ZERO))
        faltam = q - tem if q - tem > _EPS_DEC else _ZERO
        custo_baixado = (pz.custo * tem / pz.qtd) if pz.qtd > _ZERO and tem > _ZERO else _ZERO
        ganho = (liq_q * tem / q) - custo_baixado if q > _ZERO and tem > _ZERO else _ZERO
        if faltam > _ZERO or tem >= pz.qtd - _EPS_DEC:  # vendeu tudo o que havia: zera sem resíduo
            pz.qtd, pz.custo = _ZERO, _ZERO
        else:
            pz.custo -= custo_baixado
            pz.qtd -= tem
        m = meses[mes]
        cat = _categoria(classe, False)
        m[f"res_{cat}"] += ganho
        m[f"vendas_{cat}"] += bruto_q
        m["irrf_swing"] += bruto_q * irrf_sw_aliq
        if faltam > _ZERO:
            m["incompleto"] = True
            faltam_total += faltam
    return faltam_total


def _data(o: dict) -> date:
    return datetime.strptime(o["data"], "%Y-%m-%d").date() if isinstance(o["data"], str) else o["data"]


def apurar_renda_variavel(operacoes: list[dict], saldos: dict | None = None) -> dict:
    """
    saldos (opcional), de antes do primeiro lançamento: {"prejuizo": {"comum_swing"|"comum_day"|"fii": valor},
               "irrf": {"ano": AAAA, "valor": IRRF do ano ainda não abatido}}.
    operacoes: dicts com data (YYYY-MM-DD), ticker, classe (acao|etf|fii|bdr), tipo (C|V),
               qtd, preco, custos (corretagem+emolumentos), corretora (opcional, para day trade).
               Eventos: tipo D (desdobramento) ou G (grupamento) com fator (ex.: 2 ou 0.1),
               B (bonificação) com qtd recebida e preco = custo unitário atribuído,
               R (amortização ou devolução de capital recebida) com valor total: reduz o custo.
    Regras: preço médio com custos em Decimal; day trade reconhecido por papel, pregão e corretora;
    isenção de R$ 20 mil/mês só para ações swing;
    prejuízo compensável dentro do mesmo grupo (comum swing x day trade; FII separado);
    IRRF dedo-duro separado (swing x day) e abatido; DARF < R$ 10 acumula para o mês seguinte.
    """
    por_dia: dict[tuple, list[dict]] = defaultdict(list)
    for o in operacoes:
        por_dia[(_data(o), o["ticker"])].append(o)
    pos: dict[str, Posicao] = defaultdict(Posicao)
    meses: dict[str, dict] = defaultdict(lambda: defaultdict(lambda: _ZERO))
    pendencias = []
    for d, ticker in sorted(por_dia, key=lambda k: (k[0], str(k[1]))):
        faltam = _pregao(por_dia[(d, ticker)], pos[ticker], meses, d.strftime("%Y-%m"))
        if faltam > _ZERO:
            pendencias.append({"ticker": ticker, "data": d.isoformat(), "faltam": float(round(faltam, 8))})

    grupos = {"comum_swing": ["acao_swing", "etf_swing", "bdr_swing"],
              "comum_day": ["acao_day", "etf_day", "bdr_day"],
              "fii": ["fii_swing", "fii_day"]}
    aliqs = {"comum_swing": Decimal("0.15"), "comum_day": Decimal("0.20"), "fii": Decimal("0.20")}
    limite_isencao = _dec(RV_ISENCAO_VENDAS_ACOES_MES)
    darf_min = _dec(DARF_MINIMO)
    saldos = saldos or {}
    prejuizo = {g: _dec((saldos.get("prejuizo") or {}).get(g, 0)) for g in grupos}
    irrf_inicial = saldos.get("irrf") or {}
    saldo_darf = _ZERO
    saldo_irrf, ano_irrf = _dec(irrf_inicial.get("valor", 0)), irrf_inicial.get("ano")
    relatorio = []
    for mes in sorted(meses):
        m = meses[mes]
        isento_acoes = _ZERO
        linha: dict = {"mes": mes, "isento_acoes": 0.0}
        if m.get("incompleto"):
            linha["incompleto"] = True  # venda sem compra no histórico: DARF provisório
        imposto_total = _ZERO
        for g, cats in grupos.items():
            base_g, imp_g = _ZERO, _ZERO
            for cat in cats:
                res = m.get(f"res_{cat}", _ZERO)
                if cat == "acao_swing" and m.get("vendas_acao_swing", _ZERO) <= limite_isencao and res != _ZERO:
                    if res > _ZERO:
                        isento_acoes += res
                        continue
                base_g += res
            # compensação: aplica prejuízo acumulado do grupo
            if base_g > _ZERO:
                usar = min(base_g, prejuizo[g])
                base_g -= usar
                prejuizo[g] -= usar
            elif base_g < _ZERO:
                prejuizo[g] += -base_g
                base_g = _ZERO
            if base_g > _ZERO:
                imp_g = _cent(base_g * aliqs[g])
            linha[f"base_{g}"] = float(_cent(base_g))
            linha[f"ir_{g}"] = float(imp_g)
            imposto_total += imp_g
        linha["isento_acoes"] = float(_cent(isento_acoes))
        ano, mm = map(int, mes.split("-"))
        if ano != ano_irrf:  # IRRF não usado só compensa dentro do mesmo ano-calendário
            saldo_irrf, ano_irrf = _ZERO, ano
        irrf_sw = _cent(m.get("irrf_swing", _ZERO))
        irrf_dy = _cent(m.get("irrf_day", _ZERO))
        irrf_disp = irrf_sw + irrf_dy + saldo_irrf
        irrf = min(irrf_disp, imposto_total)
        saldo_irrf = irrf_disp - irrf
        devido = imposto_total - irrf + saldo_darf
        linha["irrf_swing"] = float(irrf_sw)
        linha["irrf_day"] = float(irrf_dy)
        linha["irrf_a_compensar"] = float(_cent(saldo_irrf))
        if devido >= darf_min:
            linha["darf"] = float(_cent(devido))
            linha["vencimento"] = vencimento_darf(ano, mm).isoformat()
            saldo_darf = _ZERO
        else:
            linha["darf"] = 0.0
            saldo_darf = devido
            linha["acumulado_para_proximo_mes"] = float(_cent(devido))
        linha["irrf_abatido"] = float(_cent(irrf))
        linha["prejuizo_a_compensar"] = {k: float(_cent(v)) for k, v in prejuizo.items()}
        relatorio.append(linha)
    posicoes = {
        t: {
            "qtd": float(p.qtd),
            "preco_medio": float(p.pm.quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)),
            "custo_total": float(_cent(p.custo)),
        }
        for t, p in pos.items()
        if p.qtd > _EPS_DEC
    }
    return {"meses": relatorio, "posicoes": posicoes, "pendencias": pendencias}


CHECKLIST_IRPF_ANUAL = [
    "Reunir os informes de rendimentos das corretoras, do Tesouro Direto e das plataformas de renda fixa.",
    "Conferir os DARFs de renda variável pagos em cada mês do ano e o que ficou acumulado.",
    "Conferir prejuízos a compensar de anos anteriores e o que ainda cabe usar neste ano.",
    "Conferir o IRRF dedo-duro (day trade) abatido no ano e o saldo que passou para o ano seguinte.",
    "Conferir dividendos e JCP: retenção de 10% em dividendos acima de R$ 50 mil/mês por PJ (desde 2026).",
    "Levar os custos de aquisição por ativo em 31/12 para a ficha de Bens e Direitos.",
]


def relatorio_fiscal_anual(operacoes: list[dict], ano: int, saldos: dict | None = None) -> dict:
    """V2-21: relatório fiscal anual auxiliar (PROVISÓRIO, aguarda homologação contábil).

    Posição e custo de aquisição em 31/12, resultado mês a mês do ano, prejuízo a compensar
    no fim do ano e checklist do IRPF. Não emite DARF e não substitui contador.
    """
    if not 1990 <= ano <= 2100:
        raise ValueError("ano inválido")
    ate_o_fim = [o for o in operacoes if o["data"] <= f"{ano}-12-31"]
    apuracao = apurar_renda_variavel(ate_o_fim, saldos)
    meses_do_ano = [m for m in apuracao["meses"] if m["mes"].startswith(str(ano))]
    posicoes = [{"ticker": t, **p} for t, p in sorted(apuracao["posicoes"].items())]
    resumo = {"isento_acoes": round(sum(m["isento_acoes"] for m in meses_do_ano), 2),
              "ir": round(sum(m.get("ir_comum_swing", 0.0) + m.get("ir_comum_day", 0.0) + m.get("ir_fii", 0.0)
                              for m in meses_do_ano), 2),
              "irrf_abatido": round(sum(m["irrf_abatido"] for m in meses_do_ano), 2),
              "darf": round(sum(m["darf"] for m in meses_do_ano), 2),
              "vendas_com_registro": len(meses_do_ano)}
    if meses_do_ano:
        prejuizo_final = meses_do_ano[-1]["prejuizo_a_compensar"]
    elif saldos and saldos.get("prejuizo"):
        prejuizo_final = {g: round(v, 2) for g, v in saldos["prejuizo"].items()}
    else:
        prejuizo_final = None
    return {"ano": ano, "selo": "PROVISORIO_AGUARDANDO_HOMOLOGACAO_CONTABIL",
            "aviso": "Relatório auxiliar: não emite DARF e não substitui contador.",
            "posicoes_31_12": posicoes, "resumo_do_ano": resumo,
            "prejuizo_a_compensar_31_12": prejuizo_final,
            "meses": meses_do_ano, "checklist_irpf": CHECKLIST_IRPF_ANUAL,
            "pendencias": apuracao["pendencias"]}


def simular_venda(operacoes: list[dict], venda: dict, saldos: dict | None = None) -> dict:
    """V2-21: simulação pré-operação de uma venda, sem gravar nada.

    Recebe as operações atuais e a venda candidata (data, ticker, classe, qtd, preco, custos);
    devolve o mês da venda com isenção, base, IR, DARF e prejuízo restante, calculado no mesmo
    motor da apuração real (apurar_renda_variavel) e sem mutar as listas recebidas.
    """
    obrigatorios = ("data", "ticker", "qtd", "preco")
    faltando = [c for c in obrigatorios if not venda.get(c)]
    if faltando:
        raise ValueError(f"venda incompleta: informe {', '.join(faltando)}")
    if int(venda["qtd"]) <= 0 or float(venda["preco"]) <= 0:
        raise ValueError("quantidade e preço devem ser positivos")
    data = venda["data"].isoformat() if isinstance(venda["data"], date) else str(venda["data"])
    candidata = {"classe": "acao", "custos": 0.0, **venda, "data": data, "tipo": "V"}
    combinada = list(operacoes) + [candidata]
    apuracao = apurar_renda_variavel(combinada, saldos)
    mes_venda = data[:7]
    mes = next((m for m in apuracao["meses"] if m["mes"] == mes_venda), None)
    if mes is None:
        raise ValueError("a data da venda precisa ser um mês válido (AAAA-MM-DD)")
    return {"simulacao": True, "mes": mes_venda, "venda": {k: candidata[k] for k in ("data", "ticker", "qtd", "preco", "custos")},
            "isento_acoes": round(mes["isento_acoes"], 2),
            "base_comum_swing": round(mes.get("base_comum_swing", 0.0), 2),
            "base_comum_day": round(mes.get("base_comum_day", 0.0), 2),
            "ir_comum_swing": round(mes.get("ir_comum_swing", 0.0), 2),
            "ir_comum_day": round(mes.get("ir_comum_day", 0.0), 2),
            "irrf_abatido": round(mes["irrf_abatido"], 2),
            "darf": round(mes["darf"], 2),
            "prejuizo_a_compensar": mes["prejuizo_a_compensar"],
            "aviso": "Simulação pré-operação: usa o mesmo motor da apuração real e não grava nada."}


# ---------------------------------------------------------------------------
# Proventos e agenda de pagamentos
# ---------------------------------------------------------------------------
def aliquota_jcp(pagamento: date | None = None) -> float:
    """JCP: 15% até 2025; 17,5% para pagamentos a partir de 01/01/2026 (LC 224/2025). Sem data, a regra atual."""
    return JCP_ALIQ if pagamento is None or pagamento >= VIGENCIA_REFORMA_2026 else JCP_ALIQ_ATE_2025


def liquido_provento(tipo: str, bruto: float, pagamento: date | None = None) -> float:
    if tipo.lower() == "jcp":
        return bruto * (1 - aliquota_jcp(pagamento))
    # dividendos acima de R$ 50 mil/mês/empresa: retenção aplicada em agenda_pagamentos, que vê o mês inteiro.
    # Rendimentos de FII isentos. Dividendo de BDR entra bruto: o IR sai no carnê-leão do mês seguinte
    # (tabela progressiva, DARF 0190) e depende dos demais rendimentos; estimar com calc.ir_progressivo_mensal.
    return bruto


def _status_provento(p: dict, pagamento: date, hoje: date) -> str:
    """Data no futuro: a receber. Data passada: recebido só se confirmado (extrato de movimentação da B3,
    que lista créditos, ou "Recebi" na tela); senão, a confirmar."""
    if pagamento > hoje:
        return "a receber"
    return "recebido" if p.get("confirmado") else "a confirmar"


def _dividendos_retidos(proventos: list[dict]) -> dict:
    """(mês, empresa) dos dividendos de 2026 em diante que passam de R$ 50 mil: 10% sobre o total."""
    total = defaultdict(float)
    for p in proventos:
        if p["tipo"].lower() == "dividendo" and p["data_pagamento"] >= VIGENCIA_REFORMA_2026.isoformat():
            total[(p["data_pagamento"][:7], p["ticker"][:4])] += float(p["valor_por_cota"]) * float(p["qtd"])
    return {k: v for k, v in total.items() if v > DIVIDENDO_LIMITE_MES_POR_FONTE}


def agenda_pagamentos(proventos: list[dict], hoje: date | None = None) -> dict:
    """
    proventos: dicts com ticker, tipo (dividendo|jcp|rendimento_fii|cupom|amortizacao|vencimento),
               data_com, data_pagamento (YYYY-MM-DD), valor_por_cota, qtd, confirmado (opcional).
    Retorna lista ordenada, totais por mês (bruto/líquido) e alertas de retenção de dividendos.
    """
    hoje = hoje or date.today()
    itens, por_mes = [], defaultdict(lambda: {"bruto": 0.0, "liquido": 0.0})
    retidos = _dividendos_retidos(proventos)
    for p in proventos:
        dp = datetime.strptime(p["data_pagamento"], "%Y-%m-%d").date()
        k = dp.strftime("%Y-%m")
        bruto = float(p["valor_por_cota"]) * float(p["qtd"])
        liq = liquido_provento(p["tipo"], bruto, dp)
        if p["tipo"].lower() == "dividendo" and (k, p["ticker"][:4]) in retidos:
            liq = bruto * (1 - DIVIDENDO_RETENCAO)
        natureza = "capital" if p["tipo"].lower() in TIPOS_CAPITAL else "renda"
        itens.append({**p, "bruto": round(bruto, 2), "liquido": round(liq, 2), "natureza": natureza,
                      "status": _status_provento(p, dp, hoje)})
        if natureza == "renda":  # amortização e devolução de capital não são renda (M09)
            por_mes[k]["bruto"] += bruto
            por_mes[k]["liquido"] += liq
    alertas = [f"{m} {emp}: dividendos de R$ {v:,.2f} passam de R$ 50 mil no mês; 10% (R$ {retencao_dividendos_mes(v):,.2f}) "
               "descontados do líquido. Lucros de até 2025 aprovados até 31/12/2025 não têm retenção: confira no informe."
               for (m, emp), v in sorted(retidos.items())]
    itens.sort(key=lambda x: x["data_pagamento"])
    return {"itens": itens, "por_mes": {k: {kk: round(vv, 2) for kk, vv in v.items()} for k, v in sorted(por_mes.items())},
            "alertas": alertas}


def projecao_proventos_12m(proventos: list[dict], hoje: date | None = None) -> dict:
    """V2-20: projeção de renda dos próximos 12 meses, separada em anunciado e estimado.

    Anunciado: pagamentos com data nos próximos 12 meses ainda não recebidos (agenda da carteira).
    Estimado: repetição do líquido recebido nos últimos 12 meses por ativo, descontado o que já
    está anunciado, para não contar duas vezes. Amortização/devolução de capital não entram.
    """
    hoje = hoje or date.today()
    agenda = agenda_pagamentos(proventos, hoje=hoje)
    inicio, fim = hoje - timedelta(days=365), hoje + timedelta(days=365)
    anunciado: dict[str, float] = defaultdict(float)
    historico: dict[str, float] = defaultdict(float)
    for i in agenda["itens"]:
        if i["natureza"] != "renda":
            continue
        dp = datetime.strptime(i["data_pagamento"], "%Y-%m-%d").date()
        if hoje < dp <= fim and i["status"] != "recebido":
            anunciado[i["ticker"]] += i["liquido"]
        elif inicio < dp <= hoje and i["status"] == "recebido":
            historico[i["ticker"]] += i["liquido"]
    por_ticker = []
    for ticker in sorted(set(anunciado) | set(historico)):
        an, hist = round(anunciado.get(ticker, 0.0), 2), round(historico.get(ticker, 0.0), 2)
        est = round(max(0.0, hist - an), 2)
        por_ticker.append({"ticker": ticker, "anunciado_12m": an, "estimado_12m": est,
                           "total_12m": round(an + est, 2)})
    total_anunciado = round(sum(p["anunciado_12m"] for p in por_ticker), 2)
    total_estimado = round(sum(p["estimado_12m"] for p in por_ticker), 2)
    total = round(total_anunciado + total_estimado, 2)
    concentracao, avisos = None, []
    if por_ticker and total > 0:
        top = max(por_ticker, key=lambda p: p["total_12m"])
        concentracao = {"ticker": top["ticker"], "liquido_12m": top["total_12m"],
                        "participacao_pct": round(100 * top["total_12m"] / total, 2)}
        if concentracao["participacao_pct"] > 40:
            avisos.append(f"{top['ticker']} responde por {concentracao['participacao_pct']:.1f}% "
                          "da renda projetada; risco de concentração.")
    if not historico:
        avisos.append("Sem histórico recebido nos últimos 12 meses: a projeção traz só o anunciado.")
    return {"gerado_em": hoje.isoformat(), "janela_12m": [inicio.isoformat(), fim.isoformat()],
            "anunciado_12m": total_anunciado, "estimado_12m": total_estimado, "total_12m": total,
            "concentracao": concentracao, "por_ticker": por_ticker, "avisos": avisos,
            "premissa_estimado": "repetição do líquido recebido nos últimos 12 meses, sem contar duas vezes o já anunciado"}


def cupons_semestrais(valor_face: float, taxa_aa: float, meses_pagamento: tuple[int, int], dia: int,
                      inicio: date, vencimento: date) -> list[tuple[date, float]]:
    """Fluxo de cupons de títulos com juros semestrais (ex.: NTN-B 15/mai e 15/nov; NTN-F 1/jan e 1/jul)."""
    cupom = valor_face * ((1 + taxa_aa) ** 0.5 - 1)
    out, ano = [], inicio.year
    while True:
        for m in meses_pagamento:
            d = date(ano, m, dia)
            if inicio < d <= vencimento:
                out.append((d, cupom))
        ano += 1
        if date(ano, 1, 1) > vencimento:
            break
    return out


# ---------------------------------------------------------------------------
# Utilidades de arquivo
# ---------------------------------------------------------------------------
def ler_csv(caminho: str) -> list[dict]:
    with open(caminho, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _fmt(v):
    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def main():
    ap = argparse.ArgumentParser(description="Investimento dos Guri: calculadoras")
    sp = ap.add_subparsers(dest="cmd", required=True)

    a = sp.add_parser("renda-fixa")
    a.add_argument("--valor", type=float, required=True)
    a.add_argument("--inicio", required=True)
    a.add_argument("--fim", required=True)
    a.add_argument("--tipo", default="pos", choices=["pos", "pre", "ipca"])
    a.add_argument("--pct-cdi", type=float, default=100)
    a.add_argument("--cdi", type=float, default=13.65, help="CDI % a.a.")
    a.add_argument("--pre", type=float, default=0, help="taxa pré % a.a.")
    a.add_argument("--ipca", type=float, default=4.5)
    a.add_argument("--spread", type=float, default=0)
    a.add_argument("--isento", action="store_true")
    a.add_argument("--custodia", type=float, default=0, help="% a.a. (Tesouro: 0.2)")

    b = sp.add_parser("equivalente")
    b.add_argument("--taxa-isenta", type=float, required=True, help="ex.: 92 (% do CDI) ou 12.5 (% a.a.)")
    b.add_argument("--dias", type=int, required=True)

    c = sp.add_parser("aportes")
    c.add_argument("--inicial", type=float, default=0)
    c.add_argument("--mensal", type=float, default=0)
    c.add_argument("--taxa-aa", type=float, required=True)
    c.add_argument("--meses", type=int, required=True)
    c.add_argument("--inflacao", type=float, default=0)

    d = sp.add_parser("rv")
    d.add_argument("--arquivo", required=True)

    e = sp.add_parser("agenda")
    e.add_argument("--arquivo", required=True)

    args = ap.parse_args()
    if args.cmd == "renda-fixa":
        r = simular_renda_fixa(args.valor, date.fromisoformat(args.inicio), date.fromisoformat(args.fim),
                               tipo=args.tipo, pct_cdi=args.pct_cdi, cdi_aa=args.cdi / 100,
                               taxa_pre_aa=args.pre / 100, ipca_aa=args.ipca / 100, spread_aa=args.spread / 100,
                               isento=args.isento, custodia_aa=args.custodia / 100)
        print(r.resumo())
    elif args.cmd == "equivalente":
        aliq = aliquota_ir_renda_fixa(args.dias)
        print(f"Prazo {args.dias} dias, IR {aliq:.1%}: isento de {args.taxa_isenta} equivale a "
              f"{taxa_equivalente_tributada(args.taxa_isenta, args.dias):.2f} tributado")
    elif args.cmd == "aportes":
        ls = simular_aportes(args.inicial, args.mensal, args.taxa_aa / 100, args.meses, args.inflacao / 100)
        f = ls[-1]
        print(f"Após {args.meses} meses: saldo {_fmt(f['saldo'])}, investido {_fmt(f['investido'])}, "
              f"juros {_fmt(f['juros_acumulados'])}, em valores de hoje {_fmt(f['saldo_real'])}")
    elif args.cmd == "rv":
        import json
        print(json.dumps(apurar_renda_variavel(ler_csv(args.arquivo)), indent=2, ensure_ascii=False))
    elif args.cmd == "agenda":
        import json
        print(json.dumps(agenda_pagamentos(ler_csv(args.arquivo)), indent=2, ensure_ascii=False, default=str))


if __name__ == "__main__":
    main()
