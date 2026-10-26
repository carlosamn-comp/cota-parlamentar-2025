"""Servidor HTTP local que imita a API da Câmara nos testes.

Registra cada requisição recebida, para que os testes confiram caminho e parâmetros
depois da ação (o equivalente local de verificar as chamadas num MockServer).
"""

from __future__ import annotations

import io
import json
import math
import threading
import zipfile
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

Query = dict[str, list[str]]
Resposta = tuple[int, dict[str, str], bytes]
Rota = Callable[[Query], Resposta]

CAMINHO_ARQUIVO = "/cotas/Ano-2025.csv.zip"
CAMINHO_TIPOS = "/referencias/deputados/tipoDespesa"
TIPOS_OFICIAIS = ["COMBUSTÍVEIS E LUBRIFICANTES.", "PASSAGEM AÉREA - SIGEPA", "TELEFONIA"]


class ServidorFalso:
    """Atende GETs em 127.0.0.1, numa porta livre, numa thread própria."""

    def __init__(self) -> None:
        self.rotas: dict[str, Rota] = {}
        self.chamadas: list[tuple[str, dict[str, str]]] = []
        servidor = self

        class Atendente(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                partes = urlsplit(self.path)
                query = parse_qs(partes.query)
                servidor.chamadas.append((partes.path, {k: v[0] for k, v in query.items()}))
                rota = servidor.rotas.get(partes.path)
                status, cabecalhos, corpo = rota(query) if rota else (404, {}, b"{}")
                try:
                    self.send_response(status)
                    for nome, valor in cabecalhos.items():
                        self.send_header(nome, valor)
                    self.send_header("Content-Length", str(len(corpo)))
                    self.end_headers()
                    self.wfile.write(corpo)
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass  # o cliente desistiu antes da resposta (teste de timeout)

            def log_message(self, *args: Any) -> None:
                pass

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Atendente)
        self.url = f"http://127.0.0.1:{self._httpd.server_address[1]}"
        threading.Thread(target=self._httpd.serve_forever, daemon=True).start()

    def chamadas_em(self, caminho: str) -> list[dict[str, str]]:
        return [params for path, params in self.chamadas if path == caminho]

    def fechar(self) -> None:
        self._httpd.shutdown()
        self._httpd.server_close()


def rota_paginada(
    servidor: ServidorFalso, caminho: str, registros: list[dict[str, Any]], *, total: int | None = None
) -> None:
    """Pagina `registros` como a API real: limite de 100 itens, links e x-total-count."""

    def responder(query: Query) -> Resposta:
        itens = min(int(query.get("itens", ["15"])[0]), 100)
        pagina = int(query.get("pagina", ["1"])[0])
        ultima = max(1, math.ceil(len(registros) / itens))
        params = {chave: valores[0] for chave, valores in query.items() if chave != "pagina"}

        def link(rel: str, numero: int) -> dict[str, str]:
            return {"rel": rel, "href": f"{servidor.url}{caminho}?{urlencode({**params, 'pagina': numero})}"}

        links = [link("self", pagina), link("first", 1), link("last", ultima)]
        if pagina < ultima:
            links.append(link("next", pagina + 1))
        anunciado = len(registros) if total is None else total
        # Como na API real: numa página além da última, o total vem 0.
        cabecalhos = {"x-total-count": str(anunciado if pagina <= ultima else 0)}
        fatia = registros[(pagina - 1) * itens : pagina * itens]
        return 200, cabecalhos, json.dumps({"dados": fatia, "links": links}).encode()

    servidor.rotas[caminho] = responder


def despesas_ficticias(quantidade: int) -> list[dict[str, Any]]:
    return [
        {
            "ano": 2025,
            "mes": 1 + i % 12,
            "tipoDespesa": "COMBUSTÍVEIS E LUBRIFICANTES.",
            "codDocumento": str(i),
            "valorDocumento": 10.5,
            "valorGlosa": 0.0,
            "valorLiquido": 10.5,
        }
        for i in range(quantidade)
    ]


def zip_csv(cabecalho: str, linhas: list[str]) -> bytes:
    """CSV separado por ';' dentro de um zip, como o arquivo anual da Câmara."""
    texto = cabecalho + "\n" + "".join(f"{linha}\n" for linha in linhas)
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as pacote:
        pacote.writestr("Ano-2025.csv", texto.encode("utf-8-sig"))
    return buffer.getvalue()


def zip_arquivo_anual(ids: list[int | str], cabecalho: str = "ideCadastro;txtDescricao;vlrLiquido") -> bytes:
    return zip_csv(cabecalho, [f"{i};X;1.00" for i in ids])


def montar_api(
    servidor: ServidorFalso,
    despesas: dict[int, list[dict[str, Any]]],
    *,
    ids_arquivo: list[int] | None = None,
    linhas_deputados: list[dict[str, Any]] | None = None,
) -> None:
    """Monta lista de deputados, despesas por deputado e arquivo anual coerentes entre si."""
    deputados = linhas_deputados or [{"id": i, "siglaUf": "SP"} for i in despesas]
    rota_paginada(servidor, "/deputados", deputados)
    tipos = [{"cod": str(n), "sigla": "", "nome": nome, "descricao": ""} for n, nome in enumerate(TIPOS_OFICIAIS)]
    corpo_tipos = json.dumps({"dados": tipos, "links": []}).encode()
    servidor.rotas[CAMINHO_TIPOS] = lambda query: (200, {}, corpo_tipos)
    for id_deputado, registros in despesas.items():
        rota_paginada(servidor, f"/deputados/{id_deputado}/despesas", registros)
    ids = [i for i, registros in despesas.items() if registros] if ids_arquivo is None else ids_arquivo
    arquivo = zip_arquivo_anual(ids)
    servidor.rotas[CAMINHO_ARQUIVO] = lambda query: (200, {"Content-Type": "application/zip"}, arquivo)
