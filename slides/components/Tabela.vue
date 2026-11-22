<script setup lang="ts">
import tabelas from '../data/tabelas.json'

// gerada por `uv run --group plots python -m bench.plots` a partir dos CSVs de results/
const props = defineProps<{ nome: string; de?: number; ate?: number }>()
const tabela = (tabelas as Record<string, { columns: string[]; rows: string[][] }>)[props.nome]
</script>

<template>
  <table>
    <thead>
      <tr><th v-for="c in tabela.columns" :key="c">{{ c }}</th></tr>
    </thead>
    <tbody>
      <tr v-for="row in tabela.rows.slice(props.de ?? 0, props.ate)" :key="row[0]">
        <td v-for="(cell, i) in row" :key="i">{{ cell }}</td>
      </tr>
    </tbody>
  </table>
</template>
