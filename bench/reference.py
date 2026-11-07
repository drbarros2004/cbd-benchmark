"""Implementação de referência: a mesma base carregada no SQLite."""

import json
import sqlite3
from datetime import date

from bench.schema import TABLES
from minidb.storage import FieldType, Schema

_SQL_TYPES = {
    FieldType.INT: "INTEGER",
    FieldType.REAL: "REAL",
    FieldType.DATE: "TEXT",
    FieldType.CHAR: "TEXT",
    FieldType.VARCHAR: "TEXT",
}


def ddl(schema: Schema) -> str:
    """CREATE TABLE do SQLite gerado do esquema; listas viram texto JSON."""
    lines = [
        f"{f.name} {'TEXT' if f.max_items else _SQL_TYPES[f.type]}"
        + ("" if f.nullable else " NOT NULL")
        for f in schema.fields
    ]
    lines.append(f"PRIMARY KEY ({', '.join(schema.key)})")
    lines += [f"UNIQUE ({field})" for field in schema.unique]
    lines += [
        f"FOREIGN KEY ({field}) REFERENCES {table} ({ref})"
        for field, table, ref in schema.foreign_keys
    ]
    return f"CREATE TABLE {schema.name} (\n  " + ",\n  ".join(lines) + "\n)"


def to_sql(value: object) -> object:
    """Valor como o SQLite o guarda: listas em JSON e datas em ISO."""
    if isinstance(value, list):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, date):
        return value.isoformat()
    return value


def load(tables: dict[str, list[tuple]], path: str = ":memory:") -> sqlite3.Connection:
    """Carrega as tabelas geradas no SQLite e devolve a conexão."""
    conn = sqlite3.connect(path)
    for name, schema in TABLES.items():
        conn.execute(ddl(schema))
        marks = ", ".join("?" * len(schema.fields))
        rows = ([to_sql(v) for v in row] for row in tables[name])
        conn.executemany(f"INSERT INTO {name} VALUES ({marks})", rows)
    conn.commit()
    return conn
