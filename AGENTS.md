# AGENTS.md

Bancada de teste que mede **blocos transferidos entre disco simulado e buffer pool** para comparar configurações físicas de um SGBD. Enunciado: [PROPOSTA.md](PROPOSTA.md). Vocabulário do projeto (use estes termos em código, docs e commits): [CONTEXT.md](CONTEXT.md). Decisões de projeto: `docs/adr/`. Escopo e fases: [ROADMAP.md](ROADMAP.md).

## Idioma e documentação

- Identificadores de código (módulos, classes, funções, variáveis) em **inglês**.
- Comentários, docstrings, mensagens de commit, issues e documentação em **português**.
- A documentação descreve o projeto e as decisões do grupo. Ela também é lida por quem avalia o trabalho, então não comenta a avaliação.
- Use poucas referências cruzadas entre docs: parafraseie o trecho curto em vez de apontar "seção N" ou âncoras, e, quando precisar de um link, aponte para o arquivo.
- Comentários no código não apontam para ADR: explicam o porquê em poucas palavras ou não existem. A exceção são os testes que reproduzem um exemplo numérico de um ADR, porque os números vêm de lá.
- As instruções para agentes de IA ficam somente neste arquivo. A exceção são as skills em `.agents/skills/`, como a `explain-diff-html`, que gera uma página HTML explicando um PR para quem vai revisá-lo.

## Arquitetura em camadas

Cada camada usa apenas a interface da camada imediatamente abaixo:

| Camada | Pasta | Papel |
|---|---|---|
| 1. Bancada | `bench/` | gera a base, monta configurações, roda operações, grava CSV em `results/` |
| 2. Mini Monitor | `minidb/monitor/` | uma primitiva por algoritmo (`BlockNestedLoopJoin`, `SortMergeJoin`, `PartitionHashJoin`, seleções), iterador open/next/close |
| 3. Armazenamento | `minidb/storage/` | formato de registro, organizações primárias (heap, B+ tree, hash estático), índices secundários, catálogo |
| 4. Arquivos + Buffer | `minidb/files/`, `minidb/buffer/` | disco simulado em blocos; pool de páginas e contadores |

A exceção é a montagem: a bancada instancia cada configuração, então cria as tabelas, os índices e o catálogo e carrega a base direto pelo armazenamento (`minidb/storage/`), sem medir. As operações medidas ela executa só pelo Monitor.

Demais pastas: `tests/` (espelha `minidb/` e `bench/`), `base/` (a base de teste em CSV, versionada; quem muda o gerador ou o esquema roda `uv run python -m bench.export` e commita os CSVs junto), `results/` (CSVs versionados), `ia-log/`, `docs/relatorio/` e `docs/relatorio-ia/` (fontes LaTeX dos relatórios), `slides/` (apresentação em Slidev; gráficos gerados por `bench.plots`), `entrega/` (os PDFs entregues, gerados a partir de `docs/` e `slides/`) e `docs/adr/`.

**Regra central:** todo acesso a bloco passa pelo `BufferPool`. Apenas `minidb/files/` abre arquivos de dados, e só o `BufferPool` chama o `FileManager`. O catálogo também é um arquivo do disco simulado, lido pelo pool. É isso que torna as contagens comparáveis entre configurações.

## Invariantes

Os pontos de atenção para code review do enunciado, escritos como regras. Toda mudança de código preserva estes itens, e eles também são o checklist da revisão:

- Toda leitura ou gravação de bloco é contada pelo Buffer Pool.
- Todo pin tem unpin, garantido pelo `with`; quem altera a página abre com `write=True`, e nenhuma fatia do bloco sai do `with`.
- A busca binária opera sobre **blocos** (lê o bloco do meio), não sobre registros.
- A B+ tree mantém a ocupação mínima, encadeia as folhas e propaga divisões até a raiz.
- Busca e remoção em hash percorrem a cadeia de overflow inteira.
- Ordenação externa e junções mantêm em memória no máximo os *M* frames da área de trabalho, sem listas ou dicionários maiores que ela; *runs* e partições vão para disco pelo pool.
- Todo deslocamento e tamanho de campo é checado contra o tamanho do bloco.
## Minimalismo

