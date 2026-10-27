"""Coleta das despesas da CEAP de um ano pela API da Câmara.

Fluxo: lista os deputados em exercício no ano, confere essa lista contra o arquivo anual
oficial, coleta as despesas de cada deputado (com retomada após falha) e grava um snapshot
com manifesto. Qualquer divergência interrompe a coleta: nada incompleto vira snapshot.
"""

from __future__ import annotations

import csv
import dataclasses
import gzip
import hashlib
import io
import json
import logging
import os
import shutil
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

from ceap.cliente import API_CAMARA, ClienteCamara, Pagina, Params
from ceap.erros import ColetaIncompleta, ErroContrato

ITENS_POR_PAGINA = 100  # a API reduz qualquer valor maior para 100, sem avisar
URL_ARQUIVO_ANUAL = "https://www.camara.leg.br/cotas/Ano-{ano}.csv.zip"

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Parametros:
    """O recorte da coleta. Os padrões são o recorte do projeto."""

    ano: int = 2025
    legislatura: int = 57
    url_api: str = API_CAMARA
    url_arquivo_anual: str | None = None

    @property
    def arquivo_anual(self) -> str:
        return self.url_arquivo_anual or URL_ARQUIVO_ANUAL.format(ano=self.ano)


def coletar_paginas(
    cliente: ClienteCamara, caminho: str, params: Params, descricao: str
) -> list[Pagina]:
    """Segue os links "next" até o fim e confere o total recebido com o anunciado."""
    primeira = cliente.pagina(caminho, params)
    # O total só é confiável na página 1: numa página além da última, a API devolve 0.
    if primeira.total_anunciado is None:
        raise ErroContrato(f"{descricao}: cabeçalho x-total-count ausente em {primeira.url}")
    anunciado = primeira.total_anunciado
    paginas = [primeira]
    vistas = {primeira.url}
    # Páginas esperadas, mais uma de folga: passar disso indica paginação quebrada.
    limite = anunciado // ITENS_POR_PAGINA + 2
    while proxima := paginas[-1].links.get("next"):
        if proxima in vistas or len(paginas) >= limite:
            raise ErroContrato(f"{descricao}: paginação em ciclo ou além do esperado em {proxima}")
        vistas.add(proxima)
        paginas.append(cliente.pagina(proxima))
    recebidos = sum(len(pagina.dados) for pagina in paginas)
    if recebidos != anunciado:
        raise ColetaIncompleta(
            f"{descricao}: a API anunciou {anunciado} registros e entregou {recebidos}"
        )
    return paginas


def listar_deputados(cliente: ClienteCamara, ano: int) -> tuple[list[int], list[Pagina]]:
    """Ids distintos dos deputados em exercício em algum momento do ano."""
    params: Params = {
        "dataInicio": f"{ano}-01-01",
        "dataFim": f"{ano}-12-31",
        "itens": ITENS_POR_PAGINA,
    }
    paginas = coletar_paginas(cliente, "/deputados", params, f"lista de deputados de {ano}")
    try:
        # A mesma pessoa aparece uma vez por partido em que esteve: deduplicar pelo id.
        ids = sorted({int(deputado["id"]) for pagina in paginas for deputado in pagina.dados})
    except (KeyError, TypeError, ValueError) as erro:
        raise ErroContrato(f"lista de deputados sem id numérico: {erro!r}") from erro
    if not ids:
        raise ColetaIncompleta(f"a lista de deputados em exercício em {ano} veio vazia")
    return ids, paginas


def coletar_deputado(
    cliente: ClienteCamara, id_deputado: int, ano: int, legislatura: int
) -> list[Pagina]:
    """Todas as páginas de despesas de um deputado no ano."""
    # idLegislatura é obrigatório na prática: sem ele, a API devolve lista vazia com HTTP 200.
    params: Params = {"ano": ano, "idLegislatura": legislatura, "itens": ITENS_POR_PAGINA}
    return coletar_paginas(
        cliente, f"/deputados/{id_deputado}/despesas", params, f"deputado {id_deputado}"
    )


