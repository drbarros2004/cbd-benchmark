"""Gerador da base da universidade, com seed explícita e fator scale."""

import random
from collections import defaultdict

from faker import Faker

SEMESTERS = ((2025, 1), (2025, 2), (2026, 1), (2026, 2))

# (nome, unidade, prefixo dos códigos de disciplina, duração em períodos)
COURSES = (
    ("Engenharia de Computação e Informação", "Escola Politécnica", "EEC", 10),
    ("Engenharia Civil", "Escola Politécnica", "ECV", 10),
    ("Engenharia Elétrica", "Escola Politécnica", "EEL", 10),
    ("Ciência da Computação", "Instituto de Computação", "ICP", 8),
    ("Matemática", "Instituto de Matemática", "MAT", 8),
    ("Matemática Aplicada", "Instituto de Matemática", "MAP", 8),
    ("Estatística", "Instituto de Matemática", "MAE", 8),
    ("Física", "Instituto de Física", "FIS", 8),
    ("Química", "Instituto de Química", "IQG", 8),
    ("Astronomia", "Observatório do Valongo", "OVA", 8),
)

# um tema por disciplina de cada curso
TOPICS = (
    "Cálculo",
    "Álgebra Linear",
    "Programação",
    "Estruturas de Dados",
    "Probabilidade",
    "Física Básica",
    "Química Geral",
    "Mecânica",
    "Eletromagnetismo",
    "Métodos Numéricos",
    "Banco de Dados",
    "Redes",
    "Inferência Estatística",
    "Geometria Analítica",
    "Circuitos",
    "Termodinâmica",
    "Análise Real",
    "Otimização",
    "Sistemas Operacionais",
    "Compiladores",
    "Teoria dos Grafos",
    "Equações Diferenciais",
    "Laboratório",
    "Projeto Integrado",
    "Seminários",
)

PROFESSORS = 500
CLASSES = 5000  # turmas em scale = 1
STUDENTS = 20000  # alunos em scale = 1
COURSES_PER_SEMESTER = 4  # disciplinas cursadas por semestre
ADVISED = 0.3  # fração dos alunos com orientador


def _fit(text: str, size: int) -> str:
    """Corta o texto para caber em size bytes de UTF-8."""
    return text.encode()[:size].decode(errors="ignore")


def _digits(text: str) -> str:
    """Só os dígitos do texto."""
    return "".join(c for c in text if c.isdigit())


