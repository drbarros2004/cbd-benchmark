# Revisão da B+ tree e do hash estático

- **Ferramenta:** Codex
- **Modelo:** GPT-6
- **Data:** 2026-11-18
- **Issue:** #29
- **PR:** #57

## Prompt literal

> Acho que fizeram um comentário no meu PR, quero que você resolva e atualize o PR, caso esteja tudo certo, dê o merge de acordo com outros PRs que foram feitos e mergeados (se é merge rebase etc, utilize o padrão já adotado)

## Correções

A revisão pediu ocupação em bytes nas folhas, desempate pela chave primária na organização NOT UNIQUE, número obrigatório de buckets e RecordId no módulo de páginas. Cada correção está em um commit Origem: review que aponta para 1a39251.

As referências bibliográficas foram conferidas nos PDFs locais. A integração da main trouxe o ADR 0011 de fórmulas de custo, por isso o ADR das estruturas passou a 0012.

## Verificação

A suíte completa passou com 90 testes; o lint e a formatação foram conferidos com Ruff. Um teste de regressão mede exatamente h requisições e faltas para localizar um registro por chave completa entre 150 registros do mesmo valor. As propriedades com Hypothesis cobrem inserção e remoção com registros de tamanhos variáveis.

Uma conferência adicional carregou 600 registros do CSV de Aluno nas cinco organizações, com índice secundário por cr, e comparou a faixa 0 < cr < 5 ao SQLite. Cada configuração retornou os mesmos 271 registros. Com blocos de 4 KB, o heap usou 27 blocos, cada B+ tree usou 39, o hash UNIQUE usou 38 e o NOT UNIQUE usou 57, incluindo as estruturas internas dos arquivos organizados. O número de buckets foi calculado com fator de carga 0,8. As referências lógicas foram resolvidas diretamente com read.
