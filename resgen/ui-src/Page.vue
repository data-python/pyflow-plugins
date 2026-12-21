<template>
  <Alert type="info" closable>
    复刻 resource2code 的 AI 代码生成方案：<strong>资源 + 规则 + LLM = 代码</strong>。左栏挑数据表 / 源码文件作为资源，右栏选规则并写提示词，交给本机 AI 生成文件列表，逐个确认路径后应用写入。
    复用「应用设置」里的 AI 配置与已保存的 MySQL 连接；上游支持 5 种数据库，本页只接 MySQL；规则与配置存在本机 resgen.sqlite3。
  </Alert>

  <Alert v-if="!hasApi" type="warning" class="api-warning" data-testid="rs-no-api">
    当前不在桌面端或接口尚未就绪，资源代码生成只在 pyflow 桌面客户端可用。
  </Alert>

  <div class="rs-shell" data-testid="rs-page">
    <aside class="rs-left" :style="{ width: leftWidth + 'px' }">
      <div class="explorer-head">
        <div class="explorer-title">
          <strong>资源</strong>
          <span class="hint">点表 / 文件加入依赖资源</span>
        </div>
        <Input
          v-model="searchQuery"
          size="small"
          allow-clear
          placeholder="搜索表 / 文件"
          data-testid="rs-search"
        >
          <template #prefix><IconSearch /></template>
        </Input>
      </div>

      <div v-if="showSourceForm" class="source-form" data-testid="rs-source-form">
        <div class="source-form-head">
          <strong>{{ sourceForm.id ? '编辑数据源' : '新增数据源' }}</strong>
          <span class="spacer"></span>
          <Button size="mini" type="text" data-testid="rs-source-close" @click="closeSourceForm">收起</Button>
        </div>
        <div class="source-grid">
          <label class="form-field">
            <span>连接名</span>
            <Input v-model.trim="sourceForm.name" size="mini" placeholder="如：本地测试库" data-testid="rs-source-name" />
          </label>
          <label class="form-field">
            <span>主机</span>
            <Input v-model.trim="sourceForm.host" size="mini" placeholder="127.0.0.1" data-testid="rs-source-host" />
          </label>
          <label class="form-field">
            <span>端口</span>
            <Input v-model.trim="sourceForm.port" size="mini" placeholder="3306" data-testid="rs-source-port" />
          </label>
          <label class="form-field">
            <span>数据库</span>
            <Input v-model.trim="sourceForm.database" size="mini" placeholder="demo" data-testid="rs-source-database" />
          </label>
          <label class="form-field">
            <span>用户名</span>
            <Input v-model.trim="sourceForm.user" size="mini" placeholder="root" data-testid="rs-source-user" />
          </label>
          <label class="form-field">
            <span>密码</span>
            <Input v-model="sourceForm.password" size="mini" type="password" show-password placeholder="编辑时留空沿用原密码" data-testid="rs-source-password" />
          </label>
        </div>
        <button type="button" class="adv-toggle" data-testid="rs-source-adv" @click="showSourceAdvanced = !showSourceAdvanced">
          <span class="caret">{{ showSourceAdvanced ? '▾' : '▸' }}</span>高级（SSL）
        </button>
        <div v-if="showSourceAdvanced" class="source-grid adv-grid">
          <label class="form-field">
            <span>SSL 模式</span>
            <Select v-model="sourceForm.sslMode" size="mini" data-testid="rs-source-sslmode">
              <Option value="auto">自动</Option>
              <Option value="disable">关闭</Option>
              <Option value="require">必须</Option>
              <Option value="verify_ca">校验 CA</Option>
              <Option value="verify_identity">校验主机名</Option>
            </Select>
          </label>
          <label class="form-field">
            <span>CA 证书路径</span>
            <Input v-model.trim="sourceForm.sslCa" size="mini" placeholder="verify_ca 时填写" data-testid="rs-source-sslca" />
          </label>
        </div>
        <div class="source-actions">
          <Button size="mini" :loading="testingSource" data-testid="rs-source-test" @click="testSource">测试连接</Button>
          <Button size="mini" type="primary" :loading="savingSource" data-testid="rs-source-save" @click="saveSource">保存数据源</Button>
          <Button
            v-if="sourceForm.id"
            size="mini"
            status="danger"
            data-testid="rs-source-delete"
            @click="deleteSource"
          >
            {{ confirmDeleteSource ? '确认删除？' : '删除数据源' }}
          </Button>
        </div>
        <div v-if="sourceNote" class="note" :class="sourceNote.ok ? 'ok' : 'bad'" data-testid="rs-source-note">{{ sourceNote.text }}</div>
        <div v-if="sourceForm.id" class="hint">密码留空表示沿用原密码；测试连接请重新输入密码。</div>
      </div>

      <div class="tree-wrap" data-testid="rs-tree">
        <div
          v-for="row in visibleRows"
          :key="row.node.id"
          class="tree-row"
          :class="['kind-' + row.node.kind, { active: isActiveResource(row.node), folder: row.node.isFolder && row.node.kind !== 'database-root' && row.node.kind !== 'source-root' }]"
          :style="{ paddingLeft: 8 + row.depth * 14 + 'px' }"
          :data-testid="rowTestId(row.node)"
          :title="row.node.isFolder ? '' : '点击加入依赖资源'"
          @click="onNodeClick(row.node)"
        >
          <IconCaretDown v-if="row.hasChildren && isExpanded(row.node)" class="caret" />
          <IconCaretRight v-else-if="row.hasChildren" class="caret" />
          <span v-else class="caret-space"></span>
          <component :is="nodeIcon(row.node)" class="node-icon" />
          <span class="node-label" :class="{ 'node-hint': row.node.kind === 'hint' }">{{ row.node.label }}</span>
          <span v-if="row.node.kind === 'table' || row.node.kind === 'file'" class="node-op">{{ isActiveResource(row.node) ? '已加入' : '＋' }}</span>

          <template v-if="row.node.kind === 'database-root'">
            <Button size="mini" type="text" title="新增数据源" data-testid="rs-add-db" @click.stop="openAddSource">
              <IconPlus />
            </Button>
            <Button size="mini" type="text" title="刷新资源" data-testid="rs-refresh-explorer" @click.stop="refreshExplorer">
              <IconRefresh />
            </Button>
          </template>
          <template v-else-if="row.node.kind === 'source-root'">
            <Button size="mini" type="text" title="选择 / 更换源码目录" data-testid="rs-root-pick" @click.stop="pickRootDir">
              <IconFolder />
            </Button>
            <Button size="mini" type="text" title="重新读取源码目录" data-testid="rs-refresh-files" @click.stop="loadFileTree">
              <IconRefresh />
            </Button>
          </template>
          <template v-else-if="row.node.kind === 'database'">
            <Button
              size="mini"
              type="text"
              title="编辑数据源"
              :data-testid="'rs-edit-db-' + row.node.profile.id"
              @click.stop="openEditSource(row.node.profile)"
            >
              <IconEdit />
            </Button>
          </template>
        </div>
        <div v-if="treeLoading" class="tree-hint">读取源码目录…</div>
        <div v-if="treeMessage" class="tree-hint error-text">{{ treeMessage }}</div>
        <div v-if="treeTruncated" class="tree-hint" data-testid="rs-tree-truncated">目录节点超过上限，已截断显示</div>
        <div v-if="sourceError" class="tree-hint error-text">{{ sourceError }}</div>
      </div>
    </aside>

    <div
      class="rs-splitter"
      role="separator"
      aria-orientation="vertical"
      aria-label="调整左右面板宽度"
      title="拖动调整宽度，双击复位"
      data-testid="rs-splitter"
      @pointerdown="startResize"
      @dblclick="resetSplit"
    >
      <span class="grip"></span>
    </div>

    <main class="rs-right">
      <div class="mode-bar">
        <div class="mode-tabs">
          <button
            type="button"
            class="mode-tab"
            :class="{ active: mode === 'gen' }"
            data-testid="rs-mode-gen"
            @click="mode = 'gen'"
          >
            代码生成
            <Tag v-if="running" size="mini" color="arcoblue">执行中</Tag>
            <Tag v-else-if="taskStatus === 'completed'" size="mini" color="green">{{ files.length }} 个文件</Tag>
          </button>
          <button
            type="button"
            class="mode-tab"
            :class="{ active: mode === 'rules' }"
            data-testid="rs-mode-rules"
            @click="mode = 'rules'"
          >
            规则管理
            <Tag size="mini">{{ rules.length }}</Tag>
          </button>
        </div>
        <span class="spacer"></span>
        <div class="llm-pill" :class="{ off: !llm?.configured }" data-testid="rs-llm-status">
          <template v-if="llm?.configured">AI 已配置 · {{ llm.model }} · {{ llm.baseUrl }}</template>
          <template v-else>未配置 AI API key</template>
          <button type="button" class="link-btn" data-testid="rs-refresh-llm" @click="refreshLlmStatus">刷新</button>
          <button v-if="!llm?.configured" type="button" class="link-btn" data-testid="rs-go-settings" @click="goSettings">去设置</button>
        </div>
      </div>

      <div v-if="mode === 'gen'" class="gen-pane" data-testid="rs-gen">
        <section class="card">
          <div class="card-head">
            <strong>代码生成任务</strong>
            <span class="hint">资源 + 规则 + LLM = 代码</span>
            <span class="spacer"></span>
            <Button
              type="primary"
              size="small"
              :loading="running"
              :disabled="!hasApi || running"
              data-testid="rs-run"
              @click="runTask"
            >
              执行任务
            </Button>
            <Button
              v-if="running"
              status="danger"
              size="small"
              data-testid="rs-cancel"
              @click="cancelTask"
            >
              取消任务
            </Button>
          </div>

          <div class="form-body">
            <label class="form-label" for="rs-question-input">代码生成提示词</label>
            <Textarea
              id="rs-question-input"
              v-model="question"
              :auto-size="{ minRows: 3, maxRows: 6 }"
              placeholder="描述要生成的代码，例如：按规则为 sys_user 生成 DO、DTO、Converter、Mapper、Service、Controller"
              data-testid="rs-question"
            />

            <div class="field-head">
              <strong>自定义规则</strong>
              <span class="hint">勾选后随问题一起发给 LLM；点规则名预览内容</span>
            </div>
            <div class="rules-grid" data-testid="rs-rule-list">
              <div
                v-for="rule in rules"
                :key="rule.id"
                class="rule-item"
                :class="{ checked: sampleIds.includes(rule.id) }"
              >
                <Checkbox
                  :model-value="sampleIds.includes(rule.id)"
                  :data-testid="'rs-rule-' + rule.id"
                  @change="(checked) => onRuleCheck(rule.id, checked)"
                />
                <span
                  class="rule-name"
                  :data-testid="'rs-rule-name-' + rule.id"
                  @click="togglePreviewRule(rule.id)"
                >{{ rule.name }}</span>
                <Tag v-if="rule.builtin" size="mini">内置</Tag>
              </div>
              <span v-if="!rules.length" class="empty-hint">暂无规则，请到「规则管理」添加</span>
            </div>
            <div v-if="previewRule" class="rule-preview" data-testid="rs-rule-preview">
              <div class="rule-preview-head">
                <strong>{{ previewRule.name }}</strong>
                <span class="spacer"></span>
                <Button size="mini" @click="previewRuleId = ''">收起</Button>
              </div>
              <pre class="rule-preview-body">{{ previewRule.content }}</pre>
            </div>

            <div class="field-head">
              <strong>依赖资源</strong>
              <span class="hint">点击左侧资源树中的表 / 文件加入；当前 {{ resources.length }} 项</span>
            </div>
            <div class="resource-tags" data-testid="rs-resources">
              <Tag
                v-for="(item, index) in resources"
                :key="resourceKey(item)"
                closable
                size="small"
                :color="item.resourceType === 'table' ? 'green' : 'arcoblue'"
                :data-testid="'rs-resource-tag-' + index"
                @close="removeResourceAt(index)"
              >
                {{ resourceLabel(item) }}
              </Tag>
              <span v-if="!resources.length" class="empty-hint">尚未添加依赖资源</span>
            </div>

            <div class="option-row">
              <Checkbox v-model="autoDetectDir" data-testid="rs-auto-dir">自动判断生成目录</Checkbox>
              <span class="hint">让 AI 依据源码目录结构推导文件落点；不勾选时不发送目录结构</span>
            </div>
            <div class="option-row">
              <span class="label">源码目录</span>
              <span class="mono path-text" data-testid="rs-root-path">{{ rootSourcePath || '未选择' }}</span>
              <Button size="mini" data-testid="rs-pick-root" @click="pickRootDir">选择目录</Button>
            </div>
            <div class="option-row">
              <span class="label">最大输出 Token</span>
              <InputNumber
                v-model="maxTokens"
                size="mini"
                :min="maxTokensRange[0]"
                :max="maxTokensRange[1]"
                :step="512"
                style="width: 130px"
                data-testid="rs-max-tokens"
              />
              <span class="hint">范围 {{ maxTokensRange[0] }}–{{ maxTokensRange[1] }}，默认 4096；大文件可调大</span>
            </div>
            <div v-if="runError" class="error-text" data-testid="rs-run-error">{{ runError }}</div>
          </div>
        </section>

        <section v-if="logs.length" class="card" data-testid="rs-console">
          <div class="card-head">
            <strong>控制台</strong>
            <Tag size="mini" :color="statusColor">{{ statusLabel(taskStatus) }}</Tag>
            <span class="hint">{{ logs.length }} 条日志</span>
          </div>
          <div ref="logBox" class="log-box">
            <div
              v-for="(item, index) in logs"
              :key="index"
              class="log-row"
              :class="'log-' + String(item.level || 'Info').toLowerCase()"
            >
              <span class="log-time">{{ formatLogTime(item.timestamp) }}</span>
              <span class="log-level">{{ item.level }}</span>
              <span class="log-msg">{{ item.message }}</span>
            </div>
          </div>
        </section>

        <section v-if="files.length" class="card" data-testid="rs-result">
          <div class="card-head">
            <strong>生成结果</strong>
            <span class="hint">{{ files.length }} 个文件 · 已应用 {{ appliedFiles }} 个</span>
            <span class="hint">路径可改；覆盖已有文件需 4 秒内二次确认</span>
          </div>
          <div class="file-list">
            <div
              v-for="(file, index) in files"
              :key="index"
              class="file-item"
              :class="{ applied: file.applied, active: activeFileIndex === index }"
              :data-testid="'rs-file-' + index"
            >
              <div class="file-row">
                <span class="file-name mono" :title="file.name">{{ file.name }}</span>
                <Input
                  v-model.trim="file.path"
                  size="small"
                  class="path-input"
                  placeholder="文件绝对路径"
                  :disabled="file.applied"
                  :data-testid="'rs-path-' + index"
                  @input="confirmOverwriteIndex = -1"
                />
                <Button size="mini" :disabled="file.applied" :data-testid="'rs-pick-' + index" @click="chooseFolderFor(index)">选择目录</Button>
                <Tag size="mini" :color="file.applied ? 'green' : 'gray'">{{ file.applied ? '已应用' : '待应用' }}</Tag>
                <Button
                  size="mini"
                  :type="confirmOverwriteIndex === index ? 'primary' : 'outline'"
                  :status="confirmOverwriteIndex === index ? 'warning' : 'normal'"
                  :disabled="file.applied"
                  :loading="applyingIndex === index"
                  :data-testid="'rs-apply-' + index"
                  @click="applyFile(index)"
                >
                  {{ file.applied ? '已应用' : (confirmOverwriteIndex === index ? '确认覆盖？' : '应用') }}
                </Button>
                <Button size="mini" :data-testid="'rs-view-' + index" @click="toggleFilePreview(index)">
                  {{ activeFileIndex === index ? '收起' : '查看' }}
                </Button>
              </div>
              <div v-if="activeFileIndex === index" class="file-preview" data-testid="rs-preview">
                <CodePreviewEditor
                  :model-value="file.content"
                  :language="languageOf(file.name)"
                  :file-path="file.path"
                  read-only
                />
              </div>
            </div>
          </div>
        </section>
      </div>

      <div v-else class="rules-pane" data-testid="rs-rules">
        <div class="rules-toolbar">
          <strong>规则管理</strong>
          <span class="hint">规则是发给 LLM 的 Markdown 提示词（规范 / 风格 / 示例）</span>
          <span class="spacer"></span>
          <Input
            v-model="ruleSearch"
            size="small"
            allow-clear
            placeholder="搜索规则"
            style="width: 180px"
            data-testid="rs-rule-search"
          >
            <template #prefix><IconSearch /></template>
          </Input>
          <Button size="small" type="primary" data-testid="rs-rule-add" @click="startAddRule">添加规则</Button>
          <Button
            size="small"
            :status="confirmResetRules ? 'danger' : 'normal'"
            data-testid="rs-rule-reset"
            @click="resetRules"
          >
            {{ confirmResetRules ? '确认恢复内置规则？' : '恢复内置规则' }}
          </Button>
        </div>
        <div class="rules-manager">
          <div class="rules-list" data-testid="rs-rule-rows">
            <div
              v-for="rule in filteredRules"
              :key="rule.id"
              class="rule-row"
              :class="{ active: ruleForm.open && ruleForm.id === rule.id }"
              :data-testid="'rs-rule-row-' + rule.id"
              @click="editRule(rule)"
            >
              <div class="rule-row-top">
                <strong class="rule-row-name">{{ rule.name }}</strong>
                <Tag v-if="rule.builtin" size="mini">内置</Tag>
                <span class="spacer"></span>
                <Button
                  size="mini"
                  status="danger"
                  :data-testid="'rs-rule-delete-' + rule.id"
                  @click.stop="deleteRule(rule)"
                >
                  {{ confirmDeleteRuleId === rule.id ? '确认删除？' : '删除' }}
                </Button>
              </div>
              <div class="rule-excerpt">{{ ruleExcerpt(rule.content) }}</div>
            </div>
            <div v-if="!filteredRules.length" class="empty-hint pad">没有匹配的规则</div>
          </div>
          <div class="rule-editor" data-testid="rs-rule-editor">
            <template v-if="ruleForm.open">
              <div class="editor-head">
                <strong data-testid="rs-rule-editor-title">{{ ruleForm.id ? '编辑规则' : '添加规则' }}</strong>
                <span v-if="ruleForm.builtin" class="hint">内置规则可修改，点「恢复内置规则」可还原</span>
              </div>
              <label class="form-field">
                <span>规则名称</span>
                <Input v-model.trim="ruleForm.name" size="small" placeholder="如：数据库DO对象" data-testid="rs-rule-name" />
              </label>
              <label class="form-field">
                <span>规则内容（Markdown）</span>
                <Textarea
                  v-model="ruleForm.content"
                  :auto-size="{ minRows: 12, maxRows: 22 }"
                  placeholder="写下代码规范、风格要求与示例，例如：### 数据库DO对象..."
                  data-testid="rs-rule-content"
                />
              </label>
              <div class="editor-actions">
                <Button size="small" type="primary" :loading="ruleSaving" data-testid="rs-rule-save" @click="saveRule">保存规则</Button>
                <Button size="small" data-testid="rs-rule-cancel" @click="closeRuleEditor">取消</Button>
                <span v-if="ruleError" class="error-text" data-testid="rs-rule-error">{{ ruleError }}</span>
              </div>
            </template>
            <div v-else class="empty-hint pad">选择左侧规则查看 / 编辑，或点「添加规则」新建</div>
          </div>
        </div>
      </div>
    </main>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, reactive, ref } from 'vue'
