"""As 4 figuras do notebook, num padrão visual único.

Padrão: uma cor de destaque e cinza para o resto; marcas finas; grade em linha fina e
discreta; título com a conclusão, subtítulo com métrica e período, rodapé com a fonte.
Cores da paleta de referência validada para daltonismo (azul e laranja, ΔE 24,7).
"""

from __future__ import annotations

import textwrap
from collections.abc import Sequence
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, PercentFormatter

from ceap.analise import Concentracao, formatar_percentual, formatar_reais

SUPERFICIE = "#fcfcfb"
TINTA = "#0b0b0b"
TINTA_SECUNDARIA = "#52514e"
TINTA_SUAVE = "#898781"
GRADE = "#e1e0d9"
EIXO = "#c3c2b7"
DESTAQUE = "#2a78d6"  # série 1 (azul)
SEGUNDA_SERIE = "#eb6834"  # série 2 (laranja)
APAGADO = "#d6d5ce"  # barras que o texto não comenta
LAVAGEM = "#f0efec"  # faixa de fundo (recesso)

TAMANHO = (9.0, 5.2)


def aplicar_estilo() -> None:
    plt.rcParams.update(
        {
            # DejaVu Sans vem com o matplotlib: a figura sai igual em qualquer máquina.
            "font.family": "DejaVu Sans",
            # Sem isso, dois "R$" no mesmo texto viram uma fórmula matemática em itálico.
            "text.parse_math": False,
            "font.size": 10,
            "figure.facecolor": SUPERFICIE,
            "axes.facecolor": SUPERFICIE,
            "axes.edgecolor": EIXO,
            "axes.labelcolor": TINTA_SECUNDARIA,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.grid": False,
            "grid.color": GRADE,
            "grid.linewidth": 0.8,
            "xtick.color": TINTA_SUAVE,
            "ytick.color": TINTA_SUAVE,
            "xtick.labelcolor": TINTA_SECUNDARIA,
            "ytick.labelcolor": TINTA_SECUNDARIA,
            "savefig.facecolor": SUPERFICIE,
        }
    )


def figura_categorias(
    tabela: pd.DataFrame, titulo: str, subtitulo: str, rodape: str, destaque: Sequence[str] = ()
) -> Figure:
    """Barras horizontais ordenadas: valor e participação por categoria."""
    figura, eixo = _nova_figura(titulo, subtitulo, rodape, esquerda=0.30)
    ordem = tabela.iloc[::-1]  # a maior no topo
    cores = [DESTAQUE if not destaque or nome in destaque else APAGADO for nome in ordem["categoria"]]
    valores = ordem["centavos"] / 100
    rotulos = [textwrap.fill(nome, 32) for nome in ordem["categoria"]]
    eixo.barh(rotulos, valores, height=0.62, color=cores, edgecolor=SUPERFICIE, linewidth=2)
    folga = valores.max() * 0.015
    for posicao, (valor, centavos, fracao) in enumerate(zip(valores, ordem["centavos"], ordem["participacao"])):
        rotulo = f"{formatar_reais(int(centavos), compacto=True)} · {formatar_percentual(fracao)}"
        eixo.text(max(valor, 0) + folga, posicao, rotulo, va="center", color=TINTA_SECUNDARIA, fontsize=9)
    eixo.set_xlim(0, valores.max() * 1.28)
    eixo.xaxis.set_visible(False)
    eixo.spines["bottom"].set_visible(False)
    eixo.tick_params(axis="y", length=0, labelsize=9)
    return figura


def figura_mensal(tabela: pd.DataFrame, titulo: str, subtitulo: str, rodape: str) -> Figure:
    """Linha mensal do valor líquido, com o recesso de janeiro sombreado."""
    figura, eixo = _nova_figura(titulo, subtitulo, rodape)
    x = np.arange(1, 13)
    milhoes = tabela["centavos"].to_numpy() / 100 / 1e6
    eixo.axvspan(0.5, 1.5, color=LAVAGEM, zorder=0)
    eixo.text(1, milhoes.max() * 1.12, "recesso", ha="center", color=TINTA_SUAVE, fontsize=8.5)
    eixo.plot(x, milhoes, color=DESTAQUE, linewidth=2, solid_capstyle="round", zorder=3)
    eixo.scatter(x, milhoes, s=36, color=DESTAQUE, edgecolor=SUPERFICIE, linewidth=2, zorder=4)
    # Rótulo só nos extremos: o mínimo abaixo do ponto, o máximo acima.
    for indice, deslocamento in ((int(np.argmin(milhoes)), -18), (int(np.argmax(milhoes)), 10)):
        rotulo = formatar_reais(int(tabela["centavos"].iloc[indice]), compacto=True)
        eixo.annotate(rotulo, (x[indice], milhoes[indice]), xytext=(0, deslocamento),
                      textcoords="offset points", ha="center", color=TINTA, fontsize=9)
    eixo.set_xticks(x, tabela["nome"])
    eixo.set_xlim(0.5, 12.5)
    eixo.set_ylim(0, milhoes.max() * 1.22)
    eixo.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f} mi"))
    eixo.set_ylabel("R$ por mês")
    eixo.grid(axis="y")
    eixo.set_axisbelow(True)
    eixo.tick_params(length=0)
    return figura


