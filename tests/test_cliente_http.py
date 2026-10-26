"""Grupo 4 · Erros HTTP: falha transitória ganha nova tentativa; falha permanente para na hora."""

import json
import socket
import time
from decimal import Decimal

import pytest

from ceap.cliente import ClienteCamara
from ceap.erros import ErroContrato, ErroHTTPPermanente, ErroTransitorioEsgotado

OK = (200, {"x-total-count": "1"}, json.dumps({"dados": [{"id": 1}], "links": []}).encode())


def sequencia(*respostas):
    """Rota que devolve as respostas na ordem; a última se repete."""
    fila = list(respostas)

    def responder(query):
        resposta = fila.pop(0) if len(fila) > 1 else fila[0]
        return resposta() if callable(resposta) else resposta

    return responder


def test_timeout_seguido_de_sucesso_faz_nova_tentativa(servidor, cliente, esperas):
    def lenta():
        time.sleep(0.8)  # mais que o timeout de 0,3 s do cliente
        return OK

    servidor.rotas["/x"] = sequencia(lenta, OK)
    assert cliente.pagina("/x").dados == [{"id": 1}]
    assert len(servidor.chamadas_em("/x")) == 2
    assert esperas == [0.01]


@pytest.mark.parametrize("status", [500, 502, 503])
def test_5xx_seguido_de_sucesso_faz_nova_tentativa(servidor, cliente, esperas, status):
    servidor.rotas["/x"] = sequencia((status, {}, b""), (status, {}, b""), OK)
    cliente.pagina("/x")
    assert len(servidor.chamadas_em("/x")) == 3
    assert esperas == [0.01, 0.02]  # a espera dobra a cada tentativa


def test_429_respeita_o_retry_after(servidor, cliente, esperas):
    servidor.rotas["/x"] = sequencia((429, {"Retry-After": "3"}, b""), OK)
    cliente.pagina("/x")
    assert esperas == [3.0]


def test_falha_que_persiste_esgota_as_tentativas(servidor, cliente, esperas):
    servidor.rotas["/x"] = sequencia((503, {}, b""))
    with pytest.raises(ErroTransitorioEsgotado, match="HTTP 503"):
        cliente.pagina("/x")
    assert len(servidor.chamadas_em("/x")) == cliente.max_tentativas
    assert len(esperas) == cliente.max_tentativas - 1


def test_rede_indisponivel_esgota_as_tentativas(esperas):
    with socket.socket() as reserva:  # descobre uma porta livre e a deixa fechada
        reserva.bind(("127.0.0.1", 0))
        porta = reserva.getsockname()[1]
    cliente = ClienteCamara(
        base_url=f"http://127.0.0.1:{porta}", timeout_s=0.3, espera_base_s=0.01, dormir=esperas.append
    )
    with pytest.raises(ErroTransitorioEsgotado):
        cliente.pagina("/x")
    assert len(esperas) == cliente.max_tentativas - 1


@pytest.mark.parametrize("status", [400, 404])
def test_4xx_falha_na_hora_sem_nova_tentativa(servidor, cliente, esperas, status):
    servidor.rotas["/x"] = sequencia((status, {}, b"{}"))
    with pytest.raises(ErroHTTPPermanente) as erro:
        cliente.pagina("/x", {"ano": "abc"})
    assert erro.value.status == status
    assert "ano=abc" in str(erro.value)
    assert len(servidor.chamadas_em("/x")) == 1
    assert esperas == []


def test_status_inesperado_e_erro_de_contrato(servidor, cliente):
    servidor.rotas["/x"] = sequencia((204, {}, b""))
    with pytest.raises(ErroContrato, match="HTTP 204"):
        cliente.pagina("/x")


@pytest.mark.parametrize(
    "corpo, trecho",
    [
        (b"<html>manutencao</html>", "JSON"),
        (json.dumps({"dados": []}).encode(), "'dados' e 'links'"),
        (json.dumps([1, 2]).encode(), "'dados' e 'links'"),
    ],
)
def test_corpo_fora_do_contrato(servidor, cliente, corpo, trecho):
    servidor.rotas["/x"] = sequencia((200, {}, corpo))
    with pytest.raises(ErroContrato, match=trecho):
        cliente.pagina("/x")


def test_total_anunciado_nao_numerico_e_erro_de_contrato(servidor, cliente):
    servidor.rotas["/x"] = sequencia((200, {"x-total-count": "muitos"}, OK[2]))
    with pytest.raises(ErroContrato, match="x-total-count"):
        cliente.pagina("/x")


def test_valores_chegam_como_decimal_sem_passar_por_float(servidor, cliente):
    corpo = b'{"dados": [{"valorLiquido": 2293.43, "valorGlosa": 0.29}], "links": []}'
    servidor.rotas["/x"] = sequencia((200, {"x-total-count": "1"}, corpo))
    registro = cliente.pagina("/x").dados[0]
    assert isinstance(registro["valorLiquido"], Decimal)
    # Com float, 2293.43 * 100 dá 229342.99999999997 e 0.29 * 100 dá 28.999999999999996.
    assert registro["valorLiquido"] * 100 == 229343
    assert registro["valorGlosa"] * 100 == 29
