<script setup lang="ts">
import type {Segment} from './beamSegments'
defineProps<{
  selected:Segment
  stages:{
    key:Segment
    title:string
    height:number
    angle:number|null
    issue:string
    rows:{id:string;length:number;angle:number}[]
  }[]
}>()
defineEmits<{choose:[segment:Segment]}>()
</script>

<template>
  <div class="segment-summary" aria-label="分段几何预检">
    <button type="button" v-for="s in stages" :key="s.key" :class="{active:selected===s.key}"
      :aria-label="'编辑'+s.title" @click="$emit('choose',s.key)">
      <span class="head">
        <b>{{s.title}}</b>
        <span v-if="s.issue" class="single-error">待调整</span>
        <span v-else-if="s.angle!==null" :class="{'single-error':s.angle>60+1e-9}">
          {{s.key==='lower'?'共孔':'钩心'}}夹角 {{s.angle.toFixed(2)}}°{{s.angle>60+1e-9?' · 超过 60°':''}}
        </span>
        <span v-else>独立下索</span>
      </span>
      <span v-if="s.issue" class="single-error">{{s.issue}}</span>
      <template v-else>
        <span>{{s.key==='lower'?'梁底至货物上表面净高':'上吊点至钩心'}} {{s.height.toFixed(3)}} m</span>
        <span class="lengths"><span v-for="r in s.rows" :key="r.id">{{r.id}}　{{r.length.toFixed(3)}} m</span></span>
      </template>
    </button>
  </div>
</template>
<style scoped>
.segment-summary{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:10px;padding:10px 12px}
.segment-summary button{min-width:0;text-align:left;padding:9px 12px;display:flex;flex-direction:column;gap:5px;line-height:1.45;font-variant-numeric:tabular-nums}
.head{display:flex;gap:4px 10px;width:100%;justify-content:space-between;flex-wrap:wrap}
.head b{font-size:14px}
.lengths{display:flex;flex-wrap:wrap;gap:2px 14px}
.lengths span{white-space:nowrap}
</style>
