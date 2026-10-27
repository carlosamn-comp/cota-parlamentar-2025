"""As figuras do notebook, num padrão visual único.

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
from matplotlib.axes import Axes
from matplotlib.figure import Figure
from matplotlib.ticker import FuncFormatter, PercentFormatter

from ceap.analise import Concentracao
from ceap.formatacao import formatar_inteiro, formatar_percentual, formatar_reais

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
    """Estilo comum a todas as figuras. Chamar uma vez, antes de desenhar."""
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
    for posicao, (valor, centavos, fracao) in enumerate(
        zip(valores, ordem["centavos"], ordem["participacao"], strict=True)
    ):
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
    # Só janeiro fica inteiro no recesso (23/12 a 1º/2 e 18 a 31/7, Constituição, art. 57);
    # sombrear pedaços de julho e dezembro sugeriria um efeito que a figura não mostra.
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
    _grade_horizontal(eixo)
    return figura


def figura_concentracao(
    series: dict[str, Concentracao], titulo: str, subtitulo: str, rodape: str, marca: float = 0.8,
    ate: float = 1.0,
) -> Figure:
    """Curvas de participação acumulada; marca onde cada uma atinge `marca` do valor.

    Aceita até duas séries, uma para cada cor validada para daltonismo. Com `ate` < 1, o
    eixo x mostra só os maiores fornecedores, onde a curva sobe; o que fica à direita
    (quantos fornecedores e quanto do valor) é informado no gráfico.
    """
    if len(series) > 2:
        raise ValueError("a paleta validada tem duas cores: no máximo duas séries")
    figura, eixo = _nova_figura(titulo, subtitulo, rodape)
    for (nome, dados), cor in zip(series.items(), (DESTAQUE, SEGUNDA_SERIE), strict=False):
        curva = dados.curva
        eixo.plot(curva["fracao_fornecedores"], curva["fracao_valor"], color=cor, linewidth=2, label=nome)
        necessarios = dados.fornecedores_para(marca)
        x_marca = necessarios / dados.fornecedores
        eixo.scatter([x_marca], [marca], s=40, color=cor, edgecolor=SUPERFICIE, linewidth=2, zorder=4)
        # A primeira curva sobe antes: o rótulo dela vai acima e à esquerda do ponto, e o da
        # segunda, abaixo e à direita, onde nenhuma das duas linhas passa.
        primeira = cor == DESTAQUE
        eixo.annotate(
            f"{formatar_percentual(x_marca)} dos fornecedores",
            (x_marca, marca), xytext=(-8, 8) if primeira else (8, -8), textcoords="offset points",
            color=TINTA_SECUNDARIA, fontsize=9, ha="right" if primeira else "left",
            va="bottom" if primeira else "top",
        )
    eixo.axhline(marca, color=EIXO, linewidth=0.8, zorder=0)
    eixo.text(ate, marca + 0.02, f"{formatar_percentual(marca, 0)} do valor", ha="right",
              color=TINTA_SUAVE, fontsize=8.5)
    if ate < 1:
        fora = []
        for nome, dados in series.items():
            mostrados = int(ate * dados.fornecedores)
            restantes = dados.fornecedores - mostrados
            fracao_restante = 1 - (float(dados.acumulado.iloc[mostrados - 1]) if mostrados else 0.0)
            fora.append(f"{nome}: {formatar_inteiro(restantes)} fornecedores, "
                        f"{formatar_percentual(fracao_restante)} do valor")
        eixo.text(0.99, 0.42, f"À direita de {formatar_percentual(ate, 0)}, fora do gráfico:\n" + "\n".join(fora),
                  transform=eixo.transAxes, ha="right", va="top", color=TINTA_SUAVE, fontsize=8.5)
    eixo.set_xlim(0, ate)
    eixo.set_ylim(0, 1.02)
    eixo.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    eixo.yaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    eixo.set_xlabel("Fornecedores, do maior para o menor (acumulado)")
    eixo.set_ylabel("Valor líquido acumulado")
    _grade_horizontal(eixo)
    eixo.legend(frameon=False, loc="lower right", labelcolor=TINTA_SECUNDARIA)
    return figura


def figura_uso_do_teto(
    series: dict[str, pd.Series], titulo: str, subtitulo: str, rodape: str,
    de: float = 0.4, ate: float = 1.15,
) -> Figure:
    """Histogramas das despesas de cada deputado como fração do teto-base anual (100% marcado).

    Recebe exatamente duas séries: a primeira é desenhada em barras, a segunda só pelo
    contorno, para as duas continuarem legíveis quando se sobrepõem. A escala vai de `de`
    a `ate`; quantos deputados ficaram fora dela é informado no gráfico, para nenhum sumir
    sem aviso.
    """
    if len(series) != 2:
        raise ValueError("a figura compara exatamente duas séries: uma em barras e outra em contorno")
    figura, eixo = _nova_figura(titulo, subtitulo, rodape)
    # Faixas de 2,5 pontos percentuais; o 1e-9 garante que `ate` entre como última borda.
    faixas = np.arange(de, ate + 1e-9, 0.025).tolist()
    (nome_barras, barras), (nome_contorno, contorno) = series.items()
    eixo.hist(barras, bins=faixas, color=DESTAQUE, edgecolor=SUPERFICIE, linewidth=1.5, label=nome_barras)
    eixo.hist(contorno, bins=faixas, histtype="step", color=SEGUNDA_SERIE, linewidth=2, label=nome_contorno)
    eixo.axvline(1, color=TINTA_SECUNDARIA, linewidth=1)
    eixo.annotate("teto-base anual (referência)", (1, 1), xycoords=("data", "axes fraction"), xytext=(-6, -2),
                  textcoords="offset points", ha="right", va="top", color=TINTA, fontsize=9)
    # O nome da série pode trazer a mediana entre parênteses, para a legenda; na nota de
    # "fora da escala" basta o nome.
    fora = [
        f"{nome.split(' (')[0]}: {int((valores < de).sum())} abaixo de {formatar_percentual(de, 0)}"
        + (f", {int((valores > ate).sum())} acima de {formatar_percentual(ate, 0)}" if (valores > ate).any() else "")
        for nome, valores in series.items()
        if ((valores < de) | (valores > ate)).any()
    ]
    if fora:
        eixo.text(0.01, 0.97, "Fora da escala:\n" + "\n".join(fora), transform=eixo.transAxes,
                  ha="left", va="top", color=TINTA_SUAVE, fontsize=8.5)
    eixo.set_xlim(de, ate)
    eixo.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    eixo.set_xlabel("Total de 2025 em relação a 12 vezes o teto-base mensal da UF (faixas de 2,5 pontos)")
    eixo.set_ylabel("Deputados")
    _grade_horizontal(eixo)
    eixo.legend(frameon=False, loc="upper left", bbox_to_anchor=(0, 0.8), labelcolor=TINTA_SECUNDARIA)
    return figura


def salvar(figura: Figure, pasta: Path, nome: str) -> Path:
    """Grava a figura em PNG, a 200 dpi, e devolve o caminho."""
    pasta.mkdir(parents=True, exist_ok=True)
    caminho = pasta / f"{nome}.png"
    figura.savefig(caminho, dpi=200)
    return caminho


def _nova_figura(titulo: str, subtitulo: str, rodape: str, esquerda: float = 0.09) -> tuple[Figure, Axes]:
    """Figura no tamanho padrão, com título, subtítulo e rodapé, e um eixo para o gráfico.

    As margens são fixas, e não calculadas pelo matplotlib: assim o título fica sempre
    alinhado à esquerda da figura, e as quatro figuras têm a mesma moldura lado a lado.
    `esquerda` abre espaço para rótulos longos no eixo y, como os nomes de categoria.
    """
    figura = plt.figure(figsize=TAMANHO)
    eixo = figura.add_axes((esquerda, 0.17, 0.97 - esquerda, 0.62))
    figura.text(0.02, 0.95, titulo, fontsize=13.5, fontweight="bold", color=TINTA, va="top")
    figura.text(0.02, 0.885, subtitulo, fontsize=10, color=TINTA_SECUNDARIA, va="top")
    figura.text(0.02, 0.025, rodape, fontsize=8, color=TINTA_SUAVE, va="bottom")
    return figura, eixo


def _grade_horizontal(eixo: Axes) -> None:
    """Grade só nas linhas horizontais, atrás dos dados, e eixos sem marcas de escala."""
    eixo.grid(axis="y")
    eixo.set_axisbelow(True)
    eixo.tick_params(length=0)
