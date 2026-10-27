"""Grupo 3 · Paginação e completude: nada incompleto vira snapshot."""

import dataclasses
import gzip
import hashlib
import json

import pytest
from servidor_falso import (
    CAMINHO_ARQUIVO,
    despesas_ficticias,
    montar_api,
    rota_paginada,
    zip_arquivo_anual,
)

from ceap.coleta import (
    Parametros,
    coletar,
    coletar_deputado,
    coletar_paginas,
    ids_do_arquivo_anual,
)
from ceap.erros import ColetaIncompleta, ErroContrato, ErroTransitorioEsgotado, RetomadaIncompativel
from ceap.preparacao import ler_snapshot


def parametros(servidor):
    return Parametros(url_api=servidor.url, url_arquivo_anual=f"{servidor.url}{CAMINHO_ARQUIVO}")


def resposta_json(corpo, total):
    return lambda query: (200, {"x-total-count": str(total)}, json.dumps(corpo).encode())


# Paginação de um deputado


def test_segue_o_link_next_ate_a_ultima_pagina(servidor, cliente):
    rota_paginada(servidor, "/deputados/1/despesas", despesas_ficticias(237))
    paginas = coletar_deputado(cliente, 1, 2025, 57)
    assert [len(pagina.dados) for pagina in paginas] == [100, 100, 37]


def test_envia_ano_legislatura_e_100_itens_em_todas_as_paginas(servidor, cliente):
    rota_paginada(servidor, "/deputados/1/despesas", despesas_ficticias(150))
    coletar_deputado(cliente, 1, 2025, 57)
    chamadas = servidor.chamadas_em("/deputados/1/despesas")
    assert len(chamadas) == 2
    for chamada in chamadas:
        assert (chamada["ano"], chamada["idLegislatura"], chamada["itens"]) == ("2025", "57", "100")


def test_total_recebido_diferente_do_anunciado_interrompe(servidor, cliente):
    rota_paginada(servidor, "/deputados/1/despesas", despesas_ficticias(3), total=5)
    with pytest.raises(ColetaIncompleta, match="anunciou 5 registros e entregou 3"):
        coletar_deputado(cliente, 1, 2025, 57)


def test_sem_x_total_count_e_erro_de_contrato(servidor, cliente):
    servidor.rotas["/x"] = lambda query: (200, {}, b'{"dados": [], "links": []}')
    with pytest.raises(ErroContrato, match="x-total-count ausente"):
        coletar_paginas(cliente, "/x", {}, "teste")


def test_paginacao_em_ciclo_e_interrompida(servidor, cliente):
    proxima = [{"rel": "next", "href": f"{servidor.url}/x?ciclo=1"}]
    servidor.rotas["/x"] = resposta_json({"dados": [{"id": 1}], "links": proxima}, total=1000)
    with pytest.raises(ErroContrato, match="ciclo"):
        coletar_paginas(cliente, "/x", {}, "teste")
    assert len(servidor.chamadas_em("/x")) == 2


def test_link_para_outro_host_nao_e_seguido(servidor, cliente):
    proxima = [{"rel": "next", "href": "https://exemplo.invalid/x?pagina=2"}]
    servidor.rotas["/x"] = resposta_json({"dados": [], "links": proxima}, total=200)
    with pytest.raises(ErroContrato, match="host inesperado"):
        coletar_paginas(cliente, "/x", {}, "teste")


# Lista de deputados e arquivo anual


def test_lista_de_deputados_usa_o_filtro_do_ano(servidor, cliente, tmp_path):
    montar_api(servidor, {1: despesas_ficticias(1)})
    coletar(tmp_path, parametros(servidor), cliente=cliente)
    lista = servidor.chamadas_em("/deputados")[0]
    assert (lista["dataInicio"], lista["dataFim"]) == ("2025-01-01", "2025-12-31")


def test_deputado_repetido_na_lista_e_coletado_uma_vez(servidor, cliente, tmp_path):
    linhas = [{"id": 1, "siglaPartido": "A"}, {"id": 1, "siglaPartido": "B"}, {"id": 2}]
    montar_api(servidor, {1: despesas_ficticias(2), 2: despesas_ficticias(1)}, linhas_deputados=linhas)
    manifesto = coletar(tmp_path, parametros(servidor), cliente=cliente)
    assert manifesto["deputados"] == 2
    assert len(servidor.chamadas_em("/deputados/1/despesas")) == 1


def test_lista_sem_id_numerico_e_erro_de_contrato(servidor, cliente, tmp_path):
    montar_api(servidor, {}, linhas_deputados=[{"nome": "sem id"}])
    with pytest.raises(ErroContrato, match="id numérico"):
        coletar(tmp_path, parametros(servidor), cliente=cliente)


