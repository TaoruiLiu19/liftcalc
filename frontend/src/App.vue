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
  useBeam: false,
  beamMass: '',
  envelopeRadius: '',
  beamRise: '0.8',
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
const rise = computed(() => riggingRise(form.sling,+form.loadHeight))
function presetPins(face: 'x' | 'y' | 'top') {
  const a = halfLength.value, b = halfDepth.value
  const x = face === 'x' ? a + .15 : a * .8
  const y = face === 'y' ? b + .15 : b * .8
  form.pins = [[1,1], [-1,1], [1,-1], [-1,-1]].map(([sx,sy]) => ({
    x: +(x*sx).toFixed(6), y: +(y*sy).toFixed(6), z: face === 'top' ? halfHeight.value : 0,
  }))
}
watch(() => form.useBeam, enabled => {
  if (enabled && !form.pins.length) presetPins('y')
}, {flush:'sync'})
const beamRise = computed(() => form.useBeam ? +form.beamRise : 0)
const sideOffset = computed(() => Math.min(...form.pins.filter(p=>p.z<halfHeight.value)
  .map(p=>1000*Math.max(Math.abs(p.x)-halfLength.value,Math.abs(p.y)-halfDepth.value))))
const upperPoints = computed(() => form.useBeam ? form.pins :
  [1,-1].flatMap(sx => [1,-1].map(sy => ({
    x:sx*(halfLength.value - +form.lugInset), y:sy*(halfDepth.value - +form.lugInset)
  }))))
const pinIssue = computed(() => {
  if (!form.useBeam) return ''
  if (!(beamRise.value > 0)) return '顶面至吊梁吊点高度须大于零。'
  if (Number.isFinite(sideOffset.value) && form.envelopeRadius!=='' && !(+form.envelopeRadius>0))
    return '下索及附件包络半径须大于零。'
  for (const [i,p] of form.pins.entries()) {
    const dx = Math.abs(p.x)-halfLength.value, dy = Math.abs(p.y)-halfDepth.value
    if (![p.x,p.y,p.z].every(Number.isFinite) || Math.abs(p.z)>halfHeight.value)
      return `请核对 P${i+1} 的坐标和高度范围。`
    if (dx>0 && dy>0) return `P${i+1} 须对应一个侧面或顶面。`
    if (p.z<halfHeight.value && Math.max(dx,dy)<=0)
      return `P${i+1} 下索会穿过或贴靠吊物，请将销孔外伸至侧面轮廓外。`
    if (p.z<halfHeight.value && form.envelopeRadius!=='' && Math.max(dx,dy)*1000<=+form.envelopeRadius+1e-9)
      return `P${i+1} 下索及附件包络触及吊物，请增大销孔外伸量。`
    if (form.pins.slice(0,i).some(q => Math.hypot(q.x-p.x,q.y-p.y)<1e-6))
      return `P${i+1} 与其他吊点水平投影重合。`
  }
  const angles = form.pins.filter(p=>p.x!==cg.value.x || p.y!==cg.value.y)
    .map(p=>Math.atan2(p.y-cg.value.y,p.x-cg.value.x)).sort((a,b)=>a-b)
  if (angles.some((a,i)=>(angles[i+1] ?? angles[0]+2*Math.PI)-a >= Math.PI-1e-10))
    return '重心投影须在四个吊点围成的区域内部。'
  return ''
})
const geometryIssue = computed(() => {
  if (!geometryReady.value) return '请填写吊物长、宽、高和质量，数值均须大于零。'
  if (!cgInside.value) return '重心超出吊物轮廓，请检查坐标。'
  if (form.clearance === '' || +form.clearance < 0) return '请填写非负的吊物底面离地高度。'
  if (form.useBeam) return pinIssue.value
  const inset = +form.lugInset
  if (inset < 0 || inset >= Math.min(halfLength.value, halfDepth.value))
    return '吊点内缩须小于长、宽中较小尺寸的一半，且不能为负。'
  if (Math.abs(cg.value.x) >= halfLength.value - inset || Math.abs(cg.value.y) >= halfDepth.value - inset)
    return '重心水平投影须在四个吊点围成的区域内，请检查重心和吊点内缩。'
  return ''
})
const slingMissing = computed(() => form.sling.datum !== 'estimate' && (rise.value ?? 0) <= 0)
const inputIssue = computed(() => geometryIssue.value ||
  (form.useBeam && !(+form.beamMass>0) ? '请填写吊梁质量。' :
  slingMissing.value ? '请填写吊钩与吊物的竖向距离或选择按吊点几何估算。' :
  rise.value!==null && rise.value<=beamRise.value ? '吊钩中心须高于吊梁吊点平面。' : ''))
