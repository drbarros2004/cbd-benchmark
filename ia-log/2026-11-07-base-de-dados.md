# Base de dados: esquema, gerador e referência SQLite

- **Ferramenta:** Claude Code (app desktop)
- **Modelo:** Claude Opus 5.5 (`claude-opus-5-5`)
- **Data:** 2026-11-07
- **Issue:** #34
- **Commits `ai-raw`:** ver `git log --grep '^Prompt: ia-log/2026-11-07-base-de-dados.md'`

## Como o prompt foi escrito

As decisões vieram de uma sessão de perguntas e respostas (*grilling*) entre o integrante dono da issue e o Claude Code, e depois foram comparadas com o `PROPOSTA.md` por um sub-agente sem o contexto das justificativas. O prompt abaixo resume as decisões finais. A mesma sessão do Claude Code que conduziu a conversa gerou o código, então ela também tinha a conversa como contexto.

## Prompt literal

> Implemente a base de dados de teste da issue #34: o vocabulário de tipos de campo, o esquema das tabelas, o gerador e a carga no SQLite como implementação de referência. Antes de escrever código, leia `AGENTS.md`, `CONTEXT.md`, `PROPOSTA.md` (seções 3.1, 5 e 6.4) e `docs/adr/0004-slotted-page-para-todos-os-registros.md`.
>
> Arquivos:
>
> - `minidb/storage/schema.py`: o vocabulário que o catálogo guarda. Tipos `INT` (4 bytes), `REAL` (8 bytes, float), `DATE` (4 bytes, dias desde 1970), `CHAR(n)` (n bytes) e `VARCHAR(n)` (até n bytes em UTF-8). Um `Field` tem nome, tipo, tamanho, se aceita nulo e `max_items` (maior que zero quando é multivalorado). Uma lista nunca é nula e pode ser vazia. Um `Schema` tem nome, campos, chave primária, campos UNIQUE e chaves estrangeiras. Uma função confere se uma linha respeita o esquema: tipos, tamanhos, nulos e número de itens.
> - `bench/schema.py`: as sete tabelas.
> - `bench/generate.py`: `generate(seed, scale)` devolve, para cada tabela, uma lista de tuplas na ordem dos campos.
> - `bench/reference.py`: gera o DDL do SQLite a partir do esquema (fonte única), carrega as tabelas com as listas como texto JSON e as datas como texto ISO, e declara chaves primárias, UNIQUE e estrangeiras.
>
> Tabelas e campos. Os nomes de coluna são únicos por conceito, para que um `NATURAL JOIN` no SQLite junte só pela PK e FK: Curso ⋈ Disciplina e Curso ⋈ Aluno por `cod_curso`, Aluno ⋈ Inscrição por `dre`, Aluno ⋈ Detalhes_do_Aluno por `cpf`. Campos estruturados são achatados em componentes. A CH total da disciplina é derivada e não é armazenada. O CR é derivado, mas armazenado.
>
> - **Curso** (10, fixo): código `CHAR(10)` numérico, nome, unidade, duração recomendada em períodos, CH mínima, coordenador (FK Professor), e-mail e endereço da secretaria, telefones da secretaria (lista).
> - **Professor** (500, fixo): SIAPE `INT` com 7 dígitos, nome, unidade, titulação, e-mails (lista).
> - **Disciplina** (25 por curso, 250, fixo): código `CHAR(6)` no formato `COS480` (prefixo de 3 letras do curso + 3 dígitos), curso, nome, ementa de até 80 caracteres, créditos `REAL`, CH teórica, prática e de extensão `INT`, período recomendado, requisitos (lista de até 4 códigos de disciplinas do mesmo curso com período menor).
> - **Turma** (5.000 × scale): número `INT`, disciplina, ano, período, horário como texto (`SEG QUA 08-10`), sala, professor (da unidade do curso da disciplina).
> - **Aluno** (20.000 × scale): DRE `INT` (`1` + ano de ingresso com 2 dígitos + 6 dígitos sorteados sem repetição), CPF `CHAR(11)` sem repetição, nome coerente com o sexo, nascimento, sexo `CHAR(1)`, endereço (logradouro, número, bairro, cidade, UF, CEP), e-mails (lista de até 3), curso, CR `REAL` (nulo só se o aluno não tiver nenhuma nota), orientador opcional (cerca de 30% têm), da unidade do curso.
> - **Detalhes_do_Aluno** (um por aluno): CPF, RG, nome da mãe, nome do pai (opcional), nome social (opcional), naturalidade (cidade e UF), telefones (lista de até 3), forma de ingresso.
> - **Inscrição** (cerca de 200.000 × scale): DRE, turma, frequência e média final (`REAL`); chave primária (DRE, turma).
>
> Geração:
>
> - Faker pt_BR com `seed_instance(seed)` e `random.Random(seed)`: a mesma seed gera os mesmos dados.
> - `scale` multiplica Turma, Aluno, Detalhes_do_Aluno e Inscrição; Curso, Professor e Disciplina são fixos.
> - Ingressos uniformes de 2025.1 a 2026.2, e turmas nesses quatro semestres, todas encerradas (com nota).
> - O aluno só se inscreve em turmas de disciplinas do próprio curso, de semestre igual ou posterior ao ingresso, cerca de 4 disciplinas diferentes por semestre. Não é preciso garantir pré-requisitos cursados, limite de vagas nem ausência de repetição entre semestres.
> - Cada aluno tem uma aptidão ~ Normal(5; 1,7). Cada média final é aptidão + Normal(0; 1), limitada a [0, 10]. O CR é a média das médias ponderada pelos créditos, com duas casas: `CR > 9` deve dar cerca de 1% e `CR < 5` cerca de 50% dos alunos.
> - `DRE < 126000000` (ingresso em 2025) dá cerca de 50%.
> - A ordem das linhas de cada tabela é embaralhada.
>
> Testes em `tests/bench/`, poucos e certeiros:
>
> 1. a mesma seed gera os mesmos dados, e outra seed gera dados diferentes;
> 2. no SQLite, `CR > 9` dá 1% ± 0,3, `CR < 5` dá 50% ± 2 e `DRE < 126000000` dá 50% ± 2;
> 3. a carga no SQLite respeita chaves primárias, UNIQUE e estrangeiras (`PRAGMA foreign_key_check` vazio);
> 4. toda linha gerada respeita o esquema;
> 5. o CR de cada aluno é a média ponderada das suas médias, calculada no SQLite;
> 6. os campos em comum de cada par da matriz de junção são só a PK e FK.
>
> Regras do `AGENTS.md`: código enxuto, biblioteca padrão, docstrings de uma linha, identificadores em inglês, comentários em português, `ruff check` e `ruff format --check` limpos. Se algo ficar em aberto, escolha o mais simples, marque com `# DECISÃO:` e liste no fim da resposta.

