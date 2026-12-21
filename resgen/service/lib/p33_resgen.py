#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''
FilePath: pyapp/samples/p33_resgen.py
Description: resource2code 风格 AI 代码生成 —— 资源 + 规则 + LLM = 代码

口径：
- 方案取自 davidfantasy/resource2code（Apache-2.0）：资源管理器（数据库表 / 源码文件）
  + 自定义规则（Markdown 提示词）+ 用户问题 → LLM → JSON 文件列表 → 应用写入；
- 这套方案没有模板引擎，规则本身就是提示词，生成质量由 LLM 决定；
- 数据源复用 p33_mysql_exec 的 mysql_conns（~/.pyflow/sqlfill.sqlite3）；
  上游支持 MySQL / PostgreSQL / SQLite / SQL Server / ClickHouse，本页只接 MySQL；
- 规则与配置落在 ~/.pyflow/resgen.sqlite3：res_rules / res_config；
- LLM 复用应用设置（p16_ai_settings）里的 OpenAI 兼容配置，不另建供应商表；
- 任务异步执行：线程 + 日志列表 + 取消 Event，前端轮询 task；
- 上游 init.sql 的「分页接口查询对象」规则内容截断，这里重写完整；
- 上游 process_file 按文件名（而非完整路径）读文件，这里按 resources[].data 的绝对路径读；
- 默认规则为本项目按上游规则要点重写的中文提示词，未逐字复制上游原文。
'''

import json
import os
import re
import sqlite3
import threading
import time
import uuid
from contextlib import closing

import requests

import p00_home
import p16_ai_settings as ai_settings
from samples import p33_mysql_exec as mysql_exec

_DB_LOCK = threading.RLock()
_TASKS_LOCK = threading.RLock()
_TASKS = {}

DEFAULT_QUESTION = '请基于提供的规则和资源，生成符合要求的代码文件'
DEFAULT_MAX_TOKENS = 4096
MIN_MAX_TOKENS = 256
MAX_MAX_TOKENS = 16384
MAX_RULE_NAME = 100
MAX_RULE_CONTENT = 50000
MAX_QUESTION = 5000
MAX_RESOURCES = 30
MAX_SAMPLE_IDS = 50
MAX_FILE_BYTES = 200 * 1024
MAX_CONTEXT_CHARS = 600000
MAX_FILES = 50
MAX_PATH_CHARS = 1000
MAX_CONTENT_CHARS = 5 * 1024 * 1024
MAX_TREE_NODES = 2000
MAX_DIR_LINES = 600
MAX_TREE_DEPTH = 20
INTENT_TIMEOUT_SECONDS = 30
INTENT_MAX_TOKENS = 24
LLM_TIMEOUT_SECONDS = 180
LLM_MAX_ATTEMPTS = 3
RESULT_TTL_SECONDS = 30 * 60
KEEP_FINISHED_TASKS = 20

SKIP_DIRS = {
    '.git', '.svn', '.hg', 'node_modules', 'dist', 'build', 'target', 'out', 'coverage',
    '.idea', '.vscode', '__pycache__', '.next', '.nuxt', 'vendor', '.tox', '.venv', 'venv',
}

PROFILE_RE = re.compile(r'^[A-Za-z0-9_-]{1,80}$')
THINK_RE = re.compile(r'<think>.*?</think>', re.IGNORECASE | re.DOTALL)

GENERATE_SYSTEM_PROMPT = '''你是代码生成助手，严格根据用户提供的以下信息生成代码文件：
1. 用户提供的资源（数据表 schema、代码示例、规则规范）与问题；
2. 项目源码目录结构（若提供）。

只输出一个 JSON 数组，不要输出解释，也不要用 Markdown 代码块包裹：
[
    {
        "filePath": "基于目录结构推导的完整相对路径；无法判断时为空字符串",
        "fileContent": "文件内容；package / import 必须与 filePath 一致"
    }
]

规则：
1. 如果提供了源码目录结构：根据目录结构与代码类型确定文件落点并填写 filePath，确保 package / import 声明与路径匹配（例如 src/com/example/Service.java → package com.example;）；
2. 如果没有目录结构：filePath 置为空字符串，省略 package 声明，假设所有文件在同一目录；
3. 除 JSON 数组外不要输出任何内容。'''

DEFAULT_RULES = [
    (
        'builtin-do',
        '数据库DO对象',
        '''### 数据库DO对象
1. 对象名使用表名的大驼峰格式，以 DO 结尾；
2. 采用 MyBatis-Plus 的实体对象规范；
3. 主键使用 @TableId(value = "列名", type = IdType.ASSIGN_ID) 自动生成；
4. 把数据库字段注释作为属性注释，使用 Javadoc 格式；
5. 日期时间类型优先使用 LocalDate / LocalDateTime 映射；
6. 与列名满足驼峰对应的字段不需要额外用注解做字段映射。

~~~java
@TableName("device_attr_group")
@Data
public class DeviceAttrGroupDO {

    @TableId(value = "id", type = IdType.ASSIGN_ID)
    private String id;

    private String name;

    private String parentId;
}
~~~''',
    ),
    (
        'builtin-dto',
        '接口DTO对象',
        '''### API 接口 DTO 对象
1. 对象名使用表名的大驼峰格式，以 DTO 结尾；
2. 字段说明使用 SpringDoc 的 @Schema(description = "字段注释")，数据来源于数据库表字段注释；
3. 使用 Lombok 的 @Data 注解；
4. 必填字段使用 jakarta.validation 的校验注解；
5. 日期时间类型优先使用 LocalDate / LocalDateTime 映射。

