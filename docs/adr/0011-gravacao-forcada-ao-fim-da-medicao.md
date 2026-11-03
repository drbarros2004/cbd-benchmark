# Gravação forçada ao fim de cada medição

Ao fim de cada medição, a bancada chama `force_write()`, e o pool grava todas as páginas dirty sem expulsá-las. Essas gravações entram na métrica de gravações forçadas, separada das gravações na expulsão. A gravação forçada existe nos SGBDs para manter o disco consistente junto com o log de transações (Silberschatz, seção 13.5.1.5, p. 607); a bancada não tem transações, e o motivo aqui é fechar a conta de cada medição.

Exemplo: uma inserção de 10 registros altera 2 blocos de um heap, e o pool é grande o bastante para que nada seja expulso. Sem a gravação forçada, a medição registraria 0 gravações, e os 2 blocos seriam gravados quando expulsos durante a medição seguinte, somando-se ao custo de outra operação. Com ela, a inserção registra 2 gravações forçadas e a medição seguinte começa sem páginas dirty.

## Opções consideradas

- **Também gravar na hora cada alteração do catálogo**: imitaria o propósito de consistência do livro, mas o catálogo só muda ao criar tabelas e índices, que a bancada não mede.
- **Sem gravação forçada**: as gravações vazariam de uma medição para a seguinte, e a métrica de gravações forçadas seria sempre zero.
