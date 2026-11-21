import math
import tempfile

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from minidb.buffer import LRU, MRU, Area, BufferPool
from minidb.files import BlockId

BS = 64


def make_pool(path, k=1, policy=LRU, **frames):
    """Pool com 2 frames por área, salvo os passados pelo nome da área, e a mesma política."""
    sizes = {area: frames.get(area.value, 2) for area in Area}
    return BufferPool(path, BS, sizes, {area: policy() for area in Area}, k)


def file_on_disk(pool, name, n, area=Area.DATA):
    """Arquivo com n blocos de dados, gravados e fora do pool, sem leitura física."""
    file_id = pool.create_file(name, area)
    for _ in range(n):
        pool.allocate(file_id)
    pool.force_write()
    pool.clear(Area.DATA, Area.INDEX, Area.WORK)
    return file_id


def touch(pool, file_id, *blocks):
    for b in blocks:
        with pool.page(BlockId(file_id, b)):
            pass


@pytest.mark.parametrize("k", [1, 2])
def test_scan_from_disk_reads_each_block_once(tmp_path, k):
    pool = make_pool(tmp_path, k=k, data=4)
    f = file_on_disk(pool, "t", 5)
    touch(pool, f, *range(1, 6))
    # as leituras são os blocos carregados nas faltas: 5 com k = 1 ou 2
    assert pool.io_stats().reads == 5
    assert pool.pool_stats(Area.DATA).misses == math.ceil(5 / k)


def test_dirty_page_is_written_on_eviction(tmp_path):
    pool = make_pool(tmp_path)
    f = file_on_disk(pool, "t", 3)
    before = pool.pool_stats(), pool.io_stats()
    with pool.page(BlockId(f, 1), write=True) as view:
        view[0] = 7
    with pool.page(BlockId(f, 1)) as view, pytest.raises(TypeError):
        view[0] = 8  # sem write=True o bloco é só leitura
    touch(pool, f, 2, 3)  # 2 frames de dados: o bloco 3 expulsa o 1
    assert pool.pool_stats().eviction_writes - before[0].eviction_writes == 1
    assert pool.io_stats().writes - before[1].writes == 1
    with pool.page(BlockId(f, 1)) as view:
        assert view[0] == 7


def test_pins_are_released_and_a_fully_pinned_area_fails(tmp_path):
    pool = make_pool(tmp_path)
    f = file_on_disk(pool, "t", 3)
    with pool.page(BlockId(f, 1)) as view:
        pass
    with pytest.raises(ValueError):
        view[0]
    with pytest.raises(RuntimeError), pool.page(BlockId(f, 1)), pool.page(BlockId(f, 2)):
        touch(pool, f, 3)
    with pytest.raises(KeyError), pool.page(BlockId(f, 1), write=True):
        raise KeyError
    pool.force_write()
    pool.clear(*Area)  # levanta erro se algum pin ficou pendente


def test_block_outside_allocated_blocks_fails(tmp_path):
    pool = make_pool(tmp_path)
    f = file_on_disk(pool, "t", 2)
    for b in (0, 3, -1):  # o bloco 0 é o cabeçalho, que nunca é página
        with pytest.raises(ValueError):
            touch(pool, f, b)
    assert pool.pool_stats().requests == 0


def test_header_lives_with_the_open_file(tmp_path):
    # o cabeçalho não ocupa frame: alocar em mais arquivos do que a área tem
    # frames custa só os blocos de dados e uma gravação de cabeçalho por arquivo
    pool = make_pool(tmp_path, work=2)
    files = [pool.create_file(f"p{i}", Area.WORK) for i in range(16)]
    for _ in range(10):
        for f in files:
            pool.allocate(f)
    pool.force_write()
    stats = pool.pool_stats(Area.WORK)
    assert pool.io_stats().reads == 0
    assert (stats.eviction_writes, stats.forced_writes) == (158, 2 + 16)
    assert pool.io_stats().writes == 176


def test_free_list(tmp_path):
    pool = make_pool(tmp_path)
    f = file_on_disk(pool, "t", 0)
    blocks = [pool.allocate(f) for _ in range(100)]
    assert pool.pool_stats(Area.DATA).requests == 0  # alocar não pede o cabeçalho
    for b in blocks[:20]:
        pool.free(b)
    assert (pool.num_blocks(f), pool.free_blocks(f)) == (101, 20)
    # o último liberado é o primeiro reaproveitado, zerado sobre o ponteiro
    assert pool.allocate(f) == blocks[19]
    with pool.page(blocks[19]) as view:
        assert not any(view)
    assert pool.free_blocks(f) == 19


def test_reopened_file_reads_header_and_free_list_through_the_pool(tmp_path):
    pool = make_pool(tmp_path)
    f = file_on_disk(pool, "t", 3)
    pool.free(BlockId(f, 2))
    pool.close()
    pool = make_pool(tmp_path)
    f = pool.open_file("t", Area.DATA)
    assert (pool.num_blocks(f), pool.free_blocks(f)) == (4, 1)
    assert pool.allocate(f) == BlockId(f, 2)
    # o cabeçalho na abertura e o bloco livre na alocação: cada leitura vem de uma falta
    assert pool.io_stats().reads == pool.pool_stats().misses == 2


