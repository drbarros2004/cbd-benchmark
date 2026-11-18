# Guia de estudo da bancada de SGBD

**Construção de Banco de Dados · Avaliação 2 · Indexação e Processamento de Consultas**

## 1. O problema que estamos investigando

Uma consulta tem um resultado lógico e vários modos de obtê-lo. Encontrar um aluno pelo DRE pode exigir a leitura de quase todo um heap, a descida em uma árvore B+ ou a visita a um bucket de hash. As três execuções precisam devolver o mesmo aluno. Para compará-las, a bancada mede **quantos blocos são transferidos entre o disco simulado e o buffer pool**. Tempo de execução, seeks e ocupação em disco ajudam a explicar o resultado.

O produto final é uma recomendação condicionada à carga. Uma configuração pode favorecer buscas pontuais e perder em faixas largas. O objetivo é mostrar onde a diferença aparece, quais parâmetros a explicam e se as medições são coerentes com as estimativas dos livros.

### Roteiro de estudo e de execução

1. Entender registros, blocos, I/O e buffer. Depois, traçar à mão um scan frio e um scan repetido.
2. Estudar heap, B+ e hash. Escolher um predicado e desenhar quais páginas seriam visitadas em cada configuração.
3. Fechar a matriz e as interfaces. Implementar seleções, ordenação e junções em paralelo onde as dependências permitirem.
4. Integrar uma junção e uma seleção completas. Validar resultados com o SQLite, calcular o custo e conferir os contadores antes de rodar a matriz.
5. Explicar diferenças, registrar revisão e estresse, fechar relatórios, slides e entrega.

### Como distinguir as fontes

- **Enunciado:** define escopo, experiências e entregáveis. Comece por §§1–6 e confira os critérios de autoria e entrega em §7.
- **Repositório:** PROPOSTA.md transcreve o enunciado. ROADMAP.md descreve o plano, CONTEXT.md fixa o vocabulário, AGENTS.md registra regras de trabalho e os ADRs documentam as decisões físicas.
- **Livros:** Elmasri & Navathe, *Fundamentals of Database Systems*, e Silberschatz, Korth & Sudarshan, *Database System Concepts*, ambos na 7ª edição. Os recortes em livros/ preservam a numeração original.
- **Issues:** delimitam a tarefa e dizem o que demonstrar. A versão vigente do código, os testes e a issue devem ser conferidos antes de iniciar um PR.

---

## 2. Arquitetura e percurso de uma consulta

**Bancada → Mini Monitor → Armazenamento → Buffer pool → Gerente de arquivos.** A bancada monta a base e a configuração física, seleciona a primitiva e registra métricas. O Mini Monitor executa um algoritmo explícito. O armazenamento resolve o caminho de acesso e interpreta as páginas. O buffer pool entrega a página em memória e o gerente de arquivos realiza o I/O físico.

### O que acontece numa busca de DRE

1. A bancada configura, por exemplo, heap com índice secundário hash e solicita uma igualdade por DRE.
2. O monitor abre o caminho de acesso escolhido. O armazenamento serializa a chave, calcula o bucket e procura a entrada do índice.
3. Cada página pedida passa pelo pool. Um **acerto** reutiliza a página residente. Uma **falta** pode exigir leitura e expulsão. A entrada do índice fornece o identificador do registro.
4. O armazenamento resolve o identificador e decodifica o registro. O operador emite a resposta e fecha seu cursor. A bancada captura os contadores e compara a resposta com o SQLite.

Os métodos de arquivo e os operadores trabalham com cursores. **open** inicializa recursos, **next** devolve o próximo resultado e **close** libera estado, inclusive quando o consumidor interrompe a leitura. Nas junções, o contrato deve indicar quais cursores e frames ficam retidos entre chamadas. O SQLite recebe os mesmos dados e predicados para conferir a resposta como **multiconjunto**, preservando repetições. Seu I/O fica fora da medição.

### Invariantes que atravessam as camadas

