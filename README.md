# extrator-financeiro-llm

Extração **estruturada e rastreável** de documentos financeiros brasileiros (extratos
bancários e declarações de IRPF) com LLM, com **evals estatísticos** e um **gate de
release no CI** que bloqueia o deploy quando a qualidade cai — sem inspeção manual.

```
PDF ─► texto por página ─► LLM (saída tipada + evidência) ─► verificação determinística ─► JSON auditável
                                     ▲                          │ grounding + consistência
                                     └──── nova tentativa ◄─────┘ com o erro como feedback
```

## O problema

Em documento financeiro, um número errado com cara de certo é pior que um erro explícito.
Por isso o projeto não confia no modelo como fonte da verdade:

| Pergunta | Como o projeto responde |
|---|---|
| A saída tem o formato certo? | Saída estruturada validada por schema Pydantic (`messages.parse`) |
| De onde veio cada valor? | Todo campo traz `evidencia.pagina` + `evidencia.trecho` literal |
| O valor está mesmo no PDF? | **Grounding** determinístico: confere página, trecho e valor dentro do trecho |
| Os números fazem sentido juntos? | **Consistência contábil**: saldo inicial + transações = saldo final; retido − devido = saldo do IRPF |
| A versão nova piorou? | **Gate estatístico** no CI: bootstrap pareado contra a baseline |
| Quanto custa? | Custo em **R$ por documento** medido em cada execução e limitado no gate |

## Formato da saída

Cada campo vem com a página e o trecho literal de onde saiu (exemplo ilustrativo):

```json
"saldo_final": {
  "valor": -1834.27,
  "evidencia": { "pagina": 2, "trecho": "Saldo final: R$ 1.834,27 D" }
}
```

O CLI devolve também `verificacao` (taxa de grounding, falhas, checagens contábeis) e
`operacao` (tentativas, latência, custo em R$, modelo que respondeu).

## Arquitetura

| Módulo | Responsabilidade |
|---|---|
| `schemas.py` | Modelos tipados; todo campo carrega `Evidencia` |
| `pdf.py` | Texto página a página (pypdf) e utilitários pt-BR (`1.234,56`) |
| `motores/claude.py` | Motor LLM: Anthropic SDK, saída estruturada, recusa/truncamento tratados, fallback do servidor |
| `motores/regex.py` | Baseline determinístico (só conhece o layout A): custo zero, roda no CI sem chave |
| `grounding.py` | Verificação de rastreabilidade de cada campo |
| `consistencia.py` | Regras de negócio independentes do modelo |
| `pipeline.py` | Orquestra extração → verificação → nova tentativa com feedback |
| `custos.py` | Tokens → USD → R$ por documento |
| `evals/` | Pontuação contra gabarito, execução do dataset e gate estatístico |
| `sinteticos.py` | Gerador do dataset sintético reproduzível |

### Guardrails do motor LLM

- O documento entra delimitado (`<documento>` / `<pagina numero="N">`) e o prompt declara
  que o conteúdo é **dado, não instrução** — mitigação de prompt injection vinda do PDF.
- `stop_reason` é checado antes de ler a saída (`refusal`, `max_tokens`).
- Fallback do lado do servidor para recusas (`fallbacks="default"`); o custo usa o modelo
  que de fato respondeu (`response.model`).
- Se o grounding ou a consistência falham, o pipeline reenvia o histórico **sem edição** e
  adiciona as falhas como feedback; o custo de todas as tentativas é contabilizado.

## Avaliação

### Dataset

14 documentos **sintéticos** (nenhum dado real; nomes e CPFs fictícios, semente fixa) em
`evals/dataset/`, cada um com o gabarito `.esperado.json` gerado dos mesmos dados — nunca
da saída de um extrator. Dois layouts por tipo:

- **Layout A**: formato "bem comportado" (o baseline regex conhece).
- **Layout B**: colunas de débito/crédito que se perdem na extração de texto, datas sem ano,
  rótulos diferentes. Mede generalização.

Extratos com muitas transações ocupam várias páginas, para exercitar a citação de página.

