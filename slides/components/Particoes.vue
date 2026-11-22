<script setup lang="ts">
// hash join corrigido: cada partição grava blocos cheios, e o último fica pinado até encher
const particoes = [
  { cheios: 3, fim: 0.6 },
  { cheios: 2, fim: 0.3 },
  { cheios: 3, fim: 0.8 },
]
</script>

<template>
  <svg viewBox="0 0 600 310" class="particoes">
    <text x="0" y="20" class="titulo">depois da correção</text>
    <g transform="translate(0 40)">
    <g v-for="(p, k) in particoes" :key="k" :transform="`translate(0 ${k * 62})`">
      <text x="0" y="33" class="titulo">partição {{ k + 1 }}</text>
      <rect v-for="i in p.cheios" :key="i" :x="120 + (i - 1) * 76" y="6" width="70" height="40" class="cheio" />
      <rect :x="120 + p.cheios * 76" y="6" width="70" height="40" class="fim" />
      <rect :x="120 + p.cheios * 76" y="6" :width="70 * p.fim" height="40" class="ocupado" />
    </g>
    <g transform="translate(0 205)">
      <rect x="0" y="0" width="26" height="26" class="cheio" />
      <text x="36" y="20" class="nota">bloco cheio, gravado no disco</text>
      <rect x="0" y="38" width="26" height="26" class="fim" />
      <rect x="0" y="38" width="14" height="26" class="ocupado" />
      <text x="36" y="58" class="nota">último bloco, pinado na área de trabalho até encher</text>
    </g>
    </g>
  </svg>
</template>

<style scoped>
.particoes { display: block; width: 92%; height: auto; }
.titulo { fill: var(--c-navy); font-size: 19px; font-weight: 700; }
.nota { fill: #475569; font-size: 18px; }
.cheio { fill: #f1f5f9; stroke: #64748b; stroke-width: 2; }
.fim { fill: white; stroke: var(--c-orange); stroke-width: 3; }
.ocupado { fill: var(--c-orange); opacity: 0.35; }
</style>
