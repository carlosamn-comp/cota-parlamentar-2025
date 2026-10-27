"""Linha de comando do projeto. Nenhum comando pede entrada do usuário.

Exemplo: python -m ceap coletar
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from ceap.cliente import API_CAMARA
from ceap.coleta import Parametros, coletar
from ceap.erros import ErroColeta

log = logging.getLogger("ceap")


def main(argv: list[str] | None = None) -> int:
    """Roda o comando pedido e devolve o código de saída: 0 em sucesso, 1 em falha da coleta."""
    parser = argparse.ArgumentParser(prog="python -m ceap", description=__doc__)
    comandos = parser.add_subparsers(dest="comando", required=True)
    coleta = comandos.add_parser(
        "coletar", help="coleta as despesas na API e grava o snapshot em <pasta-dados>/raw"
    )
    coleta.add_argument("--pasta-dados", type=Path, default=Path("data"))
    coleta.add_argument("--ano", type=int, default=2025)
    coleta.add_argument("--legislatura", type=int, default=57)
    coleta.add_argument("--url-api", default=API_CAMARA)
    coleta.add_argument("--url-arquivo-anual", default=None)
    coleta.add_argument(
        "--recomecar",
        action="store_true",
        help="descarta os deputados já salvos de uma coleta interrompida",
    )
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s", stream=sys.stderr
    )
    parametros = Parametros(
        ano=args.ano,
        legislatura=args.legislatura,
        url_api=args.url_api,
        url_arquivo_anual=args.url_arquivo_anual,
    )
    try:
        manifesto = coletar(args.pasta_dados, parametros, recomecar=args.recomecar)
    except ErroColeta as erro:
        log.error("coleta interrompida: %s", erro)
        return 1
    log.info(
        "snapshot gravado: %d deputados, %d com despesa, %d registros",
        manifesto["deputados"], manifesto["deputados_com_despesa"], manifesto["registros"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