const previewSlingHeight = computed(() => form.sling.datum === 'estimate'
  ? beamRise.value + Math.max(...upperPoints.value.map(p=>Math.hypot(p.x-cg.value.x,p.y-cg.value.y))) * Math.sqrt(3)
  : Math.max(0,rise.value ?? 0))
const spread = computed(() => {
  const h = previewSlingHeight.value - beamRise.value
  if (geometryIssue.value || h<=0) return null
  const vectors = upperPoints.value.map(p=>{
    const x = p.x-cg.value.x, y = p.y-cg.value.y, length = Math.hypot(x,y,h)
    return [x/length,y/length,h/length]
  })
  let max = 0
  vectors.forEach((v,i)=>vectors.slice(i+1).forEach(w=>{
    const chord = Math.hypot(...v.map((n,j)=>n-w[j]))
    max = Math.max(max, 360*Math.asin(Math.min(1,chord/2))/Math.PI)
  }))
  return max
})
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
      rigging: +form.rigging,
      limit: +form.limit,
      dynamic_factor: +form.factor,
      target_radius: form.radiusMode === '指定工作幅度' ? +form.radius : null,
      clearance_m: +form.clearance,
      load: {
        length_m: +form.length,
        width_m: +form.depth,
        height_m: +form.loadHeight,
        lug_inset_m: form.useBeam ? 0 : +form.lugInset || 0,
        ...(form.useBeam ? {spreader:{mass_t:+form.beamMass, rise_m:beamRise.value,
          envelope_radius_mm:!Number.isFinite(sideOffset.value) || form.envelopeRadius==='' ? null : +form.envelopeRadius,
          points:form.pins.map(p=>({...p}))}} : {}),
        sling_height_m: rise.value,
        cg: cg.value,
      },
    })
    if (id === revision) {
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
    if (await hostBridge.api.export(snapshot.value.id, fmt))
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
          <label>吊挂方式<select v-model="form.useBeam">
            <option :value="false">顶面四点直吊</option>
            <option :value="true">吊梁 · 四根垂直下索</option>
          </select></label>
          <fieldset v-if="form.useBeam" class="cg-field">
            <legend>吊梁与吊耳销孔</legend>
            <div class="pair">
              <label>吊梁质量 / t<input type="number" step="any" min="0" required v-model="form.beamMass" placeholder="按实填写" /></label>
              <label>顶面至吊梁吊点 / m<input type="number" step="any" min="0" required v-model="form.beamRise" /></label>
            </div>
            <p class="muted">按吊梁与吊物重心竖向对齐计算。选取一组初始位置，再按实际销孔中心修改坐标。侧面预设外伸 0.15 m。</p>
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
              <p class="muted" v-if="!pinIssue">下索中心线距侧面最小 {{sideOffset.toFixed(1)}} mm。
                {{form.envelopeRadius!=='' ? '扣除包络后最小净距 '+(sideOffset- +form.envelopeRadius).toFixed(1)+' mm。' : '绳径与附件净距待核。'}}</p>
            </template>
          </fieldset>
          <RiggingHeight v-model="form.sling" label="吊钩与吊物的竖向距离" :body-height="+form.loadHeight" estimate/>
          <p v-if="spread!==null" class="hint" :class="{'single-error':spread>60+1e-9}">
            顶面至钩心 {{previewSlingHeight.toFixed(3)}} m · 最大索间夹角 {{spread.toFixed(2)}}°
            {{spread>60+1e-9 ? '超过 60°，校核不通过。请增大钩高或调整吊点。' : '（限值 60°）'}}
          </p>
          <p v-if="form.useBeam && inputIssue && !slingMissing" class="hint single-error">{{inputIssue}}</p>
          <details>
            <summary>吊点与离地高度</summary>
            <div class="pair">
              <label v-if="!form.useBeam">吊点内缩 / m<input type="number" step="any" min="0" v-model="form.lugInset" /></label>
              <label>吊物底面离地高度 / m<input required type="number" step="any" min="0" v-model="form.clearance" /></label>
            </div>
            <p class="muted">所需吊钩中心离地高度等于吊物底面离地高度加吊物底面至吊钩中心的竖向距离。</p>
          </details>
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
            <label
              >{{form.useBeam ? '吊索具（不含吊梁）' : '吊具及索具质量'}} / t<input
                required
                type="number"
                step="any"
                min="0"
                v-model="form.rigging" /></label
            >
          </div>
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
            <dt>吊物顶面至吊钩中心的竖向距离{{ load?.sling_height_derived ? "（估算）" : "" }}</dt>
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
          <details v-if="load?.spreader" class="sling-range" open><summary>垂直下索</summary>
            <table><thead><tr><th>吊点</th><th>索长 / m</th><th>名义拉力 / kN</th><th>静力范围 / kN</th></tr></thead>
              <tbody><tr v-for="s in load.spreader.lower" :key="s.index"><th>P{{s.index}}</th>
                <td>{{s.length.toFixed(3)}}</td><td>{{s.force_kn.toFixed(2)}}</td>
                <td>{{s.min_kn.toFixed(2)}}–{{s.max_kn.toFixed(2)}}</td></tr></tbody></table>
          </details>
          <details v-if="load?.slings.length" class="sling-range"><summary>{{load.spreader ? '上索' : '各吊索'}}静力拉力范围</summary>
            <table><thead><tr><th>吊索</th><th>名义拉力 / kN</th><th>静力范围 / kN</th></tr></thead>
              <tbody><tr v-for="s in load.slings" :key="s.index"><th>{{s.name}}</th>
                <td>{{(s.force_t*9.80665).toFixed(2)}}</td>
                <td>{{s.equilibrium_min_kn.toFixed(2)}}–{{s.equilibrium_max_kn.toFixed(2)}}</td></tr></tbody></table>
            <p class="muted">按当前水平姿态、单钩和四个固定吊点求各根索的静力范围。各上限分别取值，实际分载还取决于索长误差和刚度。</p>
          </details>
          <p class="muted" v-for="w in snapshot?.warnings">{{ w }}</p>
        </aside>
      </div>
      <section class="stage">
        <nav v-if="showResult && snapshot">
          <button :class="{ active: tab === 'sheet' }" @click="tab = 'sheet'">
            吊装示意</button
          ><button :class="{ active: tab === 'cad' }" @click="showCad">CAD 核图</button>
          <div class="tools exports" aria-label="导出本次工况" role="group">
            <span class="muted">导出本次工况</span>
            <button
              v-for="fmt in ['svg', 'dxf', 'png']"
              :key="fmt"
              :disabled="!snapshot.svg"
              :title="'导出本次工况 ' + fmt.toUpperCase()"
              @click="save(fmt)"
            >{{ fmt.toUpperCase() }}</button>
            <ReportPreview :report-id="snapshot.id" />
          </div>
        </nav>
        <nav v-else class="stage-title">
          <strong>吊物示意图 · 尺寸 / 质量 / 重心</strong>
          <span class="muted">第 {{ step }} 步</span>
        </nav>
        <div v-if="showResult && snapshot && tab === 'sheet'" class="paper">
          <button v-if="snapshot?.svg" class="sheet-open" aria-label="放大吊装示意图" title="放大吊装示意图" @click="sheetViewer?.open()" v-html="snapshot.svg"></button>
          <p v-else>尚无可显示的工况立面</p>
        </div>
        <Load3D
          v-else-if="!showResult && !geometryIssue"
          :length="+form.length"
          :width="+form.depth"
          :height="+form.loadHeight"
          :cg="cg"
          :sling-height="previewSlingHeight>beamRise ? previewSlingHeight : 0"
          :pins="form.useBeam ? form.pins : undefined"
          :beam-rise="beamRise"
          :inset="+form.lugInset || 0"
          :weight="+form.payload || 0"
        />
        <p v-else-if="!showResult" class="hint single-error" role="alert">{{ geometryIssue }}</p>
        <CadPane v-if="usedCad && showResult && snapshot" v-show="tab === 'cad'" :snapshot="snapshot" />
        <div v-if="!showResult || tab === 'sheet'" class="caption">
          {{ showResult && tab === 'sheet'
            ? '点击图纸放大 · A3 立面 · 现场净空需另行校核'
            : '固定轴测视图 · 虚线连接吊钩与重心 G' }}
        </div>
      </section>
    </div>
    <p :role="noticeError ? 'alert' : 'status'" :class="{'single-error':noticeError}" v-if="notice">{{ notice }}</p>
    <footer>用于专业复核，不作为工程实施依据。</footer>
    <SheetViewer v-if="snapshot?.svg" ref="sheetViewer" :svg="snapshot.svg" />
  </main>
</template>
