# Metodologia

## Decisões

Cada decisão, com o motivo e a evidência que a sustenta. Como cheguei às principais está em `processo-e-ia.md`.

| Tema | Decisão | Motivo e evidência |
|---|---|---|
| Fonte | API de Dados Abertos da Câmara, despesas da CEAP | Mais tratamento a demonstrar entre as 4 APIs do desafio, em português e com dimensões de tempo, categoria e fornecedor |
| Recorte | Ano de 2025, legislatura 57, deputados em exercício em algum momento de 2025 | Ano fechado. Os 70 deputados da legislatura fora desse filtro têm 0 despesas em 2025 |
| Coleta | `GET /deputados/{id}/despesas?ano=2025&idLegislatura=57&itens=100`, seguindo o link `next` | Sem `idLegislatura`, a API devolve lista vazia; acima de 100 itens, corta sem aviso (ver `problemas.md`) |
| Completude | O total recebido de cada deputado tem de ser igual ao `x-total-count` da página 1 | O total vem 0 em páginas além da última, então só a página 1 é confiável |
| Reprodução | Snapshot bruto versionado em `data/raw`, com manifesto e hashes; coleta nova só por comando explícito | Os números do notebook não mudam quando a fonte é atualizada |
| Métrica | `valorLiquido`, mantendo os valores negativos | `valorLiquido = valorDocumento − valorGlosa` vale em 226.397 dos 226.672 lançamentos com glosa informada; os negativos parecem estornos, e apagá-los inflaria o total |
| Dinheiro | Leitura do JSON com `Decimal` e soma em centavos inteiros; valor com mais de 2 casas interrompe | No snapshot completo, `int(x * 100)` sobre float erra 1 centavo em 17.719 dos 680.018 valores (contados na preparação e mostrados no notebook, seção 2.1) |
| Base temporal | Ano e mês de referência (`ano`, `mes`), não a data do documento | É o filtro da API; no snapshot completo, 17.140 dos 226.673 lançamentos têm a data do documento em outro mês |
| Linhas repetidas | Nenhuma linha é removida. As 232 linhas idênticas a outra são mantidas e contadas | Na API, bilhetes para passageiros ou trechos diferentes podem ficar idênticos, porque esses campos só existem no arquivo anual. Lá, as linhas equivalentes às 140 de janeiro a julho são todas distintas; as 92 de agosto a dezembro não podem ser conferidas (o arquivo não traz esses meses) e ficam pela mesma regra, como hipótese. `codDocumento` também não é chave: muitos bilhetes compartilham o mesmo código |
| Dados pessoais | Duas camadas. **Bruta** (`data/raw` e `data/externo`): cópia fiel dos dados públicos da Câmara, sem nenhuma edição, guardada num repositório privado para reproduzir a análise e conferir os hashes do manifesto; ela contém dados pessoais que a própria Câmara publica (`problemas.md`, item 9). **Análise:** a minimização vale para o dataset de análise e para tudo o que o notebook mostra. O CPF de fornecedor pessoa física vira um apelido estável (`PF-n`) e o nome vira "Pessoa física"; o CPF do deputado e o nome do passageiro, que só existem no arquivo anual, são descartados na leitura | A análise precisa agrupar por fornecedor, mas não precisa saber quem é a pessoa. Editar a camada bruta quebraria a conferência de hash e a reprodução |
| Dimensões | UF sim; partido não | A UF não muda durante o mandato. O partido muda (186 deputados trocaram de partido na legislatura; 19 aparecem com mais de um partido só na lista de 2025), e a lista não informa a data da troca. O arquivo anual também não resolve: lá o partido é constante por deputado, inclusive para os 19, ou seja, o arquivo não registra as trocas e não permite reconstruir o partido na data da despesa (`problemas.md`, item 5) |
| Categorias | Validadas contra a tabela oficial `/referencias/deputados/tipoDespesa` | Uma categoria nova é sinalizada no relatório, sem ser descartada. Em 2025, as 20 categorias da API estão na tabela |
| Conferência | Comparar API e arquivo anual por categoria e por mês, em número de linhas e soma (conferência de agregados, não de cada lançamento) | 18 de 21 categorias batem em linhas e soma; as 3 divergentes estão descritas em `problemas.md` (item 7) |
| Nomes nas figuras | Nome oficial em caixa baixa e sem ponto final; "Combustíveis e lubrificantes" vira "Combustível" | Legibilidade. O dataset mantém sempre o nome oficial |
| Fornecedor | Agrupar pelo CNPJ, nunca pelo nome; como sensibilidade, agrupar pela raiz do CNPJ (8 primeiros dígitos, só pessoa jurídica), que junta as filiais | O mesmo CNPJ aparece com grafias diferentes (`problemas.md`, item 12). Pela raiz, os fornecedores caem de 22.216 para 19.630, e a fração que soma 80% do valor vai de 6,6% para 7,0%: a conclusão não depende de como as filiais são contadas |
| "Outras" | Categoria com menos de 1% do total vai para "Outras" | Regra fixada antes de olhar os dados, para não escolher o corte pelo resultado |
| Achados | Todo número do texto do notebook é calculado por código, e os títulos das figuras também | Se o snapshot mudar, o texto muda junto; nenhum número fica desatualizado à mão |
| Teto da cota | Total de 2025 de cada deputado contra 12 vezes o **teto-base** mensal da sua UF (o valor do anexo, sem os adicionais por cargo), só para quem teve despesa nos 12 meses; a mesma conta sem as passagens aéreas, como sensibilidade. É uma aproximação do uso da cota, não a medida do limite de cada deputado | **Valores:** anexo do Ato da Mesa nº 43/2009, com a redação do Ato da Mesa nº 270/2023, em vigor desde 1º/2/2023 e sem alteração posterior, portanto válido em todo o ano de 2025. Os 27 valores foram transcritos por script da versão consolidada (consultada em 27/10/2026) e conferidos com o PDF original do Ato nº 270/2023 (27 de 27 iguais), em `data/referencia/teto_ceap_por_uf.csv`. **Regras:** o saldo acumula no ano (art. 13), por isso a comparação é anual; o direito vale só no período de exercício (art. 12), por isso entram só os deputados com despesa nos 12 meses, uma aproximação, já que o snapshot não tem as datas de exercício. **Hipótese:** todo lançamento da API conta para o teto. O Ato deixa fora dele até 4 trechos aéreos por mês entre o estado e Brasília (art. 2º, § 3º) e soma um adicional por cargo, de R$ 902,02 a R$ 5.075,62 (art. 1º, § 1º); a API não identifica nenhum dos dois, então a conta com todas as despesas superestima o uso, e a conta sem passagens aéreas o subestima (`problemas.md`, item 13) |

