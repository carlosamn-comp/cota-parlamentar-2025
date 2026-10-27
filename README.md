# Para onde vai a cota parlamentar?

Análise das despesas da **Cota para o Exercício da Atividade Parlamentar (CEAP)** da Câmara dos Deputados em 2025, com dados coletados da [API de Dados Abertos da Câmara](https://dadosabertos.camara.leg.br/swagger/api.html).

**Pergunta:** como a cota foi usada em 2025 (em quê, quando e com quem) e quanto desse retrato dá para confirmar?

**Resposta completa:** [`notebooks/analise.ipynb`](notebooks/analise.ipynb), já executado, com as saídas.

## Principais resultados

Snapshot de 26/10/2026: 226.673 lançamentos de 555 deputados, somando R$ 261,6 milhões. O notebook recalcula todos os números a partir do snapshot.

1. **Divulgação da atividade parlamentar é a maior categoria:** 38,9% do valor, 2,1 vezes a segunda (passagens aéreas).
2. **Janeiro, mês de recesso, teve o menor valor:** 20,2% abaixo da média dos outros meses. É uma coincidência no tempo, não uma causa demonstrada.
3. **Poucos fornecedores concentram o total, mas a divulgação se espalha:** 6,6% deles recebem 80% do valor (7,0% juntando as filiais pela raiz do CNPJ). Na divulgação, a maior categoria, 87,6% dos fornecedores atendem um só deputado e somam 69,1% do valor; o maior, o Facebook, tem 3,2%.
4. **A mediana das despesas equivale a 98,6% do teto-base anual da UF:** é uma aproximação, feita para os 482 deputados com despesa nos 12 meses. O teto-base é o valor do anexo, sem adicionais por cargo. Sem as passagens aéreas, parte das quais fica fora da cota, a mediana cai para 80,5%.
5. **As duas fontes oficiais divergem em 3 das 21 categorias:** a API tem R$ 21,4 milhões a mais em passagens SIGEPA, toda a diferença de agosto a dezembro, e R$ 822,7 mil a menos em telefonia; a complementação do auxílio-moradia só aparece no arquivo anual. A conferência compara número de linhas e soma, não cada lançamento, e a origem das diferenças não foi confirmada.

| | |
|---|---|
| ![Valor por categoria](reports/figures/1-categorias.png) | ![Valor por mês](reports/figures/2-mensal.png) |
| ![Concentração em fornecedores](reports/figures/3-concentracao.png) | ![Despesas em relação ao teto-base anual](reports/figures/4-uso-do-teto.png) |

## Como rodar

Testado com Python 3.13.5 no Windows e, em contêineres Docker com Linux, com Python 3.13 e 3.11. Nenhum comando pede entrada do usuário.

```bash
python -m venv .venv
```

Ative o ambiente (`.venv\Scripts\activate` no Windows, `source .venv/bin/activate` no Linux e no macOS) e então:

```bash
pip install -r requirements.txt
pytest
jupyter nbconvert --to notebook --execute --inplace notebooks/analise.ipynb
```

O notebook lê o snapshot versionado em `data/raw`, sem acessar a internet.

Para coletar os dados de novo (cerca de 7 minutos), use outra pasta:

```bash
python -m ceap coletar --pasta-dados data-nova
```

**Atenção:** sem `--pasta-dados`, a coleta grava em `data/` e **sobrescreve** o snapshot versionado (`data/raw`) e o arquivo anual (`data/externo`). Como a Câmara atualiza a base todo dia, os números deixariam de bater com o notebook e com os documentos. A pasta `data-nova/` fica fora do Git. Uma coleta que falha no meio não toca no snapshot anterior: a geração nova só é publicada no fim, já conferida.

Para desenvolver, as verificações de estilo e de tipos ficam num extra que a entrega não instala:

```bash
pip install -e ".[dev]"
```

Depois, `ruff check` e `mypy` (modo estrito) rodam sem apontamentos.

**Integração contínua:** a cada push, o GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) instala o projeto num Linux limpo, com Python 3.11 e 3.13, e roda o ruff, o mypy, os testes e o notebook do início ao fim. Por último, confere se o texto do notebook executado é idêntico ao do notebook versionado (`scripts/conferir_notebook.py`), para o que está no repositório nunca ficar atrás do código.

## Como funciona

