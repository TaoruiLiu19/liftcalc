<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(
  defineProps<{
    length: number
    width: number
    height: number
    cg?: { x: number; y: number; z: number }
    slingHeight?: number
    inset?: number
    pins?: {x:number; y:number; z:number}[]
    beamRise?: number
    joins?: {x:number;y:number;z:number}[]
    bars?: {x:number;y:number}[][]
    smallBar?: boolean
    frame?: boolean
    basket?: boolean
    equal?: boolean
    upper?: {x:number;y:number}[]
    weight?: number
  }>(),
  { cg: () => ({ x: 0, y: 0, z: 0 }), slingHeight: 3.2, inset: 0, weight: 0 },
)

const yaw = 34 * Math.PI / 180
const pitch = 21 * Math.PI / 180

const VIEW_W = 720
const VIEW_H = 430

function project(x: number, y: number, z: number): [number, number] {
  const cy = Math.cos(yaw)
  const sy = Math.sin(yaw)
  const cp = Math.cos(pitch)
  const sp = Math.sin(pitch)
  const u = x * cy - y * sy
  const depth = x * sy + y * cy
  return [u, z * cp + depth * sp]
}

const model = computed(() => {
  const L = props.length
  const B = props.width
  const H = props.height
  const hx = L / 2
  const hy = B / 2
  const hz = H / 2
  const inset = props.inset
  const apex = { x: props.equal?0:props.cg.x, y: props.equal?0:props.cg.y, z: hz + props.slingHeight }
  const lugs = props.pins ?? [
    { x: hx - inset, y: hy - inset, z: hz },
    { x: -(hx - inset), y: hy - inset, z: hz },
    { x: hx - inset, y: -(hy - inset), z: hz },
    { x: -(hx - inset), y: -(hy - inset), z: hz },
  ]
  const corners = [-hx, hx].flatMap((x) => [-hy, hy].flatMap((y) => [-hz, hz].map((z) => ({ x, y, z }))))
  const axis = Math.max(hx, hy) * 1.85 + 0.3
  const axisZ = Math.max(apex.z,hz+(props.beamRise || 0)) + 0.9

  const atBeam=(p:{x:number;y:number})=>({...p,z:hz+(props.beamRise||0)})
  const pts = [...(props.joins??[]),...(props.bars??[]).flat().map(atBeam),...(props.upper??[]).map(atBeam),...lugs, ...lugs.map((p) => ({ ...p, z: axisZ })), ...corners, { x: axis, y: 0, z: 0 }, { x: 0, y: axis, z: 0 }, { x: 0, y: 0, z: axisZ }]
  const projected = pts.map((p) => project(p.x, p.y, p.z))
  const us = projected.map((p) => p[0])
  const vs = projected.map((p) => p[1])
  const spanU = Math.max(...us) - Math.min(...us) || 1
  const spanV = Math.max(...vs) - Math.min(...vs) || 1
  const scale = Math.min(560 / spanU, 300 / spanV)
  const ox = VIEW_W / 2 - ((Math.min(...us) + Math.max(...us)) / 2) * scale
  const oy = 235 + ((Math.min(...vs) + Math.max(...vs)) / 2) * scale

  const at = (p: { x: number; y: number; z: number }) => {
    const [u, v] = project(p.x, p.y, p.z)
    return { x: ox + u * scale, y: oy - v * scale }
  }

  const c = (sx: number, sy: number, sz: number) => at({ x: sx * hx, y: sy * hy, z: sz * hz })
  const box = {
    bottom: [c(-1, -1, -1), c(1, -1, -1), c(1, 1, -1), c(-1, 1, -1)],
    top: [c(-1, -1, 1), c(1, -1, 1), c(1, 1, 1), c(-1, 1, 1)],
  }
  const edges: { a: { x: number; y: number }; b: { x: number; y: number }; hidden: boolean }[] = []
  const pair = (a: { x: number; y: number }, b: { x: number; y: number }, hidden = false) =>
    edges.push({ a, b, hidden })
  for (let i = 0; i < 4; i += 1) {
    pair(box.bottom[i], box.bottom[(i + 1) % 4])
    pair(box.top[i], box.top[(i + 1) % 4])
    pair(box.bottom[i], box.top[i], i === 0)
  }

  const origin = at({ x: 0, y: 0, z: 0 })
  const cg = at({ x: props.cg.x, y: props.cg.y, z: props.cg.z })
  const hook = at(apex)
  const beams=props.bars?.map(line=>line.map((p,i)=>{
    const q=at({...p,z:i<2?hz+(props.beamRise||0):(props.joins?.[0].z??hz)})
    return q.x+','+q.y
  }).join(' '))??[]
  const frameTop=lugs.map(p=>at(atBeam(p)))
  const bands = props.basket?[0,1].map(i=>[lugs[i],{...lugs[i],z:-hz},{...lugs[i+2],z:-hz},lugs[i+2]].map(p=>{const q=at(p);return q.x+','+q.y}).join(' ')):[]
  const slings = lugs.map((lug,i) => ({
    a:hook, b:at(props.joins?.[i]??atBeam(lug)), lug:at(lug),
    angle: Math.atan2(lug.y-props.cg.y,lug.x-props.cg.x),
  }))
  // At a projected intersection compare actual depth on both legs. Only
  // interrupt the farther stroke, leaving both physical end points intact.
  const lowerDashes = slings.map((s,i)=>{
    if(!props.joins || !beams.length)return
    const depth=(p:{x:number;y:number})=>p.x*Math.sin(yaw)+p.y*Math.cos(yaw)
    const atDepth=(n:number,t:number)=>depth(props.joins![n])*(1-t)+depth(lugs[n])*t
    const dx=s.lug.x-s.b.x, dy=s.lug.y-s.b.y, length=Math.hypot(dx,dy)
    const gaps:number[]=[]
    slings.forEach((q,j)=>{
      const ux=q.lug.x-q.b.x, uy=q.lug.y-q.b.y, det=dx*uy-dy*ux
      if(Math.abs(det)<1e-6)return
      const x=q.b.x-s.b.x,y=q.b.y-s.b.y
      const t=(x*uy-y*ux)/det, u=(x*dy-y*dx)/det
      if(t>0&&t<1&&u>0&&u<1&&atDepth(i,t)>atDepth(j,u)+1e-6)gaps.push(t*length)
    })
    if(!gaps.length)return
    const dash:number[]=[]
    let end=0
    for(const pos of gaps.sort((a,b)=>a-b)){
      const radius=Math.min(6,pos/2,(length-pos)/2)
      if(pos-radius<end)continue
      dash.push(pos-radius-end,2*radius)
      end=pos+radius
    }
    return [...dash,length,0].join(' ')
  })
  const upperLegs = props.upper?.map(q=>({a:hook,b:at({...q,z:hz+(props.beamRise||0)})})) ?? slings
  const topRing=frameTop.map((p,i)=>({p,a:slings[i].angle})).sort((a,b)=>a.a-b.a).map(({p})=>p.x+','+p.y).join(' ')
  const ring = [...slings].sort((a,b)=>a.angle-b.angle).map(s=>s.b)
  const beam = ring.map(b=>`${b.x},${b.y}`).join(' ')
  const axes = [
    { a: origin, b: at({ x: axis, y: 0, z: 0 }), label: 'x（长度，远离起重机）', tag: 'x', dx: 6, dy: 4, anchor: 'start' },
    { a: origin, b: at({ x: 0, y: axis, z: 0 }), label: `y（宽度 B=${B.toFixed(2)} m）`, tag: 'y', dx: -6, dy: -6, anchor: 'end' },
    { a: origin, b: at({ x: 0, y: 0, z: axisZ }), label: 'z（竖向）', tag: 'z', dx: 6, dy: 4, anchor: 'start' },
  ]

  const mid = (a: { x: number; y: number }, b: { x: number; y: number }) => ({
    x: (a.x + b.x) / 2,
    y: (a.y + b.y) / 2,
  })
  const labels = [
    { p: mid(box.bottom[0], box.bottom[1]), text: `L=${L.toFixed(2)} m`, dx: 0, dy: 26, anchor: 'middle' },
    { p: mid(box.top[3], box.bottom[3]), text: `H=${H.toFixed(2)} m`, dx: props.pins ? -36 : -14, dy: 4, anchor: 'end' },
  ]

  // 在屏幕坐标内给编号留位，避开吊物、梁、索及已放置的编号。
  const strokes = [...edges, ...axes, ...upperLegs, {a:hook,b:cg},
    ...slings.map(s=>({a:s.b,b:s.lug})), ...ring.map((a,i)=>({a,b:ring[(i+1)%ring.length]}))]
  const pinLabels: {x:number; y:number}[] = []
  if (props.pins) for (const {lug} of slings) {
    const candidates = [17,24,32,42].flatMap(r=>[0,8,2,6,-2,-6,4,1,7,-1,-7,3,5,-3,-5].map(n=>({
      x:lug.x+r*Math.cos(n*Math.PI/8), y:lug.y+r*Math.sin(n*Math.PI/8),
    })))
    const position = candidates.find(({x,y})=>{
      if (pinLabels.some(p=>Math.abs(p.x-x)<23 && Math.abs(p.y-y)<16)) return false
      if (Math.abs(cg.x-x)<36 && Math.abs(cg.y-y)<20) return false
      return strokes.every(({a,b})=>{
        const dx=b.x-a.x, dy=b.y-a.y
        const t=Math.max(0,Math.min(1,((x-a.x)*dx+(y-a.y)*dy)/(dx*dx+dy*dy || 1)))
        return Math.hypot(x-a.x-t*dx,y-a.y-t*dy)>10
      })
    })
    pinLabels.push(position ?? candidates[0])
  }
  return { lowerDashes,topRing,frameTop,beams,bands,box, edges, axes, slings, upperLegs, beam, pinLabels, hook, cg, origin, labels, scale, L, B, H, hx, hy, hz }
})
</script>