## Etapa 2: disciplinas por curso e exportação

Depois da primeira versão, o integrante pediu uma base mais fácil de ler e de inspecionar sem rodar código.

### Prompt literal

> Duas mudanças no gerador da base:
>
> 1. Cada curso tem as suas 25 disciplinas, com nomes reais da área, em ordem de currículo: as engenharias compartilham um ciclo básico de 15 (Cálculo, Física, Álgebra Linear…) e têm 10 específicas; os cursos do Instituto de Matemática, de Computação, de Física, de Química e do Observatório compartilham um básico de exatas de 10 e têm 15 específicas. A ementa é uma frase em português montada a partir do nome da disciplina, com até 80 bytes, no lugar do texto em latim do Faker.
> 2. Um comando `python -m bench.export --seed 1 --scale 1 --out data` grava um CSV por tabela, com cabeçalho e os valores como o SQLite os guarda (listas em JSON, datas em ISO), e o arquivo SQLite da implementação de referência, para o grupo abrir a base numa planilha ou num visualizador de SQLite. Reaproveite `to_sql` e `load` de `bench/reference.py`.
>
> Os testes continuam passando, e `ruff check` e `ruff format --check` limpos.

## Etapa 3: base versionada

O integrante decidiu versionar a base em CSV: se uma decisão do gerador mudar, o histórico do git mostra que a base mudou e que os experimentos precisam ser refeitos.

### Prompt literal

> Versione a base gerada com a seed 1 e `scale` = 1 em CSV, numa pasta `base/` na raiz, e deixe bem documentado como reproduzi-la, num lugar que apareça logo no README. O arquivo SQLite não é versionado: é binário e sai dos CSVs. Os CSVs usam fim de linha `\n`, para o diff ser estável entre Windows e macOS. Separe a gravação dos CSVs numa função que o teste reaproveite, e acrescente um teste que gera a base de novo e confere que ela é igual à versionada: quem mudar o gerador sem exportar de novo vê o teste falhar. Atualize a lista de pastas do `AGENTS.md`.
