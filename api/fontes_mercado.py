"""Adaptadores de fontes públicas de mercado (V2-17): BCB, IBGE, CVM e Tesouro Transparente.

Regras operacionais e de conformidade:
- Cada resposta carrega metadados explícitos: fonte, atribuição, aviso informativo,
  natureza ("historico_realizado"), status de licença, data de referência, instante de coleta e TTL.
- Falha de rede, HTTP, timeout ou resposta inválida nunca vira zero: o adaptador degrada com
  disponivel=False, motivo_indisponivel explícito e dados=[].
- Licença pendente ("a_confirmar" ou "nao_confirmado") impede habilitar redistribuição pública
  (falha fechada). Mesmo em fontes com licença aberta, redistribuicao_habilitada nasce False.
- Nenhuma chamada externa ocorre automaticamente na importação ou na subida da API.
"""
from __future__ import annotations

import csv
import io
import json
import logging
import math
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, replace
from datetime import UTC, date, datetime

from calculos.indicadores import (
    FONTES as FONTES_PREMISSAS,
)
from calculos.indicadores import (
    INDICADORES,
    VALIDADE_PREMISSAS_DIAS,
    premissas_desatualizadas,
)

log = logging.getLogger("guri.fontes_mercado")

AVISO_INFORMATIVO = "Informação, não recomendação."
TTL_PADRAO_S = 24 * 3600
TTL_ERRO_PADRAO_S = 5 * 60
TIMEOUT_S = 8
MAX_RESPOSTA = 2 * 1024 * 1024
MAX_JANELA_BCB_DIAS = 3650  # limite de 10 anos do BCB SGS (vigente desde 26/03/2025)
MAX_REGISTROS = 5000

STATUS_REDISTRIBUIVEL = frozenset({"permitido_com_atribuicao"})
RE_PERIODO_IBGE = re.compile(r"^(?:-\d{1,3}|\d{6}(?:-\d{6})?|\d{4}(?:-\d{4})?)$")
RE_CAMINHO_CSV = re.compile(r"^[A-Za-z0-9_./-]{1,200}\.csv$")
RE_DIGITOS = re.compile(r"\D+")
SENTINELAS_IBGE = frozenset({"", "-", "..", "...", "X", "x"})


