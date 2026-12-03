"""Verificação determinística de rastreabilidade (grounding).

Para cada campo extraído, confere que:
1. a página citada existe;
2. o trecho citado aparece literalmente naquela página;
3. o valor extraído aparece dentro do trecho citado.

Se qualquer condição falha, o valor não é rastreável até o documento — é tratado
como possível alucinação, mesmo que o JSON seja válido.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, field

from pydantic import BaseModel

from .pdf import formatar_brl, iso_para_br, normalizar
from .schemas import CampoMonetario, CampoTexto, Evidencia, Transacao

MESES_ABREV = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


@dataclass
class RelatorioGrounding:
    total: int = 0
    rastreaveis: int = 0
    falhas: list[str] = field(default_factory=list)

    @property
    def taxa(self) -> float:
        return self.rastreaveis / self.total if self.total else 1.0


def _campos(modelo: BaseModel, prefixo: str = "") -> Iterator[tuple[str, str, Evidencia]]:
    """Percorre o documento e devolve (caminho, representação esperada do valor, evidência)."""
    for nome, valor in modelo:
        caminho = f"{prefixo}{nome}"
        if isinstance(valor, CampoMonetario):
            yield caminho, formatar_brl(valor.valor), valor.evidencia
        elif isinstance(valor, CampoTexto):
            yield caminho, valor.valor, valor.evidencia
        elif isinstance(valor, list):
            for i, item in enumerate(valor):
                if isinstance(item, Transacao):
                    base = f"{caminho}[{i}]"
                    yield f"{base}.valor", formatar_brl(item.valor), item.evidencia
                    yield f"{base}.data", item.data, item.evidencia


def _valor_no_trecho(valor: str, trecho_norm: str) -> bool:
    br = iso_para_br(valor)
    if br is not None:
        # Datas: aceita a data completa, só dia/mês (extratos costumam omitir o ano)
        # ou dia/mês abreviado ("01/fev").
        dia, mes = br[:2], int(br[3:5])
        return br in trecho_norm or br[:5] in trecho_norm or f"{dia}/{MESES_ABREV[mes - 1]}" in trecho_norm
    return normalizar(valor) in trecho_norm


def verificar(documento: BaseModel, paginas: list[str]) -> RelatorioGrounding:
    paginas_norm = [normalizar(p) for p in paginas]
    rel = RelatorioGrounding()
    for caminho, valor, ev in _campos(documento):
        rel.total += 1
        if not 1 <= ev.pagina <= len(paginas_norm):
            rel.falhas.append(f"{caminho}: página {ev.pagina} não existe")
            continue
        trecho = normalizar(ev.trecho)
        if not trecho or trecho not in paginas_norm[ev.pagina - 1]:
            rel.falhas.append(f"{caminho}: trecho não encontrado na página {ev.pagina}")
            continue
        if not _valor_no_trecho(valor, trecho):
            rel.falhas.append(f"{caminho}: valor '{valor}' não aparece no trecho citado")
            continue
        rel.rastreaveis += 1
    return rel
