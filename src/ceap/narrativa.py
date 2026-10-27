"""Frases do notebook que dependem da conferência entre as fontes.

Recalcular os números a cada execução não basta: uma coleta nova pode tornar falsa a
história que os acompanha (por exemplo, se a API e o arquivo anual passarem a concordar).
Por isso cada frase aqui trata todos os casos que os dados podem produzir e tem teste para
cada um (tests/test_narrativa.py).
"""

from __future__ import annotations

from collections.abc import Iterable

from ceap.analise import MESES_DO_ANO, MESES_NO_ANO, PREFIXO_PASSAGEM_AEREA
from ceap.conferencia import Confiabilidade
from ceap.formatacao import (
    MESES_EXTENSO,
    formatar_inteiro,
    formatar_percentual,
    formatar_reais,
    juntar_em_frase,
    nome_curto,
    nome_em_frase,
)
from ceap.preparacao import RelatorioPreparacao

LIMITE_DA_CONFERENCIA = (
    "*Limite: a conferência compara número de linhas e soma, não cada lançamento, "
    "e a Câmara não informa qual fonte prevalece.*"
)


def periodo(meses: Iterable[int]) -> str:
    """Meses em texto: "de janeiro a julho" se forem seguidos; senão, "janeiro, março e maio"."""
    lista = sorted(meses)
    if not lista:
        return ""
    if len(lista) == 1:
        return f"em {MESES_EXTENSO[lista[0] - 1]}"
    if lista == list(range(lista[0], lista[-1] + 1)):
        return f"de {MESES_EXTENSO[lista[0] - 1]} a {MESES_EXTENSO[lista[-1] - 1]}"
    return "em " + juntar_em_frase(MESES_EXTENSO[m - 1] for m in lista)


def frase_mensal(fontes: Confiabilidade, categoria: str) -> str:
    """Uma frase sobre a categoria mês a mês, no caso em que ela estiver."""
    nome = _nome(categoria)
    api, arquivo = fontes.valores(categoria)
    so_numa = fontes.so_numa_fonte(categoria)
    if so_numa == "arquivo":
        return f"Em {nome}, só o arquivo tem lançamentos ({_reais(arquivo)})."
    if so_numa == "api":
        return f"Em {nome}, só a API tem lançamentos ({_reais(api)})."
    meses = fontes.meses_divergentes(categoria)
    if not meses:
        return f"Em {nome}, as fontes batem mês a mês."
    desde = fontes.divergencia_desde(categoria)
    if desde is not None:
        diferenca, linhas_api, linhas_arquivo = fontes.diferenca_desde(categoria, desde)
        return (
            f"Em {nome}, as fontes batem mês a mês {periodo(range(1, desde))}; "
            f"{periodo(_ate_dezembro(desde))}, o arquivo tem {formatar_inteiro(linhas_arquivo)} linhas e a API, "
            f"{formatar_inteiro(linhas_api)}: {_reais(abs(diferenca))} a {_mais_ou_menos(diferenca)} na API."
        )
    quando = "em todos os meses" if len(meses) == MESES_NO_ANO else f"em {len(meses)} dos 12 meses"
    return (
        f"Em {nome}, as fontes divergem {quando}; no ano, a API tem {_reais(abs(api - arquivo))} "
        f"a {_mais_ou_menos(api - arquivo)} que o arquivo."
    )


def conferencia_explicada(fontes: Confiabilidade) -> str:
    """O parágrafo "o que a conferência mostra" e a consequência para a análise."""
    total_api, total_arquivo = (int(fontes.por_categoria[c].sum()) for c in ("centavos_api", "centavos_arquivo"))
    if not fontes.divergentes:
        return (
            f"**O que a conferência mostra.** As duas fontes batem em número de linhas e soma nas "
            f"{len(fontes.por_categoria)} categorias e em todos os meses.\n\n"
            "**Consequência para a análise:** os capítulos seguintes usam a API, que é a fonte do desafio; "
            "como as fontes batem nos agregados, a escolha não muda os números."
        )
    frases = " ".join(frase_mensal(fontes, c) for c in fontes.divergentes)
    diferencas = "; ".join(_diferenca_em_frase(fontes, c) for c in fontes.divergentes)
    return (
        f"**O que a conferência mostra.** {frases} No total, o arquivo anual soma {_reais(total_arquivo)} "
        f"e a API, {_reais(total_api)}.\n\n"
        "**Consequência para a análise:** os capítulos seguintes usam a API, que é a fonte do desafio. "
        f"Nas categorias em que as fontes divergem, os números da análise são os da API: {diferencas}. "
        "A origem das diferenças não foi confirmada, e nenhuma das duas fontes é tratada como a correta."
    )