- Todo acesso físico da bancada, inclusive a índices, catálogo e arquivos temporários, é contabilizado pelo pool. A montagem pode usar diretamente a API de armazenamento, fora da janela de medição.
- Cada página em uso fica pinada enquanto for necessária. Toda modificação usa a API de escrita, e uma visão dos bytes do frame deve ser descartada antes do unpin.
- O orçamento de memória dos operadores acompanha o volume de dados efetivamente retido. Copiar uma entrada inteira para uma lista Python contorna esse orçamento.
- Verifique correção da resposta e custo físico separadamente. Um operador pode retornar a resposta certa com contagens erradas.

**Leia:** ADRs 0003 e 0005. Elmasri & Navathe, cap. 18, §18.7. Silberschatz et al., cap. 15, §§15.1 e 15.7. Issues #27, #28 e #30.

---

## 3. Arquivos, registros, heap e catálogo

Um **bloco** é a unidade de alocação e transferência do disco simulado. Uma **página** é a unidade gerenciada no buffer e pode reunir vários blocos. Um **frame** é o espaço em memória que hospeda uma página. Na configuração-base do projeto, um frame contém um bloco de 4 KiB. O cabeçalho do arquivo guarda metadados e a gerência de blocos livres determina o que pode ser reaproveitado.

### Registro e blocagem

O fator de blocagem descreve quantos registros cabem em um bloco. Com registros fixos, uma primeira conta é dividir os bytes úteis pelo custo por registro, incluindo sua entrada no diretório. Com registros variáveis, considere cabeçalho, slots e tamanhos reais. Na blocagem **unspanned**, cada registro cabe inteiro em um bloco. Um **null bitmap** informa quais atributos têm valor nulo. Registros com campos variáveis precisam guardar informação suficiente para localizar e dimensionar cada campo.

Em uma **slotted page**, o diretório associa um número de slot a uma posição e um tamanho. Um identificador físico como (bloco, slot) continua válido após a compactação quando o diretório é atualizado e os slots dos registros vivos são preservados. Compactar reúne espaço livre interno. Liberar um bloco o devolve à gerência de espaço do arquivo. São operações com objetivos diferentes.

### Heap e catálogo

- **Heap:** os registros não seguem uma ordem de busca. Uma consulta sem índice varre os blocos e verifica o predicado. Um mapa de espaço livre orienta inserções. Remoção e compactação devem manter válidos os identificadores dos demais registros.
- **Catálogo:** descreve esquema, organização, índices e estatísticas necessárias à execução. Como está no disco simulado, suas visitas também passam pelo pool e podem ser medidas à parte.
- **Exercício:** um heap tem 12 blocos de dados. Em um scan completo frio, sem leitura antecipada, estime 12 leituras de dados. Anote à parte as leituras de cabeçalho e catálogo. Depois remova registros e verifique se a ocupação física caiu ou se apenas surgiu espaço livre.

**No PR:** verifique limites de offsets, serialização e desserialização de nulos e listas, estabilidade de slots após compactação, mapa de espaço livre e persistência do catálogo.

**Leia:** ADRs 0004, 0006, 0008–0010. Elmasri & Navathe, cap. 16, §§16.2 e 16.4–16.6. Silberschatz et al., cap. 13, §§13.2–13.4. Issues #27, #28 e #34.

---

## 4. Buffer pool e medição de I/O

O pool mantém páginas acessadas recentemente e escolhe vítimas quando uma área está cheia. **Pin** impede expulsão enquanto a página está em uso. Uma página **dirty** tem alterações pendentes. O projeto distingue gravação na expulsão de gravação forçada, pois uma operação pode modificar páginas que permanecem residentes até o encerramento.

### Configuração-base e política

O ADR 0007 descreve 42 frames de um bloco, com 16 para dados, 8 para índice, 2 para catálogo e 16 para trabalho. Assim, **M = 16** na configuração-base. A política da área de dados do block nested-loop é MRU. As demais áreas e primitivas usam LRU como base. O plano inclui a comparação LRU × MRU no block nested-loop para os três pares de tamanho.

