<script setup lang="ts">
import graficos from '../data/graficos.json'

// cada item liga o valor de antes ao de depois; a inclinação da linha é a mudança
// estreito: para dividir o slide com um texto ao lado
const props = defineProps<{ nome: string; unidade: string; estreito?: boolean }>()
type Item = { label: string; de: number; para: number; nome?: string | null }
const dados = (graficos as Record<string, { de: string; para: string; itens: Item[] }>)[props.nome]

const largura = props.estreito ? 600 : 900
const altura = props.estreito ? 400 : 300
const topo = 50
// com o nome da configuração embaixo do valor, o rótulo da direita ocupa duas linhas e mais largura
const comNome = dados.itens.some((i) => i.nome)
const perto = props.estreito && comNome
const x = perto ? [240, 350] : props.estreito ? [320, 490] : [330, 590]

const maior = Math.max(...dados.itens.flatMap((i) => [i.de, i.para]))
const y = (valor: number) => topo + (altura - topo - 15) * (1 - valor / maior)
const numero = (valor: number) => valor.toLocaleString('pt-BR')
const cores = ['var(--c-blue)', 'var(--c-orange)', 'var(--c-cyan)', 'var(--c-purple)']

// afasta rótulos que cairiam um sobre o outro, mantendo a ordem vertical
function afastar(alturas: number[], folga: number): number[] {
  const ordem = alturas.map((v, i) => [v, i]).sort((a, b) => a[0] - b[0])
  const saida = [...alturas]
  let anterior = -Infinity
  for (const [v, i] of ordem) {
    saida[i] = Math.max(v, anterior + folga)
    anterior = saida[i]
  }
  return saida
}
const rotulosDe = afastar(dados.itens.map((i) => y(i.de)), 30)
const rotulosPara = afastar(dados.itens.map((i) => y(i.para)), comNome ? 56 : 30)
const fundo = Math.max(altura + 10, ...rotulosPara.map((v) => v + (comNome ? 34 : 12)))
</script>

<template>
  <svg :viewBox="`0 0 ${largura} ${fundo}`" class="pares" :class="{ estreito }">
    <!-- com as colunas próximas, os títulos se abrem para fora para não se sobrepor -->
    <text :x="perto ? x[0] + 15 : x[0]" y="22" :text-anchor="perto ? 'end' : 'middle'" class="coluna">{{ dados.de }}</text>
    <text :x="perto ? x[1] - 15 : x[1]" y="22" :text-anchor="perto ? 'start' : 'middle'" class="coluna">{{ dados.para }}</text>
    <line :x1="x[0]" :x2="x[0]" :y1="topo - 10" :y2="altura - 5" class="eixo" />
    <line :x1="x[1]" :x2="x[1]" :y1="topo - 10" :y2="altura - 5" class="eixo" />
    <g v-for="(item, k) in dados.itens" :key="item.label">
      <line :x1="x[0]" :y1="y(item.de)" :x2="x[1]" :y2="y(item.para)" :stroke="cores[k]" stroke-width="4" />
      <circle :cx="x[0]" :cy="y(item.de)" r="7" :fill="cores[k]" />
      <circle :cx="x[1]" :cy="y(item.para)" r="7" :fill="cores[k]" />
      <text :x="x[0] - 18" :y="rotulosDe[k] + 6" text-anchor="end" class="rotulo">
        {{ item.label }} <tspan class="valor">{{ numero(item.de) }}</tspan>
      </text>
      <text :x="x[1] + 18" :y="rotulosPara[k] + 6" class="valor">{{ numero(item.para) }}</text>
      <text v-if="item.nome" :x="x[1] + 18" :y="rotulosPara[k] + 30" class="nome">{{ item.nome }}</text>
    </g>
  </svg>
  <div class="unidade">{{ unidade }}</div>
</template>

<style scoped>
.pares { width: 100%; height: 18rem; }
.pares.estreito { display: block; width: 92%; height: auto; }
.coluna { fill: var(--c-navy); font-size: 20px; font-weight: 700; }
.eixo { stroke: var(--c-line); stroke-width: 2; }
.rotulo { fill: var(--c-navy); font-size: 19px; }
.valor { fill: var(--c-navy); font-size: 19px; font-family: var(--slidev-code-font-family, monospace); }
.nome { fill: #64748b; font-size: 19px; }
.unidade { color: #64748b; font-size: 0.95rem; text-align: center; }
</style>
