# Formato de registro e primeiro scan do heap

- **Ferramenta:** ChatGPT com Codex Native2
- **Modelo:** GPT-5.6 Sol
- **Data:** 2026-11-12
- **Issue:** #28
- **Commits `ai-raw`:** ver `git log --grep '^Prompt: ia-log/2026-11-12-registro-heap.md'`

## Como o prompt foi escrito

O recorte segue a primeira etapa da issue #28 e as decisões já registradas nos ADRs 0003 e 0004. As decisões de representação abaixo foram tomadas para fechar os pontos necessários ao primeiro scan de heap sem antecipar remoção, compactação, mapa de espaço livre ou catálogo.

## Prompt literal

> Implemente o primeiro recorte da issue #28. Antes de escrever código, leia `AGENTS.md`, `CONTEXT.md`, `ROADMAP.md`, `docs/adr/0003-operacoes-de-arquivo-do-enunciado.md`, `docs/adr/0004-slotted-page-para-todos-os-registros.md`, `minidb/storage/schema.py` e a interface atual do `BufferPool`.
>
> O recorte deve entregar `RecordId` como o par número do bloco e número do slot, a codificação e decodificação de todos os tipos usados pela base, uma slotted page e um heap mínimo capaz de carregar registros e fazer `scan` registro a registro. O cursor não pode manter página pinada entre chamadas. Cada bloco do scan deve gerar uma única requisição ao pool, copiando os registros do bloco antes do unpin.
>
> Decisões de formato: registros `unspanned`; inteiros e datas com 4 bytes, `REAL` com 8, `CHAR(n)` fixo com preenchimento zero, `VARCHAR` com par `(deslocamento, tamanho)` de 16 bits; null bitmap com um bit por campo; campo multivalorado como quantidade seguida por `(tamanho, bytes)` de cada item. A slotted page tem cabeçalho `(quantidade de slots, início dos registros)` e slots `(posição, tamanho)`, todos com inteiros de 16 bits. Registros crescem do fim do bloco para o início e o diretório de slots cresce do início para o fim. Todo deslocamento lido deve ser validado contra os limites do registro ou do bloco.
>
> Neste primeiro recorte, a carga do heap pode ser append-only: tenta o último bloco e aloca outro quando não houver espaço. Não implemente remoção, compactação, free-space map/free list nem catálogo ainda. Esses itens ficam para a segunda etapa da issue.
>
> Testes devem ser poucos e proteger os requisitos do recorte: round-trip com campos fixos, variáveis, nulos e multivalorados; rejeição de deslocamento variável fora do registro; e scan de um heap com vários blocos comprovando que, com o pool frio, as leituras físicas adicionais são exatamente o número de blocos de dados da relação.