def achado_fontes(fontes: Confiabilidade) -> str:
    """O achado do resumo sobre as fontes (capítulo 2), sem o número do item."""
    total = len(fontes.por_categoria)
    if not fontes.divergentes:
        return (
            f"**As duas fontes oficiais batem nas {total} categorias,** em número de linhas e soma. "
            f"{LIMITE_DA_CONFERENCIA} (cap. 2)"
        )
    partes = "; ".join(_diferenca_em_frase(fontes, c, detalhe=True) for c in fontes.divergentes)
    return (
        f"**As duas fontes oficiais divergem em {len(fontes.divergentes)} das {total} categorias:** {partes}. "
        f"{LIMITE_DA_CONFERENCIA} (cap. 2)"
    )


def limitacao_fontes(fontes: Confiabilidade) -> str:
    """O item das limitações (capítulo 7) sobre as duas fontes."""
    if not fontes.divergentes:
        return (
            "- **Duas fontes:** a API e o arquivo anual batem em todas as categorias, "
            "em número de linhas e soma (capítulo 2)."
        )
    nomes = juntar_em_frase(_nome(c) for c in fontes.divergentes)
    return f"- **Duas fontes que não batem em {len(fontes.divergentes)} categorias:** {nomes} (capítulo 2)."


def decisao_linhas_identicas(relatorio: RelatorioPreparacao, fontes: Confiabilidade) -> str:
    """A caixa de decisão sobre as linhas idênticas, separando o que foi conferido do que não pôde ser."""
    total = relatorio.linhas_identicas_mantidas
    if total == 0:
        return "> **Linhas idênticas:** nenhuma linha da API é igual a outra em todos os campos."
    categorias = relatorio.categorias_das_linhas_identicas
    aereas = all(PREFIXO_PASSAGEM_AEREA in c for c in categorias)
    texto = (
        f"> **Decisão: manter as linhas idênticas.** A API traz {total} linhas iguais a outra em todos os campos"
        f"{', todas de passagens aéreas' if aereas else ''}. Passageiro e trecho, que distinguem dois bilhetes, "
        "só existem no arquivo anual."
    )
    if len(categorias) == 1 and fontes.so_numa_fonte(categorias[0]) is None:
        meses_que_batem = set(MESES_DO_ANO) - set(fontes.meses_divergentes(categorias[0]))
        por_mes = relatorio.linhas_identicas_por_mes
        conferidas = sum(n for mes, n in por_mes.items() if mes in meses_que_batem)
        if conferidas:
            meses = [mes for mes in por_mes if mes in meses_que_batem]
            texto += (
                f" {conferidas} delas são de meses em que o arquivo bate com a API nessa categoria "
                f"({periodo(meses)}); lá, as linhas equivalentes têm passageiro ou trecho diferentes: são "
                "bilhetes distintos (`docs/problemas.md`, item 10)."
            )
        if total - conferidas:
            texto += (
                f" As outras {total - conferidas} são de meses em que o arquivo não tem os mesmos lançamentos e "
                "não podem ser conferidas; ficam pela mesma regra, como hipótese."
            )
    return texto + " Nenhuma linha é removida."


def _ate_dezembro(desde: int) -> range:
    """Os meses de `desde` até dezembro, inclusive."""
    return range(desde, MESES_NO_ANO + 1)


def _nome(categoria: str) -> str:
    """Nome oficial da categoria, na forma usada no meio de uma frase."""
    return nome_em_frase(nome_curto(categoria))


def _reais(centavos: int) -> str:
    """Valor no formato compacto (R$ 1,2 mi), o usado em todo o texto corrido."""
    return formatar_reais(int(centavos), compacto=True)


def _mais_ou_menos(diferenca: int) -> str:
    """"mais" ou "menos", conforme o sinal de API menos arquivo."""
    return "mais" if diferenca > 0 else "menos"


def _diferenca_em_frase(fontes: Confiabilidade, categoria: str, detalhe: bool = False) -> str:
    """'em X, a API tem R$ y a mais que o arquivo', no formato certo para cada caso."""
    nome = _nome(categoria)
    api, arquivo = fontes.valores(categoria)
    so_numa = fontes.so_numa_fonte(categoria)
    if so_numa == "arquivo":
        return f"em {nome}, só o arquivo tem lançamentos ({_reais(arquivo)})"
    if so_numa == "api":
        return f"em {nome}, só a API tem lançamentos ({_reais(api)})"
    diferenca = api - arquivo
    frase = f"em {nome}, a API tem {_reais(abs(diferenca))} a {_mais_ou_menos(diferenca)} que o arquivo"
    desde = fontes.divergencia_desde(categoria)
    if detalhe and desde is not None and api:
        frase += (
            f", toda a diferença {periodo(_ate_dezembro(desde))} "
            f"({formatar_percentual(abs(diferenca) / api)} do valor da categoria na API)"
        )
    return frase
