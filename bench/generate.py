"""Gerador da base da universidade, com seed explícita e fator scale."""

import random
from collections import defaultdict
from datetime import date, timedelta

from faker import Faker

SEMESTERS = ((2025, 1), (2025, 2), (2026, 1), (2026, 2))

# ciclos básicos compartilhados, em ordem de currículo
ENGINEERING = (
    "Cálculo I",
    "Física I",
    "Química Geral",
    "Programação",
    "Desenho Técnico",
    "Cálculo II",
    "Física II",
    "Álgebra Linear",
    "Física Experimental",
    "Cálculo III",
    "Física III",
    "Mecânica",
    "Probabilidade e Estatística",
    "Cálculo IV",
    "Cálculo Numérico",
)
SCIENCES = (
    "Cálculo I",
    "Geometria Analítica",
    "Física I",
    "Programação",
    "Cálculo II",
    "Álgebra Linear",
    "Física II",
    "Cálculo III",
    "Probabilidade",
    "Cálculo Numérico",
)

# (nome, unidade, prefixo dos códigos de disciplina, duração em períodos, disciplinas)
COURSES = (
    (
        "Engenharia de Computação e Informação",
        "Escola Politécnica",
        "EEC",
        10,
        ENGINEERING
        + (
            "Estruturas de Dados",
            "Circuitos Lógicos",
            "Sistemas Digitais",
            "Arquitetura de Computadores",
            "Sistemas Operacionais",
            "Banco de Dados",
            "Redes de Computadores",
            "Compiladores",
            "Engenharia de Software",
            "Projeto de Graduação",
        ),
    ),
    (
        "Engenharia Civil",
        "Escola Politécnica",
        "ECV",
        10,
        ENGINEERING
        + (
            "Topografia",
            "Resistência dos Materiais",
            "Materiais de Construção",
            "Mecânica dos Solos",
            "Hidráulica",
            "Estruturas de Concreto",
            "Estruturas de Aço",
            "Saneamento",
            "Transportes",
            "Projeto de Graduação",
        ),
    ),
    (
        "Engenharia Elétrica",
        "Escola Politécnica",
        "EEL",
        10,
        ENGINEERING
        + (
            "Circuitos Elétricos I",
            "Circuitos Elétricos II",
            "Eletromagnetismo",
            "Eletrônica I",
            "Sinais e Sistemas",
            "Eletrônica II",
            "Controle Linear",
            "Máquinas Elétricas",
            "Sistemas de Potência",
            "Projeto de Graduação",
        ),
    ),
    (
        "Ciência da Computação",
        "Instituto de Computação",
        "ICP",
        8,
        SCIENCES
        + (
            "Matemática Discreta",
            "Estruturas de Dados",
            "Algoritmos",
            "Teoria dos Grafos",
            "Arquitetura de Computadores",
            "Linguagens Formais",
            "Sistemas Operacionais",
            "Banco de Dados",
            "Redes de Computadores",
            "Compiladores",
            "Teoria da Computação",
            "Computação Gráfica",
            "Inteligência Artificial",
            "Engenharia de Software",
            "Monografia",
        ),
    ),
    (
        "Matemática",
        "Instituto de Matemática",
        "MAT",
        8,
        SCIENCES
        + (
            "Álgebra I",
            "Análise Real I",
            "Cálculo IV",
            "Álgebra II",
            "Análise Real II",
            "Equações Diferenciais",
            "Álgebra Linear II",
            "Teoria dos Números",
            "Variável Complexa",
            "Topologia",
            "Geometria Diferencial",
            "Medida e Integração",
            "Análise Funcional",
            "História da Matemática",
            "Monografia",
        ),
    ),
    (
        "Matemática Aplicada",
        "Instituto de Matemática",
        "MAP",
        8,
        SCIENCES
        + (
            "Análise Real I",
            "Cálculo IV",
            "Equações Diferenciais",
            "Estatística",
            "Álgebra Linear Numérica",
            "Métodos Numéricos",
            "Otimização",
            "Análise Real II",
            "Modelagem Matemática",
            "Processos Estocásticos",
            "Equações Diferenciais Parciais",
            "Pesquisa Operacional",
            "Matemática Financeira",
            "Controle Ótimo",
            "Monografia",
        ),
    ),
    (
        "Estatística",
        "Instituto de Matemática",
        "MAE",
        8,
        SCIENCES
        + (
            "Inferência Estatística",
            "Estatística Computacional",
            "Regressão Linear",
            "Amostragem",
            "Processos Estocásticos",
            "Planejamento de Experimentos",
            "Séries Temporais",
            "Análise Multivariada",
            "Estatística Bayesiana",
            "Modelos Lineares Generalizados",
            "Estatística Não Paramétrica",
            "Análise de Sobrevivência",
            "Controle de Qualidade",
            "Demografia",
            "Monografia",
        ),
    ),
    (
        "Física",
        "Instituto de Física",
        "FIS",
        8,
        SCIENCES
        + (
            "Física Experimental I",
            "Física III",
            "Física Experimental II",
            "Física IV",
            "Mecânica Clássica",
            "Métodos Matemáticos da Física",
            "Física Moderna",
            "Eletromagnetismo",
            "Termodinâmica",
            "Óptica",
            "Mecânica Quântica I",
            "Física Estatística",
            "Mecânica Quântica II",
            "Física do Estado Sólido",
            "Monografia",
        ),
    ),
    (
        "Química",
        "Instituto de Química",
        "IQG",
        8,
        SCIENCES
        + (
            "Química Geral I",
            "Química Experimental",
            "Química Geral II",
            "Química Orgânica I",
            "Química Inorgânica I",
            "Química Analítica",
            "Química Orgânica II",
            "Química Inorgânica II",
            "Química Analítica Experimental",
            "Físico-Química I",
            "Físico-Química II",
            "Bioquímica",
            "Espectroscopia",
            "Química Ambiental",
            "Monografia",
        ),
    ),
    (
        "Astronomia",
        "Observatório do Valongo",
        "OVA",
        8,
        SCIENCES
        + (
            "Astronomia Fundamental",
            "Física III",
            "Física IV",
            "Astronomia de Posição",
            "Mecânica Clássica",
            "Eletromagnetismo",
            "Física Moderna",
            "Mecânica Celeste",
            "Astrofísica Estelar",
            "Instrumentação Astronômica",
            "Astronomia Observacional",
            "Astrofísica Galáctica",
            "Astrofísica Extragaláctica",
            "Cosmologia",
            "Projeto Final",
        ),
    ),
)

