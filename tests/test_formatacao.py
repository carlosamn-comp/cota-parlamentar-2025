"""Formatação em português: reais sem perder centavo, percentuais, listas e nomes de categoria."""

import pytest

from ceap.formatacao import (
    formatar_inteiro,
    formatar_numero,
    formatar_percentual,
    formatar_reais,
    juntar_em_frase,
    nome_curto,
    nome_em_frase,
)


@pytest.mark.parametrize(
    "centavos, compacto, esperado",
    [
        (26163348974, False, "R$ 261.633.489,74"),
        (-181199318, False, "-R$ 1.811.993,18"),
        (5, False, "R$ 0,05"),
        (26163348974, True, "R$ 261,6 mi"),
        (4232300, True, "R$ 42,3 mil"),
        (13000000, True, "R$ 130 mil"),
        (99900, True, "R$ 999"),
        (99960, True, "R$ 1 mil"),  # R$ 999,60 arredonda para mil: sobe de unidade
        (99997000, True, "R$ 1 mi"),  # e não "R$ 1.000 mil"
    ],
)
def test_formata_reais_no_padrao_brasileiro(centavos, compacto, esperado):
    assert formatar_reais(centavos, compacto=compacto) == esperado


def test_formata_percentual_e_inteiro_no_padrao_brasileiro():
    assert formatar_percentual(0.3894) == "38,9%"
    assert formatar_inteiro(226673) == "226.673"
    assert formatar_numero(2.098, 1) == "2,1"
    assert nome_em_frase("Passagem aérea - SIGEPA") == "passagem aérea - SIGEPA"


@pytest.mark.parametrize(
    "itens, esperado", [([], ""), (["a"], "a"), (["a", "b"], "a e b"), (["a", "b", "c"], "a, b e c")]
)
def test_junta_lista_em_frase_com_e_antes_do_ultimo(itens, esperado):
    assert juntar_em_frase(itens) == esperado


def test_nome_curto_mantem_siglas_e_corrige_a_virgula():
    assert nome_curto("PASSAGEM AÉREA - SIGEPA") == "Passagem aérea - SIGEPA"
    assert nome_curto("COMBUSTÍVEIS E LUBRIFICANTES.") == "Combustível"
    assert nome_curto("HOSPEDAGEM ,EXCETO DO PARLAMENTAR NO DISTRITO FEDERAL.") == (
        "Hospedagem, exceto do parlamentar no Distrito Federal"
    )
