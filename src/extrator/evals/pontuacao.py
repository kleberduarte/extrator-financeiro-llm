"""Métricas objetivas por documento, comparando a extração com o gabarito."""

from __future__ import annotations

from collections import Counter

from pydantic import BaseModel

from ..pdf import normalizar
from ..schemas import CampoMonetario, CampoTexto

TOLERANCIA = 0.005

# Métricas por caso (todas em [0, 1], maior é melhor).
METRICAS = ("acuracia_campos", "f1_transacoes", "grounding", "consistencia", "exato")


def _igual(extraido, esperado) -> bool:
    if isinstance(esperado, float | int) and not isinstance(esperado, bool):
        return isinstance(extraido, float | int) and abs(extraido - esperado) <= TOLERANCIA
    return normalizar(str(extraido)) == normalizar(str(esperado))


def _valor(campo):
    return campo.valor if isinstance(campo, CampoTexto | CampoMonetario) else campo


def f1_transacoes(extraidas: list[dict], esperadas: list[dict]) -> float:
    """F1 sobre o multiconjunto de (data, valor) — robusto a ordem e a descrição."""
    chave = lambda t: (t["data"], round(t["valor"], 2))  # noqa: E731
    a, b = Counter(map(chave, extraidas)), Counter(map(chave, esperadas))
    acertos = sum((a & b).values())
    if not a and not b:
        return 1.0
    if not acertos:
        return 0.0
    precisao, revocacao = acertos / sum(a.values()), acertos / sum(b.values())
    return 2 * precisao * revocacao / (precisao + revocacao)


def pontuar(
    documento: BaseModel | None, esperado: dict, grounding: float = 0.0, consistencia: float = 0.0
) -> dict[str, float]:
    """Pontua um caso. `documento=None` significa falha de extração: tudo zero."""
    if documento is None:
        return dict.fromkeys(METRICAS, 0.0)

    campos = {k: v for k, v in esperado.items() if k != "transacoes"}
    acertos = sum(_igual(_valor(getattr(documento, k)), v) for k, v in campos.items())
    acuracia = acertos / len(campos)

    if "transacoes" in esperado:
        extraidas = [{"data": t.data, "valor": t.valor} for t in documento.transacoes]
        f1 = f1_transacoes(extraidas, esperado["transacoes"])
    else:
        f1 = 1.0

    return {
        "acuracia_campos": acuracia,
        "f1_transacoes": f1,
        "grounding": grounding,
        "consistencia": consistencia,
        "exato": float(acuracia == 1.0 and f1 == 1.0),
    }
