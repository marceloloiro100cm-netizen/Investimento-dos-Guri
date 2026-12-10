"""Data e hora de Brasília. O Cloud Run roda em UTC: entre 21h e meia-noite o "hoje" do servidor
já seria amanhã, e a DARF que vence no dia sumiria do painel. Todo "hoje" da API passa por aqui."""
from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

FUSO = ZoneInfo("America/Sao_Paulo")


def agora() -> datetime:
    return datetime.now(FUSO)


def hoje(momento: datetime | None = None) -> date:
    """Data em Brasília; `momento` (com fuso) serve aos testes."""
    return (momento or agora()).astimezone(FUSO).date()
