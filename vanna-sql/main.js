import { invoke } from '../sdk/pyflow.js'

const SERVICE_ID = 'vanna-sql'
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
const configBtn = $('config')
const configPanel = $('configPanel')
const configNote = $('configNote')
const configSaveBtn = $('configSave')
const configCancelBtn = $('configCancel')

const CONFIG_FIELDS = [
  { key: 'OPENAI_API_KEY', id: 'cfgOpenaiKey', secret: true, placeholder: 'sk-...' },
  { key: 'OPENAI_BASE_URL', id: 'cfgOpenaiBaseUrl', secret: false },
  { key: 'OPENAI_MODEL', id: 'cfgOpenaiModel', secret: false },
  { key: 'VANNA_DB_HOST', id: 'cfgDbHost', secret: false },
  { key: 'VANNA_DB_PORT', id: 'cfgDbPort', secret: false },
  { key: 'VANNA_DB_NAME', id: 'cfgDbName', secret: false },
  { key: 'VANNA_DB_USER', id: 'cfgDbUser', secret: false },
  { key: 'VANNA_DB_PASSWORD', id: 'cfgDbPassword', secret: true, placeholder: '数据库密码' },
]

let status = null
let busy = false
let busyText = ''
let timer = null
let uninstallArmed = false
let uninstallTimer = null
let lastFrameUrl = ''
let configOpen = false
let configLoading = false
let configSaving = false
let configHasSecret = {}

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
  if (!installed && configOpen) configOpen = false
  configBtn.classList.toggle('hide', !installed)
  configBtn.disabled = busy || configLoading || !installed
  configBtn.classList.toggle('active', configOpen)
  configBtn.textContent = configOpen ? '收起配置' : '服务配置'
  configPanel.classList.toggle('hide', !configOpen)
  configSaveBtn.disabled = busy || configLoading || configSaving
  configCancelBtn.disabled = busy || configSaving
  configSaveBtn.textContent = configSaving ? '保存中…' : (running && s.managed ? '保存并重启' : '保存配置')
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
    const hint = installed ? '\n可在右上角「服务配置」中填写模型与 MySQL 参数，保存后启动服务。' : ''
    if (s.message || hint) note.textContent = `${s.message || '服务未启动'}${hint}`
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

function fillConfigForm(res) {
  const values = res?.values || {}
  const secrets = res?.secrets || {}
  for (const field of CONFIG_FIELDS) {
    const input = $(field.id)
    if (!input) continue
    if (field.secret) {
      const hasValue = Boolean(secrets[field.key] || values[field.key])
      configHasSecret[field.key] = hasValue
      input.value = ''
      input.placeholder = hasValue ? '已保存，留空保持不变' : (field.placeholder || '未配置')
    } else {
      input.value = values[field.key] ?? ''
    }
  }
}

async function fetchConfig() {
  const res = await invoke('service.env.get')
  if (res?.ok === false) throw new Error(res.message || '读取服务配置失败')
  fillConfigForm(res)
  return res
}

async function toggleConfig() {
  if (!status?.installed) return
  if (configOpen) {
    configOpen = false
    render()
    return
  }
  configOpen = true
  configLoading = true
  configNote.textContent = '正在读取服务配置…'
  configNote.className = 'cfg-note'
  render()
  try {
    const res = await fetchConfig()
    configNote.textContent = res.exists
      ? '已读取当前配置。'
      : '尚未保存过配置，已填入默认示例，可按需修改后保存。'
    configNote.className = 'cfg-note'
  } catch (err) {
    configNote.textContent = `读取配置失败：${err?.message || err}`
    configNote.className = 'cfg-note err'
  } finally {
    configLoading = false
    render()
  }
}

function collectConfig() {
  const payload = {}
  for (const field of CONFIG_FIELDS) {
    const value = $(field.id).value.trim()
    if (field.secret) {
      if (value) payload[field.key] = value
    } else {
      payload[field.key] = value
    }
  }
  const host = payload.VANNA_DB_HOST || ''
  const name = payload.VANNA_DB_NAME || ''
  const user = payload.VANNA_DB_USER || ''
  const password = $('cfgDbPassword').value.trim()
  if (host || name || user || password) {
    if (!host || !name || !user) throw new Error('接入 MySQL 时需同时填写主机、数据库名和用户名')
    if (!payload.OPENAI_API_KEY && !configHasSecret.OPENAI_API_KEY) {
      throw new Error('接入 MySQL 时需要填写模型 API Key')
    }
  }
  if (payload.VANNA_DB_PORT) {
    const port = Number(payload.VANNA_DB_PORT)
    if (!Number.isInteger(port) || port < 1 || port > 65535) {
      throw new Error('MySQL 端口需为 1–65535 的整数')
    }
  }
  if (payload.OPENAI_BASE_URL && !/^https?:\/\//i.test(payload.OPENAI_BASE_URL)) {
    throw new Error('模型接口地址需以 http:// 或 https:// 开头')
  }
  return payload
}

async function saveConfig() {
  if (busy || configLoading || configSaving) return
  let payload
  try {
    payload = collectConfig()
  } catch (err) {
    configNote.textContent = err?.message || String(err)
    configNote.className = 'cfg-note err'
    return
  }
  const restart = Boolean(status?.running && status?.managed)
  configSaving = true
  busy = true
  busyText = restart ? '正在保存配置并重启服务…' : '正在保存配置…'
  configNote.textContent = '正在保存配置…'
  configNote.className = 'cfg-note'
  render()
  try {
    const res = await invoke('service.env.save', { values: payload }, 30000)
    if (res?.ok === false) throw new Error(res.message || '保存服务配置失败')
    if (restart) {
      busyText = '正在停止服务…'
      render()
      const stopped = await invoke('service.stop')
      if (stopped?.ok === false) throw new Error(`配置已保存，但停止服务失败：${stopped.message || '未知错误'}`)
      busyText = '正在重启服务…'
      render()
      const started = await invoke('service.start', {}, 180000)
      if (started?.ok === false) {
        status = {
          ...(status || {}),
          ...(started || {}),
          running: Boolean(started.running),
        }
        if (!started.status) status.status = 'failed'
        render()
        throw new Error(`配置已保存，但重启失败：${started.message || '请查看服务日志'}`)
      }
      status = started
      lastFrameUrl = ''
      frame.removeAttribute('src')
    }
    try {
      await fetchConfig()
    } catch {
      // 保存已成功，刷新表单失败不影响结果提示
    }
    let message = '配置已保存，下次启动服务时生效。'
    if (restart) message = '配置已保存，服务已重启生效。'
    else if (status?.running && !status?.managed) message = '配置已保存；服务由外部启动，请手动重启后生效。'
    configNote.textContent = message
    configNote.className = 'cfg-note ok'
  } catch (err) {
    configNote.textContent = err?.message || String(err)
    configNote.className = 'cfg-note err'
  } finally {
    configSaving = false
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
configBtn.addEventListener('click', toggleConfig)
configSaveBtn.addEventListener('click', saveConfig)
configCancelBtn.addEventListener('click', () => {
  if (configSaving) return
  configOpen = false
  render()
})
refresh()
timer = setInterval(() => {
  if (!busy && !document.hidden) refresh()
}, 4000)
window.addEventListener('beforeunload', () => clearInterval(timer))
