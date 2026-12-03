from extrator.consistencia import checar
from extrator.grounding import verificar
from extrator.pdf import formatar_brl, iso_para_br, parse_brl
from extrator.schemas import (
    CampoMonetario,
    CampoTexto,
    DeclaracaoIRPF,
    Evidencia,
    ExtratoBancario,
    Transacao,
)

PAGINAS = [
    "BANCO TESTE S.A. - EXTRATO DE CONTA CORRENTE\nTitular: Maria Silva\n"
    "Agência: 0001   Conta: 12345-6\nPeríodo: 01/03/2026 a 31/03/2026\n"
    "Saldo anterior: R$ 1.000,00\n05/03/2026  PIX RECEBIDO 250,50 C",
    "(continuação)\n10/03/2026  PAGTO BOLETO 1.300,00 D\nSaldo final: R$ 49,50 D",
]


def _t(valor, pagina, trecho):
    return CampoTexto(valor=valor, evidencia=Evidencia(pagina=pagina, trecho=trecho))


def _m(valor, pagina, trecho):
    return CampoMonetario(valor=valor, evidencia=Evidencia(pagina=pagina, trecho=trecho))


def extrato(**alteracoes) -> ExtratoBancario:
    dados = dict(
        banco=_t("Banco Teste S.A.", 1, "BANCO TESTE S.A. - EXTRATO"),
        titular=_t("Maria Silva", 1, "Titular: Maria Silva"),
        agencia=_t("0001", 1, "Agência: 0001"),
        conta=_t("12345-6", 1, "Conta: 12345-6"),
        periodo_inicio=_t("2026-03-01", 1, "Período: 01/03/2026 a 31/03/2026"),
        periodo_fim=_t("2026-03-31", 1, "Período: 01/03/2026 a 31/03/2026"),
        saldo_inicial=_m(1000.0, 1, "Saldo anterior: R$ 1.000,00"),
        saldo_final=_m(-49.5, 2, "Saldo final: R$ 49,50 D"),
        transacoes=[
            Transacao(
                data="2026-03-05",
                descricao="PIX RECEBIDO",
                valor=250.5,
                evidencia=Evidencia(pagina=1, trecho="05/03/2026  PIX RECEBIDO 250,50 C"),
            ),
            Transacao(
                data="2026-03-10",
                descricao="PAGTO BOLETO",
                valor=-1300.0,
                evidencia=Evidencia(pagina=2, trecho="10/03/2026 PAGTO BOLETO 1.300,00 D"),
            ),
        ],
    )
    dados.update(alteracoes)
    return ExtratoBancario(**dados)


def test_formatos_brl():
    assert formatar_brl(1234567.8) == "1.234.567,80"
    assert formatar_brl(-49.5) == "49,50"
    assert parse_brl("1.234.567,80") == 1234567.8
    assert iso_para_br("2026-03-05") == "05/03/2026"
    assert iso_para_br("março") is None


def test_grounding_documento_correto_e_100_por_cento():
    rel = verificar(extrato(), PAGINAS)
    assert rel.falhas == []
    assert rel.taxa == 1.0


def test_grounding_detecta_pagina_errada():
    doc = extrato(saldo_final=_m(-49.5, 1, "Saldo final: R$ 49,50 D"))
    rel = verificar(doc, PAGINAS)
    assert any("saldo_final" in f and "trecho não encontrado" in f for f in rel.falhas)


def test_grounding_detecta_pagina_inexistente():
    doc = extrato(saldo_final=_m(-49.5, 9, "Saldo final: R$ 49,50 D"))
    assert any("não existe" in f for f in verificar(doc, PAGINAS).falhas)


def test_grounding_detecta_valor_alucinado_com_trecho_real():
    # O trecho existe, mas o valor extraído não está nele: típico de alucinação.
    doc = extrato(saldo_inicial=_m(1100.0, 1, "Saldo anterior: R$ 1.000,00"))
    falhas = verificar(doc, PAGINAS).falhas
    assert falhas == ["saldo_inicial: valor '1.100,00' não aparece no trecho citado"]


def test_grounding_aceita_data_dia_mes_abreviado():
    paginas = ["Movimentação de 01/fev a 28/fev de 2026"]
    doc = extrato(periodo_inicio=_t("2026-02-01", 1, "Movimentação de 01/fev a 28/fev de 2026"))
    falhas = verificar(doc, paginas + PAGINAS[1:]).falhas
    assert not any(f.startswith("periodo_inicio") for f in falhas)


def test_consistencia_extrato_fecha():
    assert all(c.ok for c in checar(extrato()))


def test_consistencia_detecta_transacao_faltando():
    doc = extrato()
    doc.transacoes.pop()
    checagens = {c.nome: c for c in checar(doc)}
    assert not checagens["saldo_fecha"].ok


def test_consistencia_detecta_data_fora_do_periodo():
    doc = extrato()
    doc.transacoes[0].data = "2026-04-02"
    assert not {c.nome: c for c in checar(doc)}["datas_no_periodo"].ok


def test_consistencia_irpf():
    ev = Evidencia(pagina=1, trecho="x")
    base = dict(
        titular=CampoTexto(valor="A", evidencia=ev),
        cpf=CampoTexto(valor="1", evidencia=ev),
        exercicio=CampoTexto(valor="2026", evidencia=ev),
        ano_calendario=CampoTexto(valor="2025", evidencia=ev),
        rendimentos_tributaveis=CampoMonetario(valor=100000, evidencia=ev),
        deducoes=CampoMonetario(valor=10000, evidencia=ev),
        imposto_devido=CampoMonetario(valor=9000, evidencia=ev),
        imposto_retido=CampoMonetario(valor=10000, evidencia=ev),
        saldo_imposto=CampoMonetario(valor=1000, evidencia=ev),
    )
    assert all(c.ok for c in checar(DeclaracaoIRPF(**base, resultado="restituir")))
    errado = {c.nome: c for c in checar(DeclaracaoIRPF(**base, resultado="pagar"))}
    assert not errado["resultado_coerente"].ok
