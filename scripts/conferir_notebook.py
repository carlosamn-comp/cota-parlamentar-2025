"""Confere se um notebook executado de novo produz o mesmo texto que o notebook versionado.

O notebook versionado é o que o avaliador lê sem executar nada. Se o código do pacote
mudar e o notebook não for executado de novo, o texto commitado fica desatualizado sem
que nenhum teste perceba. Esta conferência compara, célula por célula, todo o texto das
saídas (resumo, tabelas e mensagens) e acusa a primeira diferença.

As imagens ficam de fora: o PNG muda de bytes entre sistemas pela compressão, mesmo
com o desenho idêntico. Os números de execução também, porque não dizem nada do resultado.

Uso: python scripts/conferir_notebook.py <versionado.ipynb> <executado.ipynb>
Sai com código 0 se o texto for idêntico e 1 se houver diferença ou célula com erro.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

# Formatos de saída que são texto; os de imagem (image/png etc.) ficam de fora de propósito.
FORMATOS_DE_TEXTO = ("text/plain", "text/markdown", "text/html")


def textos_das_saidas(celula: dict[str, Any]) -> list[str]:
    """Todo o texto que uma célula de código exibe, na ordem em que aparece."""
    textos: list[str] = []
    for saida in celula.get("outputs", []):
        if saida.get("output_type") == "stream":
            textos.append("".join(saida["text"]))
        for formato in FORMATOS_DE_TEXTO:
            if formato in saida.get("data", {}):
                textos.append("".join(saida["data"][formato]))
    return textos


def celulas_com_erro(notebook: dict[str, Any]) -> list[int]:
    """Índices das células de código que terminaram com exceção."""
    return [
        indice
        for indice, celula in enumerate(notebook["cells"])
        if any(saida.get("output_type") == "error" for saida in celula.get("outputs", []))
    ]


def primeira_diferenca(versionado: dict[str, Any], executado: dict[str, Any]) -> str | None:
    """Descreve a primeira diferença de texto entre as saídas dos dois notebooks, ou None."""
    if len(versionado["cells"]) != len(executado["cells"]):
        return f"número de células diferente: {len(versionado['cells'])} e {len(executado['cells'])}"
    for indice, (antes, depois) in enumerate(zip(versionado["cells"], executado["cells"], strict=True)):
        if antes["cell_type"] == "code" and textos_das_saidas(antes) != textos_das_saidas(depois):
            return f"célula {indice}: a saída em texto mudou; execute o notebook de novo e faça o commit"
    return None


def main(argumentos: list[str]) -> int:
    if len(argumentos) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    versionado, executado = (json.loads(Path(caminho).read_text(encoding="utf-8")) for caminho in argumentos)
    if erros := celulas_com_erro(executado):
        print(f"o notebook executado tem células com erro: {erros}", file=sys.stderr)
        return 1
    if diferenca := primeira_diferenca(versionado, executado):
        print(f"o notebook versionado está desatualizado. {diferenca}", file=sys.stderr)
        return 1
    print(f"texto idêntico em {len(versionado['cells'])} células")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
