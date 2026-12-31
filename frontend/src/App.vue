<script setup lang="ts">
import { useHost } from "./host"
const hostBridge = useHost()
import {
  computed,
  nextTick,
  onMounted,
  reactive,
  ref,
  watch,
} from 'vue'
import TransferPane from './TransferPane.vue'
import ModeHome from './ModeHome.vue'
import {openProject,saveProject} from './project'
const projectPicker=ref<HTMLInputElement>()
async function restoreProject(){
  const picker=projectPicker.value
  const file=picker?.files?.[0]
  if(!file||!picker)return
  picker.value=''
  try {
    const draft=openProject(JSON.parse(await file.text()))
    if(confirm('打开工程将替换当前输入，是否继续？')) api.openProject?.(draft)
  }catch(e){alert('无法打开工程。'+String(e))}
}
async function storeProject(){
  const project=saveProject(state())
  try {
    if(api.saveProject){await api.saveProject(project);return}
    const url=URL.createObjectURL(new Blob([JSON.stringify(project,null,2)],{type:'application/json'}))
    const link=document.createElement('a')
    link.href=url; link.download=(attribution.project||'吊装工程')+'.json'
    link.click()
    setTimeout(()=>URL.revokeObjectURL(url),30000)
  }catch(e){alert('保存失败。'+String(e))}
}
const {api}=hostBridge
const seed=api.initial ?? {}
const dual=ref<InstanceType<typeof TransferPane>>()
const mode = ref<'home' | 'single' | 'dual'>(seed.mode ?? 'home')
import RiggingHeight from './RiggingHeight.vue'
import { riggingRise, type RiggingMeasurement } from './riggingHeight'
import GearPicker from './GearPicker.vue'
import SegmentSummary from './SegmentSummary.vue'
import {attachmentSpan,frameSize,estimateGap,lowerGeometry,projectedSpacings,run,upperGeometry,vertical,type Segment,type LowerMode,type UpperMode} from './beamSegments'
const segment=ref<Segment>('lower')
const segmentTabs=ref<HTMLElement>()
function selectSegment(value:Segment){
  segment.value=value
  nextTick(()=>segmentTabs.value?.scrollIntoView({block:'start'}))
}
import type {Gear} from './types'
import ReviewInputs from './ReviewInputs.vue'
import Load3D from './Load3D.vue'
import SheetViewer from './SheetViewer.vue'
import ReportPreview from './ReportPreview.vue'
import { craneModelKey, groupCraneModels, rearLabel } from './craneModels'
import type { CaseAttribution, Snapshot, Model } from './types'
const CadPane=hostBridge.cadPane
const theme = ref('light')
const attribution = reactive<CaseAttribution>({ project: '', author: '', ...seed.meta })
watch(theme, value => { hostBridge.theme(value) }, { immediate: true })
const sheetViewer = ref<InstanceType<typeof SheetViewer>>()
const models = ref<Model[]>([]),
  snapshot = ref<Snapshot | null>(null),
  busy = ref(false),
  notice = ref(''),
  noticeError = ref(false),
  tab = ref('sheet'),
  usedCad = ref(false),
  step = ref(1)
const form = reactive({
  modelKey: craneModelKey({brand:'徐工',model:'QY70K-1'}),
  config: '',
  rearOffset: '' as number | '',
  radiusMode: '最大工作幅度',
  radius: '10',
  payload: '10',
  hook: '',
  hookChoice: '',
  rigging: '0.3',
  limit: '0.90',
  factor: '1.1',
  length: '6',
  depth: '3',
  loadHeight: '2.5',
  clearance: '1',
  sling: {datum:'top',value:null} as RiggingMeasurement,
  lugInset: '0',
  review: {} as Record<string,any>,
  useBeam: false,
  gear: {} as Record<string,Gear>, extraMass:'0',
  beamKind: seed.single?.useBeam&&!seed.single?.beamKind?'legacy':'frame',
  beamCount:1,beamDirection:'x',connection:'surface',beamLength:'6',beamWidth:'3.4',beamHeight:'0.25',
  lowerSpan:'',autoSpacing:true,topSpacing:'3',beamSpacing:'3',bandA:'2.4',bandB:'-2.4',
  equalLegs: !seed.single,
  legLength: '' as number | '',
  upperSpan: '' as number | '',
  beamMass: '',
  envelopeRadius: '',
  beamRise: '0.8',
  lowerMode: (seed.single?.useBeam?'rise':'gap') as LowerMode,
  upperMode: (seed.single?.useBeam?'total':'estimate') as UpperMode,
  lowerGap:'0.55',upperGap:'',lowerLength:'',upperLength:'',
  pins: [] as {x:number; y:number; z:number}[],
  cgX: '0',
  cgY: '0',
  cgZ: '0',
})
if(api.blank) Object.assign(form,{
  modelKey:'',radius:'',payload:'',rigging:'',limit:'',factor:'',length:'',depth:'',
  loadHeight:'',clearance:'',lugInset:'',cgX:'',cgY:'',cgZ:'',beamRise:'',
})
Object.assign(form,seed.single)
let remembered=seed.dual
function state(){
  remembered=dual.value?.data() ?? remembered
  return JSON.parse(JSON.stringify({mode:mode.value,meta:attribution,single:form,dual:remembered}))
}
function changed(){api.changed?.(state())}
watch([mode,form,attribution],changed,{deep:true})
watch(mode,()=>{revision++;snapshot.value=null;notice.value='';usedCad.value=false})
const choices = computed(() => groupCraneModels(models.value))
const selectedModel = computed(() => choices.value.find(group => group.key === form.modelKey))
const configs = computed(() => selectedModel.value?.configs.map(config => config.row) ?? [])
const maxRated = computed(() => {
  const ratings = configs.value.filter(row => !form.config || row.config === form.config)
    .flatMap(row => row.boom_ratings.map(rating => rating.max_rated_t))
  return ratings.length ? Math.max(...ratings) : null
})
const cap = computed(() => snapshot.value?.cap)
const load = computed(() => snapshot.value?.load)
const activeModel = computed(() => configs.value[0])
let restoring=!!seed.single?.modelKey
const defaultRear = computed(() => {
  const values = new Set(configs.value.filter(row => !form.config || row.config === form.config)
    .map(row => row.rear_offset_m))
  return values.size === 1 ? [...values][0] : null
})
// 同一底盘切换主臂长度时保留手填值，也保留用户主动清空的状态。
watch([activeModel, defaultRear], () => {
  if(!restoring) form.rearOffset = defaultRear.value ?? ''
})
const hookOptions = computed(() => activeModel.value?.main_hooks ?? [])
const legacyHook = computed(() => activeModel.value?.hook_main_t)
const customHook = computed(() => !hookOptions.value.length || form.hookChoice === 'manual')
const needsHookMass = computed(() => !!hookOptions.value.length || !legacyHook.value)
const halfLength = computed(() => +form.length / 2)
const halfDepth = computed(() => +form.depth / 2)
const halfHeight = computed(() => +form.loadHeight / 2)
const cg = computed(() => ({ x: +form.cgX || 0, y: +form.cgY || 0, z: +form.cgZ || 0 }))
const geometryReady = computed(
  () => +form.length > 0 && +form.depth > 0 && +form.loadHeight > 0 && +form.payload > 0,
)
const cgInside = computed(
  () =>
    Math.abs(cg.value.x) <= halfLength.value + 1e-9 &&
    Math.abs(cg.value.y) <= halfDepth.value + 1e-9 &&
    Math.abs(cg.value.z) <= halfHeight.value + 1e-9,
)
const sheetIndex = ref(0)
const current = computed(() => {
  const result = snapshot.value
  const sheet = result?.drawings?.[sheetIndex.value]
  return result && sheet ? {...result,...sheet} : result
})
const equal = computed(() => !form.useBeam && form.equalLegs)
const byLength = computed(() => equal.value && form.legLength!=='')
const origin = computed(() => equal.value ? {x:0,y:0} : cg.value)
const rise = computed(() => {
  if(layout.value && form.upperMode!=='total'){
    if(form.upperMode==='estimate')return null
    return beamRise.value+upperDistance.value
  }
  if(!byLength.value) return riggingRise(form.sling,+form.loadHeight)
  const run = Math.hypot(halfLength.value - +form.lugInset,halfDepth.value - +form.lugInset)
  return +form.legLength>run ? Math.sqrt((+form.legLength)**2-run**2) : 0
})
function presetPins(face: 'x' | 'y' | 'top') {
  const a = halfLength.value, b = halfDepth.value
  const x = face === 'x' ? a + .15 : a * .8
  const y = face === 'y' ? b + .15 : b * .8
  form.pins = (cross.value?[[1,1],[1,-1],[-1,1],[-1,-1]]:[[1,1], [-1,1], [1,-1], [-1,-1]]).map(([sx,sy]) => ({
    x: +(x*sx).toFixed(6), y: +(y*sy).toFixed(6), z: face === 'top' ? halfHeight.value : 0,
  }))
}
const legacyBeam = computed(()=>form.useBeam && form.beamKind==='legacy')
const beamCount=computed(()=>form.beamKind==='small'?Number(form.beamCount):1)
const cross=computed(()=>form.beamKind!=='legacy'&&form.beamDirection==='y')
const bars=computed(()=>form.useBeam&&!legacyBeam.value&&form.beamKind!=='frame')
const basket=computed(()=>form.useBeam&&!legacyBeam.value&&form.connection==='basket')
// Fixed stations from existing projects stay in force until explicitly reset.
const span=computed<number>(()=>form.lowerSpan!=='' ? +form.lowerSpan :
  attachmentSpan(pins.value,cg.value,cross.value,+form.beamLength))