import { Message } from '@arco-design/web-vue'
import {
  IconCaretDown, IconCaretRight, IconEdit, IconFile, IconFolder,
  IconPlus, IconRefresh, IconSearch, IconStorage,
} from '@arco-design/web-vue/es/icon'
import CodePreviewEditor from './editor-stub.vue'
import {
  appendResource, appliedCount, buildExplorerTree, filterExplorerTree, filterRules,
  flattenExplorer, formatLogTime, hasResource, joinPath, languageOf, markFileApplied,
  normalizeResultFiles, removeResource, resourceKey, resourceLabel, ruleExcerpt,
  statusLabel, toggleCollapsed, toggleId,
} from './resgen.js'

const DEFAULT_LEFT_WIDTH = 360
const hasApi = ref(false)
const leftWidth = ref(DEFAULT_LEFT_WIDTH)

const mode = ref('gen')
const question = ref('')
const maxTokens = ref(4096)
const maxTokensRange = ref([256, 16384])
const autoDetectDir = ref(true)
const llm = ref(null)
const rootSourcePath = ref('')

const rules = ref([])
const sampleIds = ref([])
const previewRuleId = ref('')
const previewRule = computed(() => rules.value.find((rule) => rule.id === previewRuleId.value) || null)

const resources = ref([])

