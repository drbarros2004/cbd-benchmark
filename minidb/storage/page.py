"""Slotted page com diretório de slots no início e registros no fim do bloco."""

import struct

_HEADER = struct.Struct("<HH")  # número de slots, início dos registros
_SLOT = struct.Struct("<HH")  # posição, tamanho


def initialize_page(page: memoryview) -> None:
    """Inicializa uma página de dados vazia."""
    if len(page) > 0xFFFF or len(page) < _HEADER.size + _SLOT.size:
        raise ValueError("tamanho de página inválido")
    page[:] = bytes(len(page))
    _HEADER.pack_into(page, 0, 0, len(page))


def insert_record(page: memoryview, record: bytes) -> int:
    """Insere um registro e devolve seu número de slot."""
    if not record:
        raise ValueError("registro vazio")
    slot_count, free_end = _read_header(page)
    slot_no = _free_slot(page, slot_count)
    grows_directory = slot_no is None
    directory_end = _HEADER.size + (slot_count + grows_directory) * _SLOT.size
    record_start = free_end - len(record)
    if record_start < directory_end:
        raise OverflowError("registro não cabe na página")
    page[record_start:free_end] = record
    if slot_no is None:
        slot_no = slot_count
        slot_count += 1
    _SLOT.pack_into(page, _HEADER.size + slot_no * _SLOT.size, record_start, len(record))
    _HEADER.pack_into(page, 0, slot_count, record_start)
    return slot_no


def can_insert(page: memoryview, record_size: int) -> bool:
    """Indica se cabe um novo slot e um registro desse tamanho."""
    return record_size > 0 and record_size <= free_space(page)


def free_space(page: memoryview) -> int:
    """Bytes disponíveis para o próximo registro, incluindo o custo de um novo slot."""
    slot_count, free_end = _read_header(page)
    slot_cost = 0 if _free_slot(page, slot_count) is not None else _SLOT.size
    return free_end - (_HEADER.size + slot_count * _SLOT.size) - slot_cost


def delete_record(page: memoryview, slot_no: int) -> None:
    """Remove um registro e compacta os registros mantendo os números dos slots."""
    slot_count, _ = _read_header(page)
    if not 0 <= slot_no < slot_count:
        raise IndexError(f"slot fora da página: {slot_no}")
    position, size = _SLOT.unpack_from(page, _HEADER.size + slot_no * _SLOT.size)
    if size == 0:
        raise KeyError(slot_no)
    if position + size > len(page):
        raise ValueError(f"slot {slot_no}: registro fora da página")
    _SLOT.pack_into(page, _HEADER.size + slot_no * _SLOT.size, 0, 0)
    _compact(page, slot_count)


def read_record(page: memoryview, slot_no: int) -> bytes | None:
    """Copia o registro do slot, ou devolve None para um slot removido."""
    slot_count, _ = _read_header(page)
    if not 0 <= slot_no < slot_count:
        raise IndexError(f"slot fora da página: {slot_no}")
    position, size = _SLOT.unpack_from(page, _HEADER.size + slot_no * _SLOT.size)
    if size == 0:
        return None
    directory_end = _HEADER.size + slot_count * _SLOT.size
    if position < directory_end or position + size > len(page):
        raise ValueError(f"slot {slot_no}: registro fora da página")
    return bytes(page[position : position + size])


def records(page: memoryview) -> list[tuple[int, bytes]]:
    """Copia os registros válidos da página na ordem dos slots."""
    slot_count, _ = _read_header(page)
    result = []
    for slot_no in range(slot_count):
        record = read_record(page, slot_no)
        if record is not None:
            result.append((slot_no, record))
    return result


def _free_slot(page: memoryview, slot_count: int) -> int | None:
    for slot_no in range(slot_count):
        _, size = _SLOT.unpack_from(page, _HEADER.size + slot_no * _SLOT.size)
        if size == 0:
            return slot_no
    return None


def _compact(page: memoryview, slot_count: int) -> None:
    live = []
    for slot_no in range(slot_count):
        position, size = _SLOT.unpack_from(page, _HEADER.size + slot_no * _SLOT.size)
        if size:
            directory_end = _HEADER.size + slot_count * _SLOT.size
            if position < directory_end or position + size > len(page):
                raise ValueError(f"slot {slot_no}: registro fora da página")
            live.append((slot_no, bytes(page[position : position + size])))

    free_end = len(page)
    page[_HEADER.size + slot_count * _SLOT.size :] = bytes(
        len(page) - (_HEADER.size + slot_count * _SLOT.size)
    )
    for slot_no, record in live:
        free_end -= len(record)
        page[free_end : free_end + len(record)] = record
        _SLOT.pack_into(page, _HEADER.size + slot_no * _SLOT.size, free_end, len(record))
    _HEADER.pack_into(page, 0, slot_count, free_end)


def _read_header(page: memoryview) -> tuple[int, int]:
    if len(page) < _HEADER.size:
        raise ValueError("página menor que o cabeçalho")
    slot_count, free_end = _HEADER.unpack_from(page)
    directory_end = _HEADER.size + slot_count * _SLOT.size
    if directory_end > len(page) or not directory_end <= free_end <= len(page):
        raise ValueError("cabeçalho da slotted page inválido")
    return slot_count, free_end