## Dicionário de dados

Dataset de análise devolvido por `ceap.preparacao.preparar`: uma linha por lançamento.

| Coluna | Tipo | Origem na API | Significado |
|---|---|---|---|
| `id_deputado` | inteiro | id em `/deputados/{id}` | Identificador do deputado na API |
| `uf` | texto | `siglaUf` da lista de deputados | Estado pelo qual o deputado foi eleito |
| `ano`, `mes` | inteiro | `ano`, `mes` | Ano e mês de referência da despesa |
| `categoria` | texto | `tipoDespesa` | Tipo de despesa, como na tabela oficial |
| `tipo_documento` | texto | `tipoDocumento` | Nota fiscal, recibo e outros |
| `cod_documento` | texto (pode faltar) | `codDocumento` | Código do documento na Câmara. **Não é único** |
| `data_documento` | data | `dataDocumento` | Data de emissão, sem a hora |
| `parcela` | inteiro (pode faltar) | `parcela` | Número da parcela; 0 quando não é parcelado |
| `fornecedor_tipo` | texto | derivado de `cnpjCpfFornecedor` | `PJ` (14 dígitos) ou `PF` (11 dígitos) |
| `fornecedor_id` | texto | `cnpjCpfFornecedor` | CNPJ com zeros à esquerda; para pessoa física, o apelido `PF-n` |
| `fornecedor_nome` | texto | `nomeFornecedor` | Nome da empresa; "Pessoa física"; ou "NÃO INFORMADO" quando vazio |
| `valor_documento_centavos` | inteiro | `valorDocumento` | Valor do documento, em centavos |
| `valor_glosa_centavos` | inteiro (pode faltar) | `valorGlosa` | Valor glosado (não reembolsado), em centavos |
| `valor_liquido_centavos` | inteiro | `valorLiquido` | **Métrica principal**: valor reembolsado, em centavos; pode ser negativo |

**Colunas retiradas:** `urlDocumento`, `numDocumento`, `codLote`, `numRessarcimento`, `codTipoDocumento` e `cnpjCpfFornecedor` (substituído por `fornecedor_id`). Não são usadas na análise.

**Por que centavos inteiros:** a soma de inteiros é exata. Os valores só viram reais (com casas decimais) na hora de exibir.
