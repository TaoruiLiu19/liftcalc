<script setup lang="ts">
import { ref, watch } from 'vue'
import type { Snapshot } from './types'
import { useHost } from './host'
const {api}=useHost()
const props=defineProps<{snapshot: Snapshot}>()
const image=ref(''),error=ref(''),zoom=ref(1)
watch(()=>props.snapshot.id,async (id,_,cleanup)=>{
  let active=true
  cleanup(()=>{active=false})
  image.value=error.value=''
  zoom.value=1
  try{
    if(!api.cad) throw Error('本窗口没有提供 CAD 核图服务，可导出 DXF 核图。')
    const data=await api.cad(id)
    if(active) image.value='data:image/png;base64,'+data
  }catch(e){if(active)error.value=String(e)}
},{immediate:true})
</script>
<template>
  <section class="cad-preview">
    <div>本次 DXF 核图 <button @click="zoom=Math.max(.5,zoom-.5)">缩小</button>
      <button @click="zoom=1">全图</button><button @click="zoom=Math.min(6,zoom+.5)">放大</button>
    </div>
    <div class="viewport"><img v-if="image" :src="image" alt="吊装 CAD 核图" :style="{width:zoom*100+'%'}"/>
      <p v-else>{{error||'正在读取 DXF 图纸…'}}</p></div>
  </section>
</template>
<style scoped>
.cad-preview {display:flex;flex:1;min-height:0;flex-direction:column}
.viewport {overflow:auto;text-align:center}
</style>
