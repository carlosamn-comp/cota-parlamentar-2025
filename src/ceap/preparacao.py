"""Preparação: do snapshot bruto ao dataset de análise.

Etapas, cada uma com contagem e soma conferidas:
1. ler o snapshot e conferir os hashes do manifesto;
2. converter os valores para centavos inteiros (Decimal, nunca float);
3. contar as linhas 100% idênticas, sem removê-las (são bilhetes distintos; ver abaixo);
4. minimizar: retirar colunas sem uso e pseudonimizar fornecedores pessoa física;
5. juntar a UF do deputado e validar as categorias contra a tabela oficial.
"""

from __future__ import annotations

import gzip
import hashlib
import json
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd

from ceap.erros import ErroDados

CAMPOS_OBRIGATORIOS = frozenset(
    {"ano", "mes", "tipoDespesa", "tipoDocumento", "codDocumento", "dataDocumento",
     "nomeFornecedor", "cnpjCpfFornecedor", "valorDocumento", "valorGlosa", "valorLiquido",
     "parcela"}
)
CAMPOS_DE_VALOR = ("valorDocumento", "valorGlosa", "valorLiquido")
FORNECEDOR_PF = "Pessoa física"  # nome exibido no lugar do nome de uma pessoa física
NAO_INFORMADO = "NÃO INFORMADO"
# A métrica principal: o valor reembolsado, em centavos. Todas as etapas seguintes usam
# este nome para a coluna, e nenhuma o escreve à mão.
VALOR = "valor_liquido_centavos"


@dataclass(frozen=True)
class Snapshot:
    """O snapshot lido do disco, já conferido com o manifesto.

    As listas guardam os registros como a API os devolveu, com os valores monetários
    lidos como Decimal; cada despesa ganha o campo `id_deputado`, que a API não repete
    dentro do registro.
    """

    manifesto: dict[str, Any]
    despesas: list[dict[str, Any]]
    deputados: list[dict[str, Any]]
    tipos: list[dict[str, Any]]


@dataclass(frozen=True)
class RelatorioPreparacao:
    """O que a preparação encontrou e fez, para conferir e documentar."""

    registros_brutos: int
    soma_bruta_centavos: int
    valores_monetarios: int  # documento, glosa e líquido preenchidos
    valores_que_o_float_erraria: int  # int(float(x) * 100) daria 1 centavo a mais ou a menos
    linhas_identicas_mantidas: int
    soma_linhas_identicas_centavos: int
    categorias_das_linhas_identicas: tuple[str, ...]
    linhas_identicas_por_mes: dict[int, int]  # mês de referência → linhas iguais a outra
    registros_finais: int
    soma_final_centavos: int
    glosa_ausente: int
    liquido_diferente_de_documento_menos_glosa: int
    lancamentos_pessoa_fisica: int
    fornecedores_pessoa_fisica: int
    categorias_fora_da_tabela: tuple[str, ...]

    def etapas(self) -> pd.DataFrame:
        """Tabela etapa → registros → soma, para mostrar no notebook."""
        return pd.DataFrame(
            [
                ("Snapshot bruto", self.registros_brutos, self.soma_bruta_centavos),
                ("Linhas idênticas a outra (mantidas)", self.linhas_identicas_mantidas,
                 self.soma_linhas_identicas_centavos),
                ("Dataset de análise", self.registros_finais, self.soma_final_centavos),
            ],
            columns=["etapa", "registros", VALOR],
        )


def para_centavos(valor: Any, campo: str) -> int | None:
    """Como `centavos_exatos`, mas aceita valor ausente (None)."""
    return None if valor is None else centavos_exatos(valor, campo)