// 资源树
const profiles = ref([])
const tablesByProfile = reactive({})
const sourceError = ref('')
const fileTree = ref(null)
const treeLoading = ref(false)
const treeTruncated = ref(false)
const treeMessage = ref('')
const searchQuery = ref('')
const collapsed = ref(new Set())
const seenDbIds = new Set()
const loadingProfiles = ref(false)

// 数据源内嵌表单
const showSourceForm = ref(false)
const showSourceAdvanced = ref(false)
const testingSource = ref(false)
const savingSource = ref(false)
const sourceNote = ref(null)
const confirmDeleteSource = ref(false)
let deleteSourceTimer = null
const sourceForm = reactive({
  id: '', name: '', host: '127.0.0.1', port: '3306', database: '', user: 'root',
  password: '', sslMode: 'auto', sslCa: '',
})

// 任务
const taskId = ref('')
const taskStatus = ref('')
const running = ref(false)
const logs = ref([])
const files = ref([])
const activeFileIndex = ref(-1)
const applyingIndex = ref(-1)
const confirmOverwriteIndex = ref(-1)
const runError = ref('')
const logBox = ref(null)
let pollTimer = null
let overwriteTimer = null

// 规则管理
const ruleSearch = ref('')
const ruleForm = reactive({ open: false, id: '', name: '', content: '', builtin: false })
const ruleSaving = ref(false)
const ruleError = ref('')
const confirmDeleteRuleId = ref('')
const confirmResetRules = ref(false)
let ruleConfirmTimer = null