def test_lista_vazia_interrompe(servidor, cliente, tmp_path):
    montar_api(servidor, {})
    with pytest.raises(ColetaIncompleta, match="veio vazia"):
        coletar(tmp_path, parametros(servidor), cliente=cliente)


def test_deputado_do_arquivo_anual_fora_da_lista_interrompe_antes_das_despesas(
    servidor, cliente, tmp_path
):
    montar_api(servidor, {1: despesas_ficticias(2)}, ids_arquivo=[1, 999])
    with pytest.raises(ColetaIncompleta, match="999"):
        coletar(tmp_path, parametros(servidor), cliente=cliente)
    assert servidor.chamadas_em("/deputados/1/despesas") == []


def test_linhas_do_arquivo_anual_sem_id_ficam_fora_da_conferencia():
    assert ids_do_arquivo_anual(zip_arquivo_anual([1, "", 2])) == {1, 2}


@pytest.mark.parametrize(
    "conteudo, trecho",
    [
        (b"isto nao e um zip", "ilegível"),
        (zip_arquivo_anual([1], cabecalho="nome;valor"), "ideCadastro"),
        (zip_arquivo_anual(["abc"]), "não numérico"),
    ],
)
def test_arquivo_anual_fora_do_formato_e_erro_de_contrato(conteudo, trecho):
    with pytest.raises(ErroContrato, match=trecho):
        ids_do_arquivo_anual(conteudo)


# Snapshot e retomada


def test_coleta_completa_grava_snapshot_e_manifesto_coerentes(servidor, cliente, tmp_path):
    montar_api(servidor, {1: despesas_ficticias(150), 2: despesas_ficticias(3), 3: []})
    manifesto = coletar(tmp_path, parametros(servidor), cliente=cliente)

    assert (manifesto["deputados"], manifesto["deputados_com_despesa"], manifesto["registros"]) == (3, 2, 153)
    snapshot = (tmp_path / "raw" / "despesas_2025.jsonl.gz").read_bytes()
    assert hashlib.sha256(snapshot).hexdigest() == manifesto["arquivos"]["despesas_2025.jsonl.gz"]
    linhas = [json.loads(linha) for linha in gzip.decompress(snapshot).decode("utf-8").splitlines()]
    assert sum(len(json.loads(linha["corpo"])["dados"]) for linha in linhas) == 153
    assert "tipos_despesa.jsonl.gz" in manifesto["arquivos"]
    assert not (tmp_path / "raw" / "parcial" / "2025").exists()


def test_tabela_de_tipos_vazia_interrompe(servidor, cliente, tmp_path):
    montar_api(servidor, {1: despesas_ficticias(1)})
    servidor.rotas["/referencias/deputados/tipoDespesa"] = lambda query: (200, {}, b'{"dados": [], "links": []}')
    with pytest.raises(ColetaIncompleta, match="tipos de despesa veio vazia"):
        coletar(tmp_path, parametros(servidor), cliente=cliente)


def _salvar_parcial(tmp_path, id_deputado, quantidade, recorte=None):
    """Simula uma coleta interrompida depois de salvar um deputado."""
    pasta = tmp_path / "raw" / "parcial" / "2025"
    pasta.mkdir(parents=True, exist_ok=True)
    corpo = json.dumps({"dados": despesas_ficticias(quantidade), "links": []})
    linha = {"deputado": id_deputado, "pagina": 1, "url": "salvo", "total_anunciado": quantidade, "corpo": corpo}
    (pasta / f"deputado-{id_deputado}.jsonl").write_text(json.dumps(linha) + "\n", encoding="utf-8")
    if recorte is not None:
        campos = {"ano": recorte.ano, "legislatura": recorte.legislatura, "url_api": recorte.url_api,
                  "arquivo_anual": recorte.arquivo_anual}
        (pasta / "recorte.json").write_text(json.dumps(campos), encoding="utf-8")


def test_retomada_reaproveita_deputados_ja_salvos(servidor, cliente, tmp_path):
    montar_api(servidor, {1: despesas_ficticias(2), 2: despesas_ficticias(4)})
    _salvar_parcial(tmp_path, 2, 4, recorte=parametros(servidor))
    manifesto = coletar(tmp_path, parametros(servidor), cliente=cliente)
    assert servidor.chamadas_em("/deputados/2/despesas") == []
    assert manifesto["reaproveitados_de_coleta_interrompida"] == 1
    assert manifesto["registros"] == 6


