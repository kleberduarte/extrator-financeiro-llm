"""Motor baseline determinístico, por expressões regulares.

Conhece apenas o layout A dos documentos sintéticos. Serve de linha de base
honesta (custo zero, latência ~0) para comparar com o LLM e para rodar o gate de
avaliação no CI sem chave de API. Em layouts que não conhece, falha — e o eval
registra isso.
"""

from __future__ import annotations

import re

from ..pdf import parse_brl
from ..schemas import (
    CampoMonetario,
    CampoTexto,
    DeclaracaoIRPF,
    Evidencia,
    ExtratoBancario,
    Transacao,
)
from .base import ErroExtracao, RespostaMotor

_VALOR = r"(\d{1,3}(?:\.\d{3})*,\d{2})"
_DATA = r"(\d{2})/(\d{2})/(\d{4})"


def _iso(m: re.Match, i: int = 1) -> str:
    return f"{m.group(i + 2)}-{m.group(i + 1)}-{m.group(i)}"


class MotorRegex:
    nome = "regex"
    usa_feedback = False

    def extrair(self, paginas: list[str], tipo: str, feedback: str | None = None) -> RespostaMotor:
        linhas = [
            (n, linha.strip())
            for n, texto in enumerate(paginas, start=1)
            for linha in texto.splitlines()
            if linha.strip()
        ]
        if tipo == "extrato_bancario":
            return RespostaMotor(_extrato(linhas))
        if tipo == "irpf":
            return RespostaMotor(_irpf(linhas))
        raise ErroExtracao(f"tipo desconhecido: {tipo}")


def _buscar(linhas, padrao: str) -> tuple[re.Match, int, str]:
    rx = re.compile(padrao)
    for pagina, linha in linhas:
        m = rx.search(linha)
        if m:
            return m, pagina, linha
    raise ErroExtracao(f"padrão não encontrado: {padrao}")


def _texto(linhas, padrao: str, grupo: int = 1) -> CampoTexto:
    m, pagina, linha = _buscar(linhas, padrao)
    return CampoTexto(valor=m.group(grupo).strip(), evidencia=Evidencia(pagina=pagina, trecho=linha))


def _monetario(linhas, padrao: str) -> CampoMonetario:
    m, pagina, linha = _buscar(linhas, padrao)
    valor = parse_brl(m.group(1))
    if linha.rstrip().endswith(" D"):
        valor = -valor
    return CampoMonetario(valor=valor, evidencia=Evidencia(pagina=pagina, trecho=linha))


def _extrato(linhas) -> ExtratoBancario:
    m, pag, linha = _buscar(linhas, r"^(.+?) - EXTRATO DE CONTA CORRENTE$")
    banco = CampoTexto(valor=m.group(1).title(), evidencia=Evidencia(pagina=pag, trecho=linha))
    m, pag, linha = _buscar(linhas, rf"Período: {_DATA} a {_DATA}")
    ev = Evidencia(pagina=pag, trecho=linha)

    transacoes = []
    rx = re.compile(rf"^{_DATA}\s+(.+?)\s+{_VALOR} ([CD])$")
    for pagina, linha_tx in linhas:
        t = rx.match(linha_tx)
        if t:
            valor = parse_brl(t.group(5)) * (1 if t.group(6) == "C" else -1)
            transacoes.append(
                Transacao(
                    data=_iso(t),
                    descricao=t.group(4),
                    valor=valor,
                    evidencia=Evidencia(pagina=pagina, trecho=linha_tx),
                )
            )

    return ExtratoBancario(
        banco=banco,
        titular=_texto(linhas, r"^Titular: (.+)$"),
        agencia=_texto(linhas, r"Agência: (\d+)"),
        conta=_texto(linhas, r"Conta: ([\d-]+)"),
        periodo_inicio=CampoTexto(valor=_iso(m, 1), evidencia=ev),
        periodo_fim=CampoTexto(valor=_iso(m, 4), evidencia=ev),
        saldo_inicial=_monetario(linhas, rf"^Saldo anterior: R\$ {_VALOR}"),
        saldo_final=_monetario(linhas, rf"^Saldo final: R\$ {_VALOR}"),
        transacoes=transacoes,
    )


def _irpf(linhas) -> DeclaracaoIRPF:
    m, pag, linha = _buscar(linhas, r"EXERCÍCIO (\d{4})\s+ANO-CALENDÁRIO (\d{4})")
    ev = Evidencia(pagina=pag, trecho=linha)
    try:
        saldo = _monetario(linhas, rf"^Imposto a restituir: R\$ {_VALOR}")
        resultado = "restituir"
    except ErroExtracao:
        saldo = _monetario(linhas, rf"^Saldo de imposto a pagar: R\$ {_VALOR}")
        resultado = "pagar"
    return DeclaracaoIRPF(
        titular=_texto(linhas, r"^Nome: (.+)$"),
        cpf=_texto(linhas, r"^CPF: ([\d.\-]+)$"),
        exercicio=CampoTexto(valor=m.group(1), evidencia=ev),
        ano_calendario=CampoTexto(valor=m.group(2), evidencia=ev),
        rendimentos_tributaveis=_monetario(linhas, rf"rendimentos tributáveis: R\$ {_VALOR}"),
        deducoes=_monetario(linhas, rf"Total de deduções: R\$ {_VALOR}"),
        imposto_devido=_monetario(linhas, rf"^Imposto devido: R\$ {_VALOR}"),
        imposto_retido=_monetario(linhas, rf"^Imposto retido na fonte: R\$ {_VALOR}"),
        saldo_imposto=saldo,
        resultado=resultado,
    )
