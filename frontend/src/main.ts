import { createApp, defineAsyncComponent } from 'vue'
import App from './App.vue'
import { bridgeKey } from './host'
import './dusk.css'

function mount() {
  const api=window.pywebview!.api
  const app=createApp(App)
  app.provide(bridgeKey,{
    api,
    cadPane:defineAsyncComponent(()=>import('./CadPane.vue')),
    theme(value){document.documentElement.dataset.theme=value},
  })
  app.mount('#app')
}
if(window.pywebview?.api) mount()
else window.addEventListener('pywebviewready',mount,{once:true})
