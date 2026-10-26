"""Conferência entre a API e o arquivo anual oficial da CEAP (subpergunta 5)."""

from __future__ import annotations

import hashlib
import io
import zipfile
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pandas as pd

from ceap.erros import ErroDados
from ceap.preparacao import centavos_exatos

COLUNAS_ARQUIVO = ("ideCadastro", "txtDescricao", "numAno", "numMes", "vlrLiquido")


def carregar_arquivo_anual(pasta_dados: Path, manifesto: dict[str, Any]) -> pd.DataFrame:
    """Lê o arquivo anual baixado na mesma coleta e confere o hash registrado no manifesto."""
    origem = manifesto["arquivo_anual"]
    caminho = pasta_dados / "externo" / Path(urlsplit(origem["url"]).path).name
    if not caminho.exists():
        raise ErroDados(f"arquivo anual ausente: {caminho}; rode python -m ceap coletar")
    conteudo = caminho.read_bytes()
    if hashlib.sha256(conteudo).hexdigest() != origem["sha256"]:
        raise ErroDados(f"o hash de {caminho} não confere com o manifesto da coleta")
    return ler_arquivo_anual(conteudo, manifesto["parametros"]["ano"])


def ler_arquivo_anual(conteudo_zip: bytes, ano: int) -> pd.DataFrame:
    """Linhas do arquivo anual que pertencem a um deputado, com o valor líquido em centavos."""
    try:
        with zipfile.ZipFile(io.BytesIO(conteudo_zip)) as pacote:
            nome_csv = next(n for n in pacote.namelist() if n.lower().endswith(".csv"))
            texto = pacote.read(nome_csv).decode("utf-8-sig")
    except (zipfile.BadZipFile, StopIteration, UnicodeDecodeError) as erro:
        raise ErroDados(f"arquivo anual ilegível: {erro!r}") from erro
    bruto = pd.read_csv(io.StringIO(texto), sep=";", dtype=str, keep_default_na=False)
    faltando = [coluna for coluna in COLUNAS_ARQUIVO if coluna not in bruto.columns]
    if faltando:
        raise ErroDados(f"arquivo anual sem as colunas {faltando}")
    # Linhas sem ideCadastro não são de um deputado: não têm equivalente na API por deputado.
    do_deputado = bruto[(bruto["ideCadastro"].str.strip() != "") & (bruto["numAno"] == str(ano))]
    return pd.DataFrame(
        {
            "id_deputado": do_deputado["ideCadastro"].astype("int64"),
            "categoria": do_deputado["txtDescricao"],
            "mes": do_deputado["numMes"].astype("int64"),
            "valor_liquido_centavos": do_deputado["vlrLiquido"].map(_centavos_do_texto).astype("int64"),
        }
    ).reset_index(drop=True)


def conferir(api: pd.DataFrame, arquivo: pd.DataFrame, por: list[str]) -> pd.DataFrame:
    """Linhas e valor líquido de cada fonte, lado a lado, agrupados por `por`."""

    def resumo(tabela: pd.DataFrame, fonte: str) -> pd.DataFrame:
        return tabela.groupby(por).agg(
            **{
                f"linhas_{fonte}": ("valor_liquido_centavos", "size"),
                f"centavos_{fonte}": ("valor_liquido_centavos", "sum"),
            }
        )

    tabela = resumo(api, "api").join(resumo(arquivo, "arquivo"), how="outer").fillna(0).astype("int64")
    tabela["diferenca_linhas"] = tabela["linhas_api"] - tabela["linhas_arquivo"]
    tabela["diferenca_centavos"] = tabela["centavos_api"] - tabela["centavos_arquivo"]
    tabela["confere"] = (tabela["diferenca_linhas"] == 0) & (tabela["diferenca_centavos"] == 0)
    return tabela.reset_index()


def _centavos_do_texto(texto: str) -> int:
    try:
        valor = Decimal(texto.strip())
    except InvalidOperation as erro:
        raise ErroDados(f"vlrLiquido do arquivo anual não numérico: {texto!r}") from erro
    return centavos_exatos(valor, "vlrLiquido do arquivo anual")
