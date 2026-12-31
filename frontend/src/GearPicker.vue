<script setup lang="ts">
import {computed,ref} from 'vue'
import type {Gear,GearEntry} from './types'
import {useHost} from './host'

type Group={name:string;ids:string[]}
const {api}=useHost()
const selected=defineModel<Record<string,Gear>>({required:true})
const props=defineProps<{segment?:'lower'|'upper';groups:Group[]}>()
const storeKey='liftcalc.gear.v1'
const items=ref<GearEntry[]>([]), busy=ref(false), error=ref(''), notice=ref(''), readable=ref(false)
const empty=()=>({id:'',name:'',mass_kg:'' as number|'',swl_t:'' as number|''})
const row=ref(empty())
const ids=computed(()=>props.groups.flatMap(g=>g.ids))
const count=computed(()=>ids.value.filter(i=>selected.value[i]).length)
const mass=(slots:string[])=>+slots.reduce((n,i)=>n+(selected.value[i]?.mass_kg??0),0).toFixed(4)
const label=(s:Gear)=>s.name+' · '+s.mass_kg+' kg · SWL '+s.swl_t+' t'
function common(slots:string[]){
  const first=selected.value[slots[0]]
  return first&&slots.every(id=>selected.value[id]&&label(selected.value[id])===label(first))?first:null
}
function summary(slots:string[]){
  const same=common(slots)
  if(same)return slots.length===1?label(same):same.name+' · '+same.mass_kg+' kg/件 · SWL '+same.swl_t+' t'
  const used=slots.filter(k=>selected.value[k]).length
  if(!used)return '从库选择或手填'
  return (used===slots.length?'混合规格':'已选 '+used+'/'+slots.length+' 件')+' · '+mass(slots)+' kg'
}

