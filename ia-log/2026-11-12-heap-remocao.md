# Remoção, compactação e espaço livre do heap

- **Ferramenta:** ChatGPT com Codex Native2
- **Modelo:** GPT-5.6 Sol
- **Data:** 2026-11-12
- **Issue:** #28
- **Commits `ai-raw`:** ver `git log --grep '^Prompt: ia-log/2026-11-12-heap-remocao.md'`

## Prompt literal

> Continue a issue #28 a partir do primeiro scan de heap já implementado. Implemente remoção, compactação e gerência de espaço livre sem antecipar o catálogo.
>
> Escolha um free-space map em memória, indexado pelo número do bloco e contendo quantos bytes cabem na próxima inserção. Atualize-o em insert/delete e reconstrua-o ao abrir o heap lendo cada slotted page pelo BufferPool. A reconstrução pertence à montagem da configuração, fora da medição.
>
> Ao remover, mantenha o número dos slots dos registros vivos, marque o slot removido como livre e compacte imediatamente os bytes dos registros vivos para o fim da página. Inserções devem reaproveitar slots removidos e procurar primeiro um bloco existente que comporte o registro. Aloque novo bloco só quando nenhum bloco do mapa tiver espaço.
>
> Adicione testes para garantir que a compactação preserva os RecordId restantes, que inserção reaproveita slot/bloco removido e que fechar/abrir reconstrói o mapa corretamente. Registre as decisões em um ADR curto.
