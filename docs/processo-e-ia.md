# Processo de desenvolvimento e uso de IA

## Como conduzi o trabalho

Usei o **Claude Code** (Anthropic) como assistente: ele pesquisou a documentação, consultou as APIs, escreveu o código e conferiu os resultados. Eu defini a direção, questionei as propostas e tomei cada decisão antes de ela virar código.

1. **Dividi o projeto em 7 etapas**, cada uma com entregáveis, dependências e critério de pronto: pergunta analítica, coleta, preparação, visualizações, testes, documentação e entrega.
2. **Exigi verificação antes de cada decisão.** Nenhuma escolha partiu de suposição: todas se apoiaram em consultas reais às APIs ou na documentação oficial.
3. **Aprovei uma decisão por vez**, e várias mudaram por perguntas minhas (ver a tabela abaixo).

## Regras de qualidade que adotei

1. **Suíte completa e limpa:** todos os testes passam, sem nenhum pulado ou marcado como falha esperada. O ensaio da entrega confere isso num ambiente novo.
2. **Todo erro levantado tem teste:** cada exceção de `src/ceap/erros.py` é provocada por pelo menos um teste.
3. **API testada sem a rede:** o cliente HTTP e a coleta rodam contra um servidor local que imita a API e registra as chamadas.
4. **Dependências num sentido só:** cada módulo importa apenas etapas anteriores, `erros.py` ou `formatacao.py` (que não dependem de nenhum outro), sem ciclos.
5. **Documentação fiel ao código:** os números do texto são calculados a partir do snapshot, e cada requisito do desafio sobre o trabalho aponta para a sua evidência (`requisitos.md`).
6. **Estilo e tipos verificados:** `ruff` (também no notebook) e `mypy` em modo estrito, sem apontamentos (extras de desenvolvimento no `pyproject.toml`).
7. **Verificação a cada push:** o GitHub Actions repete testes, estilo, tipos e notebook num Linux limpo, com Python 3.11 e 3.13, e confere que o notebook versionado é o que o código produz.

## Principais decisões

| Decisão | Como cheguei a ela | Verificação que a sustentou |
|---|---|---|
| Câmara, despesas da CEAP 2025, legislatura 57 | Pedi a comparação das 4 APIs com consultas reais e escolhi a Câmara | Consultas às 4 APIs em 26/10/2026 |
| Pergunta: uso da cota + confiabilidade do retrato | Escolhi, entre as opções levantadas, a que junta o uso da cota com a confiança nos números | Comportamentos da API que tornam a confiabilidade uma pergunta legítima (ver `problemas.md`) |
| Centavos via `Decimal` | **Questionei como arredondar os centavos** e pedi a comparação de 3 estratégias antes de decidir | Arredondar para cima errou 23 de 543 valores, truncar errou 18 e `round` errou 0; `Decimal` elimina o float |
| Coletar só os deputados em exercício em 2025 | **Questionei se o filtro perderia dados** e só aprovei depois da prova, com a checagem permanente no código | Os 70 deputados excluídos têm 0 despesas em 2025 na API, e os 562 do arquivo anual estão todos na lista |
| Manter as linhas idênticas | Eu tinha aprovado remover as linhas idênticas. A conferência com o arquivo anual contradisse a regra; **analisei a evidência e decidi mantê-las** | No arquivo anual, as linhas equivalentes às 140 de janeiro a julho têm passageiro ou trecho diferentes: são bilhetes distintos. As 92 de agosto a dezembro não podem ser conferidas e ficam pela mesma regra (ver `problemas.md`, item 10) |
| Comparar cada deputado com o teto do seu estado | **Submeti a entrega a uma revisão crítica** antes do envio; ela mostrou que o achado 4 comparava valores de 27 tetos diferentes, e defini a correção | Tetos do Ato da Mesa nº 270/2023 conferidos com o PDF original; conta feita com e sem passagens aéreas, porque o Ato deixa parte delas fora da cota |

**O que descartei:** notas numéricas de adequação das APIs (os pesos seriam arbitrários) e análise por partido (o partido muda durante o mandato).

## Prova de viabilidade (B1), 26/10/2026

Script: `scripts/prova_viabilidade.py`. Amostra fixa de 20 deputados (semente 42).