LRU expulsa a página usada há mais tempo. MRU expulsa a usada mais recentemente entre as elegíveis. Num scan cíclico, em que a relação interna passa repetidamente na mesma ordem e excede a memória, a página mais antiga pode ser justamente a próxima requisitada. Em travessias repetidas de índice, LRU pode favorecer a raiz e os nós superiores.

### Contadores e fronteira da medição

- **Requisições = acertos + faltas.** Taxa de acerto é acertos divididos pelas requisições. Defina como exibir o caso de zero requisições.
- **Leituras e gravações físicas** contam blocos transferidos. Uma falta numa página de dois blocos já alocados pode gerar duas leituras. Um seek representa a classificação de um acesso físico como não sequencial segundo a regra da bancada.
- **Janela de medição:** carregue dados e índices, prepare o estado declarado do pool, zere ou fotografe contadores, consuma a resposta e feche os recursos. Inclua as gravações forçadas conforme o ADR e faça a validação SQLite fora dos contadores.
- **Exercício:** com 2 frames, simule A, B, C, A, B, C, A, B, C. Sem pins residuais, LRU gera 9 faltas e MRU, 6. Refaça a conta com uma página pinada.

**No PR:** confira exceções e fechamento antecipado, páginas dirty, expulsão por área, cold start de dados/índice/trabalho e a regra de retenção de catálogo. Compare um trace pequeno com uma tabela calculada à mão.

**Leia:** ADR 0007. Elmasri & Navathe, cap. 16, §16.3. Silberschatz et al., cap. 12, §12.6, e cap. 13, §13.5. Issues #27, #31, #44 e #50.

---

## 5. Organização primária e índices secundários

A **organização primária** determina onde o registro vive. Um **índice secundário** acrescenta um caminho que localiza o registro por outro campo. A bancada cobre cinco organizações: heap, B+ por chave UNIQUE, B+ por campo NOT UNIQUE, hash estático por chave UNIQUE e hash estático por campo NOT UNIQUE.

### Árvore B+

Os nós internos guardam separadores e filhos. As folhas ficam encadeadas e em ordem, o que permite descer até o começo de uma faixa e avançar sem voltar à raiz. O fan-out é limitado pela capacidade do bloco. Uma inserção pode dividir uma página e propagar a divisão até a raiz. Na remoção, a estrutura preserva seus limites de ocupação por redistribuição ou fusão, com tratamento próprio para a raiz.

No caso NOT UNIQUE, comece a faixa cedo o suficiente para visitar duplicatas que cruzam folhas. Quando usada como índice secundário NOT UNIQUE, o projeto guarda uma entrada por valor e uma lista encadeada de referências. Se a organização primária move registros quando reequilibra a B+, o ADR 0011 usa referências lógicas para manter a localização correta.

### Hash estático

Uma função determina o bucket inicial a partir da chave. Com número fixo de buckets, colisões e concentração de valores podem exigir blocos de **overflow**. Busca, inserção e remoção devem considerar a cadeia completa. No projeto, o CRC32 sobre a chave codificada e a operação módulo produzem a mesma distribuição entre processos. Faixas exigem um caminho ordenado ou varredura. Uma chave muito frequente continua concentrada em um único bucket mesmo quando o número de buckets aumenta.

### Caminhos e testes da bancada

- **Heap:** varredura, hash secundário em campo UNIQUE e B+ secundária em campo NOT UNIQUE.
- **B+ e hash primários:** acesso pelas próprias estruturas nos predicados aplicáveis e B+ secundária em campo NOT UNIQUE, conforme a interpretação documentada pelo grupo.
- **No PR:** force divisão até a raiz, redistribuição/fusão, duplicatas entre folhas e remoção no fim de uma cadeia de overflow. Confira que índices devolvem todos os registros e continuam apontando para eles após alterações.

**Leia:** ADR 0011. Elmasri & Navathe, cap. 16, §16.8, e cap. 17, §§17.1 e 17.3. Silberschatz et al., cap. 14, §§14.2–14.5. Issue #29.

---

## 6. Base, seletividade e algoritmos de seleção

