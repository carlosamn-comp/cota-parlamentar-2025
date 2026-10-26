from collections.abc import Iterator

import pytest
from servidor_falso import ServidorFalso

from ceap.cliente import ClienteCamara


@pytest.fixture
def servidor() -> Iterator[ServidorFalso]:
    servidor = ServidorFalso()
    yield servidor
    servidor.fechar()


@pytest.fixture
def esperas() -> list[float]:
    return []


@pytest.fixture
def cliente(servidor: ServidorFalso, esperas: list[float]) -> ClienteCamara:
    # Timeout curto e espera registrada em lista: os testes de nova tentativa não dormem.
    return ClienteCamara(
        base_url=servidor.url, timeout_s=0.3, espera_base_s=0.01, dormir=esperas.append
    )
