"""Agregações das figuras: as somas fecham com o total, e a formatação não perde centavo."""

import matplotlib

matplotlib.use("Agg")  # sem janela: os testes só desenham em memória

import pandas as pd
import pytest

from ceap import figuras
from ceap.analise import (
    concentracao,
    estornos,
    formatar_inteiro,
    formatar_numero,
    formatar_percentual,
    formatar_reais,
    fornecedores_com_mais_de_um_nome,
    fornecedores_da_categoria,
    juntar_em_frase,
    ler_tetos,
    maiores_fornecedores,
    menor_mes,
    nome_curto,
    nome_em_frase,
    pela_raiz_do_cnpj,
    por_categoria,
    por_mes,
    retrato_fornecedores,
    uso_do_teto,
)
from ceap.erros import ErroDados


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


def test_raiz_do_cnpj_junta_filiais_e_mantem_pessoa_fisica():
    dados = pd.DataFrame(
        {
            "fornecedor_id": ["11222333000144", "11222333000225", "99888777000166", "PF-1"],
            "fornecedor_tipo": ["PJ", "PJ", "PJ", "PF"],
            "valor_liquido_centavos": [10, 20, 30, 40],
        }
    )
    assert list(pela_raiz_do_cnpj(dados)["fornecedor_id"]) == ["11222333", "11222333", "99888777", "PF-1"]
    assert dados["fornecedor_id"].iloc[0] == "11222333000144"  # não altera a tabela original


def test_fornecedores_da_categoria_medem_dependencia_de_cada_deputado():
    linhas = [
        ("X", 1, "f1", 1, 70), ("X", 1, "f2", 1, 30),  # deputado 1: f1 com 70%
        ("X", 1, "f3", 2, 100),  # deputado 2: um só fornecedor
        ("X", 1, "f1", 3, 50), ("X", 1, "f4", 3, 50),  # deputado 3: ninguém passa da metade
        ("Y", 1, "f9", 3, 1000),  # outra categoria: não entra
    ]
    dados = despesas(*linhas).assign(fornecedor_nome=lambda d: d["fornecedor_id"].str.upper())
    resultado = fornecedores_da_categoria(dados, "X", quantidade=1)
    assert (resultado.centavos, resultado.fornecedores, resultado.deputados) == (300, 4, 3)
    assert resultado.maiores.iloc[0][["nome", "centavos"]].tolist() == ["F1", 120]
    assert resultado.maiores.iloc[0]["participacao"] == pytest.approx(0.4)
    assert (resultado.deputados_com_fornecedor_dominante, resultado.deputados_com_um_so_fornecedor) == (2, 1)
    assert resultado.fornecedores_de_um_so_deputado == 3  # f2, f3 e f4; f1 atende dois
    assert resultado.fracao_valor_de_um_so_deputado == pytest.approx(180 / 300)
    with pytest.raises(ErroDados, match="nenhuma despesa"):
        fornecedores_da_categoria(dados, "Z")


def test_estornos_medem_quanto_a_categoria_inflaria_sem_os_negativos():
    dados = despesas(("A", 1, "f", 1, 1000), ("A", 2, "f", 1, -200), ("B", 1, "g", 2, -50), ("B", 1, "g", 2, 500))
    resultado = estornos(dados, "A")
    assert (resultado.lancamentos, resultado.centavos, resultado.centavos_na_categoria) == (2, -250, -200)
    assert resultado.fracao_na_categoria == pytest.approx(0.8)
    assert resultado.inflacao_sem_negativos == pytest.approx(200 / 800)  # 1.000 contra 800 líquidos


def test_menor_mes_compara_com_a_media_dos_outros_e_abre_por_categoria():
    linhas = [("A", mes, "f", 1, 100) for mes in range(1, 13)] + [("B", mes, "g", 2, 50) for mes in range(2, 13)]
    resultado = menor_mes(despesas(*linhas))
    assert (resultado.mes, resultado.nome, resultado.centavos) == (1, "janeiro", 100)
    assert resultado.queda == pytest.approx(1 - 100 / 150)
    assert resultado.variacao_por_categoria.index[0] == "B"  # a queda vem de B, que falta em janeiro
    assert resultado.variacao_por_categoria["A"] == 0
    assert (resultado.deputados_por_mes[1], resultado.deputados_por_mes[2]) == (1, 2)


