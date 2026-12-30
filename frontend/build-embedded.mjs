// One library script and its styles. The host supplies the CAD preview and storage.
import {build} from 'vite'
import vue from '@vitejs/plugin-vue'
import {mkdir,writeFile} from 'node:fs/promises'
import {fileURLToPath} from 'node:url'
const root=fileURLToPath(new URL('.',import.meta.url))
const output=new URL('../out/embedded/',import.meta.url)
const result=await build({
  root,configFile:false,plugins:[vue()],publicDir:false,
  define:{'process.env.NODE_ENV':JSON.stringify('production')},
  build:{write:false,lib:{entry:'src/embedded.ts',name:'LiftCalcPanel',formats:['iife']},
    cssCodeSplit:false,rollupOptions:{output:{inlineDynamicImports:true}}}
})
const files=(Array.isArray(result)?result[0]:result).output
const js=files.find(f=>f.type==='chunk').code
const css=files.find(f=>f.fileName.endsWith('.css')).source
await mkdir(output,{recursive:true})
await writeFile(new URL('hoist-panel.js',output),
  '(()=>{const css='+JSON.stringify(css)+';\n'+js+'\nwindow.LiftcalcProject={open:LiftCalcPanel.openProject,save:LiftCalcPanel.saveProject};window.mountHoist=(el,api)=>LiftCalcPanel.mount(el,api,css);})();\n')
