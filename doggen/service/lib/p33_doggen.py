#!/usr/bin/env python3
# -*- coding: utf-8 -*-
'''
FilePath: pyapp/samples/p33_doggen.py
Description: 大狼狗代码生成器（SpringBootCodeGenerator 复刻）—— FreeMarker 模板 + SQL/JSON 解析

口径：
- 复刻 moshowgame/SpringBootCodeGenerator（又名「大狼狗代码生成器」，MIT License）；
- 不是 AI 生成：输入 DDL / SELECT / CREATE / INSERT SQL 或 JSON，解析成 ClassInfo，
  再用 48 个 FreeMarker 模板（13 个 group：main 26 个 + legacy 22 个）渲染代码；
- 模板与 template.json 原样放在 pyapp/templates/doggen/（保留上游 MIT 声明，见同目录 LICENSE.txt）；
- 不依赖 Java / JSqlParser / FreeMarker 运行时：SQL/JSON 解析与 FreeMarker 子集渲染器都在本文件用 Python 实现；
- 相对上游修正：
  1. returnUtil 未赋值 → 默认从 returnUtilSuccess 推导（ResponseUtil.success → ResponseUtil），支持 options.returnUtil；
  2. 非 DDL 模式缺 swaggerClass 导致 swagger.yml 类型为空 → 所有模式统一补 string，JSON/INSERT 等默认注释更完整；
  3. insert-sql 类名直接使用原始表名 / 不应用 ignorePrefix → 与 DDL 一致做前缀忽略与 UpperCamel 类名；
  4. UpperUnderScoreCase 沿用上游先把整串转大写再逐字符插下划线的缺陷 → 改为先转下划线再整体大写；
  5. 单字母命名被 lowerCaseFirst 吞成空串 → 修复；
  6. DDL 字段注释/类型括号内逗号改用括号与引号感知切分；SELECT 表达式支持 AS 别名（上游只支持列）；
  7. SELECT * 给出明确提示而不是内部异常；
  8. JSON 数组里的对象展开首项键名（上游直接写入序列化 JSON 字符串）；
  9. SQL/JSON 解析与渲染错误返回中文可读提示。
- 文件输出沿用上游：fileName 占位符 ${className}/${tableName}/${group}/${name}，ZIP 按 group/fileName 分目录、
  同名加 _1 序号；默认开启「古法印章」HeritageUtil（文件头注释 + ZIP 首个条目「手工代码认证书.txt」）。
'''

from __future__ import annotations

import datetime
import io
import json
import os
import re
import sys
import tempfile
import zipfile

import p00_home  # noqa: F401  （保持与其它 p33_* 模块一致的依赖入口）

MAX_SQL_CHARS = 200000
MAX_PATH_CHARS = 1000
DEFAULT_TEMPLATE_DIR = ('templates', 'doggen')

SAMPLE_DDL = """CREATE TABLE `sys_user_info` (
  `user_id` int(11) NOT NULL AUTO_INCREMENT COMMENT '用户编号',
  `user_name` varchar(255) NOT NULL COMMENT '用户名',
  `status` tinyint(1) NOT NULL COMMENT '状态',
  `create_time` datetime NOT NULL COMMENT '创建时间',
  PRIMARY KEY (`user_id`)
) ENGINE=InnoDB DEFAULT CHARSET=utf8 COMMENT='用户信息';"""

SAMPLE_SELECT = """SELECT u.user_id, u.user_name AS userName, u.status, u.create_time
FROM sys_user_info u
WHERE u.status = 1;"""

SAMPLE_INSERT = """INSERT INTO sys_user_info (user_id, user_name, status, create_time)
VALUES (1, 'admin', 1, '2026-12-19 10:00:00');"""

SAMPLE_JSON = """[
  {
    "id": 1,
    "userName": "admin",
    "tags": ["vip", "beta"],
    "profile": {"level": 3, "city": "北京"}
  }
]"""

DEFAULT_OPTIONS = {
    'dataType': 'sql',
    'authorName': 'zhengkai.blog.csdn.net',
    'packageName': 'com.software.system',
    'returnUtilSuccess': 'ResponseUtil.success',
    'returnUtilFailure': 'ResponseUtil.error',
    'returnUtil': 'ResponseUtil',
    'ignorePrefix': 'sys_',
    'tinyintTransType': 'int',
    'timeTransType': 'Date',
    'nameCaseType': 'CamelCase',
    'isPackageType': True,
    'isSwagger': False,
    'isAutoImport': False,
    'isWithPackage': False,
    'isComment': True,
    'isLombok': True,
    'isHeritage': True,
}

DATA_TYPES = [
    {'value': 'sql', 'label': 'DDL SQL'},
    {'value': 'select-sql', 'label': 'SELECT SQL'},
    {'value': 'create-sql', 'label': 'CREATE SQL'},
    {'value': 'insert-sql', 'label': 'INSERT SQL'},
    {'value': 'json', 'label': 'JSON'},
]

NAME_CASE_TYPES = [
    {'value': 'CamelCase', 'label': '小驼峰 camelCase'},
    {'value': 'UnderScoreCase', 'label': '下划线 snake_case'},
    {'value': 'UpperUnderScoreCase', 'label': '大写下划线 UPPER_SNAKE'},
]

TINYINT_TYPES = [
    {'value': 'int', 'label': 'Integer / int'},
    {'value': 'byte', 'label': 'Byte'},
    {'value': 'boolean', 'label': 'Boolean'},
]

TIME_TYPES = [
    {'value': 'Date', 'label': 'java.util.Date'},
    {'value': 'LocalDateTime', 'label': 'LocalDateTime'},
]

JAVA_TYPE_MAP = {
    'bigint': 'Long',
    'int': 'Integer',
    'tinyint': 'Integer',
    'smallint': 'Integer',
    'mediumint': 'Integer',
    'integer': 'Integer',
    'float': 'Float',
    'double': 'Double',
    'decimal': 'Double',
    'bit': 'Boolean',
    'char': 'String',
    'varchar': 'String',
    'varchar2': 'String',
    'tinytext': 'String',
    'text': 'String',
    'mediumtext': 'String',
    'longtext': 'String',
    'date': 'Date',
    'datetime': 'Date',
    'timestamp': 'Date',
    'number': 'BigDecimal',
}

SWAGGER_TYPE_MAP = {
    'bigint': 'integer',
    'int': 'integer',
    'tinyint': 'integer',
    'smallint': 'integer',
    'mediumint': 'integer',
    'integer': 'integer',
    'boolean': 'boolean',
    'float': 'number',
    'double': 'number',
    'decimal': 'number',
    'varchar2': 'string',
    'number': 'number',
}

HERITAGE_LINE_1 = '🏺 古法编程·非遗传承 | Traditional Code Craft since 2018'
HERITAGE_LINE_2 = '本代码由手作模板工艺生成，非 AI vibe coding 之作 | Handcrafted, not AI-generated.'

LANGUAGE_BY_EXT = {
    'java': 'java',
    'xml': 'xml',
    'sql': 'sql',
    'yml': 'yaml',
    'yaml': 'yaml',
    'json': 'json',
    'vue': 'html',
    'html': 'html',
    'md': 'markdown',
    'js': 'javascript',
    'jjs': 'javascript',
    'properties': 'plaintext',
    'txt': 'plaintext',
}


class DoggenError(Exception):
    def __init__(self, kind: str, message: str):
        super().__init__(message)
        self.kind = kind
        self.message = message


# ================================================================ 基础命名工具


def upper_case_first(text: str) -> str:
    if not text:
        return text
    return text[:1].upper() + text[1:]


def lower_case_first(text: str) -> str:
    if not text:
        return ''
    return text[:1].lower() + text[1:]


def underline_to_camel_case(text: str) -> str:
    result = []
    flag = False
    for ch in text or '':
        if ch == '_':
            flag = True
        else:
            if flag:
                result.append(ch.upper())
                flag = False
            else:
                result.append(ch)
    return ''.join(result)


def to_underline(text: str, upper: bool = False) -> str:
    if text is None or not text.strip():
        return text
    result = []
    pre_is_underscore = False
    for i, ch in enumerate(text):
        if ch == '_':
            pre_is_underscore = True
        elif ch == '-':
            ch = '_'
            pre_is_underscore = True
        elif 'A' <= ch <= 'Z':
            if not pre_is_underscore and i > 0:
                result.append('_')
            pre_is_underscore = False
        else:
            pre_is_underscore = False
        result.append(ch.upper() if upper else ch.lower())
    return ''.join(result)