const coverage=computed(()=>frameSize(pins.value,cg.value,cross.value))
function fitFrame(){
  form.beamLength=String(coverage.value.length)
  form.beamWidth=String(coverage.value.width)
}
const layout=computed(()=>!form.useBeam||legacyBeam.value?undefined:{
  kind:form.beamKind,connection:form.connection,direction:cross.value?'y':'x',
  count:beamCount.value,length_m:+form.beamLength,width_m:+form.beamWidth,height_m:+form.beamHeight,
  lower_span_m:bars.value?span.value:+form.beamLength,spacing_m:beamCount.value===2&&!form.autoSpacing?+form.beamSpacing:0,
  ...(beamCount.value===2?(form.autoSpacing?{auto_spacing:true}:{upper_spacing_m:+form.topSpacing}):{}),
})
const pins=computed(()=>basket.value?[+form.bandA,+form.bandB,+form.bandA,+form.bandB].map((v,i)=>{
  const sign=i<2?1:-1
  return {x:cross.value?sign*halfLength.value:v,y:cross.value?v:sign*halfDepth.value,z:halfHeight.value}
}):form.pins)
// Once edited or loaded from a project, the physical beam keeps its dimensions.
let presetSize=false
watch(()=>[form.beamLength,form.beamWidth,form.upperSpan,form.lowerSpan,form.topSpacing,form.beamSpacing],
  ()=>{presetSize=false},{flush:'sync'})
function sizeForDirection(){
  const u=cross.value?+form.depth:+form.length,v=cross.value?+form.length:+form.depth
  if(!(u>0&&v>0))return
  const fmt=(v:number)=>String(+v.toFixed(4))
  form.beamLength=fmt(u);form.beamWidth=form.beamKind==='frame'?fmt(v+.4):'0.25'
  form.beamSpacing=fmt(v);form.topSpacing=fmt(v)
  form.upperSpan=+fmt(.6*u);form.lowerSpan=''
  presetSize=true
}
function presetBands(){
  const u=cross.value?+form.depth:+form.length
  if(u>0){
    form.bandA=String(+(.4*u).toFixed(4))
    form.bandB=String(-Number(form.bandA))
  }
}
function setDefaults(){
  sizeForDirection()
  form.beamHeight='0.25'
  // Changing the beam does not change a directly specified cargo clearance.
  form.lowerMode='gap'
  presetBands()
  presetPins('top')
}
watch(()=>form.useBeam,on=>{
  if(on&&!form.pins.length)setDefaults()
},{flush:'sync'})
watch(()=>form.beamKind,()=>{if(form.useBeam&&!legacyBeam.value)setDefaults()})
watch(()=>form.beamDirection,()=>{
  if(!layout.value)return
  if(presetSize)sizeForDirection()
  presetBands()
  // Local axes exchange places. Reorder the pins without moving them on the cargo.
  if(form.pins.length===4){
    const [a,b,c,d]=form.pins
    form.pins=[a,c,b,d]
    if(!basket.value){
      const {T2,T3,...rest}=form.gear
      form.gear={...rest,...(T2?{T3:T2}:{}),...(T3?{T2:T3}:{})}
    }
  }
})
const sharedHole=computed(()=>bars.value&&beamCount.value===1)
const coupled=computed(()=>beamCount.value===2&&form.autoSpacing&&!!layout.value)
const estimateUpper=computed(()=>layout.value&&form.upperMode!=='total'
  ? form.upperMode==='estimate' : form.sling.datum==='estimate')
watch(beamCount,()=>{
  if(!layout.value)return
  if(form.lowerMode==='estimate'&&!sharedHole.value)form.lowerMode='gap'
})
const lowerHoles=computed(()=>pins.value.map((p,i)=>bars.value
  ? xy((i%2?-1:1)*span.value/2,centers.value[+(i>=2)]??0) : {x:p.x,y:p.y}))
const suggestedGap=computed(()=>sharedHole.value?estimateGap(pins.value,lowerHoles.value,halfHeight.value):0)
const lowerDistance=computed(()=>{
  switch(form.lowerMode){
    case 'rise': return +form.beamRise - +form.beamHeight
    case 'estimate': return suggestedGap.value
    case 'length': {
      const p=pins.value[0]
      if(!p)return 0
      return vertical(+form.lowerLength,run(p,lowerHoles.value[0]))-(halfHeight.value-p.z)
    }
    default: return +form.lowerGap
  }
})
// Editing the displayed gap always switches from a derived/legacy datum to direct input.
const gapInput=computed({
  get:()=>form.lowerMode==='gap'?form.lowerGap:String(+lowerDistance.value.toFixed(9)),
  set:(value:string|number)=>{form.lowerGap=String(value);form.lowerMode='gap'},
})
const beamRise=computed(()=>layout.value?lowerDistance.value + +form.beamHeight : form.useBeam?+form.beamRise:0)
const upperDistance=computed<number>(()=>{
  if(form.upperMode==='gap')return +form.upperGap
  if(form.upperMode==='length'){
    if(!upperPoints.value.length)return 0
    return vertical(+form.upperLength,run(upperPoints.value[0],cg.value))
  }
  if(estimateUpper.value)return Math.sqrt(3)*Math.max(...upperPoints.value.map(p=>run(p,cg.value)))
  return (riggingRise(form.sling,+form.loadHeight)??0)-beamRise.value
})
const sideOffset = computed(() => Math.min(...pins.value.filter(p=>p.z<halfHeight.value)
  .map(p=>1000*Math.max(Math.abs(p.x)-halfLength.value,Math.abs(p.y)-halfDepth.value))))
