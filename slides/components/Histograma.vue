<script setup lang="ts">
import graficos from '../data/graficos.json'

// distribuição do CR na base, com as faixas das duas seleções destacadas
type Dados = { largura: number; contagens: number[]; abaixo: number; acima: number }
const d = (graficos as Record<string, Dados>).cr
const largura = 560
const altura = 300
const base = 255
const margem = 16 // os rótulos 0 e 10 cabem dentro do desenho
const passo = (largura - 2 * margem) / d.contagens.length
const maior = Math.max(...d.contagens)
const h = (n: number) => (base - 20) * (n / maior)
const inicio = (i: number) => i * d.largura
const cor = (i: number) =>
  inicio(i) + d.largura <= 5 ? 'var(--c-blue)' : inicio(i) >= 9 ? 'var(--c-orange)' : 'var(--c-line)'
const pct = (v: number) => v.toLocaleString('pt-BR', { maximumFractionDigits: 1 }) + '%'
</script>

<template>
  <svg :viewBox="`0 0 ${largura} ${altura}`" class="histograma">
    <rect
      v-for="(n, i) in d.contagens"
      :key="i"
      :x="margem + i * passo + 1"
      :y="base - h(n)"
      :width="passo - 2"
      :height="h(n)"
      :fill="cor(i)"
    />
    <line x1="0" :x2="largura" :y1="base" :y2="base" class="eixo" />
    <text v-for="v in [0, 5, 9, 10]" :key="v" :x="margem + (v / 10) * (largura - 2 * margem)" :y="base + 24" text-anchor="middle" class="tick">{{ v }}</text>
    <text :x="largura / 4" y="40" text-anchor="middle" class="faixa azul">CR &lt; 5: {{ pct(d.abaixo) }}</text>
    <text :x="largura - margem" y="150" text-anchor="end" class="faixa laranja">CR &gt; 9: {{ pct(d.acima) }}</text>
    <text :x="largura / 2" :y="altura - 4" text-anchor="middle" class="tick">CR dos alunos</text>
  </svg>
</template>

<style scoped>
.histograma { display: block; width: 100%; height: auto; }
.eixo { stroke: var(--c-navy); stroke-width: 1.5; }
.tick { fill: #64748b; font-size: 17px; }
.faixa { font-size: 21px; font-weight: 700; }
.azul { fill: var(--c-blue); }
.laranja { fill: var(--c-orange); }
</style>