const dialog=ref<HTMLDialogElement>()
const current=ref<Group>(), target=ref(''), mode=ref<'library'|'manual'|'manage'>('library')
const slots=computed(()=>target.value?[target.value]:current.value?.ids??[])
const itemId=ref(''), query=ref(''), storeCopy=ref(false)
const filtered=computed(()=>items.value.filter(g=>label(g).toLowerCase().includes(query.value.trim().toLowerCase())))
async function sync(values?:GearEntry[]){
  busy.value=true;error.value='';notice.value=''
  try{
    if(api.gear_catalogue)items.value=await api.gear_catalogue(values)
    else {
      if(values)localStorage.setItem(storeKey,JSON.stringify(values))
      items.value=JSON.parse(localStorage.getItem(storeKey)||'[]')
    }
    readable.value=true
    if(values){row.value=empty();notice.value='索具库已保存。已选参数保留原值，重新选择可更新。'}
    return true
  }catch(e){error.value='索具库读写失败，'+String(e);return false}
  finally{busy.value=false}
}
function editSlot(key:string){
  target.value=key
  const saved=common(slots.value)
  const match=saved&&items.value.find(g=>label(g)===label(saved))
  row.value=saved?{...saved,id:''}:empty()
  itemId.value=match?.id??''
  query.value=''
  storeCopy.value=false
  mode.value=match||(!saved&&items.value.length)?'library':'manual'
  notice.value=''
  if(readable.value)error.value=''
}
async function open(group?:Group){
  current.value=group
  readable.value=false
  row.value=empty()
  target.value=''
  mode.value=group?'library':'manage'
  items.value=[]
  dialog.value?.showModal()
  await sync()
  if(group)editSlot('')
}
function assign(item?:Gear){
  const copy={...selected.value}
  for(const id of slots.value){
    if(item)copy[id]={name:item.name,mass_kg:item.mass_kg,swl_t:item.swl_t}
    else delete copy[id]
  }
  selected.value=copy
  dialog.value?.close()
}
async function save(){
  if(busy.value)return
  if(mode.value==='library'){
    const item=filtered.value.find(g=>g.id===itemId.value)
    if(!item){error.value='请先选择一条规格。';return}
    assign(item);return
  }
  const {mass_kg,swl_t}=row.value
  const name=row.value.name.trim()
  const toStore=mode.value==='manage'||storeCopy.value
  if(!Number.isFinite(mass_kg)||+mass_kg<0||!Number.isFinite(swl_t)||+swl_t<=0){
    error.value='请填写单件自重（不小于 0）和 SWL（大于 0）。';return
  }
  const item={name:name||'手填索具',mass_kg:+mass_kg,swl_t:+swl_t}
  if(toStore){
    if(!name){error.value='保存到索具库时请填写名称及规格。';return}
    if(!readable.value)return
    const id=row.value.id
    if(items.value.some(g=>g.name===name&&g.id!==id)){error.value='名称已存在，请换个名称或从管理索具库中修改。';return}
    const next={...item,id:id||(crypto.randomUUID?.()??Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-'))}
    if(!await sync(id?items.value.map(g=>g.id===id?next:g):[...items.value,next]))return
  }
  if(mode.value==='manual')assign(item)
}
function enter(e:KeyboardEvent){
  if(e.target instanceof HTMLInputElement && e.target.type!=='checkbox'){
    e.preventDefault()
    if(e.target.type!=='search')void save()
  }
}
function remove(){
  if(confirm('删除“'+row.value.name+'”？已选参数会保留。'))sync(items.value.filter(i=>i.id!==row.value.id))
}
</script>
<template>
<fieldset class="gear cg-field">
  <legend>{{segment==='lower'?'下段索具选配':segment==='upper'?'上段索具选配':'索具选配'}}</legend>
  <div class="bar"><strong>已选 {{count}} / {{ids.length}} 件 · {{mass(ids)}} kg</strong>
    <button type="button" @click="open()">管理索具库</button>
  </div>
  <div class="groups">
    <button v-for="g in groups" :key="g.ids.join()" type="button" class="group" :aria-label="'选配'+g.name" @click="open(g)">
      <span class="bar"><b>{{g.name}} · {{g.ids.length}} 件{{g.ids.length>1&&common(g.ids)?' · '+mass(g.ids)+' kg':''}}</b><span>{{g.ids.some(id=>selected[id])?'修改':'选配'}} ›</span></span>
      <span class="spec">{{summary(g.ids)}}</span>
    </button>
  </div>
  <slot><p class="muted">可整组或逐件填写。已选质量自动计入，未选件和附件在下一步补填。</p></slot>
  <dialog ref="dialog" class="gear-dialog" aria-label="索具参数" @keydown.enter="enter" @cancel="busy&&$event.preventDefault()">
    <div class="bar"><strong>{{current?.name??'管理索具库'}}</strong>
      <button type="button" :disabled="busy" aria-label="关闭索具参数" @click="dialog?.close()">关闭</button>
    </div>
    <fieldset :disabled="busy" class="body">
      <template v-if="current">
        <div v-if="current.ids.length>1" class="scope" role="group" aria-label="应用范围">
          <button type="button" :class="{active:!target}" @click="editSlot('')">整组 {{current.ids.length}} 件</button>
          <button type="button" v-for="id in current.ids" :key="id" :class="{active:target===id,assigned:!!selected[id]}" :title="selected[id]?label(selected[id]):'未选规格'" @click="editSlot(id)">{{id}}</button>
        </div>
        <p class="muted">{{slots.some(id=>selected[id])?'当前 · '+summary(slots):'尚未选择规格'}}</p>
        <div class="tabs pair">
          <button type="button" :class="{active:mode==='library'}" @click="mode='library';error=''">从库选择</button>
          <button type="button" :class="{active:mode==='manual'}" @click="mode='manual';error=''">手动填写</button>
        </div>
      </template>
      <template v-if="mode==='library'">
        <label v-if="items.length>5">筛选<input type="search" placeholder="名称、规格或 SWL" v-model="query"></label>
        <div class="choices">
          <button type="button" v-for="it in filtered" :key="it.id" :aria-pressed="itemId===it.id" :class="{active:itemId===it.id}" @click="itemId=it.id;error=''">
            <b>{{it.name}}</b><span>{{it.mass_kg}} kg · SWL {{it.swl_t}} t</span>
          </button>
          <p class="muted" v-if="!filtered.length&&!busy">{{items.length?'没有匹配的规格。':'索具库为空，可手动填写并勾选存入索具库。'}}</p>
        </div>
      </template>
      <template v-else>
        <label v-if="mode==='manage'">索具库 · {{items.length}} 条记录
          <select :value="row.id" @change="row={...(items.find(v=>v.id===($event.target as HTMLSelectElement).value)??empty())};error='';notice=''">
            <option value="">＋ 新增索具</option><option v-for="v in items" :key="v.id" :value="v.id">{{label(v)}}</option>
          </select>
        </label>
        <label>名称及规格{{mode==='manual'&&!storeCopy?'（选填）':''}}<input v-model="row.name" maxlength="64" placeholder="如 钢丝绳 φ32 × 6 m"/></label>
        <div class="pair"><label>单件自重 / kg<input type="number" step="any" v-model.number="row.mass_kg"/></label>
          <label>单件 SWL / t<input type="number" step="any" v-model.number="row.swl_t"/></label></div>
        <label v-if="mode==='manual'"><input type="checkbox" v-model="storeCopy" :disabled="!readable"> 同时存入索具库</label>
        <p class="muted">按证书填写当前挂法的单件安全工作载荷。</p>
      </template>
      <p v-if="error" role="alert" class="single-error">{{error}}</p>
      <p v-if="notice" role="status" class="muted">{{notice}}</p>
      <div class="bar bottom">
        <button v-if="current&&slots.some(id=>selected[id])" type="button" @click="assign()">清除{{slots.length>1?'整组':'本件'}}</button>
        <button v-if="!current&&row.id" type="button" @click="remove">删除</button>
        <button type="button" class="primary" :disabled="mode==='manage'&&!readable" @click="save">
          {{current?(slots.length>1?'应用到整组 '+slots.length+' 件':'应用到 '+slots[0]):row.id?'保存修改':'加入索具库'}}
        </button>
      </div>
    </fieldset>
  </dialog>
</fieldset>
</template>
<style scoped>
.gear{min-width:0;margin:12px 0;padding:10px 12px;container-type:inline-size}
.bar,.scope,.choices button{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap}
.bar strong{font-size:13px}.groups,.choices{display:grid;gap:8px;margin-top:10px}
@container(min-width:560px){.groups{grid-template-columns:repeat(2,minmax(0,1fr))}}
.group{display:grid;gap:5px;width:100%;text-align:left;min-width:0;padding:10px}
.spec,.choices b{overflow-wrap:anywhere;white-space:normal}
.gear-dialog{width:min(440px,94vw);max-height:88vh;padding:18px;border:1px solid #8fa5ac;border-radius:14px;background:var(--tile,#24262f);color:inherit}
.gear-dialog::backdrop{background:#10283680}
.gear-dialog strong{font-size:17px}
.body{border:0;margin:0;min-width:0;padding:10px 0 0}.body label{margin:12px 0}
.body .pair{grid-template-columns:repeat(2,minmax(0,1fr))}
.scope{justify-content:flex-start;margin-top:6px}
.scope .assigned::before{content:'';display:inline-block;width:6px;height:6px;border-radius:50%;background:#249783;margin:0 5px 2px 0}
.tabs{margin:14px 0}
.tabs button,.choices button{padding:10px}
.choices{max-height:32vh;overflow:auto}
.choices button{text-align:left}.choices span{white-space:nowrap}
.bottom{margin-top:14px;gap:4px}.bottom .primary{width:auto;margin:0 0 0 auto;padding:9px 16px}
.gear p{margin:8px 0 0}
:root[data-theme="light"] .gear-dialog{background:white;color:#193544}
</style>
