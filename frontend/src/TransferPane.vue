<script setup lang="ts">
import { useHost } from "./host"
const hostBridge = useHost()
import { onActivated, onDeactivated, computed, nextTick, reactive, ref, watch } from 'vue'
import { groupCraneModels, rearLabel } from './craneModels'
import type { CaseAttribution, Model, TransferOutcome, TransferScene } from './types'

import TransferPlot from './TransferPlot.vue'
import TransferResults from './TransferResults.vue'
import NumberEntry from './NumberEntry.vue'
import GearPicker from './GearPicker.vue'
import type {Gear} from './types'
import {transferGroups, selectedPieces, groupMass} from './transferGear'

const props = defineProps<{models: Model[]; attribution: CaseAttribution}>()
const form = reactive({
  mode:'independent', pairing:0,
  gear:{} as Record<string,Gear>,
  gearExtra:{lower:[0,0,0,0],upper:[0,0]},
  bars:[0,1].map(()=>({length:3.8,width:.32,mass:null as number|null,rating:null as number|null,upper_offset:0,cg_offset:0,twin:false,upper_span:2.6,included_deg:60})),
  beam:{length:12, width:3.8, mass:null as number|null, center:[0,0], cg:[0,0],
    points:[] as number[][], lower_rigging:[0,0,0,0], rating:null as number|null, rise:1,
    envelope_radius_mm:null as number|null},
  upper:[[-5.5,0],[5.5,0]], alignUpper:true,
  length: 12, width: 3, height: 3, mass: 16, cg: [0,0,0], lugs: [[-5,0],[5,0]],
  start: [-11,0,90], auto_route: true, auto_stations: true, end: [11,0,90], bottom: null as number|null, plan_clearance: 0, factor: 1.1, gauge: 1.435,
  cranes: [-1,1].map(sign => ({modelKey: '', config: '', center: [0,sign*5.5], footprint_length: 10, footprint_width: 5, heading: 0, boom_buffer: 1,
    hook: null as number|null, hook_rating: null as number|null, rigging: 0.3, sling_height: null as number|null,
    radius_limit: null as number|null})),
  obstacles: [] as number[][],
})
const emit=defineEmits(['update'])
const initial=hostBridge.api.initial?.dual
if(hostBridge.api.blank){
  Object.assign(form,{length:null,width:null,height:null,mass:null,cg:[null,null,null],
    lugs:[[null,null],[null,null]],start:[null,null,null],end:[null,null,null],plan_clearance:null,gauge:null,factor:null})
  for(const c of form.cranes)Object.assign(c,{center:[null,null],heading:null,footprint_length:null,
    footprint_width:null,boom_buffer:null,rigging:null})
  Object.assign(form.beam,{points:Array.from({length:4},()=>[null,null,null]),length:null,width:null})
  for(const b of form.bars)Object.assign(b,{length:null,width:null})
}
if(initial){
  if(!initial.mode)form.mode='direct'
  const {beam,...values}=initial
  Object.assign(form,values)
  if(beam) Object.assign(form.beam,beam)
}
defineExpose({data:()=>form,calculate})
onActivated(()=>emit('update'))
onDeactivated(()=>{revision++;result.value=undefined;if(step.value===4)goto(3)})
const pick = ref(0), busy = ref(false), error = ref('')
const result = ref<TransferOutcome>()
const planned = computed(() => result.value?.status === 'planned' ? result.value : undefined)
const useBeam = computed(()=>form.mode!=='direct')
const independent = computed(()=>form.mode==='independent')
import {pairings} from './project'
const bars = computed(()=>form.bars.map((bar,i)=>({
  ...bar,upper_span:bar.twin?bar.upper_span:0, pins:pairings[form.pairing].slice(i*2,i*2+2),rating:bar.rating || null
})))
const gearGroups=computed(()=>transferGroups(form.mode,bars.value))
const pieces=computed(()=>selectedPieces(gearGroups.value,form.gear))
const upperUsed=(i:number)=>gearGroups.value[i].ids.some(id=>!!pieces.value[id])
const lowerUsed=(i:number)=>!!pieces.value['T'+(i+1)]
// A selected piece supersedes the old bulk value. Only separate supplements
// go into the raw mass fields; the engine adds each snapshot once.
const lowerOther=computed(()=>form.beam.lower_rigging.map((value,i)=>lowerUsed(i)?form.gearExtra.lower[i]:value))
const lowerMass=computed(()=>lowerOther.value.map((v,i)=>v==null?v:v+groupMass(['T'+(i+1)],pieces.value)))
const upperOther=(i:number)=>upperUsed(i)?form.gearExtra.upper[i]:form.cranes[i].rigging
const layout = computed(()=>{
  if(!independent.value || form.beam.points.length!==4) return []
  return bars.value.map(bar=>{
    const [[x,y],[u,v]]=bar.pins.map(n=>form.beam.points[n-1])
    const span=Math.hypot(u-x,v-y), c=(u-x)/(span||1), s=(v-y)/(span||1)
    const at=(a:number,b=0)=>[(x+u)/2+c*a-s*b,(y+v)/2+s*a+c*b]
    const corners=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([i,j])=>at(i*bar.length/2,j*bar.width/2))
    return {...bar,span,c,s,corners,mid:at(0),hook:at(bar.upper_offset),cg:at(bar.cg_offset)}
  })
})
const points = computed(() => useBeam.value ? [...form.beam.points,form.cg] : [...form.lugs,form.cg])
const cgIndex = computed(()=>useBeam.value?4:2)
function preset(face:'side'|'end'|'top') {
  const a=form.length/2,b=form.width/2
  const x=face==='end'?a+.15:a*.8,y=face==='side'?b+.15:b*.8
  const pins=face==='end'?[[-x,-y],[x,-y],[-x,y],[x,y]]:[[-x,-y],[-x,y],[x,-y],[x,y]]
  if(independent.value) form.pairing=0
  form.beam.points=pins.map(([u,v])=>[u,v,face==='top'?form.height/2:0])
}
watch(()=>form.mode,()=>{
  pick.value=0
  if(useBeam.value && !form.beam.points.length) preset('side')
},{flush:'sync',immediate:true})
const combined = computed(()=>{
  const b=form.beam
  const bodies=independent.value?layout.value:[b]
  const total=form.mass+bodies.reduce((s,v)=>s+Number(v.mass),0)+lowerMass.value.reduce((a,v)=>a+Number(v),0)
  const g=[0,1].map(j=>(form.mass*form.cg[j]+bodies.reduce((s,v)=>s+Number(v.mass)*v.cg[j],0)+b.points.reduce((s,p,i)=>s+p[j]*lowerMass.value[i],0))/total)
  return {total,g}
})
const upperPoints=computed(()=>independent.value?layout.value.map(bar=>bar.hook):form.upper.map(([x,y])=>[x,form.alignUpper?combined.value.g[1]:y]))
const stages = ['吊物、吊点与重心', 'A 机工况', 'B 机工况', '转运与场地', '图纸与校核']
const step = ref(0), reached = ref(0)
const crane = computed(() => form.cranes[step.value-1])
const modelChoices = computed(() => groupCraneModels(props.models))
const selectedGroup = computed(() => modelChoices.value.find(group => group.key === crane.value?.modelKey))
const maxRating = computed(() => {
  const configs = selectedGroup.value?.configs ?? []
  return Math.max(0, ...configs.filter(({row}) => !crane.value.config || row.config === crane.value.config)
    .flatMap(({row}) => row.boom_ratings.map(rating => rating.max_rated_t)))
})
const editor = ref<HTMLFormElement>(), panel = ref<HTMLElement>()
const attempted = ref(false)
let revision = 0