const ready = () => typeof window.pywebview?.api?.resGen === 'function'

const waitApi = () =>
  new Promise((resolve) => {
    if (ready()) return resolve(true)
    let tries = 0
    const tick = () => {
      if (ready()) return resolve(true)
      if (++tries > 30) return resolve(false)
      setTimeout(tick, 100)
    }
    window.addEventListener('pywebviewready', () => ready() && resolve(true), { once: true })
    tick()
  })

const callApi = async (action, payload = {}) => {
  try {
    return await window.pywebview.api.resGen(action, payload)
  } catch (err) {
    return { ok: false, kind: 'ipc', message: `调用失败：${err?.message || err}` }
  }
}

const statusColor = computed(() => {
  if (taskStatus.value === 'completed') return 'green'
  if (taskStatus.value === 'failed') return 'red'
  if (taskStatus.value === 'cancelled') return 'orange'
  return 'arcoblue'
})
const appliedFiles = computed(() => appliedCount(files.value))
const filteredRules = computed(() => filterRules(rules.value, ruleSearch.value))

const explorerTree = computed(() => buildExplorerTree({
  profiles: profiles.value,
  tablesByProfile,
  fileTree: fileTree.value,
  sourceRoot: rootSourcePath.value,
}))
const filteredTree = computed(() => filterExplorerTree(explorerTree.value, searchQuery.value))
const collapsedForView = computed(() => (searchQuery.value.trim() ? new Set() : collapsed.value))
const visibleRows = computed(() => flattenExplorer(filteredTree.value, collapsedForView.value))

const isExpanded = (node) => Boolean(node.isFolder && node.children?.length) && !collapsedForView.value.has(node.id)
const isActiveResource = (node) => Boolean(node.resource) && hasResource(resources.value, node.resource)
const nodeIcon = (node) => {
  if (node.kind === 'database-root') return IconStorage
  if (node.kind === 'source-root' || node.kind === 'source-folder') return IconFolder
  if (node.kind === 'table' || node.kind === 'database') return IconFile
  if (node.kind === 'hint') return IconFile
  return IconFile
}
const rowTestId = (node) => {
  if (node.kind === 'database-root') return 'rs-node-db-root'
  if (node.kind === 'source-root') return 'rs-node-src-root'
  if (node.kind === 'database') return 'rs-db-' + node.profile.id
  if (node.kind === 'table') return 'rs-table-' + node.label
  if (node.kind === 'file') return 'rs-file-' + node.label
  if (node.kind === 'source-folder') return 'rs-dir-' + node.label
  return 'rs-hint-' + node.id
}

const loadDefaults = async () => {
  const res = await callApi('defaults')
  if (!res?.ok) {
    runError.value = res?.message || '读取页面默认配置失败'
    return
  }
  question.value = res.question || question.value
  maxTokens.value = res.maxTokens || maxTokens.value
  maxTokensRange.value = Array.isArray(res.maxTokensRange) ? res.maxTokensRange : maxTokensRange.value
  llm.value = res.llm || null
  rootSourcePath.value = res.rootSourcePath || ''
}

const refreshLlmStatus = async () => {
  const res = await callApi('llmStatus')
  if (res?.ok) llm.value = res.llm
}
const goSettings = () => {
  window.location.hash = '#/Settings'
}

const loadRules = async () => {
  const res = await callApi('rules')
  if (!res?.ok) {
    Message.error(res?.message || '读取规则失败')
    return
  }
  rules.value = res.rules || []
  if (previewRuleId.value && !rules.value.some((rule) => rule.id === previewRuleId.value)) previewRuleId.value = ''
  if (ruleForm.open && ruleForm.id && !rules.value.some((rule) => rule.id === ruleForm.id)) closeRuleEditor()
}

const loadProfiles = async () => {
  const api = window.pywebview?.api
  if (typeof api?.mysqlProfiles !== 'function') {
    sourceError.value = '当前客户端不支持 MySQL 连接配置接口'
    return
  }
  loadingProfiles.value = true
  sourceError.value = ''
  try {
    const res = await api.mysqlProfiles()
    if (res?.ok) {
      profiles.value = res.profiles || []
      const fresh = profiles.value.filter((item) => !seenDbIds.has(item.id))
      if (fresh.length) {
        fresh.forEach((item) => seenDbIds.add(item.id))
        const next = new Set(collapsed.value)
        fresh.forEach((item) => next.add('db:' + item.id))
        collapsed.value = next
      }
    } else {
      sourceError.value = res?.error || res?.message || '读取 MySQL 连接配置失败'
    }
  } catch (err) {
    sourceError.value = `读取 MySQL 连接配置失败：${err?.message || err}`
  } finally {
    loadingProfiles.value = false
  }
}

