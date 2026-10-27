"""Grupo 2 · Limpeza: não descarta lançamento legítimo e protege dados pessoais."""

import pytest
from snapshot_falso import gravar_snapshot, registro

from ceap.erros import ErroDados
from ceap.preparacao import NAO_INFORMADO, preparar


def test_linha_identica_e_mantida_e_contada(tmp_path):
    # Na API, dois bilhetes do mesmo localizador e preço para passageiros diferentes são
    # idênticos: passageiro e trecho só existem no arquivo anual.
    gravar_snapshot(tmp_path, {1: [registro(), registro(), registro(codDocumento="2", valorLiquido=7.0)]})
    despesas, relatorio = preparar(tmp_path)
    assert len(despesas) == 3
    assert (relatorio.linhas_identicas_mantidas, relatorio.soma_linhas_identicas_centavos) == (1, 10050)
    assert relatorio.categorias_das_linhas_identicas == ("COMBUSTÍVEIS E LUBRIFICANTES.",)
    assert relatorio.soma_final_centavos == relatorio.soma_bruta_centavos == 20800


def test_mesmo_codigo_de_documento_com_valores_diferentes_nao_e_identico(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro(valorLiquido=651.02), registro(valorLiquido=1484.98)]})
    despesas, relatorio = preparar(tmp_path)
    assert len(despesas) == 2
    assert relatorio.linhas_identicas_mantidas == 0


def test_linhas_que_diferem_so_em_coluna_retirada_nao_contam_como_identicas(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro(urlDocumento="a.pdf"), registro(urlDocumento="b.pdf")]})
    _, relatorio = preparar(tmp_path)
    assert relatorio.linhas_identicas_mantidas == 0


def test_cpf_de_pessoa_fisica_vira_apelido_estavel(tmp_path):
    gravar_snapshot(
        tmp_path,
        {1: [
            registro(cnpjCpfFornecedor="12345678901", nomeFornecedor="FULANO DE TAL"),
            registro(codDocumento="2", cnpjCpfFornecedor="12345678901", nomeFornecedor="FULANO DE TAL"),
            registro(codDocumento="3", cnpjCpfFornecedor="98765432100", nomeFornecedor="BELTRANA"),
        ]},
    )
    despesas, relatorio = preparar(tmp_path)
    assert list(despesas["fornecedor_id"]) == ["PF-1", "PF-1", "PF-2"]
    assert set(despesas["fornecedor_nome"]) == {"Pessoa física"}
    texto = despesas.astype(str).to_csv()
    assert "12345678901" not in texto and "FULANO" not in texto
    assert (relatorio.lancamentos_pessoa_fisica, relatorio.fornecedores_pessoa_fisica) == (3, 2)


def test_so_as_colunas_da_analise_sao_mantidas(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro()]})
    despesas, _ = preparar(tmp_path)
    for retirada in ("urlDocumento", "numDocumento", "codLote", "numRessarcimento", "cnpjCpfFornecedor"):
        assert retirada not in despesas.columns
    assert {"uf", "categoria", "mes", "fornecedor_id", "valor_liquido_centavos"} <= set(despesas.columns)


def test_fornecedor_sem_nome_vira_nao_informado(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro(nomeFornecedor="  ")]})
    despesas, _ = preparar(tmp_path)
    assert despesas.loc[0, "fornecedor_nome"] == NAO_INFORMADO


def test_documento_de_fornecedor_fora_do_formato_interrompe(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro(cnpjCpfFornecedor="123")]})
    with pytest.raises(ErroDados, match="cnpjCpfFornecedor"):
        preparar(tmp_path)


def test_uf_do_deputado_e_juntada(tmp_path):
    gravar_snapshot(tmp_path, {7: [registro()]}, deputados=[{"id": 7, "siglaUf": "AM"}])
    despesas, _ = preparar(tmp_path)
    assert despesas.loc[0, "uf"] == "AM"


def test_deputado_com_duas_ufs_interrompe(tmp_path):
    deputados = [{"id": 7, "siglaUf": "AM"}, {"id": 7, "siglaUf": "PA"}]
    gravar_snapshot(tmp_path, {7: [registro()]}, deputados=deputados)
    with pytest.raises(ErroDados, match="mais de uma UF"):
        preparar(tmp_path)


def test_despesa_de_deputado_fora_da_lista_interrompe(tmp_path):
    gravar_snapshot(tmp_path, {7: [registro()]}, deputados=[{"id": 8, "siglaUf": "AM"}])
    with pytest.raises(ErroDados, match="não está na lista"):
        preparar(tmp_path)


def test_categoria_fora_da_tabela_oficial_e_sinalizada(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro(), registro(codDocumento="2", tipoDespesa="CATEGORIA NOVA")]})
    despesas, relatorio = preparar(tmp_path)
    assert len(despesas) == 2  # sinaliza, mas não descarta
    assert relatorio.categorias_fora_da_tabela == ("CATEGORIA NOVA",)


def test_campo_obrigatorio_ausente_interrompe(tmp_path):
    incompleto = registro()
    del incompleto["valorGlosa"]
    gravar_snapshot(tmp_path, {1: [incompleto]})
    with pytest.raises(ErroDados, match="valorGlosa"):
        preparar(tmp_path)


def test_liquido_diferente_de_documento_menos_glosa_e_contado(tmp_path):
    estorno = registro(codDocumento="2", valorDocumento=61932.8, valorGlosa=10.0, valorLiquido=-61932.8)
    gravar_snapshot(tmp_path, {1: [registro(), estorno]})
    _, relatorio = preparar(tmp_path)
    assert relatorio.liquido_diferente_de_documento_menos_glosa == 1
