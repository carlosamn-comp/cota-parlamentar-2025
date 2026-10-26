# Processo de desenvolvimento e uso de IA

## Ferramentas

- **Claude Code** (Anthropic), usado para planejar, consultar as APIs, escrever código e revisar resultados.
- Todas as decisões foram aprovadas pelo candidato, uma por vez, antes da implementação.

## Como o trabalho foi organizado

1. **Planejamento em 7 etapas**, cada uma com entregáveis, dependências e critério de pronto: pergunta analítica, coleta, preparação, visualizações, testes, documentação e entrega.
2. **Verificação antes de decidir.** As escolhas se apoiaram em consultas reais às APIs e na documentação oficial, não em suposições.
3. **Uma régua de outro desafio (backend) serviu só como referência adicional de rigor**, com adaptação declarada. Ela não é critério da Aleon.

## Decisões e quem as tomou

| Decisão | Origem | Verificação que a sustentou |
|---|---|---|
| Câmara, despesas da CEAP 2025, legislatura 57 | Proposta pela IA, aprovada pelo candidato | Comparação das 4 APIs com consultas reais em 26/10/2026 |
| Pergunta: uso da cota + confiabilidade do retrato | Proposta pela IA, aprovada pelo candidato | Comportamentos da API que tornam a confiabilidade uma pergunta legítima (ver `problemas.md`) |
| Usar pandas | **Pedido do candidato** | Agregações por categoria, mês e fornecedor |
| Centavos via `Decimal` | Dúvida do candidato sobre arredondamento; a IA comparou 3 estratégias | Arredondar para cima errou 23 de 543 valores, truncar errou 18 e `round` errou 0; `Decimal` elimina o float |
| Prazo de entrega | **Informado pelo candidato** | Cronograma refeito para terminar antes do vencimento |

**Propostas descartadas:** as notas numéricas de adequação das APIs (os pesos eram arbitrários) e a análise por partido (o partido muda durante o mandato).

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
