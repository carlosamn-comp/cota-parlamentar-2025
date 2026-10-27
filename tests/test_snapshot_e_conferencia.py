"""Grupo 5 · Snapshot incompleto ou alterado interrompe; conferência entre API e arquivo anual."""

import hashlib

import pandas as pd
import pytest
from servidor_falso import zip_csv
from snapshot_falso import gravar_snapshot, registro

from ceap.conferencia import (
    carregar_arquivo_anual,
    conferir,
    confiabilidade,
    ler_arquivo_anual,
    partido_nas_fontes,
)
from ceap.erros import ErroDados
from ceap.preparacao import ler_snapshot


def test_snapshot_ausente_interrompe_com_instrucao(tmp_path):
    with pytest.raises(ErroDados, match="python -m ceap coletar"):
        ler_snapshot(tmp_path)


def test_arquivo_faltando_no_snapshot_interrompe(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro()]})
    (tmp_path / "tipos_despesa.jsonl.gz").unlink()
    with pytest.raises(ErroDados, match="snapshot incompleto"):
        ler_snapshot(tmp_path)


def test_arquivo_alterado_no_snapshot_interrompe(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro()]})
    caminho = tmp_path / "despesas_2025.jsonl.gz"
    caminho.write_bytes(caminho.read_bytes() + b"\0")
    with pytest.raises(ErroDados, match="hash"):
        ler_snapshot(tmp_path)


def test_contagem_diferente_do_manifesto_interrompe(tmp_path):
    gravar_snapshot(tmp_path, {1: [registro()]})
    manifesto = tmp_path / "manifesto_2025.json"
    alterado = manifesto.read_text(encoding="utf-8").replace('"registros": 1', '"registros": 2')
    manifesto.write_text(alterado, encoding="utf-8")
    with pytest.raises(ErroDados, match="manifesto anuncia 2"):
        ler_snapshot(tmp_path)


# Arquivo anual


def zip_com_linhas(linhas, cabecalho="ideCadastro;sgPartido;txtDescricao;numAno;numMes;vlrLiquido"):
    return zip_csv(cabecalho, [";".join(map(str, linha)) for linha in linhas])


def test_le_o_arquivo_anual_em_centavos_e_ignora_linhas_sem_deputado():
    conteudo = zip_com_linhas([(1, "PT", "TELEFONIA", 2025, 3, "1467"), ("", "", "TELEFONIA", 2025, 3, "9.99"),
                               (2, "PL", "TELEFONIA", 2025, 4, "-12.5")])
    arquivo = ler_arquivo_anual(conteudo, 2025)
    assert list(arquivo["id_deputado"]) == [1, 2]
    assert list(arquivo["partido"]) == ["PT", "PL"]
    assert list(arquivo["valor_liquido_centavos"]) == [146700, -1250]


@pytest.mark.parametrize(
    "valor, trecho", [("10.005", "mais de 2 casas"), ("1,5", "não numérico"), ("", "não numérico")]
)
def test_valor_invalido_no_arquivo_anual_interrompe(valor, trecho):
    with pytest.raises(ErroDados, match=trecho):
        ler_arquivo_anual(zip_com_linhas([(1, "PT", "TELEFONIA", 2025, 3, valor)]), 2025)


def test_arquivo_anual_sem_coluna_esperada_interrompe():
    conteudo = zip_com_linhas([(1, "X")], cabecalho="ideCadastro;txtDescricao")
    with pytest.raises(ErroDados, match="vlrLiquido"):
        ler_arquivo_anual(conteudo, 2025)


def test_arquivo_anual_com_hash_diferente_do_manifesto_interrompe(tmp_path):
    conteudo = zip_com_linhas([(1, "PT", "TELEFONIA", 2025, 3, "1.00")])
    (tmp_path / "externo").mkdir()
    (tmp_path / "externo" / "Ano-2025.csv.zip").write_bytes(conteudo)
    manifesto = {"parametros": {"ano": 2025},
                 "arquivo_anual": {"url": "https://x.invalid/cotas/Ano-2025.csv.zip", "sha256": "0" * 64}}
    with pytest.raises(ErroDados, match="hash"):
        carregar_arquivo_anual(tmp_path, manifesto)
    manifesto["arquivo_anual"]["sha256"] = hashlib.sha256(conteudo).hexdigest()
    assert len(carregar_arquivo_anual(tmp_path, manifesto)) == 1


def test_conferencia_mostra_onde_as_fontes_divergem():
    api = pd.DataFrame({"categoria": ["A", "A", "B"], "valor_liquido_centavos": [100, 200, 50]})
    arquivo = pd.DataFrame({"categoria": ["A", "A", "C"], "valor_liquido_centavos": [100, 200, 70]})
    tabela = conferir(api, arquivo, ["categoria"]).set_index("categoria")
    assert tabela.loc["A", "confere"]
    assert (tabela.loc["B", "linhas_api"], tabela.loc["B", "linhas_arquivo"]) == (1, 0)
    assert tabela.loc["C", "diferenca_centavos"] == -70
    assert not tabela.loc["B", "confere"] and not tabela.loc["C", "confere"]


def test_partido_constante_no_arquivo_para_quem_trocou_na_lista():
    # O deputado 1 aparece com dois partidos na lista da API, mas com um só no arquivo:
    # o arquivo traz o partido atual, não o da data de cada despesa.
    lista = [{"id": 1, "siglaPartido": "A"}, {"id": 1, "siglaPartido": "B"}, {"id": 2, "siglaPartido": "C"},
             {"id": 3, "siglaPartido": "C"}]
    arquivo = pd.DataFrame({"id_deputado": [1, 1, 2, 2], "partido": ["B", "B", "C", "D"]})
    resultado = partido_nas_fontes(lista, arquivo)
    assert (resultado.deputados_na_lista, resultado.trocaram_na_lista) == (3, 1)
    assert (resultado.deputados_no_arquivo, resultado.variam_no_arquivo) == (2, 1)
    assert resultado.trocaram_e_estao_no_arquivo == 1


def test_confiabilidade_abre_mes_a_mes_so_o_que_as_duas_fontes_tem_e_diverge():
    api = pd.DataFrame(
        {"categoria": ["A", "S", "S", "S"], "mes": [1, 1, 8, 9], "valor_liquido_centavos": [10, 100, 300, 100]}
    )
    arquivo = pd.DataFrame(
        {"categoria": ["A", "S", "M"], "mes": [1, 1, 3], "valor_liquido_centavos": [10, 100, -40]}
    )
    resultado = confiabilidade(api, arquivo)
    assert resultado.categorias_que_conferem == 1
    assert resultado.divergentes == ["M", "S"]
    assert list(resultado.por_mes) == ["S"]  # M só existe no arquivo: não precisa abrir por mês
    assert resultado.so_no_arquivo.to_dict() == {"M": -40}
    assert resultado.valores("S") == (500, 100)
    assert resultado.so_na_api_desde("S", 8) == (400, pytest.approx(400 / 500))
    assert resultado.meses_divergentes("S") == 2
