"""Local smoke test using Edge and a disposable profile. No Python UI host needed."""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PAGE = """<!doctype html><meta charset="utf-8"><div id="panel"></div>
<script src="hoist-panel.js"></script>
<script>
const el=document.querySelector('#panel'), tick=()=>new Promise(r=>setTimeout(r,80))
const check=(ok,msg)=>{if(!ok) throw Error(msg)}
const errors=[]
window.onerror=m=>errors.push(m)
console.error=(...args)=>errors.push(String(args[0]))
async function run(){
 let ctrl, draft
 const api={models:async()=>[],ready:c=>ctrl=c,changed:d=>draft=d}
 const dispose=window.mountHoist(el,api)
 await tick()
 const q=s=>el.shadowRoot.querySelector(s)
 check(ctrl && q('.mode-home'),'no home')
 q('[data-mode=dual]').click()
 await tick()
 check(ctrl.state().dual.mass==null && q('.point-tabs'),'expected blank dual')
 const field=q('.workflow-panel input[type=number]')
 field.value='9'; field.dispatchEvent(new Event('input',{bubbles:true}))
 await tick()
 check(draft.dual.length===9,'no change event')
 dispose()
 check(!q('#app'),'unmount')
 const stop=window.mountHoist(el,{...api,initial:LiftcalcProject.open(LiftcalcProject.save(draft))})
 await tick()
 check(ctrl.state().dual.length===9,'draft lost')
 ctrl.home();await tick()
 q('[data-mode=single]').click();await tick()
 check(ctrl.state().mode==='single' && !ctrl.state().single.payload,'single')
 check(!document.documentElement.dataset.theme,'host style changed')
 stop()
 const projects=__PROJECTS__
 for(const input of projects){
   const seed=LiftcalcProject.open(input)
   const cr=input.transfer?.cranes[0]||input.crane
   const row={brand:cr.brand,model:cr.model,config:'demo',main_hooks:[],booms:[],boom_ratings:[],tonnage_class_t:70}
   let value
   const release=window.mountHoist(el,{...api,initial:seed,models:async()=>[row],
     calculate:async c=>{value=c;throw Error('capture only')}})
   await tick()
   const back=LiftcalcProject.open(LiftcalcProject.save(ctrl.state()))
   check(back.mode===seed.mode,'project mode')
   await ctrl.calculate()
   check(value?.kind===input.kind,'no calculation: '+input.kind+' '+seed.dual?.mode)
   if(seed.mode==='dual'){
     check(value.transfer.mass===input.transfer.mass,'mass')
     check(JSON.stringify(value.transfer.lugs)===JSON.stringify(input.transfer.lugs),'lugs')
     check(JSON.stringify(value.transfer.beam?.points)===JSON.stringify(input.transfer.beam?.points),'pins')
     check(value.transfer.beam?.bars?.[0].upper_span===input.transfer.beam?.bars?.[0].upper_span,'upper')
   }else{
     check(value.payload===input.payload && value.hook_mass===input.hook_mass,'single input')
     check(value.load.spreader?.mass_t===input.load.spreader?.mass_t,'spreader')
   }
   release()
 }
 check(!errors.length,errors.join(','))
 document.body.dataset.test='ok'
}
run().catch(e=>document.body.dataset.test=String(e))
</script>"""


def smoke(panel, cases=None):
    browser = os.environ.get("LIFTCALC_BROWSER") or shutil.which("chromium") or str(
        Path(os.environ.get("ProgramFiles(x86)", ""))/"Microsoft/Edge/Application/msedge.exe")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page = Path(tmp)/"index.html"
        shutil.copyfile(panel, page.with_name("hoist-panel.js"))
        cases = cases or [json.loads((ROOT/f"cases/{name}.json").read_text("utf8")) for name in
                 ("single","single-spreader","rail-transfer-demo","rail-transfer-beam","rail-transfer-independent")]
        page.write_text(PAGE.replace("__PROJECTS__", json.dumps(cases)), encoding="utf8")
        proc = subprocess.run([browser, "--headless", "--disable-gpu", "--no-first-run",
                               "--disable-background-networking", "--user-data-dir="+str(Path(tmp)/"profile"),
                               "--dump-dom", "--virtual-time-budget=4500", page.as_uri()],
                              capture_output=True, timeout=45, check=True)
        if b'data-test="ok"' not in proc.stdout:
            raise RuntimeError(proc.stdout.decode("utf8","replace")[:360])
        print("Embedded editor smoke passed")


if __name__ == "__main__":
    smoke(ROOT/"out/embedded/hoist-panel.js")
