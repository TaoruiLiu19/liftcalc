import {test} from 'node:test'
import assert from 'node:assert/strict'
import {transferGroups, selectedPieces, groupMass} from '../src/transferGear.ts'

const bars=[{pins:[1,3],twin:true},{pins:[2,4],twin:false}]
const gear=Object.fromEntries(['SA','SB','UA','UB','UA1','UA2','T1','T2','T3','T4']
  .map((id,i)=>[id,{name:id,mass_kg:10+i,swl_t:12}]))

test('each attachment type only includes the active slots',()=>{
  const selected=mode=>Object.keys(selectedPieces(transferGroups(mode,bars),gear))
  assert.deepEqual(selected('shared'),['UA','UB','T1','T2','T3','T4'])
  assert.deepEqual(selected('independent'),['UA1','UA2','UB','T1','T3','T2','T4'])
  assert.deepEqual(selected('direct'),['SA','SB'])
})

test('lower gear follows the cargo pin and only selected pieces add mass',()=>{
  const groups=transferGroups('independent',bars)
  assert.deepEqual(groups[2].ids,['T1','T3'])
  assert.equal(groupMass(groups[2].ids,gear),.034)
  assert.equal(groupMass(groups[2].ids,{T3:gear.T3}),.018)
  assert.equal(groupMass(groups[0].ids,gear),.029)
  assert.equal(groupMass(groups[1].ids,gear),.013)
})
