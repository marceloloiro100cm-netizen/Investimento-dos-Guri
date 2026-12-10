"""Limite de requisições por chave (usuário ou IP), janela deslizante simples em memória.

O Cloud Run roda com poucas instâncias (máximo 2), então o limite efetivo fica no
máximo o dobro do configurado; para um app de família, é suficiente.
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict, deque


class LimiteExcedido(Exception):
    pass


class Limitador:
    def __init__(self, por_minuto: int, max_chaves: int = 10_000):
        self.por_minuto = por_minuto
        self._hist: OrderedDict[str, deque] = OrderedDict()  # da chave menos recente para a mais recente
        self._trava = threading.Lock()
        self._max = max_chaves

    def _abrir_espaco(self, t: float) -> None:
        """Proteção de memória contra enxurrada de chaves (muitos IPs). Primeiro some quem já está
        fora da janela de 60 s; se ainda faltar espaço, sai a chave usada há mais tempo. Nunca zera
        todas de uma vez: isso daria balde novo para quem está no limite agora."""
        for chave in [k for k, f in self._hist.items() if not f or t - f[-1] > 60]:
            del self._hist[chave]
        while len(self._hist) >= self._max:
            self._hist.popitem(last=False)

    def consumir(self, chave: str, custo: int = 1, agora: float | None = None) -> None:
        t = agora if agora is not None else time.monotonic()
        with self._trava:
            fila = self._hist.get(chave)
            if fila is None:
                if len(self._hist) >= self._max:
                    self._abrir_espaco(t)
                fila = self._hist[chave] = deque()
            else:
                self._hist.move_to_end(chave)
            while fila and t - fila[0] > 60:
                fila.popleft()
            if len(fila) + custo > self.por_minuto:
                raise LimiteExcedido("muitas requisições; aguarde um minuto")
            for _ in range(custo):
                fila.append(t)
