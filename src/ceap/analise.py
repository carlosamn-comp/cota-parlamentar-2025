"""Agregações que alimentam as figuras e os números citados no notebook.

Tudo em centavos inteiros. A conversão para reais acontece só na formatação.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

import numpy as np
import pandas as pd

VALOR = "valor_liquido_centavos"
PREFIXO_PASSAGEM_AEREA = "PASSAGEM AÉREA"
# Regra fixada antes de olhar os dados: categoria com menos de 1% do total vai para "Outras".
LIMITE_OUTRAS = 0.01
MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
MESES_EXTENSO = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
                 "setembro", "outubro", "novembro", "dezembro")
_SIGLAS = {"sigepa": "SIGEPA", "rpa": "RPA", "distrito federal": "Distrito Federal"}
# Nomes de exibição escolhidos à mão. O dataset mantém sempre o nome oficial.
_NOMES_EXIBICAO = {"COMBUSTÍVEIS E LUBRIFICANTES.": "Combustível"}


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
        return int((self.acumulado < fracao_valor).sum()) + 1


def nome_curto(categoria: str) -> str:
    """Nome de categoria legível: sem caixa alta, sem ponto final e com a vírgula no lugar."""
    if categoria in _NOMES_EXIBICAO:
        return _NOMES_EXIBICAO[categoria]
    texto = re.sub(r"\s*,\s*", ", ", categoria).strip().rstrip(".").lower()
    for minusculo, correto in _SIGLAS.items():
        texto = texto.replace(minusculo, correto)
    return texto[:1].upper() + texto[1:]


def nome_em_frase(nome: str) -> str:
    """Nome para o meio de uma frase: só a primeira letra muda, e as siglas ficam."""
    return nome[:1].lower() + nome[1:]


def juntar_em_frase(itens: Iterable[str]) -> str:
    """Lista para o meio de uma frase: "a", "a e b", "a, b e c"."""
    lista = list(itens)
    if len(lista) <= 1:
        return "".join(lista)
    return ", ".join(lista[:-1]) + " e " + lista[-1]


def eh_passagem_aerea(despesas: pd.DataFrame) -> pd.Series:
    return despesas["categoria"].str.startswith(PREFIXO_PASSAGEM_AEREA)


def por_categoria(despesas: pd.DataFrame, limite: float = LIMITE_OUTRAS) -> pd.DataFrame:
    """Valor e participação por categoria, com as menores agrupadas em "Outras"."""
    soma = despesas.groupby("categoria")[VALOR].sum()
    total = int(soma.sum())
    principais = soma[soma / total >= limite].sort_values(ascending=False)
    menores = soma[soma / total < limite]
    linhas = [(nome_curto(nome), int(valor)) for nome, valor in principais.items()]
    if len(menores):
        linhas.append((f"Outras ({len(menores)} categorias)", int(menores.sum())))
    tabela = pd.DataFrame(linhas, columns=["categoria", "centavos"])
    tabela["participacao"] = tabela["centavos"] / total
    return tabela


def por_mes(despesas: pd.DataFrame) -> pd.DataFrame:
    """Valor por mês de referência, com os 12 meses presentes."""
    soma = despesas.groupby("mes")[VALOR].sum().reindex(range(1, 13), fill_value=0)
    tabela = soma.rename_axis("mes").reset_index(name="centavos")
    tabela["nome"] = [MESES[mes - 1] for mes in tabela["mes"]]
    return tabela


def concentracao(despesas: pd.DataFrame) -> Concentracao:
    """Quanto do valor se concentra nos maiores fornecedores."""
    saldo = despesas.groupby("fornecedor_id")[VALOR].sum()
    # Um saldo zero ou negativo (estorno maior que a despesa) não tem lugar numa curva de
    # participação acumulada: fica de fora e é informado.
    positivos = saldo[saldo > 0].sort_values(ascending=False)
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
    nomes = despesas.groupby("fornecedor_id")["fornecedor_nome"].agg(
        lambda nomes: nomes.value_counts().sort_index().idxmax()
    )
    soma = despesas.groupby("fornecedor_id")[VALOR].sum().sort_values(ascending=False).head(quantidade)
    return pd.DataFrame(
        {
            "fornecedor_id": soma.index,
            "nome": nomes.loc[soma.index].to_numpy(),
            "centavos": soma.to_numpy(),
            "participacao": soma.to_numpy() / despesas[VALOR].sum(),
        }
    )


def fornecedores_com_mais_de_um_nome(despesas: pd.DataFrame) -> int:
    return int((despesas.groupby("fornecedor_id")["fornecedor_nome"].nunique() > 1).sum())


def por_deputado_mes(despesas: pd.DataFrame) -> pd.Series:
    """Valor de cada deputado em cada mês em que ele teve alguma despesa."""
    return despesas.groupby(["id_deputado", "mes"])[VALOR].sum()


def formatar_reais(centavos: int, compacto: bool = False) -> str:
    """Valor em reais no formato brasileiro: R$ 1.234,56 ou, compacto, R$ 1,2 mi."""
    sinal = "-" if centavos < 0 else ""
    if compacto:
        reais = abs(centavos) / 100
        for limite, sufixo in ((1e9, "bi"), (1e6, "mi"), (1e3, "mil")):
            if reais >= limite:
                valor = round(reais / limite, 1)
                casas = 0 if valor.is_integer() else 1  # "R$ 130 mil", não "R$ 130,0 mil"
                return f"{sinal}R$ {formatar_numero(valor, casas)} {sufixo}"
        return f"{sinal}R$ {formatar_numero(reais, 0)}"
    inteiro, resto = divmod(abs(int(centavos)), 100)  # exato: sem float
    return f"{sinal}R$ {inteiro:,}".replace(",", ".") + f",{resto:02d}"


def formatar_inteiro(numero: int) -> str:
    """Inteiro com ponto de milhar: 226.673."""
    return f"{int(numero):,}".replace(",", ".")


def formatar_percentual(fracao: float, casas: int = 1) -> str:
    return f"{formatar_numero(fracao * 100, casas)}%"


def formatar_numero(numero: float, casas: int = 1) -> str:
    """Número com vírgula decimal e ponto de milhar: 2,1 ou 1.234,5."""
    texto = f"{numero:,.{casas}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")
