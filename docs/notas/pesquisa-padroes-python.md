# Pesquisa: padrões de código Python para a bancada

> **Notas de pesquisa, não decisões.** Esta foi uma pesquisa inicial, feita antes de qualquer implementação. Cada padrão pode ser revisto, adaptado ou descartado quando o componente for implementado. Os padrões úteis vão para a issue do componente quando ela for criada, e os que o grupo adotar de fato viram ADR.

Padrões que tornariam **corretos por construção** os defeitos mais comuns em código gerado para este tema. Cada padrão diz qual armadilha ele fecha.

---

## 1. Pin/unpin por *context manager* (page guard)

**Fecha:** pin sem unpin; página alterada sem *dirty bit*.

Com `pin()`/`unpin()` manuais, basta um `return` ou uma exceção no meio do caminho para a página ficar presa no pool para sempre. O pin passa a ser um *page guard*: um objeto que faz o unpin sozinho ao sair do escopo. Em Python, isso é um `with`:

```python
from contextlib import contextmanager

class BufferPool:
    @contextmanager
    def page(self, block_id, write=False):
        frame = self._pin(block_id)
        try:
            yield frame.data              # bytearray do tamanho do bloco
        finally:
            self._unpin(frame, dirty=write)

# uso
with pool.page(bid, write=True) as data:
    struct.pack_into("<I", data, off, valor)
```

- Quem altera a página declara `write=True` na entrada, e o dirty é ligado na saída. Ninguém precisa lembrar de chamar `mark_dirty`.
- `_pin` e `_unpin` são privados: fora de `minidb/buffer/`, o único acesso a páginas é o `with`.

## 2. Página como `bytearray` + `struct`

**Fecha:** deslocamentos e tamanhos de campos variáveis fora da faixa do bloco.

- Cada frame é um `bytearray(block_size)` fixo, e os campos são lidos e escritos com `struct.unpack_from` / `struct.pack_into`. Os dois **lançam `struct.error`** quando a faixa estoura o buffer.
- **Armadilha:** fatiar (`data[off:off+n]`) **trunca em silêncio** quando passa do fim. Só fatie depois de checar `off + n <= len(data)`. O melhor é concentrar esse acesso numa única função `read_bytes(data, off, n)` que faz a checagem.
- Os formatos de `struct` ficam como constantes no topo do módulo (`HEADER = struct.Struct("<HHI")`), com `HEADER.size` no lugar de números mágicos.
- `memoryview(data)[a:b]` dá uma fatia sem cópia quando for preciso passar um pedaço adiante, mas também não checa limites contra o tamanho lógico do registro.

## 3. Só o `FileManager` toca no disco

**Fecha:** leitura de blocos fora do Buffer Pool (contagem subestimada).

- Duas responsabilidades separadas: o *file manager* lê e grava blocos identificados por `BlockId = (file_id, block_no)`, e o *buffer pool* decide o que fica em memória.
- `open()`, `os.read` e `seek` aparecem **apenas** em `minidb/files/`. O `FileManager` é instanciado dentro do `BufferPool` e não é exposto às camadas de cima.
- **Teste de invariante** (vale para todas as operações): sem prefetch, `file_manager.reads == pool.misses`. Uma leitura física sem a falta correspondente é um acesso por fora do pool.

## 4. Interfaces só onde há mais de uma implementação

`typing.Protocol` serve para os pontos de variação reais do experimento:

| Protocolo | Implementações |
|---|---|
| `ReplacementPolicy` | LRU, MRU, FIFO, Clock |
| `FileOrganization` | heap, ordenado, B+ tree, hash estático, hash extensível |
| `Index` | B+ tree, hash, bitmap, ordenado |

Componentes com uma implementação só (`FileManager`, `BufferPool`, `Catalog`) são classes concretas, sem interface. Variar a configuração é trocar a implementação do protocolo; não é preciso criar subclasses de configuração.

## 5. Iterador open/next/close com gerador

**Fecha:** pin vazando quando a consulta para no meio.