def centavos_exatos(valor: Any, campo: str) -> int:
    """Converte um valor monetário lido como Decimal para centavos inteiros, sem arredondar.

    Levanta ErroDados se o valor não for número (um float já teria perdido precisão), não
    for finito ou tiver mais de 2 casas decimais.
    """
    if isinstance(valor, bool) or not isinstance(valor, (Decimal, int)):
        raise ErroDados(f"{campo}: valor não numérico {valor!r}")
    decimal = Decimal(valor)
    expoente = decimal.as_tuple().exponent
    # NaN e infinito têm expoente em letra ("n", "F"), não em número: não são dinheiro.
    if not isinstance(expoente, int):
        raise ErroDados(f"{campo}: {valor} não é um número finito")
    if expoente < -2:
        # Com até 2 casas a conversão é exata; com mais, qualquer regra de arredondamento
        # seria uma decisão nossa sobre o dinheiro, então paramos e avisamos.
        raise ErroDados(f"{campo}: {valor} tem mais de 2 casas decimais")
    return int(decimal * 100)


def ler_snapshot(pasta_raw: Path, ano: int = 2025) -> Snapshot:
    """Lê o snapshot e confere cada arquivo com o hash e as contagens do manifesto.

    Levanta ErroDados se faltar um arquivo, se algum hash não conferir ou se o número de
    despesas lidas for diferente do anunciado: um snapshot alterado nunca chega à análise.
    """
    caminho_manifesto = pasta_raw / f"manifesto_{ano}.json"
    if not caminho_manifesto.exists():
        raise ErroDados(f"snapshot ausente: {caminho_manifesto} não existe; rode python -m ceap coletar")
    manifesto = json.loads(caminho_manifesto.read_text(encoding="utf-8"))
    for nome, esperado in manifesto["arquivos"].items():
        caminho = pasta_raw / nome
        if not caminho.exists():
            raise ErroDados(f"snapshot incompleto: falta {caminho}")
        if hashlib.sha256(caminho.read_bytes()).hexdigest() != esperado:
            raise ErroDados(f"snapshot alterado: o hash de {caminho} não confere com o manifesto")

    despesas = [
        {**registro, "id_deputado": linha["deputado"]}
        for linha in _linhas(pasta_raw / f"despesas_{ano}.jsonl.gz")
        for registro in _dados(linha)
    ]
    if len(despesas) != manifesto["registros"]:
        raise ErroDados(
            f"snapshot com {len(despesas)} registros, mas o manifesto anuncia {manifesto['registros']}"
        )
    deputados = [d for linha in _linhas(pasta_raw / f"deputados_{ano}.jsonl.gz") for d in _dados(linha)]
    tipos = [t for linha in _linhas(pasta_raw / "tipos_despesa.jsonl.gz") for t in _dados(linha)]
    return Snapshot(manifesto, despesas, deputados, tipos)


def preparar(pasta_raw: Path, ano: int = 2025) -> tuple[pd.DataFrame, RelatorioPreparacao]:
    """Lê o snapshot, executa todas as etapas e devolve o dataset de análise com o relatório."""
    return preparar_snapshot(ler_snapshot(pasta_raw, ano), ano)


def preparar_snapshot(snapshot: Snapshot, ano: int = 2025) -> tuple[pd.DataFrame, RelatorioPreparacao]:
    """Como `preparar`, para quem já leu o snapshot (o notebook usa também o manifesto e a lista).

    Levanta ErroDados se a soma ou a contagem de lançamentos não fechar entre o snapshot e o
    dataset de análise: nenhuma etapa pode perder ou inventar dinheiro.
    """
    bruto = converter(snapshot.despesas, ano)
    final = enriquecer(minimizar(bruto), snapshot.deputados)
    if int(bruto["valorLiquido"].sum()) != int(final[VALOR].sum()) or len(bruto) != len(final):
        raise ErroDados("a soma ou a contagem não fecha entre o snapshot e o dataset de análise")
    return final, _relatorio(snapshot, bruto, final)


