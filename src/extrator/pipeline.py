"""Pipeline: PDF → motor → verificação (grounding + consistência) → nova tentativa."""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel

from .consistencia import Checagem, checar
from .custos import Uso, custo_total_brl
from .grounding import RelatorioGrounding, verificar
from .motores import Motor
from .pdf import ler_paginas


@dataclass
class ResultadoExtracao:
    documento: BaseModel
    grounding: RelatorioGrounding
    checagens: list[Checagem]
    usos: list[Uso] = field(default_factory=list)
    latencia_s: float = 0.0
    tentativas: int = 1

    @property
    def aprovado(self) -> bool:
        return not self.grounding.falhas and all(c.ok for c in self.checagens)

    def custo_brl(self, cotacao: float | None = None) -> float:
        return custo_total_brl(self.usos, cotacao)


def detectar_tipo(paginas: list[str]) -> str:
    texto = " ".join(paginas[:2]).upper()
    if "IRPF" in texto or "IMPOSTO" in texto:
        return "irpf"
    if "EXTRATO" in texto or "SALDO" in texto:
        return "extrato_bancario"
    raise ValueError("tipo de documento não reconhecido")


def _feedback(grounding: RelatorioGrounding, checagens: list[Checagem]) -> str:
    linhas = [f"- rastreabilidade: {f}" for f in grounding.falhas[:20]]
    linhas += [f"- consistência ({c.nome}): {c.detalhe}" for c in checagens if not c.ok]
    return "\n".join(linhas)


def extrair_paginas(
    paginas: list[str], motor: Motor, tipo: str | None = None, max_tentativas: int = 2
) -> ResultadoExtracao:
    tipo = tipo or detectar_tipo(paginas)
    inicio = time.perf_counter()
    usos: list[Uso] = []
    feedback = None
    for tentativa in range(1, max_tentativas + 1):
        resposta = motor.extrair(paginas, tipo, feedback=feedback)
        usos.extend(resposta.usos)
        grounding = verificar(resposta.documento, paginas)
        checagens = checar(resposta.documento)
        resultado = ResultadoExtracao(
            documento=resposta.documento,
            grounding=grounding,
            checagens=checagens,
            usos=usos,
            latencia_s=time.perf_counter() - inicio,
            tentativas=tentativa,
        )
        # Motores determinísticos não melhoram com feedback: não vale repetir.
        if resultado.aprovado or not getattr(motor, "usa_feedback", True):
            return resultado
        feedback = _feedback(grounding, checagens)
    return resultado


def extrair_pdf(
    caminho: str | Path, motor: Motor, tipo: str | None = None, max_tentativas: int = 2
) -> ResultadoExtracao:
    return extrair_paginas(ler_paginas(caminho), motor, tipo, max_tentativas)