Escreva código **enxuto**, no espírito da skill *ponytail*: biblioteca padrão antes de código próprio, reuso de funções que já existem no repositório, sem camadas ou opções "para depois" e com docstrings de uma linha. Enxuto significa menos verboso, não gambiarra: o código continua correto nos casos de borda, checa limites e cumpre os invariantes acima.

Interfaces (`Protocol`) só existem onde o experimento varia a implementação (política de substituição, organização, índice). Uma única implementação é uma classe concreta.

O gargalo do trabalho é o **entendimento**: todo integrante precisa conseguir ler e explicar o código. Entre duas formas corretas, escolha a mais legível, com bom senso: legível é Python idiomático e direto, não código verboso nem explicado em excesso.

## Verificação

- `ruff check` e `ruff format --check` passam sem erros em todo commit. O lint é obrigatório.
- Os resultados das primitivas são conferidos contra a implementação de referência (SQLite com os mesmos dados).
- Testes são poucos e certeiros: cada um protege um comportamento ou invariante que poderia quebrar. Uma propriedade com Hypothesis substitui dezenas de casos escritos à mão. A suíte é um entregável do relatório de IA, e o que conta é a qualidade, não a quantidade.

## Pull requests

- Idealmente, um PR por issue. Issues muito atômicas podem ir juntas no mesmo PR.
- Idealmente, cada PR tem uma aprovação de outro integrante, de preferência de quem consome a interface alterada.
- Merge por merge commit ou rebase-merge. **Squash merge apaga os commits `Origem: ai-raw` e `Origem: review`** e com eles a rastreabilidade das revisões, por isso ele fica desativado.

## Fluxo de IA e commits

Mensagens seguem [Conventional Commits](https://www.conventionalcommits.org/pt-br/v1.0.0/) (`feat`, `fix`, `test`, `docs`, `chore`, `refactor`), com escopo pela camada ou componente: `feat(buffer): política Clock`.

O trabalho é avaliado principalmente pelo code review do grupo sobre o código gerado pela IA. O relatório de IA e o POST_MORTEM precisam mostrar o código **bruto** da IA e cada correção feita sobre ele. Essa rastreabilidade depende dos trailers no rodapé dos commits: são eles que ligam cada revisão ao código que ela corrigiu. Um commit sem a marca certa é uma revisão que se perde da evidência.

Exemplos:

```
feat(buffer): política Clock

Origem: ai-raw
Prompt: ia-log/2026-10-29-buffer-clock.md
```

```
fix(buffer): unpin ausente no scan de heap

O scan saía do laço sem unpin quando o registro não passava no
filtro. Encontrado pelo teste de pins pendentes. Viola: todo pin
tem unpin.

Origem: review
Corrige: a1b2c3d
```

- `Origem: ai-raw` marca a saída da IA exatamente como veio, mesmo que não rode. O prompt vai para `ia-log/AAAA-MM-DD-<componente>.md`, com ferramenta, modelo e o prompt literal, e o trailer `Prompt:` aponta para esse arquivo.
- `Origem: review` marca a correção de **um** defeito do código da IA. O corpo diz qual era o defeito, como foi encontrado (teste, revisão, fórmula) e qual invariante ele violava. `Corrige:` traz o hash, ou os hashes, dos commits `ai-raw` corrigidos.
- Commits sem `Origem:` são trabalho do grupo que não corrige código da IA (docs, testes escritos pelo grupo, configuração). Testes gerados pela IA são `Origem: ai-raw` como qualquer outro código dela.

Os trailers podem ser adicionados com `git commit --trailer "Origem: review" --trailer "Corrige: a1b2c3d"`. Para consultar: `git log --grep '^Origem: review'`.

## Fontes

Fórmulas de custo e algoritmos de referência: `livros/` (local, fora do git), com Elmasri & Navathe, *Fundamentals of Database Systems*, e Silberschatz, Korth & Sudarshan, *Database System Concepts* 7ª ed. Ao usar uma fórmula ou um algoritmo dos livros, cite livro, seção e página no ADR ou no relatório. No código, a citação fica só na função que calcula uma fórmula de custo, que quem revisa confere contra a página do livro.