def generate(seed: int, scale: float = 1.0) -> dict[str, list[tuple]]:
    """Gera a base: para cada tabela, as linhas como tuplas na ordem dos campos."""
    rng = random.Random(seed)
    fake = Faker("pt_BR")
    fake.seed_instance(seed)

    def address() -> tuple:
        return (
            _fit(fake.street_name(), 60),
            _fit(fake.building_number(), 8),
            _fit(fake.bairro(), 40),
            _fit(fake.city(), 40),
            fake.estado_sigla(),
            _digits(fake.postcode()),
        )

    def phones() -> list[str]:
        return [_fit(fake.phone_number(), 20) for _ in range(rng.randint(1, 3))]

    # professores, agrupados por unidade para sortear coordenador, professor e orientador
    units = sorted({unit for _, unit, _, _ in COURSES})
    professor = []
    by_unit = defaultdict(list)
    for siape in rng.sample(range(1_000_000, 10_000_000), PROFESSORS):
        unit = rng.choice(units)
        by_unit[unit].append(siape)
        emails = [fake.email() for _ in range(rng.randint(1, 3))]
        degree = rng.choice(("Doutorado", "Doutorado", "Doutorado", "Mestrado"))
        professor.append((siape, _fit(fake.name(), 60), unit, degree, emails))

    curso, disciplina = [], []
    course_unit = {}
    credits = {}
    disciplines_of = defaultdict(list)
    codes = rng.sample(range(10**9, 10**10), len(COURSES))
    for (name, unit, prefix, periods), number in zip(COURSES, codes, strict=True):
        code = str(number)
        course_unit[code] = unit
        curso.append(
            (
                code,
                name,
                unit,
                periods,
                periods * 450,
                rng.choice(by_unit[unit]),
                fake.email(),
                *address(),
                phones(),
            )
        )
        topics = rng.sample(TOPICS, len(TOPICS))
        numbers = sorted(rng.sample(range(100, 1000), len(TOPICS)))
        earlier = []  # (período, código) das disciplinas já criadas no curso
        for i, (topic, num) in enumerate(zip(topics, numbers, strict=True)):
            period = 1 + i * periods // len(TOPICS)
            dcode = f"{prefix}{num}"
            credit = rng.choice((2.0, 4.0, 4.0, 5.0, 6.0))
            before = [c for p, c in earlier if p < period]
            requisites = rng.sample(before, min(rng.randint(0, 3), len(before)))
            ementa = _fit(f"{topic}: {fake.sentence(nb_words=8)}", 80)
            disciplina.append(
                (
                    dcode,
                    code,
                    topic,
                    ementa,
                    credit,
                    int(credit * 15),
                    rng.choice((0, 0, 30)),
                    rng.choice((0, 0, 0, 30)),
                    period,
                    requisites,
                )
            )
            earlier.append((period, dcode))
            credits[dcode] = credit
            disciplines_of[code].append(dcode)

    # turmas, indexadas por (curso, semestre) -> disciplina -> números das turmas
    turma = []
    offered = defaultdict(lambda: defaultdict(list))
    n_classes = round(CLASSES * scale)
    course_of = {d[0]: d[1] for d in disciplina}
    all_disciplines = [d[0] for d in disciplina]
    # cada disciplina tem turmas em cada semestre na proporção dos alunos que já ingressaram
    # nele (1, 2, 3 e 4 quartos), para as turmas terem tamanho parecido
    slots = [(d, s) for d in all_disciplines for s in range(len(SEMESTERS)) for _ in range(s + 1)]
    rng.shuffle(slots)
    for num in range(1, n_classes + 1):
        dcode, s = slots[num % len(slots)]
        year, term = SEMESTERS[s]
        days = rng.choice(("SEG QUA", "TER QUI", "QUA SEX", "SEG", "SEX"))
        hour = rng.choice((8, 10, 13, 15, 18, 20))
        room = f"{rng.choice('ABCDEFGH')}-{rng.randint(100, 250)}"
        teacher = rng.choice(by_unit[course_unit[course_of[dcode]]])
        turma.append((num, dcode, year, term, f"{days} {hour:02d}-{hour + 2:02d}", room, teacher))
        offered[course_of[dcode], s][dcode].append(num)

    # alunos: o DRE é 1 + ano de ingresso com 2 dígitos + 6 dígitos sem repetição no ano
    n_students = round(STUDENTS * scale)
    entry = [rng.randrange(len(SEMESTERS)) for _ in range(n_students)]
    suffixes = {
        year: iter(rng.sample(range(10**6), sum(SEMESTERS[e][0] == year for e in entry)))
        for year in {y for y, _ in SEMESTERS}
    }
    aluno, detalhes, inscricao = [], [], []
    course_codes = [c[0] for c in curso]
    for e in entry:
        year = SEMESTERS[e][0]
        dre = int(f"1{year % 100:02d}{next(suffixes[year]):06d}")
        cpf = _digits(fake.unique.cpf())
        sex = rng.choice("FM")
        name = fake.name_female() if sex == "F" else fake.name_male()
        code = rng.choice(course_codes)
        advisor = rng.choice(by_unit[course_unit[code]]) if rng.random() < ADVISED else None

        # a média de cada disciplina gira em torno da aptidão do aluno, e o CR sai das médias
        aptitude = rng.gauss(5, 1.7)
        weighted = total = 0.0
        for s in range(e, len(SEMESTERS)):
            classes = offered[code, s]
            for dcode in rng.sample(sorted(classes), min(COURSES_PER_SEMESTER, len(classes))):
                grade = round(min(10.0, max(0.0, aptitude + rng.gauss(0, 1))), 1)
                attendance = round(min(100.0, max(0.0, rng.gauss(85, 10))), 1)
                inscricao.append((dre, rng.choice(classes[dcode]), attendance, grade))
                weighted += grade * credits[dcode]
                total += credits[dcode]
        cr = round(weighted / total, 2) if total else None

        emails = [fake.email() for _ in range(rng.randint(0, 3))]
        birth = fake.date_of_birth(minimum_age=17, maximum_age=35)
        aluno.append((dre, cpf, _fit(name, 60), birth, sex, *address(), emails, code, cr, advisor))
        detalhes.append(
            (
                cpf,
                _fit(fake.rg(), 12),
                _fit(fake.name_female(), 60),
                _fit(fake.name_male(), 60) if rng.random() < 0.85 else None,
                _fit(fake.name(), 60) if rng.random() < 0.02 else None,
                _fit(fake.city(), 40),
                fake.estado_sigla(),
                phones(),
                rng.choices(
                    ("SISU", "Transferência", "Reingresso", "Mudança de curso"), (85, 6, 4, 5)
                )[0],
            )
        )

    tables = {
        "professor": professor,
        "curso": curso,
        "disciplina": disciplina,
        "turma": turma,
        "aluno": aluno,
        "detalhes_do_aluno": detalhes,
        "inscricao": inscricao,
    }
    # ordem embaralhada: o heap não fica ordenado por nenhum campo sem querer
    for rows in tables.values():
        rng.shuffle(rows)
    return tables
