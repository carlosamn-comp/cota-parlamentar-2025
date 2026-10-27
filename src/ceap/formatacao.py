"""Números e nomes em português, na forma em que aparecem no notebook e nas figuras.

As contas do projeto trabalham sempre com centavos inteiros e com o nome oficial das
categorias. Este módulo é o único lugar que transforma esses valores em texto: R$ com ponto
de milhar e vírgula decimal, percentuais, meses por extenso e nomes de categoria legíveis.

Não depende de nenhum outro módulo do pacote, e qualquer etapa pode usá-lo. Separar a
apresentação das contas evita que uma regra de exibição (arredondar, abreviar um nome)
acabe mudando um número da análise.
"""

from __future__ import annotations

import re
from collections.abc import Iterable

MESES = ("jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez")
MESES_EXTENSO = ("janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
                 "setembro", "outubro", "novembro", "dezembro")

# Depois de passar o nome oficial para minúsculas, estas palavras voltam à grafia certa.
# A troca é só de palavra inteira, para "rpa" nunca mexer no meio de outra palavra.
_SIGLAS = {"sigepa": "SIGEPA", "rpa": "RPA", "distrito federal": "Distrito Federal"}
# Nomes de exibição escolhidos à mão. O dataset mantém sempre o nome oficial.
_NOMES_EXIBICAO = {"COMBUSTÍVEIS E LUBRIFICANTES.": "Combustível"}


def nome_curto(categoria: str) -> str:
    """Nome de categoria legível, a partir do nome oficial em caixa alta.

    Passa para minúsculas, tira o ponto final, corrige o espaço antes da vírgula e devolve
    a grafia das siglas: "PASSAGEM AÉREA - SIGEPA" vira "Passagem aérea - SIGEPA".
    """
    if categoria in _NOMES_EXIBICAO:
        return _NOMES_EXIBICAO[categoria]
    texto = re.sub(r"\s*,\s*", ", ", categoria).strip().rstrip(".").lower()
    for minusculo, correto in _SIGLAS.items():
        texto = re.sub(rf"\b{minusculo}\b", correto, texto)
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


def formatar_reais(centavos: int, compacto: bool = False) -> str:
    """Valor em reais no formato brasileiro: R$ 1.234,56 ou, compacto, R$ 1,2 mi.

    O formato completo é exato, feito só com inteiros. O compacto arredonda para uma casa
    e serve para títulos e rótulos, onde o valor exato atrapalharia a leitura.
    """
    sinal = "-" if centavos < 0 else ""
    if compacto:
        reais = abs(centavos) / 100
        if round(reais) < 1000:
            return f"{sinal}R$ {formatar_numero(reais, 0)}"
        # A menor unidade em que o valor, já arredondado, fica abaixo de 1.000: assim
        # R$ 999.970 vira "R$ 1 mi", e não "R$ 1.000 mil".
        for limite, sufixo in ((1e3, "mil"), (1e6, "mi"), (1e9, "bi")):
            valor = round(reais / limite, 1)
            if valor < 1000 or sufixo == "bi":
                break
        casas = 0 if valor.is_integer() else 1  # "R$ 130 mil", não "R$ 130,0 mil"
        return f"{sinal}R$ {formatar_numero(valor, casas)} {sufixo}"
    inteiro, resto = divmod(abs(int(centavos)), 100)  # exato: sem float
    return f"{sinal}R$ {inteiro:,}".replace(",", ".") + f",{resto:02d}"


def formatar_inteiro(numero: int) -> str:
    """Inteiro com ponto de milhar: 226.673."""
    return f"{int(numero):,}".replace(",", ".")


def formatar_percentual(fracao: float, casas: int = 1) -> str:
    """Fração como percentual brasileiro: 0,3894 vira 38,9%."""
    return f"{formatar_numero(fracao * 100, casas)}%"


def formatar_numero(numero: float, casas: int = 1) -> str:
    """Número com vírgula decimal e ponto de milhar: 2,1 ou 1.234,5."""
    # O Python formata no padrão americano (1,234.5); a troca passa por "_" para a vírgula
    # e o ponto não se confundirem no meio da substituição.
    texto = f"{numero:,.{casas}f}"
    return texto.replace(",", "_").replace(".", ",").replace("_", ".")
