import { invoke } from '../sdk/pyflow.js'

const SERVICE_ID = 'resgen'
const $ = (id) => document.getElementById(id)
const chip = $('chip')
const chipText = $('chipText')
const frame = $('frame')
const empty = $('empty')
const note = $('note')
const logs = $('logs')
const installBtn = $('install')
const installFileBtn = $('installFile')
const startBtn = $('start')
const stopBtn = $('stop')
const refreshBtn = $('refresh')
const uninstallBtn = $('uninstall')

let status = null
let busy = false
let busyText = ''
let timer = null
let uninstallArmed = false
let uninstallTimer = null
let lastFrameUrl = ''

const STATUS_TEXT = {
  running: '运行中',
  starting: '正在启动',
  stopped: '已停止',
  failed: '启动失败',
  invalid: '配置异常',
  not_installed: '尚未安装',
}

function setChip(kind, text) {
  chip.className = `chip ${kind || ''}`.trim()
  chipText.textContent = text
}

function resetUninstall() {
  uninstallArmed = false
  clearTimeout(uninstallTimer)
  uninstallTimer = null
  uninstallBtn.textContent = '卸载服务'
}

function render() {
  const s = status || {}
  const statusName = s.status || 'stopped'
  const running = Boolean(s.running)
  const tone = running ? 'ok' : statusName === 'starting' ? 'warn' : statusName === 'failed' || statusName === 'invalid' ? 'err' : ''
  setChip(tone, busy ? busyText || '处理中…' : STATUS_TEXT[statusName] || '未连接')

  if (s.url) $('url').textContent = s.url
  const installed = Boolean(s.installed)
  const hasUpdate = installed && Boolean(s.updateAvailable)
  installBtn.textContent = hasUpdate ? '更新服务' : '安装服务'
  installBtn.classList.toggle('hide', installed && !hasUpdate)
  installFileBtn.classList.toggle('hide', installed && !hasUpdate)
  startBtn.classList.toggle('hide', !installed)
  stopBtn.classList.toggle('hide', !installed)
  uninstallBtn.classList.toggle('hide', !installed)
  if (!installed) resetUninstall()
  installBtn.disabled = busy
  installFileBtn.disabled = busy
  startBtn.disabled = busy || !installed || running || statusName === 'starting'
  stopBtn.disabled = busy || !s.managed || !running
  uninstallBtn.disabled = busy || !installed
  uninstallBtn.textContent = uninstallArmed ? '确认卸载' : '卸载服务'
  refreshBtn.disabled = busy

  if (running && s.url) {
    if (lastFrameUrl !== s.url) {
      frame.src = s.url
      lastFrameUrl = s.url
    }
    frame.classList.remove('hide')
    empty.classList.add('hide')
  } else {
    frame.classList.add('hide')
    empty.classList.remove('hide')
    if (s.message) note.textContent = s.message
    note.classList.toggle('err', statusName === 'failed' || statusName === 'invalid')
    if (s.logs) {
      logs.textContent = s.logs
      logs.classList.remove('hide')
    } else {
      logs.classList.add('hide')
    }
  }
}

async function refresh() {
  try {
    status = await invoke('service.status')
    if (status?.ok === false) {
      status = { ...(status || {}), status: 'failed', running: false, message: status.message || '无法读取服务状态' }
    }
  } catch (err) {
    const message = err?.code === 'NO_HOST'
      ? '请在 PyFlow 桌面端中打开此页面'
      : `无法读取服务状态：${err?.message || err}`
    status = { status: 'failed', running: false, installed: false, managed: false, message }
  }
  render()
}

async function start() {
  if (busy) return
  busy = true
  busyText = '正在启动服务…'
  render()
  try {
    const result = await invoke('service.start', {}, 180000)
    if (result?.ok === false) {
      status = {
        ...(status || {}),
        ...(result || {}),
        running: Boolean(result.running),
      }
      if (!result.status) status.status = 'failed'
    } else {
      status = result
    }
  } catch (err) {
    status = { ...(status || {}), status: 'failed', running: false, message: `启动失败：${err?.message || err}` }
  } finally {
    busy = false
    busyText = ''
    render()
  }
}

