"""CLI: extrai um PDF e imprime o JSON com evidências, verificações e custo.

extrator caminho/arquivo.pdf --motor claude --modelo claude-opus-5-5
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .motores import ErroExtracao, criar_motor
from .pipeline import extrair_pdf


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="extrator", description=__doc__)
    p.add_argument("pdf", type=Path)
    p.add_argument("--motor", default="claude", choices=["claude", "regex"])
    p.add_argument("--modelo", help="ID do modelo Claude (padrão: claude-opus-5-5)")
    p.add_argument("--esforco", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    p.add_argument("--tipo", choices=["extrato_bancario", "irpf"], help="Padrão: detecção automática")
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # console do Windows

    opcoes = {}
    if a.motor == "claude":
        opcoes["esforco"] = a.esforco
        if a.modelo:
            opcoes["modelo"] = a.modelo

    try:
        r = extrair_pdf(a.pdf, criar_motor(a.motor, **opcoes), tipo=a.tipo)
    except (ErroExtracao, ValueError) as e:
        print(f"erro: {e}", file=sys.stderr)
        return 2

    saida = {
        "documento": r.documento.model_dump(),
        "verificacao": {
            "aprovado": r.aprovado,
            "grounding": {"taxa": r.grounding.taxa, "falhas": r.grounding.falhas},
            "consistencia": [c.__dict__ for c in r.checagens],
        },
        "operacao": {
            "tentativas": r.tentativas,
            "latencia_s": round(r.latencia_s, 3),
            "custo_brl": round(r.custo_brl(), 6),
            "modelos": sorted({u.modelo for u in r.usos}),
        },
    }
    print(json.dumps(saida, ensure_ascii=False, indent=2))
    return 0 if r.aprovado else 1


if __name__ == "__main__":
    sys.exit(main())