# cidades reais com a UF, com peso maior para o estado do Rio
CITIES = (
    *[("Rio de Janeiro", "RJ")] * 8,
    ("Niterói", "RJ"),
    ("São Gonçalo", "RJ"),
    ("Duque de Caxias", "RJ"),
    ("Nova Iguaçu", "RJ"),
    ("Petrópolis", "RJ"),
    ("Volta Redonda", "RJ"),
    ("Campos dos Goytacazes", "RJ"),
    ("Macaé", "RJ"),
    ("São Paulo", "SP"),
    ("Campinas", "SP"),
    ("Belo Horizonte", "MG"),
    ("Juiz de Fora", "MG"),
    ("Vitória", "ES"),
    ("Salvador", "BA"),
    ("Recife", "PE"),
    ("Fortaleza", "CE"),
    ("Brasília", "DF"),
    ("Curitiba", "PR"),
    ("Porto Alegre", "RS"),
    ("Belém", "PA"),
    ("Manaus", "AM"),
    ("Goiânia", "GO"),
)

# frases da ementa, montadas a partir do nome da disciplina
SYLLABI = (
    "Conceitos fundamentais de {}.",
    "Teoria e aplicações de {}.",
    "{}: métodos, exercícios e projetos.",
    "Introdução a {} e estudo de casos.",
)

