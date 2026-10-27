# Matriz de requisitos

Cada requisito do desafio, parafraseado, ligado ao lugar do repositório que o atende. O documento original do desafio não é publicado aqui.

**Tipo:** **O** = obrigatório; **D** = diferencial (valorizado na avaliação); **O\*** = aparece como diferencial, mas a entrega exige GitHub.
**Situação:** ✅ atendido, de forma verificável no repositório; 🔎 **ver evidência**, critério subjetivo (qualidade, beleza, criatividade), em que a matriz só aponta onde olhar e o julgamento cabe ao avaliador; ⏳ pendente.

## Visão geral e extração dos dados

| ID | Requisito | Tipo | Onde é atendido | Evidência | Situação |
|---|---|---|---|---|---|
| V1 | Interpretar o problema, planejar, executar e descrever | O | `docs/metodologia.md`, `docs/processo-e-ia.md` | Cada decisão aparece com motivo e evidência | ✅ |
| V2 | Preferência por desenvolvimento guiado por IA | D | `docs/processo-e-ia.md`, `.claude/` | Uso de IA, decisões do candidato e verificações registrados | ✅ |
| 1a | Escolher uma das 4 APIs | O | Câmara dos Deputados, CEAP 2025 | Comparação e decisão em `docs/processo-e-ia.md` | ✅ |
| 1b | Consumir a API | O | `src/ceap/coleta.py` | Snapshot real em `data/raw`, com manifesto e log da coleta | ✅ |
| 1c | Tratar erros | O | `src/ceap/cliente.py`, `src/ceap/erros.py` | `tests/test_cliente_http.py` e `tests/test_coleta.py` | ✅ |
| 1d | Selecionar dados relevantes | O | Recorte e colunas da análise | `docs/metodologia.md` (decisões e dicionário de dados) | ✅ |
| 1e | Formatar e tratar os dados | O | `src/ceap/preparacao.py` | Tipos descritos no dicionário de dados | ✅ |
| 1f | Limpar e preparar o dataset | O | `src/ceap/preparacao.py`, `src/ceap/conferencia.py` | Soma conferida do snapshot ao dataset; `tests/test_limpeza.py` | ✅ |
| 1g | Remover informações não relevantes | O | Minimização na preparação | Colunas retiradas listadas no dicionário; CPF pseudonimizado | ✅ |
| 1h | Converter tipos | O | `Decimal` → centavos, datas, CNPJ como texto | `tests/test_valores.py` | ✅ |

## Visualização e análise

| ID | Requisito | Tipo | Onde é atendido | Evidência | Situação |
|---|---|---|---|---|---|
| 2a | Gráficos com biblioteca à escolha | O | `src/ceap/figuras.py` (matplotlib) | Figuras no notebook e em `reports/figures` | ✅ |
| 2b | Pelo menos 3 visualizações distintas | O | 4 figuras: barras, linha, curva de concentração e histograma do uso do teto | `reports/figures/*.png` | ✅ |
| 2c | Gerar insights | O | Seção 0 do notebook | 5 achados com número, comparação e limite | ✅ |
| 2d | Documentar as descobertas | O | Notebook e README | Os números do README são os do notebook | ✅ |

## Diferenciais

