"""Cotações da B3 pela brapi.dev, para o valor de mercado da renda variável (item 2.4 do plano V2).

- O token vem do Secret Manager (variável GURI_BRAPI_TOKEN) e vai só no cabeçalho Authorization.
- Cada cotação fica guardada por 20 minutos; o plano gratuito tem cota mensal e atraso de cotação.
- Pede de 10 em 10; se o plano recusar o lote, pede um ativo por vez.
- Qualquer falha (rede, limite, resposta estranha) só deixa o ativo "sem cotação": nunca vira zero.
"""
from __future__ import annotations

import json
import logging
import math
import re
import threading
import time
import urllib.error
import urllib.request

log = logging.getLogger("guri.cotacoes")

URL = "https://brapi.dev/api/quote/"
TICKER = re.compile(r"^[A-Z0-9]{4,12}$")
VALIDADE_S = 20 * 60
LOTE = 10
TIMEOUT_S = 8
MAX_RESPOSTA = 1024 * 1024


class FonteBrapi:
    nome = "brapi.dev (cotação com atraso)"

    def __init__(self, token: str, abrir=urllib.request.urlopen, relogio=time.time):
        self._token, self._abrir, self._relogio = token, abrir, relogio
        self._cache: dict[str, tuple[float, dict | None]] = {}
        self._trava = threading.Lock()

    def buscar(self, tickers) -> dict[str, dict]:
        """{ticker: {"preco", "quando"}} só dos ativos com cotação válida."""
        pedidos = sorted({t for t in tickers if isinstance(t, str) and TICKER.match(t)})
        agora = self._relogio()
        with self._trava:
            faltam = [t for t in pedidos if t not in self._cache or agora - self._cache[t][0] > VALIDADE_S]
        novos: dict[str, dict | None] = {t: None for t in faltam}  # sem resposta também fica guardado
        for i in range(0, len(faltam), LOTE):
            novos.update(self._lote(faltam[i:i + LOTE]))
        with self._trava:
            for t, cot in novos.items():
                self._cache[t] = (agora, cot)
            return {t: self._cache[t][1] for t in pedidos if self._cache.get(t, (0, None))[1]}

    def _lote(self, lote: list[str]) -> dict[str, dict]:
        try:
            return self._pedir(lote)
        except _LoteRecusado:
            out: dict[str, dict] = {}
            for t in lote:
                try:
                    out.update(self._pedir([t]))
                except _LoteRecusado:
                    pass
            return out

    def _pedir(self, lote: list[str]) -> dict[str, dict]:
        req = urllib.request.Request(URL + ",".join(lote), headers={"Authorization": f"Bearer {self._token}",
                                                                    "Accept": "application/json"})
        try:
            with self._abrir(req, timeout=TIMEOUT_S) as r:
                dados = json.loads(r.read(MAX_RESPOSTA))
        except urllib.error.HTTPError as e:
            codigo = _codigo_erro(e)
            if codigo == "QUOTES_PER_REQUEST_EXCEEDED" and len(lote) > 1:
                raise _LoteRecusado from e
            log.warning("brapi respondeu %s (%s) para %d ativo(s)", e.code, codigo or "-", len(lote))
            return {}
        except (OSError, ValueError) as e:  # rede, timeout, JSON inválido
            log.warning("brapi indisponível: %s", type(e).__name__)
            return {}
        out = {}
        for item in (dados.get("results") or []) if isinstance(dados, dict) else []:
            t, preco = item.get("symbol"), item.get("regularMarketPrice")
            if t in lote and isinstance(preco, (int, float)) and not isinstance(preco, bool) \
                    and math.isfinite(preco) and 0 < preco < 1e7:
                out[t] = {"preco": float(preco), "quando": str(item.get("regularMarketTime") or "")[:40]}
        return out


class _LoteRecusado(Exception):
    pass


def _codigo_erro(e: urllib.error.HTTPError) -> str:
    try:
        return str(json.loads(e.read(65536)).get("code") or "")
    except (OSError, ValueError, AttributeError):
        return ""