function xy(u:number,v:number){return {x:cg.value.x+(cross.value?v:u),y:cg.value.y+(cross.value?u:v)}}
const spacing=computed(()=>{
  if(beamCount.value!==2)return {upper:[0],lower:[0]}
  const p=pins.value[0]
  const {a,b}=coupled.value&&p&&+form.payload>0?projectedSpacings({
    d:cross.value?p.x-cg.value.x:p.y-cg.value.y,
    h:+form.beamHeight, r:1+2*(+form.beamMass)/+form.payload,
    pinDepth:halfHeight.value-p.z,
    lowerRun:Math.abs((cross.value?p.y-cg.value.y:p.x-cg.value.x)-span.value/2),
    lowerMode:form.lowerMode,
    lowerValue:form.lowerMode==='length'?+form.lowerLength:form.lowerMode==='rise'?+form.beamRise:+form.lowerGap,
    upperRun:+form.upperSpan/2,
    upperMode:estimateUpper.value?'estimate':form.upperMode,
    upperValue:form.upperMode==='length'?+form.upperLength:form.upperMode==='total'
      ?riggingRise(form.sling,+form.loadHeight)??0:+form.upperGap,
  }):{a:+form.topSpacing/2,b:+form.beamSpacing/2}
  return {upper:[a,-a],lower:[b,-b]}
})
const centers=computed(()=>spacing.value.lower)

const upperPoints = computed(()=>{
  if(!form.useBeam)return [1,-1].flatMap(sx=>[1,-1].map(sy=>({
    x:sx*(halfLength.value - +form.lugInset), y:sy*(halfDepth.value - +form.lugInset)
  })))
  if(legacyBeam.value)return form.upperSpan===''?form.pins:[-1,1].map(s=>xy(s*(+form.upperSpan)/2,0))
  if(!bars.value)return [[1,1],[-1,1],[1,-1],[-1,-1]].map(([i,j])=>xy(i*(+form.beamLength)/2,j*(+form.beamWidth)/2))
  return spacing.value.upper.flatMap(v=>[1,-1].map(i=>xy(i*(+form.upperSpan)/2,v)))
})
const joins=computed(()=>lowerHoles.value.map(p=>({
  ...p,z:halfHeight.value+beamRise.value-(layout.value?.height_m||0)
})))
const beamLines=computed(()=>{
  if(!layout.value)return []
  if(!bars.value){
    const corners=[[1,1],[-1,1],[-1,-1],[1,-1]].map(([i,j])=>xy(i*(+form.beamLength)/2,j*(+form.beamWidth)/2))
    return corners.map((p,i)=>[p,corners[(i+1)%4],corners[(i+1)%4],p])
  }
  return centers.value.map((v,i)=>{
    const h=+form.beamLength/2,t=spacing.value.upper[i]
    return [xy(-h,t),xy(h,t),xy(h,v),xy(-h,v)]
  })
})
const groups=computed(()=>{
  const group=(name:string,prefix:string,n:number)=>({name,ids:Array.from({length:n},(_,i)=>prefix+(i+1))})
  return form.useBeam?[group('上索','U',upperPoints.value.length),group('下索','T',4),
    ...basket.value?[group('托底带','B',2)]:[]]:[group('直吊索','S',4)]
})
const visibleGroups=computed(()=>layout.value
  ? groups.value.filter(g=>(g.ids[0][0]==='U')===(segment.value==='upper')) : groups.value)
const selectedGear=computed(()=>Object.fromEntries(groups.value.flatMap(g=>g.ids.filter(id=>form.gear[id]).map(id=>[id,form.gear[id]]))))
const gearKg=computed(()=>Object.values(selectedGear.value).reduce((s,v)=>s+v.mass_kg,0))
const hasGear=computed(()=>Object.keys(selectedGear.value).length>0)
const otherMass=computed(()=>hasGear.value?+form.extraMass:+form.rigging)
const pinIssue = computed(() => {
  if (!form.useBeam) return ''
  if (!(beamRise.value > 0)) return '顶面至吊梁吊点高度须大于零。'
  if (Number.isFinite(sideOffset.value) && form.envelopeRadius!=='' && !(+form.envelopeRadius>0))
    return '下索及附件包络半径须大于零。'
  for (const [i,p] of pins.value.entries()) {
    const dx = Math.abs(p.x)-halfLength.value, dy = Math.abs(p.y)-halfDepth.value
    if (![p.x,p.y,p.z].every(Number.isFinite) || Math.abs(p.z)>halfHeight.value)
      return `请核对 P${i+1} 的坐标和高度范围。`
    if (dx>0 && dy>0) return `P${i+1} 须对应一个侧面或顶面。`
    if (p.z<halfHeight.value && Math.max(dx,dy)<=0)
      return `P${i+1} 下索会穿过或贴靠吊物，请将销孔外伸至侧面轮廓外。`
    if (p.z<halfHeight.value && form.envelopeRadius!=='' && Math.max(dx,dy)*1000<=+form.envelopeRadius+1e-9)
      return `P${i+1} 下索及附件包络触及吊物，请增大销孔外伸量。`
    if (pins.value.slice(0,i).some(q => Math.hypot(q.x-p.x,q.y-p.y)<1e-6))
      return `P${i+1} 与其他吊点水平投影重合。`
  }
  const angles = pins.value.filter(p=>p.x!==cg.value.x || p.y!==cg.value.y)
    .map(p=>Math.atan2(p.y-origin.value.y,p.x-origin.value.x)).sort((a,b)=>a-b)
  if (angles.some((a,i)=>(angles[i+1] ?? angles[0]+2*Math.PI)-a >= Math.PI-1e-10))
    return '重心投影须在四个吊点围成的区域内部。'
  return ''
})
const beamIssue=computed(()=>{
  const v=layout.value
  if(!v)return ''
  if(!(v.length_m>0&&v.width_m>0&&v.height_m>0))return '梁长、梁宽和挂点高差须为正。'
  return ''
})
const upperInputIssue=computed(()=>{
  const v=layout.value
  if(!v)return ''
  if(beamIssue.value)return beamIssue.value
  if(bars.value&&!(+form.upperSpan>0&&+form.upperSpan<=v.length_m))return '上吊耳中心距须为正且不超过梁长。'
  if(beamCount.value===2&&!coupled.value&&!(+form.topSpacing>v.width_m))return '两梁上耳间距须大于梁宽。'
  if(form.upperMode==='length'&&!(upperDistance.value>0))return '上索长须大于吊钩至上吊点的水平距离。'
  if(form.upperMode==='total'&&!estimateUpper.value&&!(lowerDistance.value>0))return '按总高换算需先填写下段，或改用上段高度。'
  if(!estimateUpper.value&&!(upperDistance.value>0))return '请填写正的上段高度，吊钩中心须高于上吊点。'
  return ''
})
const lowerInputIssue=computed(()=>{
  const v=layout.value
  if(!v)return ''
  if(beamIssue.value)return beamIssue.value
  if(pins.value.length!==4)return '请指定四个吊点。'
  if(bars.value&&!(v.lower_span_m>0&&v.lower_span_m<=v.length_m))return '梁下连接点无法布置，请核对梁长及货物挂点。'
  if(beamCount.value===2&&!coupled.value&&!(v.spacing_m>v.width_m))return '两梁下缘中心距须大于梁宽。'
  if(!(lowerDistance.value>0))return form.lowerMode==='length'?'T1 长度不足以使梁下挂点高于货物顶面。':'梁底至货物上表面净高须大于零。'
  const spanX=cross.value?v.width_m:v.length_m, spanY=cross.value?v.length_m:v.width_m
  if(!bars.value&&pins.value.some(p=>Math.abs(p.x-cg.value.x)>spanX/2+1e-7||Math.abs(p.y-cg.value.y)>spanY/2+1e-7))return '框架梁外形未覆盖全部下挂点，请调整梁长、梁宽或吊点。'
  if(basket.value&&(!(form.bandA!==''&&form.bandB!=='')||Math.max(Math.abs(+form.bandA),Math.abs(+form.bandB))>(cross.value?halfDepth.value:halfLength.value)))return '请在货物范围内填写两道托底带位置。'
  if(pinIssue.value)return pinIssue.value
  if(bars.value){
    for(const [i,p] of pins.value.entries()){
      const dx=p.x-cg.value.x,dy=p.y-cg.value.y
      const [u,v]=cross.value?[dy,dx]:[dx,dy]
      if((i%2?-u:u)<=0||(i<2?v:-v)<=0)return 'P'+(i+1)+' 与挂孔方向不一致，请检查编号，避免交叉。'
    }
  }
  return ''
})
const coupledIssue=computed(()=>{
  if(!coupled.value)return ''
  if(!(+form.beamMass>0&&+form.payload>0))return '双梁间距联算需先填写单根梁质量及吊物质量。'
  if(upperInputIssue.value||lowerInputIssue.value)return '双梁间距待上下段参数齐全后联算。'
  const [p,b,c,d]=pins.value
  const xs=cross.value?[p,c,b,d]:[p,b,c,d]
  if(xs.some((q,i)=>Math.abs(q.z-p.z)>1e-7||
    Math.abs(q.x-cg.value.x-(i%2?-1:1)*(p.x-cg.value.x))>1e-7||
    Math.abs(q.y-cg.value.y-(i<2?1:-1)*(p.y-cg.value.y))>1e-7))
    return '双梁自动间距要求四点同高且关于重心对称，可改用实测间距。'
  if(Math.min(spacing.value.upper[0],spacing.value.lower[0])*2<=+form.beamWidth)return '两梁投影重叠，请复核梁宽和间距。'
  return ''
})
const lowerRows=computed(()=>!layout.value||lowerInputIssue.value||coupledIssue.value?[]:
  lowerGeometry(pins.value,joins.value,{x:+form.length,y:+form.depth},halfHeight.value,+form.envelopeRadius||0))
