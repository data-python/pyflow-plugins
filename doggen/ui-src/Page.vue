<template>
  <div class="dg-shell" data-testid="doggen-page">
    <div class="dg-left" :style="{ width: `${leftWidth}px`, flexBasis: `${leftWidth}px` }">
      <section class="dg-card input-card">
        <div class="pane-head">
          <span class="pane-title">表结构输入</span>
          <Select
            v-model="options.dataType"
            size="mini"
            class="datatype-select"
            data-testid="doggen-datatype"
          >
            <Option v-for="item in optionLists.dataTypes" :key="item.value" :value="item.value">
              {{ item.label }}
            </Option>
          </Select>
          <span class="spacer" />
          <Button size="mini" data-testid="doggen-sample" @click="fillSample">填入示例</Button>
          <Button size="mini" type="text" data-testid="doggen-clear" @click="clearInput">清空</Button>
        </div>

        <div class="input-editor">
          <CodePreviewEditor
            v-model="tableSql"
            :language="inputLanguage"
            file-path="table.sql"
            :read-only="false"
            :word-wrap="true"
          />
          <div v-if="!tableSql" class="editor-placeholder">在此粘贴 DDL / SELECT / CREATE / INSERT SQL 或 JSON…</div>
        </div>

        <div class="input-actions">
          <Button
            type="primary"
            size="small"
            :loading="generating"
            data-testid="doggen-generate"
            @click="generate()"
          >生成代码</Button>
          <Button
            size="small"
            :disabled="!files.length || writingDir"
            :loading="exporting"
            data-testid="doggen-export"
            @click="downloadZip"
          >下载 ZIP</Button>
          <Button
            size="small"
            :disabled="!files.length || exporting"
            :loading="writingDir"
            data-testid="doggen-write-dir"
            @click="writeToFolder"
          >写入目录</Button>
          <span class="spacer" />
          <span class="result-summary" data-testid="doggen-summary">
            {{ resultSummary ? `${resultSummary.className} · ${resultSummary.fieldCount} 字段 · ${resultSummary.fileCount} 文件` : '尚未生成' }}
          </span>
        </div>

        <div v-if="history.length" class="history-row" data-testid="doggen-history">
          <span class="history-label">最近</span>
          <button
            v-for="item in history"
            :key="historyKeyOf(item)"
            type="button"
            class="history-chip"
            :title="`${item.tableName || item.className} · ${item.dataType || 'sql'}`"
            data-testid="doggen-history-chip"
            @click="restoreHistory(item)"
          >{{ historyLabelOf(item) }}</button>
        </div>

        <div v-if="errorMessage" class="error-bar" data-testid="doggen-error">{{ errorMessage }}</div>
      </section>

      <section class="dg-card options-card">
        <div class="pane-head">
          <span class="pane-title">生成设置</span>
          <span class="pane-hint">与上游 application-dev.yml 默认值一致</span>
          <span class="spacer" />
          <Button size="mini" type="text" data-testid="doggen-reset-options" @click="resetOptions">恢复默认</Button>
        </div>
        <div class="options-scroll">
          <div class="options-grid">
            <label class="form-field span2">
              <span>作者</span>
              <Input v-model.trim="options.authorName" size="mini" data-testid="opt-authorName" />
            </label>
            <label class="form-field span2">
              <span>包名</span>
              <Input v-model.trim="options.packageName" size="mini" data-testid="opt-packageName" />
            </label>
            <label class="form-field">
              <span>成功返回</span>
              <Input v-model.trim="options.returnUtilSuccess" size="mini" data-testid="opt-returnUtilSuccess" />
            </label>
            <label class="form-field">
              <span>失败返回</span>
              <Input v-model.trim="options.returnUtilFailure" size="mini" data-testid="opt-returnUtilFailure" />
            </label>
            <label class="form-field">
              <span>返回工具类</span>
              <Input v-model.trim="options.returnUtil" size="mini" data-testid="opt-returnUtil" />
            </label>
            <label class="form-field">
              <span>忽略表名前缀</span>
              <Input v-model.trim="options.ignorePrefix" size="mini" placeholder="如 sys_" data-testid="opt-ignorePrefix" />
            </label>
            <label class="form-field">
              <span>命名风格</span>
              <Select v-model="options.nameCaseType" size="mini" data-testid="opt-nameCaseType">
                <Option v-for="item in optionLists.nameCaseTypes" :key="item.value" :value="item.value">
                  {{ item.label }}
                </Option>
              </Select>
            </label>
            <label class="form-field">
              <span>tinyint 映射</span>
              <Select v-model="options.tinyintTransType" size="mini" data-testid="opt-tinyintTransType">
                <Option v-for="item in optionLists.tinyintTransTypes" :key="item.value" :value="item.value">
                  {{ item.label }}
                </Option>
              </Select>
            </label>
            <label class="form-field">
              <span>时间类型</span>
              <Select v-model="options.timeTransType" size="mini" data-testid="opt-timeTransType">
                <Option v-for="item in optionLists.timeTransTypes" :key="item.value" :value="item.value">
                  {{ item.label }}
                </Option>
              </Select>
            </label>
          </div>

          <div class="switch-grid">
            <label class="switch-item" title="模板里的 isWithPackage 开关">
              <Switch v-model="options.isWithPackage" size="small" data-testid="opt-isWithPackage" />
              <span>带包路径</span>
            </label>
            <label class="switch-item" title="同时生成 swagger 注解与 swagger.yml 内容">
              <Switch v-model="options.isSwagger" size="small" data-testid="opt-isSwagger" />
              <span>Swagger</span>
            </label>
            <label class="switch-item" title="按需生成 import 语句（上游模板保留开关）">
              <Switch v-model="options.isAutoImport" size="small" data-testid="opt-isAutoImport" />
              <span>自动 import</span>
            </label>
            <label class="switch-item" title="字段与类注释">
              <Switch v-model="options.isComment" size="small" data-testid="opt-isComment" />
              <span>字段注释</span>
            </label>
            <label class="switch-item" title="Lombok @Data 等注解">
              <Switch v-model="options.isLombok" size="small" data-testid="opt-isLombok" />
              <span>Lombok</span>
            </label>
            <label class="switch-item" title="输出文件头注释 + ZIP 首个条目「手工代码认证书.txt」">
              <Switch v-model="options.isHeritage" size="small" data-testid="opt-isHeritage" />
              <span>古法印章</span>
            </label>
            <label class="switch-item" title="上游保留项，模板与渲染未使用">
              <Switch v-model="options.isPackageType" size="small" data-testid="opt-isPackageType" />
              <span>包装类型</span>
            </label>
          </div>

          <div class="opt-note">
            上游 SpringBootCodeGenerator（大狼狗代码生成器）的 FreeMarker 模板原样运行，默认 48 个模板（13 组：常用 26 + 旧版 22）。
            「tinyint 映射」「时间类型」「包装类型」为上游配置项原样保留（上游解析器同样未消费）；返回工具类留空时按成功返回自动推导。
          </div>
        </div>
      </section>
    </div>

    <div
      class="dg-splitter"
      :class="{ dragging: resizing }"
      title="拖动调整输入区宽度"
      data-testid="doggen-splitter"
      @mousedown.prevent="startResize"
    >
      <span class="grip"><i /><i /><i /></span>
    </div>

    <div class="dg-right">
      <aside class="tpl-pane">
        <div class="pane-head tpl-head">
          <span class="pane-title">模板</span>
          <span class="pane-hint" data-testid="doggen-tpl-stats">{{ stats.total }} 个 · {{ stats.groups }} 组</span>
          <span class="spacer" />
          <Input
            v-model="templateSearch"
            size="mini"
            class="tpl-search"
            placeholder="搜索"
            allow-clear
            data-testid="doggen-tpl-search"
          >
            <template #prefix><IconSearch /></template>
          </Input>
        </div>

        <button
          type="button"
          class="legacy-toggle"
          data-testid="doggen-legacy-toggle"
          @click="toggleLegacy"
        >{{ legacyOpen ? '收起 legacy 模板（22）' : '展开 legacy 模板（22）' }}</button>

        <div class="tpl-groups" data-testid="doggen-tpl-groups">
          <div v-if="!visibleGroups.length" class="tpl-empty">没有匹配的模板</div>
          <template v-for="group in visibleGroups" :key="group.group">
            <div
              class="tpl-group-head"
              :data-group="group.group"
              @click="toggleGroup(group)"
            >
              <IconCaretDown v-if="isGroupOpen(group)" class="caret" />
              <IconCaretRight v-else class="caret" />
              <span class="group-label">{{ groupLabelOf(group.group) }}</span>
              <span class="group-raw">{{ group.group }}</span>
              <span class="group-count">{{ group.templates.length }}</span>
            </div>
            <template v-if="isGroupOpen(group)">
              <button
                v-for="tpl in group.templates"
                :key="tpl.name"
                type="button"
                class="tpl-row"
                :class="{ active: activeTemplate === tpl.name, legacy: tpl.tier === 'legacy' }"
                :data-template="tpl.name"
                :title="tpl.description || tpl.name"
                :data-testid="`doggen-tpl-${tpl.name}`"
                @click="selectTemplate(tpl.name)"
              >
                <span class="tpl-name">{{ tpl.name }}</span>
                <span class="tpl-file">{{ previewName(tpl) }}</span>
              </button>
            </template>
          </template>
        </div>
      </aside>

      <section class="output-pane">
        <template v-if="activeFile">
          <div class="output-head">
            <div class="output-title">
              <strong data-testid="doggen-active-name">{{ activeMeta?.name || activeFile.name }}</strong>
              <span class="output-path" :title="activeFile.path">
                {{ activeFile.path }}
              </span>
            </div>
            <span class="spacer" />
            <span class="output-tier" :class="{ legacy: activeFile.tier === 'legacy' }">{{ activeFile.tier === 'legacy' ? 'legacy' : 'main' }}</span>
            <Button size="mini" data-testid="doggen-copy" @click="copyOutput">{{ copiedTip ? '已复制' : '复制代码' }}</Button>
          </div>
          <div class="output-editor">
            <CodePreviewEditor
              :model-value="displayContent"
              :language="activeFile.language || languageOf(activeFile.fileName)"
              :file-path="activeFile.path"
              :read-only="true"
              :word-wrap="false"
            />
          </div>
        </template>
        <div v-else class="empty-output" data-testid="doggen-empty">
          <IconFile class="empty-icon" />
          <div>左侧填写表结构并点击「生成代码」，这里会展示当前模板的渲染结果</div>
          <div class="empty-sub">支持 DDL / SELECT / CREATE / INSERT SQL 与 JSON；每个模板生成一个文件，可打包成 ZIP</div>
        </div>
      </section>
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, watch } from 'vue'
import { Message } from '@arco-design/web-vue'
import { IconCaretDown, IconCaretRight, IconFile, IconSearch } from '@arco-design/web-vue/es/icon'
import CodePreviewEditor from './editor-stub.vue'
import {
  DEFAULT_OPTIONS,
  defaultTemplateName,
  deriveReturnUtil,
  findTemplate,
  flattenTemplates,
  formatZipName,
  groupLabel,
  historyKey,
  historyLabel,
  languageOf,
  loadStoredHistory,
  loadStoredOptions,
  loadStoredTemplate,
  mergeOptions,
  previewFileName,
  pushHistory,
  saveStoredHistory,
  saveStoredOptions,
  saveStoredTemplate,
  summarizeResult,
  templateStats,
  validateInput,
  visibleTemplateGroups,
} from './doggen.js'

