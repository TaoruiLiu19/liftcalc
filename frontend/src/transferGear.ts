import type {Gear} from './types'

type Group={name:string;ids:string[]}
type Bar={pins:number[];twin:boolean}
export function transferGroups(mode:string,bars:Bar[]):Group[]{
  const independent=mode==='independent'
  const machines=['A','B']
  if(mode==='direct')return machines.map(k=>({name:k+' 机直吊索',ids:['S'+k]}))
  const upper=machines.map((k,i)=>({
    name:k+' 机上索',ids:independent&&bars[i].twin?['U'+k+'1','U'+k+'2']:['U'+k],
  }))
  const lower=independent?bars.map(({pins},i)=>({
    name:machines[i]+' 梁下索 · P'+pins.join('/P'),ids:pins.map(n=>'T'+n)
  })):[{name:'共用梁下索 · P1～P4',ids:['T1','T2','T3','T4']}]
  return [...upper,...lower]
}

export function selectedPieces(groups:Group[],gear:Record<string,Gear>){
  return Object.fromEntries(groups.flatMap(g=>g.ids.filter(k=>gear[k]).map(k=>[k,gear[k]])))
}

export function groupMass(ids:string[],gear:Record<string,Gear>){
  return ids.reduce((mass,id)=>mass+(gear[id]?.mass_kg??0),0)/1000
}
