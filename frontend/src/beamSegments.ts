// All heights are vertical projections, in m. Actual equilibrium is checked
// by the joint solver; these functions only resolve geometry for the editor.
type XY = {x:number; y:number}
type Point = XY & {z:number}
export type Segment = 'lower'|'upper'
export type LowerMode = 'rise'|'gap'|'length'|'estimate'
export type UpperMode = 'total'|'gap'|'length'|'estimate'

// Symmetric attachments about the hook axis. Keep both stations on the beam.
export function attachmentSpan(points:XY[],origin:XY,cross:boolean,length:number) {
  const axis=cross?'y':'x'
  if(points.length!==4)return 0
  return Math.min(length,points.reduce((sum,p)=>sum+Math.abs(p[axis]-origin[axis]),0)/2)
}

// Smallest centred rectangle covering all lower attachments, rounded outwards.
export function frameSize(points:XY[],origin:XY,cross:boolean) {
  const cover=(k:keyof XY)=>Math.ceil(2000*Math.max(0,...points.map(p=>Math.abs(p[k]-origin[k])))-1e-9)/1000
  return {length:cover(cross?'y':'x'),width:cover(cross?'x':'y')}
}

export function run(a:XY,b:XY) {
  return Math.hypot(a.x-b.x,a.y-b.y)
}

export function vertical(length:number,horizontal:number) {
  if (!(length>horizontal)) return 0
  return Math.sqrt((length-horizontal)*(length+horizontal))
}

// A common pin with two legs: keep each leg within 30 degrees of vertical.
// Rounding UP avoids failing the angle limit after conversion to mm.
export function estimateGap(pins:Point[],holes:XY[],top:number) {
  return Math.ceil(1000*Math.max(0,...pins.map((p,i)=>
    Math.sqrt(3)*run(p,holes[i])-(top-p.z))))/1000
}

export function lowerGeometry(pins:Point[],holes:Point[],size:XY,cargoTop:number,radiusMM:number) {
  const rows=pins.map((p,i)=>{
    const q=holes[i]
    const dz=q.z-p.z
    const horizontal=run(p,q)
    const length=Math.hypot(horizontal,dz)
    // Same centreline check as the static solver at the side and top edge.
    const gap=(key:'x'|'y')=>{
      const atTop=p[key]+(q[key]-p[key])*(cargoTop-p.z)/dz
      return Math.min(Math.abs(p[key]),Math.sign(p[key])*atTop)-size[key]/2
    }
    const clearance=p.z<cargoTop ? 1000*Math.max(gap('x'),gap('y'))-radiusMM : null
    return {id:'T'+(i+1),length,angle:Math.atan2(horizontal,dz)*180/Math.PI,clearance}
  })
  return rows
}

export function upperGeometry(points:XY[],origin:XY,rise:number) {
  return points.map((p,i)=>{
    const horizontal=run(p,origin)
    return {id:'U'+(i+1),length:Math.hypot(horizontal,rise),angle:Math.atan2(horizontal,rise)*180/Math.PI}
  })
}

// Two equal, freely suspended beams. In a symmetric layout let t be the
// transverse run per unit rise of a lower line. The same equilibrium as
// symmetric_spacings in beam_layout.py gives b = d - t*l, a = b - c*t,
// t*u = r*a. This parametrization also handles known sling lengths.
export function projectedSpacings(s:{
  d:number; h:number; r:number; pinDepth:number
  lowerRun:number; lowerMode:LowerMode; lowerValue:number
  upperRun:number; upperMode:UpperMode; upperValue:number
}) {
  const {d,h,r,pinDepth}=s
  if(!(d>0&&h>0&&r>=1))return {a:0,b:0}
  const c=2*h/(1+r)
  const lowerPlaneLength=vertical(s.lowerValue,s.lowerRun)
  let lo=0,hi=d/c,a=0,b=0
  for(let i=0;i<64;i++){
    const t=(lo+hi)/2
    const l=s.lowerMode==='length'?lowerPlaneLength/Math.hypot(1,t)
      : Math.max(0,s.lowerValue+pinDepth-(s.lowerMode==='rise'?h:0))
    b=d-t*l
    a=b-c*t
    const run=Math.hypot(s.upperRun,a)
    const u=s.upperMode==='length'?vertical(s.upperValue,run)
      :s.upperMode==='estimate'?Math.sqrt(3)*run
      :s.upperMode==='total'?s.upperValue-(l-pinDepth+h):s.upperValue
    if(t*Math.max(0,u)<r*a)lo=t
    else hi=t
  }
  return {a,b}
}