const loadTablesFor = async (id) => {
  tablesByProfile[id] = { loading: true, error: '', tables: [] }
  const res = await callApi('tables', { profileId: id })
  if (res?.ok) {
    tablesByProfile[id] = { loading: false, error: '', tables: res.tables || [] }
  } else {
    tablesByProfile[id] = { loading: false, error: res?.message || '读取失败', tables: [] }
  }
}

const loadAllTables = async () => {
  await Promise.all(profiles.value.map((item) => loadTablesFor(item.id)))
  for (const key of Object.keys(tablesByProfile)) {
    if (!profiles.value.some((item) => item.id === key)) delete tablesByProfile[key]
  }
}

const loadFileTree = async () => {
  treeMessage.value = ''
  if (!rootSourcePath.value) {
    fileTree.value = null
    treeTruncated.value = false
    return
  }
  treeLoading.value = true
  try {
    const res = await callApi('fileTree', {})
    if (res?.ok) {
      fileTree.value = res.tree || null
      treeTruncated.value = Boolean(res.truncated)
      if (res.root && res.root !== rootSourcePath.value) rootSourcePath.value = res.root
    } else {
      fileTree.value = null
      treeTruncated.value = false
      if (res?.kind === 'invalid' && !rootSourcePath.value) treeMessage.value = ''
      else treeMessage.value = res?.message || '读取源码目录失败'
    }
  } finally {
    treeLoading.value = false
  }
}

const reloadProfiles = async () => {
  await loadProfiles()
  await loadAllTables()
}

const refreshExplorer = async () => {
  treeMessage.value = ''
  await loadProfiles()
  await Promise.all([loadAllTables(), loadFileTree()])
}

const onNodeClick = (node) => {
  if (node.kind === 'hint') return
  if (node.isFolder) {
    if (node.kind === 'source-root' && !rootSourcePath.value) {
      pickRootDir()
      return
    }
    collapsed.value = toggleCollapsed(collapsed.value, node.id)
    return
  }
  if (!node.resource) return
  const { list, added } = appendResource(resources.value, node.resource)
  resources.value = list
  if (added) Message.success(`已加入依赖资源：${node.resource.name}`)
  else Message.info(`已在依赖资源中：${node.resource.name}`)
}

const removeResourceAt = (index) => {
  resources.value = removeResource(resources.value, index)
}

const pickRootDir = async () => {
  const picked = await window.pywebview?.api?.openFolder?.()
  const path = Array.isArray(picked) ? picked[0] : picked
  if (!path) return
  const res = await callApi('configSet', { rootSourcePath: path })
  if (!res?.ok) {
    Message.error(res?.message || '设置源码目录失败')
    return
  }
  rootSourcePath.value = res.rootSourcePath || path
  await loadFileTree()
  Message.success('源码目录已更新')
}

// ---------------------------------------------------------------- 数据源表单

const resetSourceForm = () => {
  Object.assign(sourceForm, {
    id: '', name: '', host: '127.0.0.1', port: '3306', database: '', user: 'root',
    password: '', sslMode: 'auto', sslCa: '',
  })
  showSourceAdvanced.value = false
  confirmDeleteSource.value = false
  clearTimeout(deleteSourceTimer)
}

const openAddSource = () => {
  resetSourceForm()
  sourceNote.value = null
  showSourceForm.value = true
}

const openEditSource = (profile) => {
  resetSourceForm()
  Object.assign(sourceForm, {
    id: profile.id, name: profile.name || '', host: profile.host || '',
    port: String(profile.port || 3306), database: profile.database || '', user: profile.user || '',
    password: '', sslMode: profile.sslMode || 'auto', sslCa: profile.sslCa || '',
  })
  sourceNote.value = null
  showSourceForm.value = true
}

const closeSourceForm = () => {
  showSourceForm.value = false
  resetSourceForm()
  sourceNote.value = null
}

const testSource = async () => {
  const api = window.pywebview?.api
  if (typeof api?.mysqlTest !== 'function') return
  testingSource.value = true
  sourceNote.value = null
  try {
    const res = await api.mysqlTest({
      host: sourceForm.host, port: sourceForm.port, user: sourceForm.user,
      password: sourceForm.password, database: sourceForm.database,
      sslMode: sourceForm.sslMode, sslCa: sourceForm.sslCa,
    })
    if (res?.ok) sourceNote.value = { ok: true, text: `连接成功 · MySQL ${res.serverVersion || ''}（${res.elapsedMs ?? 0} ms）` }
    else sourceNote.value = { ok: false, text: res?.error || res?.message || '连接失败' }
  } finally {
    testingSource.value = false
  }
}

const saveSource = async () => {
  const api = window.pywebview?.api
  if (typeof api?.mysqlProfileSave !== 'function') return
  savingSource.value = true
  sourceNote.value = null
  try {
    const res = await api.mysqlProfileSave({
      id: sourceForm.id || undefined,
      name: sourceForm.name, host: sourceForm.host, port: sourceForm.port, user: sourceForm.user,
      password: sourceForm.password, database: sourceForm.database,
      sslMode: sourceForm.sslMode, sslCa: sourceForm.sslCa,
      keepPassword: sourceForm.id ? !sourceForm.password : false,
    })
    if (!res?.ok) {
      sourceNote.value = { ok: false, text: res?.error || res?.message || '保存失败' }
      return
    }
    await reloadProfiles()
    closeSourceForm()
    Message.success('数据源已保存')
  } finally {
    savingSource.value = false
  }
}

const deleteSource = async () => {
  const api = window.pywebview?.api
  if (!sourceForm.id || typeof api?.mysqlProfileDelete !== 'function') return
  if (!confirmDeleteSource.value) {
    confirmDeleteSource.value = true
    clearTimeout(deleteSourceTimer)
    deleteSourceTimer = setTimeout(() => { confirmDeleteSource.value = false }, 4000)
    return
  }
  confirmDeleteSource.value = false
  clearTimeout(deleteSourceTimer)
  const removingId = sourceForm.id
  try {
    const res = await api.mysqlProfileDelete(removingId)
    if (!res?.ok) {
      sourceNote.value = { ok: false, text: res?.error || res?.message || '删除失败' }
      return
    }
    resources.value = resources.value.filter(
      (item) => !(item.resourceType === 'table' && item.data === removingId),
    )
    await reloadProfiles()
    closeSourceForm()
    Message.success('数据源已删除')
  } catch (err) {
    sourceNote.value = { ok: false, text: `删除失败：${err?.message || err}` }
  }
}