def _relatorio(snapshot: Snapshot, bruto: pd.DataFrame, final: pd.DataFrame) -> RelatorioPreparacao:
    """Mede o que a preparação encontrou, sem mudar o dataset.

    `bruto` é a tabela convertida, ainda com os nomes de campo da API; `final` é o dataset
    de análise. As contagens alimentam o capítulo 2 do notebook e docs/problemas.md.
    """
    # Linhas idênticas em todos os campos da API NÃO são removidas: no arquivo anual, as
    # mesmas linhas de 2025 diferem no passageiro ou no trecho, campos que a API não traz.
    # São bilhetes distintos (docs/problemas.md, item 10). Ficam só contadas aqui.
    identica = bruto.duplicated(keep="first")
    com_glosa = bruto["valorGlosa"].notna()
    diferenca = bruto.loc[com_glosa, "valorLiquido"] != (
        bruto.loc[com_glosa, "valorDocumento"] - bruto.loc[com_glosa, "valorGlosa"]
    )
    nomes_oficiais = {tipo["nome"] for tipo in snapshot.tipos}
    pessoa_fisica = final["fornecedor_tipo"] == "PF"
    valores_monetarios, erros_com_float = _erros_com_float(snapshot.despesas)
    return RelatorioPreparacao(
        registros_brutos=len(bruto),
        soma_bruta_centavos=int(bruto["valorLiquido"].sum()),
        valores_monetarios=valores_monetarios,
        valores_que_o_float_erraria=erros_com_float,
        linhas_identicas_mantidas=int(identica.sum()),
        soma_linhas_identicas_centavos=int(bruto.loc[identica, "valorLiquido"].sum()),
        categorias_das_linhas_identicas=tuple(sorted(bruto.loc[identica, "tipoDespesa"].unique())),
        linhas_identicas_por_mes={
            int(mes): int(linhas) for mes, linhas in bruto.loc[identica, "mes"].value_counts().sort_index().items()
        },
        registros_finais=len(final),
        soma_final_centavos=int(final[VALOR].sum()),
        glosa_ausente=int((~com_glosa).sum()),
        liquido_diferente_de_documento_menos_glosa=int(diferenca.sum()),
        lancamentos_pessoa_fisica=int(pessoa_fisica.sum()),
        fornecedores_pessoa_fisica=int(final.loc[pessoa_fisica, "fornecedor_id"].nunique()),
        categorias_fora_da_tabela=tuple(sorted(set(final["categoria"]) - nomes_oficiais)),
    )


def converter(registros: list[dict[str, Any]], ano: int) -> pd.DataFrame:
    """Valida os campos e converte tipos: dinheiro em centavos, datas, CNPJ/CPF como texto.

    Mantém os nomes de campo da API. Os inteiros que podem faltar (glosa, documento,
    parcela) usam o tipo "Int64" do pandas, que aceita vazio sem virar float.
    """
    linhas = []
    for registro in registros:
        faltando = CAMPOS_OBRIGATORIOS - registro.keys()
        if faltando:
            raise ErroDados(f"registro do deputado {registro.get('id_deputado')} sem {sorted(faltando)}")
        valor_liquido = para_centavos(registro["valorLiquido"], "valorLiquido")
        if valor_liquido is None:
            raise ErroDados(f"registro do deputado {registro['id_deputado']} sem valorLiquido")
        linhas.append(
            {
                **registro,
                "valorDocumento": para_centavos(registro["valorDocumento"], "valorDocumento"),
                "valorGlosa": para_centavos(registro["valorGlosa"], "valorGlosa"),
                "valorLiquido": valor_liquido,
            }
        )
    tabela = pd.DataFrame(linhas)
    if tabela.empty:
        raise ErroDados("o snapshot não tem nenhuma despesa")
    tabela = tabela.astype(
        {"valorDocumento": "Int64", "valorGlosa": "Int64", "valorLiquido": "int64",
         "parcela": "Int64", "ano": "int64", "mes": "int64", "id_deputado": "int64"}
    )
    if (tabela["ano"] != ano).any() or not tabela["mes"].between(1, 12).all():
        raise ErroDados(f"há registros fora de {ano} ou com mês fora de 1 a 12")
    try:
        # errors="raise": uma data inválida interrompe, em vez de virar vazio em silêncio.
        tabela["dataDocumento"] = pd.to_datetime(
            tabela["dataDocumento"], format="%Y-%m-%dT%H:%M:%S", errors="raise"
        ).dt.normalize()
    except ValueError as erro:
        raise ErroDados(f"dataDocumento fora do formato esperado: {erro}") from erro
    return tabela


