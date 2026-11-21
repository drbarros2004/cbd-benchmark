# Matriz de experimentos, gráficos e estresse da bancada

- **Ferramenta:** Claude Code (app desktop)
- **Modelo:** Claude Opus 5.5 (`claude-opus-5-5`); revisão da matriz por um subagente Claude Opus 5.5 com esforço alto
- **Data:** 2026-11-20
- **Commits `ai-raw`:** `git log --grep '^Prompt: ia-log/2026-11-20-experimentos.md'`

## Mensagem literal do usuário

> Prazo: o professor adiou a entrega para 29/11/2026. Troque 22/11 por 29/11 em
> toda a documentação (procure com grep "22 de novembro\|22/11").
>
> Tarefa: fechar o código da bancada. As camadas de arquivos, buffer, armazenamento
> e o Mini Monitor estão prontas e testadas. Faltam três partes, todas guiadas
> pela PROPOSTA.md e pelas fórmulas e algoritmos dos livros em livros/
> (Elmasri & Navathe; Silberschatz, Korth & Sudarshan):
>
> 1. Script dos experimentos em bench/, reusando make_base_pool, measure,
>    measure_occupancy, write_results e bench/costs.py. Ele monta as configurações
>    dos cenários a–e da junção e a–c da seleção sobre as cinco organizações
>    primárias, cobre os três tamanhos de junção e as seletividades de 1% e 50%,
>    repete cada medição até a variação ficar abaixo de 5% (mínimo de três vezes),
>    mede a ocupação antes e depois de uma carga de manutenção e grava os CSVs em
>    results/, com o custo estimado ao lado do medido.
> 2. Gráficos de medido × estimado a partir desses CSVs.
> 3. Evidência de estresse de que o código refatorado supera o código bruto da IA
>    (commits "Origem: ai-raw"), como pede o POST_MORTEM.
>
> Antes de codar, leia a proposta e as seções dos livros que vai usar e rode
> /mattpocock-skills:grilling comigo sobre a matriz de experimentos: qual tabela
> fica em cada tamanho, qual estrutura realiza cada cenário, a política de cada
> operação, a carga de manutenção e a comparação de estresse. Apoie cada pergunta
> na proposta ou num livro, com seção e página. Ao fim, escreva o plano aprovado
> em PLANO-EXPERIMENTOS.md na raiz. Esse arquivo é só de trabalho: não o commite.
> Depois implemente seguindo o plano.

## Decisões aprovadas no grilling

As decisões passaram por duas rodadas de perguntas e por uma revisão de um subagente que recebeu só a lista, sem as justificativas. A revisão derrubou duas decisões da IA: a MRU na área de dados em todas as medições (a faixa por índice sobre B+ primária leu 30.029 blocos com MRU contra 12.795 com LRU) e 12 buckets para `cod_curso` (três cursos caíam no mesmo bucket).

1. Junções mestre-detalhe: curso ⋈ disciplina, curso ⋈ aluno, aluno ⋈ inscricao.
2. Configurações a, b-B+, b-hash, c-B+, c-hash, d-B+, d-hash e e, com nested-loop em blocos, sort-merge e partition-hash; externa e construção = a menor pelos blocos reais.
3. Seleções em aluno: igualdade em dre com 10 DREs em posições físicas espaçadas; faixa em cr com 1% e 50% pelos quantis.
4. LRU em todas as áreas e medições; MRU medida à parte no nested-loop grande e na faixa de 50% pelo índice sobre a B+ primária.
5. Uma execução por medição, seed 1.
6. Buckets (n_r / f_r) · 1,2; nos pares de c-hash, o número da mestre nos dois lados; 20 buckets em cod_curso.
7. Manutenção: remover 20% e inserir 20% novos nas estruturas de aluno; ocupação antes e depois, com o overflow dos hashes separado.
8. Custo estimado ao lado do medido, com a fórmula do índice sobre B+ primária; conferência por checksum contra o SQLite.
9. Estresse com o minidb/ de cada commit ai-raw do Monitor, recuperado por git archive.
10. Gráficos em matplotlib no grupo plots.
11. Errata em PROPOSTA_ERRATAS.md; ADR 0007, ADR 0011, ROADMAP e CONTEXT atualizados.
