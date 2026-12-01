<script setup lang="ts">
// uma partição do hash join nas duas versões: antes, o lote vinha de uma lista fora do pool e
// encontrava o último bloco já expulso; depois, o último bloco fica pinado até encher
const bloco = (i: number) => 120 + i * 76
</script>

<template>
  <svg viewBox="0 0 600 350" class="particoes">
    <text x="0" y="20" class="titulo">antes</text>
    <g transform="translate(0 34)">
      <rect x="0" y="6" width="90" height="40" class="lista" />
      <rect x="0" y="6" width="40" height="40" class="ocupado" />
      <text x="45" y="32" text-anchor="middle" class="nota">lista</text>
      <rect v-for="i in 2" :key="i" :x="bloco(i - 1)" y="6" width="70" height="40" class="cheio" />
      <rect :x="bloco(2)" y="6" width="70" height="40" class="expulso" />
      <rect :x="bloco(2)" y="6" width="35" height="40" class="ocupado" />
      <path d="M 70 4 C 120 -30, 260 -30, 300 4" class="seta" marker-end="url(#ponta)" />
      <text :x="bloco(0)" y="72" class="nota">o lote completa um bloco já expulso: relido e regravado</text>
    </g>
    <text x="0" y="150" class="titulo">depois</text>
    <g transform="translate(0 164)">
      <rect v-for="i in 3" :key="i" :x="bloco(i - 1)" y="6" width="70" height="40" class="cheio" />
      <rect :x="bloco(3)" y="6" width="70" height="40" class="fim" />
      <rect :x="bloco(3)" y="6" width="42" height="40" class="ocupado" />
    </g>
    <g transform="translate(0 246)">
      <rect x="0" y="0" width="26" height="26" class="cheio" />
      <text x="36" y="20" class="nota">bloco cheio, gravado no disco</text>
      <rect x="0" y="36" width="26" height="26" class="expulso" />
      <text x="36" y="56" class="nota">último bloco, já expulso pela LRU</text>
      <rect x="0" y="72" width="26" height="26" class="fim" />
      <rect x="0" y="72" width="14" height="26" class="ocupado" />
      <text x="36" y="92" class="nota">último bloco, pinado na área de trabalho até encher</text>
    </g>
    <defs>
      <marker id="ponta" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="7" markerHeight="7" orient="auto">
        <path d="M 0 0 L 10 5 L 0 10 z" fill="#475569" />
      </marker>
    </defs>
  </svg>
</template>

<style scoped>
.particoes { display: block; width: 92%; height: auto; }
.titulo { fill: var(--c-navy); font-size: 19px; font-weight: 700; }
.nota { fill: #475569; font-size: 18px; }
.cheio { fill: #f1f5f9; stroke: #64748b; stroke-width: 2; }
.lista { fill: white; stroke: #475569; stroke-width: 2; stroke-dasharray: 6 4; }
.expulso { fill: white; stroke: #94a3b8; stroke-width: 2; stroke-dasharray: 6 4; }
.fim { fill: white; stroke: var(--c-orange); stroke-width: 3; }
.ocupado { fill: var(--c-orange); opacity: 0.35; }
.seta { fill: none; stroke: #475569; stroke-width: 2; }
</style>