def to_lower_camel(text: str) -> str:
    if text is None or not text.strip():
        return text
    result = []
    pre = '\0'
    for ch in text:
        if ch in '-—​_':
            pre = '_'
            continue
        ch2 = ch
        if pre == '_':
            ch2 = ch.upper()
            pre = ch2
        elif 'A' <= pre <= 'Z':
            pre = ch
            ch2 = ch.lower()
        else:
            pre = ch
        result.append(ch2)
    return lower_case_first(''.join(result))


def convert_name(name: str, case_type: str) -> str:
    if case_type == 'CamelCase':
        return to_lower_camel(name)
    if case_type == 'UnderScoreCase':
        return to_underline(name, False)
    if case_type == 'UpperUnderScoreCase':
        # 上游是 toUnderline(name.toUpperCase(), true)，会把 USERNAME 拆成 U_S_E_R_N_A_M_E；
        # 这里改为先转下划线再整体大写（UserInfo / user_name → USER_INFO）。
        return (to_underline(name, False) or '').upper()
    return name


def normalize_table_name(raw_table: str, options: dict):
    '''返回 (tableName, originTableName, className)。'''
    origin = _clean_identifier(raw_table)
    table = origin
    prefix = str(options.get('ignorePrefix') or '')
    if prefix:
        try:
            table = re.sub(prefix, '', table)
        except re.error:
            table = table.replace(prefix, '')
    class_name = upper_case_first(underline_to_camel_case(table)).replace('_', '')
    return table, origin, class_name


def _clean_identifier(raw: str) -> str:
    text = (raw or '').strip()
    if not text:
        return ''
    # 去 schema 前缀：`db`.`table` / db.table / `table`
    parts = _split_qualified_name(text)
    last = parts[-1] if parts else text
    last = last.strip().strip('`"\'')
    last = re.sub(r'\s+', '', last)
    return last


def _split_qualified_name(text: str):
    parts, buf, quote = [], [], None
    for ch in text:
        if quote:
            if ch == quote:
                quote = None
            else:
                buf.append(ch)
        elif ch in '`"\'':
            quote = ch
        elif ch == '.':
            parts.append(''.join(buf))
            buf = []
        else:
            buf.append(ch)
    parts.append(''.join(buf))
    return [p.strip() for p in parts if p.strip()]


def _coerce_bool(value, default=False):
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    text = str(value).strip().lower()
    if text in ('true', '1', 'yes', 'on'):
        return True
    if text in ('false', '0', 'no', 'off', ''):
        return False
    return default


def _merge_options(raw):
    options = dict(DEFAULT_OPTIONS)
    if isinstance(raw, dict):
        for key in DEFAULT_OPTIONS:
            if key in raw and raw[key] is not None:
                options[key] = raw[key]
    for key in ('isPackageType', 'isSwagger', 'isAutoImport', 'isWithPackage', 'isComment', 'isLombok', 'isHeritage'):
        options[key] = _coerce_bool(options.get(key), DEFAULT_OPTIONS[key])
    options['dataType'] = str(options.get('dataType') or 'sql').strip()
    success = str(options.get('returnUtilSuccess') or '').strip()
    derived = success.rsplit('.', 1)[0] if '.' in success else (success or '')
    provided_util = str(raw.get('returnUtil') or '').strip() if isinstance(raw, dict) else ''
    current_util = str(options.get('returnUtil') or '').strip()
    if not provided_util and success:
        options['returnUtil'] = derived
    elif not current_util:
        options['returnUtil'] = derived
    elif current_util == DEFAULT_OPTIONS['returnUtil'] and derived and derived != DEFAULT_OPTIONS['returnUtil']:
        # 前端只改了 returnUtilSuccess、没动 returnUtil 时跟随推导，避免 pluscontroller 里继续用旧工具类
        options['returnUtil'] = derived
    for key in ('authorName', 'packageName', 'returnUtilSuccess', 'returnUtilFailure', 'ignorePrefix',
                'nameCaseType', 'tinyintTransType', 'timeTransType'):
        options[key] = '' if options.get(key) is None else str(options.get(key))
    return options


# ================================================================ SQL / JSON 解析


def _preprocess_sql(sql: str) -> str:
    return (sql or '').strip().replace("'", '`').replace('"', '`').replace('，', ',')


def _split_top_level(text: str, sep: str = ','):
    '''按顶层分隔符切分，忽略括号内与引号（单/双/反引号）内的分隔符。'''
    items, buf, depth, quote = [], [], 0, None
    i = 0
    while i < len(text):
        ch = text[i]
        if quote:
            buf.append(ch)
            if ch == '\\' and quote in ('"', "'") and i + 1 < len(text):
                i += 1
                buf.append(text[i])
            elif ch == quote:
                quote = None
        else:
            if ch in ('`', '"', "'"):
                quote = ch
                buf.append(ch)
            elif ch == '(':
                depth += 1
                buf.append(ch)
            elif ch == ')':
                depth -= 1
                buf.append(ch)
            elif ch == sep and depth == 0:
                items.append(''.join(buf))
                buf = []
            else:
                buf.append(ch)
        i += 1
    items.append(''.join(buf))
    return items


def _find_matching_paren(text: str, open_idx: int) -> int:
    depth, quote, i = 0, None, open_idx
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == '\\' and quote in ('"', "'") and i + 1 < len(text):
                i += 2
                continue
            if ch == quote:
                quote = None
        else:
            if ch in ('`', '"', "'"):
                quote = ch
            elif ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    return -1


def _find_keyword_outside_quotes(text: str, keyword: str):
    '''返回 text 中不在引号内、按单词边界匹配的第一个 keyword 位置，找不到返回 -1。'''
    lower = text.lower()
    kw = keyword.lower()
    i, quote = 0, None
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == '\\' and quote in ('"', "'") and i + 1 < len(text):
                i += 2
                continue
            if ch == quote:
                quote = None
            i += 1
            continue
        if ch in ('`', '"', "'"):
            quote = ch
            i += 1
            continue
        if lower.startswith(kw, i):
            before = lower[i - 1] if i > 0 else ' '
            after = lower[i + len(kw)] if i + len(kw) < len(text) else ' '
            if not (before.isalnum() or before in '_$') and not (after.isalnum() or after in '_$'):
                return i
            i += len(kw)
            continue
        i += 1
    return -1


def _read_quoted_after(text: str, pos: int, quote_chars=('`', '"', "'")):
    i = pos
    while i < len(text) and text[i].isspace():
        i += 1
    if i >= len(text) or text[i] not in quote_chars:
        return None, pos
    quote = text[i]
    end = text.find(quote, i + 1)
    if end < 0:
        return None, pos
    return text[i + 1:end], end + 1


def _extract_ddl_parts(sql: str):
    '''返回 (processed, table_raw, body, tail)。找不到 CREATE TABLE 时抛 DoggenError。'''
    if not sql or not sql.strip():
        raise DoggenError('invalid', '表结构信息为空，请输入 DDL / SQL / JSON')
    if len(sql) > MAX_SQL_CHARS:
        raise DoggenError('invalid', f'输入内容过长（上限 {MAX_SQL_CHARS} 字符）')
    processed = _preprocess_sql(sql)
    match = re.search(r'(?i)\bcreate\s+(?:temporary\s+)?table\s+(?:if\s+not\s+exists\s+)?', processed)
    if not match:
        raise DoggenError('invalid', '表结构不正确：未找到 CREATE TABLE 语句')
    open_idx = processed.find('(', match.end())
    if open_idx < 0:
        raise DoggenError('invalid', '表结构不正确：CREATE TABLE 缺少字段括号')
    table_raw = processed[match.end():open_idx].strip()
    if not table_raw:
        raise DoggenError('invalid', '表结构不正确：缺少表名')
    close_idx = _find_matching_paren(processed, open_idx)
    if close_idx < 0:
        raise DoggenError('invalid', '表结构不正确：字段括号未闭合')
    body = processed[open_idx + 1:close_idx]
    tail = processed[close_idx + 1:]
    return processed, table_raw, body, tail


def _is_constraint_segment(segment: str) -> bool:
    stripped = segment.strip()
    if not stripped:
        return True
    if stripped[0] in ('`', '"', "'"):
        return False
    first = re.match(r'[\w$]+', stripped.lower())
    if not first:
        return True
    return first.group(0) in {
        'primary', 'unique', 'key', 'index', 'fulltext', 'spatial', 'constraint',
        'foreign', 'check', 'using', 'partition',
    }


