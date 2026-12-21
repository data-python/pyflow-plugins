// 大狼狗代码生成器（SpringBootCodeGenerator 复刻）页的纯逻辑，便于脱离 pywebview 做单测。

export const GROUP_LABELS = {
  ui: 'UI 页面',
  mybatis: 'MyBatis',
  jpa: 'JPA',
  'jdbc-template': 'JdbcTemplate',
  'mybatis-plus': 'MyBatis-Plus',
  util: '工具类',
  beetlsql: 'BeetlSQL',
  'common-mapper': 'Common Mapper',
  'renren-fast': 'renren-fast',
  'jpa-starp': 'JPA StarP',
  bi: 'BI',
  cloud: 'BigQuery / 云',
  'tk-mybatis': 'tk.mybatis',
}

export const OPTION_KEYS = [
  'dataType', 'authorName', 'packageName', 'returnUtilSuccess', 'returnUtilFailure', 'returnUtil',
  'ignorePrefix', 'tinyintTransType', 'timeTransType', 'nameCaseType', 'isPackageType',
  'isSwagger', 'isAutoImport', 'isWithPackage', 'isComment', 'isLombok', 'isHeritage',
]

export const BOOLEAN_OPTION_KEYS = [
  'isPackageType', 'isSwagger', 'isAutoImport', 'isWithPackage', 'isComment', 'isLombok', 'isHeritage',
]

// 与后端 p33_doggen.DEFAULT_OPTIONS 对齐，仅作接口未就绪时的兜底
export const DEFAULT_OPTIONS = {
  dataType: 'sql',
  authorName: 'zhengkai.blog.csdn.net',
  packageName: 'com.software.system',
  returnUtilSuccess: 'ResponseUtil.success',
  returnUtilFailure: 'ResponseUtil.error',
  returnUtil: 'ResponseUtil',
  ignorePrefix: 'sys_',
  tinyintTransType: 'int',
  timeTransType: 'Date',
  nameCaseType: 'CamelCase',
  isPackageType: true,
  isSwagger: false,
  isAutoImport: false,
  isWithPackage: false,
  isComment: true,
  isLombok: true,
  isHeritage: true,
}

const EXT_LANGUAGE = {
  java: 'java',
  xml: 'xml',
  sql: 'sql',
  yml: 'yaml',
  yaml: 'yaml',
  json: 'json',
  vue: 'html',
  html: 'html',
  md: 'markdown',
  js: 'javascript',
  jjs: 'javascript',
  qvs: 'plaintext',
  property: 'plaintext',
  properties: 'plaintext',
  txt: 'plaintext',
}

export function languageOf(fileName) {
  const text = String(fileName || '')
  const dot = text.lastIndexOf('.')
  if (dot < 0) return 'plaintext'
  return EXT_LANGUAGE[text.slice(dot + 1).toLowerCase()] || 'plaintext'
}

export function groupLabel(group) {
  return GROUP_LABELS[group] || group || '模板'
}

export function flattenTemplates(groups) {
  const result = []
  for (const group of groups || []) {
    for (const tpl of group.templates || []) {
      result.push({ ...tpl, group: group.group, tier: group.tier || 'main' })
    }
  }
  return result
}

export function findTemplate(groups, name) {
  return flattenTemplates(groups).find((item) => item.name === name) || null
}

export function defaultTemplateName(groups) {
  if (findTemplate(groups, 'plusentity')) return 'plusentity'
  return flattenTemplates(groups)[0]?.name || ''
}

export function templateStats(groups) {
  const all = flattenTemplates(groups)
  const main = all.filter((item) => item.tier !== 'legacy').length
  return { total: all.length, main, legacy: all.length - main, groups: (groups || []).length }
}

/** 按关键词过滤模板；命中 group / name / description / fileName 任一即可。 */
export function searchTemplateGroups(groups, keyword) {
  const text = String(keyword || '').trim().toLowerCase()
  if (!text) return (groups || []).map((group) => ({ ...group, templates: [...(group.templates || [])] }))
  const result = []
  for (const group of groups || []) {
    const templates = (group.templates || []).filter((tpl) => {
      const haystack = [group.group, groupLabel(group.group), tpl.name, tpl.description, tpl.fileName].join(' ').toLowerCase()
      return haystack.includes(text)
    })
    if (templates.length) result.push({ ...group, templates })
  }
  return result
}

/** 模板列表展示口径：无搜索时按 main / legacy 分层；搜索时跨层展示全部命中。 */
export function visibleTemplateGroups(groups, { keyword = '', legacyOpen = false } = {}) {
  if (String(keyword || '').trim()) return searchTemplateGroups(groups, keyword)
  return (groups || [])
    .filter((group) => (legacyOpen ? true : group.tier !== 'legacy'))
    .map((group) => ({ ...group, templates: [...(group.templates || [])] }))
}

export function resolveFileName(pattern, context = {}) {
  const raw = String(pattern || '')
  return raw.replace(/\$\{([^}]+)\}/g, (_, key) => {
    const value = context[key]
    return value === undefined || value === null ? '' : String(value)
  })
}

