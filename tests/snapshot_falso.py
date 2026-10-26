"""Snapshots pequenos gravados em disco, no mesmo formato da coleta real."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from typing import Any

from servidor_falso import TIPOS_OFICIAIS


def registro(**mudancas: Any) -> dict[str, Any]:
    """Uma despesa válida; os testes mudam só o campo que importa."""
    base = {
        "ano": 2025,
        "mes": 3,
        "tipoDespesa": "COMBUSTÍVEIS E LUBRIFICANTES.",
        "codDocumento": "1",
        "tipoDocumento": "Nota Fiscal",
        "codTipoDocumento": 0,
        "dataDocumento": "2025-03-10T00:00:00",
        "numDocumento": "123",
        # floats com até 2 casas: json.dumps escreve o texto mais curto (100.5), que o
        # leitor transforma em Decimal exato
        "valorDocumento": 100.5,
        "urlDocumento": "https://exemplo.invalid/1.pdf",
        "nomeFornecedor": "POSTO A LTDA",
        "cnpjCpfFornecedor": "01234567000189",
        "valorLiquido": 100.5,
        "valorGlosa": 0.0,
        "numRessarcimento": "",
        "codLote": 1,
        "parcela": 0,
    }
    return {**base, **mudancas}


def gravar_snapshot(
    pasta_raw: Path,
    despesas: dict[int, list[dict[str, Any]]],
    *,
    deputados: list[dict[str, Any]] | None = None,
    tipos: list[str] = TIPOS_OFICIAIS,
) -> dict[str, Any]:
    pasta_raw.mkdir(parents=True, exist_ok=True)
    deputados = deputados or [{"id": i, "siglaUf": "SP"} for i in despesas]
    conteudos = {
        "deputados_2025.jsonl.gz": _jsonl([{"corpo": _corpo(deputados)}]),
        "tipos_despesa.jsonl.gz": _jsonl([{"corpo": _corpo([{"nome": nome} for nome in tipos])}]),
        "despesas_2025.jsonl.gz": _jsonl(
            [{"deputado": i, "pagina": 1, "corpo": _corpo(regs)} for i, regs in despesas.items()]
        ),
    }
    for nome, conteudo in conteudos.items():
        (pasta_raw / nome).write_bytes(conteudo)
    manifesto = {
        "parametros": {"ano": 2025},
        "registros": sum(len(regs) for regs in despesas.values()),
        "arquivos": {nome: hashlib.sha256(c).hexdigest() for nome, c in conteudos.items()},
    }
    (pasta_raw / "manifesto_2025.json").write_text(json.dumps(manifesto), encoding="utf-8")
    return manifesto


def _corpo(dados: list[dict[str, Any]]) -> str:
    return json.dumps({"dados": dados, "links": []}, ensure_ascii=False)


def _jsonl(linhas: list[dict[str, Any]]) -> bytes:
    texto = "".join(json.dumps(linha, ensure_ascii=False) + "\n" for linha in linhas)
    return gzip.compress(texto.encode("utf-8"), mtime=0)
