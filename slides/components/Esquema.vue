<script setup lang="ts">
// tabelas da base com a chave primária; as setas são chaves estrangeiras, em laranja as das junções medidas
const tabelas = [
  { nome: 'Curso', chave: 'cod_curso', x: 10, y: 110 },
  { nome: 'Aluno', chave: 'dre · cpf', x: 240, y: 110 },
  { nome: 'Detalhes_do_Aluno', chave: 'cpf', x: 470, y: 110, apoio: true },
  { nome: 'Disciplina', chave: 'cod_disciplina', x: 10, y: 260 },
  { nome: 'Inscrição', chave: 'dre, num_turma', x: 240, y: 260 },
  { nome: 'Turma', chave: 'num_turma', x: 125, y: 400, apoio: true },
  { nome: 'Professor', chave: 'siape', x: 470, y: 260, apoio: true },
]
const setas = [
  { de: [85, 260], para: [85, 172], rotulo: 'cod_curso', em: [92, 220], medida: true },
  { de: [240, 141], para: [162, 141], rotulo: 'cod_curso', em: [201, 132], medida: true, meio: true },
  { de: [315, 260], para: [315, 172], rotulo: 'dre', em: [322, 220], medida: true },
  { de: [470, 141], para: [392, 141], rotulo: 'cpf', em: [431, 132], meio: true },
  { de: [290, 322], para: [235, 400], rotulo: 'num_turma', em: [272, 372] },
  { de: [160, 400], para: [100, 322], rotulo: 'cod_disciplina', em: [60, 372] },
]
</script>

<template>
  <svg viewBox="0 0 630 470" class="esquema">
    <defs>
      <marker id="ponta" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto">
        <path d="M0,0 L10,5 L0,10 z" fill="context-stroke" />
      </marker>
    </defs>
    <g v-for="s in setas" :key="s.rotulo + s.de">
      <line
        :x1="s.de[0]" :y1="s.de[1]" :x2="s.para[0]" :y2="s.para[1]"
        :class="s.medida ? 'medida' : 'outra'" marker-end="url(#ponta)"
      />
      <text :x="s.em[0]" :y="s.em[1]" :text-anchor="s.meio ? 'middle' : 'start'" class="fk">{{ s.rotulo }}</text>
    </g>
    <g v-for="t in tabelas" :key="t.nome">
      <rect :x="t.x" :y="t.y" width="152" height="62" :class="{ apoio: t.apoio }" />
      <text :x="t.x + 76" :y="t.y + 27" text-anchor="middle" class="nome">{{ t.nome }}</text>
      <text :x="t.x + 76" :y="t.y + 49" text-anchor="middle" class="chave">{{ t.chave }}</text>
    </g>
  </svg>
</template>

<style scoped>
.esquema { width: 100%; height: 22rem; }
rect { fill: var(--c-soft); stroke: var(--c-navy); stroke-width: 1.5; }
rect.apoio { fill: white; stroke: var(--c-line); }
.nome { fill: var(--c-navy); font-size: 17px; font-weight: 700; }
.chave { fill: #475569; font-size: 14px; font-family: var(--slidev-code-font-family, monospace); }
.medida { stroke: var(--c-orange); stroke-width: 3.5; }
.outra { stroke: #94a3b8; stroke-width: 2; }
.fk { fill: #475569; font-size: 13px; font-family: var(--slidev-code-font-family, monospace); }
</style>