const FALLBACK_LISTS = {
  dataTypes: [
    { value: 'sql', label: 'DDL SQL' },
    { value: 'select-sql', label: 'SELECT SQL' },
    { value: 'create-sql', label: 'CREATE SQL' },
    { value: 'insert-sql', label: 'INSERT SQL' },
    { value: 'json', label: 'JSON' },
  ],
  nameCaseTypes: [
    { value: 'CamelCase', label: '小驼峰 camelCase' },
    { value: 'UnderScoreCase', label: '下划线 snake_case' },
    { value: 'UpperUnderScoreCase', label: '大写下划线 UPPER_SNAKE' },
  ],
  tinyintTransTypes: [
    { value: 'int', label: 'Integer / int' },
    { value: 'byte', label: 'Byte' },
    { value: 'boolean', label: 'Boolean' },
  ],
  timeTransTypes: [
    { value: 'Date', label: 'java.util.Date' },
    { value: 'LocalDateTime', label: 'LocalDateTime' },
  ],
}

const DEFAULT_LEFT_WIDTH = 460
const MIN_LEFT_WIDTH = 340
const MAX_LEFT_WIDTH = 680

const hasApi = ref(false)
const defaults = ref(null)
const optionLists = reactive({ ...FALLBACK_LISTS })
const samples = ref({})
const groups = ref([])
const leftWidth = ref(DEFAULT_LEFT_WIDTH)
const resizing = ref(false)
const tableSql = ref('')
const options = reactive({ ...DEFAULT_OPTIONS })
const generating = ref(false)
const exporting = ref(false)
const writingDir = ref(false)
const files = ref([])
const classInfo = ref(null)
const resultMeta = reactive({ className: '', tableName: '', dataType: 'sql' })
const activeTemplate = ref('')
const errorMessage = ref('')
const templateSearch = ref('')
const legacyOpen = ref(false)
const openGroups = ref(new Set())
const history = ref([])
const copiedTip = ref(false)

