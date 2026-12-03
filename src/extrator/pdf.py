"""Leitura de PDF página a página e utilitários de texto/valores em pt-BR."""

from __future__ import annotations

import re
from pathlib import Path

from pypdf import PdfReader


def ler_paginas(caminho: str | Path) -> list[str]:
    """Texto de cada página do PDF (índice 0 = página 1)."""
    leitor = PdfReader(str(caminho))
    return [pagina.extract_text() or "" for pagina in leitor.pages]


def normalizar(texto: str) -> str:
    """Colapsa espaços e padroniza caracteres para comparação tolerante a layout."""
    texto = texto.replace(" ", " ").replace("–", "-").replace("—", "-")
    return re.sub(r"\s+", " ", texto).strip().casefold()


def formatar_brl(valor: float) -> str:
    """1234.5 -> '1.234,50' (sem sinal e sem 'R$')."""
    s = f"{abs(valor):,.2f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def parse_brl(texto: str) -> float:
    """'1.234,50' -> 1234.5"""
    return float(texto.strip().replace(".", "").replace(",", "."))


_DATA_ISO = re.compile(r"^(\d{4})-(\d{2})-(\d{2})$")


def iso_para_br(data: str) -> str | None:
    """'2026-03-05' -> '05/03/2026'; None se não for data ISO."""
    m = _DATA_ISO.match(data.strip())
    return f"{m.group(3)}/{m.group(2)}/{m.group(1)}" if m else None
