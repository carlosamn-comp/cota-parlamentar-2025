"""As contas de cada capítulo do notebook.

O notebook chama estas funções e só escreve o texto em volta: cada conta tem teste com
dados sintéticos (tests/test_analise.py). Os valores ficam sempre em centavos inteiros e as
categorias, com o nome oficial; a passagem para texto em português é de `ceap.formatacao`.

As funções de capítulo devolvem dataclasses imutáveis com os números já calculados. Assim
o notebook não refaz conta nenhuma, e um mesmo número citado em dois lugares do texto vem
sempre do mesmo campo.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from ceap.erros import ErroDados
from ceap.formatacao import MESES, MESES_EXTENSO, nome_curto
from ceap.preparacao import VALOR

UNIDADES_DA_FEDERACAO = 27
MESES_NO_ANO = 12
MESES_DO_ANO = range(1, MESES_NO_ANO + 1)
PREFIXO_PASSAGEM_AEREA = "PASSAGEM AÉREA"
SIGEPA = "PASSAGEM AÉREA - SIGEPA"  # passagens emitidas pelo sistema da própria Câmara
# Regra fixada antes de olhar os dados: categoria com menos de 1% do total vai para "Outras".
LIMITE_OUTRAS = 0.01
# Um fornecedor "domina" o gasto de um deputado numa categoria quando recebe mais que isto.
FRACAO_DOMINANTE = 0.5


@dataclass(frozen=True)
class Concentracao:
    """Curva de participação acumulada dos fornecedores, do maior para o menor."""

    curva: pd.DataFrame  # fracao_fornecedores, fracao_valor; começa em (0, 0) e termina em (1, 1)
    acumulado: pd.Series  # fração acumulada do valor, um item por fornecedor
    fornecedores: int  # fornecedores com saldo positivo, os que entram na curva
    fora_da_curva: int  # fornecedores com saldo zero ou negativo
    saldo_fora_da_curva_centavos: int

    def fornecedores_para(self, fracao_valor: float) -> int:
        """Quantos fornecedores, dos maiores para os menores, somam `fracao_valor` do total."""
        # min(): com fracao_valor = 1, o arredondamento do float pode deixar o último
        # acumulado em 0,999...; a resposta nunca passa do total de fornecedores.
        return min(int((self.acumulado < fracao_valor).sum()) + 1, self.fornecedores)

    def fracao_para(self, fracao_valor: float) -> float:
        """A mesma conta, como fração do número de fornecedores."""
        return self.fornecedores_para(fracao_valor) / self.fornecedores


def eh_passagem_aerea(despesas: pd.DataFrame) -> pd.Series:
    """Marca as linhas de passagem aérea, em qualquer modalidade (SIGEPA, RPA, reembolso...)."""
    return despesas["categoria"].str.startswith(PREFIXO_PASSAGEM_AEREA)


def por_categoria(despesas: pd.DataFrame, limite: float = LIMITE_OUTRAS) -> pd.DataFrame:
    """Valor e participação por categoria, com as menores agrupadas em "Outras".

    Devolve as colunas `categoria` (nome de exibição), `centavos` e `participacao`, da
    maior categoria para a menor, com "Outras" sempre por último.
    """
    soma = despesas.groupby("categoria")[VALOR].sum()
    total = int(soma.sum())
    principais = soma[soma / total >= limite].sort_values(ascending=False)
    menores = soma[soma / total < limite]
    linhas = [(nome_curto(str(nome)), int(valor)) for nome, valor in principais.items()]
    if len(menores):
        linhas.append((f"Outras ({len(menores)} categorias)", int(menores.sum())))
    tabela = pd.DataFrame(linhas, columns=["categoria", "centavos"])
    tabela["participacao"] = tabela["centavos"] / total
    return tabela


def por_mes(despesas: pd.DataFrame) -> pd.DataFrame:
    """Valor por mês de referência, com os 12 meses presentes (um mês sem despesa vale 0)."""
    soma = despesas.groupby("mes")[VALOR].sum().reindex(MESES_DO_ANO, fill_value=0)
    tabela = soma.rename_axis("mes").reset_index(name="centavos")
    tabela["nome"] = [MESES[mes - 1] for mes in tabela["mes"]]
    return tabela


@dataclass(frozen=True)
class Estornos:
    """Capítulo 1: os lançamentos negativos e o peso deles numa categoria."""

    lancamentos: int
    centavos: int  # soma dos negativos, portanto negativa
    categoria: str
    centavos_na_categoria: int
    inflacao_sem_negativos: float  # quanto a categoria cresceria se só os positivos fossem somados

    @property
    def fracao_na_categoria(self) -> float:
        """Parte do valor negativo que está na categoria."""
        return self.centavos_na_categoria / self.centavos


def estornos(despesas: pd.DataFrame, categoria: str) -> Estornos:
    """Mede o que se perderia ao somar só os valores positivos (a razão de manter os negativos)."""
    negativos = despesas[despesas[VALOR] < 0]
    na_categoria = int(negativos.loc[negativos["categoria"] == categoria, VALOR].sum())
    liquido_da_categoria = int(despesas.loc[despesas["categoria"] == categoria, VALOR].sum())
    if negativos.empty or liquido_da_categoria <= 0:
        raise ErroDados(f"sem negativos, ou sem valor líquido positivo em {categoria!r}: nada a medir")
    return Estornos(
        lancamentos=len(negativos),
        centavos=int(negativos[VALOR].sum()),
        categoria=categoria,
        centavos_na_categoria=na_categoria,
        inflacao_sem_negativos=-na_categoria / liquido_da_categoria,
    )


@dataclass(frozen=True)
class MenorMes:
    """Capítulo 4: o mês de menor valor, comparado com a média dos outros 11."""

    meses: pd.DataFrame  # saída de `por_mes`
    mes: int
    variacao_por_categoria: pd.Series  # centavos no mês menos a média dos outros, da maior queda à menor
    deputados_por_mes: pd.Series  # deputados com alguma despesa em cada mês

    @property
    def nome(self) -> str:
        """Nome do mês por extenso, em minúsculas."""
        return MESES_EXTENSO[self.mes - 1]

    @property
    def centavos(self) -> int:
        """Valor do mês."""
        return int(self.meses.loc[self.meses["mes"] == self.mes, "centavos"].iloc[0])

    @property
    def outros(self) -> pd.Series:
        """Valor de cada um dos outros 11 meses."""
        return self.meses.loc[self.meses["mes"] != self.mes, "centavos"]

    @property
    def queda(self) -> float:
        """Quanto o mês fica abaixo da média dos outros, como fração dessa média."""
        return 1 - self.centavos / self.outros.mean()


def menor_mes(despesas: pd.DataFrame) -> MenorMes:
    """Acha o mês de menor valor e mostra de quais categorias veio a diferença."""
    meses = por_mes(despesas)
    mes = int(meses["mes"].to_numpy()[meses["centavos"].to_numpy().argmin()])
    por_categoria = despesas.pivot_table(
        index="categoria", columns="mes", values=VALOR, aggfunc="sum", fill_value=0
    ).reindex(columns=MESES_DO_ANO, fill_value=0)
    variacao = (por_categoria[mes] - por_categoria.drop(columns=mes).mean(axis=1)).sort_values()
    # Se a queda viesse de menos deputados gastando, esta série cairia junto no mesmo mês.
    deputados = despesas.groupby("mes")["id_deputado"].nunique().reindex(MESES_DO_ANO, fill_value=0)
    return MenorMes(meses, mes, variacao, deputados)


def concentracao(despesas: pd.DataFrame) -> Concentracao:
    """Quanto do valor se concentra nos maiores fornecedores."""
    saldo = despesas.groupby("fornecedor_id")[VALOR].sum()
    # Um saldo zero ou negativo (estorno maior que a despesa) não tem lugar numa curva de
    # participação acumulada: fica de fora e é informado.
    positivos = saldo[saldo > 0].sort_values(ascending=False)
    if positivos.empty:
        raise ErroDados("nenhum fornecedor com saldo positivo: não há curva a desenhar")
    fora = saldo[saldo <= 0]
    acumulado = positivos.cumsum() / positivos.sum()
    quantidade = len(positivos)
    curva = pd.DataFrame(
        {
            "fracao_fornecedores": np.arange(quantidade + 1) / quantidade,
            "fracao_valor": np.r_[0.0, acumulado.to_numpy()],
        }
    )
    return Concentracao(curva, acumulado.reset_index(drop=True), quantidade, len(fora), int(fora.sum()))


def maiores_fornecedores(despesas: pd.DataFrame, quantidade: int = 5) -> pd.DataFrame:
    """Maiores fornecedores pelo valor líquido, cada um com o nome mais frequente do seu CNPJ."""
    # O mesmo CNPJ aparece com grafias diferentes (ex.: "TAM" e "LATAM Airlines Brasil");
    # o agrupamento é sempre pelo CNPJ, e o nome serve só para exibir.
    nomes = despesas.groupby("fornecedor_id")["fornecedor_nome"].agg(_nome_mais_frequente)
    soma = despesas.groupby("fornecedor_id")[VALOR].sum().sort_values(ascending=False).head(quantidade)
    return pd.DataFrame(
        {
            "fornecedor_id": soma.index,
            "nome": nomes.loc[soma.index].to_numpy(),
            "centavos": soma.to_numpy(),
            "participacao": soma.to_numpy() / despesas[VALOR].sum(),
        }
    )


def _nome_mais_frequente(nomes: pd.Series) -> str:
    # sort_index antes de idxmax: num empate, vence a ordem alfabética, e o resultado não
    # depende da ordem das linhas no snapshot.
    return str(nomes.value_counts().sort_index().idxmax())


def fornecedores_com_mais_de_um_nome(despesas: pd.DataFrame) -> int:
    """Quantos CNPJs aparecem com mais de uma grafia de nome (docs/problemas.md, item 12)."""
    return int((despesas.groupby("fornecedor_id")["fornecedor_nome"].nunique() > 1).sum())


def pela_raiz_do_cnpj(despesas: pd.DataFrame) -> pd.DataFrame:
    """As mesmas despesas, com o fornecedor PJ identificado pela raiz do CNPJ.

    Os 8 primeiros dígitos do CNPJ identificam a empresa; os 6 seguintes, a filial. Agrupar
    pela raiz junta as filiais e testa se a concentração depende de como contamos fornecedores.
    Pessoa física continua com o apelido `PF-n`.
    """
    pessoa_juridica = despesas["fornecedor_tipo"] == "PJ"
    raiz = despesas["fornecedor_id"].where(~pessoa_juridica, despesas["fornecedor_id"].str[:8])
    return despesas.assign(fornecedor_id=raiz)


@dataclass(frozen=True)
class FornecedoresDaCategoria:
    """Para quem vai o dinheiro de uma categoria, e quanto cada deputado depende de um fornecedor."""

    centavos: int
    fornecedores: int
    deputados: int
    maiores: pd.DataFrame  # como em `maiores_fornecedores`, com a participação na categoria
    deputados_com_fornecedor_dominante: int  # um único fornecedor com mais da metade do seu gasto
    deputados_com_um_so_fornecedor: int
    fornecedores_de_um_so_deputado: int
    fracao_valor_de_um_so_deputado: float  # parte do valor que vai a esses fornecedores

    @property
    def fracao_fornecedores_de_um_so_deputado(self) -> float:
        """Parte dos fornecedores da categoria que atende um só deputado."""
        return self.fornecedores_de_um_so_deputado / self.fornecedores


def fornecedores_da_categoria(
    despesas: pd.DataFrame, categoria: str, quantidade: int = 5
) -> FornecedoresDaCategoria:
    """Maiores fornecedores de uma categoria e a dependência de cada deputado em relação a eles."""
    dados = despesas[despesas["categoria"] == categoria]
    if dados.empty:
        raise ErroDados(f"nenhuma despesa na categoria {categoria!r}")
    # Valor de cada par deputado-fornecedor: a base das duas perguntas, a do lado do
    # deputado (depende de um fornecedor?) e a do lado do fornecedor (atende quantos?).
    por_par = dados.groupby(["id_deputado", "fornecedor_id"])[VALOR].sum()
    por_deputado = por_par.groupby(level="id_deputado")
    total_do_deputado = por_deputado.sum()
    # Com estornos, o total de um deputado pode ser zero ou negativo; a fração só faz
    # sentido com total positivo, e os outros não contam como dominados por ninguém.
    positivo = total_do_deputado > 0
    dominante = por_deputado.max()[positivo] / total_do_deputado[positivo] > FRACAO_DOMINANTE
    deputados_por_fornecedor = dados.groupby("fornecedor_id")["id_deputado"].nunique()
    exclusivos = deputados_por_fornecedor[deputados_por_fornecedor == 1].index
    return FornecedoresDaCategoria(
        centavos=int(dados[VALOR].sum()),
        fornecedores=len(deputados_por_fornecedor),
        deputados=len(total_do_deputado),
        maiores=maiores_fornecedores(dados, quantidade),
        deputados_com_fornecedor_dominante=int(dominante.sum()),
        deputados_com_um_so_fornecedor=int((por_deputado.size() == 1).sum()),
        fornecedores_de_um_so_deputado=len(exclusivos),
        fracao_valor_de_um_so_deputado=float(
            dados.loc[dados["fornecedor_id"].isin(exclusivos), VALOR].sum() / dados[VALOR].sum()
        ),
    )


@dataclass(frozen=True)
class RetratoFornecedores:
    """Capítulo 5: a concentração do valor em três recortes e os fornecedores da maior categoria."""

    todas: Concentracao
    sem_aereas: Concentracao
    pela_raiz: Concentracao  # filiais juntas pela raiz do CNPJ
    maiores: pd.DataFrame  # `maiores_fornecedores` + fracao_em_passagens_aereas de cada um
    maior_categoria: str
    na_maior_categoria: FornecedoresDaCategoria


def retrato_fornecedores(despesas: pd.DataFrame, quantidade: int = 5) -> RetratoFornecedores:
    """Reúne as contas do capítulo 5, para o notebook só formatar e explicar."""
    aerea = eh_passagem_aerea(despesas)
    maiores = maiores_fornecedores(despesas, quantidade)
    em_aereas = despesas[aerea].groupby("fornecedor_id")[VALOR].sum()
    maiores["fracao_em_passagens_aereas"] = (
        em_aereas.reindex(maiores["fornecedor_id"], fill_value=0).to_numpy() / maiores["centavos"]
    )
    maior_categoria = str(despesas.groupby("categoria")[VALOR].sum().idxmax())
    return RetratoFornecedores(
        todas=concentracao(despesas),
        sem_aereas=concentracao(despesas[~aerea]),
        pela_raiz=concentracao(pela_raiz_do_cnpj(despesas)),
        maiores=maiores,
        maior_categoria=maior_categoria,
        na_maior_categoria=fornecedores_da_categoria(despesas, maior_categoria),
    )


@dataclass(frozen=True)
class UsoDoTeto:
    """Total do ano de cada deputado em relação a 12 vezes o teto-base mensal da UF dele.

    Teto-base é o valor do anexo do Ato, sem os adicionais por cargo: a comparação é uma
    aproximação do uso da cota, não a medida do limite de cada deputado.
    """

    # id_deputado, uf, centavos, centavos_sem_aereas, teto_anual_centavos, fracao, fracao_sem_aereas
    por_deputado: pd.DataFrame
    deputados_com_despesa: int
    fora_por_meses: int  # com despesa em menos de 12 meses: mandato provavelmente parcial

    def acima_do_teto(self, coluna: str = "fracao") -> int:
        """Quantos deputados passam de 100% do teto-base anual, com todas as despesas ou sem as aéreas."""
        return int((self.por_deputado[coluna] > 1).sum())


def ler_tetos(caminho: Path) -> pd.DataFrame:
    """Teto mensal da cota por UF, transcrito do anexo do Ato da Mesa nº 43/2009.

    Devolve as colunas `uf` e `teto_mensal_centavos`. Levanta ErroDados se o arquivo não
    tiver exatamente um teto positivo para cada uma das 27 UFs: um estado faltando faria os
    deputados dele sumirem da comparação sem aviso.
    """
    tabela = pd.read_csv(caminho, dtype={"uf": "str", "teto_mensal_centavos": "int64"})
    if (
        len(tabela) != UNIDADES_DA_FEDERACAO
        or tabela["uf"].duplicated().any()
        or (tabela["teto_mensal_centavos"] <= 0).any()
    ):
        raise ErroDados(f"{caminho} precisa de um teto positivo para cada uma das 27 UFs")
    return tabela[["uf", "teto_mensal_centavos"]]


def uso_do_teto(despesas: pd.DataFrame, tetos: pd.DataFrame) -> UsoDoTeto:
    """Compara o total do ano de cada deputado com 12 vezes o teto mensal da sua UF.

    O saldo não usado se acumula ao longo do ano (art. 13 do Ato), então a comparação justa
    é a anual. Só entram deputados com despesa nos 12 meses: o snapshot não tem as datas de
    exercício, e um mandato parcial teria um teto proporcional (art. 12) que não sabemos
    calcular. A coluna sem passagens aéreas é uma análise de sensibilidade: parte dos
    trechos aéreos fica fora da cota (art. 2º, § 3º), e a API não diz quais.
    """
    meses = despesas.groupby("id_deputado")["mes"].nunique()
    ano_inteiro = despesas[despesas["id_deputado"].isin(meses[meses == MESES_NO_ANO].index)]
    chave = ["id_deputado", "uf"]
    total = ano_inteiro.groupby(chave)[VALOR].sum().rename("centavos")
    sem_aereas = (
        ano_inteiro[~eh_passagem_aerea(ano_inteiro)].groupby(chave)[VALOR].sum().rename("centavos_sem_aereas")
    )
    tabela = pd.concat([total, sem_aereas], axis=1).fillna(0).astype("int64").reset_index()
    tabela = tabela.merge(tetos, on="uf", how="left", validate="many_to_one")
    if tabela["teto_mensal_centavos"].isna().any():
        raise ErroDados("há deputado de uma UF sem teto no arquivo de referência")
    tabela["teto_anual_centavos"] = MESES_NO_ANO * tabela.pop("teto_mensal_centavos").astype("int64")
    tabela["fracao"] = tabela["centavos"] / tabela["teto_anual_centavos"]
    tabela["fracao_sem_aereas"] = tabela["centavos_sem_aereas"] / tabela["teto_anual_centavos"]
    return UsoDoTeto(tabela, deputados_com_despesa=len(meses), fora_por_meses=int((meses < MESES_NO_ANO).sum()))