| Verificação | Resultado |
|---|---|
| Lista da legislatura 57 | 882 linhas, 648 deputados distintos |
| Registros recebidos = `x-total-count` | 20 de 20 deputados |
| Deputados sem despesa em 2025 | 4 de 20 (mandato fora de 2025; confirmar na coleta completa) |
| Sem `idLegislatura` | 0 registros nos 5 testados |
| `itens=500` | 100 registros |
| Valores nulos ou com mais de 2 casas | 0 |
| Tempo por requisição | 237 ms em média, 270 ms no percentil 90 |
| Estimativa da coleta completa | ~2.200 requisições, ~9 minutos (estimativa) |
| Arquivo anual | 209.081 linhas, só 2025, com `sgUF` e `sgPartido` por linha; 937 linhas sem id de deputado |
| Conferência API × arquivo | Diverge em passagens aéreas e telefonia; ver problema 7 |

**Decisão: seguir com a Câmara.** A coleta é viável e completa por deputado. A divergência com o arquivo anual não bloqueia o projeto. Ela vira conteúdo da subpergunta 5 e será medida na coleta completa.

## Coleta completa (B2), 26/10/2026

Comando: `python -m ceap coletar`. Log em `data/raw/coleta_2025.log`, capturado da saída de erro dessa execução.

| Verificação | Resultado |
|---|---|
| Duração | 6 min 53 s (19:38:28 a 19:45:21 UTC) |
| Deputados em exercício em 2025 | 578, dos quais 555 com despesa |
| Registros | 226.673, todos iguais ao `x-total-count` de cada deputado |
| Novas tentativas por falha transitória | Nenhuma |
| Conferência com o arquivo anual | 0 deputados com despesa fora da lista |
| Snapshot | `despesas_2025.jsonl.gz` com 8,5 MB; os hashes conferem com o manifesto |
| Suíte de testes | 35 testes passando, nenhum pulado |

**Correção de estimativa:** o planejamento previa cerca de 100 mil registros. Foram 226.673, 2,3 vezes mais. O tempo ficou dentro do previsto porque o servidor respondeu mais rápido que na amostra do B1: foram 2.580 páginas de despesas, a cerca de 160 ms cada, contra 237 ms no B1.

**Nova coleta no B3:** a coleta passou a guardar também a tabela oficial de tipos de despesa, então foi repetida às 21:26 UTC do mesmo dia (6 min 28 s). Os totais não mudaram: 578 deputados, 555 com despesa, 226.673 registros. O snapshot versionado é o dessa segunda execução.

## Preparação e conferência (B3), 26/10/2026

Código: `ceap.preparacao` e `ceap.conferencia`. Os números abaixo vêm do snapshot versionado.

| Verificação | Resultado |
|---|---|
| Registros e soma, do snapshot ao dataset de análise | 226.673 → 226.673; R$ 261.633.489,74 nos dois |
| Linhas idênticas a outra | 232, todas de passagens SIGEPA, **mantidas** (bilhetes distintos) |
| Valores com mais de 2 casas decimais | 0 |
| Categorias fora da tabela oficial | 0 de 20 |
| Fornecedores pessoa física pseudonimizados | 214, em 1.848 lançamentos; nenhum CPF no dataset |
| Conferência com o arquivo anual | 18 de 21 categorias batem em número de linhas e soma; divergem passagens SIGEPA, telefonia e complementação do auxílio-moradia |
| Suíte de testes | 80 testes passando, nenhum pulado |

## Figuras e notebook (B4), 26/10/2026

| Verificação | Resultado |
|---|---|
| Notebook | `notebooks/analise.ipynb` executa do início ao fim com `jupyter nbconvert --execute`, sem erros |
| Cores | Azul e laranja da paleta de referência, validados por script para daltonismo (diferença ΔE 24,7, acima do mínimo de 8) |
| Fonte tipográfica | DejaVu Sans, que vem com o matplotlib: a figura sai igual em qualquer máquina |
| Revisão visual | Os 4 PNGs foram abertos e revisados. Corrigidos: rótulos de categoria cortados, rótulo sobre a linha e um texto com dois "R$" que o matplotlib desenhava como fórmula |
| Somas das figuras | Testadas: as barras somam 100%, a curva vai de 0 a 100% e a soma mensal é igual ao total |
| Suíte de testes | 93 testes passando, nenhum pulado |