export function formatZipName(className) {
  const raw = String(className || '').trim() || 'code-generator'
  const safe = raw.replace(/[\\/:*?"<>|\r\n\t]/g, '_')
  return `${safe || 'code-generator'}.zip`
}

export function validateInput(tableSql, dataType) {
  const text = String(tableSql || '').trim()
  if (!text) {
    if (dataType === 'json') return '请先输入 JSON 结构'
    if (dataType === 'select-sql') return '请先输入 SELECT SQL'
    if (dataType === 'insert-sql') return '请先输入 INSERT SQL'
    return '请先输入 SQL / JSON 表结构'
  }
  if (text.length < 5) return '输入内容太短，请补充完整的 SQL / JSON 表结构'
  return ''
}

export function deriveReturnUtil(success) {
  const text = String(success || '').trim()
  if (!text) return ''
  return text.includes('.') ? text.slice(0, text.lastIndexOf('.')) : text
}

/** 合并后端默认值与本地保存值，只接受已知 option key。 */
export function mergeOptions(base, patch) {
  const result = { ...DEFAULT_OPTIONS, ...(base || {}) }
  if (patch && typeof patch === 'object') {
    for (const key of OPTION_KEYS) {
      if (Object.prototype.hasOwnProperty.call(patch, key) && patch[key] !== undefined && patch[key] !== null) {
        result[key] = patch[key]
      }
    }
  }
  for (const key of BOOLEAN_OPTION_KEYS) result[key] = Boolean(result[key])
  return result
}

export function optionsForStorage(options) {
  const result = {}
  for (const key of OPTION_KEYS) {
    if (key === 'dataType') continue // 解析引擎不持久化，避免下次打开页面被上次的 JSON 模式误导
    if (options && Object.prototype.hasOwnProperty.call(options, key)) result[key] = options[key]
  }
  return result
}

function readJson(storage, key, fallback) {
  try {
    const raw = storage?.getItem?.(key)
    if (!raw) return fallback
    const parsed = JSON.parse(raw)
    return parsed === null || parsed === undefined ? fallback : parsed
  } catch {
    return fallback
  }
}

function writeJson(storage, key, value) {
  try {
    storage?.setItem?.(key, JSON.stringify(value))
  } catch {
    /* localStorage / sessionStorage 不可用时静默降级 */
  }
}

export const STORAGE_KEYS = {
  options: 'pyflow:doggen:options',
  template: 'pyflow:doggen:template',
  history: 'pyflow:doggen:history',
}

export function loadStoredOptions(storage, defaults = DEFAULT_OPTIONS) {
  const stored = readJson(storage, STORAGE_KEYS.options, {})
  return mergeOptions(defaults, stored)
}

export function saveStoredOptions(storage, options) {
  writeJson(storage, STORAGE_KEYS.options, optionsForStorage(options))
}

export function loadStoredTemplate(storage) {
  try {
    return storage?.getItem?.(STORAGE_KEYS.template) || ''
  } catch {
    return ''
  }
}

export function saveStoredTemplate(storage, name) {
  try {
    if (name) storage?.setItem?.(STORAGE_KEYS.template, String(name))
  } catch {
    /* ignore */
  }
}

export function historyKey(entry) {
  return `${entry?.dataType || 'sql'}:${entry?.tableName || entry?.className || ''}`
}

export function historyLabel(entry) {
  return entry?.tableName || entry?.className || '未命名'
}

/** 最近生成历史：最多 9 条，按 解析引擎 + 表名 去重，最新在前。 */
export function pushHistory(list, entry, limit = 9) {
  const key = historyKey(entry)
  const rest = (list || []).filter((item) => historyKey(item) !== key)
  return [entry, ...rest].slice(0, limit)
}

export function loadStoredHistory(storage) {
  const value = readJson(storage, STORAGE_KEYS.history, [])
  return Array.isArray(value) ? value.filter((item) => item && typeof item === 'object') : []
}

export function saveStoredHistory(storage, list) {
  writeJson(storage, STORAGE_KEYS.history, Array.isArray(list) ? list.slice(0, 9) : [])
}

/** 生成结果摘要：类名 / 表名 / 字段数 / 模板数。 */
export function summarizeResult(result) {
  const classInfo = result?.classInfo || {}
  const fields = Array.isArray(classInfo.fieldList) ? classInfo.fieldList.length : 0
  const files = Array.isArray(result?.files) ? result.files.length : 0
  return {
    className: result?.className || classInfo.className || '',
    tableName: result?.tableName || classInfo.tableName || '',
    fieldCount: fields,
    fileCount: files,
  }
}

/** 模板 fileName 预览（未生成时用占位 className）。 */
export function previewFileName(template, className) {
  return resolveFileName(template?.fileName || '', {
    className: className || 'ClassName',
    tableName: className || 'ClassName',
    group: template?.group || '',
    name: template?.name || '',
  })
}