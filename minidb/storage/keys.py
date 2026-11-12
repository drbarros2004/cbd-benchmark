"""Extração e codificação de chaves a partir de um esquema."""

from minidb.storage.record import encode_record
from minidb.storage.schema import Field, Schema, check_row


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
