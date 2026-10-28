# ROADMAP

Ordem de trabalho e entregáveis. Tarefas granulares ficam nas **issues**; este arquivo diz *o que* vem *antes de quê*.

> Data de entrega: **a confirmar** (≈ final de novembro de 2026).

## Entregáveis

- [ ] **Repositório:** código, script de geração da base, script da bancada, CSVs em `results/`
- [ ] **Relatório técnico (PDF)**
  - [ ] (a) decisões de projeto: blocos, blocagem, base, campos, chaves, estruturas e cabeçalhos, campos de ordenação, funções de hash, ordem das árvores, configurações do buffer pool
  - [ ] (b) tabelas e gráficos: medido × estimado
  - [ ] (c) conclusão: recomendações de organização, índices e buffer pool por tipo de carga
- [ ] **Relatório de IA (PDF)**
  - [ ] (a) log de prompts + código bruto (`ia-log/` + commits `Origem: ai-raw`)
  - [ ] (b) code review do código da IA (commits `Origem: review`)
  - [ ] (c) bateria de testes, incluindo estresse
  - [ ] (d) análise crítica e post-mortem
- [ ] **`POST_MORTEM.md`** na raiz: prompts-chave e código bruto; justificativa da refatoração; estresse mostrando refatorado > ingênuo
- [ ] **Slides** postados no AVA + apresentação oral
- [ ] **Folha de rosto (PDF)** com nomes e DRE; **todos** os integrantes postam

## Escopo por prioridade

O núcleo é o que sustenta a pergunta central do trabalho: **contagem de blocos pelo buffer pool, junções e estimado × medido**. Cada nível só começa quando o anterior está medindo.

### Nível A — núcleo

- CI no GitHub Actions: `ruff check`, `ruff format --check` e `pytest` em todo push e PR
- Gerente de arquivos: blocos de tamanho fixo, cabeçalho, blocos livres, contadores de leituras, gravações e seeks
- Buffer pool configurável: número de páginas, blocos por página e repartição em áreas (dados, índices, catálogo, trabalho), cada área fixa, autoajustável ou compartilhada
- Buffer pool: pin/unpin/dirty, write-back com gravação forçada, LRU, MRU, FIFO, Clock, métricas (requisições, acertos, faltas, taxa de acerto, gravações de dirty pages na expulsão e forçadas)
- Registro de tamanho fixo em slotted page
- Heap file
- B+ tree (como organização primária e como índice secundário: mesma estrutura)
- Ordenação externa (pré-requisito do sort-merge)
- Junções por igualdade: nested-loop, block nested-loop, indexed nested-loop, sort-merge, hash join particionado
- Gerador da base (universidade) com Faker pt_BR, seed explícita e fator `scale`. Escala 1: 40 cursos, 1.000 disciplinas, 5.000 turmas, 20.000 alunos e 200.000 inscrições
- Orquestrador + CSV: uma linha por medição (identificação, contagens por fase, custo estimado e tempo), mais a ocupação em blocos de cada estrutura antes e depois das cargas de manutenção, um arquivo por experimento em `results/`
- Fórmulas de custo dos livros ao lado do medido
- Log de IA e commits `ai-raw`/`review` desde o primeiro componente

### Nível B — esperado

- Arquivo ordenado (busca binária por bloco, arquivo de extensão)
- Hash estático e extensível (organização e índice)
- Bitmap simples, com bitmap de existência
- Toss-immediate, retenção preferencial de páginas de índice e de catálogo
- Registros de tamanho variável
- Seleção: igualdade, faixa, IN, conjuntiva/disjuntiva
- Outer, semi e antijunção como variações dos algoritmos do nível A
- Três tamanhos de bloco (1 KB, 8 KB e 32 KB); distribuição Zipf

### Nível C — depois do B

- Hybrid hash join, theta join, junções múltiplas
- Projeção com eliminação de duplicatas, operações de conjunto, agregação (sort e hash)
- Índice composto, índice ordenado de nível único e ISAM
- Manutenção com custo de cada índice; estado do arquivo após inserções e remoções
- Registro grande (foto do aluno) em duas variantes comparáveis: dentro do registro, com blocagem estendida (spanned), e fora do registro, como BLOB

### Fora do escopo (justificar no relatório)

Grid file, hash particionado, bitmap comprimido, hash linear, CLOB, cluster multitabela, particionamento de tabelas, prefetching.

## Organização do grupo

Cada parte tem uma pessoa dona, que a entende a fundo:

| Parte | Dono |
|---|---|
| Arquivos e buffer pool | |
| Formato de registro, heap, arquivo ordenado e catálogo | |
| B+ tree, hash e bitmap | |
| Mini Monitor: ordenação externa e junções | |
| Bancada: gerador da base, orquestrador, fórmulas de custo e gráficos | |

As decisões internas de cada componente (ordem da B+ tree, função de hash, gerência de espaço livre, áreas do buffer pool…) ficam com o dono, quando o componente começar. Elas aparecem listadas na issue e são registradas nela ou num ADR.

Idealmente, o PR de uma parte é revisado por quem consome a interface dela (por exemplo, o dono do armazenamento revisa o buffer pool). Assim o entendimento se espalha pelo grupo, e cada revisão vira material para o relatório de IA.

## Fases

| Semana | Foco | Pronto quando |
|---|---|---|
| 1 (27/10–02/11) | decisões, interfaces entre camadas, gerente de arquivos, buffer pool, registro fixo, heap, gerador | um scan de heap reporta leituras físicas que batem com a fórmula |
| 2 (03–09/11) | B+ tree, ordenação externa, nível B das organizações e índices | B+ tree passa nos testes de invariante com Hypothesis |
| 3 (10–16/11) | junções, seleção, orquestrador completo, validação contra SQLite | matriz de junções do nível A roda e gera CSV |
| 4 (17–23/11) | experimentos, gráficos, relatórios, POST_MORTEM, slides | todos os entregáveis marcados acima |
| folga | revisão, ensaio da apresentação | |
