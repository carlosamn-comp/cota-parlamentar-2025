"""Ensaio da entrega num clone limpo do último commit (só biblioteca padrão).

Uso: python .claude/skills/ensaio-entrega/ensaio.py [--manter]
Sai com código 0 se todas as verificações passarem e 1 se alguma falhar.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Callable
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
# Nada disto pode ir para o repositório da entrega.
PROIBIDOS = ("referencias-skill", "avaliacao-fonte", "PROMPT-PLANO", "Desafio Tecnico", "Desafio-Tecnico")
OBRIGATORIOS = ("README.md", "requirements.txt", "notebooks/analise.ipynb", "docs/metodologia.md",
                "docs/problemas.md", "docs/processo-e-ia.md", "docs/requisitos.md")

resultados: list[tuple[str, bool, str]] = []


def verificar(nome: str, funcao: Callable[[], str]) -> bool:
    """Roda uma verificação; a função devolve o detalhe ou levanta AssertionError com o motivo."""
    try:
        detalhe = funcao()
        resultados.append((nome, True, detalhe))
        return True
    except (AssertionError, subprocess.CalledProcessError) as erro:
        motivo = str(erro) or type(erro).__name__
        if isinstance(erro, subprocess.CalledProcessError):
            motivo = f"comando falhou ({erro.returncode}): {(erro.stderr or erro.stdout or '')[-400:].strip()}"
        resultados.append((nome, False, motivo))
        return False


def rodar(comando: list[str], pasta: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(comando, cwd=pasta, check=True, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)


def python_do_venv(venv: Path) -> Path:
    windows = venv / "Scripts" / "python.exe"
    return windows if windows.exists() else venv / "bin" / "python"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manter", action="store_true", help="não apaga a pasta temporária")
    manter = parser.parse_args().manter

    temporaria = Path(tempfile.mkdtemp(prefix="ensaio-entrega-"))
    clone = temporaria / "repo"
    try:
        def repositorio_limpo() -> str:
            pendentes = rodar(["git", "status", "--porcelain"], RAIZ).stdout.strip()
            assert not pendentes, f"alterações não commitadas: {pendentes.splitlines()[:5]}"
            return "sem alterações pendentes"

        def conteudo_permitido() -> str:
            arquivos = rodar(["git", "ls-files"], RAIZ).stdout.splitlines()
            ruins = [a for a in arquivos if a.lower().endswith(".pdf") or any(p in a for p in PROIBIDOS)]
            assert not ruins, f"arquivos proibidos no repositório: {ruins}"
            return f"{len(arquivos)} arquivos versionados, nenhum proibido"

        def entregaveis() -> str:
            rodar(["git", "clone", "--quiet", str(RAIZ), str(clone)], temporaria)
            faltando = [a for a in OBRIGATORIOS if not (clone / a).exists()]
            assert not faltando, f"faltando no último commit: {faltando}"
            notebook = json.loads((clone / "notebooks/analise.ipynb").read_text(encoding="utf-8"))
            com_saida = sum(1 for c in notebook["cells"] if c["cell_type"] == "code" and c.get("outputs"))
            assert com_saida, "o notebook commitado não tem saídas"
            return f"todos presentes; {com_saida} células com saída no notebook commitado"

        def instalacao() -> str:
            rodar([sys.executable, "-m", "venv", str(temporaria / "venv")], temporaria)
            python = python_do_venv(temporaria / "venv")
            rodar([str(python), "-m", "pip", "install", "--quiet", "-r", "requirements.txt"], clone)
            versao = rodar([str(python), "--version"], clone).stdout.strip()
            return f"requirements instalado num ambiente novo ({versao})"

        def testes() -> str:
            python = python_do_venv(temporaria / "venv")
            relatorio = temporaria / "pytest.xml"
            subprocess.run([str(python), "-m", "pytest", "-q", "-ra", f"--junitxml={relatorio}"],
                           cwd=clone, capture_output=True, text=True, stdin=subprocess.DEVNULL)
            assert relatorio.exists(), "o pytest não gerou relatório"
            suite = ET.parse(relatorio).getroot()
            suite = suite if suite.tag == "testsuite" else suite.find("testsuite")
            contagem = {chave: int(suite.get(chave, 0)) for chave in ("tests", "failures", "errors", "skipped")}
            # No JUnit, xfail aparece como skipped: a regra "nenhum pulado" cobre os dois.
            problemas = {k: v for k, v in contagem.items() if k != "tests" and v}
            assert contagem["tests"] > 0 and not problemas, f"testes com problema: {contagem}"
            return f"{contagem['tests']} testes, nenhum falhado, com erro ou pulado"

        def notebook() -> str:
            python = python_do_venv(temporaria / "venv")
            saida = temporaria / "executado.ipynb"
            rodar([str(python), "-m", "jupyter", "nbconvert", "--to", "notebook", "--execute",
                   "notebooks/analise.ipynb", "--output", str(saida)], clone)
            executado = json.loads(saida.read_text(encoding="utf-8"))
            erros = [o.get("ename") for c in executado["cells"] if c["cell_type"] == "code"
                     for o in c.get("outputs", []) if o.get("output_type") == "error"]
            assert not erros, f"células com erro: {erros}"
            return "executado do início ao fim, sem erros"

        verificar("1. Repositório local", repositorio_limpo)
        verificar("2. Conteúdo proibido", conteudo_permitido)
        if verificar("3. Entregáveis mínimos", entregaveis) and verificar("4. Instalação limpa", instalacao):
            verificar("5. Testes", testes)
            verificar("6. Notebook", notebook)
    finally:
        if manter:
            print(f"Pasta temporária mantida em: {temporaria}")
        else:
            shutil.rmtree(temporaria, ignore_errors=True)

    print("\nVerificação                 Resultado  Detalhe")
    for nome, passou, detalhe in resultados:
        print(f"{nome:<27} {'PASSOU' if passou else 'FALHOU':<10} {detalhe}")
    passaram = all(passou for _, passou, _ in resultados) and len(resultados) == 6
    print(f"\n{'ENSAIO OK' if passaram else 'ENSAIO COM FALHAS'}: {sum(p for _, p, _ in resultados)}/6 verificações passaram")
    return 0 if passaram else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main())
