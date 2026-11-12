# Matriz de seleções da bancada

A bancada executa cinco predicados sobre `Aluno` em cada um dos cenários a, b e c, totalizando 15 células. A igualdade UNIQUE usa um DRE existente da base gerada. As faixas NOT UNIQUE usam `CR > 9` e `CR < 5`, que representam aproximadamente 1% e 50%. A faixa UNIQUE opcional usa `DRE < 125020000` e `DRE < 126000000`, com as mesmas seletividades aproximadas.

O cenário a usa heap sem índice. O cenário b usa B+ primária no campo do predicado. No cenário c, DRE usa índice hash secundário UNIQUE e CR usa B+ secundária NOT UNIQUE. A faixa em DRE mantém o hash secundário configurado e cai para scan, porque hash não oferece ordenação de faixa. Cada configuração física é criada e carregada antes do início da medição.

A base e o SQLite de referência são criados uma vez por execução da matriz. Cada célula compara sua cardinalidade com `COUNT(*)` da consulta correspondente no SQLite. O operador MiniDB continua sendo consumido por `open/next/close`, e somente a contagem das linhas é mantida durante a medição.

O CSV registra tamanho de bloco, `M`, ocupação da organização primária e do índice secundário e, quando aplicável, altura e folhas da B+ ou tamanho da cadeia do bucket hash. Para a B+ primária, igualdade custa um bloco por nível e a faixa soma as folhas estimadas pela fração de resultados. Para o hash secundário UNIQUE, a estimativa soma a cadeia do bucket e um bloco de dados. Para a B+ secundária, a fórmula do livro usa a descida na árvore mais um acesso ao arquivo de dados por resultado. A implementação também mantém postings em arquivo auxiliar, portanto essas leituras aparecem no medido e ajudam a explicar diferenças entre a fórmula abstrata e a estrutura concreta.
