"""Contrato comum dos motores de extração."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol

from pydantic import BaseModel

from ..custos import Uso


class ErroExtracao(Exception):
    """O motor não conseguiu produzir um documento válido."""


@dataclass
class RespostaMotor:
    documento: BaseModel
    usos: list[Uso] = field(default_factory=list)


class Motor(Protocol):
    nome: str

    def extrair(self, paginas: list[str], tipo: str, feedback: str | None = None) -> RespostaMotor:
        """Extrai o documento. `feedback` descreve falhas da tentativa anterior."""
        ...
