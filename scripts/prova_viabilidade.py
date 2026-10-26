"""Prova de viabilidade (B1) da coleta das despesas da CEAP 2025.

Mede, numa amostra fixa de deputados da legislatura 57, se a API entrega todos os
registros anunciados, quanto tempo a coleta leva e como a resposta se comporta sem
`idLegislatura`. Depois confere a estrutura do arquivo anual oficial, que será a
segunda fonte da conferência (subpergunta 5).

Uso: python scripts/prova_viabilidade.py
Saída: data/poc/resultado.json e um resumo no terminal. Não pede nenhuma entrada.
"""

from __future__ import annotations

import io
import json
import random
import statistics
import time
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import pandas as pd
import requests

API = "https://dadosabertos.camara.leg.br/api/v2"
URL_ARQUIVO_ANUAL = "https://www.camara.leg.br/cotas/Ano-2025.csv.zip"
ANO = 2025
LEGISLATURA = 57
ITENS_POR_PAGINA = 100
TAMANHO_AMOSTRA = 20
SEMENTE = 42
DEPUTADO_REFERENCIA = 204536  # usado nas verificações manuais anteriores
TIMEOUT_S = 30

RAIZ = Path(__file__).resolve().parent.parent
PASTA_SAIDA = RAIZ / "data" / "poc"
PASTA_EXTERNO = RAIZ / "data" / "externo"

Params = dict[str, str | int]


@dataclass
class ClienteMedido:
    """Faz GETs na API e guarda o tempo de cada um para estimar a coleta completa."""

    sessao: requests.Session = field(default_factory=requests.Session)
    tempos_ms: list[float] = field(default_factory=list)

    def get(self, url: str, params: Params | None = None) -> requests.Response:
        inicio = time.perf_counter()
        resposta = self.sessao.get(
            url, params=params, timeout=TIMEOUT_S, headers={"Accept": "application/json"}
        )
        self.tempos_ms.append((time.perf_counter() - inicio) * 1000)
        resposta.raise_for_status()
        return resposta


def ler_json(resposta: requests.Response) -> dict[str, Any]:
    # Decodifica como UTF-8 explicitamente e lê números como Decimal: o float
    # nunca chega a existir (decisão dos centavos).
    return json.loads(resposta.content.decode("utf-8"), parse_float=Decimal)


def como_decimal(valor: Decimal | int | None) -> Decimal | None:
    # parse_float só atua em números com ponto; um "150" no JSON chega como int.
    return valor if valor is None or isinstance(valor, Decimal) else Decimal(valor)


def casas_decimais(valor: Decimal | None) -> int:
    return 0 if valor is None else max(0, -int(valor.as_tuple().exponent))


def proxima_pagina(corpo: dict[str, Any]) -> str | None:
    return next((link["href"] for link in corpo.get("links", []) if link["rel"] == "next"), None)


def listar_deputados(cliente: ClienteMedido) -> tuple[list[dict[str, Any]], int]:
    """Devolve as linhas da lista da legislatura e o total anunciado na página 1."""
    resposta = cliente.get(
        f"{API}/deputados", {"idLegislatura": LEGISLATURA, "itens": ITENS_POR_PAGINA}
    )
    anunciado = int(resposta.headers["x-total-count"])
    corpo = ler_json(resposta)
    linhas = list(corpo["dados"])
    while url := proxima_pagina(corpo):
        corpo = ler_json(cliente.get(url))
        linhas.extend(corpo["dados"])
    return linhas, anunciado


def coletar_despesas(cliente: ClienteMedido, id_deputado: int) -> dict[str, Any]:
    """Coleta todas as páginas de um deputado e compara com o x-total-count da página 1."""
    url = f"{API}/deputados/{id_deputado}/despesas"
    resposta = cliente.get(
        url, {"ano": ANO, "idLegislatura": LEGISLATURA, "itens": ITENS_POR_PAGINA}
    )
    # O total só é confiável na página 1: numa página além da última ele vem 0.
    anunciado = int(resposta.headers["x-total-count"])
    corpo = ler_json(resposta)
    registros = list(corpo["dados"])
    paginas = 1
    while url_proxima := proxima_pagina(corpo):
        corpo = ler_json(cliente.get(url_proxima))
        registros.extend(corpo["dados"])
        paginas += 1
    valores = [
        como_decimal(r.get(chave))
        for r in registros
        for chave in ("valorDocumento", "valorGlosa", "valorLiquido")
    ]
    liquidos = [como_decimal(r.get("valorLiquido")) for r in registros]
    return {
        "id": id_deputado,
        "anunciado": anunciado,
        "recebido": len(registros),
        "paginas": paginas,
        "soma_liquido_centavos": sum(int(v * 100) for v in liquidos if v is not None),
        "valores_nulos": sum(v is None for v in valores),
        "valores_com_mais_de_2_casas": sum(casas_decimais(v) > 2 for v in valores),
    }


def total_sem_legislatura(cliente: ClienteMedido, id_deputado: int) -> int:
    resposta = cliente.get(
        f"{API}/deputados/{id_deputado}/despesas", {"ano": ANO, "itens": 1}
    )
    return int(resposta.headers["x-total-count"])


def baixar_arquivo_anual() -> Path:
    destino = PASTA_EXTERNO / Path(URL_ARQUIVO_ANUAL).name
    if not destino.exists():
        PASTA_EXTERNO.mkdir(parents=True, exist_ok=True)
        resposta = requests.get(URL_ARQUIVO_ANUAL, timeout=120)
        resposta.raise_for_status()
        destino.write_bytes(resposta.content)
    return destino


