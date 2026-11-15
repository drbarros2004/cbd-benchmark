"""Codificação binária de registros segundo o esquema físico."""

import struct
from datetime import date, timedelta

from minidb.storage.schema import Field, FieldType, Schema, check_row

_INT = struct.Struct("<i")
_REAL = struct.Struct("<d")
_PAIR = struct.Struct("<HH")
_COUNT = struct.Struct("<H")
_EPOCH = date(1970, 1, 1)
_MAX_OFFSET = 0xFFFF


def max_encoded_size(schema: Schema) -> int:
    """Calcula o maior tamanho possível de um registro do esquema."""
    _, size = _layout(schema)
    for field in schema.fields:
        if field.max_items:
            width = {
                FieldType.REAL: _REAL.size,
                FieldType.INT: _INT.size,
                FieldType.DATE: _INT.size,
            }.get(field.type, field.size)
            size += _COUNT.size + field.max_items * (_COUNT.size + width)
        elif field.type == FieldType.VARCHAR:
            size += field.size
    return size


def encode_record(schema: Schema, row: tuple) -> bytes:
    """Serializa uma linha usando parte fixa, null bitmap e dados variáveis."""
    check_row(schema, row)
    fixed_size, variable_start = _layout(schema)
    fixed = bytearray(variable_start)
    payload = bytearray()
    cursor = 0

    for index, (field, value) in enumerate(zip(schema.fields, row, strict=True)):
        width = _fixed_width(field)
        if value is None:
            fixed[fixed_size + index // 8] |= 1 << (index % 8)
        elif _is_variable(field):
            encoded = _encode_variable(field, value)
            offset = variable_start + len(payload)
            if offset > _MAX_OFFSET or len(encoded) > _MAX_OFFSET:
                raise ValueError("registro excede o limite de 65535 bytes")
            _PAIR.pack_into(fixed, cursor, offset, len(encoded))
            payload.extend(encoded)
        else:
            fixed[cursor : cursor + width] = _encode_fixed(field, value)
        cursor += width

    if len(fixed) + len(payload) > _MAX_OFFSET:
        raise ValueError("registro excede o limite de 65535 bytes")
    return bytes(fixed + payload)


def decode_record(schema: Schema, data: bytes | memoryview) -> tuple:
    """Desserializa um registro e rejeita deslocamentos fora da faixa."""
    view = memoryview(data)
    fixed_size, variable_start = _layout(schema)
    if len(view) < variable_start:
        raise ValueError("registro menor que a parte fixa")

    row: list[object] = []
    cursor = 0
    for index, field in enumerate(schema.fields):
        width = _fixed_width(field)
        is_null = bool(view[fixed_size + index // 8] & (1 << (index % 8)))
        if is_null:
            value: object = None
        elif _is_variable(field):
            offset, size = _PAIR.unpack_from(view, cursor)
            if offset < variable_start or offset + size > len(view):
                raise ValueError(f"{field.name}: deslocamento fora do registro")
            value = _decode_variable(field, view[offset : offset + size])
        else:
            value = _decode_fixed(field, view[cursor : cursor + width])
        row.append(value)
        cursor += width

    result = tuple(row)
    check_row(schema, result)
    return result


def _layout(schema: Schema) -> tuple[int, int]:
    # tamanho da parte fixa e início dos dados variáveis, depois do null bitmap de um bit por campo
    fixed_size = sum(_fixed_width(field) for field in schema.fields)
    bitmap_size = (len(schema.fields) + 7) // 8
    return fixed_size, fixed_size + bitmap_size


def _is_variable(field: Field) -> bool:
    return field.max_items > 0 or field.type == FieldType.VARCHAR


def _fixed_width(field: Field) -> int:
    if _is_variable(field):
        return _PAIR.size
    match field.type:
        case FieldType.INT | FieldType.DATE:
            return _INT.size
        case FieldType.REAL:
            return _REAL.size
        case FieldType.CHAR:
            return field.size
        case _:
            raise ValueError(f"tipo de campo sem layout fixo: {field.type}")


def _encode_fixed(field: Field, value: object) -> bytes:
    match field.type:
        case FieldType.INT:
            return _INT.pack(value)
        case FieldType.REAL:
            return _REAL.pack(value)
        case FieldType.DATE:
            return _INT.pack((value - _EPOCH).days)
        case FieldType.CHAR:
            encoded = value.encode()
            return encoded + bytes(field.size - len(encoded))
        case _:
            raise ValueError(f"tipo de campo sem codificação fixa: {field.type}")


def _decode_fixed(field: Field, data: memoryview) -> object:
    match field.type:
        case FieldType.INT:
            return _INT.unpack(data)[0]
        case FieldType.REAL:
            return _REAL.unpack(data)[0]
        case FieldType.DATE:
            return _EPOCH + timedelta(days=_INT.unpack(data)[0])
        case FieldType.CHAR:
            return bytes(data).rstrip(b"\0").decode()
        case _:
            raise ValueError(f"tipo de campo sem decodificação fixa: {field.type}")


def _encode_variable(field: Field, value: object) -> bytes:
    if not field.max_items:
        return value.encode()
    result = bytearray(_COUNT.pack(len(value)))
    for item in value:
        encoded = _encode_item(field, item)
        if len(encoded) > _MAX_OFFSET:
            raise ValueError(f"{field.name}: item excede 65535 bytes")
        result.extend(_COUNT.pack(len(encoded)))
        result.extend(encoded)
    return bytes(result)


def _decode_variable(field: Field, data: memoryview) -> object:
    if not field.max_items:
        return bytes(data).decode()
    if len(data) < _COUNT.size:
        raise ValueError(f"{field.name}: lista truncada")
    count = _COUNT.unpack_from(data)[0]
    if count > field.max_items:
        raise ValueError(f"{field.name}: lista excede {field.max_items} itens")
    cursor = _COUNT.size
    result = []
    for _ in range(count):
        if cursor + _COUNT.size > len(data):
            raise ValueError(f"{field.name}: tamanho de item fora da lista")
        size = _COUNT.unpack_from(data, cursor)[0]
        cursor += _COUNT.size
        if cursor + size > len(data):
            raise ValueError(f"{field.name}: item fora da lista")
        result.append(_decode_item(field, data[cursor : cursor + size]))
        cursor += size
    if cursor != len(data):
        raise ValueError(f"{field.name}: bytes excedentes na lista")
    return result


def _encode_item(field: Field, value: object) -> bytes:
    match field.type:
        case FieldType.INT:
            return _INT.pack(value)
        case FieldType.REAL:
            return _REAL.pack(value)
        case FieldType.DATE:
            return _INT.pack((value - _EPOCH).days)
        case FieldType.CHAR | FieldType.VARCHAR:
            return value.encode()
        case _:
            raise ValueError(f"tipo de item desconhecido: {field.type}")


def _decode_item(field: Field, data: memoryview) -> object:
    match field.type:
        case FieldType.INT:
            if len(data) != _INT.size:
                raise ValueError(f"{field.name}: inteiro com tamanho inválido")
            return _INT.unpack(data)[0]
        case FieldType.REAL:
            if len(data) != _REAL.size:
                raise ValueError(f"{field.name}: real com tamanho inválido")
            return _REAL.unpack(data)[0]
        case FieldType.DATE:
            if len(data) != _INT.size:
                raise ValueError(f"{field.name}: data com tamanho inválido")
            return _EPOCH + timedelta(days=_INT.unpack(data)[0])
        case FieldType.CHAR | FieldType.VARCHAR:
            return bytes(data).decode()
        case _:
            raise ValueError(f"tipo de item desconhecido: {field.type}")
