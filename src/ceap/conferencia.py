"""Conferência entre a API e o arquivo anual oficial da CEAP (capítulo 2 do notebook).

O arquivo anual é uma segunda fonte, publicada pela Câmara separadamente da API. A
conferência é de agregados: número de linhas e soma por categoria e por mês. Bater nos
agregados é forte indício de que as fontes concordam, mas não prova que cada lançamento é o
mesmo (dois de R$ 1 e R$ 2 somam o mesmo que dois de R$ 1,50).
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
from ceap.preparacao import VALOR, centavos_exatos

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
            VALOR: do_deputado["vlrLiquido"].map(_centavos_do_texto).astype("int64"),
        }
    ).reset_index(drop=True)


def conferir(api: pd.DataFrame, arquivo: pd.DataFrame, por: list[str]) -> pd.DataFrame:
    """Linhas e valor líquido de cada fonte, lado a lado, agrupados por `por`.

    Junta as duas fontes por fora (outer join): um grupo que só uma fonte tem aparece com
    zero na outra, em vez de sumir. Além das contagens e somas, devolve as diferenças
    (API menos arquivo) e a coluna `confere`, verdadeira quando linhas e soma batem.
    """

    def resumo(tabela: pd.DataFrame, fonte: str) -> pd.DataFrame:
        return tabela.groupby(por).agg(
            **{
                f"linhas_{fonte}": (VALOR, "size"),
                f"centavos_{fonte}": (VALOR, "sum"),
            }
        )

    tabela = resumo(api, "api").join(resumo(arquivo, "arquivo"), how="outer").fillna(0).astype("int64")
    tabela["diferenca_linhas"] = tabela["linhas_api"] - tabela["linhas_arquivo"]
    tabela["diferenca_centavos"] = tabela["centavos_api"] - tabela["centavos_arquivo"]
    tabela["confere"] = (tabela["diferenca_linhas"] == 0) & (tabela["diferenca_centavos"] == 0)
    return tabela.reset_index()


@dataclass(frozen=True)
class Confiabilidade:
    """Capítulo 2: as duas fontes por categoria e, para as que ambas têm, mês a mês.

    Os métodos respondem para qualquer categoria, batendo ou não, para o texto do notebook
    não depender de a divergência de hoje continuar existindo numa coleta nova.
    """

    por_categoria: pd.DataFrame  # saída de `conferir` por categoria
    por_mes: dict[str, pd.DataFrame]  # categoria presente nas duas fontes → `conferir` por mês

    @property
    def categorias_que_conferem(self) -> int:
        """Categorias em que o número de linhas e a soma batem."""
        return int(self.por_categoria["confere"].sum())

    @property
    def divergentes(self) -> list[str]:
        """Categorias em que as fontes não batem, da maior diferença em valor para a menor."""
        tabela = self.por_categoria.loc[~self.por_categoria["confere"]]
        ordem = tabela["diferenca_centavos"].abs().sort_values(ascending=False, kind="stable").index
        return [str(c) for c in tabela.loc[ordem, "categoria"]]

    def so_numa_fonte(self, categoria: str) -> str | None:
        """'api' ou 'arquivo' quando só uma das fontes tem a categoria; None quando as duas têm."""
        if categoria in self.por_mes:
            return None
        api, _ = self.valores(categoria)
        return "api" if api else "arquivo"

    def valores(self, categoria: str) -> tuple[int, int]:
        """Centavos da categoria na API e no arquivo; (0, 0) se nenhuma das duas a tem."""
        tabela = self.por_categoria.set_index("categoria")
        if categoria not in tabela.index:
            return 0, 0
        api, arquivo = tabela.loc[categoria, ["centavos_api", "centavos_arquivo"]].to_numpy()
        return int(api), int(arquivo)

    def meses_divergentes(self, categoria: str) -> list[int]:
        """Meses em que as fontes não batem na categoria (vazio se a categoria não está nas duas)."""
        if categoria not in self.por_mes:
            return []
        mensal = self.por_mes[categoria]
        return [int(m) for m in mensal.loc[~mensal["confere"], "mes"]]

    def divergencia_desde(self, categoria: str) -> int | None:
        """O mês a partir do qual a categoria diverge até dezembro, se antes dele tudo bate.

        É o padrão de "a fonte parou de publicar num mês". Para divergências espalhadas pelo
        ano, ou quando tudo bate, devolve None.
        """
        meses = self.meses_divergentes(categoria)
        # Seguidos do primeiro mês divergente até dezembro, e janeiro batendo.
        if meses and meses[0] > 1 and meses == list(range(meses[0], 13)):
            return meses[0]
        return None

    def diferenca_desde(self, categoria: str, mes: int) -> tuple[int, int, int]:
        """De `mes` a dezembro: centavos da API menos os do arquivo, linhas na API e no arquivo."""
        mensal = self.por_mes[categoria]
        periodo = mensal[mensal["mes"] >= mes]
        diferenca = int(periodo["centavos_api"].sum() - periodo["centavos_arquivo"].sum())
        return diferenca, int(periodo["linhas_api"].sum()), int(periodo["linhas_arquivo"].sum())


def confiabilidade(api: pd.DataFrame, arquivo: pd.DataFrame) -> Confiabilidade:
    """Confere as fontes por categoria e abre mês a mês toda categoria que as duas têm.

    Uma categoria que só uma fonte tem não tem o que comparar mês a mês: a diferença é ela inteira.
    """
    por_categoria = conferir(api, arquivo, ["categoria"])
    nas_duas = (por_categoria["linhas_api"] > 0) & (por_categoria["linhas_arquivo"] > 0)
    por_mes = {
        str(categoria): conferir(
            api[api["categoria"] == categoria], arquivo[arquivo["categoria"] == categoria], ["mes"]
        )
        for categoria in por_categoria.loc[nas_duas, "categoria"]
    }
    return Confiabilidade(por_categoria, por_mes)


def partido_nas_fontes(deputados: list[dict[str, Any]], arquivo: pd.DataFrame) -> PartidoNasFontes:
    """Compara o partido da lista de deputados da API com o do arquivo anual.

    A lista da API repete o deputado a cada troca de partido, mas sem a data da troca. Se o
    arquivo anual registrasse as trocas, quem trocou de partido durante o ano teria mais de
    um partido nas suas linhas. Se todos têm um só, o arquivo não registra as trocas, e
    nenhuma das fontes permite reconstruir o partido de cada deputado na data de cada despesa.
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
    """Valor do CSV do arquivo anual ("1234.56") em centavos, com as mesmas regras da API."""
    try:
        valor = Decimal(texto.strip())
    except InvalidOperation as erro:
        raise ErroDados(f"vlrLiquido do arquivo anual não numérico: {texto!r}") from erro
    return centavos_exatos(valor, "vlrLiquido do arquivo anual")