def ler_arquivo_anual(caminho: Path) -> pd.DataFrame:
    with zipfile.ZipFile(caminho) as pacote:
        nome_csv = next(n for n in pacote.namelist() if n.lower().endswith(".csv"))
        bruto = pacote.read(nome_csv)
    texto = bruto.decode("utf-8-sig")
    cabecalho = texto.split("\n", 1)[0]
    separador = ";" if cabecalho.count(";") > cabecalho.count(",") else ","
    # Tudo como texto: tipos são decididos na etapa de preparação, não aqui.
    return pd.read_csv(io.StringIO(texto), sep=separador, dtype=str, keep_default_na=False)


def conferir_com_arquivo(anual: pd.DataFrame, amostra: list[dict[str, Any]]) -> dict[str, Any]:
    coluna_id = "ideCadastro" if "ideCadastro" in anual.columns else None
    resultado: dict[str, Any] = {
        "colunas": list(anual.columns),
        "linhas": len(anual),
        "coluna_id_deputado": coluna_id,
    }
    if coluna_id is None or "vlrLiquido" not in anual.columns:
        resultado["conferencia"] = "colunas esperadas ausentes; ver lista de colunas"
        return resultado

    resultado["linhas_sem_id_deputado"] = int((anual[coluna_id].str.strip() == "").sum())
    if "numAno" in anual.columns:
        resultado["anos_presentes"] = sorted(anual["numAno"].unique().tolist())
    centavos = anual["vlrLiquido"].map(lambda v: int(Decimal(v.replace(",", ".")) * 100) if v else 0)
    por_id = (
        anual.assign(centavos=centavos)
        .groupby(coluna_id)
        .agg(linhas=("centavos", "size"), soma=("centavos", "sum"))
    )
    diferencas = []
    for item in amostra:
        chave = str(item["id"])
        linhas = int(por_id.loc[chave, "linhas"]) if chave in por_id.index else 0
        soma = int(por_id.loc[chave, "soma"]) if chave in por_id.index else 0
        if linhas != item["recebido"] or soma != item["soma_liquido_centavos"]:
            diferencas.append(
                {"id": item["id"], "api": [item["recebido"], item["soma_liquido_centavos"]],
                 "arquivo": [linhas, soma]}
            )
    resultado["deputados_da_amostra_com_diferenca"] = diferencas
    return resultado


def main() -> int:
    cliente = ClienteMedido()
    inicio = time.perf_counter()

    linhas, anunciado_lista = listar_deputados(cliente)
    ids = sorted({linha["id"] for linha in linhas})
    sorteio = random.Random(SEMENTE).sample([i for i in ids if i != DEPUTADO_REFERENCIA], TAMANHO_AMOSTRA - 1)
    amostra_ids = sorted(sorteio + [DEPUTADO_REFERENCIA])

    amostra = [coletar_despesas(cliente, i) for i in amostra_ids]
    sem_legislatura = {i: total_sem_legislatura(cliente, i) for i in amostra_ids[:5]}
    limite = len(ler_json(cliente.get(
        f"{API}/deputados/{DEPUTADO_REFERENCIA}/despesas",
        {"ano": ANO, "idLegislatura": LEGISLATURA, "itens": 500},
    ))["dados"])
    duracao_s = time.perf_counter() - inicio

    paginas_por_deputado = statistics.mean(item["paginas"] for item in amostra)
    tempo_medio_ms = statistics.mean(cliente.tempos_ms)
    requisicoes_estimadas = 1 + len(linhas) // ITENS_POR_PAGINA + round(paginas_por_deputado * len(ids))

    anual = ler_arquivo_anual(baixar_arquivo_anual())
    resultado = {
        "executado_em_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "lista_deputados": {"linhas": len(linhas), "anunciado": anunciado_lista, "ids_distintos": len(ids)},
        "amostra_ids": amostra_ids,
        "amostra": amostra,
        "deputados_com_contagem_divergente": [a["id"] for a in amostra if a["anunciado"] != a["recebido"]],
        "deputados_sem_despesa_2025": [a["id"] for a in amostra if a["recebido"] == 0],
        "valores_com_mais_de_2_casas": sum(a["valores_com_mais_de_2_casas"] for a in amostra),
        "valores_nulos": sum(a["valores_nulos"] for a in amostra),
        "total_sem_idLegislatura_5_primeiros": sem_legislatura,
        "registros_devolvidos_com_itens_500": limite,
        "requisicoes": len(cliente.tempos_ms),
        "tempo_medio_ms": round(tempo_medio_ms),
        "tempo_p90_ms": round(statistics.quantiles(cliente.tempos_ms, n=10)[-1]),
        "duracao_amostra_s": round(duracao_s, 1),
        "estimativa_coleta_completa": {
            "requisicoes": requisicoes_estimadas,
            "minutos": round(requisicoes_estimadas * tempo_medio_ms / 60000, 1),
        },
        "arquivo_anual": conferir_com_arquivo(anual, amostra),
    }

    PASTA_SAIDA.mkdir(parents=True, exist_ok=True)
    (PASTA_SAIDA / "resultado.json").write_text(
        json.dumps(resultado, ensure_ascii=False, indent=2, default=str), encoding="utf-8"
    )
    print(json.dumps({k: v for k, v in resultado.items() if k not in ("amostra", "arquivo_anual")},
                     ensure_ascii=False, indent=2, default=str))
    arquivo = resultado["arquivo_anual"]
    print(json.dumps({k: v for k, v in arquivo.items()}, ensure_ascii=False, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
