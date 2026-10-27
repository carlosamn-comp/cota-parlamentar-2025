"""Exceções do pipeline. Toda falha vira uma destas, com uma mensagem que diz onde ocorreu."""


class ErroColeta(Exception):
    """Base de todos os erros da coleta."""


class ErroHTTPPermanente(ErroColeta):
    """Resposta 4xx: repetir a mesma requisição não resolve."""

    def __init__(self, status: int, url: str) -> None:
        super().__init__(f"HTTP {status} em {url}; erro permanente, sem nova tentativa")
        self.status = status
        self.url = url


class ErroTransitorioEsgotado(ErroColeta):
    """Timeout, falha de rede, 429 ou 5xx que persistiram em todas as tentativas."""

    def __init__(self, url: str, tentativas: int, causa: str) -> None:
        super().__init__(f"{url} falhou {tentativas} vezes; última causa: {causa}")
        self.url = url
        self.tentativas = tentativas


class ErroContrato(ErroColeta):
    """A resposta não tem o formato esperado: JSON inválido, campo ou cabeçalho ausente."""


class ColetaIncompleta(ErroColeta):
    """Os dados recebidos não fecham com o que a fonte anuncia."""


class RetomadaIncompativel(ErroColeta):
    """Há uma coleta interrompida com outro recorte (ano, legislatura ou endereço)."""


class ErroDados(Exception):
    """Os dados não passam numa conferência: snapshot, arquivo anual, referência ou valor."""
