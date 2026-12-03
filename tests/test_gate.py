import copy

from extrator.custos import Uso, custo_total_brl
from extrator.evals.gate import avaliar, ic_bootstrap
from extrator.evals.pontuacao import METRICAS, f1_transacoes


def resultado(notas_por_caso: dict[str, list[float]], custo: float = 0.01) -> dict:
    """Resultado sintético: todas as métricas de um caso recebem a mesma nota por rodada."""
    return {
        "agregado": {"custo_brl_medio_por_documento": custo},
        "casos": {
            caso: {"rodadas": [{"metricas": dict.fromkeys(METRICAS, n)} for n in notas]}
            for caso, notas in notas_por_caso.items()
        },
    }


BASE = resultado({f"c{i}": [1.0, 1.0, 1.0] for i in range(20)})


def test_sem_mudanca_aprova():
    vereditos, erros = avaliar(BASE, copy.deepcopy(BASE), {})
    assert not erros
    assert not any(v.regressao for v in vereditos)


def test_queda_consistente_bloqueia():
    pior = resultado({f"c{i}": [1.0, 1.0, 1.0] if i % 3 else [0.6, 0.7, 0.6] for i in range(20)})
    vereditos, _ = avaliar(BASE, pior, {})
    assert all(v.regressao for v in vereditos)
    assert all(v.ic_superior < 0 for v in vereditos)


def test_ruido_simetrico_nao_bloqueia():
    # Metade dos casos melhora, metade piora no mesmo tanto: não há queda significativa.
    base = resultado({f"c{i}": [0.9] for i in range(20)})
    ruido = resultado({f"c{i}": [0.95 if i % 2 else 0.85] for i in range(20)})
    vereditos, _ = avaliar(base, ruido, {})
    assert not any(v.regressao for v in vereditos)


def test_minimo_absoluto_bloqueia_mesmo_sem_regressao():
    base = resultado({"c1": [0.9], "c2": [0.9]})
    vereditos, _ = avaliar(base, copy.deepcopy(base), {"minimos": {"grounding": 0.95}})
    assert {v.metrica: v.regressao for v in vereditos}["grounding"] is True


def test_caso_removido_e_erro():
    candidato = copy.deepcopy(BASE)
    del candidato["casos"]["c0"]
    _, erros = avaliar(BASE, candidato, {})
    assert any("ausentes" in e for e in erros)


def test_limite_de_custo():
    caro = resultado({f"c{i}": [1.0, 1.0, 1.0] for i in range(20)}, custo=0.02)
    _, erros = avaliar(BASE, caro, {"aumento_max_custo_pct": 20})
    assert any("custo por documento subiu 100.0%" in e for e in erros)


def test_ic_bootstrap_deterministico_e_contem_a_media():
    diffs = [0.1, -0.05, 0.02, 0.0, -0.01, 0.03]
    a = ic_bootstrap(diffs, 0.95, 2000)
    assert a == ic_bootstrap(diffs, 0.95, 2000)
    assert a[0] <= sum(diffs) / len(diffs) <= a[1]


def test_f1_transacoes():
    esperadas = [{"data": "2026-01-01", "valor": 10.0}, {"data": "2026-01-02", "valor": -5.0}]
    assert f1_transacoes(esperadas, esperadas) == 1.0
    assert f1_transacoes(esperadas[:1], esperadas) == 2 * 1 * 0.5 / 1.5
    assert f1_transacoes([], esperadas) == 0.0


def test_custo_em_reais():
    uso = Uso(modelo="claude-opus-5-5", tokens_entrada=10_000, tokens_saida=2_000)
    # 10k * $4/M + 2k * $20/M = $0.08
    assert abs(uso.custo_usd() - 0.08) < 1e-12
    assert abs(custo_total_brl([uso, uso], cotacao=5.0) - 0.8) < 1e-12
