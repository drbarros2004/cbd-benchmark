# Hash externo estático

Ferramenta: Codex

## Prompt

> Continue a issue #29 a partir do armazenamento já implementado. Faça primeiro a organização primária por hash externo estático.
>
> Use um número configurável de buckets-base, um bloco por bucket, com cadeia de blocos de overflow. Todo acesso deve passar pelo BufferPool. Use slotted pages existentes, reserve o slot 0 de cada bucket para o ponteiro do próximo overflow e guarde os registros nos demais slots. A função de hash precisa ser determinística entre processos.
>
> Suporte campos UNIQUE e NOT UNIQUE, busca por chave com find/find_next/find_all, read por RecordId, insert, delete, reset e scan. A busca e a remoção devem preservar e percorrer corretamente a cadeia de overflow. Registre as decisões em ADR e cubra overflow, duplicatas, remoção, reopen e scan com testes.