async function install(sourcePath = null) {
  if (busy) return
  busy = true
  busyText = sourcePath
    ? '正在安装本地安装包…'
    : status?.updateAvailable ? '正在更新服务…' : '正在下载并安装…'
  render()
  let autoStart = false
  try {
    const result = sourcePath
      ? await invoke('service.installFile', { path: sourcePath }, 300000)
      : await invoke('service.install', {}, 300000)
    if (result?.ok === false) {
      status = {
        ...(status || {}),
        ...(result || {}),
        status: result.status || 'failed',
        running: false,
      }
    } else {
      status = result
      autoStart = true
      lastFrameUrl = ''
      frame.removeAttribute('src')
    }
  } catch (err) {
    status = {
      ...(status || {}),
      status: 'failed',
      running: false,
      message: `安装失败：${err?.message || err}`,
    }
  } finally {
    busy = false
    busyText = ''
    render()
  }
  if (autoStart) await start()
}

async function installFromFile() {
  if (busy) return
  try {
    const picked = await invoke('fs.pickFiles')
    const path = Array.isArray(picked) ? picked[0] : picked?.paths?.[0]
    if (path) await install(path)
  } catch (err) {
    status = { ...(status || {}), status: 'failed', running: false, message: `选择安装包失败：${err?.message || err}` }
    render()
  }
}

async function stop() {
  if (busy) return
  busy = true
  render()
  try {
    const result = await invoke('service.stop')
    if (result?.ok === false) {
      status = { ...(status || {}), ...result, running: Boolean(result.running) }
      if (!result.status) status.status = 'failed'
    } else {
      status = result
      lastFrameUrl = ''
      frame.removeAttribute('src')
    }
  } catch (err) {
    status = { ...(status || {}), status: 'failed', running: false, message: `停止失败：${err?.message || err}` }
  } finally {
    busy = false
    render()
  }
}

async function uninstall() {
  if (busy || !status?.installed) return
  if (!uninstallArmed) {
    uninstallArmed = true
    uninstallBtn.textContent = '确认卸载'
    clearTimeout(uninstallTimer)
    uninstallTimer = setTimeout(resetUninstall, 4000)
    return
  }
  resetUninstall()
  busy = true
  busyText = '正在卸载服务…'
  render()
  try {
    const result = await invoke('service.uninstall', {}, 60000)
    if (result?.ok === false) {
      status = {
        ...(status || {}),
        ...(result || {}),
        status: 'failed',
        running: false,
        installed: Boolean(result.installed ?? status?.installed),
        message: result.message || '卸载失败',
      }
    } else {
      status = result
      lastFrameUrl = ''
      frame.removeAttribute('src')
    }
  } catch (err) {
    status = { ...(status || {}), status: 'failed', running: false, message: `卸载失败：${err?.message || err}` }
  } finally {
    busy = false
    busyText = ''
    render()
  }
}

installBtn.addEventListener('click', () => install())
installFileBtn.addEventListener('click', installFromFile)
startBtn.addEventListener('click', start)
stopBtn.addEventListener('click', stop)
uninstallBtn.addEventListener('click', uninstall)
refreshBtn.addEventListener('click', refresh)

window.addEventListener('message', async (event) => {
  const data = event.data
  if (!data || data.__pyflowPluginPick !== true) return
  const source = event.source
  try {
    let result = null
    if (data.kind === 'saveFile') {
      result = await invoke('fs.saveFile', {
        defaultName: data.defaultName || '',
        fileTypes: data.fileTypes || [],
      })
    } else {
      result = await invoke('fs.pickDirectory')
    }
    if (Array.isArray(result)) result = result[0] || null
    if (result && typeof result === 'object') result = result.path || result.paths?.[0] || null
    source?.postMessage({ __pyflowPluginPickResult: true, id: data.id, path: result || null }, '*')
  } catch (err) {
    source?.postMessage({ __pyflowPluginPickResult: true, id: data.id, error: err?.message || String(err) }, '*')
  }
})

refresh()
timer = setInterval(() => {
  if (!busy && !document.hidden) refresh()
}, 4000)
window.addEventListener('beforeunload', () => clearInterval(timer))