A base universitária dá pares de tabelas ligados por PK–FK e atributos com diferentes distribuições. Fixe seed e escala para que configurações comparáveis recebam os mesmos registros. Na configuração-base, classifique uma relação como pequena se couber na área de trabalho. O roteiro de junções usa Curso–Disciplina, Curso–Aluno e Aluno–Inscrição para os três pares de tamanho. Confirme o tamanho em blocos após montar a configuração.

**Seletividade** é a fração dos registros que satisfazem o predicado. Se uma faixa devolve 200 de 20.000 alunos, sua seletividade observada é 1%. O enunciado indica 1% e 50%. O roadmap aplica esses alvos às faixas, pois uma igualdade em campo UNIQUE devolve zero ou um registro. Registre essa interpretação e o predicado realmente usado.

### Escolher e validar o caminho de acesso

1. **Varredura:** leia cada bloco da relação e aplique o predicado. Um scan completo frio custa aproximadamente b(R) leituras de dados, excluindo metadados.
2. **Ponto em B+:** desça até a folha. Conte os níveis efetivamente visitados. Some visitas a páginas de dados se a folha guardar ponteiros. Em uma B+ primária cujos registros estão na folha, o último bloco já contém os dados.
3. **Ponto em hash:** visite o bucket e os blocos de overflow necessários. Uma fórmula que pressupõe um único bloco pode subestimar chaves frequentes ou colisões.
4. **Faixa em B+:** localize o limite inferior e percorra folhas na ordem. Num índice secundário, acrescente as visitas às páginas referenciadas. Uma faixa larga pode tocar grande parte do heap e ainda pagar as leituras do índice.

### Experiência para o grupo

Pegue uma faixa de 1% e outra de 50% no SQLite. Compare o mesmo predicado por varredura e por B+ secundária. Conte quantos registros retornaram, quantas páginas distintas de dados foram visitadas e quantos acessos físicos ocorreram. Explique como a distribuição dos ponteiros e a retenção do buffer afetam a diferença.

**No PR:** cubra valores nulos conforme o contrato do esquema, limites inclusivos e exclusivos, resultado vazio, duplicatas em páginas diferentes e comparação de multiconjuntos.

**Leia:** Elmasri & Navathe, cap. 5, §5.2, cap. 18, §18.3, e cap. 19, §§19.3–19.4. Silberschatz et al., cap. 15, §15.3. Issues #34, #42 e #47.

---

## 7. Ordenação externa e junções

A junção obrigatória é mestre–detalhe por **PK–FK**. Compare os três algoritmos nas mesmas entradas e confirme a multiplicidade no SQLite. Use b(R) e b(S) para blocos de cada entrada e M para a memória de trabalho em blocos no modelo de um bloco por frame.

### Block nested-loop · Issue #44

Carregue um lote da relação externa, mantenha-o disponível e percorra a interna. Repita para cada lote. No modelo clássico, com M − 2 blocos por lote e sem reaproveitamento da interna, as leituras são **b(R) + ceil(b(R)/(M − 2)) × b(S)**. Se R tem 40 blocos, S tem 100 e M é 16, a conta dá 340. Trocando as entradas, dá 420. Cache, reservas adicionais e saída podem alterar a medição. Confira qual relação fica externa e o efeito de MRU × LRU na área de dados.

### Ordenação externa e sort-merge · Issues #43 e #46

Gere runs ordenadas que cabem em memória e depois intercale grupos de runs. No modelo de um bloco por frame, reserve um para saída e intercale até M − 1 runs por passada. Com 100 blocos e M = 16, há 7 runs iniciais e uma passada de intercalação. Se cada passada lê e grava todos os blocos, há 400 transferências. Se a última saída é entregue em fluxo, retire sua gravação da estimativa. Registre o custo de materialização conforme a implementação.

O sort-merge percorre duas entradas em ordem. Avança a menor chave e, para grupos iguais de tamanhos m e n, produz m × n pares. Uma B+ primária já ordenada pelo campo da junção pode evitar a ordenação desse lado. Grupos grandes precisam de uma estratégia de revisita ou materialização limitada pelo pool.

