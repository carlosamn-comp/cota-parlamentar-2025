# Problemas encontrados

Registro dos problemas da fonte e do processamento, com evidência, impacto e solução. Atualizado durante o desenvolvimento.

Situação: **resolvido** (tratado no código e testado), **contornado** (tratado no código, a fonte continua com o problema), **em investigação** ou **sugestão** (fora do nosso alcance).

| # | Problema | Evidência | Impacto | Solução | Situação |
|---|---|---|---|---|---|
| 1 | Sem `idLegislatura`, a consulta de despesas por ano devolve HTTP 200 com lista vazia | 5 de 5 deputados testados em 26/10/2026 (`scripts/prova_viabilidade.py`) | Uma coleta "vazia" passaria sem erro | Enviar sempre `idLegislatura=57` e conferir o total anunciado | Contornado |
| 2 | `itens` acima de 100 é reduzido para 100, sem aviso | `itens=500` devolveu 100 registros | Registros perdidos se a paginação não for seguida | Usar `itens=100` e seguir o link `next` até o fim | Contornado |
| 3 | O contrato documenta 404, mas um deputado inexistente devolve 200 com lista vazia | `id=1`, consulta de 26/10/2026 | "Sem gastos" falso | Tratar lista vazia como suspeita e cruzar com o arquivo anual | Contornado |
| 4 | `x-total-count` vem 0 numa página além da última | `pagina=99` | Total errado se lido fora da página 1 | Ler o total só na página 1 | Contornado |
| 5 | A lista da legislatura 57 tem 882 linhas para 648 deputados | 186 dos 197 ids repetidos mudaram de partido | Deputados duplicados e partido ambíguo | Deduplicar por id; não analisar por partido | Contornado |
| 6 | Os campos de valor não têm definição oficial | O contrato da API só traz os tipos; duas páginas de explicação da Câmara retornam 404 | Interpretação de glosa e de valores negativos | `valorLiquido = valorDocumento − valorGlosa` confirmado em 181 de 181 lançamentos da amostra; tratado como hipótese documentada | Sugestão: pedir a definição à Câmara (Fale Conosco ou LAI) |
| 7 | API e arquivo anual divergem em passagens aéreas (SIGEPA) e telefonia | Amostra de 20 deputados: os 16 com despesa divergem. Em 3 investigados, todas as outras categorias batem em linhas e valor. No deputado 204536, as 67 passagens do arquivo estão na API, e a API tem mais 76, todas de agosto a dezembro. Telefonia aparece só no arquivo. Na coleta completa, 7 deputados têm linhas no arquivo e nenhuma despesa na API: são 11 linhas, todas de telefonia | O total depende da fonte escolhida | Medir na coleta completa (B3), publicar a conferência por categoria e decidir o tratamento | Em investigação |
| 8 | Converter float para centavos com `int(x * 100)` perde 1 centavo | 18 de 543 valores da amostra (ex.: `0.29 * 100 = 28.999…`) | Somas erradas em centavos | Ler o JSON com `parse_float=Decimal`; falhar se vier valor com mais de 2 casas | Resolvido no script do B1; será coberto por testes |
| 9 | O arquivo anual tem 937 linhas sem id de deputado e traz nomes de passageiros | Arquivo `Ano-2025.csv.zip` baixado em 26/10/2026 | A conferência precisa excluir essas linhas; nome de passageiro é dado pessoal | Filtrar por id; não usar `txtPassageiro` | Contornado |
| 10 | A API devolveu 2 linhas 100% idênticas para um deputado | Deputado 204536: 181 registros, 179 distintos | Soma inflada se não deduplicar | Remover só linhas 100% idênticas e registrar quantas | Contornado |
