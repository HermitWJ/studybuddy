import { createApp } from 'vue'
import { createPinia } from 'pinia'
import 'element-plus/theme-chalk/base.css'
import 'element-plus/theme-chalk/el-message.css'
import 'element-plus/theme-chalk/el-message-box.css'
import 'element-plus/theme-chalk/el-overlay.css'
import 'element-plus/theme-chalk/el-button.css'
import 'element-plus/theme-chalk/el-icon.css'
import App from './App.vue'
import router from './router'
import './assets/main.css'

const app = createApp(App)
app.config.errorHandler = (error) => {
  if (!error?.reported) console.error(error)
}
app.use(createPinia()).use(router).mount('#app')