def _parse_column_segment(segment: str):
    '''解析单列定义，返回 (columnName, rest) 或 None（约束/空行）。'''
    stripped = segment.strip()
    if not stripped or _is_constraint_segment(stripped):
        return None
    if stripped[0] in ('`', '"', "'"):
        quote = stripped[0]
        end = stripped.find(quote, 1)
        if end < 0:
            return None
        column_name = stripped[1:end]
        rest = stripped[end + 1:].strip()
    else:
        match = re.match(r'([^\s(]+)(.*)', stripped, re.S)
        if not match:
            return None
        column_name = match.group(1).strip().strip('`"\'')
        rest = match.group(2).strip()
    column_name = column_name.strip()
    if not column_name:
        return None
    return column_name, rest


def _column_comment(rest: str, column_name: str, table_comments: dict) -> str:
    key = column_name.lower()
    if key in table_comments:
        return table_comments[key]
    pos = _find_keyword_outside_quotes(rest, 'comment')
    if pos >= 0:
        value, _ = _read_quoted_after(rest, pos + len('comment'))
        if value is not None:
            return value.strip()
    dash = _find_comment_dash(rest)
    if dash >= 0:
        return rest[dash + 2:].strip()
    return column_name


def _find_comment_dash(text: str) -> int:
    quote, i = None, 0
    while i < len(text) - 1:
        ch = text[i]
        if quote:
            if ch == quote:
                quote = None
        elif ch in ('`', '"', "'"):
            quote = ch
        elif ch == '-' and text[i + 1] == '-':
            return i
        i += 1
    return -1


def _oracle_comments(processed: str):
    column_comments = {}
    table_comment = None
    for match in re.finditer(r'(?is)\bcomment\s+on\s+column\s+([`"\'\w.$]+)\s+is\s+`([^`]*)`', processed):
        col = _clean_identifier(match.group(1))
        column_comments[col.lower()] = match.group(2).strip()
    table_match = re.search(r'(?is)\bcomment\s+on\s+table\s+([`"\'\w.$]+)\s+is\s+`([^`]*)`', processed)
    if table_match:
        table_comment = table_match.group(2).strip()
    return column_comments, table_comment


def _ddl_fields(processed: str, body: str, table_comments: dict, options: dict, force_string: bool = False,
                keep_definition: bool = False):
    fields = []
    for segment in _split_top_level(body):
        parsed = _parse_column_segment(segment)
        if not parsed:
            continue
        column_name, rest = parsed
        field_name = convert_name(column_name, options['nameCaseType'])
        type_word = ''
        if rest:
            type_match = re.match(r'([^\s(]+)(?:\([^)]*\))?', rest)
            if type_match:
                type_word = type_match.group(1).strip().lower()
        if force_string:
            field_class = 'String'
            swagger_class = 'string'
        else:
            field_class = JAVA_TYPE_MAP.get(type_word, 'String')
            swagger_class = SWAGGER_TYPE_MAP.get(type_word, 'string')
        if keep_definition:
            field_comment = re.sub(r'\s+', ' ', segment.strip()).strip()
        else:
            field_comment = _column_comment(rest, column_name, table_comments)
        fields.append({
            'columnName': column_name,
            'fieldName': field_name,
            'fieldClass': field_class,
            'swaggerClass': swagger_class,
            'fieldComment': field_comment,
        })
    return fields


def parse_ddl(sql: str, options: dict) -> dict:
    processed, table_raw, body, tail = _extract_ddl_parts(sql)
    table_name, origin_table_name, class_name = normalize_table_name(table_raw, options)
    if not table_name:
        raise DoggenError('invalid', '表名为空：请检查 CREATE TABLE 语句与忽略前缀设置')
    table_comments, oracle_table_comment = _oracle_comments(processed)
    class_comment = None
    tail_match = re.search(r'(?is)\bcomment\s*(?:=|\s)\s*`([^`]*)`', tail)
    if tail_match:
        class_comment = tail_match.group(1).strip()
    elif oracle_table_comment:
        class_comment = oracle_table_comment
    elif re.search(r'(?i)\bcomment\s+on\s+table\b', processed):
        class_comment = table_name
    elif re.search(r'(?i)\bcomment\s*=', processed):
        class_comment = class_name
    else:
        class_comment = table_name
    class_comment = str(class_comment or '').replace(';', '')
    fields = _ddl_fields(processed, body, table_comments, options)
    if not fields:
        raise DoggenError('invalid', '表结构解析失败：未解析到字段，请检查 DDL 语句')
    return {
        'tableName': table_name,
        'originTableName': origin_table_name,
        'className': class_name,
        'classComment': class_comment,
        'fieldList': fields,
    }


def parse_create_sql(sql: str, options: dict) -> dict:
    if not sql or not re.match(r'(?is)^\s*create\s+(?:temporary\s+)?table\b', sql.strip()):
        raise DoggenError('invalid', '检测到 SQL 语句不是 DDL CREATE TABLE 语句')
    processed, table_raw, body, _ = _extract_ddl_parts(sql)
    table_name = _clean_identifier(table_raw)
    class_name = upper_case_first(underline_to_camel_case(table_name)).replace('_', '')
    fields = _ddl_fields(processed, body, {}, options, force_string=True, keep_definition=True)
    if not fields:
        raise DoggenError('invalid', 'CREATE SQL 解析失败：未解析到字段')
    return {
        'tableName': table_name,
        'originTableName': table_name,
        'className': class_name,
        'classComment': sql.strip(),
        'fieldList': fields,
    }


def _find_top_level_keyword(text: str, keyword: str, start: int = 0) -> int:
    lower = text.lower()
    kw = keyword.lower()
    depth, quote, i = 0, None, start
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == '\\' and quote in ('"', "'") and i + 1 < len(text):
                i += 2
                continue
            if ch == quote:
                quote = None
        else:
            if ch in ('`', '"', "'"):
                quote = ch
            elif ch == '(':
                depth += 1
            elif ch == ')':
                depth -= 1
            elif depth == 0 and lower.startswith(kw, i):
                before = lower[i - 1] if i > 0 else ' '
                after = lower[i + len(kw)] if i + len(kw) < len(text) else ' '
                if not (before.isalnum() or before in '_$') and not (after.isalnum() or after in '_$'):
                    return i
                i += len(kw)
                continue
        i += 1
    return -1


def _parse_select_item(item: str):
    raw = item.strip()
    if not raw:
        return None
    if raw == '*' or re.match(r'^(?:`?[\w$]+`?\s*\.\s*)?\*$', raw):
        raise DoggenError('invalid', 'SELECT * 无法推断字段，请显式列出字段，或改用 DDL SQL 解析')
    alias = None
    expr = raw
    as_match = re.match(r'(?is)^(.*?)\s+as\s+(`?[\w$]+`?)\s*$', raw)
    if as_match:
        expr = as_match.group(1).strip()
        alias = as_match.group(2).strip().strip('`"\'')
    else:
        simple_col = re.match(r'^(?:`?[\w$]+`?\s*\.\s*)?`?([\w$]+)`?$', raw)
        if simple_col:
            expr = raw
            alias = simple_col.group(1)
        else:
            # 支持 t.col alias / count(*) cnt 这类省略 AS 的写法
            implicit = re.match(r'(?is)^(.*?)\s+(`?[\w$]+`?)\s*$', raw)
            if implicit and not re.search(r'[+\-*/%=<>|&^]\s*$', implicit.group(1).strip()):
                expr = implicit.group(1).strip()
                alias = implicit.group(2).strip().strip('`"\'')
            else:
                raise DoggenError('invalid', f'SELECT 字段表达式无法识别，请使用 AS 指定别名：{raw}')
    col_match = re.match(r'^(?:`?[\w$]+`?\s*\.\s*)?`?([\w$]+)`?$', expr)
    if not alias:
        if col_match:
            alias = col_match.group(1)
        else:
            raise DoggenError('invalid', f'SELECT 字段表达式缺少别名：{raw}')
    return expr, alias


