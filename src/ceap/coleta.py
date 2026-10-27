"""Coleta das despesas da CEAP de um ano pela API da Câmara.

Fluxo: lista os deputados em exercício no ano, confere essa lista contra o arquivo anual
oficial, coleta as despesas de cada deputado (com retomada após falha) e grava um snapshot
com manifesto. Qualquer divergência interrompe a coleta: nada incompleto vira snapshot.

Nada do snapshot anterior é tocado antes de a coleta nova terminar: a geração nova é
montada e conferida numa pasta de trabalho e só então publicada, com o manifesto por último.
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
from ceap.erros import ColetaIncompleta, ErroContrato, RetomadaIncompativel

ITENS_POR_PAGINA = 100  # a API reduz qualquer valor maior para 100, sem avisar
PROGRESSO_A_CADA = 25  # deputados entre duas linhas de progresso no log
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
        """URL do arquivo anual: a informada ou, sem ela, a da Câmara para o ano."""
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
    """Executa a coleta completa e publica o snapshot em `pasta_dados/raw`. Devolve o manifesto.

    Etapas, nesta ordem:
    1. registra o recorte, para uma retomada com outro recorte falhar antes de usar a rede;
    2. lista os deputados em exercício no ano e baixa a tabela oficial de tipos de despesa;
    3. baixa o arquivo anual e confere que todo deputado com despesa nele está na lista;
    4. coleta as despesas de cada deputado, pulando os já salvos numa coleta interrompida;
    5. junta os deputados num arquivo só e confere que a API devolveu alguma despesa;
    6. monta o manifesto e publica a geração nova, com o manifesto por último.

    Qualquer falha levanta uma subclasse de `ErroColeta`. Nesse caso o snapshot anterior
    fica intacto, e os deputados já coletados ficam guardados para a retomada.
    """
    parametros = parametros or Parametros()
    cliente = cliente or ClienteCamara(base_url=parametros.url_api)
    partes = urlsplit(parametros.arquivo_anual)
    # O arquivo anual fica em outro host: mesmo cliente, com as mesmas regras de tentativa.
    cliente_arquivos = dataclasses.replace(cliente, base_url=f"{partes.scheme}://{partes.netloc}")
    ano = parametros.ano
    pasta_raw = pasta_dados / "raw"
    pasta_parcial = pasta_raw / "parcial" / str(ano)
    inicio = _agora()

    # 1. Recorte.
    if recomecar and pasta_parcial.exists():
        shutil.rmtree(pasta_parcial)
    _registrar_recorte(pasta_parcial, parametros)

    # 2. Deputados e tipos de despesa.
    ids, paginas_lista = listar_deputados(cliente, ano)
    log.info("%d deputados em exercício em %d", len(ids), ano)
    # A preparação valida as categorias contra esta tabela. É uma lista curta, sem paginação
    # nem x-total-count.
    pagina_tipos = cliente.pagina("/referencias/deputados/tipoDespesa")
    if not pagina_tipos.dados:
        raise ColetaIncompleta("a tabela de tipos de despesa veio vazia")

    # 3. Arquivo anual: rede de segurança do filtro por ano. O arquivo fica em memória até a
    # publicação; gravá-lo agora deixaria o snapshot anterior apontando para um hash que não
    # existe mais, se a coleta falhasse depois.
    conteudo_zip = cliente_arquivos.baixar(parametros.arquivo_anual)
    ids_arquivo = ids_do_arquivo_anual(conteudo_zip)
    _conferir_lista_com_arquivo(ids, ids_arquivo, ano)

    # 4. Despesas de cada deputado.
    reaproveitados = _coletar_despesas(cliente, ids, parametros, pasta_parcial)

    # 5. Consolidação.
    por_deputado, despesas_jsonl = _consolidar(ids, pasta_parcial)
    total_registros = sum(d["registros"] for d in por_deputado.values())
    if total_registros == 0:
        # Lista vazia com HTTP 200 é o jeito de a API "falhar" sem erro (docs/problemas.md, 1 e 3).
        raise ColetaIncompleta(
            f"a API não devolveu nenhuma despesa de {ano}, e o arquivo anual tem despesas de "
            f"{len(ids_arquivo)} deputado(s); nada foi publicado"
        )
    # Despesa no arquivo e nenhuma na API não interrompe: as fontes têm divergências conhecidas
    # (há deputados só com telefonia no arquivo). Fica registrado no manifesto para conferência.
    vazios_na_api = sorted(i for i in ids_arquivo if por_deputado[str(i)]["registros"] == 0)
    if vazios_na_api:
        log.warning("%d deputado(s) com despesa no arquivo anual e nenhuma na API: %s",
                    len(vazios_na_api), vazios_na_api[:10])

    # 6. Manifesto e publicação.
    arquivos = {
        f"deputados_{ano}.jsonl.gz": _gzip_deterministico(_jsonl(paginas_lista, {})),
        "tipos_despesa.jsonl.gz": _gzip_deterministico(_jsonl([pagina_tipos], {})),
        f"despesas_{ano}.jsonl.gz": _gzip_deterministico(despesas_jsonl),
    }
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
        "registros": total_registros,
        "reaproveitados_de_coleta_interrompida": reaproveitados,
        "arquivo_anual": {
            "url": parametros.arquivo_anual,
            "sha256": _sha256(conteudo_zip),
            "deputados_com_despesa": len(ids_arquivo),
            "fora_da_lista": [],  # a etapa 3 interrompe a coleta se houver alguém fora
            "com_despesa_e_nenhuma_na_api": vazios_na_api,
        },
        "arquivos": {nome: _sha256(conteudo) for nome, conteudo in arquivos.items()},
        "por_deputado": por_deputado,
    }
    _publicar(
        pasta_parcial / "nova_geracao",
        {
            pasta_dados / "externo" / Path(partes.path).name: conteudo_zip,
            **{pasta_raw / nome: conteudo for nome, conteudo in arquivos.items()},
            pasta_raw / f"manifesto_{ano}.json": json.dumps(manifesto, ensure_ascii=False, indent=2).encode("utf-8"),
        },
    )
    # A retomada só vale para uma coleta interrompida; depois do snapshot, recomeça do zero.
    shutil.rmtree(pasta_parcial)
    return manifesto


def _conferir_lista_com_arquivo(ids: list[int], ids_arquivo: set[int], ano: int) -> None:
    """Interrompe se algum deputado com despesa no arquivo anual não está na lista da API.

    A lista vem do filtro por data de exercício; se ele deixasse alguém de fora, as despesas
    dessa pessoa sumiriam da coleta sem nenhum erro.
    """
    fora_da_lista = sorted(ids_arquivo - set(ids))
    if fora_da_lista:
        raise ColetaIncompleta(
            f"{len(fora_da_lista)} deputado(s) com despesa no arquivo anual não estão na lista "
            f"de {ano}: {fora_da_lista[:10]}"
        )


def _coletar_despesas(
    cliente: ClienteCamara, ids: list[int], parametros: Parametros, pasta_parcial: Path
) -> int:
    """Grava as páginas de cada deputado em `pasta_parcial`; devolve quantos já estavam salvos.

    Cada deputado vira um arquivo gravado de forma atômica: se o arquivo existe, está
    completo. Uma coleta interrompida retoma do primeiro deputado que falta, sem repetir
    as requisições dos outros.
    """
    reaproveitados = 0
    for posicao, id_deputado in enumerate(ids, start=1):
        destino = _arquivo_do_deputado(pasta_parcial, id_deputado)
        if destino.exists():
            reaproveitados += 1
            continue
        paginas = coletar_deputado(cliente, id_deputado, parametros.ano, parametros.legislatura)
        extra = {"deputado": id_deputado, "coletado_em_utc": _agora()}
        _gravar_atomico(destino, _jsonl(paginas, extra))
        if posicao % PROGRESSO_A_CADA == 0 or posicao == len(ids):
            log.info("%d/%d deputados coletados", posicao, len(ids))
    if reaproveitados:
        log.info("%d deputados reaproveitados de uma coleta interrompida", reaproveitados)
    return reaproveitados


def _consolidar(ids: list[int], pasta_parcial: Path) -> tuple[dict[str, dict[str, int]], bytes]:
    """Junta os arquivos dos deputados, na ordem dos ids, e conta registros e páginas de cada um.

    Devolve as contagens por deputado, que vão para o manifesto, e o conteúdo do arquivo de
    despesas do snapshot, ainda sem compressão.
    """
    por_deputado: dict[str, dict[str, int]] = {}
    partes: list[bytes] = []
    for id_deputado in ids:
        conteudo = _arquivo_do_deputado(pasta_parcial, id_deputado).read_bytes()
        linhas = [json.loads(linha) for linha in conteudo.decode("utf-8").splitlines()]
        registros = sum(len(json.loads(linha["corpo"])["dados"]) for linha in linhas)
        por_deputado[str(id_deputado)] = {"registros": registros, "paginas": len(linhas)}
        partes.append(conteudo)
    return por_deputado, b"".join(partes)


def _arquivo_do_deputado(pasta_parcial: Path, id_deputado: int) -> Path:
    """Onde ficam as páginas de um deputado durante a coleta, e de onde a retomada as lê."""
    return pasta_parcial / f"deputado-{id_deputado}.jsonl"


def _registrar_recorte(pasta_parcial: Path, parametros: Parametros) -> None:
    """Grava o recorte da coleta e recusa retomar uma coleta interrompida com outro recorte.

    Os arquivos de cada deputado não dizem com que legislatura ou de que endereço vieram;
    reaproveitá-los numa coleta com outro recorte misturaria fontes num snapshot cujo
    manifesto declararia só a última.
    """
    recorte = {
        "ano": parametros.ano,
        "legislatura": parametros.legislatura,
        "url_api": parametros.url_api,
        "arquivo_anual": parametros.arquivo_anual,
    }
    registro = pasta_parcial / "recorte.json"
    if registro.exists():
        anterior = json.loads(registro.read_text(encoding="utf-8"))
        if anterior != recorte:
            raise RetomadaIncompativel(
                f"a coleta interrompida em {pasta_parcial} usou outro recorte ({anterior}); "
                "rode de novo com --recomecar"
            )
    elif any(pasta_parcial.glob("deputado-*.jsonl")):
        raise RetomadaIncompativel(
            f"há deputados salvos em {pasta_parcial} sem o registro do recorte; rode de novo com --recomecar"
        )
    _gravar_atomico(registro, json.dumps(recorte, ensure_ascii=False).encode("utf-8"))


def _publicar(pasta_trabalho: Path, destinos: dict[Path, bytes]) -> None:
    """Grava a geração nova numa pasta de trabalho, confere e só então substitui a anterior.

    Uma falha antes deste ponto (rede, API, disco) deixa o snapshot anterior intacto. A troca
    é feita arquivo por arquivo, com o manifesto por último: se o processo morrer no meio
    dela, o manifesto antigo deixa de bater com os arquivos novos, e a leitura do snapshot
    falha com erro de hash, em vez de usar dados misturados sem avisar.
    """
    if pasta_trabalho.exists():
        shutil.rmtree(pasta_trabalho)
    preparados: dict[Path, Path] = {}
    for destino, conteudo in destinos.items():
        temporario = pasta_trabalho / destino.parent.name / destino.name
        _gravar_atomico(temporario, conteudo)
        if _sha256(temporario.read_bytes()) != _sha256(conteudo):
            raise ColetaIncompleta(f"a cópia de trabalho de {destino.name} não confere com o que foi coletado")
        preparados[destino] = temporario
    for destino, temporario in preparados.items():  # dict mantém a ordem: o manifesto vem por último
        destino.parent.mkdir(parents=True, exist_ok=True)
        os.replace(temporario, destino)
    shutil.rmtree(pasta_trabalho)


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