let mounted = true
let apiTimer = null
let resizeStartX = 0
let resizeStartWidth = DEFAULT_LEFT_WIDTH
let copiedTimer = null

const allTemplates = computed(() => flattenTemplates(groups.value))
const stats = computed(() => templateStats(groups.value))
const activeMeta = computed(() => allTemplates.value.find((item) => item.name === activeTemplate.value) || null)
const activeFile = computed(() => {
  const name = activeTemplate.value
  return files.value.find((item) => (item.template || item.name) === name) || null
})
const displayContent = computed(() => (activeFile.value ? String(activeFile.value.content || '').trim() : ''))
const visibleGroups = computed(() => visibleTemplateGroups(groups.value, {
  keyword: templateSearch.value,
  legacyOpen: legacyOpen.value,
}))
const searching = computed(() => Boolean(templateSearch.value.trim()))
const inputLanguage = computed(() => (options.dataType === 'json' ? 'json' : 'sql'))
const resultSummary = computed(() => {
  if (!files.value.length) return null
  return summarizeResult({
    classInfo: classInfo.value,
    files: files.value,
    className: resultMeta.className,
    tableName: resultMeta.tableName,
  })
})

const pywebviewApi = () => (typeof window !== 'undefined' ? window.pywebview?.api : null)

const waitForApi = () => new Promise((resolve) => {
  const ready = () => typeof pywebviewApi()?.dogGen === 'function'
  if (ready()) {
    resolve(true)
    return
  }
  let tries = 0
  apiTimer = window.setInterval(() => {
    tries += 1
    if (ready()) {
      window.clearInterval(apiTimer)
      apiTimer = null
      resolve(true)
    } else if (tries >= 30) {
      window.clearInterval(apiTimer)
      apiTimer = null
      resolve(false)
    }
  }, 100)
})

