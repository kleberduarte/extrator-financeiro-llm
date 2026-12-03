"""Custo por documento em R$ — tratado como restrição de design, não como detalhe.

Preços em USD por milhão de tokens (API Anthropic, tabela de 2026-11). Confira os
valores vigentes em https://claude.com/pricing antes de usar em produção.
A cotação USD→BRL vem da variável de ambiente USD_BRL (padrão abaixo é só uma
referência de configuração, não uma cotação real).
"""

from __future__ import annotations

import os
from dataclasses import dataclass

PRECOS_USD_POR_MTOK: dict[str, tuple[float, float]] = {
    # modelo: (entrada, saída)
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}

COTACAO_PADRAO_USD_BRL = 5.40


def cotacao_usd_brl() -> float:
    return float(os.environ.get("USD_BRL", COTACAO_PADRAO_USD_BRL))


@dataclass
class Uso:
    modelo: str
    tokens_entrada: int
    tokens_saida: int

    def custo_usd(self) -> float:
        if self.modelo not in PRECOS_USD_POR_MTOK:
            raise KeyError(f"Sem preço cadastrado para o modelo '{self.modelo}'")
        entrada, saida = PRECOS_USD_POR_MTOK[self.modelo]
        return (self.tokens_entrada * entrada + self.tokens_saida * saida) / 1_000_000

    def custo_brl(self, cotacao: float | None = None) -> float:
        return self.custo_usd() * (cotacao if cotacao is not None else cotacao_usd_brl())


def custo_total_brl(usos: list[Uso], cotacao: float | None = None) -> float:
    return sum(u.custo_brl(cotacao) for u in usos)