## Achados (B5), 26/10/2026

Cada hipótese foi conferida nos dados **antes** de virar texto. Duas mudaram a redação.

| Hipótese | Verificação | Resultado |
|---|---|---|
| Janeiro é mais baixo por causa do recesso | Queda por categoria e número de deputados com despesa por mês | Janeiro fica 20,2% abaixo da média; a queda vem de passagens e divulgação; o número de deputados com despesa varia só de 512 a 522. Fica como coincidência com o recesso, **não como causa** |
| A concentração em fornecedores vem das companhias aéreas | Curva sem as passagens aéreas | **Não se confirmou:** sem passagens, 8,0% dos fornecedores ainda somam 80% do valor (contra 6,6%) |
| As categorias de deslocamento passam a divulgação | Soma das categorias de transporte | Passam (cerca de 45% contra 38,9%), mas o agrupamento seria uma escolha nossa; o texto compara só categorias oficiais |
| Os valores negativos são poucos | Contagem por categoria | São 13.319 lançamentos (−R$ 16,3 mi), quase todos de passagens SIGEPA. Somar só os positivos inflaria essas passagens em 33,4% |
| O maior fornecedor tem 6% | Agrupamento por CNPJ, e não por nome | Tem 12,0%: o mesmo CNPJ aparecia com dois nomes (`problemas.md`, item 12) |
| O teto da cota varia por estado | Ato da Mesa nº 43/2009 | Confirmado (anexo com valor por estado; saldo acumula no ano, art. 13) |

O texto dos achados e os títulos das figuras são gerados por código a partir do snapshot.

## B6 e B8: absorvidos por outros blocos

O cronograma inicial tinha 9 blocos. Quando revisei o cronograma, em 26/10/2026, juntei dois deles a outros, para ganhar tempo sem pular nenhuma etapa:

- **B6 (storytelling, contexto e revisão visual)** entrou no B4, que já montou o notebook em formato de relatório e revisou as figuras, e no B5, que trocou os títulos por conclusões.
- **B8 (ensaio da entrega)** virou a skill `/ensaio-entrega`, criada e executada no B7.

## Documentação e ferramentas (B7), 26/10/2026

- **README e matriz de requisitos:** os 46 itens do desafio estão ligados à evidência em `docs/requisitos.md`. Naquele momento, 40 estavam atendidos e 6 dependiam da entrega; a situação atual está na própria matriz.
- **Ferramentas do Claude Code que pedi para criar (`.claude/`):**
  - Um hook que bloqueia edição manual de `data/raw` e `data/externo`, cujos hashes estão no manifesto. Foi testado ao vivo: a tentativa de criar um arquivo em `data/raw` foi bloqueada.
  - A skill `/ensaio-entrega`, que clona o último commit, instala o `requirements.txt` num ambiente novo, roda os testes e executa o notebook do zero.
- **Ensaio da entrega (26/10/2026, commit `00ecdcd`):** 6 de 6 verificações passaram. O repositório está limpo e sem material proibido, os entregáveis estão presentes, a instalação funciona num ambiente novo com Python 3.13.5, os 95 testes passam sem nenhum pulado e o notebook executa do zero sem erros.
- **Como o notebook foi escrito:** durante o desenvolvimento, as células foram montadas por um script auxiliar, que ficou fora do repositório. O notebook entregue é o arquivo comum do Jupyter, editável à mão. Ele executa sem erros em cerca de 50 s (2 execuções medidas em 27/10/2026, de 47 s e 50 s), e a suíte tem 95 testes passando, nenhum pulado.

## Revisão crítica e correções, 27/10/2026

Antes do envio, submeti a entrega a uma revisão crítica e organizei as correções em três fases: coerência e documentação (A), análise (B) e código (C). Cada item virou um commit.

