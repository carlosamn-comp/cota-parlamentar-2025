"""Conferência entre a API e o arquivo anual oficial da CEAP (capítulo 2 do notebook).

O arquivo anual é uma segunda fonte, publicada pela Câmara separadamente da API. Comparar
as duas, linha a linha e valor a valor, é o que permite dizer quanto do retrato se confirma.
"""

from __future__ import annotations

import hashlib
import io
import zipfile
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import pandas as pd

from ceap.erros import ErroDados
from ceap.preparacao import centavos_exatos

COLUNAS_ARQUIVO = ("ideCadastro", "sgPartido", "txtDescricao", "numAno", "numMes", "vlrLiquido")


@dataclass(frozen=True)
class PartidoNasFontes:
    """O partido segundo a lista de deputados da API e segundo o arquivo anual."""

    deputados_na_lista: int
    trocaram_na_lista: int  # deputados com mais de um partido na lista de 2025 da API
    deputados_no_arquivo: int
    variam_no_arquivo: int  # deputados com mais de um partido nas suas linhas do arquivo anual
    trocaram_e_estao_no_arquivo: int  # dos que trocaram, quantos têm despesa no arquivo anual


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
            "partido": do_deputado["sgPartido"].str.strip(),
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


@dataclass(frozen=True)
class Confiabilidade:
    """Capítulo 2: as duas fontes por categoria e, onde ambas têm dados e divergem, mês a mês."""

    por_categoria: pd.DataFrame  # saída de `conferir` por categoria
    por_mes: dict[str, pd.DataFrame]  # categoria → saída de `conferir` por mês

    @property
    def categorias_que_conferem(self) -> int:
        """Categorias em que linhas e valor batem exatamente."""
        return int(self.por_categoria["confere"].sum())

    @property
    def divergentes(self) -> list[str]:
        """Categorias em que as fontes não batem, em ordem alfabética."""
        return list(self.por_categoria.loc[~self.por_categoria["confere"], "categoria"])

    @property
    def so_no_arquivo(self) -> pd.Series:
        """Categoria → centavos no arquivo, para as categorias que a API não tem."""
        tabela = self.por_categoria[self.por_categoria["linhas_api"] == 0]
        return tabela.set_index("categoria")["centavos_arquivo"]

    def valores(self, categoria: str) -> tuple[int, int]:
        """Centavos da categoria na API e no arquivo."""
        linha = self.por_categoria.set_index("categoria").loc[categoria, ["centavos_api", "centavos_arquivo"]]
        api, arquivo = linha.to_numpy()
        return int(api), int(arquivo)

    def so_na_api_desde(self, categoria: str, mes: int) -> tuple[int, float]:
        """Quanto da categoria, de `mes` em diante, a API tem a mais que o arquivo.

        Devolve os centavos e a fração do valor da categoria na API no ano inteiro.
        """
        mensal = self.por_mes[categoria]
        periodo = mensal[mensal["mes"] >= mes]
        diferenca = int(periodo["centavos_api"].sum() - periodo["centavos_arquivo"].sum())
        return diferenca, diferenca / int(mensal["centavos_api"].sum())

    def meses_divergentes(self, categoria: str) -> int:
        """Em quantos meses as fontes não batem, na categoria."""
        return int((~self.por_mes[categoria]["confere"]).sum())


def confiabilidade(api: pd.DataFrame, arquivo: pd.DataFrame) -> Confiabilidade:
    """Confere as fontes por categoria e abre mês a mês as que as duas têm, mas divergem.

    Uma categoria que só uma fonte tem não precisa da abertura mensal: a diferença é ela inteira.
    """
    por_categoria = conferir(api, arquivo, ["categoria"])
    nas_duas = (por_categoria["linhas_api"] > 0) & (por_categoria["linhas_arquivo"] > 0)
    abrir = por_categoria.loc[nas_duas & ~por_categoria["confere"], "categoria"]
    por_mes = {
        categoria: conferir(api[api["categoria"] == categoria], arquivo[arquivo["categoria"] == categoria], ["mes"])
        for categoria in abrir
    }
    return Confiabilidade(por_categoria, por_mes)


def partido_nas_fontes(deputados: list[dict[str, Any]], arquivo: pd.DataFrame) -> PartidoNasFontes:
    """Mostra se o partido do arquivo anual é o da data da despesa ou o atual.

    A lista da API repete o deputado a cada troca de partido, mas sem a data da troca. Se o
    arquivo anual guardasse o partido da data da despesa, quem trocou de partido durante o
    ano teria mais de um partido nas suas linhas. Se todos têm um só, o arquivo traz o
    partido atual, e nenhuma das fontes permite atribuir uma despesa ao partido certo.
    """
    na_lista = pd.DataFrame(deputados).groupby("id")["siglaPartido"].nunique()
    no_arquivo = arquivo.groupby("id_deputado")["partido"].nunique()
    trocaram = na_lista[na_lista > 1].index
    return PartidoNasFontes(
        deputados_na_lista=len(na_lista),
        trocaram_na_lista=len(trocaram),
        deputados_no_arquivo=len(no_arquivo),
        variam_no_arquivo=int((no_arquivo > 1).sum()),
        trocaram_e_estao_no_arquivo=int(trocaram.isin(no_arquivo.index).sum()),
    )


def _centavos_do_texto(texto: str) -> int:
    try:
        valor = Decimal(texto.strip())
    except InvalidOperation as erro:
        raise ErroDados(f"vlrLiquido do arquivo anual não numérico: {texto!r}") from erro
    return centavos_exatos(valor, "vlrLiquido do arquivo anual")