def parse_select_sql(sql: str, options: dict) -> dict:
    if not sql or not sql.strip():
        raise DoggenError('invalid', '表结构信息为空，请输入 SELECT SQL')
    if len(sql) > MAX_SQL_CHARS:
        raise DoggenError('invalid', f'输入内容过长（上限 {MAX_SQL_CHARS} 字符）')
    raw = sql.strip()
    select_match = re.match(r'(?is)^select\s+(?:distinct\s+|all\s+)?', raw)
    if not select_match:
        raise DoggenError('invalid', 'SELECT SQL 解析失败：语句需以 SELECT 开头')
    items_start = select_match.end()
    from_idx = _find_top_level_keyword(raw, 'from', items_start)
    if from_idx < 0:
        raise DoggenError('invalid', 'SELECT 语句缺少 FROM 子句')
    items_part = raw[items_start:from_idx]
    from_part = raw[from_idx + 4:].strip()
    table_match = re.match(r'(?is)^([`"\'\w$.]+)', from_part)
    if not table_match:
        raise DoggenError('invalid', 'SELECT 语句未找到 FROM 表名')
    table_raw = table_match.group(1).strip()
    if not table_raw or table_raw.startswith('('):
        raise DoggenError('invalid', 'SELECT 语句未找到 FROM 表名')
    table_name = _clean_identifier(table_raw)
    if not table_name:
        raise DoggenError('invalid', 'SELECT 语句未找到 FROM 表名')
    class_name = upper_case_first(underline_to_camel_case(table_name)).replace('_', '')
    fields = []
    for item in _split_top_level(items_part):
        parsed = _parse_select_item(item)
        if not parsed:
            continue
        _, alias = parsed
        field_name = convert_name(alias, options['nameCaseType'])
        fields.append({
            'columnName': alias,
            'fieldName': field_name,
            'fieldClass': 'String',
            'swaggerClass': 'string',
            'fieldComment': alias,
        })
    if not fields:
        raise DoggenError('invalid', 'SELECT 语句未解析到字段')
    return {
        'tableName': table_name,
        'originTableName': table_name,
        'className': class_name,
        'classComment': raw,
        'fieldList': fields,
    }


def parse_insert_sql(sql: str, options: dict) -> dict:
    if not sql or not sql.strip():
        raise DoggenError('invalid', '表结构信息为空，请输入 INSERT SQL')
    if len(sql) > MAX_SQL_CHARS:
        raise DoggenError('invalid', f'输入内容过长（上限 {MAX_SQL_CHARS} 字符）')
    raw = sql.strip()
    match = re.match(r'(?is)^insert\s+(?:ignore\s+)?into\s+(.+?)\s*\(', raw)
    if not match:
        raise DoggenError('invalid', 'INSERT SQL 解析失败：需为 INSERT INTO 表 (列...) VALUES (...) 形式')
    table_raw = match.group(1).strip()
    open_idx = match.end() - 1
    close_idx = _find_matching_paren(raw, open_idx)
    if close_idx < 0:
        raise DoggenError('invalid', 'INSERT SQL 解析失败：列清单括号未闭合')
    columns_part = raw[open_idx + 1:close_idx]
    rest = raw[close_idx + 1:].strip()
    values_match = re.match(r'(?is)^values\b', rest)
    if not values_match:
        raise DoggenError('invalid', 'INSERT SQL 解析失败：缺少 VALUES 子句')
    after_values = rest[values_match.end():].strip()
    if not after_values.startswith('('):
        raise DoggenError('invalid', 'INSERT SQL 解析失败：VALUES 后缺少括号')
    values_close = _find_matching_paren(after_values, 0)
    if values_close < 0:
        raise DoggenError('invalid', 'INSERT SQL 解析失败：VALUES 括号未闭合')
    values_part = after_values[1:values_close]
    columns = [c.strip().strip('`"\' ') for c in _split_top_level(columns_part) if c.strip()]
    values = [v.strip() for v in _split_top_level(values_part)]
    if not columns:
        raise DoggenError('invalid', 'INSERT SQL 解析失败：未解析到列名')
    table_name, origin_table_name, class_name = normalize_table_name(table_raw, options)
    if not table_name:
        raise DoggenError('invalid', 'INSERT SQL 表名为空')
    fields = []
    for idx, column in enumerate(columns):
        field_name = convert_name(column, options['nameCaseType'])
        if idx < len(values) and values[idx] != '':
            comment = f'{column} , eg.{values[idx]}'
        else:
            comment = column
        fields.append({
            'columnName': column,
            'fieldName': field_name,
            'fieldClass': 'String',
            'swaggerClass': 'string',
            'fieldComment': comment,
        })
    return {
        'tableName': table_name,
        'originTableName': origin_table_name,
        'className': class_name,
        'classComment': table_name,
        'fieldList': fields,
    }


def parse_sql_regex(sql: str, options: dict) -> dict:
    '''上游隐藏的 sql-regex 模式：用正则解析简单 DDL；这里复用 DDL 解析器，失败时给出正则提示。'''
    try:
        return parse_ddl(sql, options)
    except DoggenError:
        raise DoggenError('invalid', 'SQL 正则解析失败：请检查 CREATE TABLE 语句是否完整')


def _json_child_fields(value, out):
    if isinstance(value, dict):
        for child_key in value.keys():
            text = str(child_key)
            out.append({
                'columnName': text, 'fieldName': text, 'fieldClass': 'String',
                'swaggerClass': 'string', 'fieldComment': f'children:{text}',
            })
    elif isinstance(value, list):
        if not value:
            return
        first = value[0]
        if isinstance(first, dict):
            for child_key in first.keys():
                text = str(child_key)
                out.append({
                    'columnName': text, 'fieldName': text, 'fieldClass': 'String',
                    'swaggerClass': 'string', 'fieldComment': f'children:{text}',
                })
        else:
            for item in value:
                text = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
                out.append({
                    'columnName': text, 'fieldName': text, 'fieldClass': 'String',
                    'swaggerClass': 'string', 'fieldComment': f'children:{text}',
                })


def parse_json(sql: str, options: dict) -> dict:
    if not sql or not sql.strip():
        raise DoggenError('invalid', '表结构信息为空，请输入 JSON')
    if len(sql) > MAX_SQL_CHARS:
        raise DoggenError('invalid', f'输入内容过长（上限 {MAX_SQL_CHARS} 字符）')
    text = sql.strip()
    if text.startswith('"'):
        text = '{' + text
    try:
        if text.startswith('{'):
            data = json.loads(text)
            if not isinstance(data, dict):
                raise ValueError('顶层不是对象')
            fields = []
            for key, value in data.items():
                fields.append({
                    'columnName': key, 'fieldName': key, 'fieldClass': 'String',
                    'swaggerClass': 'string', 'fieldComment': f'father:{key}',
                })
                if isinstance(value, (dict, list)):
                    _json_child_fields(value, fields)
        elif text.startswith('['):
            data = json.loads(text)
            if not isinstance(data, list) or not data:
                raise ValueError('数组为空')
            if not isinstance(data[0], dict):
                raise ValueError('数组首项不是对象')
            fields = []
            for key, value in data[0].items():
                fields.append({
                    'columnName': key, 'fieldName': key, 'fieldClass': 'String',
                    'swaggerClass': 'string', 'fieldComment': f'father:{key}',
                })
                if isinstance(value, (dict, list)):
                    _json_child_fields(value, fields)
        else:
            raise ValueError('JSON 应以 { 或 [ 开头')
    except DoggenError:
        raise
    except Exception as ex:
        msg = str(ex) if str(ex) else ex.__class__.__name__
        raise DoggenError('invalid', f'JSON格式不正确: {msg}')
    if not fields:
        raise DoggenError('invalid', 'JSON解析失败：未解析到字段')
    return {
        'tableName': 'JsonDto',
        'originTableName': 'JsonDto',
        'className': 'JsonDto',
        'classComment': 'JsonDto',
        'fieldList': fields,
    }


def parse_input(table_sql: str, options: dict) -> dict:
    data_type = options.get('dataType') or 'sql'
    if data_type == 'sql':
        return parse_ddl(table_sql, options)
    if data_type == 'create-sql':
        return parse_create_sql(table_sql, options)
    if data_type == 'select-sql':
        return parse_select_sql(table_sql, options)
    if data_type == 'insert-sql':
        return parse_insert_sql(table_sql, options)
    if data_type == 'json':
        return parse_json(table_sql, options)
    if data_type == 'sql-regex':
        return parse_sql_regex(table_sql, options)
    raise DoggenError('invalid', f'不支持的解析引擎：{data_type}')


# ================================================================ FreeMarker 子集渲染器


_UNDEFINED = object()


def _find_tag_end(src: str, start: int) -> int:
    '''从 <# 内容开始（start 指向 # 之后），返回闭合 > 的位置，忽略引号内 >。'''
    i = start
    quote = None
    while i < len(src):
        ch = src[i]
        if quote:
            if ch == '\\' and quote in ('"', "'") and i + 1 < len(src):
                i += 2
                continue
            if ch == quote:
                quote = None
        else:
            if ch in ('"', "'"):
                quote = ch
            elif ch == '>':
                return i
        i += 1
    return -1


