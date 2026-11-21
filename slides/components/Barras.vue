<script setup lang="ts">
import { computed } from 'vue'
import graficos from '../data/graficos.json'

// os dados vêm de `uv run --group plots python -m bench.plots`, que recorta os CSVs de results/
// series nomeia as cores das barras, como { a: 'LRU', b: 'MRU' }; sem ela, a barra é o medido
const props = defineProps<{ nome: string; unidade: string; series?: Record<string, string> }>()

type Barra = { label: string; measured: number; estimated: number | null; series: string | null }
const barras = computed(() => (graficos as Record<string, Barra[]>)[props.nome])
const maior = computed(() => Math.max(...barras.value.flatMap((b) => [b.measured, b.estimated ?? 0])))
const temFormula = computed(() => barras.value.some((b) => b.estimated !== null))

const largura = (valor: number) => `${(100 * valor) / maior.value}%`
const numero = (valor: number) => valor.toLocaleString('pt-BR', { maximumFractionDigits: 1 })
</script>

<template>
  <div class="barras">
    <div v-for="b in barras" :key="b.label" class="linha">
      <span class="rotulo">{{ b.label }}</span>
      <div class="trilho">
        <div class="barra" :class="b.series ?? 'a'" :style="{ width: largura(b.measured) }" />
        <div v-if="b.estimated !== null" class="formula" :style="{ left: largura(b.estimated) }" />
      </div>
      <span class="valor">{{ numero(b.measured) }}</span>
    </div>
    <div class="legenda">
      <span>{{ unidade }}</span>
      <template v-if="series">
        <span v-for="(nome, cor) in series" :key="cor"><i class="amostra" :class="cor" />{{ nome }}</span>
      </template>
      <span v-else-if="temFormula"><i class="amostra a" />medido</span>
      <span v-if="temFormula"><i class="marca" />fórmula</span>
    </div>
  </div>
</template>

<style scoped>
.barras { margin-top: 0.6rem; }
.linha {
  display: grid;
  grid-template-columns: 18rem 1fr 7rem;
  align-items: center;
  column-gap: 0.8rem;
  margin: 0.75rem 0;
}
.rotulo { font-size: 1.15rem; color: var(--c-navy); text-align: right; }
.trilho { position: relative; height: 2.3rem; background: var(--c-soft); }
.barra { height: 100%; }
.barra.a { background: var(--c-blue); }
.barra.b { background: var(--c-cyan); }
.formula {
  position: absolute;
  top: -0.25rem;
  bottom: -0.25rem;
  width: 3px;
  margin-left: -1.5px;
  background: var(--c-orange);
}
.valor { font-family: var(--slidev-code-font-family, monospace); font-size: 1.15rem; color: var(--c-navy); }
.legenda {
  display: flex;
  gap: 1.4rem;
  align-items: center;
  margin-top: 0.5rem;
  margin-left: 18.8rem;
  font-size: 0.95rem;
  color: #64748b;
}
.legenda span { display: inline-flex; align-items: center; gap: 0.4rem; }
.amostra { display: inline-block; width: 1rem; height: 1rem; }
.amostra.a { background: var(--c-blue); }
.amostra.b { background: var(--c-cyan); }
.marca { display: inline-block; width: 3px; height: 1.2rem; background: var(--c-orange); }
</style>
