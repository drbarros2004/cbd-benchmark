<script setup lang="ts">
import graficos from '../data/graficos.json'

// blocos transferidos de cada configuração e algoritmo; a cor segue o logaritmo, de 10 a 220 mil
const props = defineProps<{ nome: string }>()
type Mapa = {
  configuracoes: string[]
  algoritmos: string[]
  tamanhos: { titulo: string; valores: number[][] }[]
}
const mapa = (graficos as Record<string, Mapa>)[props.nome]
const todos = mapa.tamanhos.flatMap((t) => t.valores.flat())
const [menor, maior] = [Math.log(Math.min(...todos)), Math.log(Math.max(...todos))]
const intensidade = (v: number) => (Math.log(v) - menor) / (maior - menor)
const fundo = (v: number) =>
  `color-mix(in srgb, var(--c-navy) ${Math.round(100 * intensidade(v))}%, var(--c-soft))`
const curto = (v: number) =>
  v >= 10000 ? `${Math.round(v / 1000)} mil` : v.toLocaleString('pt-BR')
</script>

<template>
  <div class="mapa">
    <div class="rotulos">
      <span class="vazio" />
      <span class="vazio" />
      <span v-for="c in mapa.configuracoes" :key="c">{{ c }}</span>
    </div>
    <div v-for="t in mapa.tamanhos" :key="t.titulo" class="tamanho">
      <b>{{ t.titulo }}</b>
      <div class="linha cabecalho">
        <span v-for="a in mapa.algoritmos" :key="a">{{ a }}</span>
      </div>
      <div v-for="(linha, i) in t.valores" :key="i" class="linha">
        <span
          v-for="(v, j) in linha"
          :key="j"
          class="celula"
          :class="{ escura: intensidade(v) > 0.55 }"
          :style="{ background: fundo(v) }"
        >{{ curto(v) }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.mapa { display: grid; grid-template-columns: 16rem repeat(3, 1fr); column-gap: 0.8rem; font-size: 0.85rem; }
.rotulos, .tamanho { display: grid; grid-auto-rows: 1.75rem; row-gap: 2px; align-items: center; }
.rotulos span { text-align: right; color: var(--c-navy); white-space: nowrap; }
.tamanho b { color: var(--c-navy); text-align: center; }
.linha { display: grid; grid-template-columns: repeat(3, 1fr); column-gap: 2px; height: 100%; }
.cabecalho span { color: #64748b; text-align: center; font-size: 0.72rem; align-self: end; white-space: nowrap; }
.celula { display: flex; align-items: center; justify-content: center; color: var(--c-navy); }
.celula.escura { color: white; }
</style>
