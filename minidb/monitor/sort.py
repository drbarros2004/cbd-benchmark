"""Ordenação externa em runs limitadas pela área de trabalho."""

import heapq
from collections.abc import Iterable

from minidb.buffer import Area
from minidb.monitor.common import block_groups, positions, rows, work_frames
from minidb.storage import HeapFile

OUTPUT_FRAMES = 1  # a run gravada pela intercalação


class ExternalSort:
    """Runs de M páginas e intercalação de M - 1 runs por passada, até restar uma run gravada."""

    def __init__(self, source, fields: tuple[str, ...], name: str = "__sort") -> None:
        self.source = source
        self.pool = source.pool
        self.name = name
        self._positions = positions(source.schema, fields)
        self._result: HeapFile | None = None

    def open(self) -> None:
        """Gera as runs e as intercala; cada passada lê as runs da anterior do disco."""
        frames = work_frames(self.pool)
        run_blocks = frames * self.pool.blocks_per_page
        runs = []
        for group in block_groups(self.source, run_blocks, Area.WORK):
            group.sort(key=self._key)
            runs.append(self._run(group, 0, len(runs)))
        runs = runs or [self._run([], 0, 0)]
        self._end_pass()
        fan_in = frames - OUTPUT_FRAMES
        pass_no = 0
        while len(runs) > 1:
            pass_no += 1
            batches = [runs[i : i + fan_in] for i in range(0, len(runs), fan_in)]
            merged = [self._merge(batch, pass_no, n) for n, batch in enumerate(batches)]
            for run in runs:
                run.close()
            runs = merged
            self._end_pass()
        self._result = runs[0]
        self._result.reset()

    def next(self) -> tuple | None:
        """Devolve a próxima linha ordenada, lida da run final."""
        if self._result is None:
            raise RuntimeError("ordenação fechada")
        item = self._result.scan()
        return None if item is None else item[1]

    def close(self) -> None:
        """Fecha a run final."""
        if self._result is not None:
            self._result.close()
            self._result = None

    def _key(self, row: tuple) -> tuple:
        # NULL antes dos demais valores, como na B+ tree, sem comparar None com valores
        return tuple((row[i] is not None, row[i]) for i in self._positions)

    def _merge(self, runs: list[HeapFile], pass_no: int, run_no: int) -> HeapFile:
        return self._run(heapq.merge(*map(rows, runs), key=self._key), pass_no, run_no)

    def _run(self, sorted_rows: Iterable[tuple], pass_no: int, run_no: int) -> HeapFile:
        name = f"{self.name}_p{pass_no}_r{run_no}.heap"
        run = HeapFile(self.pool, name, self.source.schema, area=Area.WORK)
        run.create()
        with run.appender() as add:
            for row in sorted_rows:
                add(row)
        return run

    def _end_pass(self) -> None:
        # a passada seguinte lê do disco, como na fórmula, sem páginas herdadas desta
        self.pool.force_write()
        self.pool.clear(Area.WORK)
