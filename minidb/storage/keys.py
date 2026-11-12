"""Extração e codificação de chaves a partir de um esquema."""

from minidb.storage.record import decode_record, encode_record
from minidb.storage.schema import Field, FieldType, Schema, check_row


def key_fields(schema: Schema, names: tuple[str, ...]) -> tuple[Field, ...]:
    """Devolve os campos de uma chave na ordem pedida."""
    by_name = {field.name: field for field in schema.fields}
    if not names:
        raise ValueError("chave sem campos")
    try:
        return tuple(by_name[name] for name in names)
    except KeyError as error:
        raise ValueError(f"campo de chave inexistente: {error.args[0]}") from None


def row_key(schema: Schema, names: tuple[str, ...], row: tuple) -> tuple:
    """Extrai a chave de uma linha válida."""
    check_row(schema, row)
    positions = {name: i for i, name in enumerate(schema.names)}
    return tuple(row[positions[name]] for name in names)


def normalize_key(fields: tuple[Field, ...], key: object) -> tuple:
    """Normaliza chave escalar ou composta e valida seus valores."""
    values = key if isinstance(key, tuple) else (key,)
    schema = Schema("_key", fields, key=tuple(field.name for field in fields))
    check_row(schema, values)
    return values


def encode_key(fields: tuple[Field, ...], key: tuple) -> bytes:
    """Codifica a chave com o mesmo layout binário dos registros."""
    schema = Schema("_key", fields, key=tuple(field.name for field in fields))
    return encode_record(schema, key)


def decode_key(fields: tuple[Field, ...], data: bytes) -> tuple:
    """Decodifica uma chave produzida por encode_key."""
    schema = Schema("_key", fields, key=tuple(field.name for field in fields))
    return decode_record(schema, data)


def max_record_size(schema: Schema) -> int:
    """Limite superior do registro serializado para calcular capacidade de página."""
    fixed = sum(_fixed_width(field) for field in schema.fields)
    bitmap = (len(schema.fields) + 7) // 8
    variable = sum(_max_variable_size(field) for field in schema.fields)
    return fixed + bitmap + variable


def _fixed_width(field: Field) -> int:
    if field.max_items or field.type == FieldType.VARCHAR:
        return 4
    if field.type in (FieldType.INT, FieldType.DATE):
        return 4
    if field.type == FieldType.REAL:
        return 8
    if field.type == FieldType.CHAR:
        return field.size
    raise ValueError(f"tipo sem tamanho máximo: {field.type}")


def _max_variable_size(field: Field) -> int:
    if field.max_items:
        item_size = (
            field.size if field.type in (FieldType.CHAR, FieldType.VARCHAR) else _fixed_width(field)
        )
        return 2 + field.max_items * (2 + item_size)
    if field.type == FieldType.VARCHAR:
        return field.size
    return 0