def test_retrato_dos_fornecedores_junta_os_recortes_do_capitulo():
    linhas = [
        ("PASSAGEM AÉREA - SIGEPA", 1, "11222333000144", 1, 900),
        ("DIVULGAÇÃO", 1, "11222333000225", 1, 100),  # filial do mesmo grupo, fora das passagens
        ("DIVULGAÇÃO", 1, "99888777000166", 2, 1000),
    ]
    dados = despesas(*linhas).assign(fornecedor_tipo="PJ", fornecedor_nome=lambda d: d["fornecedor_id"])
    retrato = retrato_fornecedores(dados, quantidade=2)
    assert (retrato.todas.fornecedores, retrato.sem_aereas.fornecedores, retrato.pela_raiz.fornecedores) == (3, 2, 2)
    assert retrato.maior_categoria == "DIVULGAÇÃO"
    assert retrato.na_maior_categoria.centavos == 1100
    assert retrato.maiores.set_index("fornecedor_id")["fracao_em_passagens_aereas"].to_dict() == {
        "99888777000166": 0.0,
        "11222333000144": 1.0,
    }
    assert retrato.todas.fracao_para(0.5) == pytest.approx(1 / 3)


def escrever_tetos(pasta, linhas):
    caminho = pasta / "tetos.csv"
    texto = "uf,teto_mensal_centavos,fonte\n" + "".join(f"{uf},{teto},Ato\n" for uf, teto in linhas)
    caminho.write_text(texto, encoding="utf-8")
    return caminho


def test_le_os_27_tetos_e_recusa_arquivo_incompleto_ou_repetido(tmp_path):
    validos = [(f"U{i:02d}", 100_00 + i) for i in range(27)]
    tetos = ler_tetos(escrever_tetos(tmp_path, validos))
    assert list(tetos.columns) == ["uf", "teto_mensal_centavos"]
    assert tetos["teto_mensal_centavos"].iloc[1] == 10001
    for invalido in (validos[:26], [*validos[:26], validos[0]], [*validos[:26], ("U99", 0)]):
        with pytest.raises(ErroDados, match="27 UFs"):
            ler_tetos(escrever_tetos(tmp_path, invalido))


def test_uso_do_teto_compara_o_ano_com_12_tetos_e_so_conta_quem_teve_12_meses():
    tetos = pd.DataFrame({"uf": ["SP", "DF"], "teto_mensal_centavos": [1000, 500]})
    linhas = [("OUTRA", mes, "f", 1, 900) for mes in range(1, 13)]  # 10.800 de 12.000
    linhas += [("PASSAGEM AÉREA - SIGEPA", 1, "cia", 1, 2400)]  # leva o total a 110%
    linhas += [("OUTRA", 1, "f", 2, 99_999)]  # só 1 mês: fica de fora
    dados = despesas(*linhas).assign(uf=lambda d: d["id_deputado"].map({1: "SP", 2: "DF"}))
    resultado = uso_do_teto(dados, tetos)
    linha = resultado.por_deputado.set_index("id_deputado").loc[1]
    assert (linha["centavos"], linha["centavos_sem_aereas"], linha["teto_anual_centavos"]) == (13200, 10800, 12000)
    assert linha["fracao"] == pytest.approx(1.1)
    assert linha["fracao_sem_aereas"] == pytest.approx(0.9)
    assert (resultado.deputados_com_despesa, resultado.fora_por_meses) == (2, 1)
    assert (resultado.acima_do_teto(), resultado.acima_do_teto("fracao_sem_aereas")) == (1, 0)


def test_uso_do_teto_recusa_uf_sem_teto():
    dados = despesas(*[("OUTRA", mes, "f", 1, 1) for mes in range(1, 13)]).assign(uf="XX")
    with pytest.raises(ErroDados, match="sem teto"):
        uso_do_teto(dados, pd.DataFrame({"uf": ["SP"], "teto_mensal_centavos": [1]}))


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


def test_as_figuras_sao_desenhadas_sem_erro():
    figuras.aplicar_estilo()
    textos = ("título", "subtítulo", "rodapé")
    desenhadas = [
        figuras.figura_categorias(por_categoria(EXEMPLO), *textos, destaque=["A"]),
        figuras.figura_mensal(por_mes(EXEMPLO), *textos),
        figuras.figura_concentracao({"todos": concentracao(EXEMPLO)}, *textos),
        figuras.figura_concentracao({"todos": concentracao(EXEMPLO)}, *textos, ate=0.5),
        figuras.figura_uso_do_teto(
            {"a": pd.Series([0.3, 0.9, 1.05]), "b": pd.Series([0.5, 0.8, 1.2])}, *textos
        ),
    ]
    assert all(len(f.axes) == 1 for f in desenhadas)
    for figura in desenhadas:
        figuras.plt.close(figura)


def test_contas_sem_base_interrompem_em_vez_de_dividir_por_zero():
    so_positivos = despesas(("A", 1, "f", 1, 100))
    with pytest.raises(ErroDados, match="nada a medir"):
        estornos(so_positivos, "A")
    with pytest.raises(ErroDados, match="saldo positivo"):
        concentracao(despesas(("A", 1, "f", 1, -100)))


def test_figura_de_concentracao_aceita_no_maximo_duas_series():
    curva = concentracao(EXEMPLO)
    with pytest.raises(ValueError, match="duas cores"):
        figuras.figura_concentracao({"a": curva, "b": curva, "c": curva}, "t", "s", "r")
