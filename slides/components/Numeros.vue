<script setup lang="ts">
import graficos from '../data/graficos.json'

// mesmos recortes das barras, mostrados como números quando um valor esmaga os outros;
// sem medido (null), o número grande é o estimado, marcado como tal
const props = defineProps<{ nome: string; unidade: string }>()
type Barra = { label: string; measured: number | null; estimated: number | null }
const itens = (graficos as Record<string, Barra[]>)[props.nome]
const numero = (valor: number) => valor.toLocaleString('pt-BR', { maximumFractionDigits: 1 })
</script>

<template>
  <div class="numeros" :style="{ gridTemplateColumns: `repeat(${itens.length}, 1fr)` }">
    <div v-for="i in itens" :key="i.label">
      <span class="rotulo">{{ i.label }}</span>
      <template v-if="i.measured !== null">
        <b>{{ numero(i.measured) }}</b>
        <span v-if="i.estimated !== null" class="formula"><i class="marca" />estimado: {{ numero(i.estimated) }}</span>
      </template>
      <template v-else>
        <b class="estimado">{{ numero(i.estimated!) }}</b>
        <span class="formula"><i class="marca" />só estimado, não medido</span>
      </template>
    </div>
  </div>
  <div class="unidade">{{ unidade }}</div>
</template>

<style scoped>
.numeros {
  display: grid;
  border-top: 2px solid var(--c-line);
  border-bottom: 2px solid var(--c-line);
}
.numeros > div { padding: 1.2rem 1.2rem; }
.numeros > div + div { border-left: 1px solid var(--c-line); }
.rotulo { display: block; color: var(--c-navy); font-size: 1.2rem; }
b { display: block; color: var(--c-blue); font-size: 3rem; font-weight: 700; line-height: 1.2; }
.estimado { color: var(--c-orange); }
.formula { display: inline-flex; align-items: center; gap: 0.4rem; color: #64748b; font-size: 1rem; }
.marca { display: inline-block; width: 3px; height: 1.1rem; background: var(--c-orange); }
.unidade { margin-top: 0.4rem; color: #64748b; font-size: 0.95rem; }
</style>
