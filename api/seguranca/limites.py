"""V2-07: limite de requisições (local e distribuído), backpressure e teto de custo.

Camadas de contenção:
1. `Limitador`: janela deslizante rápida em memória (protege a instância e evita amplificação
   de escritas no Firestore diante de enxurrada local).
2. `LimitadorDistribuido`: combina o pré-filtro local com janela deslizante distribuída no
   repositório (`repo.consumir_janela`, coleção `limites_taxa` com TTL), garantindo teto
   consistente entre várias instâncias do Cloud Run.
3. `ControladorBackpressure`: limita requisições simultâneas totais e pesadas (`custo > 1`),
   rejeitando excesso imediatamente com HTTP 503 (`Sobrecarga`) antes de gastar CPU/KMS/banco.
"""
from __future__ import annotations

import threading
import time
from collections import OrderedDict, deque
from contextlib import contextmanager


class LimiteExcedido(Exception):
    pass


class TetoCustoExcedido(LimiteExcedido):
    """429: teto diário global de operações caras ou de cotações externas atingido."""


class Sobrecarga(Exception):
    """503: backpressure ativo (concorrência máxima atingida)."""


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

    def cabe(self, chave: str, custo: int = 1, agora: float | None = None) -> bool:
        """Verifica se há espaço na janela local sem consumir (usado como pré-filtro)."""
        t = agora if agora is not None else time.monotonic()
        with self._trava:
            fila = self._hist.get(chave)
            if fila is None:
                return custo <= self.por_minuto
            while fila and t - fila[0] > 60:
                fila.popleft()
            return len(fila) + custo <= self.por_minuto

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


class LimitadorDistribuido:
    """Rate limit em duas camadas: pré-filtro em memória + contador deslizante no repositório."""

    def __init__(self, repo, por_minuto: int, janela_s: int = 60, falha_fechada: bool = True, max_chaves: int = 10_000):
        self._repo = repo
        self.por_minuto = por_minuto
        self.janela_s = janela_s
        self.falha_fechada = falha_fechada
        self._local = Limitador(por_minuto, max_chaves=max_chaves)

    def consumir(self, chave: str, custo: int = 1, agora: float | None = None) -> None:
        # 1) Pré-filtro local em memória: barra abuso na própria instância sem gastar escrita no banco
        if not self._local.cabe(chave, custo, agora=agora):
            raise LimiteExcedido("muitas requisições; aguarde um minuto")
        # 2) Limite compartilhado entre todas as instâncias
        if self._repo is not None and hasattr(self._repo, "consumir_janela"):
            t_wall = time.time() if agora is None else float(agora)
            try:
                ok = self._repo.consumir_janela(
                    chave, custo, self.por_minuto, self.janela_s, t_wall, t_wall + 2 * self.janela_s
                )
            except Exception:
                if self.falha_fechada:
                    raise LimiteExcedido("não foi possível validar o limite agora; tente em instantes")
                ok = True
            if not ok:
                raise LimiteExcedido("muitas requisições; aguarde um minuto")
        # 3) Só registra localmente depois de aceito pela camada distribuída
        self._local.consumir(chave, custo, agora=agora)


class ControladorBackpressure:
    """Limita requisições em voo (global e pesadas) sem bloquear o event loop."""

    def __init__(self, max_em_voo: int = 20, max_pesadas: int = 4):
        if max_em_voo < 1 or max_pesadas < 1 or max_pesadas > max_em_voo:
            raise ValueError("limites de backpressure inválidos")
        self.max_em_voo = max_em_voo
        self.max_pesadas = max_pesadas
        self._em_voo = 0
        self._pesadas = 0
        self._trava = threading.Lock()

    def adquirir(self, pesada: bool = False) -> None:
        with self._trava:
            if self._em_voo >= self.max_em_voo:
                raise Sobrecarga("servidor ocupado no momento; tente de novo em alguns segundos")
            if pesada and self._pesadas >= self.max_pesadas:
                raise Sobrecarga("muitas operações pesadas ao mesmo tempo; aguarde alguns segundos")
            self._em_voo += 1
            if pesada:
                self._pesadas += 1

    def liberar(self, pesada: bool = False) -> None:
        with self._trava:
            if self._em_voo > 0:
                self._em_voo -= 1
            if pesada and self._pesadas > 0:
                self._pesadas -= 1

    @contextmanager
    def reservar(self, pesada: bool = False):
        self.adquirir(pesada=pesada)
        try:
            yield
        finally:
            self.liberar(pesada=pesada)

    def estado(self) -> dict:
        with self._trava:
            return {
                "em_voo": self._em_voo,
                "max_em_voo": self.max_em_voo,
                "pesadas_em_voo": self._pesadas,
                "max_pesadas": self.max_pesadas,
            }
