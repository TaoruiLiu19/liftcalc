<script setup lang="ts">
import { computed, onBeforeUnmount, onDeactivated, ref, watch } from 'vue'
const props=defineProps<{
  length:number; width:number; points:number[][]; pick:number
  beam?:{corners:number[][];hooks:number[][]}
  gauge:number; site?:boolean; preview?:boolean; criticalProgress?:number; provisional?:boolean; cranes:{center:number[]; footprint_length:number; footprint_width:number; heading:number}[]; poses:number[][]; obstacles:number[][]; focus?:number
}>()
const emit=defineEmits<{place:[x:number,y:number]}>()
const hover=ref<number[]>()
const W=600,H=316
function outline(p:number[],length=props.length,width=props.width){
  const a=p[2]*Math.PI/180,c=Math.cos(a),s=Math.sin(a)
  return [[-1,-1],[1,-1],[1,1],[-1,1]].map(([u,v])=>{
    const x=u*length/2,y=v*width/2
    return [p[0]+x*c-y*s,p[1]+x*s+y*c]
  })
}
const bodies=computed(()=>props.site?props.poses.map(p=>outline(p)):[outline([0,0,0])])
const progress=ref(0), playing=ref(false)
let timer:ReturnType<typeof setInterval> | undefined
function stop(){
  clearInterval(timer)
  playing.value=false
}
function seek(at:number){
  stop()
  progress.value=Math.max(0,Math.min(1,at))
}
defineExpose({seek})
function play(){
  if(playing.value){stop();return}
  if(progress.value>=1)progress.value=0
  playing.value=true
  timer=setInterval(()=>{
    progress.value=Math.min(1,progress.value+.05/(3*(props.poses.length-1)))
    if(progress.value>=1)stop()
  },50)
}
watch(()=>props.poses,()=>{stop();progress.value=0},{deep:true})
onBeforeUnmount(stop)
onDeactivated(stop)
function positionAt(at:number){
  const n=props.poses.length-1,t=at*n,i=Math.min(n-1,Math.floor(t))
  return props.poses[i].map((v,k)=>v+(t-i)*(props.poses[i+1][k]-v))
}
const position=computed(()=>positionAt(progress.value))
const frames=computed(()=>{
  const end=props.poses.length-1
  return [...new Set([0,end])]
})
function atPose([cx,cy,yaw]:number[], [u,v]:number[]){
  const a=yaw*Math.PI/180
  return [cx+u*Math.cos(a)-v*Math.sin(a),cy+u*Math.sin(a)+v*Math.cos(a)]
}
const lugAt=(p:number[], i:number)=>atPose(p,props.beam?.hooks[i] ?? props.points[i])
const polygons=(p:number[][])=>p.length>4?[p.slice(0,4),p.slice(4)]:[p]
const beamAt=(p:number[])=>props.beam?.corners.map(v=>atPose(p,v)) ?? []
const hookPaths=computed(()=>{
  if(!props.preview) return []
  const intervals=(props.poses.length-1)*12
  const samples=Array.from({length:intervals+1},(_,i)=>positionAt(i/intervals))
  return props.cranes.map((_,i)=>samples.map(p=>lugAt(p,i)))
})
const hooks=computed(()=>props.cranes.map((crane,i)=>{
  const [x,y]=lugAt(position.value,i)
  const dx=x-crane.center[0],dy=y-crane.center[1]
  return {x,y,radius:Math.hypot(dx,dy),azimuth:Math.atan2(dy,dx)*180/Math.PI}
}))
const rails=computed(()=>{
  if(!props.site) return []
  const [cx,cy,deg]=props.poses[props.poses.length-1], a=deg*Math.PI/180
  return [-1,1].map(side=>[-1,1].map(end=>{
    const u=end*props.length*.72,v=side*props.gauge/2
    return [cx+u*Math.cos(a)-v*Math.sin(a),cy+u*Math.sin(a)+v*Math.cos(a)]
  }))
})
const footprints=computed(()=>props.site?props.cranes.map(c=>outline([...c.center,c.heading],c.footprint_length,c.footprint_width)):[])
const disks=computed(()=>props.site?props.obstacles.map((o,i)=>({p:o,r:o[2],label:'障碍物 '+(i+1)})):[])
const frame=computed(()=>{
  const pts=[[0,0],...bodies.value.flat(),...footprints.value.flat(),...rails.value.flat(),...disks.value.flatMap(d=>[[d.p[0]-d.r,d.p[1]-d.r],[+d.p[0]+d.r,+d.p[1]+d.r]])]
  if (props.beam) pts.push(...(props.site?props.poses.flatMap(beamAt):props.beam.corners))
  const xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1])
  const x0=Math.min(...xs),x1=Math.max(...xs),y0=Math.min(...ys),y1=Math.max(...ys)
  const k=Math.min((W-130)/Math.max(.001,x1-x0),(H-96)/Math.max(.001,y1-y0))
  return {k,ox:W/2-k*(x1+x0)/2,oy:H/2+k*(y1+y0)/2}
})
const X=(x:number)=>frame.value.ox+x*frame.value.k
const Y=(y:number)=>frame.value.oy-y*frame.value.k
const poly=(ps:number[][])=>ps.map(p=>X(p[0])+','+Y(p[1])).join(' ')
const tick=computed(()=>{
  const raw=62/frame.value.k,unit=10**Math.floor(Math.log10(raw))
  return ([1,2,5,10].find(n=>n*unit>=raw)??10)*unit
})
function marks(max:number,offset:number,sign:number){
  const gap=tick.value*frame.value.k, start=Math.ceil((26-offset)/gap), end=Math.floor((max-26-offset)/gap)
  return Array.from({length:Math.max(0,end-start+1)},(_,i)=>({px:offset+(start+i)*gap,n:Number(((start+i)*tick.value*sign).toPrecision(5))}))
}
const xt=computed(()=>marks(W,frame.value.ox,1)),yt=computed(()=>marks(H,frame.value.oy,-1))
function locate(e:PointerEvent|MouseEvent){
  const matrix=(e.currentTarget as SVGSVGElement).getScreenCTM()
  if(!matrix) return
  const p=new DOMPoint(e.clientX,e.clientY).matrixTransform(matrix.inverse())
  const x=(p.x-frame.value.ox)/frame.value.k,y=(frame.value.oy-p.y)/frame.value.k
  if(Math.abs(x)>props.length/2 || Math.abs(y)>props.width/2) return
  return [Number(x.toFixed(3)),Number(y.toFixed(3))]
}
</script>
<template>
<figure><figcaption><b>{{site?'场地平面图':'吊物顶面'}}</b><span>{{site?'场地坐标':'局部坐标'}} · m</span></figcaption>
<div v-if="preview" class="playback"><button type="button" @click="play">{{playing?'暂停':'慢速预演'}}</button>
<button v-if="criticalProgress!==undefined" type="button" @click="seek(criticalProgress)">定位最小净距下界区间</button>
<label title="各轨迹段在进度轴上等分">轨迹进度 <input aria-label="轨迹进度（各段等分）" type="range" min="0" max="1" step=".001" v-model.number="progress" @input="stop"></label>
<span>{{(progress*100).toFixed(2)}}% · 纵轴 {{position[2].toFixed(1)}}°</span></div>
<svg viewBox="0 0 600 316" :class="{pick:!site}" :aria-label="site?'场地坐标图':'点选吊点与重心的局部坐标图'" @pointermove="!site && (hover=locate($event))" @pointerleave="hover=undefined" @click="e=>{const p=locate(e);if(!site && p)emit('place',p[0],p[1])}">
  <g class="grid"><path v-for="t in xt" :key="'x'+t.n" :d="'M'+t.px+' 18v280'"/><path v-for="t in yt" :key="'y'+t.n" :d="'M20 '+t.px+'h560'"/></g>
  <g v-if="site" class="rails"><polyline v-for="(rail,i) in rails" :key="i" :points="poly(rail)"/></g>
  <polygon v-for="i in (site?frames:[0])" :key="i" :points="poly(bodies[i])" :class="['body',{end:i>0}]"/>
  <g v-if="preview" class="paths">
    <polyline v-for="(path,i) in hookPaths" :key="i" :class="i===0?'path-a':'path-b'" :points="poly(path)"/>
    <polyline class="travel" :points="poly(poses)"/>
  </g>
  <polygon v-if="preview" class="moving" :points="poly(outline(position))"/>
  <g v-if="beam" stroke="#087e87" stroke-width="1.8" fill="#209b981f">
    <polygon v-for="(p,i) in (!site?polygons(beam.corners):preview?polygons(beamAt(position)):frames.flatMap(i=>polygons(beamAt(poses[i]))))"
      :key="i" :points="poly(p)"/>
    <g v-if="!site" v-for="(p,i) in beam.hooks" :key="'u'+i" :transform="'translate('+X(p[0])+','+Y(p[1])+')'">
      <circle r="7"/><text y="24" text-anchor="middle" stroke="none" fill="#087e87">U{{'AB'[i]}}</text>
    </g>
  </g>
  <g v-if="beam && preview" fill="#ae2020">
    <circle v-for="(p,i) in points.slice(0,4)" :key="i" :cx="X(atPose(position,p)[0])" :cy="Y(atPose(position,p)[1])" r="2.5"/>
  </g>
  <g class="axis"><path :d="'M18 '+Y(0)+'H582l-6 -3m6 3-6 3'"/><path :d="'M'+X(0)+' 299V15l-3 6m3 -6 3 6'"/></g>
  <g class="ticks"><text v-for="t in xt.filter(t=>t.n!==0)" :key="t.n" :x="t.px" y="308" text-anchor="middle">{{t.n}}</text><text v-for="t in yt.filter(t=>t.n!==0)" :key="t.n" x="4" :y="t.px+4">{{t.n}}</text>
  <text :x="X(0)+7" :y="Y(0)+15">O</text><text x="568" :y="Y(0)-8">+X</text><text :x="X(0)+7" y="20">+Y</text></g>
  <template v-if="!site">
    <polyline :points="poly(beam?.hooks ?? points.slice(0,2))" class="ab"/>
    <g v-for="(p,i) in points" :key="i" :transform="'translate('+X(p[0])+','+Y(p[1])+')'" :class="['marker',{cg:i===points.length-1}]">
      <circle v-if="i===pick" r="11" fill="none" stroke="currentColor"/><circle r="5" fill="currentColor"/><text x="7" y="-9">{{i===points.length-1?'G':beam?'P'+(i+1):'AB'[i]}}</text>
    </g>
  </template>
  <template v-else><g v-for="(box,i) in footprints" :key="'crane'+i" :class="['crane-box',{focus:i===focus,provisional}]">
    <polygon :points="poly(box)"/><text :x="X(cranes[i].center[0])+3" :y="Y(cranes[i].center[1])-3">{{'AB'[i]}} 机</text></g>
    <g v-for="(d,i) in disks" :key="i" class="disk">
    <circle :cx="X(d.p[0])" :cy="Y(d.p[1])" :r="Math.max(0,d.r*frame.k)"/><text :x="X(d.p[0])+4" :y="Y(d.p[1])-4">{{d.label}}</text></g>
    <g v-if="preview" class="booms"><g v-for="(hook,i) in hooks" :key="i">
      <line :x1="X(cranes[i].center[0])" :y1="Y(cranes[i].center[1])" :x2="X(hook.x)" :y2="Y(hook.y)"/>
      <circle :cx="X(hook.x)" :cy="Y(hook.y)" r="3"/></g></g>
    <text v-for="i in frames" :key="i" class="endpoint" :x="X(poses[i][0])+7"
          :y="Y(poses[i][1])+(i===0?18:-9)">P{{i}} {{i===0?'起吊':'落位'}}</text>
  </template>
