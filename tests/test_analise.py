"""Agregações das figuras: as somas fecham com o total, e a formatação não perde centavo."""

import matplotlib

matplotlib.use("Agg")  # sem janela: os testes só desenham em memória

import pandas as pd
import pytest

from ceap import figuras
from ceap.analise import (
    concentracao,
    formatar_inteiro,
    formatar_numero,
    formatar_percentual,
    formatar_reais,
    fornecedores_com_mais_de_um_nome,
    juntar_em_frase,
    maiores_fornecedores,
    nome_curto,
    nome_em_frase,
    por_categoria,
    por_deputado_mes,
    por_mes,
)


def despesas(*linhas):
    """Linhas (categoria, mes, fornecedor, id_deputado, centavos)."""
    return pd.DataFrame(
        linhas, columns=["categoria", "mes", "fornecedor_id", "id_deputado", "valor_liquido_centavos"]
    )


EXEMPLO = despesas(
    ("A", 1, "f1", 1, 9000),
    ("A", 2, "f1", 2, 500),
    ("B", 2, "f2", 1, 400),
    ("C", 3, "f3", 1, 50),
    ("D", 3, "f4", 2, 50),
)


def test_categorias_somam_o_total_e_as_pequenas_viram_outras():
    tabela = por_categoria(EXEMPLO, limite=0.01)
    assert tabela["centavos"].sum() == EXEMPLO["valor_liquido_centavos"].sum()
    assert tabela["participacao"].sum() == pytest.approx(1)
    assert list(tabela["categoria"]) == ["A", "B", "Outras (2 categorias)"]


def test_meses_ausentes_aparecem_com_zero_e_a_soma_fecha():
    tabela = por_mes(EXEMPLO)
    assert list(tabela["mes"]) == list(range(1, 13))
    assert tabela.loc[tabela["mes"] == 12, "centavos"].item() == 0
    assert tabela["centavos"].sum() == EXEMPLO["valor_liquido_centavos"].sum()
    assert tabela["nome"].iloc[0] == "jan"


def test_curva_de_concentracao_vai_de_0_a_100_e_deixa_saldo_negativo_de_fora():
    dados = pd.concat([EXEMPLO, despesas(("E", 4, "estorno", 1, -70))], ignore_index=True)
    resultado = concentracao(dados)
    assert (resultado.curva.iloc[0].tolist(), resultado.curva.iloc[-1].tolist()) == ([0, 0], [1, 1])
    assert resultado.curva["fracao_valor"].is_monotonic_increasing
    assert (resultado.fora_da_curva, resultado.saldo_fora_da_curva_centavos) == (1, -70)
    assert resultado.fornecedores_para(0.8) == 1  # f1 sozinho tem 9.500 de 10.000


def test_maiores_fornecedores_agrupam_pelo_cnpj_e_usam_o_nome_mais_frequente():
    dados = pd.DataFrame(
        {
            "fornecedor_id": ["x", "x", "x", "y"],
            "fornecedor_nome": ["TAM", "LATAM", "LATAM", "OUTRA"],
            "valor_liquido_centavos": [100, 200, 300, 50],
        }
    )
    tabela = maiores_fornecedores(dados, quantidade=1)
    assert tabela.iloc[0][["fornecedor_id", "nome", "centavos"]].tolist() == ["x", "LATAM", 600]
    assert tabela.iloc[0]["participacao"] == pytest.approx(600 / 650)
    assert fornecedores_com_mais_de_um_nome(dados) == 1


def test_valor_por_deputado_mes_conta_so_meses_com_despesa():
    serie = por_deputado_mes(EXEMPLO)
    assert serie.loc[(1, 2)] == 400
    assert len(serie) == 5  # (1, jan), (1, fev), (1, mar), (2, fev), (2, mar)
    assert serie.sum() == EXEMPLO["valor_liquido_centavos"].sum()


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


def test_as_quatro_figuras_sao_desenhadas_sem_erro():
    figuras.aplicar_estilo()
    textos = ("título", "subtítulo", "rodapé")
    desenhadas = [
        figuras.figura_categorias(por_categoria(EXEMPLO), *textos, destaque=["A"]),
        figuras.figura_mensal(por_mes(EXEMPLO), *textos),
        figuras.figura_concentracao({"todos": concentracao(EXEMPLO)}, *textos),
        figuras.figura_distribuicao(por_deputado_mes(EXEMPLO), *textos),
    ]
    assert all(len(f.axes) == 1 for f in desenhadas)
    for figura in desenhadas:
        figuras.plt.close(figura)