def test_retomada_com_outro_recorte_e_recusada_antes_de_acessar_a_api(servidor, cliente, tmp_path):
    # Interrompida com a legislatura 57; retomada com a 56: misturaria as duas no snapshot.
    montar_api(servidor, {1: despesas_ficticias(2), 2: despesas_ficticias(4)})
    _salvar_parcial(tmp_path, 2, 4, recorte=parametros(servidor))
    outra_legislatura = dataclasses.replace(parametros(servidor), legislatura=56)
    with pytest.raises(RetomadaIncompativel, match="--recomecar"):
        coletar(tmp_path, outra_legislatura, cliente=cliente)
    assert servidor.chamadas == []


def test_parcial_sem_registro_do_recorte_e_recusada(servidor, cliente, tmp_path):
    montar_api(servidor, {1: despesas_ficticias(2)})
    _salvar_parcial(tmp_path, 1, 2)
    with pytest.raises(RetomadaIncompativel, match="sem o registro do recorte"):
        coletar(tmp_path, parametros(servidor), cliente=cliente)


def test_recomecar_descarta_o_que_foi_salvo(servidor, cliente, tmp_path):
    montar_api(servidor, {1: despesas_ficticias(2), 2: despesas_ficticias(4)})
    _salvar_parcial(tmp_path, 2, 4)
    manifesto = coletar(tmp_path, parametros(servidor), cliente=cliente, recomecar=True)
    assert len(servidor.chamadas_em("/deputados/2/despesas")) == 1
    assert manifesto["reaproveitados_de_coleta_interrompida"] == 0


def _arquivos_publicados(pasta_dados):
    return {p.name: p.read_bytes() for p in [*(pasta_dados / "raw").glob("*.*"), *(pasta_dados / "externo").glob("*")]}


def test_coleta_que_falha_no_meio_preserva_o_snapshot_anterior(servidor, cliente, tmp_path):
    montar_api(servidor, {1: despesas_ficticias(2)})
    manifesto = coletar(tmp_path, parametros(servidor), cliente=cliente)
    antes = _arquivos_publicados(tmp_path)
    # Na coleta seguinte, o arquivo anual muda e as despesas passam a falhar com HTTP 500.
    novo_zip = zip_arquivo_anual([1, 1])
    servidor.rotas[CAMINHO_ARQUIVO] = lambda query: (200, {}, novo_zip)
    servidor.rotas["/deputados/1/despesas"] = lambda query: (500, {}, b"{}")
    with pytest.raises(ErroTransitorioEsgotado):
        coletar(tmp_path, parametros(servidor), cliente=cliente)
    assert _arquivos_publicados(tmp_path) == antes
    ler_snapshot(tmp_path / "raw")  # os hashes do manifesto anterior ainda conferem
    zip_publicado = (tmp_path / "externo" / "Ano-2025.csv.zip").read_bytes()
    assert hashlib.sha256(zip_publicado).hexdigest() == manifesto["arquivo_anual"]["sha256"]


def test_coleta_sem_nenhuma_despesa_nao_publica_nada(servidor, cliente, tmp_path):
    # A API devolve lista vazia com HTTP 200, mas o arquivo anual mostra despesa do deputado.
    montar_api(servidor, {1: []}, ids_arquivo=[1])
    with pytest.raises(ColetaIncompleta, match="nenhuma despesa"):
        coletar(tmp_path, parametros(servidor), cliente=cliente)
    assert _arquivos_publicados(tmp_path) == {}


def test_deputado_com_despesa_no_arquivo_e_vazio_na_api_fica_no_manifesto(servidor, cliente, tmp_path):
    montar_api(servidor, {1: despesas_ficticias(2), 2: []}, ids_arquivo=[1, 2])
    manifesto = coletar(tmp_path, parametros(servidor), cliente=cliente)
    assert manifesto["arquivo_anual"]["com_despesa_e_nenhuma_na_api"] == [2]
    assert manifesto["registros"] == 2


def test_copia_de_trabalho_corrompida_interrompe_antes_de_publicar(servidor, cliente, tmp_path, monkeypatch):
    # Simula um disco que grava errado na pasta de trabalho: nada pode chegar ao snapshot.
    from ceap import coleta as modulo

    gravar = modulo._gravar_atomico

    def gravar_corrompido(destino, conteudo):
        gravar(destino, conteudo + b"!" if "nova_geracao" in destino.parts else conteudo)

    monkeypatch.setattr(modulo, "_gravar_atomico", gravar_corrompido)
    montar_api(servidor, {1: despesas_ficticias(2)})
    with pytest.raises(ColetaIncompleta, match="cópia de trabalho"):
        coletar(tmp_path, parametros(servidor), cliente=cliente)
    assert _arquivos_publicados(tmp_path) == {}
