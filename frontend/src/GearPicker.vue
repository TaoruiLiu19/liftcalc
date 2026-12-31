<script setup lang="ts">
import {computed,onMounted,ref} from 'vue'
import type {Gear,GearEntry} from './types'
import {useHost} from './host'
const {api}=useHost()
const selected=defineModel<Record<string,Gear>>({required:true})
const props=defineProps<{groups:{name:string;ids:string[]}[]}>()
const storeKey='liftcalc.gear.v1'
const items=ref<GearEntry[]>([]), busy=ref(true), error=ref(''), notice=ref('')
const empty=()=>({id:'',name:'',mass_kg:'' as number|'',swl_t:'' as number|''})
const row=ref(empty())
const ids=computed(()=>props.groups.flatMap(g=>g.ids))
const count=computed(()=>ids.value.filter(i=>selected.value[i]).length)
const kg=computed(()=>ids.value.reduce((n,i)=>n+(selected.value[i]?.mass_kg??0),0))
const label=(s:Gear)=>s.name+' · '+s.mass_kg+' kg · SWL '+s.swl_t+' t'
const match=(id:string)=>items.value.find(it=>selected.value[id]&&label(it)===label(selected.value[id]))?.id
const menu=ref(false)
async function sync(values?:GearEntry[]){
  busy.value=true;error.value='';notice.value=''
  try{
    if(api.gear_catalogue) items.value=await api.gear_catalogue(values)
    else {
      if(values)localStorage.setItem(storeKey,JSON.stringify(values))
      items.value=JSON.parse(localStorage.getItem(storeKey)||'[]')
    }
    if(values){row.value=empty(); notice.value='索具库已保存。已选参数保留原值，重新选择可更新。'}
  }catch(e){error.value='索具库读写失败，'+String(e)}
  finally{busy.value=false}
}
onMounted(()=>sync())
function save(){
  const {id,mass_kg,swl_t}=row.value, name=row.value.name.trim()
  if(!name||!Number.isFinite(mass_kg)||+mass_kg<0||!Number.isFinite(swl_t)||+swl_t<=0){
    error.value='请输入名称、非负自重和大于零的 SWL。';return
  }
  if(items.value.some(t=>t.name===name&&t.id!==id)){error.value='名称已存在，请选中该项编辑，或用不同规格名称。';return}
  const next={id:id||crypto.randomUUID(),name,mass_kg:+mass_kg,swl_t:+swl_t}
  sync(id?items.value.map(i=>i.id===id?next:i):[...items.value,next])
}
function remove(){
  if(confirm('从索具库删除“'+row.value.name+'”？工程内已选参数将保留。'))sync(items.value.filter(i=>i.id!==row.value.id))
}
function choose(slots:string[],event:Event,all=false){
  const el=event.target as HTMLSelectElement
  if(el.value==='saved')return
  const item=items.value.find(i=>i.id===el.value)
  const copy={...selected.value}
  for(const key of slots){
    if(item)copy[key]={name:item.name,mass_kg:item.mass_kg,swl_t:item.swl_t}
    else delete copy[key]
  }
  selected.value=copy
  if(all)el.value=''
}
</script>
<template>
<fieldset class="gear cg-field">
  <legend>索具选配</legend>
  <div class="bar"><strong>已选 {{count}} / {{ids.length}} 件 · {{+kg.toFixed(4)}} kg</strong>
    <button type="button" @click="menu=!menu">{{menu?'收起索具库':'管理索具库'}}</button></div>
  <div v-if="menu" class="edit">
    <label>索具库 · {{items.length}} 条记录
      <select :value="row.id" @change="row={...(items.find(v=>v.id===($event.target as HTMLSelectElement).value)??empty())};error='';notice=''">
        <option value="">＋ 新增索具</option><option v-for="v in items" :key="v.id" :value="v.id">{{label(v)}}</option>
      </select>
    </label>
    <label>名称及规格<input v-model="row.name" maxlength="64" placeholder="如 钢丝绳 φ32 × 6 m" @keydown.enter.prevent="save"/></label>
    <div class="pair"><label>单件自重 / kg<input type="number" step="any" v-model.number="row.mass_kg" @keydown.enter.prevent="save"/></label>
    <label>单件 SWL / t<input type="number" step="any" v-model.number="row.swl_t" @keydown.enter.prevent="save"/></label></div>
    <p class="muted">按证书填写当前挂法的安全工作载荷。自重按单件填写。</p>
    <div class="bar"><button type="button" :disabled="busy" @click="save">{{row.id?'保存修改':'加入索具库'}}</button>
      <button type="button" v-if="row.id" @click="row=empty()">新增</button>
      <button type="button" v-if="row.id" :disabled="busy" @click="remove">删除</button></div>
    <p v-if="notice" role="status">{{notice}}</p>
  </div>
  <p v-if="error" class="single-error" role="alert">{{error}}</p>
  <p v-if="!items.length&&!count" class="muted">可在索具库新增常用索具，或在下一步手填索具总重。</p>
  <template v-else>
    <div v-for="g in groups" :key="g.ids[0]" class="group">
      <label>{{g.name}} · {{g.ids.length}} 件
        <select :aria-label="g.name+'批量选择'" @change="choose(g.ids,$event,true)">
          <option value="" disabled>整组快速选择</option><option v-for="v in items" :key="v.id" :value="v.id">{{label(v)}}</option>
          <option value="clear">清空本组</option>
        </select>
      </label>
      <p v-if="g.ids.every(i=>selected[i]&&match(i)===match(g.ids[0]))&&match(g.ids[0])" class="muted">{{label(selected[g.ids[0]])}}</p>
      <details><summary>逐件选择 · 已选 {{g.ids.filter(id=>selected[id]).length}} 件</summary>
        <label v-for="i in g.ids" :key="i" class="leg">{{i}}
          <select :aria-label="i+' 索具'" :value="match(i)??(selected[i]?'saved':'')" @change="choose([i],$event)">
            <option value="">未选</option>
            <option v-if="selected[i]&&!match(i)" value="saved">工程值 · {{label(selected[i])}}</option>
            <option v-for="v in items" :key="v.id" :value="v.id">{{label(v)}}</option>
          </select>
        </label>
      </details>
    </div>
    <p class="muted">每个编号计一件，已选质量自动计入。未选件和附件在下一步补填。</p>
  </template>
</fieldset>
</template>
<style scoped>
.gear{min-width:0;margin:14px 0}.edit,.group{border-top:1px solid var(--line,#bbc8cc);margin-top:10px;padding-top:8px}
.bar,.leg{display:flex;align-items:center;justify-content:space-between;gap:8px}
.gear select{min-width:0;max-width:100%;text-overflow:ellipsis}.leg select{flex:1}
.gear button{width:auto;font-size:13px}.gear summary{cursor:pointer;font-size:13px}
</style>