const upperRows=computed(()=>!layout.value||upperInputIssue.value||coupledIssue.value?[]:
  upperGeometry(upperPoints.value,cg.value,upperDistance.value))
const lowerIssue=computed(()=>{
  const blocked=lowerRows.value.find(r=>r.clearance!==null&&r.clearance<=1e-8)
  return lowerInputIssue.value||(blocked?blocked.id+' 在顶边处净距不足，请调整挂点或增加下段高度。':'')
})
const geometryIssue = computed(() => {
  if (!geometryReady.value) return '请填写吊物长、宽、高和质量，数值均须大于零。'
  if (!cgInside.value) return '重心超出吊物轮廓，请检查坐标。'
  if (form.clearance === '' || +form.clearance < 0) return '请填写非负的吊物底面离地高度。'
  if (form.useBeam&&pins.value.length!==4)return '请指定四个吊点。'
  if(layout.value)return lowerIssue.value||coupledIssue.value
  if (legacyBeam.value && form.upperSpan!=='' &&
      (+form.upperSpan<=0 || +form.upperSpan/2+Math.abs(cg.value.x)>halfLength.value))
    return '请核对上吊点间距，两个上吊点须在吊物长向范围内。'
  if (form.useBeam) return pinIssue.value
  if (byLength.value && !rise.value) return '统一索长须大于吊点到顶面中心的距离。'
  const inset = +form.lugInset
  if (inset < 0 || inset >= Math.min(halfLength.value, halfDepth.value))
    return '吊点内缩须小于长、宽中较小尺寸的一半，且不能为负。'
  if (!equal.value && (Math.abs(cg.value.x) >= halfLength.value - inset || Math.abs(cg.value.y) >= halfDepth.value - inset))
    return '重心水平投影须在四个吊点围成的区域内，请检查重心和吊点内缩。'
  return ''
})
const slingMissing = computed(() => !estimateUpper.value && (rise.value ?? 0) <= 0)
const inputIssue = computed(() => geometryIssue.value || upperInputIssue.value ||
  (form.useBeam && !(+form.beamMass>0) ? '请填写吊梁质量。' :
  slingMissing.value ? '请填写吊钩与吊物的竖向距离或选择按吊点几何估算。' :
  rise.value!==null && rise.value<=beamRise.value ? '吊钩中心须高于吊梁吊点平面。' : ''))
const previewSlingHeight = computed(() => layout.value ? (upperInputIssue.value ? 0 : beamRise.value+upperDistance.value)
  : !byLength.value && estimateUpper.value
  ? beamRise.value + Math.max(...upperPoints.value.map(p=>Math.hypot(p.x-origin.value.x,p.y-origin.value.y))) * Math.sqrt(3)
  : Math.max(0,rise.value ?? 0))