def _strip_standalone_tag_lines(src: str) -> str:
    '''复刻 FreeMarker 默认空白剥离：只含 FTL 标签 / 注释与空白的整行（含换行）删掉。'''
    tag_spans = []
    marked = bytearray(len(src))
    i = 0
    while i < len(src):
        if src.startswith('<#--', i):
            end = src.find('-->', i + 4)
            if end < 0:
                raise DoggenError('template', 'FreeMarker 注释未闭合：<#-- 缺少 -->')
            for k in range(i, end + 3):
                marked[k] = 1
            tag_spans.append((i, end + 3))
            i = end + 3
        elif src.startswith('</#', i):
            end = src.find('>', i + 3)
            if end < 0:
                raise DoggenError('template', 'FreeMarker 结束标签未闭合：</# 缺少 >')
            for k in range(i, end + 1):
                marked[k] = 1
            tag_spans.append((i, end + 1))
            i = end + 1
        elif src.startswith('<#', i):
            end = _find_tag_end(src, i + 2)
            if end < 0:
                raise DoggenError('template', 'FreeMarker 指令未闭合：<# 缺少 >')
            for k in range(i, end + 1):
                marked[k] = 1
            tag_spans.append((i, end + 1))
            i = end + 1
        else:
            i += 1
    # 逐行判断：该行有标签字符，且所有非空白字符都在标签内 → 整行删除
    out = []
    pos = 0
    for line in src.splitlines(keepends=True):
        start, end = pos, pos + len(line)
        pos = end
        has_tag = any(marked[start:end])
        if not has_tag:
            out.append(line)
            continue
        only_tag = True
        for k in range(start, end):
            if marked[k]:
                continue
            if src[k] not in ' \t\r\n':
                only_tag = False
                break
        if only_tag:
            # 只去掉该行首尾空白与换行，FTL 标签本身必须保留
            out.append(line.strip(' \t\r\n'))
        else:
            out.append(line)
    return ''.join(out)


def _find_interp_end(src: str, start: int) -> int:
    '''start 指向 ${ 之后的第一个字符；返回匹配的 } 位置。'''
    depth, quote, i = 1, None, start
    while i < len(src):
        ch = src[i]
        if quote:
            if ch == '\\' and quote in ('"', "'") and i + 1 < len(src):
                i += 2
                continue
            if ch == quote:
                quote = None
        else:
            if ch in ('"', "'"):
                quote = ch
            elif ch == '{':
                depth += 1
            elif ch == '}':
                depth -= 1
                if depth == 0:
                    return i
        i += 1
    return -1


def _tokenize_ftl(src: str):
    tokens = []
    i, n = 0, len(src)
    while i < n:
        next_interp = src.find('${', i)
        next_tag = src.find('<#', i)
        next_close = src.find('</#', i)
        candidates = [p for p in (next_interp, next_tag, next_close) if p >= 0]
        if not candidates:
            tokens.append(('text', src[i:]))
            break
        pos = min(candidates)
        if pos > i:
            tokens.append(('text', src[i:pos]))
        if pos == next_interp:
            end = _find_interp_end(src, pos + 2)
            if end < 0:
                raise DoggenError('template', 'FreeMarker 插值未闭合：${ 缺少 }')
            tokens.append(('interp', src[pos + 2:end].strip()))
            i = end + 1
            continue
        if pos == next_close:
            end = src.find('>', pos + 3)
            if end < 0:
                raise DoggenError('template', 'FreeMarker 结束标签未闭合：</# 缺少 >')
            inner = src[pos + 3:end].strip()
            i = end + 1
            tokens.append(('tag', 'end' + inner.lower(), None))
            continue
        # <# 标签或注释
        if src.startswith('<#--', pos):
            end = src.find('-->', pos + 4)
            if end < 0:
                raise DoggenError('template', 'FreeMarker 注释未闭合：<#-- 缺少 -->')
            i = end + 3
            continue
        end = _find_tag_end(src, pos + 2)
        if end < 0:
            raise DoggenError('template', 'FreeMarker 指令未闭合：<# 缺少 >')
        inner = src[pos + 2:end].strip()
        i = end + 1
        if inner.startswith('if') and (len(inner) == 2 or inner[2].isspace()):
            tokens.append(('tag', 'if', inner[2:].strip()))
        elif inner == 'else':
            tokens.append(('tag', 'else', None))
        elif inner.startswith('list') and (len(inner) == 4 or inner[4].isspace()):
            arg = inner[4:].strip()
            match = re.match(r'(?s)^(.*?)\s+as\s+([A-Za-z_$][\w$]*)\s*$', arg)
            if not match:
                raise DoggenError('template', f'无法解析 <#list> 指令：{inner}')
            tokens.append(('tag', 'list', (match.group(1).strip(), match.group(2))))
        elif inner.startswith('break') and (len(inner) == 5 or inner[5] in ' \t/'.replace(' ', '')):
            tokens.append(('tag', 'break', None))
        elif inner.startswith('assign') and (len(inner) == 6 or inner[6].isspace()):
            arg = inner[6:].strip().rstrip('/').strip()
            match = re.match(r'(?s)^([A-Za-z_$][\w$]*)\s*=\s*(.+)$', arg)
            if not match:
                raise DoggenError('template', f'无法解析 <#assign> 指令：{inner}')
            tokens.append(('tag', 'assign', (match.group(1), match.group(2).strip())))
        else:
            raise DoggenError('template', f'不支持的 FreeMarker 指令：<#{inner[:60]}>')
    return tokens


class _BreakSignal(Exception):
    pass


def _tag_kind(tok):
    return tok[1] if isinstance(tok, tuple) and len(tok) >= 2 and tok[0] == 'tag' else None


def _parse_ftl_nodes(tokens, index=0, stop=()):
    nodes = []
    i = index
    while i < len(tokens):
        tok = tokens[i]
        kind = tok[0]
        if kind == 'text':
            nodes.append(('text', tok[1]))
            i += 1
        elif kind == 'interp':
            nodes.append(('interp', tok[1]))
            i += 1
        elif kind == 'tag':
            name = tok[1]
            if name in stop:
                return nodes, i, name
            if name == 'if':
                then_nodes, i, stop_name = _parse_ftl_nodes(tokens, i + 1, ('else', 'endif'))
                if stop_name == 'else':
                    else_nodes, i, stop_name = _parse_ftl_nodes(tokens, i + 1, ('endif',))
                else:
                    else_nodes = []
                if stop_name != 'endif':
                    raise DoggenError('template', '<#if> 缺少 </#if>')
                nodes.append(('if', tok[2], then_nodes, else_nodes))
                i += 1
            elif name == 'list':
                body, i, stop_name = _parse_ftl_nodes(tokens, i + 1, ('endlist',))
                if stop_name != 'endlist':
                    raise DoggenError('template', '<#list> 缺少 </#list>')
                nodes.append(('list', tok[2][0], tok[2][1], body))
                i += 1
            elif name == 'break':
                nodes.append(('break',))
                i += 1
            elif name == 'assign':
                nodes.append(('assign', tok[2][0], tok[2][1]))
                i += 1
            elif name in ('endif', 'endlist', 'else'):
                raise DoggenError('template', f'多余的 FreeMarker 结束标签：{name}')
            else:
                raise DoggenError('template', f'未知 FreeMarker 指令：{name}')
        else:
            i += 1
    if stop:
        return nodes, i, None
    return nodes, i, None


class _Env:
    def __init__(self, globals_map):
        self.globals = dict(globals_map)
        self.locals = []

    def lookup(self, name):
        for scope in reversed(self.locals):
            if name in scope:
                return scope[name]
        if name in self.globals:
            return self.globals[name]
        return _UNDEFINED

    def assign(self, name, value):
        self.globals[name] = value

    def push(self, scope):
        self.locals.append(scope)

    def pop(self):
        self.locals.pop()


def _to_bool(value):
    if value is _UNDEFINED or value is None:
        return False
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, str):
        return value != ''
    if isinstance(value, (list, dict)):
        return len(value) > 0
    return True


def _java_text(value):
    if value is _UNDEFINED or value is None:
        return ''
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, datetime.datetime):
        return value.strftime('%Y-%m-%d %H:%M:%S')
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def _format_datetime(value, pattern):
    if not pattern:
        return _java_text(value)
    if isinstance(value, str):
        return value
    if not isinstance(value, datetime.datetime):
        return _java_text(value)
    fmt = pattern
    replacements = [
        ('yyyy', '%Y'), ('yy', '%y'), ('MM', '%m'), ('dd', '%d'),
        ('HH', '%H'), ('mm', '%M'), ('ss', '%S'),
    ]
    for src, dst in replacements:
        fmt = fmt.replace(src, dst)
    try:
        return value.strftime(fmt)
    except Exception:
        return value.strftime('%Y-%m-%d')


def _stringify_key(key):
    return _java_text(key)


def _lookup_property(value, key):
    if value is _UNDEFINED or value is None:
        return _UNDEFINED
    if isinstance(value, dict):
        if key in value:
            return value[key]
        return _UNDEFINED
    if isinstance(value, list):
        try:
            return value[int(key)]
        except Exception:
            return _UNDEFINED
    if hasattr(value, key):
        return getattr(value, key)
    return _UNDEFINED


