"""Operações comuns dos arquivos organizados por uma chave."""

from collections.abc import Iterator
from math import isnan

from minidb.buffer import Area, BufferPool
from minidb.files import BlockId
from minidb.storage.page import RecordId
from minidb.storage.record import decode_record, encode_record
from minidb.storage.schema import Schema

type Item = tuple[RecordId, tuple]


class OrganizedFile:
    """Arquivo com cursor de busca e varredura."""

    def __init__(
        self,
        pool: BufferPool,
        name: str,
        schema: Schema,
        fields: tuple[str, ...],
        *,
        unique: bool,
        area: Area = Area.DATA,
    ) -> None:
        if not fields or len(set(fields)) != len(fields):
            raise ValueError("campos de organização inválidos")
        self.positions = tuple(schema.names.index(name) for name in fields)
        key_fields = tuple(schema.fields[i] for i in self.positions)
        if any(field.max_items for field in key_fields):
            raise ValueError("campo de organização deve ser escalar")
        self.key_schema = Schema(name, key_fields, fields)
        self.pool = pool
        self.name = name
        self.schema = schema
        self.unique = unique
        self.area = area
        self._file_id: int | None = None
        self.reset()

    def _start(self, *, create: bool) -> None:
        opener = self.pool.create_file if create else self.pool.open_file
        self._file_id = opener(self.name, self.area)
        self.reset()

    def close(self) -> None:
        """Fecha o arquivo e grava suas páginas."""
        self.pool.close(self._block(0).file_id)
        self._file_id = None
        self.reset()

    def _block(self, number: int) -> BlockId:
        if self._file_id is None:
            raise RuntimeError("arquivo fechado")
        return BlockId(self._file_id, number)

    def _allocate(self) -> int:
        return self.pool.allocate(self._block(0).file_id).block_no

    @property
    def file_id(self) -> int:
        """Identificador do arquivo no pool."""
        return self._block(0).file_id

    @property
    def data_blocks(self) -> int:
        """Conta os blocos alocados no arquivo, excluídos cabeçalho e blocos livres."""
        file_id = self._block(0).file_id
        return self.pool.num_blocks(file_id) - self.pool.free_blocks(file_id) - 1

    def _key(self, row: tuple) -> tuple:
        return tuple(row[i] for i in self.positions)

    def _encode_key(self, key: tuple) -> bytes:
        if any(isinstance(value, float) and isnan(value) for value in key):
            raise ValueError("NaN não pode ser usado como chave")
        normalized = tuple(
            0.0 if isinstance(value, float) and value == 0 else value for value in key
        )
        return encode_record(self.key_schema, normalized)

    def _normalize_key(self, key: object) -> tuple:
        values = key if isinstance(key, tuple) else (key,)
        return decode_record(self.key_schema, self._encode_key(values))

    def reset(self) -> None:
        """Reinicia os cursores de busca e varredura."""
        self._search: Iterator[Item] = iter(())
        self._scan: Iterator[Item] | None = None
        # área das páginas lidas pela varredura, só durante uma chamada de scan
        self._scan_area: Area | None = None

    def find(self, key: object) -> Item | None:
        """Devolve o primeiro registro correspondente à chave."""
        self._search = self._matching(self._normalize_key(key))
        return self.find_next()

    def find_next(self) -> Item | None:
        """Devolve o próximo registro da busca."""
        return next(self._search, None)

    def find_all(self, key: object) -> list[Item]:
        """Devolve todos os registros correspondentes à chave."""
        return list(self._matching(self._normalize_key(key)))

    def scan(self, area: Area | None = None) -> Item | None:
        """Devolve o próximo registro da varredura, com as páginas lidas em area, se dada."""
        if self._scan is None:
            self._scan = self._entries()
        self._scan_area = area
        try:
            return next(self._scan, None)
        finally:
            self._scan_area = None
