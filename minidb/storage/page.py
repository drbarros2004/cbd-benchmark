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
    directory_end = _HEADER.size + (slot_count + 1) * _SLOT.size
    record_start = free_end - len(record)
    if record_start < directory_end:
        raise OverflowError("registro não cabe na página")
    page[record_start:free_end] = record
    _SLOT.pack_into(page, _HEADER.size + slot_count * _SLOT.size, record_start, len(record))
    _HEADER.pack_into(page, 0, slot_count + 1, record_start)
    return slot_count


def can_insert(page: memoryview, record_size: int) -> bool:
    """Indica se cabe um novo slot e um registro desse tamanho."""
    if record_size <= 0:
        return False
    slot_count, free_end = _read_header(page)
    directory_end = _HEADER.size + (slot_count + 1) * _SLOT.size
    return free_end - record_size >= directory_end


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


def _read_header(page: memoryview) -> tuple[int, int]:
    if len(page) < _HEADER.size:
        raise ValueError("página menor que o cabeçalho")
    slot_count, free_end = _HEADER.unpack_from(page)
    directory_end = _HEADER.size + slot_count * _SLOT.size
    if directory_end > len(page) or not directory_end <= free_end <= len(page):
        raise ValueError("cabeçalho da slotted page inválido")
    return slot_count, free_end