~~~java
@Data
public class UserDTO {

    private String id;

    @Schema(description = "用户账户")
    private String account;

    @Schema(description = "用户名称")
    private String name;
}
~~~''',
    ),
    (
        'builtin-converter',
        'Converter对象',
        '''### 接口 DTO 和数据库 DO 对象互相转换的 Converter 对象
1. 使用 MapStruct 框架，在 DO 与 DTO 之间互转；
2. 对象名称为 XXXConverter；
3. 字段不完全匹配时只处理匹配的字段，忽略其余字段；
4. 提供 INSTANCE 单例与 toDataObj / toDTO 方法。

~~~java
import org.mapstruct.factory.Mappers;

@Mapper(unmappedTargetPolicy = ReportingPolicy.IGNORE)
public interface DeviceConverter {

    DeviceConverter INSTANCE = Mappers.getMapper(DeviceConverter.class);

    DeviceDO toDataObj(DeviceDTO dto);

    DeviceDTO toDTO(DeviceDO deviceDO);
}
~~~''',
    ),
    (
        'builtin-mapper',
        '数据库Mapper对象',
        '''### 数据库 Mapper 对象
1. MyBatis-Plus 的 Mapper 接口，继承 BaseMapper<XXXDO>，封装对某个 DO 对象的数据库操作；
2. 除上下文明确要求外不额外添加方法。

~~~java
import com.baomidou.mybatisplus.core.mapper.BaseMapper;

public interface DeviceMapper extends BaseMapper<DeviceDO> {

}
~~~''',
    ),
    (
        'builtin-service',
        'Service对象',
        '''### Service 对象
1. 对象名使用表名的大驼峰格式，以 Service 结尾，底层使用 MyBatis-Plus 的 Mapper 操作数据库；
2. 覆盖数据库的增、删、改、按 ID 查询详情、分页查询列表；
3. create / edit 接收 DTO，用 Converter 转成 DO 后调用 Mapper；
4. 如果上下文中有 PageQuery 对象的信息，生成接收 PageQuery 的分页查询方法，并用 MyBatis-Plus 分页插件返回分页结果；
5. 涉及数据库写操作的方法都加 @Transactional。

~~~java
@Service
@RequiredArgsConstructor
public class DeviceService {

    private final DeviceMapper deviceMapper;

    @Transactional
    public String create(DeviceDTO command) {
        DeviceDO deviceDO = DeviceConverter.INSTANCE.toDataObj(command);
        deviceMapper.insert(deviceDO);
        return deviceDO.getId();
    }

    public DeviceDTO detail(String id) {
        DeviceDO deviceDO = deviceMapper.selectById(id);
        if (deviceDO == null) {
            return null;
        }
        return DeviceConverter.INSTANCE.toDTO(deviceDO);
    }
}
~~~''',
    ),
    (
        'builtin-page-query',
        '分页接口查询对象',
        '''### 用于 API 分页接口的查询对象
1. 类名使用表名的大驼峰格式，以 PageQuery 结尾；
2. 固定包含分页字段：private long current = 1; 与 private long size = 10;；
3. 其余字段根据数据表 schema 中适合筛选的列生成（名称、状态、类型、时间范围等），并用 Javadoc 写明含义；
4. 使用 Lombok 的 @Data，日期时间类型优先使用 LocalDate / LocalDateTime；
5. 字段说明可配合 @Schema(description = "...")。

~~~java
@Data
public class DevicePageQuery {

    private long current = 1;

    private long size = 10;

    @Schema(description = "设备名称")
    private String deviceName;
}
~~~''',
    ),
    (
        'builtin-controller',
        'Controller对象',
        '''### 封装 API 接口的 Controller 对象
1. 对象名使用表名的大驼峰格式，以 Controller 结尾；
2. 使用 Spring Boot 与 RESTful 风格：@RestController、@RequestMapping、@RequiredArgsConstructor；
3. 如果上下文中存在 Service 对象的方法，则按其方法生成 API 接口，否则不生成接口；
4. 请求参数（DTO / PageQuery）采用 Spring Validation 的校验规范；
5. 接口地址统一以 /api/实体对象小驼峰 开头，例如 /api/device。

~~~java
@RestController
@RequestMapping("/api/device")
@RequiredArgsConstructor
public class DeviceController {

    private final DeviceService deviceService;

    @PostMapping
    public void create(@Validated @RequestBody DeviceDTO deviceDTO) {
        deviceService.create(deviceDTO);
    }

    @PutMapping
    public void update(@Validated @RequestBody DeviceDTO deviceDTO) {
        deviceService.edit(deviceDTO);
    }

    @DeleteMapping("/{id}")
    public void delete(@PathVariable String id) {
        deviceService.delete(id);
    }

    @GetMapping("/{id}")
    public DeviceDTO detail(@PathVariable String id) {
        return deviceService.detail(id);
    }