def ids_do_arquivo_anual(conteudo_zip: bytes) -> set[int]:
    """Ids de deputado presentes no arquivo anual oficial (CSV dentro de um zip)."""
    try:
        with zipfile.ZipFile(io.BytesIO(conteudo_zip)) as pacote:
            nome_csv = next(n for n in pacote.namelist() if n.lower().endswith(".csv"))
            texto = pacote.read(nome_csv).decode("utf-8-sig")
    except (zipfile.BadZipFile, StopIteration, UnicodeDecodeError) as erro:
        raise ErroContrato(f"arquivo anual ilegível: {erro!r}") from erro
    leitor = csv.DictReader(io.StringIO(texto), delimiter=";")
    if "ideCadastro" not in (leitor.fieldnames or []):
        raise ErroContrato("arquivo anual sem a coluna ideCadastro")
    try:
        # Linhas sem id não pertencem a um deputado específico e ficam fora da conferência.
        return {int(linha["ideCadastro"]) for linha in leitor if linha["ideCadastro"].strip()}
    except ValueError as erro:
        raise ErroContrato(f"arquivo anual com ideCadastro não numérico: {erro}") from erro


def coletar(
    pasta_dados: Path,
    parametros: Parametros | None = None,
    *,
    cliente: ClienteCamara | None = None,
    recomecar: bool = False,
) -> dict[str, Any]:
    """Executa a coleta completa e grava o snapshot em `pasta_dados/raw`. Devolve o manifesto."""
    parametros = parametros or Parametros()
    cliente = cliente or ClienteCamara(base_url=parametros.url_api)
    partes = urlsplit(parametros.arquivo_anual)
    cliente_arquivos = dataclasses.replace(cliente, base_url=f"{partes.scheme}://{partes.netloc}")
    ano = parametros.ano
    pasta_raw = pasta_dados / "raw"
    pasta_parcial = pasta_raw / "parcial" / str(ano)
    inicio = _agora()

    ids, paginas_lista = listar_deputados(cliente, ano)
    log.info("%d deputados em exercício em %d", len(ids), ano)
    # Tabela oficial de tipos de despesa: a preparação valida as categorias contra ela.
    # É uma lista curta, sem paginação nem x-total-count.
    pagina_tipos = cliente.pagina("/referencias/deputados/tipoDespesa")
    if not pagina_tipos.dados:
        raise ColetaIncompleta("a tabela de tipos de despesa veio vazia")

    # Rede de segurança do filtro por ano: ninguém com despesa no arquivo oficial pode faltar.
    conteudo_zip = cliente_arquivos.baixar(parametros.arquivo_anual)
    destino_zip = pasta_dados / "externo" / Path(partes.path).name
    destino_zip.parent.mkdir(parents=True, exist_ok=True)
    _gravar_atomico(destino_zip, conteudo_zip)
    ids_arquivo = ids_do_arquivo_anual(conteudo_zip)
    fora_da_lista = sorted(ids_arquivo - set(ids))
    if fora_da_lista:
        raise ColetaIncompleta(
            f"{len(fora_da_lista)} deputado(s) com despesa no arquivo anual não estão na lista "
            f"de {ano}: {fora_da_lista[:10]}"
        )

    if recomecar and pasta_parcial.exists():
        shutil.rmtree(pasta_parcial)
    pasta_parcial.mkdir(parents=True, exist_ok=True)
    reaproveitados = 0
    for posicao, id_deputado in enumerate(ids, start=1):
        destino = pasta_parcial / f"deputado-{id_deputado}.jsonl"
        if destino.exists():  # gravado de forma atômica: se existe, está completo
            reaproveitados += 1
            continue
        paginas = coletar_deputado(cliente, id_deputado, ano, parametros.legislatura)
        extra = {"deputado": id_deputado, "coletado_em_utc": _agora()}
        _gravar_atomico(destino, _jsonl(paginas, extra))
        if posicao % 25 == 0 or posicao == len(ids):
            log.info("%d/%d deputados coletados", posicao, len(ids))
    if reaproveitados:
        log.info("%d deputados reaproveitados de uma coleta interrompida", reaproveitados)

    por_deputado: dict[str, dict[str, int]] = {}
    partes_despesas: list[bytes] = []
    for id_deputado in ids:
        conteudo = (pasta_parcial / f"deputado-{id_deputado}.jsonl").read_bytes()
        linhas = [json.loads(linha) for linha in conteudo.decode("utf-8").splitlines()]
        registros = sum(len(json.loads(linha["corpo"])["dados"]) for linha in linhas)
        por_deputado[str(id_deputado)] = {"registros": registros, "paginas": len(linhas)}
        partes_despesas.append(conteudo)

    arquivos = {
        f"deputados_{ano}.jsonl.gz": _gzip_deterministico(_jsonl(paginas_lista, {})),
        "tipos_despesa.jsonl.gz": _gzip_deterministico(_jsonl([pagina_tipos], {})),
        f"despesas_{ano}.jsonl.gz": _gzip_deterministico(b"".join(partes_despesas)),
    }
    for nome, conteudo in arquivos.items():
        _gravar_atomico(pasta_raw / nome, conteudo)
    manifesto = {
        "fonte": parametros.url_api,
        "parametros": {
            "ano": ano,
            "legislatura": parametros.legislatura,
            "itens_por_pagina": ITENS_POR_PAGINA,
            "deputados": f"em exercício entre {ano}-01-01 e {ano}-12-31",
        },
        "coleta_inicio_utc": inicio,
        "coleta_fim_utc": _agora(),
        "deputados": len(ids),
        "deputados_com_despesa": sum(1 for d in por_deputado.values() if d["registros"]),
        "registros": sum(d["registros"] for d in por_deputado.values()),
        "reaproveitados_de_coleta_interrompida": reaproveitados,
        "arquivo_anual": {
            "url": parametros.arquivo_anual,
            "sha256": _sha256(conteudo_zip),
            "deputados_com_despesa": len(ids_arquivo),
            "fora_da_lista": fora_da_lista,
        },
        "arquivos": {nome: _sha256(conteudo) for nome, conteudo in arquivos.items()},
        "por_deputado": por_deputado,
    }
    _gravar_atomico(
        pasta_raw / f"manifesto_{ano}.json",
        json.dumps(manifesto, ensure_ascii=False, indent=2).encode("utf-8"),
    )
    # A retomada só vale para uma coleta interrompida; depois do snapshot, recomeça do zero.
    shutil.rmtree(pasta_parcial)
    return manifesto


def _jsonl(paginas: list[Pagina], extra: dict[str, Any]) -> bytes:
    linhas = (
        json.dumps(
            {**extra, "pagina": n, "url": p.url, "total_anunciado": p.total_anunciado,
             "corpo": p.corpo},
            ensure_ascii=False,
        )
        for n, p in enumerate(paginas, start=1)
    )
    return "".join(f"{linha}\n" for linha in linhas).encode("utf-8")


def _gravar_atomico(destino: Path, conteudo: bytes) -> None:
    # Grava num temporário e renomeia: uma interrupção nunca deixa arquivo pela metade.
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_name(f"{destino.name}.tmp")
    temporario.write_bytes(conteudo)
    os.replace(temporario, destino)


def _gzip_deterministico(conteudo: bytes) -> bytes:
    # mtime=0: o mesmo conteúdo gera sempre os mesmos bytes, e o hash no manifesto fica estável.
    return gzip.compress(conteudo, compresslevel=9, mtime=0)


def _sha256(conteudo: bytes) -> str:
    return hashlib.sha256(conteudo).hexdigest()


def _agora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")
