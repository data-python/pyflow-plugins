import { createApp } from 'vue'
import ArcoVue from '@arco-design/web-vue'
import '@arco-design/web-vue/dist/arco.css'
import Page from './Page.vue'

const pendingPicks = new Map()
let pickSeq = 0

window.addEventListener('message', (event) => {
  const data = event.data
  if (!data || data.__pyflowPluginPickResult !== true || !data.id) return
  const pending = pendingPicks.get(data.id)
  if (!pending) return
  pendingPicks.delete(data.id)
  if (data.error) pending.reject(new Error(data.error))
  else pending.resolve(data.path || null)
})

function pickPath(kind, extra = {}) {
  if (window.parent === window) {
    if (kind === 'saveFile') return Promise.resolve(null)
    return Promise.resolve(window.prompt(extra.prompt || '输入目录绝对路径') || null)
  }
  const id = `pick-${Date.now()}-${++pickSeq}`
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      pendingPicks.delete(id)
      reject(new Error('等待桌面端选择路径超时'))
    }, 120000)
    pendingPicks.set(id, {
      resolve(value) {
        clearTimeout(timer)
        resolve(value)
      },
      reject(err) {
        clearTimeout(timer)
        reject(err)
      },
    })
    window.parent.postMessage({
      __pyflowPluginPick: true,
      id,
      kind,
      defaultName: extra.defaultName || '',
      fileTypes: extra.fileTypes || [],
    }, '*')
  })
}

async function postJson(path, payload) {
  const resp = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload || {}),
  })
  const text = await resp.text()
  let data
  try {
    data = text ? JSON.parse(text) : {}
  } catch {
    throw new Error(`本地服务返回异常（HTTP ${resp.status}）`)
  }
  if (!resp.ok) throw new Error(data?.message || `本地服务请求失败（HTTP ${resp.status}）`)
  return data
}

async function safePost(path, payload, fallback = { ok: false, kind: 'ipc', message: '本地服务不可用' }) {
  try {
    return await postJson(path, payload)
  } catch (err) {
    return { ...fallback, message: err?.message || String(err) }
  }
}

const baseApi = window.pywebview?.api && typeof window.pywebview.api === 'object' ? window.pywebview.api : {}
const shim = {
  resGen: (action, payload = {}) => safePost('/api/resGen', { action, payload }),
  mysqlProfiles: () => safePost('/api/mysqlProfiles', {}),
  mysqlTest: (payload = {}) => safePost('/api/mysqlTest', payload),
  mysqlProfileSave: (payload = {}) => safePost('/api/mysqlProfileSave', payload),
  mysqlProfileDelete: (id) => safePost('/api/mysqlProfileDelete', { id }),
  openFolder: () => pickPath('directory', { prompt: '输入作为资源的源码目录绝对路径' }).catch(() => null),
}
window.pywebview = window.pywebview && typeof window.pywebview === 'object' ? window.pywebview : {}
window.pywebview.api = window.pywebview.api && typeof window.pywebview.api === 'object' ? window.pywebview.api : {}
for (const [name, fn] of Object.entries(shim)) {
  if (typeof window.pywebview.api[name] !== 'function') window.pywebview.api[name] = fn
}
void baseApi

window.addEventListener('hashchange', () => {
  if (window.location.hash !== '#/Settings') return
  window.history.replaceState(null, '', window.location.pathname + window.location.search)
  window.alert('请在 PyFlow 主程序的「应用设置」中配置 AI 与模型。')
})

const app = createApp(Page)
app.use(ArcoVue, { componentPrefix: '' })
app.mount('#app')
window.dispatchEvent(new Event('pywebviewready'))