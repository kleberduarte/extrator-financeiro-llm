"""Checagens de consistência contábil — regras de negócio independentes do modelo.

Um extrato em que saldo_inicial + transações != saldo_final tem, com certeza,
algum valor extraído errado (ou uma transação faltando), mesmo que cada campo
isolado pareça plausível.
"""

from __future__ import annotations

from dataclasses import dataclass

from pydantic import BaseModel

from .schemas import DeclaracaoIRPF, ExtratoBancario

TOLERANCIA = 0.005


@dataclass
class Checagem:
    nome: str
    ok: bool
    detalhe: str = ""


def checar(documento: BaseModel) -> list[Checagem]:
    if isinstance(documento, ExtratoBancario):
        return _checar_extrato(documento)
    if isinstance(documento, DeclaracaoIRPF):
        return _checar_irpf(documento)
    return []


def _checar_extrato(doc: ExtratoBancario) -> list[Checagem]:
    soma = round(sum(t.valor for t in doc.transacoes), 2)
    esperado = round(doc.saldo_inicial.valor + soma, 2)
    fecha = abs(esperado - doc.saldo_final.valor) <= TOLERANCIA
    inicio, fim = doc.periodo_inicio.valor, doc.periodo_fim.valor
    fora = [t.data for t in doc.transacoes if not inicio <= t.data <= fim]
    return [
        Checagem(
            "saldo_fecha",
            fecha,
            "" if fecha else f"inicial+transações={esperado:.2f} ≠ final={doc.saldo_final.valor:.2f}",
        ),
        Checagem(
            "datas_no_periodo",
            not fora,
            "" if not fora else f"{len(fora)} transação(ões) fora do período: {fora[:3]}",
        ),
    ]


def _checar_irpf(doc: DeclaracaoIRPF) -> list[Checagem]:
    diferenca = round(doc.imposto_retido.valor - doc.imposto_devido.valor, 2)
    resultado_esperado = "restituir" if diferenca > 0 else "pagar"
    saldo_ok = abs(abs(diferenca) - doc.saldo_imposto.valor) <= TOLERANCIA
    return [
        Checagem(
            "saldo_imposto_fecha",
            saldo_ok,
            "" if saldo_ok else f"|retido-devido|={abs(diferenca):.2f} ≠ saldo={doc.saldo_imposto.valor:.2f}",
        ),
        Checagem(
            "resultado_coerente",
            doc.resultado == resultado_esperado,
            "" if doc.resultado == resultado_esperado else f"esperado '{resultado_esperado}'",
        ),
    ]
