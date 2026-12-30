import { inject, type Component, type InjectionKey } from 'vue'
import type { Api, CaseAttribution } from './types'

export interface Draft {
  mode: 'home'|'single'|'dual'
  meta: CaseAttribution
  single: Record<string,unknown>
  dual?: Record<string,unknown>
}
export interface Controller {
  state(): Draft
  home(): void
  calculate(): Promise<void>
}
export interface Host extends Omit<Api,'dxf'> {
  openProject?(draft:Partial<Draft>):void
  saveProject?(project:unknown):Promise<boolean>
  dxf?: Api['dxf']
  cad?(id:string): Promise<string>
  initial?: Partial<Draft>
  ready?(controller: Controller): void
  changed?(draft: Draft): void
  blank?: boolean
  brand?: string
  header?: boolean
}
export interface Bridge {
  api: Host
  cadPane: Component
  theme(value:string): void
}
export const bridgeKey: InjectionKey<Bridge> = Symbol('liftcalc')
export function useHost(){
  const adapter = inject(bridgeKey)
  if(!adapter) throw Error('未连接吊装计算服务')
  return adapter
}
