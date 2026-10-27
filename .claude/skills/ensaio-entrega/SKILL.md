---
name: ensaio-entrega
description: Ensaio final da entrega do desafio num clone limpo do último commit. Instala o requirements num ambiente novo, roda os testes, executa o notebook do zero e confere o conteúdo do repositório.
disable-model-invocation: true
---

# Ensaio da entrega

Simula o que o avaliador vai fazer: clonar o repositório, instalar e rodar. Usa o **último commit**, então arquivos não commitados não entram (e isso é intencional: é o que o avaliador recebe).

## Como rodar

```bash
python .claude/skills/ensaio-entrega/ensaio.py
```

Leva de 3 a 6 minutos (a instalação das dependências é a parte lenta) e precisa de internet para o `pip`.

## O que é conferido

| # | Verificação | Passa quando |
|---|---|---|
| 1 | Repositório local | `git status` sem alterações pendentes |
| 2 | Conteúdo proibido | Nenhum PDF, nenhum material de planejamento ou da régua de avaliação no repositório |
| 3 | Entregáveis mínimos | Notebook com saídas, `requirements.txt`, README e `docs/` presentes |
| 4 | Instalação limpa | `pip install -r requirements.txt` funciona num ambiente novo |
| 5 | Testes | `pytest` sem nenhum teste falhado, com erro, pulado ou marcado como falha esperada |
| 6 | Notebook | Executa do início ao fim com `nbconvert`, sem célula com erro |

## Depois de rodar

- Relate o resultado ao usuário com a tabela que o script imprime: cada verificação com **PASSOU** ou **FALHOU** e o motivo.
- **Não corrija nada automaticamente.** Para cada falha, explique a causa e proponha a correção; só altere arquivos se o usuário pedir.
- O script apaga a pasta temporária ao terminar. Com `--manter`, ela fica para inspeção, e o caminho aparece no fim.
