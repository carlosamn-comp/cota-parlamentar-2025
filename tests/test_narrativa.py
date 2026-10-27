"""Frases que dependem da conferência: cada caso que os dados podem produzir tem um texto certo."""

import pandas as pd
import pytest

from ceap.conferencia import confiabilidade
from ceap.narrativa import (
    achado_fontes,
    conferencia_explicada,
    decisao_linhas_identicas,
    frase_mensal,
    limitacao_fontes,
    periodo,
)
from ceap.preparacao import RelatorioPreparacao

SIGEPA = "PASSAGEM AÉREA - SIGEPA"
TELEFONIA = "TELEFONIA"
AUXILIO = "COMPLEMENTAÇÃO DO AUXÍLIO-MORADIA"
ANO_INTEIRO = [(SIGEPA, mes, 10000) for mes in range(1, 13)] + [(TELEFONIA, mes, 500) for mes in range(1, 13)]


def fontes(api, arquivo):
    colunas = ["categoria", "mes", "valor_liquido_centavos"]
    return confiabilidade(pd.DataFrame(api, columns=colunas), pd.DataFrame(arquivo, columns=colunas))


def relatorio(identicas_por_mes, categorias=(SIGEPA,)):
    """Um relatório da preparação em que só as linhas idênticas importam."""
    return RelatorioPreparacao(
        registros_brutos=0, soma_bruta_centavos=0, valores_monetarios=0, valores_que_o_float_erraria=0,
        linhas_identicas_mantidas=sum(identicas_por_mes.values()), soma_linhas_identicas_centavos=0,
        categorias_das_linhas_identicas=categorias, linhas_identicas_por_mes=identicas_por_mes,
        registros_finais=0, soma_final_centavos=0, glosa_ausente=0,
        liquido_diferente_de_documento_menos_glosa=0, lancamentos_pessoa_fisica=0,
        fornecedores_pessoa_fisica=0, categorias_fora_da_tabela=(),
    )


def test_fontes_que_batem_viram_texto_de_concordancia():
    # Uma coleta nova em que as fontes passam a concordar não pode quebrar nem manter a história antiga.
    iguais = fontes(ANO_INTEIRO, ANO_INTEIRO)
    assert iguais.divergentes == []
    assert frase_mensal(iguais, SIGEPA) == "Em passagem aérea - SIGEPA, as fontes batem mês a mês."
    assert "batem em número de linhas e soma nas 2 categorias" in conferencia_explicada(iguais)
    assert "a escolha não muda os números" in conferencia_explicada(iguais)
    assert achado_fontes(iguais).startswith("**As duas fontes oficiais batem nas 2 categorias,**")
    assert "batem em todas as categorias" in limitacao_fontes(iguais)


def test_fonte_que_para_de_publicar_num_mes():
    arquivo = [linha for linha in ANO_INTEIRO if linha[0] != SIGEPA or linha[1] <= 7]  # SIGEPA para em julho
    parou = fontes(ANO_INTEIRO, arquivo)
    assert frase_mensal(parou, SIGEPA) == (
        "Em passagem aérea - SIGEPA, as fontes batem mês a mês de janeiro a julho; de agosto a dezembro, "
        "o arquivo tem 0 linhas e a API, 5: R$ 500 a mais na API."
    )
    assert "toda a diferença de agosto a dezembro (41,7% do valor da categoria na API)" in achado_fontes(parou)
    assert achado_fontes(parou).startswith("**As duas fontes oficiais divergem em 1 das 2 categorias:**")


def test_divergencia_espalhada_e_categoria_que_so_uma_fonte_tem():
    arquivo = [(c, m, v - 100 if (c, m) == (TELEFONIA, 3) else v) for c, m, v in ANO_INTEIRO] + [(AUXILIO, 1, -5000)]
    espalhada = fontes(ANO_INTEIRO, arquivo)
    assert espalhada.divergentes == [AUXILIO, TELEFONIA]  # da maior diferença para a menor
    assert frase_mensal(espalhada, TELEFONIA) == (
        "Em telefonia, as fontes divergem em 1 dos 12 meses; no ano, a API tem R$ 1 a mais que o arquivo."
    )
    assert frase_mensal(espalhada, AUXILIO) == (
        "Em complementação do auxílio-moradia, só o arquivo tem lançamentos (-R$ 50)."
    )
    texto = conferencia_explicada(espalhada)
    assert "A origem das diferenças não foi confirmada" in texto
    assert "subestimad" not in texto  # a diferença entre fontes não diz qual total é o real
    assert limitacao_fontes(espalhada).startswith("- **Duas fontes que não batem em 2 categorias:**")


def test_linhas_identicas_separam_o_conferido_do_que_nao_pode_ser():
    arquivo = [linha for linha in ANO_INTEIRO if linha[0] != SIGEPA or linha[1] <= 7]
    parou = fontes(ANO_INTEIRO, arquivo)
    texto = decisao_linhas_identicas(relatorio({2: 3, 9: 2}), parou)
    assert "5 linhas iguais a outra em todos os campos, todas de passagens aéreas" in texto
    assert "3 delas são de meses em que o arquivo bate com a API nessa categoria (em fevereiro)" in texto
    assert "As outras 2 são de meses em que o arquivo não tem os mesmos lançamentos" in texto
    assert decisao_linhas_identicas(relatorio({}), parou).startswith("> **Linhas idênticas:** nenhuma")


@pytest.mark.parametrize(
    "meses, esperado",
    [([1, 2, 3], "de janeiro a março"), ([5], "em maio"), ([1, 3], "em janeiro e março"), ([], "")],
)
def test_periodo_em_texto(meses, esperado):
    assert periodo(meses) == esperado