def figura_concentracao(
    series: dict[str, Concentracao], titulo: str, subtitulo: str, rodape: str, marca: float = 0.8
) -> Figure:
    """Curvas de participação acumulada; marca onde cada uma atinge `marca` do valor."""
    figura, eixo = _nova_figura(titulo, subtitulo, rodape)
    for (nome, dados), cor in zip(series.items(), (DESTAQUE, SEGUNDA_SERIE)):
        curva = dados.curva
        eixo.plot(curva["fracao_fornecedores"], curva["fracao_valor"], color=cor, linewidth=2, label=nome)
        necessarios = dados.fornecedores_para(marca)
        x_marca = necessarios / dados.fornecedores
        eixo.scatter([x_marca], [marca], s=40, color=cor, edgecolor=SUPERFICIE, linewidth=2, zorder=4)
        eixo.annotate(
            f"{formatar_percentual(x_marca)} dos fornecedores",
            (x_marca, marca), xytext=(12, -4 if cor == DESTAQUE else -18), textcoords="offset points",
            color=TINTA_SECUNDARIA, fontsize=9, va="center",
        )
    eixo.axhline(marca, color=EIXO, linewidth=0.8, zorder=0)
    eixo.text(1.0, marca + 0.02, f"{formatar_percentual(marca, 0)} do valor", ha="right",
              color=TINTA_SUAVE, fontsize=8.5)
    eixo.set_xlim(0, 1)
    eixo.set_ylim(0, 1.02)
    eixo.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    eixo.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    eixo.set_xlabel("Fornecedores, do maior para o menor (acumulado)")
    eixo.set_ylabel("Valor líquido acumulado")
    eixo.grid(axis="y")
    eixo.set_axisbelow(True)
    eixo.tick_params(length=0)
    eixo.legend(frameon=False, loc="lower right", labelcolor=TINTA_SECUNDARIA)
    return figura


def figura_distribuicao(
    valores_centavos: pd.Series, titulo: str, subtitulo: str, rodape: str, ate_mil: int = 130
) -> Figure:
    """Histograma do valor por deputado-mês, com a mediana marcada.

    A escala vai de 0 a `ate_mil` mil reais; quantos valores ficaram fora dela é
    informado no próprio gráfico, para a cauda não sumir sem aviso.
    """
    figura, eixo = _nova_figura(titulo, subtitulo, rodape)
    mil = valores_centavos.to_numpy() / 100 / 1000
    largura = 5
    eixo.hist(mil, bins=np.arange(0, ate_mil + largura, largura), color=DESTAQUE,
              edgecolor=SUPERFICIE, linewidth=1.5)
    abaixo, acima = int((mil < 0).sum()), int((mil > ate_mil).sum())
    if abaixo or acima:
        eixo.text(1, 0.6, f"Fora da escala:\n{acima} acima de R$ {ate_mil} mil\n{abaixo} negativos",
                  transform=eixo.transAxes, ha="right", va="top", color=TINTA_SUAVE, fontsize=8.5)
    mediana_centavos = int(np.median(valores_centavos))
    mediana = mediana_centavos / 100 / 1000
    eixo.axvline(mediana, color=TINTA_SECUNDARIA, linewidth=1)
    eixo.annotate(f"mediana: {formatar_reais(mediana_centavos, compacto=True)}", (mediana, 1),
                  xycoords=("data", "axes fraction"), xytext=(6, -2), textcoords="offset points",
                  va="top", color=TINTA, fontsize=9)
    eixo.set_xlim(0, ate_mil + largura)
    eixo.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:.0f} mil"))
    eixo.set_xlabel("R$ no mês (faixas de R$ 5 mil)")
    eixo.set_ylabel("Deputado-meses")
    eixo.grid(axis="y")
    eixo.set_axisbelow(True)
    eixo.tick_params(length=0)
    return figura


def salvar(figura: Figure, pasta: Path, nome: str) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta / f"{nome}.png"
    figura.savefig(caminho, dpi=200)
    return caminho


def _nova_figura(titulo: str, subtitulo: str, rodape: str, esquerda: float = 0.09) -> tuple[Figure, plt.Axes]:
    # Margens fixas: título e subtítulo alinhados à esquerda da figura, rodapé embaixo.
    figura = plt.figure(figsize=TAMANHO)
    eixo = figura.add_axes((esquerda, 0.17, 0.97 - esquerda, 0.62))
    figura.text(0.02, 0.95, titulo, fontsize=13.5, fontweight="bold", color=TINTA, va="top")
    figura.text(0.02, 0.885, subtitulo, fontsize=10, color=TINTA_SECUNDARIA, va="top")
    figura.text(0.02, 0.025, rodape, fontsize=8, color=TINTA_SUAVE, va="bottom")
    return figura, eixo
