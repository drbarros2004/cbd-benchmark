"""Esquema físico da base da universidade; um NATURAL JOIN da matriz junta só pela PK e FK."""

from minidb.storage import Field, FieldType, Schema

# pelo nome: desempacotar o enum dependeria da ordem em que os tipos foram declarados
INT, REAL, DATE = FieldType.INT, FieldType.REAL, FieldType.DATE
CHAR, VARCHAR = FieldType.CHAR, FieldType.VARCHAR


def _address(prefix: str = "") -> tuple[Field, ...]:
    """Endereço achatado em componentes."""
    return (
        Field(f"{prefix}logradouro", VARCHAR, 60),
        Field(f"{prefix}numero", VARCHAR, 8),
        Field(f"{prefix}bairro", VARCHAR, 40),
        Field(f"{prefix}cidade", VARCHAR, 40),
        Field(f"{prefix}uf", CHAR, 2),
        Field(f"{prefix}cep", CHAR, 8),
    )


_SCHEMAS = (
    Schema(
        "professor",
        (
            Field("siape", INT),
            Field("nome_professor", VARCHAR, 60),
            Field("unidade", VARCHAR, 40),
            Field("titulacao", VARCHAR, 10),
            Field("emails_professor", VARCHAR, 60, max_items=3),
        ),
        key=("siape",),
    ),
    Schema(
        "curso",
        (
            Field("cod_curso", CHAR, 10),
            Field("nome_curso", VARCHAR, 60),
            Field("unidade_curso", VARCHAR, 40),
            Field("duracao_periodos", INT),
            Field("ch_minima", INT),
            Field("siape_coordenador", INT),
            Field("email_secretaria", VARCHAR, 60),
            *_address("secretaria_"),
            Field("telefones_secretaria", VARCHAR, 20, max_items=3),
        ),
        key=("cod_curso",),
        foreign_keys=(("siape_coordenador", "professor", "siape"),),
    ),
    Schema(
        "disciplina",
        (
            Field("cod_disciplina", CHAR, 6),
            Field("cod_curso", CHAR, 10),
            Field("nome_disciplina", VARCHAR, 60),
            Field("ementa", VARCHAR, 80),
            Field("creditos", REAL),
            Field("ch_teorica", INT),
            Field("ch_pratica", INT),
            Field("ch_extensao", INT),
            Field("periodo_recomendado", INT),
            Field("requisitos", CHAR, 6, max_items=4),
        ),
        key=("cod_disciplina",),
        foreign_keys=(("cod_curso", "curso", "cod_curso"),),
    ),
    Schema(
        "turma",
        (
            Field("num_turma", INT),
            Field("cod_disciplina", CHAR, 6),
            Field("ano", INT),
            Field("periodo", INT),
            Field("horario", VARCHAR, 20),
            Field("sala", VARCHAR, 10),
            Field("siape_professor", INT),
        ),
        key=("num_turma",),
        foreign_keys=(
            ("cod_disciplina", "disciplina", "cod_disciplina"),
            ("siape_professor", "professor", "siape"),
        ),
    ),
    Schema(
        "aluno",
        (
            Field("dre", INT),
            Field("cpf", CHAR, 11),
            Field("nome", VARCHAR, 60),
            Field("nascimento", DATE),
            Field("sexo", CHAR, 1),
            *_address(),
            Field("emails", VARCHAR, 60, max_items=3),
            Field("cod_curso", CHAR, 10),
            Field("cr", REAL, nullable=True),
            Field("siape_orientador", INT, nullable=True),
        ),
        key=("dre",),
        unique=("cpf",),
        foreign_keys=(
            ("cod_curso", "curso", "cod_curso"),
            ("siape_orientador", "professor", "siape"),
        ),
    ),
    Schema(
        "detalhes_do_aluno",
        (
            Field("cpf", CHAR, 11),
            Field("rg", VARCHAR, 12),
            Field("nome_mae", VARCHAR, 60),
            Field("nome_pai", VARCHAR, 60, nullable=True),
            Field("nome_social", VARCHAR, 60, nullable=True),
            Field("naturalidade_cidade", VARCHAR, 40),
            Field("naturalidade_uf", CHAR, 2),
            Field("telefones", VARCHAR, 20, max_items=3),
            Field("forma_ingresso", VARCHAR, 20),
        ),
        key=("cpf",),
        foreign_keys=(("cpf", "aluno", "cpf"),),
    ),
    Schema(
        "inscricao",
        (
            Field("dre", INT),
            Field("num_turma", INT),
            Field("frequencia", REAL),
            Field("media_final", REAL),
        ),
        key=("dre", "num_turma"),
        foreign_keys=(("dre", "aluno", "dre"), ("num_turma", "turma", "num_turma")),
    ),
)

TABLES: dict[str, Schema] = {s.name: s for s in _SCHEMAS}
