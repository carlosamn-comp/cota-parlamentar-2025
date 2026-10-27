"""Grupo 1 · Dinheiro e tipos: centavos exatos, negativos preservados, documentos como texto."""

from decimal import Decimal

import pytest
from snapshot_falso import gravar_snapshot, registro

from ceap.erros import ErroDados
from ceap.preparacao import centavos_exatos, para_centavos, preparar


@pytest.mark.parametrize(
    "valor, esperado",
    [
        (Decimal("2247.42"), 224742),
        (Decimal("0.29"), 29),  # com float: 0.29 * 100 = 28.999999999999996
        (Decimal("2293.43"), 229343),  # com float e int(): 229342
        (Decimal("2279.8"), 227980),  # com float e ceil(): 227981
        (Decimal("-571.83"), -57183),
        (150, 15000),  # número sem ponto no JSON chega como int
        (None, None),
    ],
)
def test_converte_para_centavos_sem_perder_centavo(valor, esperado):
    assert para_centavos(valor, "valor") == esperado


@pytest.mark.parametrize(
    "valor, trecho",
    [
        (Decimal("10.005"), "mais de 2 casas"),
        (Decimal("NaN"), "não é um número finito"),
        (Decimal("Infinity"), "não é um número finito"),
        (10.5, "não numérico"),  # float nunca deveria chegar aqui
        (True, "não numérico"),
        ("10.50", "não numérico"),
    ],
)
def test_valor_fora_do_esperado_interrompe(valor, trecho):
    with pytest.raises(ErroDados, match=trecho):
        centavos_exatos(valor, "valor")


def test_relatorio_conta_os_valores_que_o_float_converteria_errado(tmp_path):
    # 0.29 em float vale 0.28999...; int(0.29 * 100) dá 28, e não 29.
    gravar_snapshot(tmp_path, {1: [registro(valorDocumento=0.29, valorLiquido=0.29, valorGlosa=0.0)]})
    despesas, relatorio = preparar(tmp_path)
    assert (relatorio.valores_monetarios, relatorio.valores_que_o_float_erraria) == (3, 2)
    assert despesas["valor_liquido_centavos"].iloc[0] == 29


def test_valores_negativos_sao_mantidos_e_somados(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro(valorLiquido=100.5), registro(codDocumento="2", valorLiquido=-40.25)]})
    despesas, relatorio = preparar(tmp_path)
    assert sorted(despesas["valor_liquido_centavos"]) == [-4025, 10050]
    assert relatorio.soma_final_centavos == 6025


def test_cnpj_com_zero_a_esquerda_continua_texto(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro(cnpjCpfFornecedor="00530352000159")]})
    despesas, _ = preparar(tmp_path)
    assert despesas.loc[0, "fornecedor_id"] == "00530352000159"


def test_datas_viram_data_e_valores_viram_inteiros(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro(dataDocumento="2025-03-10T12:00:00")]})
    despesas, _ = preparar(tmp_path)
    assert str(despesas.loc[0, "data_documento"].date()) == "2025-03-10"
    assert str(despesas["valor_liquido_centavos"].dtype) == "int64"


def test_data_invalida_interrompe(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro(dataDocumento="10/03/2025")]})
    with pytest.raises(ErroDados, match="dataDocumento"):
        preparar(tmp_path)


def test_sem_valor_liquido_interrompe(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro(valorLiquido=None)]})
    with pytest.raises(ErroDados, match="sem valorLiquido"):
        preparar(tmp_path)


def test_glosa_ausente_vira_vazio_e_e_contada(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro(valorGlosa=None), registro(codDocumento="2")]})
    despesas, relatorio = preparar(tmp_path)
    assert despesas["valor_glosa_centavos"].isna().sum() == 1
    assert relatorio.glosa_ausente == 1


@pytest.mark.parametrize("mudanca", [{"ano": 2024}, {"mes": 13}])
def test_registro_fora_do_ano_ou_do_mes_interrompe(tmp_path, mudanca):
    gravar_snapshot(tmp_path, {1: [registro(**mudanca)]})
    with pytest.raises(ErroDados, match="fora de 2025"):
        preparar(tmp_path)
