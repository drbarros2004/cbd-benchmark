<script setup lang="ts">
// tabelas da base com a chave primária; cada linha vai do lado N (pé de galinha) ao lado 1 (traço)
const tabelas = [
  { nome: 'Curso', chave: 'cod_curso', x: 10, y: 110 },
  { nome: 'Aluno', chave: 'dre · cpf', x: 270, y: 110 },
  { nome: 'Detalhes_do_Aluno', chave: 'cpf', x: 530, y: 110, apoio: true },
  { nome: 'Disciplina', chave: 'cod_disciplina', x: 10, y: 270 },
  { nome: 'Inscrição', chave: 'dre, num_turma', x: 270, y: 270 },
  { nome: 'Professor', chave: 'siape', x: 530, y: 270, apoio: true },
  { nome: 'Turma', chave: 'num_turma', x: 140, y: 410, apoio: true },
]
// em: posição do rótulo; ancora: lado do texto em relação a ela; um: relação 1:1
const ligacoes = [
  { de: [86, 270], para: [86, 172], rotulo: 'cod_curso', em: [98, 226], ancora: 'start', medida: true },
  { de: [270, 141], para: [162, 141], rotulo: 'cod_curso', em: [216, 128], ancora: 'middle', medida: true },
  { de: [346, 270], para: [346, 172], rotulo: 'dre', em: [358, 226], ancora: 'start', medida: true },
  { de: [530, 141], para: [422, 141], rotulo: 'cpf', em: [476, 128], ancora: 'middle', um: true },
  { de: [320, 332], para: [252, 410], rotulo: 'num_turma', em: [298, 382], ancora: 'start' },
  { de: [180, 410], para: [112, 332], rotulo: 'cod_disciplina', em: [130, 382], ancora: 'end' },
]
</script>

<template>
  <svg viewBox="0 100 700 380" class="esquema">
    <defs>
      <!-- lado N: três traços que se abrem até a borda da tabela -->
      <marker id="muitos" viewBox="-16 0 18 20" refX="0" refY="10" markerWidth="18" markerHeight="20"
        markerUnits="userSpaceOnUse" orient="auto-start-reverse">
        <path d="M-14,10 L0,1 M-14,10 L0,19 M-14,10 L0,10" stroke="context-stroke" stroke-width="2" fill="none" />
      </marker>
      <!-- lado 1: dois traços, exatamente um -->
      <marker id="um" viewBox="-16 0 18 20" refX="0" refY="10" markerWidth="18" markerHeight="20"
        markerUnits="userSpaceOnUse" orient="auto-start-reverse">
        <path d="M-6,2 L-6,18 M-11,2 L-11,18" stroke="context-stroke" stroke-width="2" fill="none" />
      </marker>
    </defs>
    <g v-for="l in ligacoes" :key="l.rotulo + l.de">
      <line
        :x1="l.de[0]" :y1="l.de[1]" :x2="l.para[0]" :y2="l.para[1]"
        :class="l.medida ? 'medida' : 'outra'"
        :marker-start="l.um ? 'url(#um)' : 'url(#muitos)'" marker-end="url(#um)"
      />
      <text :x="l.em[0]" :y="l.em[1]" :text-anchor="l.ancora" class="fk">{{ l.rotulo }}</text>
    </g>
    <g v-for="t in tabelas" :key="t.nome">
      <rect :x="t.x" :y="t.y" width="152" height="62" :class="{ apoio: t.apoio }" />
      <text :x="t.x + 76" :y="t.y + 27" text-anchor="middle" class="nome">{{ t.nome }}</text>
      <text :x="t.x + 76" :y="t.y + 49" text-anchor="middle" class="chave">{{ t.chave }}</text>
    </g>
  </svg>
</template>

<style scoped>
.esquema { display: block; width: 96%; height: auto; }
rect { fill: var(--c-soft); stroke: var(--c-navy); stroke-width: 1.5; }
rect.apoio { fill: white; stroke: var(--c-line); }
.nome { fill: var(--c-navy); font-size: 17px; font-weight: 700; }
.chave { fill: #475569; font-size: 14px; font-family: var(--slidev-code-font-family, monospace); }
.medida { stroke: var(--c-orange); stroke-width: 3; }
.outra { stroke: #94a3b8; stroke-width: 2; }
.fk { fill: #475569; font-size: 14px; font-family: var(--slidev-code-font-family, monospace); }
</style>