def _apply_builtin(name, value, args):
    if name in ('exists', 'is_defined'):
        return value is not _UNDEFINED and value is not None
    if name == 'has_content':
        if value is _UNDEFINED or value is None:
            return False
        try:
            return len(value) > 0
        except TypeError:
            return bool(value)
    if name in ('size', 'length'):
        if value is _UNDEFINED or value is None:
            return 0
        try:
            return len(value)
        except TypeError:
            return 0
    if name == 'contains':
        if value is _UNDEFINED or value is None or not args:
            return False
        return _java_text(args[0]) in _java_text(value)
    if name == 'string':
        if args:
            return _format_datetime(value, _java_text(args[0]))
        return _java_text(value)
    if name == 'cap_first':
        text = _java_text(value)
        return text[:1].upper() + text[1:]
    if name == 'uncap_first':
        text = _java_text(value)
        return text[:1].lower() + text[1:]
    if name == 'lower_case':
        return _java_text(value).lower()
    if name == 'upper_case':
        return _java_text(value).upper()
    if name == 'trim':
        return _java_text(value).strip()
    if name == 'default':
        if value is _UNDEFINED or value is None:
            return args[0] if args else ''
        return value
    if name == 'replace':
        if len(args) >= 2:
            return _java_text(value).replace(_java_text(args[0]), _java_text(args[1]))
        return value
    if name == 'join':
        sep = _java_text(args[0]) if args else ''
        if isinstance(value, list):
            return sep.join(_java_text(v) for v in value)
        return _java_text(value)
    if name in ('is_string',):
        return isinstance(value, str)
    if name in ('is_number',):
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if name in ('is_boolean',):
        return isinstance(value, bool)
    if name in ('is_sequence',):
        return isinstance(value, list)
    if name in ('is_hash',):
        return isinstance(value, dict)
    if name in ('is_date', 'is_datetime', 'is_time'):
        return isinstance(value, datetime.datetime)
    if name == 'number':
        try:
            return int(value)
        except Exception:
            return value
    if name == 'boolean':
        return _to_bool(value)
    raise DoggenError('template', f'不支持的 FreeMarker 内建函数：?{name}')


class _ExprParser:
    def __init__(self, text, env):
        self.s = text or ''
        self.i = 0
        self.n = len(self.s)
        self.env = env

    def skip_ws(self):
        while self.i < self.n and self.s[self.i].isspace():
            self.i += 1

    def parse(self):
        value = self.parse_or()
        self.skip_ws()
        if self.i < self.n:
            raise DoggenError('template', f'无法解析 FreeMarker 表达式：{self.s}')
        return value

    def parse_or(self):
        left = self.parse_and()
        while True:
            self.skip_ws()
            if self._consume_word('or') or self._consume_str('||'):
                right = self.parse_and()
                left = _to_bool(left) or _to_bool(right)
            else:
                break
        return left

    def parse_and(self):
        left = self.parse_not()
        while True:
            self.skip_ws()
            if self._consume_word('and') or self._consume_str('&&'):
                right = self.parse_not()
                left = _to_bool(left) and _to_bool(right)
            else:
                break
        return left

    def parse_not(self):
        self.skip_ws()
        if self._peek() == '!' and not self.s.startswith('!=', self.i):
            self.i += 1
            return not _to_bool(self.parse_not())
        if self._word_ahead('not'):
            self._consume_word('not')
            return not _to_bool(self.parse_not())
        return self.parse_comparison()

    def parse_comparison(self):
        left = self.parse_primary()
        self.skip_ws()
        op = None
        for cand in ('==', '!=', '>=', '<=', '=', '>', '<'):
            if self.s.startswith(cand, self.i):
                op = cand
                self.i += len(cand)
                break
        if not op:
            for word in ('gte', 'gt', 'lte', 'lt'):
                if self._word_ahead(word):
                    self._consume_word(word)
                    op = word
                    break
        if not op:
            return left
        right = self.parse_primary()
        return self._compare(left, op, right)

    @staticmethod
    def _compare(left, op, right):
        if left is _UNDEFINED or right is _UNDEFINED:
            return op == '!='
        if op in ('==', '='):
            return left == right
        if op == '!=':
            return left != right
        try:
            if op in ('>', 'gt'):
                return left > right
            if op in ('>=', 'gte'):
                return left >= right
            if op in ('<', 'lt'):
                return left < right
            if op in ('<=', 'lte'):
                return left <= right
        except TypeError:
            return False
        return False

    def parse_primary(self):
        self.skip_ws()
        if self.i >= self.n:
            raise DoggenError('template', f'FreeMarker 表达式不完整：{self.s}')
        ch = self.s[self.i]
        if ch == '(':
            self.i += 1
            value = self.parse_or()
            self.skip_ws()
            if self._peek() == ')':
                self.i += 1
            return self._postfix_builtins(value)
        if ch in ('"', "'"):
            return self._postfix_builtins(self._read_string())
        if ch in ('r', 'R') and self.i + 1 < self.n and self.s[self.i + 1] in ('"', "'"):
            self.i += 1
            return self._postfix_builtins(self._read_string(raw=True))
        if ch.isdigit():
            start = self.i
            while self.i < self.n and (self.s[self.i].isdigit() or self.s[self.i] == '.'):
                self.i += 1
            text = self.s[start:self.i]
            value = float(text) if '.' in text else int(text)
            return self._postfix_builtins(value)
        if ch == '.':
            # .now
            self.i += 1
            name = self._read_identifier()
            if name == 'now':
                return self._postfix_builtins(datetime.datetime.now())
            return _UNDEFINED
        if ch.isalpha() or ch in '_$':
            name = self._read_identifier()
            if name == 'true':
                value = True
            elif name == 'false':
                value = False
            elif name in ('null', 'none'):
                value = None
            else:
                value = self.env.lookup(name)
            while True:
                self.skip_ws()
                if self._peek() == '.':
                    self.i += 1
                    key = self._read_identifier()
                    value = _lookup_property(value, key)
                elif self._peek() == '[':
                    self.i += 1
                    key = self.parse_or()
                    self.skip_ws()
                    if self._peek() == ']':
                        self.i += 1
                    value = _lookup_property(value, _stringify_key(key))
                else:
                    break
            return self._postfix_builtins(value)
        raise DoggenError('template', f'无法解析 FreeMarker 表达式：{self.s}')

    def _postfix_builtins(self, value):
        while True:
            save = self.i
            self.skip_ws()
            if self._peek() != '?':
                self.i = save
                return value
            self.i += 1
            name = self._read_identifier()
            if not name:
                raise DoggenError('template', f'FreeMarker 内建函数缺少名称：{self.s}')
            args = []
            if self._peek() == '(':
                self.i += 1
                self.skip_ws()
                if self._peek() != ')':
                    while True:
                        args.append(self.parse_or())
                        self.skip_ws()
                        if self._peek() == ',':
                            self.i += 1
                            continue
                        break
                self.skip_ws()
                if self._peek() != ')':
                    raise DoggenError('template', f'FreeMarker 内建函数参数未闭合：{self.s}')
                self.i += 1
            value = _apply_builtin(name, value, args)

    def _read_string(self, raw=False):
        quote = self.s[self.i]
        self.i += 1
        out = []
        while self.i < self.n:
            ch = self.s[self.i]
            if raw:
                if ch == quote:
                    self.i += 1
                    return ''.join(out)
                out.append(ch)
                self.i += 1
                continue
            if ch == '\\' and self.i + 1 < self.n:
                nxt = self.s[self.i + 1]
                mapping = {'n': '\n', 't': '\t', 'r': '\r', '\\': '\\', '"': '"', "'": "'"}
                out.append(mapping.get(nxt, nxt))
                self.i += 2
                continue
            if ch == quote:
                self.i += 1
                return ''.join(out)
            out.append(ch)
            self.i += 1
        raise DoggenError('template', f'FreeMarker 字符串未闭合：{self.s}')

    def _read_identifier(self):
        start = self.i
        if self.i < self.n and (self.s[self.i].isalpha() or self.s[self.i] in '_$'):
            self.i += 1
            while self.i < self.n and (self.s[self.i].isalnum() or self.s[self.i] in '_$'):
                self.i += 1
        return self.s[start:self.i]

    def _peek(self):
        return self.s[self.i] if self.i < self.n else ''

    def _consume_str(self, text):
        self.skip_ws()
        if self.s.startswith(text, self.i):
            self.i += len(text)
            return True
        return False

    def _word_ahead(self, word):
        self.skip_ws()
        if not self.s.startswith(word, self.i):
            return False
        end = self.i + len(word)
        if end < self.n and (self.s[end].isalnum() or self.s[end] in '_$'):
            return False
        return True

    def _consume_word(self, word):
        if self._word_ahead(word):
            self.i += len(word)
            return True
        return False


