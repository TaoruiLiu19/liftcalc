"""Local smoke test using Edge and a disposable profile. No Python UI host needed."""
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
 const stop=window.mountHoist(el,{...api,initial:draft})
 await tick()
 check(ctrl.state().dual.length===9,'draft lost')
 ctrl.home();await tick()
 q('[data-mode=single]').click();await tick()
 check(ctrl.state().mode==='single' && !ctrl.state().single.payload,'single')
 check(!document.documentElement.dataset.theme,'host style changed')
 stop()
 check(!errors.length,errors.join(','))
 document.body.dataset.test='ok'
}
run().catch(e=>document.body.dataset.test=String(e))
</script>"""


def smoke(panel):
    browser = os.environ.get("LIFTCALC_BROWSER") or shutil.which("chromium") or str(
        Path(os.environ.get("ProgramFiles(x86)", ""))/"Microsoft/Edge/Application/msedge.exe")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        page = Path(tmp)/"index.html"
        shutil.copyfile(panel, page.with_name("hoist-panel.js"))
        page.write_text(PAGE, encoding="utf8")
        proc = subprocess.run([browser, "--headless", "--disable-gpu", "--no-first-run",
                               "--disable-background-networking", "--user-data-dir="+str(Path(tmp)/"profile"),
                               "--dump-dom", "--virtual-time-budget=4500", page.as_uri()],
                              capture_output=True, timeout=45, check=True)
        if b'data-test="ok"' not in proc.stdout:
            raise RuntimeError(proc.stdout.decode("utf8","replace")[:360])
        print("Embedded editor smoke passed")


if __name__ == "__main__":
    smoke(ROOT/"out/embedded/hoist-panel.js")