const callApi = async (action, payload) => {
  const api = pywebviewApi()
  if (typeof api?.dogGen !== 'function') return { ok: false, kind: 'ipc', message: '尚未连接桌面端接口' }
  try {
    const res = await api.dogGen(action, payload)
    return res && typeof res === 'object' ? res : { ok: false, kind: 'ipc', message: '接口返回为空' }
  } catch (err) {
    return { ok: false, kind: 'ipc', message: err?.message || String(err) }
  }
}

const groupLabelOf = (group) => groupLabel(group)

const isGroupOpen = (group) => searching.value || openGroups.value.has(group.group)

const toggleGroup = (group) => {
  if (searching.value) return
  const next = new Set(openGroups.value)
  if (next.has(group.group)) next.delete(group.group)
  else next.add(group.group)
  openGroups.value = next
}

const previewName = (tpl) => previewFileName(tpl, resultMeta.className || 'ClassName')

const historyKeyOf = (item) => historyKey(item)

const historyLabelOf = (item) => historyLabel(item)

const selectTemplate = (name) => {
  if (!name) return
  activeTemplate.value = name
  saveStoredTemplate(window.localStorage, name)
  const meta = allTemplates.value.find((item) => item.name === name)
  if (meta?.tier === 'legacy') legacyOpen.value = true
}

const toggleLegacy = () => {
  legacyOpen.value = !legacyOpen.value
  if (legacyOpen.value) {
    const next = new Set(openGroups.value)
    for (const group of groups.value) {
      if (group.tier === 'legacy') next.add(group.group)
    }
    openGroups.value = next
  }
}

const fillSample = async () => {
  const sample = samples.value[options.dataType] || samples.value.sql || ''
  if (!sample) {
    Message.warning('示例内容尚未加载')
    return
  }
  tableSql.value = sample
  await generate({ notify: false })
}

const clearInput = () => {
  tableSql.value = ''
  errorMessage.value = ''
}

const resetOptions = () => {
  const keepDataType = options.dataType
  const base = defaults.value?.options || DEFAULT_OPTIONS
  Object.assign(options, mergeOptions(base, { ...base, dataType: keepDataType }))
  options.dataType = keepDataType
  saveStoredOptions(window.localStorage, options)
  Message.success('已恢复默认设置')
}

