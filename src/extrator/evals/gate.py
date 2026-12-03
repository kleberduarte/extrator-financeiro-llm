"""Gate de release: bloqueia o deploy se a qualidade cair de forma estatisticamente
significativa em relação à baseline — ou se violar limites absolutos de qualidade e custo.

Método (por métrica crítica):
1. Média por caso em cada execução (as repetições absorvem a variância do LLM).
2. Diferença pareada candidato − baseline, caso a caso.
3. Bootstrap pareado (semente fixa) → intervalo de confiança de 95% da diferença média.
4. Regressão = limite SUPERIOR do IC abaixo de −tolerância: com 95% de confiança, a
   versão nova é pior. Ruído não bloqueia; queda real bloqueia.

Uso:
    python -m extrator.evals.gate --baseline evals/baselines/regex.json \
        --candidato evals/resultados/regex.json --config evals/gate.toml
"""

from __future__ import annotations

import argparse
import json
import os
import random
import statistics
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path

CONFIG_PADRAO = {
    "metricas_criticas": ["acuracia_campos", "f1_transacoes", "grounding", "consistencia"],
    "tolerancia": 0.0,
    "confianca": 0.95,
    "reamostragens": 10_000,
    "minimos": {},
    "aumento_max_custo_pct": None,
}


@dataclass
class Veredito:
    metrica: str
    baseline: float
    candidato: float
    ic_inferior: float
    ic_superior: float
    regressao: bool
    motivo: str = ""


def _medias_por_caso(resultado: dict, metrica: str) -> dict[str, float]:
    return {
        caso: statistics.fmean(r["metricas"][metrica] for r in dados["rodadas"])
        for caso, dados in resultado["casos"].items()
    }


def ic_bootstrap(
    diferencas: list[float], confianca: float, reamostragens: int, semente: int = 42
) -> tuple[float, float]:
    """IC por bootstrap percentil da média das diferenças pareadas."""
    if len(set(diferencas)) <= 1:
        d = diferencas[0] if diferencas else 0.0
        return d, d
    rng = random.Random(semente)
    n = len(diferencas)
    medias = sorted(sum(rng.choice(diferencas) for _ in range(n)) / n for _ in range(reamostragens))
    alfa = (1 - confianca) / 2
    return medias[int(alfa * reamostragens)], medias[int((1 - alfa) * reamostragens) - 1]


def avaliar(baseline: dict, candidato: dict, config: dict) -> tuple[list[Veredito], list[str]]:
    cfg = {**CONFIG_PADRAO, **config}
    vereditos, erros = [], []

    faltando = set(baseline["casos"]) - set(candidato["casos"])
    if faltando:
        erros.append(f"casos da baseline ausentes no candidato: {sorted(faltando)}")

    for metrica in cfg["metricas_criticas"]:
        b = _medias_por_caso(baseline, metrica)
        c = _medias_por_caso(candidato, metrica)
        comuns = sorted(set(b) & set(c))
        if not comuns:
            erros.append(f"{metrica}: nenhum caso em comum")
            continue
        diffs = [c[k] - b[k] for k in comuns]
        inf, sup = ic_bootstrap(diffs, cfg["confianca"], cfg["reamostragens"])
        media_b = statistics.fmean(b[k] for k in comuns)
        media_c = statistics.fmean(c[k] for k in comuns)
        regressao = sup < -cfg["tolerancia"]
        motivo = "queda significativa" if regressao else ""
        minimo = cfg["minimos"].get(metrica)
        if minimo is not None and media_c < minimo:
            regressao, motivo = True, f"abaixo do mínimo absoluto {minimo:.3f}"
        vereditos.append(Veredito(metrica, media_b, media_c, inf, sup, regressao, motivo))

    limite = cfg["aumento_max_custo_pct"]
    if limite is not None:
        cb = baseline["agregado"]["custo_brl_medio_por_documento"]
        cc = candidato["agregado"]["custo_brl_medio_por_documento"]
        if cb > 0 and (cc - cb) / cb * 100 > limite:
            erros.append(
                f"custo por documento subiu {((cc - cb) / cb * 100):.1f}% "
                f"(R$ {cb:.4f} → R$ {cc:.4f}); limite {limite}%"
            )
    return vereditos, erros


def relatorio_markdown(vereditos: list[Veredito], erros: list[str], aprovado: bool) -> str:
    linhas = [
        f"## Gate de avaliação: {'✅ APROVADO' if aprovado else '❌ BLOQUEADO'}",
        "",
        "| Métrica | Baseline | Candidato | IC 95% da diferença | Status |",
        "|---|---|---|---|---|",
    ]
    for v in vereditos:
        status = f"❌ {v.motivo}" if v.regressao else "✅"
        linhas.append(
            f"| {v.metrica} | {v.baseline:.3f} | {v.candidato:.3f} | "
            f"[{v.ic_inferior:+.3f}, {v.ic_superior:+.3f}] | {status} |"
        )
    linhas += [f"- ❌ {e}" for e in erros]
    return "\n".join(linhas)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Gate estatístico de release.")
    p.add_argument("--baseline", type=Path, required=True)
    p.add_argument("--candidato", type=Path, required=True)
    p.add_argument("--config", type=Path)
    a = p.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8")  # console do Windows

    config = tomllib.loads(a.config.read_text(encoding="utf-8")) if a.config else {}
    baseline = json.loads(a.baseline.read_text(encoding="utf-8"))
    candidato = json.loads(a.candidato.read_text(encoding="utf-8"))

    vereditos, erros = avaliar(baseline, candidato, config)
    aprovado = not erros and not any(v.regressao for v in vereditos)
    md = relatorio_markdown(vereditos, erros, aprovado)
    print(md)
    if resumo := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(resumo, "a", encoding="utf-8") as f:
            f.write(md + "\n")
    return 0 if aprovado else 1


if __name__ == "__main__":
    sys.exit(main())
