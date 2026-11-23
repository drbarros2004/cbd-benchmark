<script setup lang="ts">
import graficos from '../data/graficos.json'

// medido × estimado das junções e das faixas, em escala logarítmica nos dois eixos;
// abaixo da diagonal, o medido ficou menor que o estimado
type Ponto = { medido: number; estimado: number; grupo: string; exemplo: boolean }
const pontos = (graficos as unknown as Record<string, { pontos: Ponto[] }>)['medido-estimado'].pontos

const grupos: Record<string, { nome: string; cor: string; causa?: string[]; texto?: number }> = {
  perto: { nome: 'a até 5% do estimado', cor: '#cbd5e1' },
  indice: { nome: 'sort-merge pelo índice', cor: 'var(--c-orange)', causa: ['leituras seguidas pelo índice', 'caem no mesmo bloco'], texto: 215 },
  arvore: { nome: 'faixa pelo índice, B+ por DRE', cor: 'var(--c-purple)', causa: ['a raiz e os nós internos', 'ficam no pool'], texto: 280 },
  hash: { nome: 'com tabela em hash', cor: 'var(--c-cyan)', causa: ['o estimado conta buckets', 'vazios e a folga'], texto: 345 },
  outras: { nome: 'outras, de 5% a 19%', cor: '#64748b' },
}
const contagem = (g: string) => pontos.filter((p) => p.grupo === g).length

const [esquerda, direita, topo, base] = [90, 880, 15, 390]
const [menor, maior] = [1, 5.5] // expoentes de 10 nos dois eixos
const escala = (v: number) => (Math.log10(v) - menor) / (maior - menor)
const x = (v: number) => esquerda + escala(v) * (direita - esquerda)
const y = (v: number) => base - escala(v) * (base - topo)
const marcas = [10, 100, 1000, 10000, 100000]
const numero = (v: number) => v.toLocaleString('pt-BR')
// os cinzas primeiro, para que os coloridos fiquem por cima
const ordem = [...pontos].sort((a, b) => Number(a.grupo !== 'perto') - Number(b.grupo !== 'perto'))
const exemplos = pontos.filter((p) => p.exemplo)
const inicio = 625 // borda esquerda dos textos das causas, na região vazia abaixo da diagonal
</script>

<template>
  <svg viewBox="0 0 900 440" class="dispersao">
    <g v-for="m in marcas" :key="m">
      <line :x1="x(m)" :x2="x(m)" :y1="topo" :y2="base" class="grade" />
      <line :x1="esquerda" :x2="direita" :y1="y(m)" :y2="y(m)" class="grade" />
      <text :x="x(m)" :y="base + 24" text-anchor="middle" class="eixo">{{ numero(m) }}</text>
      <text :x="esquerda - 10" :y="y(m) + 6" text-anchor="end" class="eixo">{{ numero(m) }}</text>
    </g>
    <text :x="(esquerda + direita) / 2" :y="base + 48" text-anchor="middle" class="titulo">estimado</text>
    <text :x="20" :y="(topo + base) / 2" text-anchor="middle" class="titulo" :transform="`rotate(-90 20 ${(topo + base) / 2})`">medido</text>
    <line :x1="x(10 ** menor)" :y1="y(10 ** menor)" :x2="x(10 ** maior)" :y2="y(10 ** maior)" class="diagonal" />
    <text :x="x(10 ** 2.3)" :y="y(10 ** 2.3) - 14" class="eixo" :transform="`rotate(-25.4 ${x(10 ** 2.3)} ${y(10 ** 2.3) - 14})`">medido = estimado</text>
    <circle v-for="(p, i) in ordem" :key="i" :cx="x(p.estimado)" :cy="y(p.medido)" :r="p.exemplo ? 9 : 7" :fill="grupos[p.grupo].cor" :class="{ exemplo: p.exemplo }" />
    <g v-for="p in exemplos" :key="p.grupo">
      <line :x1="inicio - 22" :y1="grupos[p.grupo].texto! - 6" :x2="x(p.estimado)" :y2="y(p.medido)" :stroke="grupos[p.grupo].cor" class="guia" />
      <text :x="inicio" :y="grupos[p.grupo].texto" class="causa">
        <tspan v-for="(linha, k) in grupos[p.grupo].causa" :key="k" :x="inicio" :dy="k ? 22 : 0">{{ linha }}</tspan>
      </text>
    </g>
  </svg>
  <div class="legenda">
    <span v-for="(g, chave) in grupos" :key="chave"><i :style="{ background: g.cor }" />{{ g.nome }} ({{ contagem(chave) }})</span>
  </div>
</template>

<style scoped>
.dispersao { display: block; width: 88%; height: auto; margin: 0 auto; }
.grade { stroke: #eef2f6; stroke-width: 1.5; }
.eixo { fill: #64748b; font-size: 17px; }
.titulo { fill: var(--c-navy); font-size: 18px; font-weight: 700; }
.diagonal { stroke: #94a3b8; stroke-width: 2; stroke-dasharray: 8 6; }
.exemplo { stroke: var(--c-navy); stroke-width: 2.5; }
.guia { stroke-width: 2; }
.causa { fill: var(--c-navy); font-size: 18px; }
.legenda { display: flex; flex-wrap: wrap; justify-content: center; gap: 0.3rem 1.3rem; font-size: 0.9rem; color: #64748b; }
.legenda span { display: inline-flex; align-items: center; gap: 0.4rem; }
.legenda i { display: inline-block; width: 0.85rem; height: 0.85rem; border-radius: 50%; }
</style>