// ---------------------------------------------------------------- 规则勾选与预览

const onRuleCheck = (id, checked) => {
  if (checked && !sampleIds.value.includes(id)) sampleIds.value = [...sampleIds.value, id]
  if (!checked) sampleIds.value = sampleIds.value.filter((item) => item !== id)
}

const togglePreviewRule = (id) => {
  previewRuleId.value = previewRuleId.value === id ? '' : id
}

// ---------------------------------------------------------------- 生成任务

const stopPolling = () => {
  if (pollTimer) {
    clearTimeout(pollTimer)
    pollTimer = null
  }
}

const scrollLogs = () => {
  nextTick(() => {
    if (logBox.value) logBox.value.scrollTop = logBox.value.scrollHeight
  })
}

const applySnapshot = (task) => {
  if (!task) return
  logs.value = task.logs || []
  taskStatus.value = task.status || ''
  if (task.status === 'completed') {
    files.value = normalizeResultFiles(task.files || [])
    activeFileIndex.value = -1
  }
  if (task.status === 'failed' && task.error) runError.value = task.error
  if (task.status !== 'running') {
    running.value = false
    stopPolling()
  }
  scrollLogs()
}

const startPolling = () => {
  stopPolling()
  const tick = async () => {
    if (!taskId.value) return
    const res = await callApi('task', { taskId: taskId.value })
    if (!res?.ok) {
      runError.value = res?.message || '读取任务状态失败'
      running.value = false
      stopPolling()
      return
    }
    applySnapshot(res.task)
    if (res.task?.status === 'running') pollTimer = setTimeout(tick, 250)
  }
  tick()
}

const runTask = async () => {
  if (running.value) return
  runError.value = ''
  if (!question.value.trim()) {
    runError.value = '请填写代码生成提示词'
    return
  }
  if (autoDetectDir.value && !rootSourcePath.value) {
    runError.value = '已勾选自动判断生成目录，请先选择源码目录或取消勾选'
    return
  }
  if (!llm.value?.configured) {
    await refreshLlmStatus()
    if (!llm.value?.configured) {
      runError.value = '尚未配置 AI API key，请先到「应用设置」填写'
      return
    }
  }
  files.value = []
  logs.value = []
  activeFileIndex.value = -1
  taskStatus.value = 'running'
  confirmOverwriteIndex.value = -1
  const res = await callApi('start', {
    question: question.value.trim(),
    sampleIds: [...sampleIds.value],
    resources: resources.value.map((item) => ({ ...item })),
    autoDetectDir: autoDetectDir.value,
    maxTokens: Number(maxTokens.value) || 4096,
  })
  if (!res?.ok) {
    taskStatus.value = ''
    runError.value = res?.message || '启动任务失败'
    return
  }
  taskId.value = res.taskId
  running.value = true
  startPolling()
}

const cancelTask = async () => {
  if (!taskId.value) return
  const res = await callApi('cancel', { taskId: taskId.value })
  if (res?.ok) applySnapshot(res.task)
  else Message.error(res?.message || '取消任务失败')
}

const toggleFilePreview = (index) => {
  activeFileIndex.value = activeFileIndex.value === index ? -1 : index
}

const chooseFolderFor = async (index) => {
  const picked = await window.pywebview?.api?.openFolder?.()
  const dir = Array.isArray(picked) ? picked[0] : picked
  if (!dir) return
  const file = files.value[index]
  if (!file) return
  const name = file.name && file.name !== 'unknown'
    ? file.name
    : (String(file.path || '').split(/[\\/]/).filter(Boolean).pop() || 'code.txt')
  file.path = joinPath(dir, name)
  confirmOverwriteIndex.value = -1
}

const applyFile = async (index) => {
  const file = files.value[index]
  if (!file || file.applied || applyingIndex.value !== -1) return
  const path = String(file.path || '').trim()
  if (!path) {
    Message.error('请先填写文件路径')
    return
  }
  const existsRes = await callApi('fileExists', { path })
  if (!existsRes?.ok) {
    Message.error(existsRes?.message || '检查文件失败')
    return
  }
  if (existsRes.exists && confirmOverwriteIndex.value !== index) {
    confirmOverwriteIndex.value = index
    clearTimeout(overwriteTimer)
    overwriteTimer = setTimeout(() => { confirmOverwriteIndex.value = -1 }, 4000)
    return
  }
  confirmOverwriteIndex.value = -1
  clearTimeout(overwriteTimer)
  applyingIndex.value = index
  try {
    const res = await callApi('saveFile', { path, content: file.content })
    if (!res?.ok) {
      Message.error(res?.message || '写入失败')
      return
    }
    files.value = markFileApplied(files.value, index)
    Message.success(`${res.created ? '已创建' : '已覆盖'}：${res.path}`)
  } finally {
    applyingIndex.value = -1
  }
}

// ---------------------------------------------------------------- 规则管理

const closeRuleEditor = () => {
  ruleForm.open = false
  ruleForm.id = ''
  ruleForm.name = ''
  ruleForm.content = ''
  ruleForm.builtin = false
  ruleError.value = ''
}

const editRule = (rule) => {
  ruleForm.open = true
  ruleForm.id = rule.id
  ruleForm.name = rule.name
  ruleForm.content = rule.content
  ruleForm.builtin = Boolean(rule.builtin)
  ruleError.value = ''
  confirmDeleteRuleId.value = ''
}

const startAddRule = () => {
  ruleForm.open = true
  ruleForm.id = ''
  ruleForm.name = ''
  ruleForm.content = ''
  ruleForm.builtin = false
  ruleError.value = ''
  confirmDeleteRuleId.value = ''
}

const saveRule = async () => {
  ruleError.value = ''
  if (!ruleForm.name.trim()) {
    ruleError.value = '规则名称不能为空'
    return
  }
  if (!ruleForm.content.trim()) {
    ruleError.value = '规则内容不能为空'
    return
  }
  ruleSaving.value = true
  try {
    const res = await callApi('ruleSave', {
      id: ruleForm.id || undefined, name: ruleForm.name.trim(), content: ruleForm.content,
    })
    if (!res?.ok) {
      ruleError.value = res?.message || '保存规则失败'
      return
    }
    await loadRules()
    ruleForm.open = true
    ruleForm.id = res.rule.id
    ruleForm.name = res.rule.name
    ruleForm.content = res.rule.content
    ruleForm.builtin = Boolean(res.rule.builtin)
    Message.success('规则已保存')
  } finally {
    ruleSaving.value = false
  }
}