def _eval_expr(expr: str, env: _Env):
    if expr is None:
        return _UNDEFINED
    return _ExprParser(expr.strip(), env).parse()


def _render_nodes(nodes, env: _Env, out):
    for node in nodes:
        tag = node[0]
        if tag == 'text':
            out.append(node[1])
        elif tag == 'interp':
            out.append(_java_text(_eval_expr(node[1], env)))
        elif tag == 'if':
            condition = _to_bool(_eval_expr(node[1], env))
            branch = node[2] if condition else node[3]
            _render_nodes(branch, env, out)
        elif tag == 'list':
            expr, var_name, body = node[1], node[2], node[3]
            seq = _eval_expr(expr, env)
            if seq is _UNDEFINED or seq is None:
                seq = []
            elif isinstance(seq, dict):
                seq = list(seq.values())
            elif not isinstance(seq, (list, tuple)):
                seq = [seq]
            total = len(seq)
            try:
                for idx, item in enumerate(seq):
                    env.push({
                        var_name: item,
                        f'{var_name}_index': idx,
                        f'{var_name}_has_next': idx < total - 1,
                    })
                    try:
                        _render_nodes(body, env, out)
                    except _BreakSignal:
                        break
                    finally:
                        env.pop()
            except _BreakSignal:
                pass
        elif tag == 'break':
            raise _BreakSignal()
        elif tag == 'assign':
            env.assign(node[1], _eval_expr(node[2], env))
        else:
            raise DoggenError('template', f'未知渲染节点：{tag}')


def render_ftl(template_text: str, model: dict) -> str:
    stripped = _strip_standalone_tag_lines(template_text)
    tokens = _tokenize_ftl(stripped)
    nodes, _, _ = _parse_ftl_nodes(tokens)
    env = _Env(model)
    out = []
    _render_nodes(nodes, env, out)
    text = ''.join(out)
    # 上游 FreemarkerUtil.escapeString：输出后把占位符还原
    return text.replace('井', '#').replace('￥', '$')


# ================================================================ 模板配置 / 印章 / ZIP 路径


_AST_CACHE = {}
_CONFIG_CACHE = {}


def _templates_root():
    base = getattr(sys, '_MEIPASS', '')
    candidates = []
    if base:
        candidates.append(os.path.join(base, *DEFAULT_TEMPLATE_DIR))
    candidates.append(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), *DEFAULT_TEMPLATE_DIR))
    for candidate in candidates:
        if os.path.isdir(candidate):
            return candidate
    raise DoggenError('template', '缺少代码生成模板目录 templates/doggen')


def _load_config():
    root = _templates_root()
    path = os.path.join(root, 'template.json')
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        raise DoggenError('template', '缺少模板配置 template.json')
    cached = _CONFIG_CACHE.get(path)
    if cached and cached[0] == mtime:
        return cached[1]
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            data = json.load(handle)
    except Exception as ex:
        raise DoggenError('template', f'模板配置 template.json 读取失败：{ex}')
    if not isinstance(data, list):
        raise DoggenError('template', '模板配置 template.json 格式不正确')
    _CONFIG_CACHE[path] = (mtime, data)
    return data


def _load_template_source(group: str, name: str) -> str:
    root = _templates_root()
    base = os.path.join(root, 'templates', 'code-generator')
    path = os.path.join(base, group, f'{name}.ftl')
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        raise DoggenError('template', f'缺少模板文件：{group}/{name}.ftl')
    cached = _AST_CACHE.get(path)
    if cached and cached[0] == mtime:
        return cached[1]
    try:
        with open(path, 'r', encoding='utf-8') as handle:
            source = handle.read()
    except Exception as ex:
        raise DoggenError('template', f'模板文件读取失败：{group}/{name}.ftl：{ex}')
    _AST_CACHE[path] = (mtime, source)
    return source


def _template_groups():
    data = _load_config()
    groups = []
    for parent in data:
        group = parent.get('group')
        tier = parent.get('tier', 'main')
        templates = []
        for child in parent.get('templates') or []:
            templates.append({
                'id': str(child.get('id', '')),
                'name': child.get('name'),
                'description': child.get('description') or child.get('name'),
                'fileName': child.get('fileName') or '',
            })
        groups.append({'group': group, 'tier': tier, 'templates': templates})
    return groups


def _resolve_file_name(file_template: str, template_name: str, group: str, context: dict) -> str:
    raw = (file_template or '').strip()
    if not raw:
        class_name = context.get('className') or context.get('tableName') or 'Generated'
        raw = f'{class_name}-{template_name}'
    def replace_placeholder(match):
        key = match.group(1)
        if key in context and context[key] is not None:
            return str(context[key])
        return ''
    resolved = re.sub(r'\$\{([^}]+)\}', replace_placeholder, raw)
    cleaned = re.sub(r'[\\/:*?"<>|\r\n\t]', '_', resolved).strip()
    if not cleaned or cleaned in ('.', '..'):
        class_name = context.get('className') or context.get('tableName') or 'Generated'
        cleaned = f'{class_name}-{template_name}'
    return cleaned


def _unique_path(group: str, file_name: str, used: set) -> str:
    safe_group = re.sub(r'[\\/:*?"<>|\r\n\t]', '_', (group or 'generated').strip()) or 'generated'
    base = f'{safe_group}/{file_name}'
    if base not in used:
        used.add(base)
        return base
    dot = file_name.rfind('.')
    prefix = file_name if dot < 0 else file_name[:dot]
    suffix = '' if dot < 0 else file_name[dot:]
    for idx in range(1, 1000):
        candidate = f'{safe_group}/{prefix}_{idx}{suffix}'
        if candidate not in used:
            used.add(candidate)
            return candidate
    raise DoggenError('template', f'同名输出过多：{group}/{file_name}')


def _language_of(file_name: str) -> str:
    ext = file_name.rsplit('.', 1)[-1].lower() if '.' in file_name else ''
    return LANGUAGE_BY_EXT.get(ext, 'plaintext')


def _stamp_xml(content: str) -> str:
    if content.startswith('<?xml'):
        end = content.find('?>')
        if end > 0:
            prolog = content[:end + 2] + '\n'
            return prolog + f'<!--\n  {HERITAGE_LINE_1}\n  {HERITAGE_LINE_2}\n-->\n' + content[end + 2:]
    return f'<!--\n  {HERITAGE_LINE_1}\n  {HERITAGE_LINE_2}\n-->\n' + content


def stamp_heritage(file_name: str, content: str) -> str:
    if not content:
        return content
    trimmed = content.lstrip()
    if trimmed.startswith('<'):
        return _stamp_xml(content)
    if trimmed.startswith('{') or trimmed.startswith('['):
        return content
    ext = file_name.rsplit('.', 1)[-1].lower() if '.' in file_name else ''
    if ext in ('java', 'jjs', 'js', 'qvs'):
        return f'// {HERITAGE_LINE_1}\n// {HERITAGE_LINE_2}\n' + content
    if ext == 'sql':
        return f'-- {HERITAGE_LINE_1}\n-- {HERITAGE_LINE_2}\n' + content
    if ext in ('yml', 'yaml', 'properties', 'txt'):
        return f'# {HERITAGE_LINE_1}\n# {HERITAGE_LINE_2}\n' + content
    if ext in ('xml', 'html', 'vue', 'md'):
        return _stamp_xml(content)
    return content


def build_certificate(class_name: str, table_name: str, author: str, template_names) -> str:
    names = list(template_names or [])
    lines = [
        '🏺 手工代码认证书',
        'CERTIFICATE OF HANDCRAFTED CODE',
        '================================================================',
        '',
        '兹证明',
        '',
        f'    {class_name or ""}（表 {table_name or ""}）的 {len(names)} 份代码',
        '    均由「古法编程·非遗传承」工艺生成。',
        '',
        '模板清单：',
    ]
    lines.extend(f'    · {name}' for name in names)
    lines.extend([
        '',
        f'工匠：{(author or "").strip() or "Anonymous"}',
        f'时间：{datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")}',
        '工艺：Freemarker 手作模板 + 自研/JSqlParser 双解析引擎',
        '',
        '在 AI vibe coding 的时代，',
        '每一行模板都坚持手搓。',
        '—— 致敬所有古法编程非遗传承者 🙏',
        '',
        'Powered by SpringBootCodeGenerator (2018 - 至今)',
        'https://github.com/moshowgame/SpringBootCodeGenerator/',
    ])
    return '\n'.join(lines) + '\n'


