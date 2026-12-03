"""Schemas tipados da extração.

Todo campo extraído carrega uma `Evidencia`: a página de origem e o trecho literal
onde o valor aparece. Isso torna cada número auditável e permite a verificação
determinística em `grounding.py` — o modelo não é a fonte da verdade, o PDF é.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class Evidencia(BaseModel):
    pagina: int = Field(description="Número da página onde o valor aparece (1 = primeira página).")
    trecho: str = Field(
        description="Trecho copiado literalmente da página, exatamente como escrito, contendo o valor."
    )


class CampoTexto(BaseModel):
    valor: str
    evidencia: Evidencia


class CampoMonetario(BaseModel):
    valor: float = Field(
        description="Valor em reais com ponto decimal. Negativo para débito ou saldo devedor."
    )
    evidencia: Evidencia


class Transacao(BaseModel):
    data: str = Field(description="Data da transação no formato AAAA-MM-DD.")
    descricao: str
    valor: float = Field(description="Positivo para crédito, negativo para débito.")
    evidencia: Evidencia


class ExtratoBancario(BaseModel):
    banco: CampoTexto
    titular: CampoTexto
    agencia: CampoTexto
    conta: CampoTexto
    periodo_inicio: CampoTexto = Field(description="Data inicial do período, AAAA-MM-DD.")
    periodo_fim: CampoTexto = Field(description="Data final do período, AAAA-MM-DD.")
    saldo_inicial: CampoMonetario
    saldo_final: CampoMonetario
    transacoes: list[Transacao] = Field(
        description="Todas as transações de todas as páginas, na ordem do documento."
    )


class DeclaracaoIRPF(BaseModel):
    titular: CampoTexto
    cpf: CampoTexto
    exercicio: CampoTexto
    ano_calendario: CampoTexto
    rendimentos_tributaveis: CampoMonetario
    deducoes: CampoMonetario
    imposto_devido: CampoMonetario
    imposto_retido: CampoMonetario
    saldo_imposto: CampoMonetario = Field(
        description="Valor do saldo final (a restituir ou a pagar), sempre positivo."
    )
    resultado: Literal["restituir", "pagar"]


TipoDocumento = Literal["extrato_bancario", "irpf"]

SCHEMAS: dict[str, type[BaseModel]] = {
    "extrato_bancario": ExtratoBancario,
    "irpf": DeclaracaoIRPF,
}