PROFESSORS = 500
SECTIONS = 5000  # turmas em scale = 1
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
            *rng.choice(CITIES),
            _digits(fake.postcode()),
        )

    def person(sex: str) -> str:
        # nome e sobrenome sem título: o fake.name() às vezes devolve "Dr." ou "Sra."
        first = fake.first_name_female() if sex == "F" else fake.first_name_male()
        return _fit(f"{first} {fake.last_name()}", 60)

    def phones() -> list[str]:
        return [_fit(fake.phone_number(), 20) for _ in range(rng.randint(1, 3))]

    # professores, agrupados por unidade para sortear coordenador, professor e orientador
    units = sorted({course[1] for course in COURSES})
    professors = []
    by_unit = defaultdict(list)
    for siape in rng.sample(range(1_000_000, 10_000_000), PROFESSORS):
        unit = rng.choice(units)
        by_unit[unit].append(siape)
        emails = [fake.email() for _ in range(rng.randint(1, 3))]
        degree = rng.choice(("Doutorado", "Doutorado", "Doutorado", "Mestrado"))
        professors.append((siape, person(rng.choice("FM")), unit, degree, emails))

    courses, disciplines = [], []
    course_unit = {}
    credits = {}
    codes = rng.sample(range(10**9, 10**10), len(COURSES))
    for (name, unit, prefix, periods, names), number in zip(COURSES, codes, strict=True):
        code = str(number)
        course_unit[code] = unit
        courses.append(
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
        # códigos crescentes na ordem do currículo, como no SIGA
        numbers = sorted(rng.sample(range(100, 1000), len(names)))
        earlier = []  # (período, código) das disciplinas já criadas no curso
        for i, (topic, num) in enumerate(zip(names, numbers, strict=True)):
            period = 1 + i * periods // len(names)
            dcode = f"{prefix}{num}"
            credit = rng.choice((2.0, 4.0, 4.0, 5.0, 6.0))
            before = [c for p, c in earlier if p < period]
            requisites = rng.sample(before, min(rng.randint(0, 3), len(before)))
            syllabus = _fit(rng.choice(SYLLABI).format(topic), 80)
            disciplines.append(
                (
                    dcode,
                    code,
                    topic,
                    syllabus,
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

    # turmas, indexadas por (curso, semestre) -> disciplina -> números das turmas
    sections = []
    offered = defaultdict(lambda: defaultdict(list))
    n_sections = round(SECTIONS * scale)
    course_of = {d[0]: d[1] for d in disciplines}
    all_disciplines = [d[0] for d in disciplines]
    # cada disciplina tem turmas em cada semestre na proporção dos alunos que já ingressaram
    # nele (1, 2, 3 e 4 quartos), para as turmas terem tamanho parecido
    slots = [(d, s) for d in all_disciplines for s in range(len(SEMESTERS)) for _ in range(s + 1)]
    rng.shuffle(slots)
    for num in range(1, n_sections + 1):
        dcode, s = slots[num % len(slots)]
        year, term = SEMESTERS[s]
        days = rng.choice(("SEG QUA", "TER QUI", "QUA SEX", "SEG", "SEX"))
        hour = rng.choice((8, 10, 13, 15, 18, 20))
        room = f"{rng.choice('ABCDEFGH')}-{rng.randint(100, 250)}"
        teacher = rng.choice(by_unit[course_unit[course_of[dcode]]])
        sections.append(
            (num, dcode, year, term, f"{days} {hour:02d}-{hour + 2:02d}", room, teacher)
        )
        offered[course_of[dcode], s][dcode].append(num)

    # alunos: o DRE é 1 + ano de ingresso com 2 dígitos + 6 dígitos sem repetição no ano
    n_students = round(STUDENTS * scale)
    entry = [rng.randrange(len(SEMESTERS)) for _ in range(n_students)]
    suffixes = {
        year: iter(rng.sample(range(10**6), sum(SEMESTERS[e][0] == year for e in entry)))
        for year in {y for y, _ in SEMESTERS}
    }
    students, details, enrollments = [], [], []
    course_codes = [c[0] for c in courses]
    for e in entry:
        year = SEMESTERS[e][0]
        dre = int(f"1{year % 100:02d}{next(suffixes[year]):06d}")
        cpf = _digits(fake.unique.cpf())
        sex = rng.choice("FM")
        name = person(sex)
        code = rng.choice(course_codes)
        advisor = rng.choice(by_unit[course_unit[code]]) if rng.random() < ADVISED else None

        # a média de cada disciplina gira em torno da aptidão do aluno, e o CR sai das médias
        aptitude = rng.gauss(5, 1.7)
        weighted = total = 0.0
        taken = set()  # o aluno não repete disciplina
        for s in range(e, len(SEMESTERS)):
            offer = offered[code, s]
            options = sorted(offer.keys() - taken)
            for dcode in rng.sample(options, min(COURSES_PER_SEMESTER, len(options))):
                taken.add(dcode)
                grade = round(min(10.0, max(0.0, aptitude + rng.gauss(0, 1))), 1)
                attendance = round(min(100.0, max(0.0, rng.gauss(85, 10))), 1)
                enrollments.append((dre, rng.choice(offer[dcode]), attendance, grade))
                weighted += grade * credits[dcode]
                total += credits[dcode]
        cr = round(weighted / total, 2) if total else None

        emails = [fake.email() for _ in range(rng.randint(0, 3))]
        # nascidos de 1991 a 2009, de 17 a 35 anos em 2026; não depende da data de hoje
        birth = date(1991, 1, 1) + timedelta(days=rng.randrange(19 * 365))
        students.append((dre, cpf, name, birth, sex, *address(), emails, code, cr, advisor))
        details.append(
            (
                cpf,
                _fit(fake.rg(), 12),
                person("F"),
                person("M") if rng.random() < 0.85 else None,
                person(rng.choice("FM")) if rng.random() < 0.02 else None,
                *rng.choice(CITIES),
                phones(),
                rng.choices(
                    ("SISU", "Transferência", "Reingresso", "Mudança de curso"), (85, 6, 4, 5)
                )[0],
            )
        )

    tables = {
        "professor": professors,
        "curso": courses,
        "disciplina": disciplines,
        "turma": sections,
        "aluno": students,
        "detalhes_do_aluno": details,
        "inscricao": enrollments,
    }
    # ordem embaralhada: o heap não fica ordenado por nenhum campo sem querer
    for rows in tables.values():
        rng.shuffle(rows)
    return tables
