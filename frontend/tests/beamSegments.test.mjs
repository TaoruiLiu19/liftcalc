import test from 'node:test'
import assert from 'node:assert/strict'
import {attachmentSpan,frameSize,estimateGap, lowerGeometry, projectedSpacings, upperGeometry, vertical} from '../src/beamSegments.ts'

const close=(x,y)=>assert.ok(Math.abs(x-y)<1e-8, x+' vs '+y)

test('frame follows each local axis about CG and rounds outwards',()=>{
  const pins=[{x:2.2502,y:1.7},{x:-2,y:1.7},{x:2.2502,y:-1.7},{x:-2,y:-1.7}]
  const cg={x:.1,y:-.05}
  assert.deepEqual(frameSize(pins,cg,false),{length:4.301,width:3.5})
  assert.deepEqual(frameSize(pins,cg,true),{length:3.5,width:4.301})
  close(attachmentSpan(pins,cg,false,6),4.2502)
  close(attachmentSpan(pins,cg,true,5),3.4)
  close(attachmentSpan(pins,cg,false,4),4)
})

test('one gap gives different lower lengths on top and side',()=>{
  const pins=[{x:1,y:1,z:1.25},{x:1,y:1.65,z:0}]
  const rows=lowerGeometry(pins,pins.map(p=>({...p,z:1.25+.8})),{x:6,y:3},1.25,0)
  close(rows[0].length,.8)
  close(rows[1].length,2.05)
})

test('T1 controls elevation, not the other leg lengths',()=>{
  const points=[{x:2,y:1.2,z:1},{x:2,y:-1.5,z:1}]
  const holes=points.map(()=>({x:2,y:0,z:1+vertical(3,1.2)}))
  const rows=lowerGeometry(points,holes,{x:6,y:3},1,0)
  close(rows[0].length,3)
  assert.ok(rows[1].length>3)
  close(estimateGap(points,holes,1),2.599)
  assert.equal(vertical(1.2,1.2),0)
  close(upperGeometry([{x:1.8,y:0}],{x:0,y:0},vertical(4,1.8))[0].length,4)
})

test('side attachment also checked at top edge',()=>{
  const [row]=lowerGeometry([{x:2,y:1.7,z:0}],[{x:2,y:0,z:3}],{x:6,y:3},1,20)
  assert.ok(row.clearance<0)
})

for(const upperMode of ['gap','estimate','length','total']){
  for(const lowerMode of ['gap','rise','length']){
    test('twin beams '+lowerMode+' / '+upperMode,()=>{
      const l=2.7,h=.3,d=1.5,r=1.08,upperRun=1.8,lowerRun=.2,pinDepth=.25
      const u=3.4
      // Independent closed solution for fixed vertical distances.
      const a0=d/(1+r*(l+2*h/(1+r))/u)
      const b0=d-r*a0*l/u
      const {a,b}=projectedSpacings({
        d,h,r,pinDepth,lowerRun,upperRun,lowerMode,upperMode,
        lowerValue:{gap:l-pinDepth,rise:l-pinDepth+h,length:Math.hypot(l,d-b0,lowerRun)}[lowerMode],
        upperValue:{gap:u,total:u+l-pinDepth+h,length:Math.hypot(u,a0,upperRun),estimate:0}[upperMode]
      })
      if(upperMode!=='estimate'){
        close(a,a0)
        close(b,b0)
      }else{
        const actualU=Math.sqrt(3)*Math.hypot(a,upperRun)
        const actualL=lowerMode==='length'?Math.sqrt(l*l+(d-b0)**2-(d-b)**2):l
        close((d-b)/actualL,r*a/actualU)
        close(b-a,2*h*r*a/((1+r)*actualU))
      }
    })
  }
}
