"""Buffer pool pequeno para os testes do Monitor: blocos de 256 bytes e poucos frames."""

from pathlib import Path

from minidb.buffer import LRU, Area, BufferPool


def make_pool(directory, *, block_size=256, work=4, data=3, blocks_per_page=1):
    """Pool com work frames na área de trabalho, que é o M das fórmulas."""
    frames = {Area.DATA: data, Area.INDEX: 2, Area.CATALOG: 1, Area.WORK: work}
    policies = {area: LRU() for area in Area}
    return BufferPool(Path(directory), block_size, frames, policies, blocks_per_page)
