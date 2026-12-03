"""Roda o dataset de avaliação e grava os resultados em JSON.

Uso:
    python -m extrator.evals.executar --motor regex --saida evals/resultados/regex.json
    python -m extrator.evals.executar --motor claude --modelo claude-opus-5-5 --repeticoes 3 \
        --saida evals/resultados/claude.json

Cada caso roda N vezes: um LLM não é determinístico, então a qualidade é uma
distribuição, não um número. O gate compara essas distribuições.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
from datetime import UTC, datetime
from pathlib import Path

from ..motores import ErroExtracao, criar_motor
from ..pdf import ler_paginas
from ..pipeline import extrair_paginas
from .pontuacao import METRICAS, pontuar

DATASET_PADRAO = Path("evals/dataset")


def _percentil(valores: list[float], p: float) -> float:
    if not valores:
        return 0.0
    ordenados = sorted(valores)
    k = (len(ordenados) - 1) * p
    i, frac = int(k), k - int(k)
    proximo = ordenados[min(i + 1, len(ordenados) - 1)]
    return ordenados[i] + (proximo - ordenados[i]) * frac


def executar(
    motor_nome: str,
    dataset: Path = DATASET_PADRAO,
    repeticoes: int = 1,
    filtro: str | None = None,
    **opcoes_motor,
) -> dict:
    manifesto = json.loads((dataset / "manifesto.json").read_text(encoding="utf-8"))
    casos = {}
    custos, latencias = [], []

    for item in manifesto:
        if filtro and filtro not in item["id"]:
            continue
        paginas = ler_paginas(dataset / item["pdf"])
        esperado = json.loads((dataset / item["esperado"]).read_text(encoding="utf-8"))
        rodadas = []
        for _ in range(repeticoes):
            motor = criar_motor(motor_nome, **opcoes_motor)
            try:
                r = extrair_paginas(paginas, motor, tipo=item["tipo"])
                consist = sum(c.ok for c in r.checagens) / len(r.checagens) if r.checagens else 1
                metricas = pontuar(r.documento, esperado, r.grounding.taxa, consist)
                custo = r.custo_brl()
                rodadas.append(
                    {
                        "metricas": metricas,
                        "custo_brl": custo,
                        "latencia_s": r.latencia_s,
                        "tentativas": r.tentativas,
                        "falhas_grounding": r.grounding.falhas[:5],
                        "erro": None,
                    }
                )
                custos.append(custo)
                latencias.append(r.latencia_s)
            except (ErroExtracao, ValueError) as e:
                rodadas.append(
                    {
                        "metricas": pontuar(None, esperado),
                        "custo_brl": 0.0,
                        "latencia_s": 0.0,
                        "tentativas": 0,
                        "falhas_grounding": [],
                        "erro": f"{type(e).__name__}: {e}",
                    }
                )
        casos[item["id"]] = {"tipo": item["tipo"], "layout": item["layout"], "rodadas": rodadas}

    medias = (
        {
            m: statistics.fmean(r["metricas"][m] for c in casos.values() for r in c["rodadas"])
            for m in METRICAS
        }
        if casos
        else {}
    )

    return {
        "motor": motor_nome,
        "modelo": opcoes_motor.get("modelo"),
        "repeticoes": repeticoes,
        "gerado_em": datetime.now(UTC).isoformat(timespec="seconds"),
        "agregado": {
            **medias,
            "custo_brl_medio_por_documento": statistics.fmean(custos) if custos else 0.0,
            "latencia_p50_s": _percentil(latencias, 0.5),
            "latencia_p95_s": _percentil(latencias, 0.95),
            "erros": sum(r["erro"] is not None for c in casos.values() for r in c["rodadas"]),
        },
        "casos": casos,
    }


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Executa o dataset de avaliação.")
    p.add_argument("--motor", default="regex", choices=["regex", "claude"])
    p.add_argument("--modelo", help="ID do modelo (motor claude)")
    p.add_argument("--esforco", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    p.add_argument("--repeticoes", type=int, default=1)
    p.add_argument("--dataset", type=Path, default=DATASET_PADRAO)
    p.add_argument("--filtro", help="Roda só os casos cujo id contém este texto")
    p.add_argument("--saida", type=Path, required=True)
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # console do Windows

    opcoes = {}
    if a.motor == "claude":
        opcoes = {"esforco": a.esforco}
        if a.modelo:
            opcoes["modelo"] = a.modelo

    resultado = executar(a.motor, a.dataset, a.repeticoes, a.filtro, **opcoes)
    a.saida.parent.mkdir(parents=True, exist_ok=True)
    a.saida.write_text(json.dumps(resultado, ensure_ascii=False, indent=2), encoding="utf-8")

    ag = resultado["agregado"]
    print(f"motor={a.motor} casos={len(resultado['casos'])} repetições={a.repeticoes}")
    for m in METRICAS:
        print(f"  {m:<16} {ag[m]:.3f}")
    print(f"  custo/doc        R$ {ag['custo_brl_medio_por_documento']:.4f}")
    print(f"  latência p50/p95 {ag['latencia_p50_s']:.2f}s / {ag['latencia_p95_s']:.2f}s")
    print(f"  erros            {ag['erros']}")


if __name__ == "__main__":
    main()
