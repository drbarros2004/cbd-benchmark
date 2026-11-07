"""Vocabulário do esquema: tipos de campo, campos e tabelas, como o catálogo os guarda."""

from dataclasses import dataclass
from datetime import date
from enum import StrEnum


class FieldType(StrEnum):
    """Tipos de campo e seu tamanho no registro."""

    INT = "INT"  # 4 bytes, com sinal
    REAL = "REAL"  # 8 bytes, float de 64 bits
    DATE = "DATE"  # 4 bytes, dias desde 1970-01-01
    CHAR = "CHAR"  # size bytes fixos
    VARCHAR = "VARCHAR"  # até size bytes em UTF-8


INT_MIN, INT_MAX = -(2**31), 2**31 - 1


@dataclass(frozen=True)
class Field:
    """Campo de uma tabela; max_items > 0 o torna multivalorado (lista, nunca nula)."""

    name: str
    type: FieldType
    size: int = 0  # bytes de CHAR e VARCHAR
    nullable: bool = False
    max_items: int = 0


@dataclass(frozen=True)
class Schema:
    """Esquema de uma tabela: campos, chave primária, campos UNIQUE e chaves estrangeiras."""

    name: str
    fields: tuple[Field, ...]
    key: tuple[str, ...]
    unique: tuple[str, ...] = ()
    # (campo, tabela referenciada, campo referenciado)
    foreign_keys: tuple[tuple[str, str, str], ...] = ()

    @property
    def names(self) -> tuple[str, ...]:
        """Nomes dos campos, na ordem do registro."""
        return tuple(f.name for f in self.fields)


def check_value(field: Field, value: object) -> None:
    """Levanta ValueError se o valor não cabe no campo."""
    if field.max_items:
        if not isinstance(value, list) or len(value) > field.max_items:
            raise ValueError(f"{field.name}: lista com até {field.max_items} itens")
        for item in value:
            _check_scalar(field, item)
    elif value is None:
        if not field.nullable:
            raise ValueError(f"{field.name}: não aceita nulo")
    else:
        _check_scalar(field, value)


def _check_scalar(field: Field, value: object) -> None:
    """Confere o tipo e o tamanho de um valor escalar."""
    match field.type:
        case FieldType.INT:
            ok = type(value) is int and INT_MIN <= value <= INT_MAX
        case FieldType.REAL:
            ok = type(value) is float
        case FieldType.DATE:
            ok = type(value) is date
        case FieldType.CHAR | FieldType.VARCHAR:
            ok = isinstance(value, str) and len(value.encode()) <= field.size
        case _:
            ok = False
    if not ok:
        raise ValueError(f"{field.name}: {value!r} não cabe em {field.type}({field.size})")


def check_row(schema: Schema, row: tuple) -> None:
    """Levanta ValueError se a linha não respeita o esquema."""
    if len(row) != len(schema.fields):
        raise ValueError(f"{schema.name}: {len(row)} valores para {len(schema.fields)} campos")
    for field, value in zip(schema.fields, row, strict=True):
        check_value(field, value)