function goto(target: number) {
  attempted.value = false
  step.value = target
  reached.value = Math.max(reached.value, target)
  error.value = ''
  nextTick(() => {
    panel.value?.scrollTo(0, 0)
    panel.value?.querySelector<HTMLElement>('h2')?.focus()
  })
}
function advance(target = step.value + 1) {
  if (busy.value || target === step.value) return
  if (target < step.value) { goto(target); return }
  attempted.value = true
  if (!editor.value?.checkValidity()) {
    editor.value?.querySelector<HTMLInputElement>('input:invalid')?.focus()
    return
  }
  if (step.value===0 && split.value.error) return
  if (target === 4 && !result.value) { void calculate(); return }
  goto(target)
}
watch(form, () => { revision++; reached.value = Math.min(reached.value, step.value); result.value = undefined; error.value = '';emit('update') }, {flush:'sync'})
watch(() => [props.attribution.project, props.attribution.author], () => {
  revision++
  result.value = undefined
  reached.value = Math.min(reached.value, 3)
  if (step.value === 4) goto(3)
}, {flush:'sync'})
function selectModel(i:number, key:string) {
  const group = modelChoices.value.find(group => group.key === key)
  const c = form.cranes[i]
  if (!group || c.modelKey === key) return
  const model = group.configs[0].row
  const hook = model.main_hooks.find(h=>h.is_default)
  c.modelKey = key
  c.config = ''
  c.hook = hook?.mass_t ?? model.hook_main_t
  c.hook_rating = hook?.rated_t ?? null
}
watch(modelChoices, groups=>{
  const initial = groups.find(m=>m.brand==='徐工' && m.model==='QY70K-1') ?? groups[0]
  if (initial) form.cranes.forEach((c,i) => {
    if (!hostBridge.api.blank && !c.modelKey) selectModel(i,initial.key)
  })
},{immediate:true})
function beamSplit() {
  const b=form.beam, {total,g}=combined.value
  if(independent.value){
    for (const [i,bar] of layout.value.entries()){
      const tag='AB'[i]+' 吊梁'
      if(![bar.length,bar.width,bar.mass].every(v=>Number.isFinite(v)&&Number(v)>0))
        return {error:'请填写'+tag+'的长度、宽度和自重。'}
      if(![bar.upper_offset,bar.cg_offset].every(Number.isFinite))return {error:'请填写'+tag+'的上吊点及重心偏距。'}
      if(bar.span>bar.length+1e-9)return {error:tag+'两下吊点间距 '+bar.span.toFixed(3)+' m 超出梁长。'}
      if(Math.max(Math.abs(bar.upper_offset)+bar.upper_span/2,Math.abs(bar.cg_offset))>bar.length/2)
        return {error:tag+'上吊点或重心超过梁端。'}
    }
    const [a,d]=layout.value
    if(a && d && !layout.value.some(({c,s})=>[[c,s],[-s,c]].some(([u,v])=>{
      const p=a.corners.map(([x,y])=>x*u+y*v),q=d.corners.map(([x,y])=>x*u+y*v)
      return Math.min(...p)>Math.max(...q)+1e-9||Math.min(...q)>Math.max(...p)+1e-9
    })))return {error:'两根独立吊梁接触或相交，请核实吊点配对与梁尺寸。'}
  }else if (!b.mass || ![b.length,b.width,b.mass].every(n=>Number.isFinite(n)&&n>0)) return {error:'请填写平衡梁长度、宽度和自重。'}
  if (!lowerOther.value.every(v=>Number.isFinite(v)&&v>=0))return {error:'请核对下索及附件质量，数值不得为空或小于零。'}
  if (![...(independent.value?[]:[...b.cg,...b.center]),...lowerMass.value,...form.cg,...upperPoints.value.flat(),...b.points.flat()].every(Number.isFinite))
    return {error:'请填写完整的坐标和下索具质量。'}
  if (Math.abs(form.cg[0])>form.length/2 || Math.abs(form.cg[1])>form.width/2 || Math.abs(form.cg[2])>=form.height/2)
    return {error:'请将重心设在吊物内。'}
  for (const [i,[x,y,z]] of b.points.entries()) {
    const dx=Math.abs(x)-form.length/2,dy=Math.abs(y)-form.width/2
    if (Math.abs(z)>form.height/2 || (dx>0 && dy>0)) return {error:'请核对 P'+(i+1)+' 的侧面或顶面位置。'}
    if (z<form.height/2 && Math.max(dx,dy)*1000<=(b.envelope_radius_mm||0)+1e-9)
      return {error:'P'+(i+1)+' 下索穿过或贴靠吊物，请将侧面销孔移至轮廓外并留足净距。'}
    if(b.points.slice(0,i).some(p=>Math.hypot(p[0]-x,p[1]-y)<1e-6)) return {error:'四个吊点的水平投影不能重合。'}
  }
  const angles=b.points.filter(p=>p[0]!==form.cg[0]||p[1]!==form.cg[1])
    .map(p=>Math.atan2(p[1]-form.cg[1],p[0]-form.cg[0])).sort((a,b)=>a-b)
  if(angles.some((a,i)=>(angles[i+1]??angles[0]+2*Math.PI)-a>=Math.PI-1e-10))
    return {error:'重心投影须在四个货物吊点围成的区域内部。'}
  const names=['UA','UB','梁重心','P1','P2','P3','P4']
  if(!independent.value) for (const [i,p] of [...upperPoints.value,b.cg,...b.points].entries()) {
    if(Math.abs(p[0]-b.center[0])>b.length/2+1e-9 || Math.abs(p[1]-b.center[1])>b.width/2+1e-9)
      return {error:names[i]+' 超出平衡梁包络，请核对梁尺寸、中心及吊点坐标。'}
  }
  const [[ax,ay],[bx,by]]=upperPoints.value,dx=bx-ax,dy=by-ay,span=Math.hypot(dx,dy)
  if(span<1e-6) return {error:'两个上吊点不能重合。'}
  if(Math.abs((g[0]-ax)*dy-(g[1]-ay)*dx)/span>1e-8) {
    const bar=layout.value[1]
    const cross=bar && (bar.c*(g[1]-ay)-bar.s*(g[0]-ax))
    if(bar && Math.abs(cross)>1e-9){
      const offset=((g[0]-ax)*(bar.mid[1]-ay)-(g[1]-ay)*(bar.mid[0]-ax))/cross
      if(Math.abs(offset)+bar.upper_span/2<=bar.length/2)
        return {error:'合成重心偏离 UA、UB 连线。保持 A 梁不变，B 梁上部合力线理论偏距为 '+Number(offset.toFixed(10))+' m，请核实实际孔位。'}
    }
    return {error:'合成重心偏离吊钩投影 UA、UB 连线。'}
  }
  const t=((g[0]-ax)*dx+(g[1]-ay)*dy)/span**2
  if(!(t>0&&t<1))return {error:'合成重心须在 UA、UB 之间。'}
  const shares=[1-t,t]
  for(const [i,bar] of layout.value.entries()){
    const support=total*shares[i],mass=Number(bar.mass)
    const right=(support*(bar.span/2+bar.upper_offset)-mass*(bar.span/2+bar.cg_offset))/bar.span
    const loads=[support-mass-right,right]
    for(const [j,n] of bar.pins.entries())if(loads[j]-lowerMass.value[n-1]<=1e-9)
      return {error:'AB'[i]+' 吊梁 P'+n+' 下索无法保持受拉，请核对上吊点、配对及重心。'}
  }
  return {shares,total}
}
const split = computed<{error?:string; shares?:number[]; total?:number}>(() => {
  const [[ax, ay], [bx, by]] = form.lugs
  const [gx, gy, gz] = form.cg
  if (![form.length, form.width, form.height, form.mass].every(v => Number.isFinite(v) && v > 0))
    return {error: '请填写大于零的吊物尺寸和质量。'}
  if(useBeam.value) return beamSplit()
  for (const [i, p] of points.value.entries()) {
    if (p.some(v => !Number.isFinite(v)) || Math.abs(p[0]) > form.length/2 || Math.abs(p[1]) > form.width/2)
      return {error: i === 2 ? '请检查重心 G 的坐标。重心水平投影须在吊物轮廓内。'
        : '请检查吊点 ' + 'AB'[i] + ' 的坐标。吊点须位于吊物顶面。'}
  }
  if (Math.abs(gz) >= form.height/2) return {error: 'G 点 Z 坐标须在吊物上下表面之间。'}
  const dx = bx - ax, dy = by - ay, span = Math.hypot(dx, dy)
  if (span < 1e-6) return {error: 'A、B 吊点重合，请移动一个吊点。'}
  if (Math.abs((gx-ax)*dy - (gy-ay)*dx) / span > 1e-8)
    return {error: '重心水平投影偏离两吊点连线，按两根竖向吊索无法维持所设水平姿态。'}
  const shareB = ((gx-ax)*dx + (gy-ay)*dy) / span**2
  if (shareB <= 0 || shareB >= 1)
    return {error: '重心水平投影须位于 A、B 两吊点之间，两侧吊索均须受拉。'}
  return {shares: [1-shareB, shareB], total:form.mass}
})
const beamPlan = computed(() => {
  if (!useBeam.value) return
  if(independent.value){
    const corners=layout.value.flatMap(v=>v.corners)
    if(layout.value.length!==2 || ![...corners.flat(),...upperPoints.value.flat()].every(Number.isFinite))return
    return {hooks:upperPoints.value,corners}
  }
  const {length,width,center}=form.beam
  if (![length,width,...center,...upperPoints.value.flat()].every(Number.isFinite)) return
  return {hooks:upperPoints.value,corners:[[-1,-1],[1,-1],[1,1],[-1,1]].map(([i,j])=>[center[0]+i*length/2,center[1]+j*width/2])}
})
const snap=ref(true)
function place(x:number,y:number){
  const p=points.value[pick.value]
  if (useBeam.value && pick.value!==4) p[2]=form.height/2
  if(!useBeam.value && pick.value===2 && snap.value){
    const [a,b]=form.lugs,dx=b[0]-a[0],dy=b[1]-a[1],len=dx*dx+dy*dy
    if(len>0){
      const t=Math.max(0, Math.min(1, ((x-a[0])*dx+(y-a[1])*dy)/len))
      x=a[0]+t*dx; y=a[1]+t*dy
    }
  }
  p[0]=x; p[1]=y
}
// Before planning, show the footprint at a provisional corridor station.
const previewStations = computed(() => {
  if (!form.auto_stations) return form.cranes
  const [ax,ay,yaw] = form.start, [bx,by] = form.end
  const heading = Math.atan2(by-ay,bx-ax), nx = -Math.sin(heading), ny = Math.cos(heading)
  const angle = yaw*Math.PI/180-heading
  const [[x1,y1],[x2,y2]] = beamPlan.value?.hooks ?? form.lugs
  const sign = (x2-x1)*Math.sin(angle)+(y2-y1)*Math.cos(angle)>=0 ? 1 : -1
  return form.cranes.map((c,i) => {
    const halfWidth=Math.max(form.width/2,...(beamPlan.value?.corners ?? []).map(p=>Math.abs(p[1])))
    const offset = (halfWidth+c.footprint_width/2+form.plan_clearance+.35)*sign*(i===0?-1:1)
    return {...c,center:[(ax+bx)/2+offset*nx,(ay+by)/2+offset*ny],heading:heading*180/Math.PI}
  })
})
const scene=computed<TransferScene>(() => {
  const plan = planned.value
  const failedSearch = step.value === 4 && result.value?.status === 'unplanned'
  return {
    length:form.length,width:form.width,points:points.value,pick:pick.value,gauge:form.gauge,
    beam:beamPlan.value,
    cranes:plan ? form.cranes.map((c,i)=>({...c,...plan.stations[i]}))
      : failedSearch && form.auto_stations ? [] : previewStations.value,
    provisional:form.auto_stations && !plan && !failedSearch,
    poses:plan?.poses ?? [form.start,form.end],obstacles:form.obstacles,
  }
})
async function calculate() {
  const id=revision
  busy.value=true; error.value=''
  try {
    if(split.value.error)throw Error(split.value.error)
    const cranes=form.cranes.map(({modelKey,config,center,heading,sling_height,...c},i)=>{
      const m=modelChoices.value.find(group => group.key === modelKey)
      if (!m) throw new Error('请选择两台起重机的机型。')
      return {...c,rigging:upperOther(i),...(typeof sling_height==='number'?{sling_height}:{}), ...(form.auto_stations?{}:{center,heading}),
        radius_limit:c.radius_limit || null,model:m.model,brand:m.brand,config:config || null}
    })
    const {bottom,mode,beam,upper,alignUpper,bars:rawBars,pairing,lugs,gear,gearExtra,...inputs}=form
    const {points,rise,envelope_radius_mm}=beam
    const common={points,lower_rigging:lowerOther.value,rise,envelope_radius_mm:envelope_radius_mm || null}
    const rig=independent.value?{beam:{...common,bars:bars.value.map(({twin,included_deg,...b})=>twin?{...b,included_deg}:b)}}:
      useBeam.value?{lugs:upperPoints.value,beam:{...beam,...common,rating:beam.rating || null}}:{lugs}
    const data=await hostBridge.api.calculate({kind:'rail.transfer', meta: {...props.attribution},
      transfer:{...inputs,...rig,...(Object.keys(pieces.value).length?{gear:pieces.value}:{}),
        ...(typeof bottom==='number'?{bottom}:{}),cranes}})
    if(id===revision){result.value=data;goto(4)}
  } catch(e){if(id===revision) error.value=String(e)}
  finally {busy.value=false}
}
const sizeFields = {length:'长 / m', width:'宽 / m', height:'高 / m', mass:'质量 / t'} as const
const craneFields=['boom_buffer','hook','hook_rating'] as const
const craneLabels=['起重臂水平投影包络半宽 / m','主吊钩组质量 / t','主吊钩组额定起重量 / t']
</script>
<template>
<main class="transfer"><div class="workflow">
  <aside class="workflow-nav">
    <h2>双机抬吊上轨</h2>
    <ol class="steps" aria-label="双机吊装步骤">
      <li v-for="(title,i) in stages" :key="title" :class="{active:step===i,done:i<reached}">
        <button type="button" :disabled="busy || i>reached" :aria-current="step===i?'step':undefined" @click="advance(i)"><b>{{i+1}}</b>{{title}}</button>
      </li>
    </ol>
  </aside>
  <section class="workflow-panel" ref="panel">
    <form v-if="step<4" ref="editor" novalidate @submit.prevent="advance()">
      <h2 tabindex="-1">{{stages[step]}}</h2>
      <template v-if="step===0">
        <section class="block">
          <label>吊装方式<select v-model="form.mode">
            <option value="independent">双机独立吊梁</option>
            <option value="direct">双机直接抬吊</option>
            <option value="shared">双机共用平衡梁</option>
          </select></label>
        </section>
        <section class="block"><h3>吊物尺寸与质量</h3>
          <div class="four"><NumberEntry v-for="(label,key) in sizeFields" :key="key" v-model="form[key]" :label="label" :min=".000001" :attempted="attempted"/></div>
        </section>
        <div class="columns">
          <TransferPlot v-bind="scene" @place="place"/>
          <section class="block point-editor" :class="{invalid:split.error}"><h3>选择编辑点</h3>
            <div class="point-tabs"><button v-for="(tag,i) in (useBeam?['P1','P2','P3','P4','重心 G']:['吊点 A','吊点 B','重心 G'])" :key="tag" type="button" :aria-pressed="pick===i" @click="pick=i">{{tag}}</button></div>
            <div class="pair"><NumberEntry v-for="(_,k) in points[pick]" :key="pick+'-'+k" v-model="points[pick][k]" :label="'局部 '+ 'XYZ'[k]+' / m'" :attempted="attempted"/></div>
            <label v-if="!useBeam && pick===cgIndex"><input type="checkbox" v-model="snap"> 点选时吸附至 AB 连线</label>
            <p v-if="useBeam" class="muted">点选图中顶面，或输入任意销孔中心 XYZ。侧吊时销孔需在轮廓外，竖直下索不得穿过或贴靠货物。原点在吊物形心。</p>
            <p v-else class="muted">点击图中顶面定位，或输入坐标微调。Z 从形心向上量取。</p>
            <div v-if="useBeam" class="point-tabs">
              <button v-for="face in (['side','end','top'] as const)" :key="face" type="button" @click="preset(face)">{{({side:'长侧面',end:'端面',top:'顶面'})[face]}}预设</button>
            </div>
            <p v-if="split.error" class="alert" role="alert">{{split.error}}</p>
            <section v-else class="split-preview" aria-live="polite">
              <h3>{{useBeam?'两机静力分载（含梁及下索具）':'吊物静力分配'}}</h3>
              <dl><div v-for="(share,i) in split.shares" :key="i">
                <dt>{{'AB'[i]}} 机</dt>
                <dd>{{(split.total! * share).toFixed(2)}} t · {{(share * 100).toFixed(1)}}%</dd>
              </div></dl>
              <p v-if="independent" class="muted">各梁按上吊点位置分别取矩，校核两根下索的静力分配。</p>
              <p v-else-if="useBeam" class="muted">四根下索按静力可行范围列出，单根实际索力还取决于索长、刚度和调平情况。</p>
            </section>
          </section>
        </div>
        <section v-if="useBeam" class="block">
          <template v-if="independent">
            <h3>两根独立吊梁</h3>
            <label>吊点配对<select v-model="form.pairing">
              <option v-for="([a,b,c,d],i) in pairings" :key="i" :value="i">A 梁 P{{a}}、P{{b}}　 /　B 梁 P{{c}}、P{{d}}</option>
            </select></label>
            <p class="muted">每台吊机各接一根梁。双肢上索等长，对称布置于合力线两侧。每根梁以两个下吊点中点为中心，沿第一个吊点指向第二个吊点为正向。偏距从梁中心量起，居中填 0。请按实梁孔位和指定车辆吊点填写。</p>
            <div v-for="(bar,i) in form.bars" :key="i">
              <h3>{{'AB'[i]}} 吊梁 · P{{bars[i].pins.join(' → P')}}　下吊点间距 {{layout[i]?.span.toFixed(3)}} m</h3>
              <div class="four">
                <NumberEntry v-model="bar.length" label="梁长 / m" :min=".000001" :attempted="attempted"/>
                <NumberEntry v-model="bar.width" label="梁宽 / m" :min=".000001" :attempted="attempted"/>
                <NumberEntry v-model="bar.mass" label="梁自重 / t" :min=".000001" :attempted="attempted"/>
                <NumberEntry v-model="bar.rating" label="本布置额定载荷 / t（选填）" optional :min=".000001" :attempted="attempted"/>
                <label>上部悬挂方式<select v-model="bar.twin"><option :value="false">单吊耳</option><option :value="true">对称双肢上索</option></select></label>
                <NumberEntry v-model="bar.upper_offset" :label="bar.twin?'两耳中点偏距 / m':'上吊点偏距 / m'" :attempted="attempted"/>
                <NumberEntry v-if="bar.twin" v-model="bar.upper_span" label="两上吊耳间距 / m" :min=".000001" :attempted="attempted"/>
                <NumberEntry v-if="bar.twin" v-model="bar.included_deg" label="两上索夹角 / °" :min=".000001" :max="60" :attempted="attempted"/>
                <NumberEntry v-model="bar.cg_offset" label="梁重心偏距 / m" :attempted="attempted"/>
              </div>
            </div>
            <p class="muted">两吊钩投影与合成重心投影应共线。软件按实际输入校核，任何调整均须核对可用孔位和额定载荷。</p>
            <p v-if="split.error" class="alert">{{split.error}}</p>
          </template>
          <template v-else>
          <h3>共用平衡梁 · 两上四下</h3>
          <p class="muted">梁框与吊物长宽方向一致。所有坐标以吊物形心为原点。梁下四处连接点自动对准 P1 至 P4，各下一根垂直吊索。</p>
          <div class="four">
            <NumberEntry v-model="form.beam.length" label="梁框长 / m" :min=".000001" :attempted="attempted"/>
            <NumberEntry v-model="form.beam.width" label="梁框宽 / m" :min=".000001" :attempted="attempted"/>
            <NumberEntry v-model="form.beam.mass" label="梁自重 / t" :min=".000001" :attempted="attempted"/>
            <NumberEntry v-model="form.beam.rating" label="本布置额定载荷 / t（选填）" optional :min=".000001" :attempted="attempted"/>
            <NumberEntry v-for="(_,i) in form.beam.center" :key="'c'+i" v-model="form.beam.center[i]" :label="'梁中心 '+ 'XY'[i]+' / m'" :attempted="attempted"/>
            <NumberEntry v-for="(_,i) in form.beam.cg" :key="'g'+i" v-model="form.beam.cg[i]" :label="'梁重心 '+ 'XY'[i]+' / m'" :attempted="attempted"/>
          </div>
          <h3>梁上吊点 · 各接一台吊机</h3>
          <label><input type="checkbox" v-model="form.alignUpper"> 两上吊点 Y 坐标随合成重心对齐</label>
          <div class="four">
            <template v-for="(p,i) in form.upper" :key="i">
              <NumberEntry v-model="p[0]" :label="'U'+'AB'[i]+' 的 X / m'" :attempted="attempted"/>
              <label v-if="form.alignUpper">U{{'AB'[i]}} 的 Y / m<input readonly :value="combined.g[1].toFixed(4)"/></label>
              <NumberEntry v-else v-model="p[1]" :label="'U'+'AB'[i]+' 的 Y / m'" :attempted="attempted"/>
            </template>
          </div>
          </template>
          <div class="four">
            <NumberEntry v-model="form.beam.envelope_radius_mm" label="下索及附件包络半径 / mm（选填）" optional :min=".000001" :attempted="attempted"/>
          </div>
          <p class="muted">请核对实梁连接孔位和本布置额定载荷。未填额定载荷或侧吊未填附件包络半径时标为待核。梁体强度、吊耳、稳定性和不同步影响另核。</p>
        </section>
        <GearPicker v-model="form.gear" :groups="gearGroups">
          <p class="muted">每件选配值替代该位置原填质量，取消选配后恢复。{{useBeam?'下索 T1～T4 对应 P1～P4，计入两机分载。上索':'直吊索'}}计入各机总起重量，其他质量在各机工况中补填。</p>
          <details v-if="useBeam" :open="attempted&&lowerOther.some(v=>!Number.isFinite(v)||v<0)">
            <summary>下索及附件 · 合计 {{+(lowerMass.reduce((s,v)=>s+Number(v),0)*1000).toFixed(4)}} kg</summary>
            <div class="four">
              <template v-for="(_,i) in form.beam.lower_rigging" :key="i">
                <NumberEntry v-if="lowerUsed(i)" v-model="form.gearExtra.lower[i]"
                  :label="'P'+(i+1)+' 另加附件 / t'" :min="0" :attempted="attempted"/>
                <NumberEntry v-else v-model="form.beam.lower_rigging[i]"
                  :label="'P'+(i+1)+' 下索具质量 / t'" :min="0" :attempted="attempted"/>
              </template>
            </div>
          </details>
        </GearPicker>
      </template>
      <template v-if="step===1 || step===2">
        <section class="block"><h3>机型与工况</h3>
          <div class="crane-picker">
            <label>机型（标称最大起重量）
              <select :value="selectedGroup?.key" :disabled="!modelChoices.length" @change="selectModel(step-1,($event.target as HTMLSelectElement).value)">
                <option v-for="group in modelChoices" :key="group.key" :value="group.key">{{group.tonnage}} t · {{group.brand}} {{group.model}}</option>
              </select>
            </label>
            <label class="config-picker">起重性能表工况
              <select v-model="crane.config" :title="crane.config || '自动选择合适工况'" :disabled="!selectedGroup">
                <option value="">自动选择合适工况</option>
                <option v-for="config in selectedGroup?.configs" :key="config.index" :value="config.row.config">{{config.row.config}}</option>
              </select>
            </label>
          </div>
          <p class="muted rating">起重臂长度由软件按全程工作幅度和负荷率选取，每台起重机全程采用一组工况和臂长。</p>
          <p v-if="!crane.config" class="muted rating">自动工况从所选机型的已收录表档中筛选，采用前须核对配重、支腿状态及允许作业方位。</p>
          <p v-if="maxRating" class="muted rating">当前选表范围内的最大表列额定总起重量 <strong>{{maxRating}} t</strong>。</p>
        </section>
        <div class="columns" :key="step">
          <div class="stack"><TransferPlot v-bind="scene" site :focus="step-1"/>
            <section class="block"><h3>起重机占地包络</h3>
              <div class="pair">
                <NumberEntry v-model="crane.footprint_length" label="包络长度 / m" :min=".000001" :attempted="attempted"/>
                <NumberEntry v-model="crane.footprint_width" label="包络宽度 / m" :min=".000001" :attempted="attempted"/>
              </div>
              <p class="muted">矩形以起重机回转中心为中心，须包络车体及展开后的支腿。长轴方向角从场地 +X 轴逆时针量取。初始尺寸为示例。自动站位须复核场地边界及地基。</p>
              <p class="muted">回转中心至车尾 · {{ rearLabel(selectedGroup?.configs.map(item=>item.row) ?? [], crane.config) }}</p>
              <label><input type="checkbox" v-model="form.auto_stations"> 自动搜索两机站位（全程固定）</label>
              <div v-if="!form.auto_stations" class="three">
                <NumberEntry v-for="(_,k) in crane.center" :key="k" v-model="crane.center[k]" :label="'回转中心 '+'XY'[k]+' / m'" :attempted="attempted"/>
                <NumberEntry v-model="crane.heading" label="占地包络长轴方向角 / °" :attempted="attempted"/>
              </div>
            </section></div>
          <section class="block"><h3>作业范围与吊索具</h3><div class="pair">
            <NumberEntry v-model="crane.radius_limit" label="允许最大工作幅度 / m（选填）" :min=".000001" optional :attempted="attempted"/>
            <NumberEntry v-for="(key,k) in craneFields" :key="key" v-model="crane[key]" :label="craneLabels[k]" :min=".000001" :attempted="attempted"/>
          </div>
          <GearPicker v-model="form.gear" :groups="[gearGroups[step-1]]">
            <NumberEntry v-if="upperUsed(step-1)" v-model="form.gearExtra.upper[step-1]"
              label="本机另加未选件及附件 / t" :min="0" :attempted="attempted"/>
            <NumberEntry v-else v-model="crane.rigging"
              :label="useBeam?'本机梁上索具质量 / t':'本侧吊具及索具质量 / t'" :min="0" :attempted="attempted"/>
            <p class="muted">{{upperUsed(step-1)?'已替代原填质量。':'可直接填总质量，或逐件选配。'}}本机{{useBeam?'梁上':''}}索具合计 {{+((Number(upperOther(step-1))+groupMass(gearGroups[step-1].ids,pieces))*1000).toFixed(4)}} kg</p>
          </GearPicker></section>
        </div>
      </template>
      <template v-if="step===3">
        <div class="columns"><div class="stack">
          <TransferPlot v-bind="scene" site :preview="!!planned"/>
          <p class="muted">根据起吊、落位、占地及障碍搜索中间姿态；规划完成后可慢速预演。</p>
          <section class="block"><h3>场地障碍物（圆形禁入区）</h3>
            <div v-for="(o,i) in form.obstacles" :key="i" class="obstacle"><div class="three"><NumberEntry v-for="(_,k) in o" :key="k" v-model="o[k]" :label="['X / m','Y / m','半径 / m'][k]" :min="k===2?.000001:undefined" :attempted="attempted"/></div><button type="button" @click="form.obstacles.splice(i,1)">移除障碍物 {{i+1}}</button></div>
            <button type="button" @click="form.obstacles.push([0,0,1])">＋ 添加障碍物</button>
          </section></div>
          <div class="stack">
            <section v-for="(p,i) in [form.start,form.end]" :key="i" class="block"><h3>{{i?'轨道落位姿态':'起吊姿态'}}</h3><div class="three">
              <NumberEntry v-for="(_,k) in p" :key="k" v-model="p[k]" :label="['吊物形心 X / m','吊物形心 Y / m','吊物纵轴方向角 / °'][k]" :attempted="attempted"/>
            </div></section>
            <section class="block"><h3>转运条件</h3><div class="pair">
              <NumberEntry v-model="form.factor" label="载荷放大系数" :min="1" :attempted="attempted"/>
              <NumberEntry v-model="form.plan_clearance" label="要求的最小水平净距 / m" :min="0" :attempted="attempted"/>
              <NumberEntry v-model="form.gauge" label="目标轨距 / m" :min=".000001" :attempted="attempted"/>
            </div><p class="muted">吊物纵轴方向角从场地 +X 轴逆时针量取。载荷放大系数用于各机钩下全部载荷。</p></section>
            <details class="block">
              <summary>图纸示意尺寸（选填）</summary>
              <div class="pair">
                <NumberEntry v-model="form.bottom" label="图示吊物底面离地高度 / m" :min="0" optional :attempted="attempted"/>
                <NumberEntry v-if="useBeam" v-model="form.beam.rise" label="图示顶面至梁中心 / m" :min=".000001" :attempted="attempted"/>
                <template v-for="(c,i) in form.cranes" :key="i">
                <NumberEntry v-if="!independent || !form.bars[i].twin" v-model="c.sling_height"
                  :label="'AB'[i]+' 机图示'+(useBeam?'梁中心':'顶面')+'至吊钩中心距离 / m'" :min=".000001" optional :attempted="attempted"/>
                </template>
              </div>
              <p class="muted">{{independent?'双肢上索按耳距与夹角绘制。':''}}图示尺寸留空时，吊物底面离地按 1 m，竖直上索按 2 m 示意。</p>
            </details>
          </div></div>
      </template>
      <p v-if="error" class="alert" role="alert">{{error}}</p>
      <div class="actions"><button v-if="step>0" type="button" :disabled="busy" @click="advance(step-1)">上一步</button>
        <button class="primary" :disabled="busy || ((step===1 || step===2) && !models.length)">{{step===3?(busy?'正在搜索与校核…':'自动规划并校核'):'下一步 →'}}</button>
      </div>
    </form>
    <TransferResults v-else-if="result" :outcome="result" :scene="scene" :mass="form.mass" @back="advance(3)"/>
  </section>