const spread = computed(() => {
  const h = previewSlingHeight.value - beamRise.value
  if ((layout.value?!upperRows.value.length:geometryIssue.value) || h<=0) return null
  const vectors = upperPoints.value.map(p=>{
    const x = p.x-origin.value.x, y = p.y-origin.value.y, length = Math.hypot(x,y,h)
    return [x/length,y/length,h/length]
  })
  let max = 0
  vectors.forEach((v,i)=>vectors.slice(i+1).forEach(w=>{
    const chord = Math.hypot(...v.map((n,j)=>n-w[j]))
    max = Math.max(max, 360*Math.asin(Math.min(1,chord/2))/Math.PI)
  }))
  return max
})
const lowerSpread=computed(()=>{
  if(!sharedHole.value||!lowerRows.value.length)return null
  return Math.max(...[0,1].map(i=>{
    const q=joins.value[i]
    const [a,b]=[pins.value[i],pins.value[i+2]].map(p=>{
      const v=[q.x-p.x,q.y-p.y,q.z-p.z]
      return v.map(x=>x/Math.hypot(...v))
    })
    return Math.acos(Math.min(1,Math.max(-1,a.reduce((s,x,j)=>s+x*b[j],0))))*180/Math.PI
  }))
})
const stages=computed(()=>[
  {key:'lower' as const,title:'梁与货物',height:lowerDistance.value,rows:lowerRows.value,
    angle:lowerSpread.value,issue:lowerIssue.value||coupledIssue.value},
  {key:'upper' as const,title:'吊钩与梁',height:upperDistance.value,rows:upperRows.value,
    angle:spread.value,issue:upperInputIssue.value||coupledIssue.value},
])
const showResult = computed(() => step.value === 2 && snapshot.value !== null)
const cgFromCentroid = computed(() => Math.hypot(cg.value.x, cg.value.y))
let revision = 0
function showCad() {
  usedCad.value = true
  tab.value = 'cad'
}
watch(
  [form, () => attribution.project, () => attribution.author],
  () => {
    revision++
    snapshot.value = null
    noticeError.value = false
    if (step.value === 2) notice.value = '输入已改变，请重新计算。'
  },
  { flush: 'sync' },
)
watch(
  activeModel,
  () => {
    if(restoring)return
    form.config = ''
    form.hook = ''
    const preset = hookOptions.value.find((hook) => hook.is_default)
    form.hookChoice = preset ? String(preset.mass_t) : ''
  },
  { flush: 'sync' },
)
function goStep(next: number) {
  if (next === 2 && inputIssue.value) {
    noticeError.value = true
    notice.value = inputIssue.value
    return
  }
  noticeError.value = false
  notice.value = ''
  step.value = next
}
async function calculate() {
  const id = revision
  busy.value = true
  noticeError.value = false
  notice.value = ''
  try {
    if (inputIssue.value) {
      noticeError.value = true
      notice.value = inputIssue.value
      step.value = 1
      return
    }
    const model = selectedModel.value
    if (!model) return
    const mass = customHook.value ? form.hook : form.hookChoice
    if ((mass === '' && needsHookMass.value) || (mass !== '' && !(Number(mass) > 0))) {
      noticeError.value = true
      notice.value = customHook.value ? '请按实车铭牌填写吊钩组质量（t）。' : '请选择实车主钩。'
      return
    }
    const data = await hostBridge.api.calculate({
      kind: 'crane.capability',
      mode: 'single',
      meta: { ...attribution },
      crane: { model: model.model, brand: model.brand },
      config: form.config || null,
      rear_offset_m: form.rearOffset === '' ? null : form.rearOffset,
      payload: +form.payload,
      ...(mass === '' ? {} : { hook_mass: Number(mass) }),
      rigging: otherMass.value,
      limit: +form.limit,
      dynamic_factor: +form.factor,
      target_radius: form.radiusMode === '指定工作幅度' ? +form.radius : null,
      clearance_m: +form.clearance,
      ...(form.review.supports ? {review:{supports:form.review.supports}} : {}),
      load: {
        ...(hasGear.value ? {gear:selectedGear.value}:{}),
        length_m: +form.length,
        width_m: +form.depth,
        height_m: +form.loadHeight,
        lug_inset_m: form.useBeam ? 0 : +form.lugInset || 0,
        ...(form.useBeam ? {spreader:{mass_t:+form.beamMass*beamCount.value,...(layout.value?{layout:layout.value}:{}), rise_m:beamRise.value,
          envelope_radius_mm:!Number.isFinite(sideOffset.value) || form.envelopeRadius==='' ? null : +form.envelopeRadius,
          ...((bars.value||legacyBeam.value)&&form.upperSpan!=='' ? {upper_span_m:+form.upperSpan} : {}),
          points:pins.value.map(p=>({...p}))}} : equal.value ? {equal_legs:true} : {}),
        ...(byLength.value ? {leg_length_m:+form.legLength} : {sling_height_m:rise.value}),
        cg: cg.value,
      },
    })
    if (id === revision) {
      sheetIndex.value = 0
      snapshot.value = data
      tab.value = 'sheet'
    }
  } catch (e) {
    if (id === revision) {
      noticeError.value = true
      notice.value = String(e)
      snapshot.value = null
    }
  } finally {
    busy.value = false
  }
}
async function init() {
  try {
    models.value = await hostBridge.api.models()
    if (!form.modelKey && !api.blank && choices.value.length) form.modelKey = choices.value[0].key
    await nextTick()
    if(restoring && !Object.hasOwn(seed.single??{},'rearOffset'))form.rearOffset=defaultRear.value??''
    if(restoring && !form.hookChoice){
      const preset=hookOptions.value.find(h=>h.is_default)
      if(preset)form.hookChoice=String(preset.mass_t)
    }
    restoring=false
    api.ready?.({state,home(){mode.value='home'},async calculate(){
      if(mode.value==='dual') await dual.value?.calculate()
      else if(mode.value==='single'){step.value=2;await calculate()}
    }})
  } catch (e) {
    noticeError.value = true
    notice.value = String(e)
  }
}
onMounted(init)
async function save(fmt: string) {
  if (!snapshot.value) return
  try {
    noticeError.value = false
    if (await hostBridge.api.export(fmt==='zip' ? snapshot.value.id : current.value!.id, fmt))
      notice.value = '已导出 ' + fmt.toUpperCase()
  } catch (e) {
    noticeError.value = true
    notice.value = String(e)
  }
}
</script>
<template>
  <header v-if="api.header!==false">
    <b>{{api.brand||'Liftcalc'}}</b><span class="divider"></span><span>吊装复核工作台</span
    >
    <div class="header-tools">
      <template v-if="api.openProject">
        <input hidden type="file" accept=".json" ref="projectPicker" @change="restoreProject">
        <button @click="projectPicker?.click()">打开工程</button>
        <button @click="storeProject">保存工程</button>
      </template>
      <button v-if="mode!=='home'" @click="mode='home'">← 返回首页</button></div>
    <select class="theme-select" aria-label="界面主题" v-model="theme"><option value="light">浅色</option><option value="dark">深色</option></select>
  </header>
  <ModeHome v-if="mode==='home'" v-model:project="attribution.project" v-model:designer="attribution.author"
            @choose="mode=$event" />
  <KeepAlive><TransferPane ref="dual" @update="changed" v-if="mode === 'dual'" :models="models" :attribution="attribution" /></KeepAlive>
  <main v-show="mode === 'single'">
    <div class="workspace">
      <div class="inspector">
        <ol class="steps" aria-label="计算步骤">
          <li v-for="item in [{ n: 1, t: '吊物与重心' }, { n: 2, t: '机型与工况' }]" :key="item.n"
              :class="{ active: step === item.n, done: step > item.n }">
            <button type="button" @click="goStep(item.n)"><b>{{ item.n }}</b>{{ item.t }}</button>
          </li>
        </ol>

        <form v-if="step === 1" @submit.prevent="goStep(2)">
          <h2>吊物尺寸与质量</h2>
          <div class="pair">
            <label>长（沿立面水平方向）/ m<input required type="number" step="any" min=".01" v-model="form.length" /></label>
            <label>宽（垂直于立面）/ m<input required type="number" step="any" min=".01" v-model="form.depth" /></label>
            <label>高 / m<input required type="number" step="any" min=".01" v-model="form.loadHeight" /></label>
            <label>吊物质量 / t<input required type="number" step="any" min=".001" v-model="form.payload" /></label>
          </div>
          <p class="hint">
            原点在吊物形心。x 沿长度指向远离起重机的一侧，y 沿宽度，z 竖直向上。
          </p>
          <fieldset class="cg-field">
            <legend>重心坐标（相对形心）</legend>
            <div class="pair">
              <label>ex / m<input type="number" step="any" :min="-halfLength" :max="halfLength" v-model="form.cgX" /></label>
              <label>ey / m<input type="number" step="any" :min="-halfDepth" :max="halfDepth" v-model="form.cgY" /></label>
              <label>ez / m<input type="number" step="any" :min="-halfHeight" :max="halfHeight" v-model="form.cgZ" /></label>
              <label>水平偏心 / m<input :value="cgFromCentroid.toFixed(2)" readonly tabindex="-1" /></label>
            </div>
            <p class="muted" :class="{ warn: !cgInside }">
              {{ cgInside ? '水平偏移改变吊钩位置；竖向偏移改变重心标记高度。' : '重心超出吊物轮廓，请检查坐标。' }}
            </p>
          </fieldset>
          <label>是否使用吊梁<select v-model="form.useBeam">
            <option :value="false">{{form.equalLegs?'否 · 等长吊索直接吊装':'否 · 原工程调平'}}</option>
            <option :value="true">是 · 使用吊梁</option>
          </select></label>
          <template v-if="form.useBeam">
            <label>吊梁类型<select v-model="form.beamKind">
              <option v-if="legacyBeam" value="legacy">原工程 · 垂直下索</option>
              <option value="frame">框架梁</option><option value="large">大扁担梁</option><option value="small">小扁担梁</option>
            </select></label>
            <div v-if="!legacyBeam" :class="{pair:form.beamKind==='small'}">
              <label v-if="form.beamKind==='small'">使用数量<select v-model.number="form.beamCount"><option :value="1">单根</option><option :value="2">双根独立</option></select></label>
              <label>布置方向<select v-model="form.beamDirection"><option value="x">纵向 · 沿货物长度 X</option><option value="y">横向 · 沿货物宽度 Y</option></select></label>
            </div>
            <p v-if="!legacyBeam" class="muted">梁长沿 {{cross?'Y':'X'}} 轴，梁宽沿 {{cross?'X':'Y'}} 轴。切换方向会重排挂点编号并重设托底带位置，请复核。</p>

          </template>
          <button v-if="!form.useBeam && !form.equalLegs" type="button" @click="form.equalLegs=true">改用等长吊索计算倾角</button>
          <template v-if="equal">
            <label>统一索长 / m<input type="number" step="any" min="0" v-model="form.legLength" placeholder="留空可按参考高度计算" /></label>
            <p class="muted">按对称四吊点、四索等长计算自由悬吊姿态。离地高度以最低角点为准。</p>
          </template>
          <fieldset v-if="form.useBeam" class="cg-field">
            <legend>{{layout?'吊梁参数':'吊梁与吊耳销孔'}}</legend>
            <div class="pair">
              <label>单根梁质量 / t<input type="number" step="any" min="0" required v-model="form.beamMass" placeholder="按实填写" /></label>
              <label v-if="legacyBeam">顶面至上吊点 / m<input type="number" step="any" min="0" required v-model="form.beamRise" /></label>
              <label v-else>上下挂点高差 / m<input type="number" step="any" required v-model="form.beamHeight"/></label>
            </div>
            <template v-if="!legacyBeam">
              <div class="pair">
                <label>{{bars?'梁长':'框架梁长度'}} / m<input type="number" min="0.000001" step="any" required v-model="form.beamLength"/></label>
                <label>{{bars?'梁宽':'框架梁宽度'}} / m<input type="number" min="0.000001" step="any" required v-model="form.beamWidth"/></label>
                <template v-if="beamCount===2">
                  <label>两梁间距<select v-model="form.autoSpacing"><option :value="true">对称悬挂估算</option><option :value="false">实测投影间距</option></select></label>
                  <template v-if="!form.autoSpacing">
                    <label>两梁上耳间距 / m<input type="number" step="any" required v-model="form.topSpacing"/></label>
                    <label>两梁下缘中心距 / m<input type="number" step="any" required v-model="form.beamSpacing"/></label>
                  </template>
                </template>

              </div>
              <button v-if="!bars" type="button" :disabled="!(coverage.length>0&&coverage.width>0)" @click="fitFrame">按挂点范围填入长宽 · {{coverage.length}} × {{coverage.width}} m</button>
              <label>梁底至货物上表面净高 / m
                <input type="number" step="any" min="0.000001" required v-model="gapInput"/>
              </label>
              <p class="muted">梁底按下挂点平面计。<template v-if="form.lowerMode!=='gap'">当前为{{form.lowerMode==='length'?'下索长度反算值':form.lowerMode==='rise'?'原上吊点高度换算值':'夹角估算值'}}，改填后固定净高。</template></p>
              <p v-if="beamCount===2&&form.autoSpacing" class="muted">要求四点同高、关于重心对称，按等重梁及上下挂点中点作为梁重心。<span v-if="!coupledIssue&&previewSlingHeight>beamRise">两梁上耳间距 {{(spacing.upper[0]*2).toFixed(3)}} m，下缘中心距 {{(spacing.lower[0]*2).toFixed(3)}} m，须核实实梁姿态。</span></p>
              <p class="muted">{{beamCount}} 根合计 {{(+form.beamMass*beamCount).toFixed(3)}} t。{{bars?'各根下索独立受拉。':'四角独立等长上索分别汇入吊钩，下索竖直。'}}梁系中心按吊物重心投影对齐。</p>
              <button type="button" @click="setDefaults">按吊物尺寸重置布置</button>
              <div class="segment-tabs pair" ref="segmentTabs" role="group" aria-label="分段选配">
                <button v-for="s in stages" type="button" :key="s.key" :aria-pressed="segment===s.key"
                  :class="{active:segment===s.key}" @click="selectSegment(s.key)">{{s.title}}</button>
              </div>
              <template v-if="segment==='upper'">
                <label v-if="bars">上吊耳中心距 / m<input type="number" step="any" required v-model="form.upperSpan"/></label>
                <label>上段确定方式<select v-model="form.upperMode">
                  <option value="estimate">按钩心夹角 60° 估算</option>
                  <option value="gap">输入上段竖向高度</option>
                  <option value="length">按上索单根长度反算</option>
                  <option value="total">按吊钩至货物总高换算</option>
                </select></label>
                <label v-if="form.upperMode==='gap'">梁上吊点至钩心 / m<input type="number" step="any" required v-model="form.upperGap"/></label>
                <label v-else-if="form.upperMode==='length'">单根上索长 / m<input type="number" step="any" required v-model="form.upperLength"/></label>
                <RiggingHeight v-else-if="form.upperMode==='total'" v-model="form.sling" label="吊钩与吊物的竖向距离" :body-height="+form.loadHeight" estimate/>
                <p v-if="upperRows.length" class="hint" :class="{'single-error':spread!==null&&spread>60+1e-9}">
                  上段高 {{upperDistance.toFixed(3)}} m · 最大夹角 {{spread?.toFixed(2)}}°
                  <template v-if="spread!==null&&spread>60+1e-9">超过 60°，请加大上段高度。</template>
                </p>
                <button v-if="spread!==null&&spread>60+1e-9" type="button" @click="form.upperMode='estimate'">改用上段估算高度</button>
              </template>
              <template v-else>
              <label>货物连接方式<select v-model="form.connection"><option value="surface">表面挂点</option><option value="basket">托底</option></select></label>
              <template v-if="bars">
                <p class="muted" v-if="form.lowerSpan!==''">沿用原工程的梁下连接位置。<button type="button" @click="form.lowerSpan=''">改为自动布置</button></p>
                <p class="muted" v-else>梁下连接点按货物挂点沿梁长方向的平均偏距对称布置，最远到梁端。请核对实梁连接位置。</p>
              </template>
              <p v-if="lowerSpread!==null" class="hint" :class="{'single-error':lowerSpread>60+1e-9}">
                共孔夹角 {{lowerSpread.toFixed(2)}}°{{lowerSpread>60+1e-9?'，超过 60°。':''}}
              </p>
              <button type="button" v-if="sharedHole&&suggestedGap>0" @click="gapInput=suggestedGap">填入按夹角估算的净高 {{suggestedGap.toFixed(3)}} m</button>
              <details :open="form.lowerMode==='length'">
                <summary>已知下索长度，反算净高</summary>
                <label>下索 T1 长度 / m<input type="number" min="0" step="any" v-model="form.lowerLength" @input="form.lowerMode='length'"/></label>
                <p class="muted">输入 T1 长度后自动反算，T2～T4 仍按各自端点计算。</p>
              </details>
              <div class="pair" v-if="basket">
                <label>托底带 B1 · {{cross?'Y':'X'}} / m<input type="number" step="any" required v-model="form.bandA"/></label>
                <label>托底带 B2 · {{cross?'Y':'X'}} / m<input type="number" step="any" required v-model="form.bandB"/></label>
              </div>
              <p v-if="basket" class="muted">按矩形外廓兜底，两端分别接独立下索。展开长度不含端部余量，防滑及吊带承载另核。</p>
              </template>
            </template>
            <template v-else>
            <label>梁上两吊点间距 / m<input type="number" step="any" min="0" v-model="form.upperSpan" placeholder="留空采用四根上索" /></label>
            <p class="muted">{{form.upperSpan===''?'四根上索分别连接各下索正上方。':'两根上索沿长向对称布置在重心两侧。'}}</p>
            <p class="muted">按吊梁与吊物重心竖向对齐计算。选取一组初始位置，再按实际销孔中心修改坐标。侧面预设外伸 0.15 m。</p>
            </template>
            <template v-if="!basket&&(legacyBeam||segment==='lower')">
            <p v-if="bars" class="muted">P1、P3 接梁 +{{cross?'Y':'X'}} 端，P2、P4 接 −{{cross?'Y':'X'}} 端。双根梁按 P1、P2 与 P3、P4 分组。</p>
            <div class="pin-presets">
              <button type="button" @click="presetPins('y')">两长侧面</button>
              <button type="button" @click="presetPins('x')">两端面</button>
              <button type="button" @click="presetPins('top')">顶面</button>
            </div>
            <div class="pin-row"><span/><span>x / m</span><span>y / m</span><span>z / m</span></div>
            <div v-for="(p,i) in form.pins" :key="i" class="pin-row">
              <strong>P{{i+1}}</strong>
              <input v-for="k in (['x','y','z'] as const)" :key="k" type="number" step="any" required
                :aria-label="`P${i+1} ${k} / m`" v-model.number="p[k]" />
            </div>
            <template v-if="Number.isFinite(sideOffset)">
              <label>下索及附件最大包络半径 / mm
                <input type="number" min=".000001" step="any" v-model="form.envelopeRadius" placeholder="选填，留空只校核中心线" />
              </label>
              <p class="muted" v-if="!pinIssue&&!layout">下索中心线距侧面最小 {{sideOffset.toFixed(1)}} mm。
                {{form.envelopeRadius!=='' ? '扣除包络后最小净距 '+(sideOffset- +form.envelopeRadius).toFixed(1)+' mm。' : '绳径与附件净距待核。'}}</p>
            </template>
          </template>
          </fieldset>
          <RiggingHeight v-if="!byLength&&!layout" v-model="form.sling" :label="equal?'吊物水平时的参考钩高':'吊钩与吊物的竖向距离'" :body-height="+form.loadHeight" estimate/>
          <p v-if="!layout&&spread!==null" class="hint" :class="{'single-error':spread>60+1e-9}">
            {{equal?'钩心至顶面法向距离':'顶面至钩心'}} {{previewSlingHeight.toFixed(3)}} m · 最大索间夹角 {{spread.toFixed(2)}}°
            {{spread>60+1e-9 ? '超过 60°，校核不通过。请增大钩高或调整吊点。' : '（限值 60°）'}}
          </p>
          <template v-if="layout">
            <p v-if="inputIssue" class="hint single-error" role="alert">{{inputIssue}}</p>
            <p v-else class="hint">顶面至钩心 {{previewSlingHeight.toFixed(3)}} m<br>
              净高 {{lowerDistance.toFixed(3)}} + 梁高差 {{(+form.beamHeight).toFixed(3)}} + 上段 {{upperDistance.toFixed(3)}} m</p>
          </template>
          <p v-else-if="inputIssue && (!slingMissing || byLength)" class="hint single-error">{{inputIssue}}</p>
          <details>
            <summary>吊点与离地高度</summary>
            <div class="pair">
              <label v-if="!form.useBeam">吊点内缩 / m<input type="number" step="any" min="0" v-model="form.lugInset" /></label>
              <label>{{equal?'最低角点':'吊物底面'}}离地高度 / m<input required type="number" step="any" min="0" v-model="form.clearance" /></label>
            </div>
            <p v-if="!equal" class="muted">所需吊钩中心离地高度等于吊物底面离地高度加吊物底面至吊钩中心的竖向距离。</p>
          </details>
          <GearPicker v-model="form.gear" :groups="visibleGroups" :segment="layout?segment:undefined"/>
          <template v-if="layout">
            <p class="muted">两段合计已选 {{Object.keys(selectedGear).length}} 件 · {{+gearKg.toFixed(4)}} kg。索力与 SWL 由整机计算复核。</p>
            <button class="other-segment" type="button" @click="selectSegment(segment==='lower'?'upper':'lower')">
              {{segment==='lower'?'切换到吊钩与梁':'切换到梁与货物'}}
            </button>
          </template>
          <button class="primary" :disabled="!!inputIssue">下一步：选择机型</button>
        </form>

        <form v-else @submit.prevent="calculate">
          <h2>单机机型与工况</h2>
          <p class="summary">
            吊物 {{ form.length }}×{{ form.depth }}×{{ form.loadHeight }} m ·
            {{ form.payload }} t · 重心 ({{ cg.x.toFixed(2) }}, {{ cg.y.toFixed(2) }}, {{ cg.z.toFixed(2) }}) m
            <button type="button" class="link" @click="goStep(1)">修改</button>
          </p>
          <label
            >机型（标称最大起重量）<select v-model="form.modelKey">
              <option v-for="model in choices" :key="model.key" :value="model.key">{{model.tonnage}} t · {{model.brand}} {{model.model}}</option>
            </select></label
          ><label
            >起重性能表工况<select v-model="form.config">
              <option value="">比较全部工况</option>
              <option v-for="item in configs" :key="item.config" :value="item.config">
                {{ item.config }}
              </option>
            </select></label>
          <p v-if="maxRated !== null" class="muted">
            {{form.config ? '所选工况' : '已收录工况'}}的表列最大额定总起重量 <strong>{{maxRated}} t</strong>。
            作业位置的额定总起重量按臂长与工作幅度查表。
          </p>
          <label
            >工作幅度校核方式<select v-model="form.radiusMode">
              <option>最大工作幅度</option>
              <option>指定工作幅度</option>
            </select></label
          >
          <label v-if="form.radiusMode === '指定工作幅度'"
            >指定工作幅度 / m<input
              required
              type="number"
              step="any"
              min=".001"
              v-model="form.radius"
          /></label>
          <label v-if="hookOptions.length">实际安装的主吊钩组
            <select v-model="form.hookChoice" required>
              <option disabled value="">请选择实际安装的主吊钩组</option>
              <option v-for="hook in hookOptions" :key="hook.mass_t" :value="String(hook.mass_t)">
                额定起重量 {{ hook.rated_t }} t · 吊钩组质量 {{ hook.mass_t }} t
              </option>
              <option value="manual">手动填写吊钩组质量</option>
            </select>
          </label>
          <div class="pair">
            <label v-if="customHook"
              >吊钩组质量 / t<input
                type="number"
                step="any"
                min="0.000001"
                :required="needsHookMass"
                :placeholder="legacyHook ? '默认 ' + legacyHook + ' t' : '按铭牌填写（吨）'"
                v-model="form.hook"
            /></label>
            <label v-if="hasGear">另加未选件及附件 / t<input required type="number" min="0" step="any" v-model="form.extraMass"/></label>
            <label v-else
              >{{form.useBeam ? '吊索具（不含吊梁）' : '吊具及索具质量'}} / t<input
                required
                type="number"
                step="any"
                min="0"
                v-model="form.rigging" /></label
            >
          </div>
          <p v-if="hasGear" class="muted">已选 {{+gearKg.toFixed(4)}} kg + 其他 {{otherMass}} t，合计 {{+(gearKg/1000+otherMass).toFixed(6)}} t，吊梁另计。请补齐未选附件。</p>
          <label>回转中心至车尾距离 / m（选填）
            <input type="number" step="any" name="rear_offset_m" v-model="form.rearOffset"
              placeholder="留空不标注" />
          </label>
          <p class="muted">
            <template v-if="defaultRear != null && form.rearOffset === defaultRear">{{ rearLabel(configs, form.config) }}。</template>
            留空或填入 ≤ 0 的数值，立面图不标注车尾至吊物的间距。
          </p>
          <details>
            <summary>系数</summary>
            <div class="pair">
              <label
                >索具动载系数<input required type="number" step="any" min=".001" v-model="form.factor" /></label
              ><label
                >负荷率上限<input required type="number" step="any" min=".001" max="1" v-model="form.limit" /></label
              >
            </div>
          </details>
          <ReviewInputs v-model="form.review" />
          <button class="primary" :disabled="busy || !models.length">
            {{ busy ? '查表中…' : '计算并生成图纸' }}
          </button>
        </form>

        <aside v-if="showResult && snapshot">
          <h2>复核结果</h2>
          <p class="status" :data-state="cap?.status">
            {{ cap?.status || '待计算' }}
          </p>
          <span class="radius-label">{{ load?.angle_ok===false ? '性能表参考幅度（方案未通过）' : form.radiusMode === '指定工作幅度' ? '采用的表列工作幅度' : '校核满足的最大工作幅度' }}</span>
          <strong class="metric"
            >{{ cap?.max_radius ?? '—' }} <small>m</small></strong
          >
          <p>{{ cap?.explanation || '等待有效工况' }}</p>
          <dl>
            <dt>采用吊钩组质量</dt>
            <dd>{{ cap?.hook_mass || '—' }} t</dd>
            <dt>计算总起重量</dt>
            <dd>{{ cap?.required.toFixed(3) ?? '—' }} t</dd>
            <dt>表列额定总起重量</dt>
            <dd>{{ cap?.rated_load ?? '—' }} t</dd>
            <dt>采用的起重臂长度</dt>
            <dd>{{ cap?.boom_len ?? '—' }} m</dd>
            <dt>表列起升高度</dt>
            <dd>{{ cap?.lift_height ?? '—' }} m</dd>
            <template v-if="load?.pose">
              <dt>自由悬吊倾角</dt><dd>{{load.pose.tilt.toFixed(3)}}°</dd>
              <dt>长向 / 宽向高差</dt><dd>{{(load.pose.dx*1000).toFixed(0)}} / {{(load.pose.dy*1000).toFixed(0)}} mm</dd>
            </template>
            <dt>{{load?.pose?'钩心至顶面法向距离':'吊物顶面至吊钩中心的竖向距离'}}{{ load?.sling_height_derived ? "（估算）" : "" }}</dt>
            <dd>{{ load?.sling_height_m?.toFixed(2) ?? '—' }} m</dd>
            <dt>所需吊钩中心离地高度</dt>
            <dd>{{ load?.required_lift_height_m?.toFixed(2) ?? '—' }} m</dd>
            <dt>钩心最大索间夹角（限值 60°）</dt>
            <dd>{{load?.included_angle_deg.toFixed(2)}}°</dd>
            <template v-if="load?.spreader"><dt>吊梁质量</dt><dd>{{load.spreader.mass_t}} t</dd></template>
            <dt>{{load?.spreader ? '名义最大上索拉力' : '名义最大吊索拉力'}}</dt>
            <dd>{{ load?.max_force_t != null ? (load.max_force_t * 9.80665).toFixed(2) : '—' }} kN</dd>
            <dt>负荷率</dt>
            <dd>
              {{
                cap?.utilization != null
                  ? (cap.utilization * 100).toFixed(1) + '%'
                  : '—'
              }}
            </dd>
          </dl>
          <details v-if="load?.gear" class="sling-range" open><summary>索具静力对照 · {{+(load.gear.mass_t*1000).toFixed(4)}} kg</summary>
            <table><thead><tr><th>编号</th><th>规格</th><th>长度 m</th><th>上限 tf / SWL t</th><th>结果</th></tr></thead>
              <tbody><tr v-for="r in load.gear.rows" :key="r.slot" :class="{'single-error':r.status==='超限'}"><th>{{r.slot}}</th>
                <td style="white-space:normal;overflow-wrap:anywhere">{{r.name}}</td><td>{{r.length.toFixed(3)}}</td>
                <td>{{r.demand_t?.toFixed(3)??'—'}} / {{r.swl_t}}</td><td>{{r.status}}</td></tr></tbody></table>
            <p class="muted">单根静力上限，不含索具自重、动载与挂法折减。{{load.gear.pending_reason}}</p>
          </details>
          <details v-if="load?.spreader" class="sling-range" open><summary>{{load.spreader.label||"垂直下索"}}</summary>
            <table><thead><tr><th>吊点</th><th>索长 / m</th><th>名义拉力 / kN</th><th>静力范围 / kN</th></tr></thead>
              <tbody><tr v-for="s in load.spreader.lower" :key="s.index"><th>T{{s.index}}</th>
                <td>{{s.length.toFixed(3)}}</td><td>{{s.force_kn?.toFixed(2)??'—'}}</td>
                <td>{{s.min_kn?.toFixed(2)??'—'}}–{{s.max_kn?.toFixed(2)??'—'}}</td></tr></tbody></table>
          </details>
          <details v-if="load?.slings.length" class="sling-range"><summary>{{load.spreader ? '上索' : '各吊索'}}静力拉力范围</summary>
            <table><thead><tr><th>吊索</th><th>长度 / m</th><th>名义拉力 / kN</th><th>静力范围 / kN</th></tr></thead>
              <tbody><tr v-for="s in load.slings" :key="s.index"><th>{{load.spreader?"U":"S"}}{{s.index}}</th><td>{{s.length.toFixed(3)}}</td>
                <td>{{s.force_t==null?'—':(s.force_t*9.80665).toFixed(2)}}</td>
                <td>{{s.equilibrium_min_kn?.toFixed(2)??'—'}}–{{s.equilibrium_max_kn?.toFixed(2)??'—'}}</td></tr></tbody></table>
            <p class="muted">各根吊索分别求解静力范围。各上限分别取值，实际分载还取决于索长误差和刚度。</p>
          </details>
          <p class="muted" v-for="w in snapshot?.warnings">{{ w }}</p>
        </aside>
      </div>
      <section class="stage">
        <nav v-if="showResult && snapshot">
          <button :class="{ active: tab === 'sheet' }" @click="tab = 'sheet'">
            图纸</button
          ><button :class="{ active: tab === 'cad' }" @click="showCad">CAD 核图</button>
          <select v-if="snapshot.drawings?.length" aria-label="切换图纸" style="width:auto;max-width:240px" v-model.number="sheetIndex">
            <option v-for="(d,i) in snapshot.drawings" :key="d.id" :value="i">{{d.code}}　{{d.title}}</option>
          </select>
          <div class="tools exports" aria-label="导出本次工况" role="group">
            <button :disabled="!snapshot.svg" @click="save('zip')" title="打包全部 SVG、DXF 和 PNG">整套 ZIP</button>
            <button
              v-for="fmt in ['svg', 'dxf', 'png']"
              :key="fmt"
              :disabled="!snapshot.svg"
              :title="'导出当前图纸 ' + fmt.toUpperCase()"
              @click="save(fmt)"
            >{{ fmt.toUpperCase() }}</button>
            <ReportPreview :report-id="snapshot.id" />
          </div>
        </nav>
        <nav v-else class="stage-title">
          <strong>{{layout&&step===1?'分段几何预检 · 选择任一段编辑':'吊物示意图 · 尺寸 / 质量 / 重心'}}</strong>
          <span class="muted">第 {{ step }} 步</span>
        </nav>
        <SegmentSummary v-if="layout&&!showResult&&step===1" :selected="segment" :stages="stages" @choose="selectSegment"/>
        <div v-if="showResult && snapshot && tab === 'sheet'" class="paper">
          <button v-if="current?.svg" class="sheet-open" aria-label="放大吊装示意图" title="放大吊装示意图" @click="sheetViewer?.open()" v-html="current.svg"></button>
          <p v-else>尚无可显示的工况立面</p>
        </div>
        <Load3D
          v-else-if="!showResult && !geometryIssue"
          :length="+form.length"
          :width="+form.depth"
          :height="+form.loadHeight"
          :cg="cg"
          :sling-height="previewSlingHeight>beamRise ? previewSlingHeight : 0"
          :pins="form.useBeam ? pins : undefined"
          :beam-rise="beamRise" :equal="equal" :upper="form.useBeam ? upperPoints : undefined"
          :joins="form.useBeam?joins:undefined" :basket="basket" :bars="beamLines" :frame="!!layout&&!bars" :small-bar="form.beamKind==='small'"
          :inset="+form.lugInset || 0"
          :weight="+form.payload || 0"
        />
        <p v-else-if="!showResult" class="hint single-error" role="alert">{{ geometryIssue }}</p>
        <CadPane v-if="usedCad && showResult && current" :key="current.id" v-show="tab === 'cad'" :snapshot="current" />
        <div v-if="!showResult || tab === 'sheet'" class="caption">
          {{ showResult && tab === 'sheet'
            ? '点击图纸放大 · A3 图幅 · 现场净空需另行校核'
            : '水平姿态输入示意 · 实际计算姿态见图纸' }}
        </div>
      </section>
    </div>
    <p :role="noticeError ? 'alert' : 'status'" :class="{'single-error':noticeError}" v-if="notice">{{ notice }}</p>
    <footer>用于专业复核，不作为工程实施依据。</footer>
    <SheetViewer v-if="current?.svg" ref="sheetViewer" :svg="current.svg" />
  </main>
</template>

<style scoped>
.segment-tabs {margin:13px 0 10px;padding-top:12px;border-top:1px solid #81919966;scroll-margin-top:8px}
.segment-tabs button,.other-segment{padding:9px 4px;font-weight:600}
.other-segment{width:100%}
</style>