<template>
  <div class="load3d">
    <svg
      :viewBox="`0 0 ${VIEW_W} ${VIEW_H}`"
      class="load3d-svg"
      role="img"
      aria-label="吊物三维示意：长方体、坐标轴与重心"
    >
      <defs>
        <marker id="axis-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse">
          <path d="M 0 0 L 10 5 L 0 10 z" fill="currentColor" />
        </marker>
      </defs>
      <g class="axis" v-for="axis in model.axes" :key="axis.tag">
        <line :x1="axis.a.x" :y1="axis.a.y" :x2="axis.b.x" :y2="axis.b.y" marker-end="url(#axis-arrow)" />
        <text :x="axis.b.x + axis.dx" :y="axis.b.y + axis.dy" :text-anchor="axis.anchor">{{ axis.label }}</text>
      </g>
      <g class="box">
        <line
          v-for="(edge, index) in model.edges"
          :key="index"
          :x1="edge.a.x"
          :y1="edge.a.y"
          :x2="edge.b.x"
          :y2="edge.b.y"
          :class="{ hidden: edge.hidden }"
        />
      </g>
      <line v-if="slingHeight>0 && !equal" class="plumb" :x1="model.hook.x" :y1="model.hook.y" :x2="model.cg.x" :y2="model.cg.y" />
      <g v-if="pins" class="sling">
        <line v-for="(s,i) in model.slings" :key="'beamPost'+i"
          :x1="s.b.x" :y1="s.b.y" :x2="s.b.x" :y2="s.b.y-(model.slings[0].b.y-(model.frameTop[0]?.y??model.slings[0].b.y))"
          v-show="frame||(!model.beams.length&&upper?.length===4)" style="stroke:#348ba6;stroke-width:3"/>
        <line v-if="upper?.length===2&&!model.beams.length" :x1="model.upperLegs[0].b.x" :y1="model.upperLegs[0].b.y" :x2="model.upperLegs[1].b.x" :y2="model.upperLegs[1].b.y" style="stroke:#348ba6;stroke-width:5" />
        <polyline v-for="(line,i) in model.bands" :key="'b'+i" :points="line" style="stroke:#a52526;stroke-width:6;fill:none"/>
        <polygon v-for="(line,i) in model.beams" :key="'l'+i" :points="line" :fill="smallBar?'#ffdc72':'#a9d4d1'" :stroke="smallBar?'#996a0e':'#006157'" stroke-width="1.8"/>
        <polygon v-if="frame" :points="model.topRing" fill="none" stroke="#006157" stroke-width="2"/>
        <line v-for="(p,i) in model.frameTop" v-show="frame" :key="'link'+i" :x1="p.x" :y1="p.y" :x2="model.upperLegs[i]?.b.x" :y2="model.upperLegs[i]?.b.y" style="stroke:#006157;stroke-width:2"/>
        <polygon v-if="frame" :points="model.beam" fill="none" stroke="#006157" stroke-width="2"/>
        <polygon v-if="!model.beams.length" :points="model.beam" fill="none" stroke="#348ba6" stroke-width="5" stroke-linejoin="round" />
        <g v-for="(s,i) in model.slings" :key="i">
          <line :x1="s.b.x" :y1="s.b.y" :x2="s.lug.x" :y2="s.lug.y" :stroke-dasharray="model.lowerDashes[i]" />
          <circle v-if="model.beams.length" :cx="s.b.x" :cy="s.b.y" r="3" class="load-pin"/>
          <circle :cx="s.lug.x" :cy="s.lug.y" r="3.5" class="load-pin"/>
        </g>
      </g>
      <g v-if="slingHeight>0" class="sling">
        <line v-for="(sling, index) in model.upperLegs" :key="index" :x1="sling.a.x" :y1="sling.a.y" :x2="sling.b.x" :y2="sling.b.y" />
        <circle v-for="(sling, index) in model.upperLegs" :key="`lug-${index}`" :cx="sling.b.x" :cy="sling.b.y"
          :r="pins ? 4 : 3.5" :class="{ 'load-pin': !pins }" />
        <circle :cx="model.hook.x" :cy="model.hook.y" r="7" class="hook" />
        <text :x="model.hook.x - 12" :y="model.hook.y + 2" text-anchor="end" class="hook-label">吊钩</text>
      </g>
      <g class="dims">
        <text v-for="(label, index) in model.labels" :key="index" :x="label.p.x + label.dx" :y="label.p.y + label.dy" :text-anchor="label.anchor">
          {{ label.text }}
        </text>
      </g>
      <g class="sling">
        <text v-for="(p,i) in model.pinLabels" :key="i" :x="p.x" :y="p.y+4"
          text-anchor="middle" class="hook-label pin-tag">P{{i+1}}</text>
      </g>
      <g class="cg">
        <line :x1="model.origin.x" :y1="model.origin.y" :x2="model.cg.x" :y2="model.cg.y" stroke-dasharray="5 4" />
        <circle :cx="model.cg.x" :cy="model.cg.y" r="9" class="cg-circle" />
        <path class="cg-fill" :d="`M ${model.cg.x} ${model.cg.y} L ${model.cg.x - 9} ${model.cg.y} A 9 9 0 0 0 ${model.cg.x} ${model.cg.y - 9} Z`" />
        <path class="cg-fill" :d="`M ${model.cg.x} ${model.cg.y} L ${model.cg.x + 9} ${model.cg.y} A 9 9 0 0 0 ${model.cg.x} ${model.cg.y + 9} Z`" />
        <line :x1="model.cg.x - 12" :y1="model.cg.y" :x2="model.cg.x + 12" :y2="model.cg.y" class="cg-cross" />
        <line :x1="model.cg.x" :y1="model.cg.y - 12" :x2="model.cg.x" :y2="model.cg.y + 12" class="cg-cross" />
        <text :x="model.cg.x + 12" :y="model.cg.y + 4" class="cg-tag">G</text>
      </g>
    </svg>
    <div class="load3d-foot">
      <span>{{ model.L.toFixed(2) }} × {{ model.B.toFixed(2) }} × {{ model.H.toFixed(2) }} m</span>
      <span>{{ weight ? weight.toFixed(2) + ' t' : '—' }}</span>
      <span class="muted">重心相对形心 ({{ props.cg.x.toFixed(2) }}, {{ props.cg.y.toFixed(2) }}, {{ props.cg.z.toFixed(2) }}) m</span>
    </div>
  </div>
</template>