Um gerador Python já é um iterador open/next/close: chamar a função abre, `next()` avança e `.close()` fecha. O `.close()` dispara `GeneratorExit`, que executa os `finally` e os `with`:

```python
def scan(pool, heap):
    for block_no in range(heap.num_blocks()):
        with pool.page(BlockId(heap.file_id, block_no)) as data:
            for rec in heap.records_in(data):
                yield rec        # a página fica pinada enquanto o consumidor está aqui
```

- Abandonar o iterador sem fechar adia o unpin até o *garbage collector*. Por isso o orquestrador consome com `with contextlib.closing(it):`.
- Se o enunciado exigir métodos `open/next/close` explícitos, uma classe pequena por cima do gerador resolve.

## 6. Memória de trabalho limitada em frames

**Fecha:** junções e operações de conjunto que usam listas ou dicionários maiores que a área reservada; ordenação externa que carrega o arquivo inteiro.

- Todo operador recebe `work_frames: int` e calcula a **capacidade em registros** (`work_frames * registros_por_bloco`).
- Estruturas Python do operador (a tabela de hash da fase de *build*, o buffer de uma *run* de ordenação) checam `assert len(estrutura) <= capacidade` ao crescer. Se estourar, é *bug* do algoritmo, não do teste.
- *Runs*, partições e resultados intermediários são gravados em arquivos temporários **pelo Buffer Pool**, para que as gravações entrem na contagem. A gravação do resultado final materializado é contada à parte.

## 7. Configuração e resultados

- Uma configuração de experimento é uma `@dataclass(frozen=True)`. `dataclasses.asdict(cfg) | stats.asdict()` vira uma linha de `csv.DictWriter`, e os nomes das colunas saem dos nomes dos campos.
- Os contadores formam uma *dataclass* de inteiros com `snapshot()`. A medida de uma operação é a diferença `depois - antes`.
- Aleatoriedade sempre por `random.Random(seed)` passado explicitamente, nunca pelo `random` global. A *seed* entra na linha do CSV.
- **Zipf** não existe no `random`. `rng.choices(valores, weights=[1/k**s for k in range(1, n+1)])` resolve sem adicionar dependência.
- A bancada grava o CSV bruto em `results/`; gráficos são um script separado (pandas + matplotlib) que só lê o CSV.

## 8. Testes

- **pytest** para testes unitários e de invariante.
- **Implementação de referência:** `sqlite3`, da biblioteca padrão, carregado com os mesmos dados. A comparação é entre multiconjuntos (`collections.Counter`) dos resultados, porque a ordem não importa (exceto em `FindOrdered` e na ordenação).
- **Estresse e propriedades:** [Hypothesis](https://hypothesis.readthedocs.io/) gera sequências aleatórias de insert/delete e verifica invariantes depois de cada passo: ocupação mínima e folhas encadeadas na B+ tree, cadeia de overflow no hash, pool sem pins pendentes ao final. Isso produz os "testes de estresse" do relatório de IA quase de graça.
- Teste de fórmula: para cada operação, `medido` comparado com `estimado` dentro de uma tolerância declarada. Quando a diferença ultrapassa a tolerância, o teste falha e a explicação vira texto do relatório.

## 9. Ferramentas

- Python 3.12+, `pyproject.toml`, `ruff` para lint e formatação, `pytest`. Hypothesis, pandas e matplotlib são as únicas dependências previstas.

---

## Referências

- CMU 15-445/645, Project #1 – Buffer Pool, origem do *page guard*: <https://15445.courses.cs.cmu.edu/spring2023/project1>
- Sciore, *Database Design and Implementation*, 2ª ed., Springer, 2020 (SimpleDB, com a mesma separação entre file manager e buffer manager): <https://link.springer.com/978-3-030-33835-0>
- Python: [`struct`](https://docs.python.org/3/library/struct.html), [`contextlib`](https://docs.python.org/3/library/contextlib.html), [`sqlite3`](https://docs.python.org/3/library/sqlite3.html), [geradores e `close()`](https://docs.python.org/3/reference/expressions.html#generator.close)