    @PostMapping("/page")
    public IPage<DeviceDTO> page(@RequestBody DevicePageQuery pageQuery) {
        return deviceService.page(pageQuery);
    }
}
~~~''',
    ),
]


class ResGenError(Exception):
    def __init__(self, kind, message):
        super().__init__(message)
        self.kind = kind
        self.message = message


class _TaskCancelled(Exception):
    pass


# ---------------------------------------------------------------- 存储


def db_path():
    return p00_home.path('resgen.sqlite3')


def _open_db():
    path = db_path()
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    conn = sqlite3.connect(path, timeout=5)
    conn.row_factory = sqlite3.Row
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    try:
        _ensure_schema(conn)
    except Exception:
        conn.close()
        raise
    return conn


def _ensure_schema(conn):
    conn.executescript(
        '''
        CREATE TABLE IF NOT EXISTS res_rules (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            content TEXT NOT NULL,
            builtin INTEGER NOT NULL DEFAULT 0,
            created_at INTEGER NOT NULL,
            updated_at INTEGER NOT NULL
        );
        CREATE TABLE IF NOT EXISTS res_config (
            key TEXT PRIMARY KEY,
            value TEXT NOT NULL
        );
        '''
    )
    seeded = conn.execute("SELECT value FROM res_config WHERE key = 'rules_seeded'").fetchone()
    if not seeded:
        now = int(time.time() * 1000)
        for index, (rule_id, name, content) in enumerate(DEFAULT_RULES):
            conn.execute(
                'INSERT OR IGNORE INTO res_rules (id, name, content, builtin, created_at, updated_at) '
                'VALUES (?, ?, ?, 1, ?, ?)',
                (rule_id, name, content, now + index, now + index),
            )
        conn.execute("INSERT OR REPLACE INTO res_config (key, value) VALUES ('rules_seeded', '1')")
    conn.commit()


def _get_config(db, key):
    row = db.execute('SELECT value FROM res_config WHERE key = ?', (key,)).fetchone()
    return row['value'] if row else ''


def _set_config(db, key, value):
    db.execute('INSERT OR REPLACE INTO res_config (key, value) VALUES (?, ?)', (key, value))


def _rule_dict(row):
    return {
        'id': row['id'],
        'name': row['name'],
        'content': row['content'],
        'builtin': bool(row['builtin']),
        'updatedAt': int(row['updated_at'] or 0),
    }


def _all_rules(db):
    rows = db.execute(
        'SELECT * FROM res_rules ORDER BY builtin DESC, created_at ASC, rowid ASC'
    ).fetchall()
    return [_rule_dict(row) for row in rows]


# ---------------------------------------------------------------- 参数校验


def _text(value, label, limit, required=False):
    if value is None:
        value = ''
    if not isinstance(value, str):
        raise ResGenError('invalid', f'{label}必须是字符串')
    text = value.strip()
    if required and not text:
        raise ResGenError('invalid', f'{label}不能为空')
    if len(text) > limit:
        raise ResGenError('invalid', f'{label}不能超过 {limit} 个字符')
    return text


def _profile_id(payload):
    profile_id = str((payload or {}).get('profileId') or '').strip()
    if not profile_id:
        raise ResGenError('invalid', '请先选择数据源')
    if not PROFILE_RE.match(profile_id):
        raise ResGenError('invalid', '数据源标识不合法')
    return profile_id


def _int_value(value, label, minimum, maximum):
    if isinstance(value, bool):
        raise ResGenError('invalid', f'{label}必须是整数')
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ResGenError('invalid', f'{label}必须是整数')
    if isinstance(value, float) and value != number:
        raise ResGenError('invalid', f'{label}必须是整数')
    if number < minimum or number > maximum:
        raise ResGenError('invalid', f'{label}需在 {minimum} 到 {maximum} 之间')
    return number


def _bool_value(value):
    if isinstance(value, bool):
        return value
    if value in (0, 1, '0', '1'):
        return bool(int(value))
    return False


def _require_path(value, label='文件路径'):
    if not isinstance(value, str):
        raise ResGenError('invalid', f'{label}必须是字符串')
    text = value.strip()
    if not text:
        raise ResGenError('invalid', f'{label}不能为空')
    if len(text) > MAX_PATH_CHARS:
        raise ResGenError('invalid', f'{label}不能超过 {MAX_PATH_CHARS} 个字符')
    expanded = os.path.expanduser(text)
    if not os.path.isabs(expanded):
        raise ResGenError('invalid', f'{label}必须是绝对路径')
    return os.path.abspath(expanded)


# ---------------------------------------------------------------- AI 调用


def _chat(system_prompt, user_prompt, max_tokens, timeout):
    cfg = ai_settings.effective_config()
    if not cfg.get('configured'):
        message = cfg.get('error') or '尚未配置 AI API key，请在「应用设置」中填写'
        raise ResGenError('ai_config', message)
    endpoint = cfg['base'].rstrip('/') + '/chat/completions'
    payload = {
        'model': cfg['model'],
        'messages': [
            {'role': 'system', 'content': system_prompt},
            {'role': 'user', 'content': user_prompt},
        ],
        'temperature': 0.2,
        'max_tokens': max_tokens,
        'stream': False,
    }
    try:
        response = requests.post(
            endpoint,
            headers={
                'Authorization': f"Bearer {cfg['key']}",
                'Content-Type': 'application/json',
                'Accept': 'application/json',
                'User-Agent': 'pyflow-resgen/1.0',
            },
            json=payload,
            timeout=(10, timeout),
        )
    except requests.Timeout:
        raise ResGenError('ai', f'AI 请求超过 {timeout} 秒')
    except requests.RequestException as ex:
        raise ResGenError('ai', f'请求 AI 失败：{type(ex).__name__}')
    if response.status_code < 200 or response.status_code >= 300:
        detail = ''
        try:
            body = response.json()
            if isinstance(body, dict):
                err = body.get('error')
                if isinstance(err, dict):
                    detail = str(err.get('message') or '')
                elif isinstance(err, str):
                    detail = err
        except ValueError:
            detail = ''
        suffix = f'：{detail[:200]}' if detail else ''
        raise ResGenError('ai', f'AI 接口返回 HTTP {response.status_code}{suffix}')
    try:
        data = response.json()
    except ValueError:
        raise ResGenError('ai', 'AI 返回的不是 JSON')
    choices = data.get('choices') if isinstance(data, dict) else None
    if not isinstance(choices, list) or not choices:
        raise ResGenError('ai', 'AI 返回缺少 choices')
    message = choices[0].get('message') if isinstance(choices[0], dict) else None
    content = message.get('content') if isinstance(message, dict) else ''
    if not isinstance(content, str) or not content.strip():
        raise ResGenError('ai', 'AI 返回了空回复')
    return content


def _first_line_alpha(text):
    cleaned = THINK_RE.sub('', text or '').strip()
    first = cleaned.splitlines()[0] if cleaned else ''
    return re.sub(r'[^A-Za-z]', '', first)


def _check_intent(task, question):
    prompt = (
        '判断下面用户问题的任务类型，只输出其中一个词：\n'
        'CodeGen：生成或修改代码\n'
        'ExecuteSQL：执行 SQL 语句\n'
        'Other：其他任务\n'
        f'用户问题："{question}"\n'
        '只输出 CodeGen / ExecuteSQL / Other 之一，不要输出解释。'
    )
    content = _chat('你是任务意图分类器，只输出一个词。', prompt, INTENT_MAX_TOKENS, INTENT_TIMEOUT_SECONDS)
    _check_cancel(task)
    value = _first_line_alpha(content)
    if value == 'CodeGen':
        return
    if value in ('ExecuteSQL', 'Other'):
        raise ResGenError('intent', '当前不支持该类型的问题处理')
    raise ResGenError('intent', '无法识别用户意图，请调整提示词后重试')


# ---------------------------------------------------------------- 数据库资源


def _mysql_error(ex):
    if isinstance(ex, mysql_exec.SqlExecError):
        return ResGenError('connect', ex.message)
    return ResGenError('connect', mysql_exec._friendly(ex))


def _open_mysql(profile_id):
    try:
        conn = mysql_exec._resolve({'profileId': profile_id})
    except mysql_exec.SqlExecError as ex:
        raise ResGenError('connect', ex.message)
    if not conn.get('database'):
        raise ResGenError('invalid', '该数据源没有填写数据库名，请先编辑数据源补充数据库')
    try:
        return mysql_exec._connect_mysql(conn)
    except mysql_exec.SqlExecError as ex:
        raise ResGenError('connect', ex.message)
    except Exception as ex:
        raise _mysql_error(ex)


def _close_mysql(handle):
    try:
        handle.close()
    except Exception:
        pass


def _db_error(ex):
    if isinstance(ex, mysql_exec.SqlExecError):
        return ResGenError('db', ex.message)
    return ResGenError('db', mysql_exec._friendly(ex))


def _list_tables(profile_id):
    handle = _open_mysql(profile_id)
    try:
        cursor = handle.cursor()
        try:
            cursor.execute('SHOW TABLES')
            rows = cursor.fetchall()
        finally:
            try:
                cursor.close()
            except Exception:
                pass
    except ResGenError:
        raise
    except Exception as ex:
        raise _db_error(ex)
    finally:
        _close_mysql(handle)
    return [str(row[0]) for row in rows if row]


def _fetch_table_schema(profile_id, table_name):
    if not isinstance(table_name, str) or not table_name.strip():
        raise ResGenError('invalid', '数据表名不能为空')
    handle = _open_mysql(profile_id)
    escaped = table_name.replace('`', '``')
    try:
        cursor = handle.cursor()
        try:
            cursor.execute(f'SHOW CREATE TABLE `{escaped}`')
            row = cursor.fetchone()
        finally:
            try:
                cursor.close()
            except Exception:
                pass
    except ResGenError:
        raise
    except Exception as ex:
        raise _db_error(ex)
    finally:
        _close_mysql(handle)
    schema = row[1] if row and len(row) > 1 else ''
    if not schema:
        raise ResGenError('db', f'读取数据表结构失败：{table_name}')
    return str(schema)


# ---------------------------------------------------------------- 源码资源


def _skip_entry(name):
    return name.startswith('.') or name in SKIP_DIRS


def _build_file_tree(root):
    counter = [0]
    truncated = [False]

    def walk(dir_path, depth):
        entries = []
        try:
            names = os.listdir(dir_path)
        except OSError:
            return entries
        infos = []
        for name in names:
            if _skip_entry(name):
                continue
            full = os.path.join(dir_path, name)
            if os.path.islink(full):
                continue
            is_dir = os.path.isdir(full)
            infos.append((not is_dir, name.lower(), name, full, is_dir))
        infos.sort(key=lambda item: (item[0], item[1]))
        for _, _, name, full, is_dir in infos:
            if counter[0] >= MAX_TREE_NODES:
                truncated[0] = True
                break
            counter[0] += 1
            node = {'id': full, 'label': name, 'isFolder': bool(is_dir)}
            if is_dir:
                node['children'] = walk(full, depth + 1) if depth < MAX_TREE_DEPTH else []
                if depth >= MAX_TREE_DEPTH:
                    truncated[0] = True
            entries.append(node)
        return entries

    label = os.path.basename(root.rstrip('\\/')) or root
    return {
        'id': root,
        'label': label,
        'isFolder': True,
        'children': walk(root, 0),
    }, truncated[0]


def _directory_structure(root):
    lines = []

    def walk(dir_path):
        if len(lines) >= MAX_DIR_LINES:
            return
        try:
            names = sorted(os.listdir(dir_path))
        except OSError:
            return
        for name in names:
            if _skip_entry(name):
                continue
            full = os.path.join(dir_path, name)
            if os.path.islink(full) or not os.path.isdir(full):
                continue
            rel = os.path.relpath(full, root).replace(os.sep, '/')
            lines.append('/' + rel)
            if len(lines) >= MAX_DIR_LINES:
                return
            walk(full)

    walk(root)
    return '\n'.join(lines)


def _read_source_file(path):
    if not os.path.isfile(path):
        raise ResGenError('invalid', f'文件不存在：{path}')
    try:
        size = os.path.getsize(path)
    except OSError as ex:
        raise ResGenError('context', f'读取文件失败：{ex.strerror or ex}')
    if size > MAX_FILE_BYTES:
        raise ResGenError('context', f'文件超过 {MAX_FILE_BYTES // 1024}KB，未加入上下文：{os.path.basename(path)}')
    try:
        with open(path, 'rb') as handle:
            raw = handle.read(MAX_FILE_BYTES + 1)
    except OSError as ex:
        raise ResGenError('context', f'读取文件失败：{ex.strerror or ex}')
    if len(raw) > MAX_FILE_BYTES:
        raise ResGenError('context', f'文件超过 {MAX_FILE_BYTES // 1024}KB，未加入上下文：{os.path.basename(path)}')
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        raise ResGenError('context', f'文件不是 UTF-8 文本，无法加入上下文：{os.path.basename(path)}')


# ---------------------------------------------------------------- 上下文与结果解析


def _build_context(task, request):
    parts = [f'#用户问题："{request["question"]}"\n']

    def append(part):
        parts.append(part)
        if sum(len(item) for item in parts) > MAX_CONTEXT_CHARS:
            raise ResGenError('context', f'上下文总长度超过 {MAX_CONTEXT_CHARS} 字符，请减少规则或资源后重试')

    with closing(_open_db()) as db:
        for sample_id in request['sampleIds']:
            row = db.execute('SELECT name, content FROM res_rules WHERE id = ?', (sample_id,)).fetchone()
            if not row:
                raise ResGenError('invalid', f'引用的规则不存在或已删除：{sample_id}')
            append(f'##引用代码示例： {row["name"]}\n```\n{row["content"]}\n```\n')

    for resource in request['resources']:
        if resource['resourceType'] == 'table':
            schema = _fetch_table_schema(resource['data'], resource['name'])
            append(f'##引用数据表schema：{resource["name"]}\n```sql\n{schema}\n```\n')
        else:
            content = _read_source_file(resource['data'])
            append(f'##引用代码文件内容：{resource["data"]}\n```\n{content}\n```\n')

    if request['autoDetectDir']:
        root = request.get('rootSourcePath') or ''
        if root and os.path.isdir(root):
            structure = _directory_structure(root)
            if structure:
                append(f'#当前源码目录结构：\n```\n{structure}\n```\n')
            else:
                task.log('源码目录为空或没有子目录，跳过目录结构', 'Warn')
        else:
            task.log('源码目录不存在，跳过目录结构', 'Warn')

    context = ''.join(parts)
    if len(context) > MAX_CONTEXT_CHARS:
        raise ResGenError('context', f'上下文总长度超过 {MAX_CONTEXT_CHARS} 字符，请减少规则或资源后重试')
    return context


def _path_components(value):
    text = str(value or '').strip()
    if not text:
        return []
    return [
        part for part in re.split(r'[\\/]+', text)
        if part and part not in ('.', '..') and not re.fullmatch(r'[A-Za-z]:', part)
    ]


def _merge_paths(root, sub):
    root = str(root or '').strip()
    sub_comps = _path_components(sub)
    if not root:
        return os.path.join(*sub_comps) if sub_comps else ''
    if not sub_comps:
        return root
    root_comps = _path_components(root)
    max_n = min(len(root_comps), len(sub_comps))
    norm_root = [item.lower() for item in root_comps]
    norm_sub = [item.lower() for item in sub_comps]
    best = 0
    for n in range(1, max_n + 1):
        if norm_root[-n:] == norm_sub[:n]:
            best = n
    if best >= len(sub_comps):
        return root
    return os.path.join(root, *sub_comps[best:])


def _file_name(path):
    parts = [part for part in re.split(r'[\\/]+', str(path or '').strip()) if part]
    return parts[-1] if parts else ''


def _sanitize_json(text):
    return ''.join(ch if ord(ch) >= 32 or ch in '\n\r\t' else ' ' for ch in text)


def _parse_files(content, root):
    text = THINK_RE.sub('', content or '').strip()
    starts = [pos for pos in (text.find('['), text.find('{')) if pos != -1]
    if not starts:
        raise ResGenError('format', 'LLM 回复中没有 JSON')
    start = min(starts)
    end = max(text.rfind(']'), text.rfind('}'))
    if end <= start:
        raise ResGenError('format', 'LLM 回复中的 JSON 不完整')
    candidate = text[start:end + 1]
    try:
        data = json.loads(candidate)
    except json.JSONDecodeError as ex:
        try:
            data = json.loads(_sanitize_json(candidate))
        except json.JSONDecodeError:
            raise ResGenError('format', f'JSON 解析失败：{ex.msg}')
    if not isinstance(data, list):
        raise ResGenError('format', 'LLM 返回的不是文件数组')
    if not data:
        raise ResGenError('format', 'LLM 未返回任何代码文件')
    if len(data) > MAX_FILES:
        raise ResGenError('format', f'LLM 返回的文件数量超过 {MAX_FILES}')
    files = []
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            raise ResGenError('format', f'第 {index + 1} 项不是对象')
        file_path = item.get('filePath')
        file_content = item.get('fileContent')
        if file_path is None:
            file_path = ''
        if not isinstance(file_path, str):
            raise ResGenError('format', f'第 {index + 1} 项的 filePath 不是字符串')
        if not isinstance(file_content, str):
            raise ResGenError('format', f'第 {index + 1} 项的 fileContent 不是字符串')
        if not file_content.strip():
            raise ResGenError('format', f'第 {index + 1} 个文件内容为空')
        rel_path = file_path.strip()
        merged = _merge_paths(root, rel_path) if root else rel_path
        files.append({
            'name': _file_name(rel_path) or 'unknown',
            'path': merged,
            'content': file_content,
        })
    return files


# ---------------------------------------------------------------- 异步任务


class _Task:
    def __init__(self, request):
        self.id = uuid.uuid4().hex
        self.request = request
        self.status = 'running'
        self.logs = []
        self.files = []
        self.error = ''
        self.cancel_event = threading.Event()
        self.lock = threading.Lock()
        self.finished_at = 0
        self.log('开始执行代码生成任务')

    def log(self, message, level='Info'):
        with self.lock:
            self.logs.append({
                'timestamp': int(time.time() * 1000),
                'message': str(message),
                'level': level,
            })

    def snapshot(self):
        with self.lock:
            data = {
                'id': self.id,
                'status': self.status,
                'logs': [dict(item) for item in self.logs],
            }
            if self.status == 'completed':
                data['files'] = [dict(item) for item in self.files]
            if self.error:
                data['error'] = self.error
            return data


def _check_cancel(task):
    if task.cancel_event.is_set():
        raise _TaskCancelled()


def _finish(task, status, error=''):
    with task.lock:
        if task.status == 'cancelled':
            return
        task.status = status
        task.error = error or ''
        task.finished_at = time.time()


def _run_task(task):
    request = task.request
    try:
        _check_cancel(task)
        task.log('正在分析用户意图')
        _check_intent(task, request['question'])
        _check_cancel(task)
        task.log('正在构建与问题相关联的上下文')
        context = _build_context(task, request)
        task.log('上下文已构建完成')
        _check_cancel(task)
        task.log('开始提交问题到LLM')
        files = None
        for attempt in range(1, LLM_MAX_ATTEMPTS + 1):
            _check_cancel(task)
            content = _chat(
                GENERATE_SYSTEM_PROMPT, context, request['maxTokens'], LLM_TIMEOUT_SECONDS,
            )
            _check_cancel(task)
            task.log('LLM已完成回答')
            try:
                files = _parse_files(content, request.get('rootSourcePath') or '')
                break
            except ResGenError as ex:
                if attempt < LLM_MAX_ATTEMPTS:
                    task.log(f'LLM回复格式错误，正在重试 ({attempt}/{LLM_MAX_ATTEMPTS})：{ex.message}', 'Warn')
                    continue
                raise
        with task.lock:
            task.files = files or []
        task.log('任务执行完成')
        _finish(task, 'completed')
    except _TaskCancelled:
        return
    except ResGenError as ex:
        task.log(f'任务执行失败: {ex.message}', 'Error')
        _finish(task, 'failed', ex.message)
    except Exception as ex:
        task.log(f'任务执行失败: {ex}', 'Error')
        _finish(task, 'failed', str(ex))


def _prune_tasks():
    now = time.time()
    with _TASKS_LOCK:
        finished = [
            item for item in _TASKS.values()
            if item.status != 'running' and item.finished_at
        ]
        expired = [item.id for item in finished if now - item.finished_at > RESULT_TTL_SECONDS]
        for task_id in expired:
            _TASKS.pop(task_id, None)
        finished = sorted(
            (item for item in _TASKS.values() if item.status != 'running' and item.finished_at),
            key=lambda item: item.finished_at,
        )
        overflow = len(finished) - KEEP_FINISHED_TASKS
        for index in range(max(0, overflow)):
            _TASKS.pop(finished[index].id, None)


def _get_task(payload):
    task_id = _text((payload or {}).get('taskId'), '任务 id', 80, required=True)
    with _TASKS_LOCK:
        task = _TASKS.get(task_id)
    if not task:
        raise ResGenError('not_found', '任务不存在或已过期')
    return task


# ---------------------------------------------------------------- 动作


def _act_defaults(payload):
    with closing(_open_db()) as db:
        root = _get_config(db, 'root_source_path')
    return {
        'ok': True,
        'question': DEFAULT_QUESTION,
        'maxTokens': DEFAULT_MAX_TOKENS,
        'maxTokensRange': [MIN_MAX_TOKENS, MAX_MAX_TOKENS],
        'llm': ai_settings.status(),
        'rootSourcePath': root,
        'skipDirs': sorted(SKIP_DIRS),
        'maxFileBytes': MAX_FILE_BYTES,
        'maxResources': MAX_RESOURCES,
    }


def _act_llm_status(payload):
    return {'ok': True, 'llm': ai_settings.status()}


def _act_rules(payload):
    with closing(_open_db()) as db:
        return {'ok': True, 'rules': _all_rules(db)}


def _act_rule_save(payload):
    rule_id = _text(payload.get('id'), '规则 id', 80)
    name = _text(payload.get('name'), '规则名称', MAX_RULE_NAME, required=True)
    content = _text(payload.get('content'), '规则内容', MAX_RULE_CONTENT, required=True)
    with _DB_LOCK, closing(_open_db()) as db:
        now = int(time.time() * 1000)
        if rule_id:
            row = db.execute('SELECT * FROM res_rules WHERE id = ?', (rule_id,)).fetchone()
            if not row:
                raise ResGenError('not_found', '规则不存在或已删除')
            db.execute(
                'UPDATE res_rules SET name = ?, content = ?, updated_at = ? WHERE id = ?',
                (name, content, now, rule_id),
            )
            builtin = bool(row['builtin'])
            created_at = int(row['created_at'] or now)
        else:
            rule_id = uuid.uuid4().hex
            builtin = False
            created_at = now
            db.execute(
                'INSERT INTO res_rules (id, name, content, builtin, created_at, updated_at) '
                'VALUES (?, ?, ?, 0, ?, ?)',
                (rule_id, name, content, created_at, now),
            )
        db.commit()
        return {
            'ok': True,
            'rule': {
                'id': rule_id, 'name': name, 'content': content,
                'builtin': builtin, 'updatedAt': now,
            },
        }


def _act_rule_delete(payload):
    rule_id = _text(payload.get('id'), '规则 id', 80, required=True)
    with _DB_LOCK, closing(_open_db()) as db:
        row = db.execute('SELECT id FROM res_rules WHERE id = ?', (rule_id,)).fetchone()
        if not row:
            raise ResGenError('not_found', '规则不存在或已删除')
        db.execute('DELETE FROM res_rules WHERE id = ?', (rule_id,))
        db.commit()
    return {'ok': True, 'id': rule_id}


def _act_rule_reset(payload):
    with _DB_LOCK, closing(_open_db()) as db:
        now = int(time.time() * 1000)
        for index, (rule_id, name, content) in enumerate(DEFAULT_RULES):
            db.execute(
                'INSERT INTO res_rules (id, name, content, builtin, created_at, updated_at) '
                'VALUES (?, ?, ?, 1, ?, ?) '
                'ON CONFLICT(id) DO UPDATE SET name = excluded.name, content = excluded.content, '
                'builtin = 1, updated_at = excluded.updated_at',
                (rule_id, name, content, now + index, now),
            )
        db.commit()
        return {'ok': True, 'rules': _all_rules(db)}


def _act_config_get(payload):
    with closing(_open_db()) as db:
        return {'ok': True, 'rootSourcePath': _get_config(db, 'root_source_path')}


def _act_config_set(payload):
    raw = payload.get('rootSourcePath')
    if raw is None:
        raw = ''
    if not isinstance(raw, str):
        raise ResGenError('invalid', '源码目录必须是字符串')
    text = raw.strip()
    if not text:
        path = ''
    else:
        expanded = os.path.abspath(os.path.expanduser(text))
        if not os.path.isdir(expanded):
            raise ResGenError('invalid', '源码目录不存在或不是文件夹')
        path = expanded
    with _DB_LOCK, closing(_open_db()) as db:
        _set_config(db, 'root_source_path', path)
        db.commit()
    return {'ok': True, 'rootSourcePath': path}


def _act_tables(payload):
    profile_id = _profile_id(payload)
    return {'ok': True, 'tables': _list_tables(profile_id)}


def _act_file_tree(payload):
    raw = payload.get('path')
    if raw is None:
        raw = ''
    if not isinstance(raw, str):
        raise ResGenError('invalid', '目录路径必须是字符串')
    path = raw.strip()
    if not path:
        with closing(_open_db()) as db:
            path = _get_config(db, 'root_source_path')
    if not path:
        raise ResGenError('invalid', '尚未设置源码目录，请先选择目录')
    full = os.path.abspath(os.path.expanduser(path))
    if not os.path.isdir(full):
        raise ResGenError('invalid', '源码目录不存在或不是文件夹')
    tree, truncated = _build_file_tree(full)
    return {'ok': True, 'root': full, 'tree': tree, 'truncated': truncated, 'maxNodes': MAX_TREE_NODES}


def _normalize_resources(raw):
    if raw is None:
        raw = []
    if not isinstance(raw, list):
        raise ResGenError('invalid', '依赖资源必须是数组')
    if len(raw) > MAX_RESOURCES:
        raise ResGenError('invalid', f'依赖资源不能超过 {MAX_RESOURCES} 项')
    seen = set()
    resources = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict):
            raise ResGenError('invalid', f'第 {index + 1} 个依赖资源格式不正确')
        resource_type = _text(item.get('resourceType'), f'第 {index + 1} 个依赖资源类型', 20)
        if resource_type not in ('table', 'file'):
            raise ResGenError('invalid', f'第 {index + 1} 个依赖资源类型只能是 table 或 file')
        name = _text(item.get('name'), f'第 {index + 1} 个依赖资源名称', 200)
        data = _text(item.get('data'), f'第 {index + 1} 个依赖资源数据', MAX_PATH_CHARS)
        if resource_type == 'table':
            if not name:
                raise ResGenError('invalid', f'第 {index + 1} 个数据表资源缺少表名')
            if '\x00' in name or '\n' in name or '\r' in name:
                raise ResGenError('invalid', f'第 {index + 1} 个数据表名不合法')
            if not data:
                raise ResGenError('invalid', f'数据表 {name} 缺少数据源标识')
            if not PROFILE_RE.match(data):
                raise ResGenError('invalid', f'数据源标识不合法：{data}')
        else:
            if not data:
                raise ResGenError('invalid', f'第 {index + 1} 个文件资源缺少路径')
            expanded = os.path.abspath(os.path.expanduser(data))
            if not os.path.isabs(os.path.expanduser(data)):
                raise ResGenError('invalid', f'文件资源必须是绝对路径：{name or data}')
            if not os.path.isfile(expanded):
                raise ResGenError('invalid', f'文件不存在：{name or data}')
            try:
                size = os.path.getsize(expanded)
            except OSError:
                size = 0
            if size > MAX_FILE_BYTES:
                raise ResGenError('invalid', f'文件超过 {MAX_FILE_BYTES // 1024}KB，未加入上下文：{name or expanded}')
            data = expanded
            if not name:
                name = os.path.basename(expanded)
        key = (resource_type, data, name)
        if key in seen:
            continue
        seen.add(key)
        resources.append({'resourceType': resource_type, 'name': name, 'data': data})
    return resources


def _act_start(payload):
    question = _text(payload.get('question'), '代码生成提示词', MAX_QUESTION, required=True)
    max_tokens = _int_value(
        payload.get('maxTokens', DEFAULT_MAX_TOKENS), '最大输出 Token', MIN_MAX_TOKENS, MAX_MAX_TOKENS,
    )
    auto_detect = _bool_value(payload.get('autoDetectDir'))

    raw_ids = payload.get('sampleIds')
    if raw_ids is None:
        raw_ids = []
    if not isinstance(raw_ids, list):
        raise ResGenError('invalid', '规则列表必须是数组')
    if len(raw_ids) > MAX_SAMPLE_IDS:
        raise ResGenError('invalid', f'规则数量不能超过 {MAX_SAMPLE_IDS}')
    sample_ids = []
    for item in raw_ids:
        sample_id = _text(item, '规则 id', 80)
        if not sample_id:
            continue
        if sample_id not in sample_ids:
            sample_ids.append(sample_id)

    resources = _normalize_resources(payload.get('resources'))

    with closing(_open_db()) as db:
        root = _get_config(db, 'root_source_path')
        if sample_ids:
            placeholders = ','.join('?' for _ in sample_ids)
            rows = db.execute(f'SELECT id FROM res_rules WHERE id IN ({placeholders})', sample_ids).fetchall()
            existing = {row['id'] for row in rows}
            missing = [item for item in sample_ids if item not in existing]
            if missing:
                raise ResGenError('invalid', f'引用的规则不存在或已删除：{missing[0]}')

    if auto_detect:
        if not root:
            raise ResGenError('invalid', '已勾选自动判断生成目录，请先选择源码目录或取消勾选')
        if not os.path.isdir(root):
            raise ResGenError('invalid', '源码目录不存在或不是文件夹，请重新选择')

    cfg = ai_settings.effective_config()
    if not cfg.get('configured'):
        message = cfg.get('error') or '尚未配置 AI API key，请在「应用设置」中填写'
        raise ResGenError('ai_config', message)

    request = {
        'question': question,
        'sampleIds': sample_ids,
        'resources': resources,
        'autoDetectDir': auto_detect,
        'maxTokens': max_tokens,
        'rootSourcePath': root,
    }
    _prune_tasks()
    task = _Task(request)
    with _TASKS_LOCK:
        _TASKS[task.id] = task
    threading.Thread(target=_run_task, args=(task,), daemon=True, name=f'resgen-{task.id[:8]}').start()
    return {'ok': True, 'taskId': task.id}


def _act_task(payload):
    task = _get_task(payload)
    return {'ok': True, 'task': task.snapshot()}


def _act_cancel(payload):
    task = _get_task(payload)
    if task.status == 'running':
        task.cancel_event.set()
        with task.lock:
            if task.status == 'running':
                task.status = 'cancelled'
                task.finished_at = time.time()
                task.logs.append({
                    'timestamp': int(time.time() * 1000),
                    'message': '任务已取消',
                    'level': 'Warn',
                })
    return {'ok': True, 'task': task.snapshot()}


def _act_file_exists(payload):
    path = _require_path(payload.get('path'))
    return {'ok': True, 'exists': os.path.isfile(path)}


def _act_save_file(payload):
    path = _require_path(payload.get('path'))
    content = payload.get('content')
    if not isinstance(content, str):
        raise ResGenError('invalid', '文件内容必须是字符串')
    if len(content) > MAX_CONTENT_CHARS:
        raise ResGenError('invalid', f'文件内容不能超过 {MAX_CONTENT_CHARS // (1024 * 1024)}MB')
    if os.path.isdir(path):
        raise ResGenError('write', '目标路径是一个文件夹，请填写完整文件路径')
    existed = os.path.isfile(path)
    try:
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, 'w', encoding='utf-8', newline='') as handle:
            handle.write(content)
    except OSError as ex:
        raise ResGenError('write', f'写入文件失败：{ex.strerror or ex}')
    return {'ok': True, 'path': path, 'created': not existed}


_ACTIONS = {
    'defaults': _act_defaults,
    'llmStatus': _act_llm_status,
    'rules': _act_rules,
    'ruleSave': _act_rule_save,
    'ruleDelete': _act_rule_delete,
    'ruleReset': _act_rule_reset,
    'configGet': _act_config_get,
    'configSet': _act_config_set,
    'tables': _act_tables,
    'fileTree': _act_file_tree,
    'start': _act_start,
    'task': _act_task,
    'cancel': _act_cancel,
    'fileExists': _act_file_exists,
    'saveFile': _act_save_file,
}


def dispatch(action, payload=None):
    handler = _ACTIONS.get(str(action or ''))
    if not handler:
        return {'ok': False, 'kind': 'invalid', 'message': f'未知操作：{action}'}
    try:
        return handler(payload if isinstance(payload, dict) else {})
    except ResGenError as ex:
        return {'ok': False, 'kind': ex.kind, 'message': ex.message}
    except Exception as ex:
        return {'ok': False, 'kind': 'internal', 'message': f'操作失败：{ex}'}