### Partition-hash join · Issue #45

Particione os dois lados com a mesma função. Para cada par, construa uma estrutura de busca com o lado que cabe em memória e percorra o outro para procurar correspondências. No caso ideal de duas fases e sem gravar o resultado, o custo é **3 × (b(R) + b(S))**: ler e escrever as partições e depois relê-las. Skew pode exigir nova partição ou um caminho alternativo que assegure progresso. O reaproveitamento de buckets primários depende de compatibilidade de chave, função e número de buckets.

**No PR:** recalcule a conta de frames, teste duplicatas e temporários, valide o fechamento antecipado e confira leituras e gravações por fase.

**Leia:** Elmasri & Navathe, cap. 18, §§18.2 e 18.4, e cap. 19, §19.5. Silberschatz et al., cap. 15, §§15.4–15.5.

---

## 8. Bancada, matriz e análise experimental

A matriz da junção obrigatória combina **3 algoritmos × 5 cenários de acesso × 3 pares de tamanho = 45 células**. Os cenários são ambos sem acesso indexado, um primário e o outro sem acesso indexado, ambos primários, um primário e o outro secundário, e ambos secundários. Os pares são pequena–pequena, pequena–grande e grande–grande. Para seleção, cubra varredura, acesso primário e secundário onde aplicáveis. Registre a varredura efetiva quando um índice disponível não oferece o acesso requerido.

### Protocolo de execução

1. Feche a matriz com um ID para cada célula. Especifique seed, escala, tabela, predicado, algoritmo, organização, índices, tamanho de bloco, M e política de cada área.
2. Monte uma seleção e uma junção completas antes da bateria. Confirme resultados com SQLite, acompanhe a contagem em um exemplo de poucos blocos e valide o CSV.
3. Faça pelo menos três repetições e use o critério de variação abaixo de 5% previsto no roteiro. Declare como a variação é calculada, quais contadores ela cobre e como tratar casos com custo zero ou sem estabilidade. Varie um fator por vez ao redor da configuração-base.
4. Guarde uma linha por medição, com caminho efetivamente usado e contagens por fase. Registre ocupação de dados, índices e overflow antes e depois da carga de manutenção.
5. Calcule o previsto com os parâmetros reais. Anote se a fórmula inclui metadados, seeks, estado do buffer, escrita de temporários e materialização de saída.

### Transformar evidência em recomendação

Compare dentro de grupos equivalentes. Separe, por exemplo, igualdade pontual, faixa larga, junção com ordem aproveitável e junção com forte skew. Apresente estimado e medido com a mesma unidade e explique as discrepâncias. Registre a ocupação adicional do índice ao lado do ganho de leitura. Uma conclusão utilizável tem condição, configuração e evidência, como indicar para qual faixa de seletividade e orçamento um caminho venceu nas medições.

**No PR:** reproduza uma linha do CSV a partir do comando e de um checkout limpo. Confira comparabilidade entre as repetições e ligue cada gráfico aos dados de origem.

**Leia:** Elmasri & Navathe, cap. 17, §17.7, e cap. 19, §§19.3–19.5. Silberschatz et al., cap. 13, §13.5, e cap. 15, §15.2. Issues #31, #42, #48, #50–#52.

---

## 9. Como distribuir o trabalho entre agentes

### Antes de abrir tarefas em paralelo

- **Contratos comuns:** feche na #30 o ciclo dos operadores, o orçamento de frames, a propriedade de cursores/temporários, o significado das fases e o que compõe a saída. Alinhe na #42 a identificação dos casos da matriz.
- **Frentes independentes:** com o contrato fechado, avance com ordenação #43, block nested-loop #44, particionamento básico #45 e seleções #47. A #46 pode validar a intercalação com entradas já ordenadas enquanto a #43 avança. A #29 libera os caminhos por índice e o reaproveitamento de organizações físicas.
- **Integração:** use a #48 para demonstrar uma seleção e uma junção com CSV. Depois rode a matriz na #50. A revisão e o estresse da #49 começam junto com cada implementação. As frentes de relatório podem preparar texto e gráficos preliminares antes dos resultados finais.

