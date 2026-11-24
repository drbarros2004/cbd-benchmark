# Post-mortem — Avaliação 2

## 1. Objetivo e escopo

Construir uma bancada de armazenamento e processamento de consultas capaz de comparar organizações físicas, índices, políticas de buffer, seleções e junções por E/S de blocos. O desenvolvimento usou IA de forma assistida e manteve registros em `ia-log/` para permitir revisar o código bruto e justificar as refatorações.

## 2. Linha do tempo do desenvolvimento

### 03–09/11 — Fundação

Foram definidos gerente de arquivos, buffer pool, formato de registros e base universitária. O foco da revisão foi centralizar E/S no pool e criar dados com tamanhos e distribuições úteis para os experimentos.

### 10–16/11 — Organizações, índices e seleção

Foram implementados heap, B+, hash, índices secundários, ordenação externa e seleções. As revisões verificaram invariantes das estruturas, overflow, NULL e limites de memória.

### 17–20/11 — Junções e orquestração

Entraram nested-loop em blocos, sort-merge, partition-hash, fórmulas de custo e a matriz de experimentos. A validação passou a combinar SQLite, contadores físicos e casos de estresse.

### 21–29/11 — Experimentos e entrega

Foram consolidados CSVs, gráficos, ocupação, comparação de políticas e pares antes/depois de estresse. Refatorações da bancada foram comparadas em escala reduzida para confirmar que não alteravam as medições funcionais.

## 3. O que funcionou bem

- Centralizar leituras e gravações no buffer pool tornou os custos comparáveis.
- A referência SQLite detectou divergências lógicas sem depender da implementação da bancada.
- Os logs de IA e commits `ai-raw` preservaram a origem das mudanças.
- Casos de estresse específicos revelaram problemas que a suíte comum não expunha.

## 4. Problemas encontrados

- O nested-loop tratava `NULL = NULL` como verdadeiro em um caso de junção.
- Particionamento e ordenação chegaram a manter dados em estruturas Python além da memória reservada.
- `HeapFile.scan` conservava uma cópia do último bloco depois do fim do cursor, acumulando memória quando muitas runs permaneciam abertas.
- Hash NOT UNIQUE apresentou overflow elevado em chaves de baixa cardinalidade, efeito físico importante para interpretar os resultados.

## 5. Causas e correções

O erro de NULL veio da comparação direta das chaves e foi corrigido excluindo valores nulos do predicado. O excesso de memória veio de materializações e cópias que não apareciam nos contadores do pool. As rotinas foram alteradas para usar arquivos temporários/páginas controladas e liberar o estado do scan ao terminar. As estruturas hash mantiveram o overflow como parte do modelo, e os relatórios passaram a explicá-lo em vez de ocultá-lo.

## 6. Papel da IA e revisão humana

A IA ajudou a produzir versões iniciais, revisar módulos e sugerir simplificações. A aceitação das mudanças dependeu de inspeção do código, comparação com a proposta, testes e medições. Em refatorações sem intenção de alterar comportamento, os CSVs foram comparados antes e depois. Em mudanças algorítmicas, foram exigidos resultado correto, respeito à memória e contadores coerentes.

## 7. Testes que revelaram defeitos

`results/estresse.csv` registra reparticionamento de hash, skew, chaves iguais, ordenação multipassada, sort-merge com M=3, overflow longo, NULL, registros variáveis e estruturas fora do pool. O caso de nested-loop com chave nula caiu de 473.978 linhas incorretas para 634 esperadas. Em `hash-reparticiona`, a versão final reduziu as transferências de 11.396 para 6.770 e a memória retida de 1226 KiB para 712 KiB.

## 8. Decisões que seriam diferentes em uma nova implementação

Os testes de limite de memória e de semântica de NULL entrariam desde o primeiro operador relacional. Também seria útil instrumentar desde cedo a memória mantida pelos iteradores, porque apenas limitar o número de frames não impede estruturas auxiliares da linguagem de crescerem fora do pool.

## 9. Lições aprendidas

Correção do resultado não garante correção da simulação física. Em uma bancada de banco de dados, memória auxiliar, páginas temporárias, overflow e ordem de acesso precisam ser medidos explicitamente. Fórmulas de custo são especialmente úteis como teste de plausibilidade, enquanto uma implementação de referência protege a semântica das consultas.

## 10. Fechamento

- Os PDFs finais foram compilados e revisados quanto à estrutura e à consistência visual com o modelo da Avaliação 1.
- Os logs e commits brutos devem permanecer acessíveis na entrega como evidência do uso de IA.
- Este post-mortem também é mantido na raiz do repositório, conforme exigido pela proposta.