</div></main>
</template>
<style scoped>
.transfer{--line:#cbd9dc;--ink:#1b3741;--quiet:#506970;--plot:#f7faf9;--accent:#126d76;--wash:#a2cfc849;--warm:#a35718;--danger:#ad2a37;--danger-bg:#fff0ef;--tile:white;padding-bottom:12px}
:root[data-theme=dark] .transfer{--line:#44545c;--ink:#e1ebee;--quiet:#b3c3cb;--plot:#202d34;--accent:#83d3c8;--wash:#44766b52;--warm:#efb77e;--danger:#ffabb1;--danger-bg:#442932;--tile:#242e35}
.workflow{display:grid;grid-template-columns:clamp(145px,16vw,210px) minmax(0,1fr);gap:18px;flex:1;min-height:0}
.workflow-nav{align-self:start}.steps{flex-direction:column;gap:8px}.steps button{justify-content:flex-start;padding:10px}
.workflow-panel{min-width:0;overflow:auto}.workflow-panel form{padding:clamp(12px,2vw,24px);background:var(--tile);border:1px solid var(--line);border-radius:16px}
.workflow-panel h2{font-size:24px;letter-spacing:-.03em;margin:0 0 18px}.workflow-panel h2:focus{outline:0}
h3{font-size:15px;margin:0 0 10px}.block{padding:15px;border-radius:12px;border:1px solid var(--line);background:var(--tile);min-width:0}
.columns{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(280px,1fr);gap:14px;margin-top:14px;align-items:start}
.stack{display:grid;gap:12px}.pair,.three,.four{display:grid;gap:6px 12px}.three{grid-template-columns:repeat(3,minmax(0,1fr))}.four{grid-template-columns:repeat(4,minmax(0,1fr))}
.crane-picker{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.8fr);column-gap:12px}
.config-picker select{text-overflow:ellipsis}
.rating{margin:6px 0 0}.rating strong{color:var(--ink)}
.point-tabs,.actions{display:flex;align-items:center;gap:8px}.point-tabs{margin-bottom:14px}
.point-tabs button[aria-pressed=true]{background:var(--accent);color:var(--tile);border-color:var(--accent)}
.actions{justify-content:flex-end;margin-top:18px;padding-top:14px;border-top:1px solid var(--line)}.actions .primary{margin:0;width:auto;min-width:125px}
.alert,:deep(.field-error){color:var(--danger)}.alert{padding:12px;border-radius:8px}.alert{background:var(--danger-bg);border-left:3px solid var(--danger)}
.workflow-panel :deep(input[aria-invalid=true]){outline-color:var(--danger);border:1.5px solid var(--danger);background:var(--danger-bg)}:deep(.field-error){display:block;font-size:12px}
.split-preview{border-top:1px solid var(--line);padding-top:12px}
.split-preview dl{display:flex;flex-wrap:wrap;gap:8px 24px;margin:0}
.split-preview dt{color:var(--quiet)}.split-preview dd{margin:3px 0 0;font-weight:600;font-variant-numeric:tabular-nums}
.point-editor.invalid{border-color:var(--danger)}
.obstacle{padding-bottom:12px}.muted{color:var(--quiet)}
@media(max-width:920px){.columns{grid-template-columns:1fr}.four{grid-template-columns:1fr 1fr}}
@media(max-width:680px){.workflow{display:flex;flex-direction:column;gap:8px}.workflow-nav{width:100%}.workflow-nav h2{display:none}.steps{flex-direction:row;flex-wrap:wrap}.steps li{flex:auto}.crane-picker{grid-template-columns:1fr}}
</style>