def test_open_file_rejects_another_block_size(tmp_path):
    pool = make_pool(tmp_path)
    pool.create_file("t", Area.DATA)
    pool.close()  # grava o cabeçalho, com blocos de BS bytes
    other = BufferPool(tmp_path, 2 * BS, {Area.DATA: 2}, {Area.DATA: LRU()})
    with pytest.raises(ValueError):
        other.open_file("t", Area.DATA)


def test_area_without_policy_fails(tmp_path):
    with pytest.raises(ValueError):
        BufferPool(tmp_path, BS, {Area.DATA: 2, Area.WORK: 2}, {Area.DATA: LRU()})


PAGES, FRAMES = 6, 3
step = st.tuples(st.integers(1, PAGES), st.none() | st.integers(1, PAGES), st.booleans())


@pytest.mark.parametrize(("policy", "pick"), [(LRU, 0), (MRU, -1)])
@settings(deadline=None, max_examples=50)
@given(steps=st.lists(step, max_size=30))
def test_policy_matches_model(policy, pick, steps):
    # modelo: páginas na área em ordem de uso, marcado no unpin; a nova entra no fim
    order, misses, expected = [], 0, []

    def request(p, pinned=None):
        nonlocal misses
        if p not in order:
            misses += 1
            if len(order) == FRAMES:
                order.remove([q for q in order if q != pinned][pick])
            order.append(p)

    def release(p):
        order.remove(p)
        order.append(p)

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        pool = make_pool(d, policy=policy, data=FRAMES)
        f = file_on_disk(pool, "t", PAGES)
        base, actual = pool.pool_stats(Area.DATA).misses, []
        for outer, inner, write in steps:
            # inner é pedida com outer pinada
            with pool.page(BlockId(f, outer), write=write):
                if inner:
                    touch(pool, f, inner)
            actual.append(pool.pool_stats(Area.DATA).misses - base)
            request(outer)
            if inner:
                request(inner, pinned=outer)
                release(inner)
            release(outer)
            expected.append(misses)
        assert actual == expected
        pool.force_write()
        io, stats = pool.io_stats(), pool.pool_stats()
        assert io.reads == stats.misses
        assert io.writes == stats.eviction_writes + stats.forced_writes
        pool.close()


@pytest.mark.parametrize(
    ("data", "index", "data_misses", "index_misses"),
    [(LRU, LRU, 9, 4), (MRU, MRU, 6, 5), (MRU, LRU, 6, 4)],
)
def test_policy_per_area_example(tmp_path, data, index, data_misses, index_misses):
    # ADR 0007: 2 frames por área, nested-loop A B C em 3 passadas e uma busca por passada
    policies = {area: index() for area in Area} | {Area.DATA: data()}
    pool = BufferPool(tmp_path, BS, {area: 2 for area in Area}, policies)
    s = file_on_disk(pool, "s", 3)
    ix = file_on_disk(pool, "ix", 4, Area.INDEX)
    for leaf in (2, 3, 4):
        touch(pool, s, 1, 2, 3)
        touch(pool, ix, 1, leaf)  # raiz, depois a folha
    assert pool.pool_stats(Area.DATA).misses == data_misses
    assert pool.pool_stats(Area.INDEX).misses == index_misses


@pytest.mark.parametrize(("policy", "reads"), [(LRU, 35), (MRU, 25)])
def test_block_nested_loop_example(tmp_path, policy, reads):
    # ADR 0007: R de 10 blocos na área de trabalho com M = 4, S de 5 blocos em 3 frames de dados
    pool = make_pool(tmp_path, policy=policy, data=3, work=4)
    r, s = file_on_disk(pool, "r", 10), file_on_disk(pool, "s", 5)
    # M - 2 blocos de R pinados por vez
    assert pool.frames(Area.WORK) - 2 == 2
    for b in range(1, 11, 2):
        with pool.page(BlockId(r, b), area=Area.WORK), pool.page(BlockId(r, b + 1), area=Area.WORK):
            touch(pool, s, *range(1, 6))
    assert pool.io_stats().reads == reads


def test_set_policy_empties_the_area_and_evicts_by_the_new_policy(tmp_path):
    pool = make_pool(tmp_path, data=2)
    f = file_on_disk(pool, "t", 3)
    touch(pool, f, 1, 2)
    pool.set_policy(Area.DATA, MRU())
    # a área volta vazia: os dois blocos são faltas de novo, e a MRU expulsa o 2, o último usado
    touch(pool, f, 1, 2, 3, 1)
    assert pool.pool_stats(Area.DATA).misses == 2 + 3
    assert type(pool.policies[Area.DATA]) is MRU


def test_set_policy_refuses_a_dirty_area(tmp_path):
    pool = make_pool(tmp_path)
    f = file_on_disk(pool, "t", 1)
    with pool.page(BlockId(f, 1), write=True):
        pass
    with pytest.raises(RuntimeError, match="dirty"):
        pool.set_policy(Area.DATA, MRU())