const ensureTemplateSelection = () => {
  const names = new Set(files.value.map((item) => item.template || item.name))
  if (activeTemplate.value && names.has(activeTemplate.value)) return
  const plus = files.value.find((item) => (item.template || item.name) === 'plusentity')
  activeTemplate.value = plus?.template || files.value[0]?.template || files.value[0]?.name || activeTemplate.value || defaultTemplateName(groups.value)
}

const generate = async ({ notify = true } = {}) => {
  if (generating.value) return false
  const invalid = validateInput(tableSql.value, options.dataType)
  if (invalid) {
    errorMessage.value = invalid
    if (notify) Message.warning(invalid)
    return false
  }
  generating.value = true
  errorMessage.value = ''
  try {
    const res = await callApi('generate', { tableSql: tableSql.value, options: { ...options } })
    if (!res?.ok) {
      errorMessage.value = res?.message || '生成失败'
      if (notify) Message.error(errorMessage.value)
      return false
    }
    files.value = Array.isArray(res.files) ? res.files : []
    classInfo.value = res.classInfo || null
    resultMeta.className = res.className || res.classInfo?.className || ''
    resultMeta.tableName = res.tableName || res.classInfo?.tableName || ''
    resultMeta.dataType = res.dataType || options.dataType
    if (!files.value.length) {
      errorMessage.value = '没有生成任何模板文件'
      if (notify) Message.warning(errorMessage.value)
      return false
    }
    ensureTemplateSelection()
    saveStoredOptions(window.localStorage, options)
    saveStoredTemplate(window.localStorage, activeTemplate.value)
    history.value = pushHistory(history.value, {
      tableName: resultMeta.tableName,
      className: resultMeta.className,
      dataType: options.dataType,
      tableSql: tableSql.value,
      options: { ...options },
    })
    saveStoredHistory(window.sessionStorage, history.value)
    if (notify) Message.success(`已生成 ${files.value.length} 个模板文件`)
    return true
  } finally {
    generating.value = false
  }
}

const restoreHistory = async (item) => {
  if (!item?.tableSql) return
  tableSql.value = item.tableSql
  const base = defaults.value?.options || DEFAULT_OPTIONS
  const merged = mergeOptions(base, { ...(item.options || {}), dataType: item.dataType || 'sql' })
  merged.dataType = item.dataType || 'sql'
  Object.assign(options, merged)
  const ok = await generate({ notify: false })
  if (ok) Message.success(`已切换到 ${historyLabel(item)}`)
}

const fallbackCopy = (text) => {
  const area = document.createElement('textarea')
  area.value = text
  area.setAttribute('readonly', '')
  area.style.position = 'fixed'
  area.style.left = '-9999px'
  document.body.appendChild(area)
  area.select()
  let ok = false
  try {
    ok = document.execCommand('copy')
  } catch {
    ok = false
  }
  document.body.removeChild(area)
  return ok
}

const copyOutput = async () => {
  const text = displayContent.value
  if (!text) {
    Message.warning('当前模板输出为空')
    return
  }
  let ok = false
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text)
      ok = true
    }
  } catch {
    ok = false
  }
  if (!ok) ok = fallbackCopy(text)
  if (!ok) {
    Message.error('复制失败，请手动选择代码复制')
    return
  }
  copiedTip.value = true
  if (copiedTimer) window.clearTimeout(copiedTimer)
  copiedTimer = window.setTimeout(() => { copiedTip.value = false }, 1600)
  Message.success('已复制当前模板代码')
}

const downloadZip = async () => {
  if (exporting.value || writingDir.value) return
  if (!files.value.length) {
    Message.warning('请先生成代码')
    return
  }
  const saveFile = pywebviewApi()?.saveFile
  if (typeof saveFile !== 'function') {
    Message.error('当前客户端不支持保存文件对话框')
    return
  }
  let target = ''
  try {
    target = await saveFile(formatZipName(resultMeta.className), ['ZIP (*.zip)'])
  } catch (err) {
    Message.error(err?.message || '打开保存对话框失败')
    return
  }
  if (!target) return
  exporting.value = true
  try {
    const res = await callApi('export', { tableSql: tableSql.value, options: { ...options }, path: target })
    if (!res?.ok) {
      Message.error(res?.message || '导出失败')
      return
    }
    Message.success(`已导出 ${res.fileCount} 个模板文件${res.certificate ? ' + 认证书' : ''}：${res.path}`)
  } finally {
    exporting.value = false
  }
}