const deleteRule = async (rule) => {
  if (confirmDeleteRuleId.value !== rule.id) {
    confirmDeleteRuleId.value = rule.id
    clearTimeout(ruleConfirmTimer)
    ruleConfirmTimer = setTimeout(() => { confirmDeleteRuleId.value = '' }, 4000)
    return
  }
  confirmDeleteRuleId.value = ''
  clearTimeout(ruleConfirmTimer)
  const res = await callApi('ruleDelete', { id: rule.id })
  if (!res?.ok) {
    Message.error(res?.message || '删除规则失败')
    return
  }
  sampleIds.value = sampleIds.value.filter((item) => item !== rule.id)
  if (previewRuleId.value === rule.id) previewRuleId.value = ''
  if (ruleForm.id === rule.id) closeRuleEditor()
  await loadRules()
  Message.success('规则已删除')
}

const resetRules = async () => {
  if (!confirmResetRules.value) {
    confirmResetRules.value = true
    clearTimeout(ruleConfirmTimer)
    ruleConfirmTimer = setTimeout(() => { confirmResetRules.value = false }, 4000)
    return
  }
  confirmResetRules.value = false
  clearTimeout(ruleConfirmTimer)
  const res = await callApi('ruleReset')
  if (!res?.ok) {
    Message.error(res?.message || '恢复内置规则失败')
    return
  }
  rules.value = res.rules || []
  if (previewRuleId.value && !rules.value.some((rule) => rule.id === previewRuleId.value)) previewRuleId.value = ''
  if (ruleForm.open && ruleForm.id) {
    const current = rules.value.find((rule) => rule.id === ruleForm.id)
    if (current) {
      ruleForm.name = current.name
      ruleForm.content = current.content
      ruleForm.builtin = Boolean(current.builtin)
    } else {
      closeRuleEditor()
    }
  }
  Message.success('已恢复内置规则')
}

// ---------------------------------------------------------------- 分隔条

let resizing = false
let resizeStartX = 0
let resizeStartWidth = DEFAULT_LEFT_WIDTH
const startResize = (event) => {
  if (event.button !== undefined && event.button !== 0) return
  resizing = true
  resizeStartX = event.clientX
  resizeStartWidth = leftWidth.value
  event.preventDefault()
  window.addEventListener('pointermove', onResizeMove)
  window.addEventListener('pointerup', stopResize)
  document.body.style.cursor = 'col-resize'
  document.body.style.userSelect = 'none'
}
const onResizeMove = (event) => {
  if (!resizing) return
  const next = resizeStartWidth + (event.clientX - resizeStartX)
  leftWidth.value = Math.min(560, Math.max(300, Math.round(next)))
}
const stopResize = () => {
  if (!resizing) return
  resizing = false
  window.removeEventListener('pointermove', onResizeMove)
  window.removeEventListener('pointerup', stopResize)
  document.body.style.cursor = ''
  document.body.style.userSelect = ''
}
const resetSplit = () => {
  leftWidth.value = DEFAULT_LEFT_WIDTH
}

onMounted(async () => {
  hasApi.value = await waitApi()
  if (!hasApi.value) return
  await loadDefaults()
  await loadRules()
  await refreshExplorer()
})

onBeforeUnmount(() => {
  stopPolling()
  clearTimeout(overwriteTimer)
  clearTimeout(deleteSourceTimer)
  clearTimeout(ruleConfirmTimer)
  if (resizing) stopResize()
})
</script>

<style scoped>
.api-warning { margin-bottom: 8px; }
.rs-shell {
  display: flex;
  align-items: stretch;
  height: calc(100vh - 175px);
  min-height: 660px;
  margin-top: 8px;
  overflow: hidden;
  background: var(--color-bg-2);
  border: 1px solid var(--color-border-2);
  border-radius: 8px;
}
.rs-left {
  flex: 0 0 auto;
  display: flex;
  flex-direction: column;
  min-width: 300px;
  max-width: 560px;
  min-height: 0;
  overflow: hidden;
}
.explorer-head {
  flex: 0 0 auto;
  padding: 10px 12px 8px;
  border-bottom: 1px solid var(--color-border-2);
  background: var(--color-fill-2);
}
.explorer-title { display: flex; align-items: baseline; gap: 8px; margin-bottom: 6px; }
.explorer-title strong { font-size: 13px; }
.hint { color: var(--color-text-3); font-size: 12px; }
.spacer { flex: 1; }
.mono { font-family: Consolas, Monaco, monospace; }
.source-form {
  flex: 0 0 auto;
  max-height: 58%;
  overflow: auto;
  padding: 8px 10px 10px;
  border-bottom: 1px solid var(--color-border-2);
  background: var(--color-bg-2);
}
.source-form-head { display: flex; align-items: center; margin-bottom: 6px; }
.source-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 6px 8px; }
.adv-grid { margin-top: 6px; }
.form-field { display: flex; flex-direction: column; gap: 3px; min-width: 0; font-size: 12px; color: var(--color-text-2); }
.adv-toggle {
  margin-top: 6px;
  padding: 0 2px;
  border: none;
  background: transparent;
  color: rgb(var(--primary-6));
  font-size: 12px;
  cursor: pointer;
}
.caret { margin-right: 2px; font-size: 10px; }
.source-actions { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; margin-top: 8px; }
.note { margin-top: 6px; font-size: 12px; }
.note.ok { color: rgb(var(--success-6)); }
.note.bad { color: rgb(var(--danger-6)); }
.tree-wrap { flex: 1 1 0; min-height: 0; overflow: auto; padding: 4px 0 10px; }
.tree-row {
  display: flex;
  align-items: center;
  gap: 5px;
  min-height: 26px;
  padding-right: 6px;
  font-size: 12px;
  color: var(--color-text-1);
  cursor: pointer;
  user-select: none;
  white-space: nowrap;
}
.tree-row:hover { background: var(--color-fill-2); }
.tree-row.kind-hint { cursor: default; }
.tree-row.kind-hint:hover { background: transparent; }
.tree-row.active { background: rgba(var(--primary-6), 0.12); }
.tree-row .caret { flex: 0 0 auto; color: var(--color-text-3); font-size: 12px; margin-right: 0; }
.caret-space { flex: 0 0 12px; }
.node-icon { flex: 0 0 auto; color: var(--color-text-3); font-size: 14px; }
.tree-row.kind-database-root > .node-icon, .tree-row.kind-source-root > .node-icon { color: rgb(var(--primary-6)); }
.node-label { overflow: hidden; text-overflow: ellipsis; }
.node-hint { color: var(--color-text-3); }
.node-op { margin-left: auto; color: var(--color-text-3); font-size: 11px; opacity: 0; }
.tree-row:hover .node-op { opacity: 1; }
.tree-row.active .node-op { opacity: 1; color: rgb(var(--primary-6)); }
.tree-row .arco-btn { padding: 0 4px; height: 22px; margin-left: 0; }
.tree-row.kind-database-root .arco-btn:first-of-type { margin-left: auto; }
.tree-hint { padding: 4px 12px; font-size: 12px; color: var(--color-text-3); }
.error-text { color: rgb(var(--danger-6)); font-size: 12px; }
.rs-splitter {
  flex: 0 0 8px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: col-resize;
  background: var(--color-bg-2);
  position: relative;
  z-index: 2;
}
.rs-splitter:hover { background: var(--color-fill-2); }
.rs-splitter .grip { width: 2px; height: 36px; border-radius: 1px; background: var(--color-border-3); }
.rs-right {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  min-height: 0;
  overflow: hidden;
  border-left: 1px solid var(--color-border-2);
}
.mode-bar {
  flex: 0 0 auto;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 14px;
  border-bottom: 1px solid var(--color-border-2);
  background: var(--color-fill-2);
}
.mode-tabs { display: flex; align-items: center; gap: 4px; }
.mode-tab {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 4px 10px;
  border: 1px solid transparent;
  border-radius: 5px;
  background: transparent;
  color: var(--color-text-2);
  font-size: 13px;
  cursor: pointer;
}
.mode-tab:hover { background: var(--color-fill-1); }
.mode-tab.active {
  background: var(--color-bg-2);
  border-color: var(--color-border-2);
  color: var(--color-text-1);
  font-weight: 600;
}
.llm-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 46%;
  font-size: 12px;
  color: var(--color-text-2);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.llm-pill.off { color: rgb(var(--danger-6)); }
