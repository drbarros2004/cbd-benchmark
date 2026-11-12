# Hash externo estático

O arquivo hash tem um número fixo e configurável de buckets-base, um por bloco, seguido pelos blocos de overflow que forem necessários. Cada bucket é uma slotted page. O slot 0 guarda o número do próximo bloco da cadeia, e os demais slots guardam registros completos. A organização primária usa `Area.DATA` e todo acesso ao diretório e ao overflow passa pelo `BufferPool`.

A função de hash usa BLAKE2b de 64 bits sobre a codificação binária da chave e reduz o valor módulo o número de buckets. O hash da linguagem Python não é usado porque muda entre processos. O número de buckets fica na configuração da bancada, permitindo ajustá-lo à carga e medir o fator de carga escolhido.

Campos NOT UNIQUE repetem a chave nos registros do bucket. A busca percorre a cadeia inteira e devolve todas as ocorrências, inclusive depois de blocos de overflow parcialmente vazios. A remoção compacta apenas a slotted page e mantém o bloco de overflow ligado, evitando uma rotina de fusão que não é exigida pelo hash estático.

Como índice secundário UNIQUE de um heap, a mesma estrutura usa `Area.INDEX` e guarda a chave seguida pelo ponteiro de registro `(bloco, slot)`. Busca e remoção percorrem a cadeia de overflow completa. O índice recebe o registro e seu ponteiro durante a carga, de modo que a codificação e a função de hash da chave são as mesmas da organização primária.

## Opções consideradas

- Endereçamento aberto não foi usado porque o enunciado pede hash externo com tratamento de bucket overflow, e a cadeia deixa explícito o custo de colisões em blocos.
- O hash nativo do Python foi descartado porque a randomização por processo faria a mesma base ocupar buckets diferentes entre execuções.
- Liberar um bloco de overflow vazio exigiria localizar o predecessor e atualizar a cadeia em toda remoção. Manter o bloco vazio preserva os ponteiros e deixa a manutenção simples, enquanto a ocupação continua mensurável.