| ID | Requisito | Tipo | Onde é atendido | Evidência | Situação |
|---|---|---|---|---|---|
| D1 | Usar Git | D | Histórico de commits | Um commit por bloco de trabalho | ✅ |
| D2 | Usar uma plataforma Git | O\* | GitHub | Repositório privado `carlosamn-comp/cota-parlamentar-2025` | ✅ |
| D3 | Comentários no código | D | `src/ceap` | Comentários explicam o porquê; docstrings nas funções públicas | ✅ |
| D4 | Documentar os processos | D | `docs/metodologia.md` | Decisões com evidência | ✅ |
| D5 | README bem estruturado | D | `README.md` | Resultados, como rodar, estrutura e links | ✅ |
| D6 | Type hinting | D | `src/ceap` | Funções e dataclasses tipadas; `mypy --strict` sem erros no pacote (configurado no `pyproject.toml`) | ✅ |
| D7 | Código limpo e legível | D | Pacote com módulos de uma responsabilidade cada | `src/ceap/*.py`; `ruff check` sem apontamentos | 🔎 ver evidência |
| D8 | Tratamento consistente de erros | D | Exceções próprias em `src/ceap/erros.py` | Cada erro levantado tem teste | ✅ |
| D9 | Estrutura lógica do código | D | Cliente → coleta → preparação → conferência → análise → figuras | Dependências num sentido só: cada módulo importa apenas etapas anteriores ou `erros.py`, sem ciclos | ✅ |
| D10 | Simplicidade e qualidade | D | Sem banco de dados nem servidor; dependências mínimas | `requirements.txt` | ✅ |
| D11 | Documentar o desenvolvimento | D | `docs/processo-e-ia.md` | Escrito bloco a bloco, durante o trabalho | ✅ |
| D12 | Código organizado | D | Estrutura do repositório | Descrita no README | ✅ |
| D13 | Uso eficiente de bibliotecas | D | pandas para agregações; biblioteca padrão no servidor de testes | `src/ceap/analise.py`, `tests/servidor_falso.py` | ✅ |
| D14 | Manipulação clara dos dados | D | Etapas nomeadas, com conferência de soma e contagem | Tabela de etapas no notebook (seção 2.1) | ✅ |
| D15 | Storytelling | D | Notebook: resumo → contexto → confiabilidade → capítulos → limites | `notebooks/analise.ipynb` | 🔎 ver evidência |
| D16 | Contextualizar as escolhas analíticas | D | Caixas de decisão no notebook | Seções 1 e 2 | ✅ |
| D17 | Narrativa coerente | D | Cada capítulo responde a uma subpergunta | Seções 3 a 7 | 🔎 ver evidência |
| D18 | Insights relevantes e criativos | D | Despesas em relação ao teto-base anual da UF, com e sem passagens aéreas; curva com e sem passagens e pela raiz do CNPJ; divulgação por fornecedor e por deputado; API comparada com o arquivo anual | Achados 3, 4 e 5 | 🔎 ver evidência |
| D19 | Visualizações informativas e bonitas | D | Padrão visual único, cores validadas para daltonismo | `reports/figures` | 🔎 ver evidência |
| D20 | Comunicar os problemas | D | `docs/problemas.md` | 16 problemas com evidência | ✅ |
| D21 | Documentar as soluções | D | `docs/problemas.md` | Coluna "solução" | ✅ |
| D22 | Sugerir saídas para o que não foi resolvido | D | `docs/problemas.md` e seção 7 do notebook | Pedidos via Lei de Acesso à Informação: definição dos campos, divergências entre as fontes, cargos com adicional e trechos fora da cota | ✅ |

## Entrega

| ID | Requisito | Tipo | Onde é atendido | Evidência | Situação |
|---|---|---|---|---|---|
| O1 | Prazo de 72 horas | O | Cronograma do projeto | Entrega antes do vencimento | ⏳ |
| O2 | Repositório Git privado no GitHub | O | GitHub | Visibilidade "Private"; sem acesso anônimo | ✅ |
| O3 | Compartilhar com o usuário indicado | O | Configurações do repositório | Convite enviado a DesafioAleonAI em 27/10/2026 | ✅ |
| O4 | Notebook Jupyter com os resultados | O | `notebooks/analise.ipynb` | Executado, com saídas; o ensaio executa de novo do zero | ✅ |
| O5 | Documentação | O | `README.md` e `docs/` | 5 documentos | ✅ |
| O6 | Requirements | O | `requirements.txt` | Versões fixadas; instalação limpa testada no ensaio | ✅ |
| O7 | Possível videoconferência | Aviso | Roteiro de apresentação | Preparado depois da entrega | ⏳ |
| O8 | Não publicar o documento do desafio | O | Conteúdo do repositório | O ensaio (`.claude/skills/ensaio-entrega`) confere que não há PDF nem material de planejamento | ✅ |
| O9 | O código não espera entrada do usuário | O | Comandos com valores padrão | `tests/test_cli.py` roda a coleta com a entrada fechada | ✅ |
| O10 | Notificar a entrega por e-mail | O | E-mail do candidato | E-mail enviado | ⏳ |

**Resumo:** dos 46 itens (2 da visão geral, 8 de extração, 4 de visualização, 22 diferenciais e 10 de entrega), 38 estão atendidos de forma verificável, 5 são critérios subjetivos com a evidência indicada (D7, D15, D17, D18 e D19) e 3 estão pendentes (O1, O7 e O10), porque dependem do envio do e-mail e da possível entrevista.
