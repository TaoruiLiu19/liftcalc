export type CaseAttribution = { project: string; author: string }
export type MainHook = { mass_t: number; rated_t: number; is_default: number }
export type Model = {
  rear_label: string
  rear_offset_m: number | null
  brand: string
  model: string
  config: string
  tonnage_class_t: number
  booms: number[]
  boom_ratings: {boom_m: number; max_rated_t: number}[]
  hook_main_t: number | null
  main_hooks: MainHook[]
}
export type Gear = {name:string; mass_kg:number; swl_t:number}
export type GearEntry = Gear & {id:string}
export type Sling = {
  index: number
  name: string
  x: number
  y: number
  run: number
  length: number
  angle_deg: number
  share: number|null
  force_t: number|null
  equilibrium_min_kn: number|null
  equilibrium_max_kn: number|null
}
export type LoadSummary = {
  gear?: {mass_t:number;pending:boolean;pending_reason?:string;rows:(Gear & {slot:string;length:number;status:string;demand_t:number|null})[]}
  pose?: {tilt:number; dx:number; dy:number}
  length_m: number
  width_m: number
  height_m: number
  clearance_m: number
  weight_t: number
  cg: { x: number; y: number; z: number }
  lug_inset_m: number
  sling_height_m: number
  sling_height_derived: boolean
  included_angle_deg: number
  angle_ok: boolean
  spreader?: {
    mass_t:number
    label?:string
    lower:{index:number; length:number; force_kn:number|null; min_kn:number|null; max_kn:number|null}[]
  }
  slings: Sling[]
  max_force_t: number|null
  min_force_t: number|null
  max_angle_deg: number
  min_angle_deg: number
  required_lift_height_m: number
  hook_height_m: number
  height_source: string
  notes: string[]
}
export type Snapshot = {
  drawings?: {id:string;code:string;title:string;svg:string;scale:number|null}[]
  id: string
  svg: string | null
  scale: number | null
  warnings: string[]
  load: LoadSummary | null
  cap: {
    model: string
    config: string | null
    status: string
    explanation: string
    required: number
    hook_mass: number
    hook_rated_t: number | null
    rated_load: number | null
    boom_len: number | null
    lift_height: number | null
    max_radius: number | null
    utilization: number | null
  }
}
export type TransferEvidence = { text: string; progress: number | null }
export type TransferSegment = {
  leg: number
  start: number
  end: number
  radii: [number, number][]
  ratios: (number | null)[]
  unsafe: string[]
  unknown: string[]
  evidence?: Record<string, TransferEvidence>
}
export type TransferScene = {
  beam?: {corners:number[][]; hooks:number[][]}
  length: number
  width: number
  points: number[][]
  pick: number
  gauge: number
  cranes: {center: number[]; footprint_length: number; footprint_width: number; heading: number}[]
  poses: number[][]
  obstacles: number[][]
  provisional: boolean
}
export type TransferResult = {
  gear?:{mass_kg:number;rows:{slot:string;name:string;mass_kg:number|null;swl_t:number|null;demand_t:number;status:string}[]}
  status: 'planned'
  report_id: string
  clearance: { lower_m: number; pair: string; leg: number; start: number; end: number }
  required_clearance: number
  load_limit: number
  poses: number[][]
  stations: {center: number[]; heading: number}[]
  configurations: {brand: string; model: string; config: string; boom: number}[]
  drawings: { id: string; title: string; kind: 'statics' | 'trajectory' | 'elevation-a' | 'elevation-b' | 'beam'; svg: string }[]
  beam?: {total:number; demand?:number; rating?:number|null; status:string;
    bars?:{name:string;pins:number[];angle:number|null;upper_kn:number;demand:number;rating:number|null;status:string}[]
    lower:{length:number;min_kn?:number;max_kn?:number;force_kn?:number;top_kn?:number;tag?:string}[]; hooks:number[][]}
  shares: number[]
  loads: number[]
  segments: TransferSegment[]
}
export type TransferOutcome = TransferResult | { status: 'unplanned'; gear?:TransferResult['gear']; report_id: string; summary: string; reasons: string[] }
export interface Api {
  gear_catalogue?(entries?:GearEntry[]):Promise<GearEntry[]>
  calculate(input: { kind: 'rail.transfer'; meta?: CaseAttribution; transfer: unknown }): Promise<TransferOutcome>
  save_project?(project:unknown): Promise<boolean>
  models(): Promise<Model[]>
  calculate(input: Record<string, unknown>): Promise<Snapshot>
  dxf(id: string): Promise<string>
  report(id: string): Promise<string>
  export(id: string, fmt: string): Promise<boolean>
}
declare global {
  interface Window {
    pywebview?: { api: Api }
  }
}