### Métricas por caso (0 a 1)

`acuracia_campos` · `f1_transacoes` (multiconjunto de data+valor) · `grounding` ·
`consistencia` · `exato` — além de custo por documento e latência p50/p95.

### Gate estatístico

Um LLM não é determinístico, então cada caso roda N vezes e a qualidade vira uma
distribuição. Para cada métrica crítica:

1. média por caso em cada execução;
2. diferença pareada **candidato − baseline**, caso a caso;
3. **bootstrap pareado** (10.000 reamostragens, semente fixa) → IC 95% da diferença média;
4. **bloqueia** se o limite superior do IC ficar abaixo de zero (queda significativa),
   se a média ficar abaixo de um piso absoluto, ou se o custo por documento subir além do
   limite configurado.

Ruído não bloqueia; queda real bloqueia. O teste
`test_gate_bloqueia_regressao_introduzida_no_motor` injeta um bug (perder transações das
páginas 2+) e confirma que o gate pega a regressão em `f1_transacoes` e `consistencia`.

### Resultados atuais

| Motor | acurácia campos | F1 transações | grounding | consistência | custo/doc |
|---|---|---|---|---|---|
| regex (baseline) | 0,643 | 0,643 | 0,643 | 0,643 | R$ 0 |
| Claude | _a medir_ | _a medir_ | _a medir_ | _a medir_ | _a medir_ |

O baseline acerta 100% do layout A e falha em todo o layout B, como esperado. A linha do
Claude é preenchida ao rodar o eval com uma chave de API (abaixo) — os números não são
estimados.

## Como usar

Requer [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run pytest                      # testes (não precisam de chave de API)

# Extrair um PDF
export ANTHROPIC_API_KEY=...       # ou `ant auth login`
uv run extrator evals/dataset/extrato_b_01.pdf
uv run extrator evals/dataset/irpf_a_01.pdf --motor regex

# Rodar o eval e o gate
uv run python -m extrator.evals.executar --motor claude --repeticoes 3 --saida evals/resultados/claude.json
uv run python -m extrator.evals.gate --baseline evals/baselines/claude.json \
    --candidato evals/resultados/claude.json --config evals/gate-llm.toml

# Regerar o dataset sintético
uv run python -m extrator.sinteticos evals/dataset
```

### Criando a baseline do Claude

```bash
uv run python -m extrator.evals.executar --motor claude --repeticoes 3 --saida evals/baselines/claude.json
```

Revise os resultados, faça commit do arquivo e configure o secret `ANTHROPIC_API_KEY` no
GitHub. A partir daí, o job `gate-llm` roda sob demanda (`workflow_dispatch`) ou em PRs com o
label `eval-llm` — ele custa dinheiro, então não roda em todo push.

### Comparando modelos (custo × qualidade)

```bash
uv run python -m extrator.evals.executar --motor claude --modelo claude-haiku-5-5 --saida evals/resultados/haiku.json
uv run python -m extrator.evals.gate --baseline evals/baselines/claude.json --candidato evals/resultados/haiku.json --config evals/gate-llm.toml
```

O mesmo gate responde se um modelo mais barato mantém a qualidade: se passar, a troca é
segura; se não, o relatório mostra em qual métrica e por quanto.

## CI

| Job | Quando | O que faz |
|---|---|---|
| `testes` | todo push/PR | ruff + pytest |
| `gate-baseline` | todo push/PR | eval com o motor regex + gate (sem custo) |
| `gate-llm` | manual ou label `eval-llm` | eval com Claude (3 repetições) + gate com pisos absolutos |

O relatório do gate vai para o resumo do job no GitHub Actions.

## Próximos passos

- Matrículas de imóvel e PDFs escaneados (OCR / entrada do PDF direto como documento).
- Roteamento por complexidade: modelo menor no layout conhecido, maior no desconhecido,
  decidido pelo próprio gate.
- Observabilidade: traces por documento (OpenTelemetry) com tokens, latência e falhas de grounding.

## Licença

MIT
