<script setup lang="ts">
type List = Record<string,any>
const data = defineModel<List>({required:true})
const support = {span_x:'纵向跨距 / m',span_y:'横向跨距 / m',pad_x:'垫板长 / m',pad_y:'垫板宽 / m',area:'单板有效面积 / m²',allowable:'允许压力 / kPa'}
function toggleSupports(){
  if(data.value.supports) delete data.value.supports
  else data.value.supports = {reactions:['','','','']}
}
</script>

<template>
  <details>
    <summary>支腿与地基复核（选填）</summary>
    <p class="muted">请按实际工况输入支腿反力和地基允许压力。</p>
    <button type="button" @click="toggleSupports">{{data.supports?'移除':'添加'}} S-04 支腿与地基</button>
    <fieldset v-if="data.supports" class="cg-field">
      <legend>四支腿矩形布置</legend>
      <div class="review-grid">
        <label v-for="(text,key) in support" :key="key">{{text}}<input v-model.number="data.supports[key]" type="number" step="any" min="0.000001" required /></label>
      </div>
      <p class="muted">车头朝右，从左上顺时针输入各腿反力（kN）。有效面积按地基和垫板实际接触条件确认。</p>
      <div class="review-grid">
        <label v-for="i in 4" :key="i">R{{i}} {{['左上','右上','右下','左下'][i-1]}}<input v-model.number="data.supports.reactions[i-1]" type="number" step="any" min="0" required /></label>
      </div>
    </fieldset>
  </details>
</template>
<style scoped>
button{margin:5px 4px 5px 0}
.review-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
</style>