### Modelo de instrução para um agente

> Trabalhe na issue #44. Leia o enunciado §5.1, AGENTS.md, o contrato da #30 e Silberschatz §15.5.2. Implemente somente o block nested-loop de acordo com a API corrente. Demonstre duas orientações, duplicatas, lote parcial, fechamento antecipado e igualdade com SQLite como multiconjunto. Mostre uma contagem teórica e o trace medido, com M e política declarados. Indique arquivos alterados, testes executados e decisões que ainda dependem do grupo.

Atribua a cada agente uma issue, um escopo de arquivos e uma saída verificável. Para mudanças concorrentes, use branches ou worktrees distintas. Se duas tarefas alterarem o mesmo contrato, escolha uma frente para publicar o contrato e faça as demais dependerem dela. Verifique os critérios da issue e as leituras antes de delegar.

### Como revisar o PR

1. Reproduza a demonstração e valide a resposta com uma referência independente do código em revisão.
2. Trace um caso pequeno à mão. Em estruturas, confira invariantes e limites. Em operadores, confira frames e duplicatas. Na bancada, confira a janela de medição e as unidades.
3. Exija evidência do caso que realmente exercita o risco. Exemplo: um teste que não produz overflow não confirma a busca no último bloco da cadeia.
4. Registre achado, causa, correção e evidência. As decisões físicas que afetam experimentos devem ficar no ADR correspondente ou no relatório.

**Leia:** AGENTS.md, CONTEXT.md, ADR 0005 e as seções de aceite e revisão humana de cada issue. Issues #29, #30, #42–#50.

---

## 10. Evidências de autoria, relatórios e entrega

### Revisão de IA e estresse

Guarde o prompt literal com ferramenta e modelo em ia-log/. Preserve o código inicialmente devolvido em commit com o trailer **Origem: ai-raw** e o caminho do prompt. Registre cada correção em commit **Origem: review**, com a revisão corrigida no trailer **Corrige**. Relacione o invariante ao defeito observado e o defeito a um teste. O fluxo completo está em AGENTS.md.

Ao comparar versões, use mesma configuração, seed, dados, cenário e critério. Mostre primeiro se as versões produzem resposta correta. Depois compare leituras, gravações, memória ou tempo conforme o defeito. Se o bruto falhar, documente a falha e as condições em que apareceu. Testes de estresse devem atingir as condições de interesse, como partições grandes, chaves muito frequentes, múltiplas passadas, overflow e operações com fechamento antecipado.

### O que cada material precisa provar

- **Repositório e resultados:** código, scripts para gerar a base e executar a bancada, configurações reproduzíveis, resultados versionados e POST_MORTEM.md na raiz.
- **Relatório técnico:** decisões físicas justificadas, descrição da base e dos campos, tabelas e gráficos de medido × estimado, análise de todos os testes e recomendações por carga.
- **Relatório de IA e post-mortem:** prompts, código bruto, revisão crítica, justificativas das refatorações e evidência comparativa de estresse.
- **Slides e apresentação oral:** pergunta, desenho experimental, métrica, resultados, recomendações e um caso de revisão que o grupo saiba explicar.
- **Postagem:** relatórios em PDF com folha de rosto contendo nomes completos e DREs. Um integrante envia os produtos no AVA@UFRJ e os demais enviam a folha de rosto em PDF. O prazo deve ser confirmado no AVA, pois a atividade compartilhada cita 29/11/2026 às 23h59 e o PDF do enunciado cita 22/11/2026.

### Exercício final de revisão

Cada pessoa escolhe uma célula da matriz e explica a consulta, o caminho físico, a conta prevista, os contadores e uma divergência possível. Depois, explica um defeito de código gerado por IA, como foi detectado e o que a correção mudou.

**Leia:** enunciado §§7.1–7.3 e AGENTS.md. Issues #49 e #53–#56. Acompanhe o plano no [GitHub](https://github.com/drbarros2004/cbd-benchmark/issues).