const writeToFolder = async () => {
  if (writingDir.value || exporting.value) return
  if (!files.value.length) {
    Message.warning('请先生成代码')
    return
  }
  const openFolder = pywebviewApi()?.openFolder
  if (typeof openFolder !== 'function') {
    Message.error('当前客户端不支持选择文件夹')
    return
  }
  let target = ''
  try {
    target = await openFolder()
  } catch (err) {
    Message.error(err?.message || '打开文件夹选择框失败')
    return
  }
  if (!target) return
  writingDir.value = true
  try {
    const res = await callApi('writeDir', { tableSql: tableSql.value, options: { ...options }, path: target })
    if (!res?.ok) {
      Message.error(res?.message || '写入失败')
      return
    }
    Message.success(
      `已写入 ${res.fileCount} 个模板文件${res.certificate ? ' + 认证书' : ''}：${res.path}`
      + `（新建 ${res.created}，覆盖 ${res.overwritten}）`,
    )
  } finally {
    writingDir.value = false
  }
}

const startResize = (event) => {
  resizing.value = true
  resizeStartX = event.clientX
  resizeStartWidth = leftWidth.value
  document.body.style.cursor = 'col-resize'
  document.body.style.userSelect = 'none'
  window.addEventListener('mousemove', onResizeMove)
  window.addEventListener('mouseup', stopResize)
}

const onResizeMove = (event) => {
  if (!resizing.value) return
  const next = resizeStartWidth + (event.clientX - resizeStartX)
  const shell = document.querySelector('.dg-shell')
  const maxByShell = shell ? Math.max(MIN_LEFT_WIDTH, Math.min(MAX_LEFT_WIDTH, shell.clientWidth - 540)) : MAX_LEFT_WIDTH
  leftWidth.value = Math.max(MIN_LEFT_WIDTH, Math.min(maxByShell, next))
}

const stopResize = () => {
  resizing.value = false
  document.body.style.cursor = ''
  document.body.style.userSelect = ''
  window.removeEventListener('mousemove', onResizeMove)
  window.removeEventListener('mouseup', stopResize)
}

watch(
  () => options.returnUtilSuccess,
  (value, oldValue) => {
    if (!options.returnUtil || options.returnUtil === deriveReturnUtil(oldValue)) {
      options.returnUtil = deriveReturnUtil(value)
    }
  },
)

const loadPage = async () => {
  hasApi.value = await waitForApi()
  if (!mounted || !hasApi.value) return
  const [defRes, tplRes] = await Promise.all([callApi('defaults'), callApi('templates')])
  if (!mounted) return
  if (!defRes?.ok) {
    errorMessage.value = defRes?.message || '读取默认配置失败'
  } else {
    defaults.value = defRes
    if (defRes.optionLists) Object.assign(optionLists, defRes.optionLists)
    samples.value = defRes.samples || {}
    const stored = loadStoredOptions(window.localStorage, defRes.options || DEFAULT_OPTIONS)
    Object.assign(options, mergeOptions(defRes.options || DEFAULT_OPTIONS, stored))
    options.dataType = 'sql'
  }
  if (!tplRes?.ok) {
    errorMessage.value = errorMessage.value || tplRes?.message || '读取模板清单失败'
  } else {
    groups.value = Array.isArray(tplRes.groups) ? tplRes.groups : []
    const opened = new Set()
    for (const group of groups.value) opened.add(group.group)
    openGroups.value = opened
    options.dataType = 'sql'
    const storedTpl = loadStoredTemplate(window.localStorage)
    if (storedTpl && findTemplate(groups.value, storedTpl)) {
      activeTemplate.value = storedTpl
      const meta = findTemplate(groups.value, storedTpl)
      if (meta?.tier === 'legacy') legacyOpen.value = true
    } else {
      activeTemplate.value = defaultTemplateName(groups.value)
    }
  }
  history.value = loadStoredHistory(window.sessionStorage)
  if (!tableSql.value) tableSql.value = samples.value.sql || ''
  if (hasApi.value && tableSql.value && groups.value.length) await generate({ notify: false })
}

onMounted(() => { loadPage() })

onBeforeUnmount(() => {
  mounted = false
  if (apiTimer) window.clearInterval(apiTimer)
  if (copiedTimer) window.clearTimeout(copiedTimer)
  stopResize()
})
</script>

<style scoped>
.dg-shell {
  display: flex;
  height: calc(100vh - 175px);
  min-height: 660px;
  margin-top: 8px;
  overflow: hidden;
  border: 1px solid var(--color-border-2);
  border-radius: 8px;
  background: var(--color-bg-2);
}