| Item | O que mudou | Verificação |
|---|---|---|
| A1 | Contagens e tempos alinhados entre os documentos; base completa no lugar da amostra; o que foi feito do B6 e do B8; versão do Python que foi testada | Contagens recalculadas por código; tempo do notebook medido |
| A2 | Camada bruta (cópia fiel, com os dados pessoais que a Câmara publica) separada da camada de análise (minimizada) | 214 CPFs de fornecedores, 208.144 linhas com CPF de deputado e 37.770 com nome de passageiro, contados por código |
| A3 | Evidência de que o arquivo anual não registra as trocas de partido | `conferencia.partido_nas_fontes`: 19 deputados trocam de partido na lista da API; nenhum varia no arquivo |
| A4 | Aviso de que a coleta sobrescreve o snapshot, e como coletar em outra pasta | — |
| A5 | Critérios subjetivos da matriz marcados como "ver evidência" | 38 itens verificáveis, 5 subjetivos, 3 pendentes |
| A6 | O ensaio confere se o último commit já foi enviado ao GitHub | Com commits ainda não enviados, a verificação falha, como deve |
| B1 | Achado 4 refeito: o total do ano de cada deputado contra 12 vezes o teto-base mensal da UF | 27 tetos conferidos com o PDF original (27 de 27 iguais); mediana de 98,6% do teto-base, 80,5% sem passagens aéreas |
| B2 | Concentração também pela raiz do CNPJ; nova seção sobre a divulgação; figura 3 recortada até 25% dos fornecedores | 7,0% dos fornecedores somam 80% pela raiz, contra 6,6% pelo CNPJ; 87,6% dos fornecedores de divulgação atendem um só deputado |
| C1 | Cálculos dos capítulos movidos do notebook para funções testadas | Texto gerado comparado antes e depois: igual |
| C2 | `ruff` e `mypy --strict` como extras de desenvolvimento | Nenhum apontamento |
| Revisão | 2 defeitos corrigidos (unidade do formato compacto e troca de siglas), casos-limite protegidos, docstrings e comentários com o porquê; erro do float medido na base completa | 114 testes passando, nenhum pulado; notebook executa sem erros em cerca de 50 s (2 execuções, de 50 s e 52 s) |

**Ensaio da entrega (27/10/2026, commit `ecbdc87`):** 5 de 7 verificações passaram. Num clone limpo, a instalação funciona num ambiente novo com Python 3.13.5, os 114 testes passam sem nenhum pulado e o notebook executa do zero sem erros; o repositório não tem material proibido. As 2 falhas eram esperadas naquele momento: os commits ainda não tinham sido enviados ao GitHub, e havia duas pastas de outra ferramenta (`.agents/` e `.codex/`) fora do Git.

**Teste em Docker (27/10/2026, commit `2634af2`):** o commit, empacotado com `git archive` (o que o avaliador recebe), foi instalado do zero em contêineres Linux `python:3.13-slim` (Python 3.13.18) e `python:3.11-slim` (Python 3.11.18). Nos dois, os 114 testes passam e o notebook executa sem erros, em cerca de 2 minutos com a instalação. O texto gerado é idêntico ao do Windows (mesmo hash), e as 4 figuras são idênticas pixel a pixel; só a compressão do PNG muda os bytes.

**Ensaio antes do push (27/10/2026, commit `0f16dc3`):** 6 de 7 verificações passaram. Com `.agents/` e `.codex/` no `.gitignore`, o repositório local ficou limpo; num clone novo, a instalação funciona, os 114 testes passam sem nenhum pulado e o notebook executa do zero. A única falha foi a esperada: os commits ainda não tinham sido enviados, e o push foi feito em seguida.

## Segunda revisão externa, 27/10/2026

Submeti o commit `7a1acdb` a uma segunda revisão. Ela reproduziu a instalação, os testes, o notebook e as figuras, e apontou 4 falhas em cenários de atualização e 1 conclusão mais forte do que a métrica permite, além de 5 ajustes de precisão. Conferi cada ponto no código antes de corrigir.