.llm-pill .link-btn { padding: 0 2px; border: none; background: transparent; color: rgb(var(--primary-6)); cursor: pointer; font-size: 12px; }
.gen-pane, .rules-pane { flex: 1; min-height: 0; overflow: auto; padding: 12px 14px 20px; }
.card {
  margin-bottom: 12px;
  border: 1px solid var(--color-border-2);
  border-radius: 8px;
  background: var(--color-bg-2);
  overflow: hidden;
}
.card-head {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border-bottom: 1px solid var(--color-border-2);
  background: var(--color-fill-2);
}
.form-body { padding: 10px 12px 12px; }
.form-label { display: block; margin-bottom: 4px; font-size: 12px; color: var(--color-text-2); }
.field-head { display: flex; align-items: baseline; gap: 8px; margin: 12px 0 6px; font-size: 12px; }
.field-head strong { font-size: 13px; }
.rules-grid { display: flex; flex-wrap: wrap; gap: 6px 8px; }
.rule-item {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 3px 8px 3px 4px;
  border: 1px solid var(--color-border-2);
  border-radius: 6px;
  font-size: 12px;
  background: var(--color-bg-2);
}
.rule-item.checked { border-color: rgb(var(--primary-4)); background: rgba(var(--primary-6), 0.06); }
.rule-name { cursor: pointer; color: var(--color-text-1); }
.rule-name:hover { color: rgb(var(--primary-6)); }
.rule-preview { margin-top: 8px; border: 1px dashed var(--color-border-2); border-radius: 6px; overflow: hidden; }
.rule-preview-head { display: flex; align-items: center; gap: 8px; padding: 5px 10px; background: var(--color-fill-2); font-size: 12px; }
.rule-preview-body {
  margin: 0;
  padding: 8px 10px;
  max-height: 200px;
  overflow: auto;
  font-family: Consolas, Monaco, monospace;
  font-size: 12px;
  line-height: 1.55;
  white-space: pre-wrap;
  word-break: break-word;
  color: var(--color-text-1);
}
.resource-tags { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; min-height: 24px; }
.option-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 8px; font-size: 12px; }
.option-row .label { color: var(--color-text-2); }
.path-text { max-width: 420px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 12px; color: var(--color-text-2); }
.empty-hint { color: var(--color-text-3); font-size: 12px; }
.empty-hint.pad { padding: 16px; }
.log-box { max-height: 190px; overflow: auto; padding: 6px 0; font-size: 12px; font-family: Consolas, Monaco, monospace; }
.log-row { display: flex; gap: 8px; padding: 2px 12px; line-height: 1.55; }
.log-time { flex: 0 0 auto; color: var(--color-text-3); }
.log-level { flex: 0 0 38px; color: var(--color-text-3); }
.log-row.log-warn .log-level, .log-row.log-warn .log-msg { color: rgb(var(--warning-6)); }
.log-row.log-error .log-level, .log-row.log-error .log-msg { color: rgb(var(--danger-6)); }
.log-msg { white-space: pre-wrap; word-break: break-word; }
.file-list { padding: 8px 12px 10px; display: flex; flex-direction: column; gap: 6px; }
.file-item { border: 1px solid var(--color-border-2); border-radius: 6px; padding: 6px 8px; }
.file-item.applied { border-color: rgb(var(--success-3)); }
.file-item.active { border-color: rgb(var(--primary-4)); }
.file-row { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.file-name { flex: 0 0 auto; max-width: 200px; overflow: hidden; text-overflow: ellipsis; font-size: 12px; font-weight: 600; }
.path-input { flex: 1 1 260px; min-width: 220px; }
.file-preview { height: 340px; margin-top: 8px; border-radius: 6px; overflow: hidden; }
.file-preview :deep(.code-preview-editor) { min-height: 0; height: 100%; }

.rules-toolbar { display: flex; align-items: center; gap: 8px; margin-bottom: 10px; flex-wrap: wrap; }
.rules-toolbar strong { font-size: 13px; }
.rules-manager { display: grid; grid-template-columns: minmax(240px, 320px) minmax(0, 1fr); gap: 10px; align-items: start; }
.rules-list { border: 1px solid var(--color-border-2); border-radius: 8px; overflow: hidden; max-height: calc(100vh - 310px); overflow-y: auto; }
.rule-row { padding: 8px 10px; border-bottom: 1px solid var(--color-border-2); cursor: pointer; }
.rule-row:last-child { border-bottom: none; }
.rule-row:hover { background: var(--color-fill-2); }
.rule-row.active { background: rgba(var(--primary-6), 0.08); border-left: 2px solid rgb(var(--primary-6)); padding-left: 8px; }
.rule-row-top { display: flex; align-items: center; gap: 6px; }
.rule-row-name { font-size: 12px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rule-excerpt { margin-top: 4px; font-size: 11px; color: var(--color-text-3); line-height: 1.45; display: -webkit-box; -webkit-line-clamp: 2; -webkit-box-orient: vertical; overflow: hidden; }
.rule-editor { border: 1px solid var(--color-border-2); border-radius: 8px; padding: 10px 12px 12px; display: flex; flex-direction: column; gap: 8px; min-height: 320px; }
.editor-head { display: flex; align-items: baseline; gap: 8px; }
.editor-actions { display: flex; align-items: center; gap: 8px; }
</style>