.dg-left {
  display: flex;
  flex: 0 0 auto;
  flex-direction: column;
  min-width: 340px;
  max-width: 680px;
  min-height: 0;
  overflow: hidden;
}

.dg-card {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

.input-card {
  flex: 0 0 auto;
  border-bottom: 1px solid var(--color-border-2);
}

.options-card {
  flex: 1 1 0;
}

.pane-head {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
  box-sizing: border-box;
  min-height: 38px;
  padding: 6px 12px;
  border-bottom: 1px solid var(--color-border-2);
  background: var(--color-fill-2);
}

.pane-title {
  font-size: 13px;
  font-weight: 600;
  color: var(--color-text-1);
  white-space: nowrap;
}

.pane-hint {
  font-size: 12px;
  color: var(--color-text-3);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.spacer {
  flex: 1 1 auto;
  min-width: 0;
}

.datatype-select {
  width: 138px;
}

.input-editor {
  position: relative;
  height: 228px;
  min-height: 190px;
  padding: 6px;
  box-sizing: border-box;
}

.input-editor :deep(.code-preview-editor) {
  width: 100%;
  height: 100%;
  min-height: 0;
  border-radius: 4px;
  overflow: hidden;
}

.editor-placeholder {
  position: absolute;
  top: 24px;
  left: 24px;
  max-width: calc(100% - 48px);
  pointer-events: none;
  font-size: 13px;
  line-height: 22px;
  color: var(--color-text-3);
}

.input-actions {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-top: 1px solid var(--color-border-2);
  background: var(--color-bg-2);
}

.result-summary {
  max-width: 220px;
  overflow: hidden;
  font-size: 12px;
  color: var(--color-text-2);
  text-overflow: ellipsis;
  white-space: nowrap;
}

.history-row {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 6px;
  padding: 0 12px 8px;
  overflow-x: auto;
  white-space: nowrap;
}

.history-label {
  flex: 0 0 auto;
  font-size: 12px;
  color: var(--color-text-3);
}

.history-chip {
  flex: 0 0 auto;
  padding: 1px 8px;
  border: 1px solid var(--color-border-2);
  border-radius: 10px;
  background: var(--color-bg-2);
  color: var(--color-text-2);
  font-size: 12px;
  line-height: 18px;
  cursor: pointer;
}

.history-chip:hover {
  border-color: rgb(var(--primary-4));
  color: rgb(var(--primary-6));
}

.error-bar {
  flex: 0 0 auto;
  padding: 8px 12px;
  border-top: 1px solid rgba(var(--danger-6), 0.3);
  background: rgba(var(--danger-6), 0.08);
  color: rgb(var(--danger-6));
  font-size: 12px;
  line-height: 1.5;
  word-break: break-word;
}

.options-scroll {
  flex: 1 1 0;
  min-height: 0;
  padding: 10px 12px 14px;
  overflow: auto;
}

.options-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 10px;
}

.form-field {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
  font-size: 12px;
  color: var(--color-text-2);
}

.form-field.span2 {
  grid-column: span 2;
}

.form-field :deep(.arco-select-view-single) {
  width: 100%;
}

.switch-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px 8px;
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px dashed var(--color-border-2);
}

.switch-item {
  display: flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
  font-size: 12px;
  color: var(--color-text-1);
  cursor: pointer;
  white-space: nowrap;
}

.opt-note {
  margin-top: 12px;
  padding-top: 10px;
  border-top: 1px dashed var(--color-border-2);
  font-size: 12px;
  line-height: 1.65;
  color: var(--color-text-3);
}

.dg-splitter {
  position: relative;
  display: flex;
  flex: 0 0 8px;
  align-items: center;
  justify-content: center;
  width: 8px;
  cursor: col-resize;
  background: var(--color-fill-2);
  border-left: 1px solid var(--color-border-2);
  border-right: 1px solid var(--color-border-2);
  box-sizing: border-box;
}

.dg-splitter:hover,
.dg-splitter.dragging {
  background: rgba(var(--primary-6), 0.12);
}

.grip {
  display: flex;
  flex-direction: column;
  gap: 2px;
  pointer-events: none;
}

.grip i {
  display: block;
  width: 2px;
  height: 2px;
  border-radius: 50%;
  background: var(--color-text-3);
}

.dg-right {
  display: flex;
  flex: 1 1 0;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}

