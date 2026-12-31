import {createApp, defineAsyncComponent, type App as Instance} from 'vue'
import App from './App.vue'
import {bridgeKey, type Draft} from './host'
import './dusk.css'

let instance:Instance|undefined
function mount(initial?:Partial<Draft>) {
  const api=window.pywebview!.api
  instance?.unmount()
  instance=createApp(App)
  instance.provide(bridgeKey,{
    api:{
      initial,openProject:mount,gear_catalogue:api.gear_catalogue,saveProject:api.save_project,
      models:()=>api.models(),calculate:api.calculate,dxf:api.dxf,report:api.report,export:api.export,
    },
    cadPane:defineAsyncComponent(()=>import('./CadPane.vue')),
    theme(value){document.documentElement.dataset.theme=value},
  })
  instance.mount('#app')
}
if(window.pywebview?.api) mount()
else window.addEventListener('pywebviewready',()=>mount(),{once:true})