```
API da Câmara ─► coleta ─► snapshot (data/raw) ─► preparação ─► análise e figuras ─► notebook
                    │                                  ▲
arquivo anual ──────┘ (conferência da lista)           └── conferência com o arquivo anual
```

| Módulo (`src/ceap`) | Papel |
|---|---|
| `cliente.py` | GETs com timeout e novas tentativas só para falhas transitórias; valores lidos como `Decimal` |
| `coleta.py` | Despesas de cada deputado em exercício em 2025, conferidas com o total anunciado; snapshot com manifesto e hashes |
| `preparacao.py` | Centavos inteiros, tipos, pseudonimização de CPF, UF e validação das categorias |
| `conferencia.py` | API comparada com o arquivo anual, por categoria e por mês |
| `analise.py` | As contas de cada capítulo, devolvidas prontas para o notebook só escrever o texto |
| `narrativa.py` | As frases que dependem da conferência entre as fontes, com um caso para cada resultado possível |
| `figuras.py` | As 4 figuras, num padrão visual único |
| `formatacao.py` | Números e nomes em português (R$, percentuais, meses, categorias), usados só na exibição |
| `erros.py` | Exceções próprias: de coleta (rede, contrato da API, coleta incompleta) e de dados (conferências) |

## Decisões que mudam o resultado

- **Valor líquido, com os negativos:** os 13.319 lançamentos negativos somam −R$ 16,3 milhões; sem eles, as passagens aéreas do SIGEPA ficariam 33,4% maiores.
- **Dinheiro em centavos inteiros, lidos como `Decimal`:** com float e `int(x * 100)`, 17.719 dos 680.018 valores do snapshot sairiam com 1 centavo de erro.
- **Nenhum lançamento removido:** das 232 linhas idênticas da API, as 140 de janeiro a julho aparecem no arquivo anual como bilhetes distintos; as outras 92 não podem ser conferidas, porque o arquivo não traz esses meses, e ficam pela mesma regra.
- **Fornecedor agrupado pelo CNPJ, nunca pelo nome:** o maior fornecedor aparece com dois nomes.

Todas as decisões, com a evidência de cada uma: [`docs/metodologia.md`](docs/metodologia.md).

## Problemas encontrados

A API devolve lista vazia sem erro quando falta `idLegislatura`, corta páginas acima de 100 itens sem avisar e diverge do arquivo anual em 3 categorias. São 16 problemas no total, cada um com evidência, impacto e solução: [`docs/problemas.md`](docs/problemas.md).

## Limitações

- A Câmara não publica a definição oficial dos campos de valor; a interpretação usada é uma hipótese documentada.
- A análise descreve o uso da cota; não indica irregularidade nem explica causas.
- A conferência entre a API e o arquivo anual compara agregados (número de linhas e soma), não cada lançamento.
- Não há análise por partido: o partido muda durante o mandato, a API não informa a data da troca e o arquivo anual não registra as trocas.

## Estrutura

```
src/ceap/        pacote do pipeline
tests/           testes (pytest), sem depender da API real
notebooks/       análise executada
data/raw/        snapshot da coleta, com manifesto e log
data/externo/    arquivo anual oficial, usado na conferência
reports/figures/ as 4 figuras em PNG
docs/            metodologia, problemas, processo e uso de IA, matriz de requisitos
scripts/         prova de viabilidade da coleta e conferência do texto do notebook
.github/         integração contínua (GitHub Actions)
.claude/         hook e skill usados com o Claude Code
```

## Documentação

| Documento | Conteúdo |
|---|---|
| [`docs/metodologia.md`](docs/metodologia.md) | Decisões com evidência e dicionário de dados |
| [`docs/problemas.md`](docs/problemas.md) | Problemas da fonte e do processamento, com soluções e sugestões |
| [`docs/processo-e-ia.md`](docs/processo-e-ia.md) | Como conduzi o trabalho, as decisões que tomei e como cada etapa foi verificada |
| [`docs/requisitos.md`](docs/requisitos.md) | Cada requisito do desafio sobre o trabalho ligado à evidência no repositório |

## Uso de IA

Conduzi o projeto com o **Claude Code** como assistente. Escolhi a fonte e a pergunta, questionei as propostas e aprovei cada decisão antes de ela virar código; a IA pesquisou, consultou as APIs, escreveu o código e conferiu os resultados com dados e testes. As decisões que mudaram por perguntas minhas estão em [`docs/processo-e-ia.md`](docs/processo-e-ia.md).