# ================================================================ 生成 / 导出


def _generate(table_sql, raw_options):
    options = _merge_options(raw_options)
    if not isinstance(table_sql, str) or not table_sql.strip():
        raise DoggenError('invalid', '表结构信息为空，请输入 DDL / SQL / JSON')
    class_info = parse_input(table_sql, options)
    model = dict(options)
    model['classInfo'] = class_info
    model['tableName'] = class_info['tableName']
    groups = _template_groups()
    context = {
        'className': class_info['className'],
        'tableName': class_info['tableName'],
        'originTableName': class_info.get('originTableName', ''),
    }
    heritage = options.get('isHeritage', True)
    used_paths = set()
    files = []
    for parent in groups:
        group = parent['group']
        for tpl in parent['templates']:
            template_name = tpl['name']
            try:
                source = _load_template_source(group, template_name)
                content = render_ftl(source, model)
            except DoggenError as ex:
                if '模板文件' in ex.message:
                    raise
                raise DoggenError('template', f'渲染模板 {group}/{template_name}.ftl 失败：{ex.message}')
            except Exception as ex:
                raise DoggenError('template', f'渲染模板 {group}/{template_name}.ftl 失败：{ex}')
            if heritage:
                content = stamp_heritage(tpl.get('fileName') or '', content)
            file_name = _resolve_file_name(tpl.get('fileName') or '', template_name, group, {**context, 'group': group, 'name': template_name})
            path = _unique_path(group, file_name, used_paths)
            files.append({
                'id': tpl.get('id', ''),
                'template': template_name,
                'name': template_name,
                'group': group,
                'tier': parent['tier'],
                'fileName': file_name,
                'path': path,
                'language': _language_of(file_name),
                'content': content,
            })
    return options, class_info, files


def _action_defaults(_payload):
    return {
        'ok': True,
        'options': dict(DEFAULT_OPTIONS),
        'optionLists': {
            'dataTypes': DATA_TYPES,
            'nameCaseTypes': NAME_CASE_TYPES,
            'tinyintTransTypes': TINYINT_TYPES,
            'timeTransTypes': TIME_TYPES,
        },
        'samples': {
            'sql': SAMPLE_DDL,
            'create-sql': SAMPLE_DDL,
            'select-sql': SAMPLE_SELECT,
            'insert-sql': SAMPLE_INSERT,
            'json': SAMPLE_JSON,
            'sql-regex': SAMPLE_DDL,
        },
        'source': {
            'name': 'SpringBootCodeGenerator 大狼狗代码生成器',
            'author': 'moshowgame（Moshow/郑锴/大狼狗）',
            'license': 'MIT',
            'url': 'https://github.com/moshowgame/SpringBootCodeGenerator',
        },
    }


def _action_templates(_payload):
    groups = _template_groups()
    total = sum(len(g['templates']) for g in groups)
    main_count = sum(len(g['templates']) for g in groups if g['tier'] == 'main')
    legacy_count = total - main_count
    return {
        'ok': True,
        'groups': groups,
        'total': total,
        'mainCount': main_count,
        'legacyCount': legacy_count,
    }


def _action_generate(payload):
    options, class_info, files = _generate(payload.get('tableSql'), payload.get('options'))
    return {
        'ok': True,
        'tableName': class_info['tableName'],
        'className': class_info['className'],
        'dataType': options.get('dataType'),
        'classInfo': class_info,
        'files': files,
        'fileCount': len(files),
    }


def _atomic_write(path: str, data: bytes):
    directory = os.path.dirname(path) or '.'
    os.makedirs(directory, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(prefix='.doggen-', suffix='.tmp', dir=directory)
    try:
        with os.fdopen(fd, 'wb') as handle:
            handle.write(data)
        os.replace(temp_path, path)
    except Exception:
        try:
            os.unlink(temp_path)
        except OSError:
            pass
        raise


def _action_export(payload):
    raw_path = payload.get('path')
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise DoggenError('invalid', '请选择 ZIP 保存路径')
    target = os.path.abspath(os.path.expanduser(raw_path.strip()))
    if len(target) > MAX_PATH_CHARS:
        raise DoggenError('invalid', '保存路径过长')
    if os.path.isdir(target):
        raise DoggenError('invalid', '保存路径是目录，请指定 .zip 文件')
    options, class_info, files = _generate(payload.get('tableSql'), payload.get('options'))
    heritage = options.get('isHeritage', True)
    buffer = io.BytesIO()
    entries = []
    with zipfile.ZipFile(buffer, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        if heritage:
            cert_name = '手工代码认证书.txt'
            cert = build_certificate(
                class_info['className'], class_info['tableName'], options.get('authorName'),
                [item['template'] for item in files],
            )
            archive.writestr(cert_name, cert.encode('utf-8'))
            entries.append(cert_name)
        for item in files:
            archive.writestr(item['path'], item['content'].encode('utf-8'))
            entries.append(item['path'])
    data = buffer.getvalue()
    try:
        _atomic_write(target, data)
    except OSError as ex:
        raise DoggenError('write', f'写入 zip 失败：{ex.strerror or ex}')
    return {
        'ok': True,
        'path': target,
        'fileCount': len(files),
        'entryCount': len(entries),
        'certificate': bool(heritage),
        'size': len(data),
        'entries': entries,
    }


def _action_write_dir(payload):
    raw_path = payload.get('path')
    if not isinstance(raw_path, str) or not raw_path.strip():
        raise DoggenError('invalid', '请选择目标文件夹')
    target = os.path.abspath(os.path.expanduser(raw_path.strip()))
    if len(target) > MAX_PATH_CHARS:
        raise DoggenError('invalid', '保存路径过长')
    if os.path.exists(target) and not os.path.isdir(target):
        raise DoggenError('invalid', '保存路径不是文件夹，请重新选择')
    options, class_info, files = _generate(payload.get('tableSql'), payload.get('options'))
    heritage = options.get('isHeritage', True)
    entries = []
    if heritage:
        cert_name = '手工代码认证书.txt'
        cert = build_certificate(
            class_info['className'], class_info['tableName'], options.get('authorName'),
            [item['template'] for item in files],
        )
        entries.append((cert_name, cert.encode('utf-8')))
    for item in files:
        rel = str(item['path']).replace('\\', '/')
        parts = [part for part in rel.split('/') if part]
        if not parts or rel.startswith('/') or any(part in ('.', '..') for part in parts):
            raise DoggenError('template', f'生成文件路径不合法：{item["path"]}')
        entries.append(('/'.join(parts), item['content'].encode('utf-8')))
    try:
        os.makedirs(target, exist_ok=True)
    except OSError as ex:
        raise DoggenError('write', f'创建目标文件夹失败：{ex.strerror or ex}')
    created = 0
    overwritten = 0
    written_paths = []
    for rel, data in entries:
        out_path = os.path.abspath(os.path.join(target, *rel.split('/')))
        if not out_path.startswith(target + os.sep):
            raise DoggenError('invalid', f'生成路径越界：{rel}')
        existed = os.path.exists(out_path)
        try:
            _atomic_write(out_path, data)
        except OSError as ex:
            raise DoggenError('write', f'写入失败：{out_path}（{ex.strerror or ex}）')
        if existed:
            overwritten += 1
        else:
            created += 1
        written_paths.append(out_path)
    return {
        'ok': True,
        'path': target,
        'fileCount': len(files),
        'written': len(entries),
        'entryCount': len(entries),
        'certificate': bool(heritage),
        'created': created,
        'overwritten': overwritten,
        'entries': [rel for rel, _ in entries],
        'files': written_paths,
    }


_ACTIONS = {
    'defaults': _action_defaults,
    'templates': _action_templates,
    'generate': _action_generate,
    'export': _action_export,
    'writeDir': _action_write_dir,
}


def dispatch(action, payload=None):
    handler = _ACTIONS.get(str(action or ''))
    if not handler:
        return {'ok': False, 'kind': 'invalid', 'message': f'未知操作：{action}'}
    try:
        return handler(payload if isinstance(payload, dict) else {})
    except DoggenError as ex:
        return {'ok': False, 'kind': ex.kind, 'message': ex.message}
    except Exception as ex:
        return {'ok': False, 'kind': 'internal', 'message': f'操作失败：{ex}'}


if __name__ == '__main__':
    action_name = sys.argv[1] if len(sys.argv) > 1 else 'defaults'
    print(json.dumps(dispatch(action_name, {} if len(sys.argv) < 3 else json.loads(sys.argv[2])), ensure_ascii=False, indent=2))