def minimizar(tabela: pd.DataFrame) -> pd.DataFrame:
    """Mantém só as colunas da análise e troca o CPF de pessoa física por um apelido estável."""
    documento = tabela["cnpjCpfFornecedor"]
    tamanhos = documento.str.len()
    if not (documento.str.isdigit() & tamanhos.isin([11, 14])).all():
        raise ErroDados("cnpjCpfFornecedor fora do formato de CNPJ (14 dígitos) ou CPF (11 dígitos)")
    pessoa_fisica = tamanhos == 11
    cpfs = sorted(documento[pessoa_fisica].unique())
    largura = len(str(len(cpfs)))
    apelidos = {cpf: f"PF-{numero:0{largura}d}" for numero, cpf in enumerate(cpfs, start=1)}

    nome = tabela["nomeFornecedor"].fillna("").str.strip().replace("", NAO_INFORMADO)
    return pd.DataFrame(
        {
            "id_deputado": tabela["id_deputado"],
            "ano": tabela["ano"],
            "mes": tabela["mes"],
            "categoria": tabela["tipoDespesa"],
            "tipo_documento": tabela["tipoDocumento"],
            "cod_documento": tabela["codDocumento"],
            "data_documento": tabela["dataDocumento"],
            "parcela": tabela["parcela"],
            "fornecedor_tipo": pessoa_fisica.map({True: "PF", False: "PJ"}),
            "fornecedor_id": documento.mask(pessoa_fisica, documento.map(apelidos)),
            "fornecedor_nome": nome.mask(pessoa_fisica, FORNECEDOR_PF),
            "valor_documento_centavos": tabela["valorDocumento"],
            "valor_glosa_centavos": tabela["valorGlosa"],
            VALOR: tabela["valorLiquido"],
        }
    )


def enriquecer(tabela: pd.DataFrame, deputados: list[dict[str, Any]]) -> pd.DataFrame:
    """Junta a UF de cada deputado (estável durante o mandato, ao contrário do partido)."""
    ufs = pd.DataFrame(deputados)[["id", "siglaUf"]].drop_duplicates()
    if ufs["id"].duplicated().any():
        raise ErroDados("há deputado com mais de uma UF na lista; a junção ficaria ambígua")
    ufs = ufs.rename(columns={"id": "id_deputado", "siglaUf": "uf"}).astype({"id_deputado": "int64"})
    juntado = tabela.merge(ufs, on="id_deputado", how="left", validate="many_to_one")
    if juntado["uf"].isna().any():
        raise ErroDados("há despesa de deputado que não está na lista de deputados do snapshot")
    return juntado


def _erros_com_float(registros: list[dict[str, Any]]) -> tuple[int, int]:
    """Quantos valores o caminho ingênuo (float e int(x * 100)) converteria errado.

    Não é usado na conta: só mede, nos dados reais, por que a leitura é feita com Decimal.
    Roda depois de `converter`, que já garantiu valores com no máximo 2 casas.
    """
    valores = [r[campo] for r in registros for campo in CAMPOS_DE_VALOR if r[campo] is not None]
    erros = sum(int(float(valor) * 100) != int(valor * 100) for valor in valores)
    return len(valores), erros


def _linhas(caminho: Path) -> Iterator[dict[str, Any]]:
    """Cada linha de um arquivo .jsonl.gz do snapshot, uma página da API por linha."""
    with gzip.open(caminho, "rt", encoding="utf-8") as arquivo:
        for linha in arquivo:
            yield json.loads(linha)


def _dados(linha: dict[str, Any]) -> list[dict[str, Any]]:
    """Os registros guardados numa linha do snapshot, com os valores lidos como Decimal."""
    # O corpo é o texto exato devolvido pela API; parse_float=Decimal impede que um valor
    # monetário passe por float, mesmo que por um instante.
    dados: list[dict[str, Any]] = json.loads(linha["corpo"], parse_float=Decimal)["dados"]
    return dados
