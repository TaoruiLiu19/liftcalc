import { createApp } from 'vue'
import App from './App.vue'
import CadPreview from './EmbeddedCad.vue'
import { bridgeKey, type Host } from './host'
import './dusk.css'
export {openProject,saveProject} from './project'

export function mount(host:HTMLElement,api:Host,css:string) {
  const root = host.shadowRoot ?? host.attachShadow({mode:'open'})
  const style=document.createElement('style')
  style.textContent=css.replaceAll(':root','#app')+'\n#app{height:100%;min-height:0} :host{display:block;height:100%}'
  const frame=document.createElement('div')
  frame.id='app'
  root.replaceChildren(style,frame)
  const app=createApp(App)
  app.provide(bridgeKey,{
    api:{blank:true,header:false,...api},
    cadPane:CadPreview,
    theme(value){frame.dataset.theme=value},
  })
  app.mount(frame)
  return ()=>{app.unmount();root.replaceChildren()}
}
