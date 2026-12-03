"""Gerador de documentos SINTÉTICOS para o dataset de avaliação.

Nenhum dado real: nomes, CPFs, bancos e valores são fictícios e gerados a partir
de uma semente fixa, então o dataset é reproduzível. Cada PDF vem com o gabarito
(`.esperado.json`) produzido a partir dos mesmos dados — o gabarito nunca vem da
saída de um extrator.

Há dois layouts por tipo de documento, de propósito: o motor baseado em regex só
conhece o layout A, e o layout B mede a capacidade de generalizar.

Requer `reportlab` (dependência de desenvolvimento).
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from .pdf import formatar_brl

NOMES = [
    "Ana Paula Ribeiro",
    "Carlos Eduardo Lima",
    "Fernanda Souza Martins",
    "João Pedro Alves",
    "Mariana Costa Nogueira",
    "Rafael Mendes Teixeira",
    "Juliana Ferreira Rocha",
    "Lucas Andrade Pires",
    "Beatriz Carvalho Dias",
    "Gustavo Henrique Moraes",
]
BANCOS = ["Banco Fictício Alfa S.A.", "Banco Exemplo Beta S.A.", "Banco Sintético Gama S.A."]
HISTORICOS_CREDITO = ["PIX RECEBIDO", "TED RECEBIDA", "SALARIO", "RESGATE CDB", "ESTORNO COMPRA"]
HISTORICOS_DEBITO = [
    "PIX ENVIADO",
    "PAGTO BOLETO",
    "COMPRA CARTAO DEBITO",
    "TARIFA PACOTE",
    "SAQUE 24H",
    "DEBITO AUTOMATICO ENERGIA",
    "APLICACAO CDB",
]
MESES_ABREV = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]

LINHAS_POR_PAGINA = 30


@dataclass
class Caso:
    id: str
    tipo: str
    layout: str
    semente: int


CASOS: list[Caso] = [
    *[Caso(f"extrato_a_{i:02d}", "extrato_bancario", "A", 100 + i) for i in range(1, 6)],
    *[Caso(f"extrato_b_{i:02d}", "extrato_bancario", "B", 200 + i) for i in range(1, 4)],
    *[Caso(f"irpf_a_{i:02d}", "irpf", "A", 300 + i) for i in range(1, 5)],
    *[Caso(f"irpf_b_{i:02d}", "irpf", "B", 400 + i) for i in range(1, 3)],
]


def _cpf_ficticio(rng: random.Random) -> str:
    base = [rng.randint(0, 9) for _ in range(9)]
    for _ in range(2):
        peso = len(base) + 1
        soma = sum(d * (peso - i) for i, d in enumerate(base))
        dv = (soma * 10) % 11
        base.append(0 if dv == 10 else dv)
    s = "".join(map(str, base))
    return f"{s[:3]}.{s[3:6]}.{s[6:9]}-{s[9:]}"


def _br(d: date) -> str:
    return d.strftime("%d/%m/%Y")


# --------------------------------------------------------------------------- PDF


def _escrever_pdf(destino: Path, paginas: list[list[str | tuple[int, str]]]) -> None:
    """Cada página é uma lista de linhas; uma linha pode ser texto ou colunas [(x, texto)]."""
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas

    c = canvas.Canvas(str(destino), pagesize=A4, invariant=1)
    largura, altura = A4
    for numero, linhas in enumerate(paginas, start=1):
        y = altura - 50
        c.setFont("Helvetica", 9)
        for linha in linhas:
            if isinstance(linha, list):
                for x, texto in linha:
                    c.drawString(x, y, texto)
            else:
                c.drawString(40, y, linha)
            y -= 14
        c.drawString(40, 30, f"Página {numero} de {len(paginas)} - DOCUMENTO SINTÉTICO PARA TESTES")
        c.showPage()
    c.save()


def _paginar(cabecalho: list, corpo: list, rodape: list) -> list[list]:
    paginas: list[list] = []
    atual = list(cabecalho)
    for linha in corpo:
        if len(atual) >= LINHAS_POR_PAGINA:
            paginas.append(atual)
            atual = ["(continuação)"]
        atual.append(linha)
    if len(atual) + len(rodape) > LINHAS_POR_PAGINA:
        paginas.append(atual)
        atual = ["(continuação)"]
    atual.extend(rodape)
    paginas.append(atual)
    return paginas


# ------------------------------------------------------------------- extrato


def gerar_extrato(caso: Caso, destino: Path) -> dict:
    rng = random.Random(caso.semente)
    mes = rng.randint(1, 10)
    inicio = date(2026, mes, 1)
    fim = date(2026, mes + 1, 1) - timedelta(days=1)
    titular = rng.choice(NOMES)
    banco = rng.choice(BANCOS)
    agencia = f"{rng.randint(1, 9999):04d}"
    conta = f"{rng.randint(10000, 99999)}-{rng.randint(0, 9)}"
    saldo_inicial = round(rng.uniform(-800, 15000), 2)

    n = rng.randint(12, 48)
    dias = sorted(rng.randint(0, (fim - inicio).days) for _ in range(n))
    transacoes = []
    for d in dias:
        credito = rng.random() < 0.35
        valor = round(rng.uniform(50, 6000) if credito else -rng.uniform(5, 2500), 2)
        historico = rng.choice(HISTORICOS_CREDITO if credito else HISTORICOS_DEBITO)
        descricao = f"{historico} {rng.choice(NOMES).split()[0].upper()}"
        transacoes.append(
            {"data": (inicio + timedelta(days=d)).isoformat(), "descricao": descricao, "valor": valor}
        )
    saldo_final = round(saldo_inicial + sum(t["valor"] for t in transacoes), 2)

    if caso.layout == "A":
        paginas = _layout_extrato_a(
            banco, titular, agencia, conta, inicio, fim, saldo_inicial, saldo_final, transacoes
        )
    else:
        paginas = _layout_extrato_b(
            banco, titular, agencia, conta, inicio, fim, saldo_inicial, saldo_final, transacoes
        )
    _escrever_pdf(destino, paginas)

    return {
        "banco": banco,
        "titular": titular,
        "agencia": agencia,
        "conta": conta,
        "periodo_inicio": inicio.isoformat(),
        "periodo_fim": fim.isoformat(),
        "saldo_inicial": saldo_inicial,
        "saldo_final": saldo_final,
        "transacoes": [{"data": t["data"], "valor": t["valor"]} for t in transacoes],
    }


def _saldo_a(valor: float) -> str:
    return f"R$ {formatar_brl(valor)}" + (" D" if valor < 0 else "")


def _layout_extrato_a(banco, titular, agencia, conta, inicio, fim, s_ini, s_fim, transacoes):
    cab = [
        f"{banco.upper()} - EXTRATO DE CONTA CORRENTE",
        f"Titular: {titular}",
        f"Agência: {agencia}   Conta: {conta}",
        f"Período: {_br(inicio)} a {_br(fim)}",
        f"Saldo anterior: {_saldo_a(s_ini)}",
        "",
        "DATA        HISTÓRICO                                VALOR",
    ]
    corpo = [
        f"{_br(date.fromisoformat(t['data']))}  {t['descricao']:<40} "
        f"{formatar_brl(t['valor'])} {'C' if t['valor'] > 0 else 'D'}"
        for t in transacoes
    ]
    rodape = ["", f"Saldo final: {_saldo_a(s_fim)}"]
    return _paginar(cab, corpo, rodape)


def _layout_extrato_b(banco, titular, agencia, conta, inicio, fim, s_ini, s_fim, transacoes):
    mes = MESES_ABREV[inicio.month - 1]
    cab = [
        f"{banco} | Demonstrativo mensal | {mes}/{inicio.year}",
        f"Cliente {titular} - Ag {agencia} - C/C {conta}",
        f"Movimentação de {inicio.day:02d}/{mes} a {fim.day:02d}/{mes} de {inicio.year}",
        [(40, "Data"), (90, "Histórico"), (300, "Débito"), (380, "Crédito"), (460, "Saldo")],
        [
            (40, f"{inicio.day:02d}/{inicio.month:02d}"),
            (90, "SALDO ANTERIOR"),
            (460, f"{formatar_brl(s_ini)}{'-' if s_ini < 0 else ''}"),
        ],
    ]
    corpo = []
    saldo = s_ini
    for t in transacoes:
        saldo = round(saldo + t["valor"], 2)
        d = date.fromisoformat(t["data"])
        deb = formatar_brl(t["valor"]) if t["valor"] < 0 else ""
        cre = formatar_brl(t["valor"]) if t["valor"] > 0 else ""
        corpo.append(
            [
                (40, f"{d.day:02d}/{d.month:02d}"),
                (90, t["descricao"][:36]),
                (300, deb),
                (380, cre),
                (460, f"{formatar_brl(saldo)}{'-' if saldo < 0 else ''}"),
            ]
        )
    rodape = [
        "",
        f"Saldo disponível em {_br(fim)}: {formatar_brl(s_fim)}" + (" (devedor)" if s_fim < 0 else ""),
        "Valores com '-' à direita indicam saldo devedor.",
    ]
    return _paginar(cab, corpo, rodape)


# ----------------------------------------------------------------------- IRPF


def gerar_irpf(caso: Caso, destino: Path) -> dict:
    rng = random.Random(caso.semente)
    titular = rng.choice(NOMES)
    cpf = _cpf_ficticio(rng)
    exercicio = rng.choice([2025, 2026])
    ano_cal = exercicio - 1
    rendimentos = round(rng.uniform(40_000, 400_000), 2)
    deducoes = round(rendimentos * rng.uniform(0.05, 0.25), 2)
    devido = round(max(rendimentos - deducoes, 0) * rng.uniform(0.07, 0.2), 2)
    retido = round(devido * rng.uniform(0.6, 1.4), 2)
    if abs(retido - devido) < 0.01:
        retido = round(devido + 100, 2)
    saldo = round(abs(retido - devido), 2)
    resultado = "restituir" if retido > devido else "pagar"

    rng_bens = random.Random(caso.semente * 7)
    bens = [
        f"{i:02d} - {rng_bens.choice(['Apartamento', 'Veículo', 'Saldo em conta', 'CDB', 'Ações'])}"
        f" ... situação em 31/12/{ano_cal}: R$ {formatar_brl(rng_bens.uniform(1000, 900000))}"
        for i in range(1, rng_bens.randint(6, 22))
    ]

    if caso.layout == "A":
        cab = [
            "DECLARAÇÃO DE AJUSTE ANUAL - IRPF (DOCUMENTO SINTÉTICO PARA TESTES)",
            f"EXERCÍCIO {exercicio}   ANO-CALENDÁRIO {ano_cal}",
            "IDENTIFICAÇÃO DO CONTRIBUINTE",
            f"Nome: {titular}",
            f"CPF: {cpf}",
            "",
            "DECLARAÇÃO DE BENS E DIREITOS",
        ]
        rotulo_saldo = "Imposto a restituir" if resultado == "restituir" else "Saldo de imposto a pagar"
        resumo = [
            "",
            "RESUMO DA DECLARAÇÃO",
            f"Total de rendimentos tributáveis: R$ {formatar_brl(rendimentos)}",
            f"Total de deduções: R$ {formatar_brl(deducoes)}",
            f"Imposto devido: R$ {formatar_brl(devido)}",
            f"Imposto retido na fonte: R$ {formatar_brl(retido)}",
            f"{rotulo_saldo}: R$ {formatar_brl(saldo)}",
        ]
        paginas = _paginar(cab, bens, resumo)
    else:
        cab = [
            f"IRPF {exercicio} / base {ano_cal} - resumo para conferência (sintético)",
            [(40, "Contribuinte"), (200, titular)],
            [(40, "Inscrição CPF"), (200, cpf)],
            "",
            "Apuração",
            [(40, "Imposto pago (fonte + carnê-leão)"), (330, formatar_brl(retido))],
            [(40, "Imposto devido apurado"), (330, formatar_brl(devido))],
            [(40, "Deduções legais"), (330, formatar_brl(deducoes))],
            [(40, "Rendimentos tributáveis recebidos de PJ"), (330, formatar_brl(rendimentos))],
            [
                (40, "Restituição" if resultado == "restituir" else "Imposto a pagar"),
                (330, formatar_brl(saldo)),
            ],
            "",
            "Bens e direitos",
        ]
        paginas = _paginar(cab, bens, ["", "Fim do resumo."])
    _escrever_pdf(destino, paginas)

    return {
        "titular": titular,
        "cpf": cpf,
        "exercicio": str(exercicio),
        "ano_calendario": str(ano_cal),
        "rendimentos_tributaveis": rendimentos,
        "deducoes": deducoes,
        "imposto_devido": devido,
        "imposto_retido": retido,
        "saldo_imposto": saldo,
        "resultado": resultado,
    }


# ---------------------------------------------------------------------- dataset


def gerar_dataset(diretorio: str | Path) -> list[dict]:
    diretorio = Path(diretorio)
    diretorio.mkdir(parents=True, exist_ok=True)
    manifesto = []
    for caso in CASOS:
        pdf = diretorio / f"{caso.id}.pdf"
        gerador = gerar_extrato if caso.tipo == "extrato_bancario" else gerar_irpf
        esperado = gerador(caso, pdf)
        (diretorio / f"{caso.id}.esperado.json").write_text(
            json.dumps(esperado, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        manifesto.append(
            {
                "id": caso.id,
                "tipo": caso.tipo,
                "layout": caso.layout,
                "pdf": pdf.name,
                "esperado": f"{caso.id}.esperado.json",
            }
        )
    (diretorio / "manifesto.json").write_text(
        json.dumps(manifesto, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return manifesto


if __name__ == "__main__":
    import sys

    destino = sys.argv[1] if len(sys.argv) > 1 else "evals/dataset"
    for item in gerar_dataset(destino):
        print(f"{item['id']}: {item['pdf']}")
