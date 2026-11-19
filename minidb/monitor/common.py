"""Auxiliares comuns às primitivas do Mini Monitor."""

from collections.abc import Iterator

from minidb.buffer import Area, BufferPool
from minidb.storage import Schema

# a menor intercalação junta duas runs numa terceira; o nested-loop usa um frame da
# externa, um da interna e um de saída; o hash join, duas partições e a entrada
MIN_WORK_FRAMES = 3


def work_frames(pool: BufferPool) -> int:
    """M das fórmulas de custo: os frames da área de trabalho."""
    frames = pool.frames(Area.WORK)
    if frames < MIN_WORK_FRAMES:
        raise ValueError(f"a área de trabalho precisa de ao menos {MIN_WORK_FRAMES} frames")
    return frames


def positions(schema: Schema, fields: tuple[str, ...]) -> tuple[int, ...]:
    """Posições dos campos no registro."""
    if not fields:
        raise ValueError("a operação exige ao menos um campo")
    missing = set(fields) - set(schema.names)
    if missing:
        raise ValueError(f"campos inexistentes em {schema.name}: {sorted(missing)}")
    return tuple(schema.names.index(name) for name in fields)


def project(row: tuple, at: tuple[int, ...]) -> tuple:
    """Valores do registro nas posições dadas."""
    return tuple(row[i] for i in at)


def has_null(key: tuple) -> bool:
    """Chave com NULL, que não satisfaz igualdade nem desigualdade em SQL."""
    return any(value is None for value in key)


def rows(source, area: Area | None = None) -> Iterator[tuple]:
    """Varre a relação do começo, registro a registro."""
    source.reset()
    while item := source.scan(area=area):
        yield item[1]


def block_groups(source, blocks: int, area: Area) -> Iterator[list[tuple]]:
    """Varre a relação em grupos com os registros de até blocks blocos, lidos em area."""
    source.reset()
    group: list[tuple] = []
    seen: set[int] = set()
    while item := source.scan(area=area):
        record_id, row = item
        if record_id.block_no not in seen and len(seen) == blocks:
            yield group
            group, seen = [], set()
        seen.add(record_id.block_no)
        group.append(row)
    if seen:
        yield group
