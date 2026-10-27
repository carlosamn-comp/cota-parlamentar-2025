"""Cliente HTTP da API de Dados Abertos da Câmara: timeout, novas tentativas e validação."""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any
from urllib.parse import urlsplit

import requests

from ceap.erros import ErroContrato, ErroHTTPPermanente, ErroTransitorioEsgotado

API_CAMARA = "https://dadosabertos.camara.leg.br/api/v2"
# Teto para o Retry-After: um servidor que pede horas de espera não pode travar a coleta.
ESPERA_MAXIMA_S = 120.0

Params = dict[str, str | int]

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Pagina:
    """Uma página da API, com o corpo exato devolvido, que é o que vai para o snapshot."""

    url: str
    corpo: str
    dados: list[dict[str, Any]]
    links: dict[str, str]
    total_anunciado: int | None


@dataclass
class ClienteCamara:
    """GETs com timeout e novas tentativas só para falhas transitórias (rede, 429 e 5xx)."""

    base_url: str = API_CAMARA
    timeout_s: float = 30.0
    max_tentativas: int = 4
    espera_base_s: float = 1.0
    dormir: Callable[[float], None] = time.sleep
    sessao: requests.Session = field(default_factory=requests.Session)

    def pagina(self, caminho_ou_url: str, params: Params | None = None) -> Pagina:
        """Busca uma página JSON da API e valida o formato."""
        return _ler_pagina(self._get(self._resolver(caminho_ou_url), params, "application/json"))

    def baixar(self, caminho_ou_url: str) -> bytes:
        """Busca um arquivo binário, com as mesmas regras de tentativa e de host."""
        return self._get(self._resolver(caminho_ou_url), None, "*/*").content

    def _resolver(self, caminho_ou_url: str) -> str:
        """URL completa a partir de um caminho da API ou de uma URL já pronta."""
        if not caminho_ou_url.startswith(("http://", "https://")):
            return f"{self.base_url}{caminho_ou_url}"
        # Os links "next" vêm da própria resposta: só são seguidos se ficarem no mesmo host.
        if urlsplit(caminho_ou_url).netloc != urlsplit(self.base_url).netloc:
            raise ErroContrato(f"link para um host inesperado: {caminho_ou_url}")
        return caminho_ou_url

    def _get(self, url: str, params: Params | None, aceita: str) -> requests.Response:
        """GET com novas tentativas só para falhas transitórias; devolve a resposta 200.

        Rede, timeout, 429 e 5xx podem passar sozinhos e ganham nova tentativa. Um 4xx não:
        repetir a mesma requisição daria o mesmo erro, então ele interrompe na hora.
        """
        causa = ""
        for tentativa in range(1, self.max_tentativas + 1):
            # Espera exponencial (1, 2, 4 s com o padrão), a não ser que o servidor diga quanto.
            espera = self.espera_base_s * 2 ** (tentativa - 1)
            try:
                resposta = self.sessao.get(
                    url, params=params, timeout=self.timeout_s, headers={"Accept": aceita}
                )
            except (
                requests.Timeout,
                requests.ConnectionError,
                requests.exceptions.ChunkedEncodingError,
            ) as erro:
                causa = type(erro).__name__
            else:
                status = resposta.status_code
                if status == 200:
                    return resposta
                if status == 429 or status >= 500:
                    causa = f"HTTP {status}"
                    espera = _segundos_retry_after(resposta) or espera
                elif 400 <= status < 500:
                    raise ErroHTTPPermanente(status, resposta.url)
                else:
                    raise ErroContrato(f"HTTP {status} inesperado em {resposta.url}")
            if tentativa < self.max_tentativas:
                log.warning(
                    "tentativa %d/%d falhou (%s) em %s; nova tentativa em %.1f s",
                    tentativa, self.max_tentativas, causa, url, espera,
                )
                self.dormir(espera)
        raise ErroTransitorioEsgotado(url, self.max_tentativas, causa)


def _segundos_retry_after(resposta: requests.Response) -> float | None:
    """Espera pedida pelo servidor no Retry-After, limitada a ESPERA_MAXIMA_S; None se não houver."""
    valor = resposta.headers.get("Retry-After")
    if valor is None:
        return None
    try:
        return min(max(float(valor), 0.0), ESPERA_MAXIMA_S)
    except ValueError:
        return None  # formato de data HTTP: fica a espera padrão


def _ler_pagina(resposta: requests.Response) -> Pagina:
    """Valida o formato da resposta (JSON com `dados` e `links`) e monta a `Pagina`."""
    try:
        corpo = resposta.content.decode("utf-8")
        # Números com casas decimais chegam como Decimal: o float nunca existe,
        # então não há centavo perdido na conversão.
        conteudo = json.loads(corpo, parse_float=Decimal)
    except (UnicodeDecodeError, json.JSONDecodeError) as erro:
        raise ErroContrato(f"resposta não é JSON UTF-8 válido em {resposta.url}: {erro}") from erro
    if not (
        isinstance(conteudo, dict)
        and isinstance(conteudo.get("dados"), list)
        and isinstance(conteudo.get("links"), list)
    ):
        raise ErroContrato(f"resposta sem as listas 'dados' e 'links' em {resposta.url}")
    links = {
        link["rel"]: link["href"]
        for link in conteudo["links"]
        if isinstance(link, dict) and "rel" in link and "href" in link
    }
    total = resposta.headers.get("x-total-count")
    try:
        total_anunciado = None if total is None else int(total)
    except ValueError as erro:
        raise ErroContrato(f"x-total-count não numérico ({total!r}) em {resposta.url}") from erro
    return Pagina(resposta.url, corpo, conteudo["dados"], links, total_anunciado)
