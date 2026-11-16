"""Ordenação externa em runs limitadas pela área de trabalho."""

import heapq

from minidb.buffer import Area, BufferPool
from minidb.monitor.metrics import CounterSnapshot, counter_snapshot
from minidb.storage import HeapFile, Schema


class ExternalSort:
    """Ordena uma fonte por campos do esquema usando no máximo M frames conceituais."""

    def __init__(self, source, fields: tuple[str, ...], name: str = "__sort") -> None:
        self.source = source
        self.pool: BufferPool = source.pool
        self.schema: Schema = source.schema
        self.fields = fields
        positions = {field: index for index, field in enumerate(self.schema.names)}
        try:
            self._positions = tuple(positions[field] for field in fields)
        except KeyError as error:
            raise ValueError(f"campo de ordenação inexistente: {error.args[0]}") from None
        if not self._positions:
            raise ValueError("ordenação exige ao menos um campo")
        self.name = name
        self.phases: dict[str, CounterSnapshot] = {}
        self.max_merge_inputs = 0
        self._result: HeapFile | None = None
        self._opened = False

    def open(self) -> None:
        """Gera runs, intercala até uma run final e posiciona seu cursor."""
        if self._opened:
            raise RuntimeError("ordenação já está aberta")
        frames = self.pool.frames(Area.WORK)
        if frames < 3:
            raise ValueError("ordenação externa exige ao menos 3 frames de trabalho")
        self._opened = True
        self.phases = {}
        self.max_merge_inputs = 0
        before = counter_snapshot(self.pool)
        run_blocks = frames * getattr(self.pool, "blocks_per_page", 1)
        runs = self._initial_runs(run_blocks)
        self.pool.force_write()
        self.pool.clear(Area.WORK)
        after_runs = counter_snapshot(self.pool)
        self.phases["run_generation"] = after_runs - before

        merge_before = after_runs
        pass_no = 1
        fan_in = frames - 1
        while len(runs) > 1:
            merged = []
            for batch_no, start in enumerate(range(0, len(runs), fan_in)):
                batch = runs[start : start + fan_in]
                self.max_merge_inputs = max(self.max_merge_inputs, len(batch))
                merged.append(self._merge_batch(batch, pass_no, batch_no))
            self.pool.force_write()
            self.pool.clear(Area.WORK)
            for run in runs:
                run.close()
            runs = merged
            pass_no += 1
        self.phases["merge"] = counter_snapshot(self.pool) - merge_before
        self._result = runs[0]
        self._result.reset()

    def next(self) -> tuple | None:
        """Devolve a próxima linha ordenada."""
        if not self._opened or self._result is None:
            raise RuntimeError("ordenação fechada")
        item = self._result.scan()
        return None if item is None else item[1]

    def close(self) -> None:
        """Fecha a run final da ordenação."""
        if not self._opened:
            raise RuntimeError("ordenação fechada")
        if self._result is not None:
            self._result.close()
        self._result = None
        self._opened = False

    def _initial_runs(self, block_limit: int) -> list[HeapFile]:
        self.source.reset()
        runs = []
        rows: list[tuple] = []
        blocks: set[int] = set()
        run_no = 0
        while item := self.source.scan():
            record_id, row = item
            if record_id.block_no not in blocks and len(blocks) == block_limit:
                runs.append(self._write_run(rows, 0, run_no))
                run_no += 1
                rows = []
                blocks = set()
            blocks.add(record_id.block_no)
            rows.append(row)
            if (
                len(blocks) == block_limit
                and getattr(self.source, "has_pending_in_block", None) is False
            ):
                runs.append(self._write_run(rows, 0, run_no))
                run_no += 1
                rows = []
                blocks = set()
        if rows or not runs:
            runs.append(self._write_run(rows, 0, run_no))
        return runs

    def _write_run(self, rows: list[tuple], pass_no: int, run_no: int) -> HeapFile:
        rows.sort(key=self._key)
        run = HeapFile(
            self.pool,
            f"{self.name}_p{pass_no}_r{run_no}.heap",
            self.schema,
            area=Area.WORK,
        )
        run.create()
        for row in rows:
            run.append(row)
        return run

    def _merge_batch(self, runs: list[HeapFile], pass_no: int, batch_no: int) -> HeapFile:
        output = HeapFile(
            self.pool,
            f"{self.name}_p{pass_no}_r{batch_no}.heap",
            self.schema,
            area=Area.WORK,
        )
        output.create()
        queue = []
        serial = 0
        for index, run in enumerate(runs):
            run.reset()
            item = run.scan()
            if item is not None:
                heapq.heappush(queue, (self._key(item[1]), serial, index, item[1]))
                serial += 1

        while queue:
            _, _, index, row = heapq.heappop(queue)
            output.append(row)
            item = runs[index].scan()
            if item is not None:
                heapq.heappush(queue, (self._key(item[1]), serial, index, item[1]))
                serial += 1
        return output

    def _key(self, row: tuple) -> tuple:
        return tuple((row[index] is not None, row[index]) for index in self._positions)