</svg>
<template v-if="preview"><div class="path-key"><span class="travel">吊物形心轨迹</span><span class="path-a">{{beam?'吊钩 UA':'吊点 A'}} 轨迹</span><span class="path-b">{{beam?'吊钩 UB':'吊点 B'}} 轨迹</span></div>
<p>{{hooks.map((h,i)=>'AB'[i]+' 机　工作幅度 '+h.radius.toFixed(2)+' m　吊钩方位角 '+h.azimuth.toFixed(1)+'°').join('　｜　')}}。方位角从场地 +X 轴量取，逆时针为正。</p></template>
<p v-if="site && provisional">虚线矩形为预排站位，规划后显示选定位置。</p>
<p v-else>{{site?'P0 起吊，末点落位；矩形表示起重机占地包络，圆表示障碍物禁入区。':hover?'X '+hover[0].toFixed(3)+' m　 Y '+hover[1].toFixed(3)+' m':'原点 O 在吊物形心，+X 沿吊物长度，+Y 沿吊物宽度。'}}</p></figure>
</template>
<style scoped>
figure{--route:#006157;--path-a:#2650a6;--path-b:#a44a0e;margin:0;border:1px solid var(--line);border-radius:12px;overflow:hidden;background:var(--plot)}
:root[data-theme=dark] figure{--route:#78d9c6;--path-a:#9bbdff;--path-b:#ffc28d}
figcaption{padding:12px 16px;display:flex;align-items:center;justify-content:space-between;border-bottom:1px solid var(--line)}
figcaption span,p{font-size:12px;color:var(--quiet)}p{padding:6px 14px;margin:0;border-top:1px solid var(--line)}
svg{display:block;width:100%;height:auto}.pick{cursor:crosshair}
.grid path{stroke:var(--line);stroke-width:.7}.axis path{stroke:var(--quiet);stroke-width:1.1;fill:none}
text{font:13px 'Microsoft YaHei UI',sans-serif;fill:var(--ink)}.ticks text{font-size:11px;fill:var(--quiet)}
.playback{display:flex;align-items:center;gap:8px;padding:8px 12px;flex-wrap:wrap}.playback label{display:flex;align-items:center;gap:6px;flex:1}.playback input{flex:1;min-width:60px}.playback span{font-size:12px}.moving{fill:var(--wash);stroke:var(--accent);stroke-width:3}.rails polyline{stroke:var(--quiet);stroke-width:1.4;fill:none}.body{fill:var(--wash);stroke:var(--accent);stroke-width:1.5}.end{stroke-dasharray:5 4;fill:none}
.paths polyline{fill:none;stroke:currentColor;stroke-linejoin:round}.paths .travel{stroke-width:2.8}.paths .path-a,.paths .path-b{stroke-width:1.7}.paths .path-a{stroke-dasharray:7 4}.paths .path-b{stroke-dasharray:2 4}
.travel{color:var(--route)}.path-a{color:var(--path-a)}.path-b{color:var(--path-b)}.endpoint{font-weight:700;paint-order:stroke;stroke:var(--plot);stroke-width:4}
.path-key{display:flex;gap:7px 16px;flex-wrap:wrap;padding:4px 14px 9px;font-size:12px}.path-key span::before{display:inline-block;vertical-align:middle;width:17px;margin-right:5px;border-top:2px solid currentColor;content:''}.path-key .path-a::before{border-top-style:dashed}.path-key .path-b::before{border-top-style:dotted}
.ab{stroke:var(--accent);stroke-dasharray:5 3;fill:none}.marker{color:var(--accent)}.cg{color:var(--warm)}
.marker text{fill:currentColor;font-weight:700}.disk circle{stroke:var(--quiet);fill:none}.crane-box polygon{fill:var(--wash);stroke:var(--ink);stroke-width:1.6}.focus polygon{stroke:var(--accent);stroke-width:2;fill:var(--wash)}
.provisional polygon{stroke-dasharray:5 3}.booms line{stroke:var(--warm);stroke-width:2}.booms circle{fill:var(--warm)}
</style>
