import { invoke } from '../sdk/pyflow.js'

const $ = (id) => document.getElementById(id)
const chip = $('chip')
const chipText = $('chipText')
const frame = $('frame')
const empty = $('empty')
const note = $('note')
const urlText = $('url')
const urlInput = $('urlInput')
const connectForm = $('connectForm')
const connectBtn = $('connect')
const refreshBtn = $('refresh')
const openBtn = $('open')

let status = null
let busy = false
let timer = null
let lastFrameUrl = ''
let edited = false

const STATUS_TEXT = {
  running: '已连接',
  stopped: '未连接',
  not_installed: '未配置',
  failed: '连接异常',
  invalid: '配置异常',
}

function setChip(kind, text) {
  chip.className = `chip ${kind || ''}`.trim()
  chipText.textContent = text
}

function suggestedUrl() {
  const s = status || {}
  return s.url || s.defaultUrl || ''
}

function render() {
  const s = status || {}
  const statusName = s.status || 'stopped'
  const running = Boolean(s.running)
  const tone = running ? 'ok' : statusName === 'starting' ? 'warn' : statusName === 'failed' || statusName === 'invalid' ? 'err' : ''
  setChip(tone, busy ? '正在连接…' : STATUS_TEXT[statusName] || '未连接')

  const suggestion = suggestedUrl()
  if (suggestion) urlText.textContent = suggestion
  if (!edited && document.activeElement !== urlInput && suggestion && urlInput.value !== suggestion) {
    urlInput.value = suggestion
  }

  connectBtn.disabled = busy || !urlInput.value.trim()
  refreshBtn.disabled = busy
  openBtn.classList.toggle('hide', !running || !s.url)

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
  }
}

async function refresh() {
  try {
    status = await invoke('service.status')
    if (!status || status.ok === false) {
      status = { ...(status || {}), status: 'failed', running: false, message: status?.message || '无法读取服务状态' }
    }
  } catch (err) {
    const message = err?.code === 'NO_HOST'
      ? '请在 PyFlow 桌面端中打开此页面'
      : `无法读取服务状态：${err?.message || err}`
    status = { status: 'failed', running: false, message }
  }
  render()
}

async function connect() {
  if (busy) return
  const url = urlInput.value.trim()
  if (!url) {
    note.textContent = '请填写 ZeroRunner 地址'
    note.classList.add('err')
    return
  }
  busy = true
  render()
  try {
    const result = await invoke('service.configure', { url }, 30000)
    if (result?.ok === false) {
      status = { ...(status || {}), ...(result || {}), running: Boolean(result?.running) }
      if (!status.status) status.status = 'failed'
    } else {
      status = result
      edited = false
    }
  } catch (err) {
    status = { ...(status || {}), status: 'failed', running: false, message: `连接失败：${err?.message || err}` }
  } finally {
    busy = false
    render()
  }
}

urlInput.addEventListener('input', () => {
  edited = true
  connectBtn.disabled = busy || !urlInput.value.trim()
})

connectForm.addEventListener('submit', (event) => {
  event.preventDefault()
  connect()
})

refreshBtn.addEventListener('click', () => { if (!busy) refresh() })

openBtn.addEventListener('click', () => {
  if (status?.url) window.open(status.url, '_blank', 'noopener')
})

refresh()
timer = setInterval(() => {
  if (!busy && !document.hidden) refresh()
}, 4000)
window.addEventListener('beforeunload', () => clearInterval(timer))