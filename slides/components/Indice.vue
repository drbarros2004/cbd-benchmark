<script setup lang="ts">
// índice secundário em CR: uma entrada por valor na folha, que aponta para a lista das posições dos alunos
const heap = [40, 250, 460] // blocos espalhados do heap embaralhado
</script>

<template>
  <svg viewBox="0 0 600 300" class="indice">
    <defs>
      <marker id="seta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
        <path d="M0 0 L10 5 L0 10 z" class="ponta" />
      </marker>
    </defs>

    <text x="0" y="22" class="titulo">Folha do índice em CR</text>
    <!-- a célula destacada vem por último, para a borda dela ficar por cima das vizinhas -->
    <g v-for="i in [0, 2, 1]" :key="i">
      <rect :x="i * 90" y="34" width="90" height="44" :class="i === 1 ? 'caixa destaque' : 'caixa'" />
      <text :x="i * 90 + 45" y="63" text-anchor="middle" class="valor">{{ ['9,10', '9,12', '9,15'][i] }}</text>
    </g>

    <text x="330" y="94" class="titulo">Alunos com CR 9,12</text>
    <g v-for="i in 3" :key="i">
      <rect :x="330 + (i - 1) * 77" y="106" width="77" height="44" class="caixa lista" />
      <text :x="368 + (i - 1) * 77" y="135" text-anchor="middle" class="posicao">posição</text>
    </g>
    <path d="M135 80 V128 H326" class="fio" marker-end="url(#seta)" />

    <g v-for="(x, i) in heap" :key="x">
      <rect :x="x" y="206" width="100" height="50" class="caixa bloco" />
      <line :x1="368 + i * 77" y1="152" :x2="x + 50" y2="202" class="fio" marker-end="url(#seta)" />
    </g>
    <text x="0" y="288" class="titulo">Heap de Aluno, em ordem aleatória</text>
  </svg>
</template>

<style scoped>
.indice { display: block; width: 100%; height: auto; }
.titulo { fill: var(--c-navy); font-size: 19px; font-weight: 700; }
.valor { fill: var(--c-navy); font-size: 19px; font-family: var(--slidev-code-font-family, monospace); }
.posicao { fill: var(--c-navy); font-size: 17px; }
.caixa { fill: white; stroke: var(--c-line); stroke-width: 2; }
.destaque { fill: var(--c-soft); stroke: var(--c-blue); }
.lista { fill: var(--c-soft); stroke: var(--c-orange); }
.bloco { fill: #f1f5f9; stroke: #64748b; }
.fio { stroke: var(--c-blue); stroke-width: 2.5; fill: none; }
.ponta { fill: var(--c-blue); }
</style>