| Achado | O que mudou | Verificação |
|---|---|---|
| Coleta que falha no meio estragava o snapshot anterior | A geração nova é montada e conferida numa pasta de trabalho e só é publicada no fim, com o manifesto por último | Teste: com HTTP 500 na coleta seguinte, os arquivos e a leitura do snapshot anterior ficam intactos |
| Retomada podia misturar legislaturas | O recorte fica gravado na pasta parcial; retomada com outro recorte é recusada antes de acessar a API | Teste: interrompida com a legislatura 57 e retomada com a 56, a coleta para com `RetomadaIncompativel` |
| Notebook quebrava se as fontes passassem a concordar | Novo módulo `narrativa`: cada frase do capítulo 2 trata os casos possíveis (batem, divergem a partir de um mês, divergem em meses soltos, só uma fonte tem) | Testes com fontes concordantes, com divergência a partir de um mês e com divergência espalhada |
| Coleta podia ser publicada com zero despesas | Coleta vazia é recusada; deputados com despesa no arquivo anual e nenhuma na API ficam no manifesto | Testes; no snapshot versionado, são 7 deputados, todos só com telefonia no arquivo |
| "Uso do teto" mais forte que a métrica | A chamada passa a ser "a mediana das despesas equivale a 98,6% do teto-base anual da UF", com "aproximação" no gráfico e no README | Texto gerado pelo notebook |
| Ajustes de precisão | Telefonia sem "subestimada"; achado 5 diz que as fontes divergem em 3 categorias; conferência descrita como de agregados; 140 das 232 linhas idênticas conferidas e 92 mantidas como hipótese; o arquivo anual "não registra as trocas" de partido; README sem contagem fixa de testes | Os 37 números do README conferidos com o notebook executado |

Ao final, 129 testes passando, nenhum pulado; `ruff` e `mypy --strict` sem apontamentos.

**Verificação depois da segunda revisão (27/10/2026, commit `ccbd075`):** o ensaio passou em 6 de 7 verificações; a única falha foi a esperada, o push ainda não feito. Em contêineres Docker com Linux, Python 3.13.18 e 3.11.18, os 129 testes passaram e o notebook executou sem erros; o texto gerado é idêntico ao do Windows, e as 4 figuras, idênticas pixel a pixel.

## Integração contínua e refinamento do código, 27/10/2026

Pedi duas melhorias finais: transformar a falta de integração contínua, que eu mesmo listava como ponto fraco, em verificação automática, e revisar o código com o olhar de um desenvolvedor sênior, sem mudar nenhum resultado.

| Item | O que mudou | Verificação |
|---|---|---|
| CI | Workflow do GitHub Actions: instalação pelo `requirements.txt`, ruff, mypy estrito, pytest e notebook, em Python 3.11 e 3.13. `scripts/conferir_notebook.py` compara o texto do notebook executado com o do versionado | Os mesmos passos em contêineres Docker com Linux (Python 3.11 e 3.13): tudo passou, texto idêntico nas 24 células |
| `ruff check` no notebook | O ruff também analisa notebooks, e `ruff check` sem argumentos acusava 34 apontamentos em `analise.ipynb`: imports fora de ordem, 3 ponto e vírgulas inúteis e linhas longas nas f-strings que montam o texto. Os dois primeiros foram corrigidos; o limite de linha deixou de valer só para notebooks | `ruff check` sem apontamentos no repositório inteiro |
| Formatação separada | `formatacao.py` reúne tudo o que vira texto em português (R$, percentuais, meses, nomes de categoria); `analise.py` fica só com as contas | Testes da formatação em `tests/test_formatacao.py` |
| Coleta em etapas | `coletar` deixou de ser uma função de 115 linhas e virou 6 etapas nomeadas; a coleta por deputado, a consolidação e a conferência da lista foram para funções próprias | Os 27 testes da coleta e da linha de comando passam sem mudança |
| Um lugar para cada nome | A coluna de valor (`VALOR`) é definida só na preparação, onde nasce; os meses do ano e o limiar de "fornecedor dominante" viraram constantes com nome; o acabamento repetido dos eixos das figuras virou uma função | — |
| Documentação no código | Docstrings em todas as funções e classes públicas e nos auxiliares menos óbvios, com o que cada uma devolve e quando levanta erro; comentários só onde explicam o porquê | `ruff` e `mypy --strict` sem apontamentos |

Ao final, 130 testes passando, nenhum pulado. O texto do notebook ficou idêntico ao de antes do refinamento nas 24 células, e as 4 figuras saíram com os mesmos bytes.

**Verificação do CI e do refinamento (27/10/2026, commit `edba2db`):** o ensaio passou em 6 de 7 verificações; a única falha foi a esperada, o push ainda não feito. Em contêineres Docker com Linux, Python 3.11.18 e 3.13.18, os passos do CI passaram: `ruff` e `mypy` sem apontamentos, os 130 testes e o notebook sem erros, com o texto idêntico ao do notebook versionado nas 24 células.
