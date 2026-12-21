// resource2code 风格 AI 代码生成页的纯逻辑，便于脱离 pywebview 做单测。

export const TASK_STATUS_LABELS = {
  running: '执行中',
  completed: '已完成',
  failed: '执行失败',
  cancelled: '已取消',
}

const EXT_LANGUAGE = {
  java: 'java',
  xml: 'xml',
  sql: 'sql',
  md: 'markdown',
  markdown: 'markdown',
  ts: 'typescript',
  tsx: 'typescript',
  js: 'javascript',
  jsx: 'javascript',
  mjs: 'javascript',
  cjs: 'javascript',
  vue: 'vue',
  html: 'html',
  htm: 'html',
  json: 'json',
  yml: 'yaml',
  yaml: 'yaml',
  css: 'css',
  scss: 'css',
  less: 'css',
}

export function formatLogTime(ms) {
  const value = Number(ms)
  if (!value || value < 0) return '—'
  const date = new Date(value)
  const pad = (n) => String(n).padStart(2, '0')
  return `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

export function statusLabel(status) {
  return TASK_STATUS_LABELS[status] || status || '—'
}

function decorateFileNode(node) {
  if (node.isFolder) {
    return {
      ...node,
      kind: 'source-folder',
      children: (node.children || []).map(decorateFileNode),
    }
  }
  return {
    ...node,
    kind: 'file',
    resource: { resourceType: 'file', name: node.label, data: node.id },
  }
}

/** 合并数据库连接与源码目录，生成左栏资源树。 */
export function buildExplorerTree({
  profiles = [], tablesByProfile = {}, fileTree = null, sourceRoot = '',
} = {}) {
  const dbChildren = []
  for (const profile of profiles) {
    const state = tablesByProfile[profile.id] || {}
    const children = []
    if (state.loading) {
      children.push({ id: `hint:loading:${profile.id}`, label: '读取表…', kind: 'hint', isFolder: false })
    } else if (state.error) {
      children.push({ id: `hint:error:${profile.id}`, label: `读取表失败：${state.error}`, kind: 'hint', isFolder: false })
    } else {
      for (const table of state.tables || []) {
        children.push({
          id: `table:${profile.id}:${table}`,
          label: table,
          kind: 'table',
          isFolder: false,
          resource: { resourceType: 'table', name: table, data: profile.id },
        })
      }
      if (!children.length) {
        children.push({ id: `hint:empty:${profile.id}`, label: '（没有表）', kind: 'hint', isFolder: false })
      }
    }
    dbChildren.push({
      id: `db:${profile.id}`,
      label: profile.name || profile.database || profile.host || '数据源',
      kind: 'database',
      isFolder: true,
      profile,
      children,
    })
  }
  if (!dbChildren.length) {
    dbChildren.push({ id: 'hint:no-db', label: '还没有数据源，点 ＋ 新增', kind: 'hint', isFolder: false })
  }

  const sourceChildren = fileTree
    ? [decorateFileNode(fileTree)]
    : [{
      id: 'hint:no-source',
      label: sourceRoot ? '尚未读取源码目录' : '未选择源码目录，点「选择目录」',
      kind: 'hint',
      isFolder: false,
    }]

  return [
    { id: 'database-root', label: '数据库连接', kind: 'database-root', isFolder: true, children: dbChildren },
    { id: 'source-root', label: '源代码', kind: 'source-root', isFolder: true, children: sourceChildren },
  ]
}

/** 搜索时只保留命中的表 / 文件及其祖先目录。 */
export function filterExplorerTree(nodes, keyword) {
  const text = String(keyword || '').trim().toLowerCase()
  if (!text) return nodes
  const walk = (list) => {
    const out = []
    for (const node of list) {
      if (node.kind === 'hint') continue
      const labelMatch = String(node.label || '').toLowerCase().includes(text)
      if (node.isFolder) {
        if (labelMatch) {
          out.push(node)
        } else {
          const children = walk(node.children || [])
          if (children.length) out.push({ ...node, children })
        }
      } else if (labelMatch) {
        out.push(node)
      }
    }
    return out
  }
  return walk(nodes)
}

/** 按折叠集合把资源树摊平成可渲染的行。 */
export function flattenExplorer(nodes, collapsed = new Set()) {
  const rows = []
  const walk = (list, depth) => {
    for (const node of list) {
      const hasChildren = Boolean(node.isFolder && node.children && node.children.length)
      rows.push({ node, depth, hasChildren })
      if (hasChildren && !collapsed.has(node.id)) walk(node.children, depth + 1)
    }
  }
  walk(nodes, 0)
  return rows
}

export function resourceKey(resource) {
  if (!resource) return ''
  return `${resource.resourceType}|${resource.data}|${resource.name}`
}

export function hasResource(resources, resource) {
  const key = resourceKey(resource)
  return Boolean(key) && resources.some((item) => resourceKey(item) === key)
}

export function appendResource(resources, resource) {
  if (!resource) return { list: resources, added: false }
  if (hasResource(resources, resource)) return { list: resources, added: false }
  return { list: [...resources, resource], added: true }
}

export function removeResource(resources, index) {
  return resources.filter((_, i) => i !== index)
}

export function resourceLabel(resource) {
  const prefix = resource.resourceType === 'table' ? '表' : '文件'
  return `${prefix} · ${resource.name}`
}

export function toggleId(ids, id) {
  return ids.includes(id) ? ids.filter((item) => item !== id) : [...ids, id]
}

export function toggleCollapsed(collapsed, id) {
  const next = new Set(collapsed)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  return next
}

export function filterRules(rules, keyword) {
  const text = String(keyword || '').trim().toLowerCase()
  if (!text) return rules
  return rules.filter((rule) => `${rule.name}\n${rule.content || ''}`.toLowerCase().includes(text))
}

export function ruleExcerpt(content, limit = 72) {
  const text = String(content || '').replace(/\s+/g, ' ').trim()
  if (!text) return '（空规则）'
  return text.length > limit ? `${text.slice(0, limit)}…` : text
}

export function joinPath(dir, name) {
  const base = String(dir || '').replace(/[\\/]+$/, '')
  if (!base) return name || ''
  const sep = base.includes('\\') && !base.includes('/') ? '\\' : '/'
  return `${base}${sep}${name || ''}`
}

export function languageOf(name) {
  const text = String(name || '')
  const dot = text.lastIndexOf('.')
  if (dot === -1 || dot === text.length - 1) return 'plaintext'
  return EXT_LANGUAGE[text.slice(dot + 1).toLowerCase()] || 'plaintext'
}

export function normalizeResultFiles(files = []) {
  return (files || []).map((file) => ({
    name: file.name || 'unknown',
    path: file.path || '',
    content: file.content || '',
    applied: false,
  }))
}

export function markFileApplied(files, index) {
  return files.map((file, i) => (i === index ? { ...file, applied: true } : file))
}

export function appliedCount(files) {
  return (files || []).filter((file) => file.applied).length
}