.tpl-pane {
  display: flex;
  flex: 0 0 244px;
  flex-direction: column;
  width: 244px;
  min-height: 0;
  border-right: 1px solid var(--color-border-2);
  background: var(--color-bg-2);
}

.tpl-head {
  gap: 6px;
}

.tpl-search {
  width: 98px;
  flex: 0 0 98px;
}

.legacy-toggle {
  flex: 0 0 auto;
  display: block;
  width: calc(100% - 16px);
  margin: 8px 8px 2px;
  padding: 5px 8px;
  border: 1px dashed var(--color-border-2);
  border-radius: 6px;
  background: transparent;
  color: var(--color-text-2);
  font-size: 12px;
  line-height: 18px;
  cursor: pointer;
}

.legacy-toggle:hover {
  border-color: rgb(var(--primary-4));
  color: rgb(var(--primary-6));
}

.tpl-groups {
  flex: 1 1 0;
  min-height: 0;
  padding: 4px 0 10px;
  overflow: auto;
}

.tpl-empty {
  padding: 24px 12px;
  text-align: center;
  font-size: 12px;
  color: var(--color-text-3);
}

.tpl-group-head {
  display: flex;
  align-items: center;
  gap: 4px;
  padding: 5px 10px;
  font-size: 12px;
  color: var(--color-text-2);
  cursor: pointer;
  user-select: none;
}

.tpl-group-head:hover {
  background: var(--color-fill-2);
}

.caret {
  flex: 0 0 auto;
  font-size: 12px;
  color: var(--color-text-3);
}

.group-label {
  flex: 0 0 auto;
  font-weight: 600;
  color: var(--color-text-1);
}

.group-raw {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: Consolas, Monaco, monospace;
  font-size: 11px;
  color: var(--color-text-3);
}

.group-count {
  flex: 0 0 auto;
  font-size: 11px;
  color: var(--color-text-3);
}

.tpl-row {
  display: flex;
  flex-direction: column;
  align-items: flex-start;
  gap: 1px;
  box-sizing: border-box;
  width: 100%;
  padding: 4px 10px 4px 24px;
  border: none;
  background: transparent;
  color: var(--color-text-1);
  text-align: left;
  font-size: 12px;
  cursor: pointer;
}

.tpl-row:hover {
  background: var(--color-fill-2);
}

.tpl-row.active {
  background: rgba(var(--primary-6), 0.12);
  box-shadow: inset 2px 0 0 rgb(var(--primary-6));
}

.tpl-row.active .tpl-name {
  color: rgb(var(--primary-6));
  font-weight: 600;
}

.tpl-name {
  font-family: Consolas, Monaco, monospace;
  line-height: 18px;
}

.tpl-file {
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 11px;
  color: var(--color-text-3);
}

.output-pane {
  display: flex;
  flex: 1 1 0;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  overflow: hidden;
}

.output-head {
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 8px;
  box-sizing: border-box;
  min-height: 38px;
  padding: 6px 10px;
  border-bottom: 1px solid var(--color-border-2);
  background: var(--color-fill-2);
}

.output-title {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}

.output-title strong {
  font-family: Consolas, Monaco, monospace;
  font-size: 13px;
  white-space: nowrap;
}

.output-path {
  max-width: 280px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: Consolas, Monaco, monospace;
  font-size: 12px;
  color: var(--color-text-3);
}

.output-tier {
  flex: 0 0 auto;
  padding: 0 6px;
  border: 1px solid rgba(var(--primary-6), 0.35);
  border-radius: 4px;
  font-size: 11px;
  line-height: 18px;
  color: rgb(var(--primary-6));
  background: rgba(var(--primary-6), 0.08);
}

.output-tier.legacy {
  border-color: var(--color-border-2);
  color: var(--color-text-3);
  background: var(--color-bg-2);
}

.output-editor {
  flex: 1 1 0;
  min-height: 0;
  padding: 6px;
  overflow: hidden;
  box-sizing: border-box;
}

.output-editor :deep(.code-preview-editor) {
  width: 100%;
  height: 100%;
  min-height: 0;
  border-radius: 4px;
  overflow: hidden;
}

.empty-output {
  display: flex;
  flex: 1;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 8px;
  padding: 24px;
  text-align: center;
  font-size: 13px;
  color: var(--color-text-2);
}

.empty-icon {
  font-size: 28px;
  color: var(--color-text-3);
}

.empty-sub {
  font-size: 12px;
  color: var(--color-text-3);
}
</style>