def _iso_utc(ts: float) -> str:
    return datetime.fromtimestamp(ts, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _normalizar_cabecalho(texto: str) -> str:
    sem_acento = "".join(c for c in unicodedata.normalize("NFKD", texto or "") if not unicodedata.combining(c))
    return " ".join(sem_acento.strip().lower().split())


def _parse_data(valor: date | str | None) -> date | None:
    if isinstance(valor, date) and not isinstance(valor, datetime):
        return valor
    if not isinstance(valor, str):
        return None
    s = valor.strip()
    if not s:
        return None
    try:
        if len(s) == 10 and s[4] == "-" and s[7] == "-":
            return date.fromisoformat(s)
        if len(s) == 10 and s[2] == "/" and s[5] == "/":
            return datetime.strptime(s, "%d/%m/%Y").date()
    except ValueError:
        return None
    return None


def _parse_numero(valor) -> float | None:
    if isinstance(valor, bool) or valor is None:
        return None
    if isinstance(valor, (int, float)):
        v = float(valor)
        return v if math.isfinite(v) else None
    if not isinstance(valor, str):
        return None
    s = valor.strip()
    if not s or s in SENTINELAS_IBGE:
        return None
    if "," in s and "." in s:
        s = s.replace(".", "").replace(",", ".")
    elif "," in s:
        s = s.replace(",", ".")
    try:
        v = float(s)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def _inteiro_positivo(valor, maximo: int = 999_999) -> int | None:
    if isinstance(valor, bool):
        return None
    if isinstance(valor, int):
        return valor if 1 <= valor <= maximo else None
    if isinstance(valor, str) and valor.strip().isdigit():
        n = int(valor.strip())
        return n if 1 <= n <= maximo else None
    return None


def _validar_caminho_csv(caminho: str, prefixo: str = "") -> str | None:
    if not isinstance(caminho, str):
        return None
    limpo = caminho.strip().lstrip("/")
    if not limpo or ".." in limpo or "//" in limpo or "\\" in limpo:
        return None
    if not RE_CAMINHO_CSV.fullmatch(limpo):
        return None
    if prefixo and not limpo.startswith(prefixo):
        return None
    return limpo


def _decodificar_texto(bruto: bytes) -> str:
    try:
        return bruto.decode("utf-8-sig")
    except UnicodeDecodeError:
        return bruto.decode("latin-1")


@dataclass(frozen=True)
class RespostaFonte:
    chave: str
    fonte: str
    atribuicao: str
    aviso: str
    natureza: str
    status_licenca: str
    redistribuicao_habilitada: bool
    disponivel: bool
    motivo_indisponivel: str | None
    data_referencia: str | None
    coletado_em: str
    ttl_segundos: int
    expira_em: str
    em_cache: bool
    dados: tuple[dict, ...]

    def para_dict(self) -> dict:
        return {
            "chave": self.chave,
            "fonte": self.fonte,
            "atribuicao": self.atribuicao,
            "aviso": self.aviso,
            "natureza": self.natureza,
            "status_licenca": self.status_licenca,
            "redistribuicao_habilitada": self.redistribuicao_habilitada,
            "disponivel": self.disponivel,
            "motivo_indisponivel": self.motivo_indisponivel,
            "data_referencia": self.data_referencia,
            "coletado_em": self.coletado_em,
            "ttl_segundos": self.ttl_segundos,
            "expira_em": self.expira_em,
            "em_cache": self.em_cache,
            "dados": [dict(item) for item in self.dados],
        }


class _AdaptadorBase:
    chave: str = ""
    fonte: str = ""
    atribuicao: str = ""
    natureza: str = "historico_realizado"
    status_licenca: str = "nao_confirmado"
    hosts_permitidos: frozenset[str] = frozenset()

    def __init__(
        self,
        abrir=urllib.request.urlopen,
        relogio=time.time,
        ttl_segundos: int = TTL_PADRAO_S,
        ttl_erro_segundos: int = TTL_ERRO_PADRAO_S,
        redistribuicao_habilitada: bool = False,
    ):
        if not isinstance(ttl_segundos, int) or isinstance(ttl_segundos, bool) or ttl_segundos <= 0:
            raise ValueError("ttl_segundos deve ser inteiro positivo")
        if not isinstance(ttl_erro_segundos, int) or isinstance(ttl_erro_segundos, bool) or ttl_erro_segundos < 0:
            raise ValueError("ttl_erro_segundos deve ser inteiro não negativo")
        if redistribuicao_habilitada and self.status_licenca not in STATUS_REDISTRIBUIVEL:
            raise ValueError(
                f"licença pendente ({self.status_licenca}) impede habilitar redistribuição para {self.fonte}"
            )
        self._abrir = abrir
        self._relogio = relogio
        self.ttl_segundos = ttl_segundos
        self.ttl_erro_segundos = ttl_erro_segundos
        self.redistribuicao_habilitada = bool(redistribuicao_habilitada)
        self._cache: dict[tuple, tuple[float, int, RespostaFonte]] = {}
        self._trava = threading.Lock()

    def metadados(self) -> dict:
        return {
            "chave": self.chave,
            "fonte": self.fonte,
            "atribuicao": self.atribuicao,
            "aviso": AVISO_INFORMATIVO,
            "natureza": self.natureza,
            "status_licenca": self.status_licenca,
            "redistribuicao_habilitada": self.redistribuicao_habilitada,
            "ttl_segundos": self.ttl_segundos,
            "hosts_permitidos": sorted(self.hosts_permitidos),
        }

    def _validar_url(self, url: str) -> bool:
        p = urllib.parse.urlparse(url)
        return (
            p.scheme == "https"
            and p.hostname in self.hosts_permitidos
            and not p.username
            and not p.password
            and not p.fragment
        )

    def _baixar(self, url: str, accept: str = "application/json") -> tuple[bytes | None, str | None]:
        if not self._validar_url(url):
            return None, "url_nao_permitida"
        req = urllib.request.Request(
            url,
            headers={"Accept": accept, "User-Agent": "InvestimentoDosGuri/V2-17"},
        )
        try:
            with self._abrir(req, timeout=TIMEOUT_S) as resp:
                bruto = resp.read(MAX_RESPOSTA + 1)
        except urllib.error.HTTPError as e:
            log.warning("%s respondeu HTTP %s", self.chave, e.code)
            return None, f"http_{e.code}"
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            log.warning("%s indisponível: %s", self.chave, type(e).__name__)
            return None, "rede_indisponivel"
        if len(bruto) > MAX_RESPOSTA:
            return None, "resposta_grande_demais"
        return bruto, None

    def _montar_resposta(
        self,
        agora: float,
        disponivel: bool,
        dados: list[dict],
        data_referencia: str | None,
        motivo_indisponivel: str | None,
        em_cache: bool,
    ) -> RespostaFonte:
        ttl_efetivo = self.ttl_segundos if disponivel else self.ttl_erro_segundos
        return RespostaFonte(
            chave=self.chave,
            fonte=self.fonte,
            atribuicao=self.atribuicao,
            aviso=AVISO_INFORMATIVO,
            natureza=self.natureza,
            status_licenca=self.status_licenca,
            redistribuicao_habilitada=self.redistribuicao_habilitada,
            disponivel=disponivel,
            motivo_indisponivel=motivo_indisponivel,
            data_referencia=data_referencia,
            coletado_em=_iso_utc(agora),
            ttl_segundos=ttl_efetivo,
            expira_em=_iso_utc(agora + ttl_efetivo),
            em_cache=em_cache,
            dados=tuple(dict(item) for item in dados),
        )

    def _indisponivel_imediato(self, motivo: str) -> RespostaFonte:
        return self._montar_resposta(self._relogio(), False, [], None, motivo, em_cache=False)

    def _consultar_com_cache(self, chave_cache: tuple, buscar_fn) -> RespostaFonte:
        agora = float(self._relogio())
        with self._trava:
            entrada = self._cache.get(chave_cache)
            if entrada is not None:
                salvo_em, ttl_usado, resp = entrada
                if 0 <= agora - salvo_em < ttl_usado:
                    return replace(resp, em_cache=True)
        disponivel, dados, data_ref, motivo = buscar_fn()
        resp = self._montar_resposta(agora, disponivel, dados, data_ref, motivo, em_cache=False)
        ttl_usado = self.ttl_segundos if disponivel else self.ttl_erro_segundos
        with self._trava:
            if ttl_usado > 0:
                self._cache[chave_cache] = (agora, ttl_usado, resp)
            else:
                self._cache.pop(chave_cache, None)
        return resp


class AdaptadorBCB(_AdaptadorBase):
    """Adaptador BCB SGS com janela explícita (máximo 10 anos por consulta)."""

    chave = "bcb"
    fonte = "BCB (SGS)"
    atribuicao = "Banco Central do Brasil, SGS"
    status_licenca = "a_confirmar"
    hosts_permitidos = frozenset({"api.bcb.gov.br"})

    def buscar_serie(self, serie: int, inicio: date | str, fim: date | str) -> RespostaFonte:
        serie_id = _inteiro_positivo(serie)
        d_ini = _parse_data(inicio)
        d_fim = _parse_data(fim)
        if serie_id is None or d_ini is None or d_fim is None or d_ini > d_fim:
            return self._indisponivel_imediato("parametro_invalido")
        if (d_fim - d_ini).days > MAX_JANELA_BCB_DIAS:
            return self._indisponivel_imediato("janela_excedida")

        url = (
            f"https://api.bcb.gov.br/dados/serie/bcdata.sgs.{serie_id}/dados"
            f"?formato=json&dataInicial={d_ini:%d/%m/%Y}&dataFinal={d_fim:%d/%m/%Y}"
        )

        def _buscar():
            bruto, erro = self._baixar(url, accept="application/json")
            if erro:
                return False, [], None, erro
            try:
                payload = json.loads(bruto)
            except (ValueError, UnicodeDecodeError):
                return False, [], None, "dados_invalidos"
            if not isinstance(payload, list):
                return False, [], None, "dados_invalidos"
            if not payload:
                return False, [], None, "sem_registros"
            itens: list[dict] = []
            for linha in payload:
                if not isinstance(linha, dict):
                    continue
                dt = _parse_data(linha.get("data"))
                val = _parse_numero(linha.get("valor"))
                if dt is None or val is None:
                    continue
                itens.append({"data": dt.isoformat(), "valor": val, "serie": serie_id})
                if len(itens) >= MAX_REGISTROS:
                    break
            if not itens:
                return False, [], None, "dados_invalidos"
            itens.sort(key=lambda x: x["data"])
            return True, itens, itens[-1]["data"], None

        return self._consultar_com_cache((serie_id, d_ini.isoformat(), d_fim.isoformat()), _buscar)


class AdaptadorIBGE(_AdaptadorBase):
    """Adaptador IBGE Agregados / SIDRA (ex.: IPCA mensal)."""

    chave = "ibge"
    fonte = "IBGE (SIDRA)"
    atribuicao = "Fonte: IBGE"
    status_licenca = "nao_confirmado"
    hosts_permitidos = frozenset({"servicodados.ibge.gov.br"})

    def buscar_agregado(self, agregado: int, variavel: int, periodo: str = "-12") -> RespostaFonte:
        ag_id = _inteiro_positivo(agregado)
        var_id = _inteiro_positivo(variavel)
        per = periodo.strip() if isinstance(periodo, str) else ""
        if ag_id is None or var_id is None or not RE_PERIODO_IBGE.fullmatch(per):
            return self._indisponivel_imediato("parametro_invalido")

        url = (
            f"https://servicodados.ibge.gov.br/api/v3/agregados/{ag_id}"
            f"/periodos/{per}/variaveis/{var_id}?localidades=N1[all]"
        )

        def _buscar():
            bruto, erro = self._baixar(url, accept="application/json")
            if erro:
                return False, [], None, erro
            try:
                payload = json.loads(bruto)
            except (ValueError, UnicodeDecodeError):
                return False, [], None, "dados_invalidos"
            if not isinstance(payload, list) or not payload:
                return False, [], None, "dados_invalidos"
            itens: list[dict] = []
            for bloco in payload:
                if not isinstance(bloco, dict) or len(itens) >= MAX_REGISTROS:
                    continue
                for res in bloco.get("resultados") or []:
                    if not isinstance(res, dict) or len(itens) >= MAX_REGISTROS:
                        continue
                    for ser in res.get("series") or []:
                        mapa = ser.get("serie") if isinstance(ser, dict) else None
                        if not isinstance(mapa, dict) or len(itens) >= MAX_REGISTROS:
                            continue
                        for chave_per, val_bruto in mapa.items():
                            per_iso = _normalizar_periodo_ibge(chave_per)
                            val = _parse_numero(val_bruto)
                            if per_iso is None or val is None:
                                continue
                            itens.append({
                                "periodo": per_iso,
                                "valor": val,
                                "agregado": ag_id,
                                "variavel": var_id,
                            })
                            if len(itens) >= MAX_REGISTROS:
                                break
            if not itens:
                return False, [], None, "dados_invalidos"
            itens.sort(key=lambda x: x["periodo"])
            return True, itens, itens[-1]["periodo"], None

        return self._consultar_com_cache((ag_id, var_id, per), _buscar)


def _normalizar_periodo_ibge(codigo) -> str | None:
    if not isinstance(codigo, str):
        return None
    s = codigo.strip()
    if len(s) == 6 and s.isdigit():
        ano, mes = int(s[:4]), int(s[4:])
        if 1900 <= ano <= 2200 and 1 <= mes <= 12:
            return f"{ano:04d}-{mes:02d}"
    if len(s) == 4 and s.isdigit():
        ano = int(s)
        if 1900 <= ano <= 2200:
            return f"{ano:04d}"
    return None


class AdaptadorCVM(_AdaptadorBase):
    """Adaptador CVM Dados Abertos (Informe Diário em CSV separado por ';')."""

    chave = "cvm"
    fonte = "CVM Dados Abertos"
    atribuicao = "Portal de Dados Abertos da CVM, https://dados.cvm.gov.br/"
    status_licenca = "permitido_com_atribuicao"
    hosts_permitidos = frozenset({"dados.cvm.gov.br"})

    def buscar_informe_diario(self, caminho_csv: str, cnpj: str | None = None) -> RespostaFonte:
        caminho = _validar_caminho_csv(caminho_csv, prefixo="dados/")
        if caminho is None:
            return self._indisponivel_imediato("parametro_invalido")
        cnpj_filtro: str | None = None
        if cnpj is not None and str(cnpj).strip():
            digits = RE_DIGITOS.sub("", str(cnpj))
            if len(digits) != 14:
                return self._indisponivel_imediato("parametro_invalido")
            cnpj_filtro = digits

        url = f"https://dados.cvm.gov.br/{caminho}"

        def _buscar():
            bruto, erro = self._baixar(url, accept="text/csv,text/plain")
            if erro:
                return False, [], None, erro
            texto = _decodificar_texto(bruto)
            try:
                leitor = csv.DictReader(io.StringIO(texto), delimiter=";")
                cabecalhos = {_normalizar_cabecalho(c): c for c in (leitor.fieldnames or [])}
            except csv.Error:
                return False, [], None, "dados_invalidos"
            col_cnpj = cabecalhos.get("cnpj_fundo") or cabecalhos.get("cnpj_fundo_classe")
            col_data = cabecalhos.get("dt_comptc")
            col_cota = cabecalhos.get("vl_quota")
            col_pl = cabecalhos.get("vl_patrim_liq")
            if not (col_cnpj and col_data and col_cota):
                return False, [], None, "dados_invalidos"

            itens: list[dict] = []
            alguma_linha = False
            try:
                for linha in leitor:
                    alguma_linha = True
                    cnpj_val = RE_DIGITOS.sub("", str(linha.get(col_cnpj) or ""))
                    dt = _parse_data(linha.get(col_data))
                    cota = _parse_numero(linha.get(col_cota))
                    if len(cnpj_val) != 14 or dt is None or cota is None or cota <= 0:
                        continue
                    if cnpj_filtro and cnpj_val != cnpj_filtro:
                        continue
                    reg = {"cnpj": cnpj_val, "data": dt.isoformat(), "valor_cota": cota}
                    if col_pl:
                        pl = _parse_numero(linha.get(col_pl))
                        if pl is not None and pl >= 0:
                            reg["patrimonio_liquido"] = pl
                    itens.append(reg)
                    if len(itens) >= MAX_REGISTROS:
                        break
            except csv.Error:
                return False, [], None, "dados_invalidos"

            if not alguma_linha:
                return False, [], None, "sem_registros"
            if not itens:
                return False, [], None, "sem_registros" if cnpj_filtro else "dados_invalidos"
            itens.sort(key=lambda x: (x["data"], x["cnpj"]))
            return True, itens, itens[-1]["data"], None

        return self._consultar_com_cache((caminho, cnpj_filtro or ""), _buscar)


class AdaptadorTesouro(_AdaptadorBase):
    """Adaptador Tesouro Transparente (STN) para taxas e PUs dos títulos ofertados."""

    chave = "tesouro"
    fonte = "Tesouro Transparente (STN)"
    atribuicao = "Secretaria do Tesouro Nacional - disponível em: www.tesourotransparente.gov.br"
    status_licenca = "permitido_com_atribuicao"
    hosts_permitidos = frozenset({"www.tesourotransparente.gov.br"})

    def buscar_taxas(self, caminho_csv: str, tipo_titulo: str | None = None) -> RespostaFonte:
        caminho = _validar_caminho_csv(caminho_csv)
        if caminho is None:
            return self._indisponivel_imediato("parametro_invalido")
        filtro = ""
        if tipo_titulo is not None:
            if not isinstance(tipo_titulo, str) or len(tipo_titulo.strip()) > 80:
                return self._indisponivel_imediato("parametro_invalido")
            filtro = _normalizar_cabecalho(tipo_titulo)

        url = f"https://www.tesourotransparente.gov.br/{caminho}"

        def _buscar():
            bruto, erro = self._baixar(url, accept="text/csv,text/plain")
            if erro:
                return False, [], None, erro
            texto = _decodificar_texto(bruto)
            try:
                leitor = csv.DictReader(io.StringIO(texto), delimiter=";")
                cab = {_normalizar_cabecalho(c): c for c in (leitor.fieldnames or [])}
            except csv.Error:
                return False, [], None, "dados_invalidos"
            col_tipo = cab.get("tipo titulo")
            col_venc = cab.get("data vencimento")
            col_base = cab.get("data base")
            col_tc = cab.get("taxa compra manha")
            col_tv = cab.get("taxa venda manha")
            col_pu = cab.get("pu base manha") or cab.get("pu compra manha")
            if not (col_tipo and col_venc and col_base and (col_pu or col_tc)):
                return False, [], None, "dados_invalidos"

            itens: list[dict] = []
            alguma_linha = False
            try:
                for linha in leitor:
                    alguma_linha = True
                    tipo = str(linha.get(col_tipo) or "").strip()
                    d_venc = _parse_data(linha.get(col_venc))
                    d_base = _parse_data(linha.get(col_base))
                    tc = _parse_numero(linha.get(col_tc)) if col_tc else None
                    tv = _parse_numero(linha.get(col_tv)) if col_tv else None
                    pu = _parse_numero(linha.get(col_pu)) if col_pu else None
                    if not tipo or d_venc is None or d_base is None:
                        continue
                    if pu is not None and pu <= 0:
                        continue
                    if pu is None and tc is None:
                        continue
                    if filtro and filtro not in _normalizar_cabecalho(tipo):
                        continue
                    reg = {
                        "tipo_titulo": tipo,
                        "data_base": d_base.isoformat(),
                        "data_vencimento": d_venc.isoformat(),
                    }
                    if tc is not None:
                        reg["taxa_compra"] = tc
                    if tv is not None:
                        reg["taxa_venda"] = tv
                    if pu is not None:
                        reg["pu_base"] = pu
                    itens.append(reg)
                    if len(itens) >= MAX_REGISTROS:
                        break
            except csv.Error:
                return False, [], None, "dados_invalidos"

            if not alguma_linha:
                return False, [], None, "sem_registros"
            if not itens:
                return False, [], None, "sem_registros" if filtro else "dados_invalidos"
            itens.sort(key=lambda x: (x["data_base"], x["tipo_titulo"], x["data_vencimento"]))
            return True, itens, itens[-1]["data_base"], None

        return self._consultar_com_cache((caminho, filtro), _buscar)


class CentralFontesMercado:
    """Ponto único de acesso aos adaptadores V2-17 com política de TTL e metadados."""

    def __init__(
        self,
        abrir=urllib.request.urlopen,
        relogio=time.time,
        ttl_segundos: int = TTL_PADRAO_S,
        ttl_erro_segundos: int = TTL_ERRO_PADRAO_S,
        bcb: AdaptadorBCB | None = None,
        ibge: AdaptadorIBGE | None = None,
        cvm: AdaptadorCVM | None = None,
        tesouro: AdaptadorTesouro | None = None,
    ):
        kw = {
            "abrir": abrir,
            "relogio": relogio,
            "ttl_segundos": ttl_segundos,
            "ttl_erro_segundos": ttl_erro_segundos,
        }
        self.bcb = bcb or AdaptadorBCB(**kw)
        self.ibge = ibge or AdaptadorIBGE(**kw)
        self.cvm = cvm or AdaptadorCVM(**kw)
        self.tesouro = tesouro or AdaptadorTesouro(**kw)
        self._mapa = {
            "bcb": self.bcb,
            "ibge": self.ibge,
            "cvm": self.cvm,
            "tesouro": self.tesouro,
        }

    def catalogo(self) -> list[dict]:
        return [self._mapa[k].metadados() for k in ("bcb", "ibge", "cvm", "tesouro")]

    def consultar(self, chave: str, **params) -> RespostaFonte:
        if chave == "bcb":
            return self.bcb.buscar_serie(params.get("serie"), params.get("inicio"), params.get("fim"))
        if chave == "ibge":
            return self.ibge.buscar_agregado(
                params.get("agregado"),
                params.get("variavel"),
                params.get("periodo") or "-12",
            )
        if chave == "cvm":
            return self.cvm.buscar_informe_diario(params.get("caminho"), cnpj=params.get("cnpj"))
        if chave == "tesouro":
            return self.tesouro.buscar_taxas(params.get("caminho"), tipo_titulo=params.get("tipo"))
        raise ValueError("fonte de mercado desconhecida")


def painel_fontes_mercado(central: CentralFontesMercado | None = None, hoje: date | None = None) -> dict:
    """Resumo operacional separando fontes históricas (adaptadores) e premissas futuras."""
    base = central or CentralFontesMercado()
    return {
        "ativo": central is not None,
        "aviso": AVISO_INFORMATIVO,
        "fontes_historicas": base.catalogo(),
        "projecao_premissas": {
            "natureza": "projecao_futura",
            "data_referencia": INDICADORES["data_referencia"],
            "validade_dias": VALIDADE_PREMISSAS_DIAS,
            "desatualizadas": premissas_desatualizadas(hoje),
            "fontes": dict(FONTES_PREMISSAS),
        },
    }
