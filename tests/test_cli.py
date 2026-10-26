"""Grupo 5 (coleta) · A linha de comando roda sem pedir nada e sinaliza o resultado no código de saída."""

import os
import subprocess
import sys

from servidor_falso import CAMINHO_ARQUIVO, despesas_ficticias, montar_api


def rodar_coleta(servidor, pasta):
    return subprocess.run(
        [
            sys.executable, "-m", "ceap", "coletar",
            "--pasta-dados", str(pasta),
            "--url-api", servidor.url,
            "--url-arquivo-anual", f"{servidor.url}{CAMINHO_ARQUIVO}",
        ],
        stdin=subprocess.DEVNULL,  # se o código pedisse entrada, receberia EOF e falharia
        capture_output=True,
        encoding="utf-8",
        env={**os.environ, "PYTHONUTF8": "1"},
        timeout=60,
        cwd=pasta,
    )


def test_coletar_sem_entrada_do_usuario_termina_com_codigo_0(servidor, tmp_path):
    montar_api(servidor, {1: despesas_ficticias(2)})
    resultado = rodar_coleta(servidor, tmp_path)
    assert resultado.returncode == 0, resultado.stderr
    assert (tmp_path / "raw" / "manifesto_2025.json").exists()
    assert "snapshot gravado" in resultado.stderr


def test_erro_permanente_termina_com_codigo_1_e_mensagem_clara(servidor, tmp_path):
    servidor.rotas["/deputados"] = lambda query: (400, {}, b"{}")
    resultado = rodar_coleta(servidor, tmp_path)
    assert resultado.returncode == 1
    assert "HTTP 400" in resultado.stderr
    assert not (tmp_path / "raw" / "manifesto_2025.json").exists()
