import type { Draft } from './host'
import { craneModelKey } from './craneModels'

type Json = Record<string,any>
export const pairings = [[1,2,3,4],[1,3,2,4],[1,4,2,3],[2,3,1,4],[2,4,1,3],[3,4,1,2]]
export function saveProject(editor:Draft) {
  return {format:'liftcalc-project',version:1,editor}
}
function check(ok:unknown): asserts ok {
  if(!ok) throw Error('工程数据不完整，请检查吊点、吊梁及起重机参数。')
}
function vector(a:any,n:number){
  return Array.isArray(a)&&a.length===n&&a.every(x=>x===null||x===''||Number.isFinite(x))
}
function validateDual(t:Json){
  check(vector(t.cg,3)&&vector(t.start,3)&&vector(t.end,3)&&Array.isArray(t.cranes)&&t.cranes.length===2)
  check(t.cranes.every((c:Json)=>c&&vector(c.center,2)))
  check(Array.isArray(t.lugs)&&t.lugs.length===2&&t.lugs.every((p:number[])=>vector(p,2)))
  check(Array.isArray(t.obstacles)&&t.obstacles.every((p:number[])=>vector(p,3)))
  check(['direct','shared','independent'].includes(t.mode))
  if(t.mode!=='direct'){
    check(t.beam?.points?.length===4&&t.beam.points.every((p:number[])=>vector(p,3)))
    check(vector(t.beam.lower_rigging,4))
    if(t.mode==='independent')check(t.bars?.length===2&&t.bars.every(Boolean)&&pairings[t.pairing])
    if(t.mode==='shared')check(t.upper?.length===2&&t.upper.every((p:number[])=>vector(p,2)))
  }
}
function transferDraft(t:Json){
  check(t && Array.isArray(t.cranes))
  const {beam, lugs, ...values}=t
  const draft:Json={...values,mode:'direct',lugs,obstacles:t.obstacles??[],auto_stations:!!t.auto_stations,
    auto_route:!!t.auto_route,plan_clearance:t.plan_clearance??0,gauge:t.gauge??1.435,bottom:t.bottom??null,
    cranes:t.cranes.map((c:Json)=>{
      const {brand,model,...rest}=c
      check(brand&&model)
      return {...rest,modelKey:craneModelKey({brand,model}),config:c.config||'',heading:c.heading??0,
        center:c.center??[null,null],sling_height:c.sling_height??null,radius_limit:c.radius_limit??null}
    })}
  if(beam){
    const {bars,...params}=beam
    draft.beam={center:[0,0],cg:[0,0],length:null,width:null,mass:null,lower_rigging:[0,0,0,0],
      rating:null,rise:1,envelope_radius_mm:null,...params}
    if(bars){
      check(!lugs&&Array.isArray(bars)&&bars.length===2)
      draft.mode='independent'
      draft.lugs=[[null,null],[null,null]]
      draft.bars=bars.map((bar:Json)=>{
        check(vector(bar.pins,2))
        const sign=bar.pins[0]<bar.pins[1]?1:-1
        return {...bar,twin:!!bar.upper_span,upper_span:bar.upper_span||2.6,included_deg:bar.included_deg??60,
          upper_offset:sign*(bar.upper_offset??0),cg_offset:sign*(bar.cg_offset??0),rating:bar.rating??null}
      })
      const ids=bars.flatMap((b:Json)=>[...b.pins].sort())
      draft.pairing=pairings.findIndex(p=>p.join()===ids.join())
    }else{
      draft.mode='shared'
      draft.upper=lugs
      draft.alignUpper=false
      draft.lugs=[[null,null],[null,null]]
    }
  }
  if(t.gear){
    draft.gearExtra={
      lower: draft.beam?.lower_rigging.map((v:number,i:number)=>t.gear['T'+(i+1)]?v:0)??[0,0,0,0],
      upper: draft.cranes.map((c:Json,i:number)=>Object.keys(t.gear).some(id=>id[1]==='AB'[i])?c.rigging:0),
    }
  }
  validateDual(draft)
  return draft
}
export function openProject(source:Json):Partial<Draft>{
  const obj=JSON.parse(JSON.stringify(source))
  if(obj.format==='liftcalc-project' && obj.version!==1)throw Error('不支持该工程版本')
  if(obj.format && !['liftcalc-project','cosco-hoist-1'].includes(obj.format))throw Error('不支持该工程格式')
  if(obj.format && obj.editor){
    const e=obj.editor
    check(!obj.case && ['home','dual','single'].includes(e.mode)&&e.meta&&e.single?.sling)
    if(e.single.review) e.single.review = e.single.review.supports ? {supports:e.single.review.supports} : {}
    if(e.dual){
      e.dual.mode??='direct'
      validateDual(e.dual)
    }
    return e
  }
  const c=obj.format?obj.case:obj
  check(c)
  const meta={project:'',author:'',...c.meta}
  if(c.kind==='rail.transfer')return {mode:'dual',meta,dual:transferDraft(c.transfer)}
  check(c.kind==='crane.capability'&&(!c.mode||c.mode==='single')&&c.crane?.model)
  const l=c.load,b=l?.spreader
  check(l && !c.required_lift_height && (!b||b.points?.length===4))
  return {mode:'single',meta,single:{
    length:l.length_m,depth:l.width_m,loadHeight:l.height_m,payload:c.payload,clearance:c.clearance_m??1,
    cgX:l.cg?.x??0,cgY:l.cg?.y??0,cgZ:l.cg?.z??0,lugInset:l.lug_inset_m??0,
    sling:{datum:l.sling_height_m==null?'estimate':'top',value:l.sling_height_m??null},
    modelKey:craneModelKey(c.crane),config:c.config??'',radius:c.target_radius??'',
    radiusMode:c.target_radius==null?'最大工作幅度':'指定工作幅度',hook:c.hook_mass||'',
    hookChoice:c.hook_mass?'manual':'',rigging:c.rigging??0,limit:c.limit??.9,factor:c.dynamic_factor??1.1,
    ...(c.rear_offset_m===undefined||c.rear_offset_m==='auto'?{}:{rearOffset:c.rear_offset_m??''}),
    review:c.review?.supports ? {supports:c.review.supports} : {},equalLegs:l.equal_legs??false,legLength:l.leg_length_m??'',upperSpan:b?.upper_span_m??'',
    gear:l.gear??{},extraMass:c.rigging??0,
    ...(b?.layout?{beamKind:b.layout.kind,beamCount:b.layout.count??1,beamDirection:b.layout.direction??'x',
       connection:b.layout.connection??'surface',beamLength:b.layout.length_m,beamWidth:b.layout.width_m,
       beamHeight:b.layout.height_m,beamSpacing:b.layout.spacing_m??0,autoSpacing:b.layout.auto_spacing??false,topSpacing:b.layout.upper_spacing_m??b.layout.spacing_m??0,lowerSpan:b.layout.lower_span_m,
       bandA:b.points[0][b.layout.direction==='y'?'y':'x'],bandB:b.points[1][b.layout.direction==='y'?'y':'x']}:{}),
    useBeam:!!b,pins:b?.points??[],beamRise:b?.rise_m??.8,beamMass:b?b.mass_t/(b.layout?.count??1):'',envelopeRadius:b?.envelope_radius_mm??'',
  }}
}
