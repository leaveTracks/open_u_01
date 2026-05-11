#!/usr/bin/env python3
"""聚合 Lua/C/JSON 三个骨架 JSON，按 _template.md 生成组件 Markdown 骨架。

用法: python merge_skeleton.py --lua lua.json --c c.json --cfg cfg.json [--output out.md]

输入: 三个 extract 脚本的 JSON 输出文件路径
输出: 组件骨架 Markdown，[TODO] 标记的小节留待 AI 补充
"""

import sys
import json
import argparse
from pathlib import Path


def load_json(src: str) -> dict:
    """从文件路径或 JSON 字符串加载"""
    if src == '-':
        return json.loads(sys.stdin.read())
    path = Path(src)
    if path.exists():
        for enc in ['utf-8', 'utf-8-sig', 'gbk', 'latin-1']:
            try:
                with open(path, 'r', encoding=enc) as f:
                    return json.load(f)
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
        # 最后尝试二进制读取
        with open(path, 'rb') as f:
            return json.load(f)
    try:
        return json.loads(src)
    except json.JSONDecodeError:
        return {}


def build_interfaces_table(cfg_data: dict, lua_data: dict) -> str:
    """从 model.json 和 Lua 导出构建接口表格"""
    lines = ['| 接口名 | 方向 | 协议 | 说明 |',
             '|--------|------|------|------|']

    models = cfg_data.get('models', {})
    resources = models.get('resources', {})
    for res_name, res_info in resources.items():
        for intf_name in res_info.get('interfaces', {}).keys():
            short_name = intf_name.split('.')[-1]
            lines.append(f'| {short_name} | 提供 | MDB/D-Bus | {res_name} 资源接口 |')

    for fdata in lua_data.get('files', []):
        for exp in fdata.get('exports', []):
            if exp not in ('', 'nil'):
                lines.append(f'| {exp} | 导出 | Lua Module | 见 {fdata["file"]} |')

    if len(lines) == 2:
        lines.append('| [TODO] | - | - | 待从源码补充 |')

    return '\n'.join(lines)


def build_module_tree(lua_data: dict, c_data: dict) -> str:
    """构建文件树"""
    lines = []
    all_files = []

    for f in lua_data.get('files', []):
        all_files.append((f['file'], 'lua'))
    for h in c_data.get('public_headers', []):
        all_files.append((h['file'], 'h'))
    for s in c_data.get('sources', []):
        all_files.append((s['file'], 'c/cpp'))

    by_dir = {}
    for fpath, ftype in all_files:
        d = str(Path(fpath).parent)
        if d not in by_dir:
            by_dir[d] = []
        by_dir[d].append((Path(fpath).name, ftype))

    for d, files in sorted(by_dir.items()):
        lines.append(f'{d}/')
        for i, (name, ftype) in enumerate(files):
            prefix = '└── ' if i == len(files) - 1 else '├── '
            lines.append(f'    {prefix}{name}  # [{ftype}]')
        lines.append('')

    if not lines:
        lines.append('[TODO: 文件树]')

    return '\n'.join(lines)


def build_module_details(lua_data: dict, c_data: dict) -> str:
    """构建模块详情（函数签名 + 占位设计意图）"""
    lines = []

    for f in lua_data.get('files', []):
        fname = Path(f['file']).name
        if f.get('functions'):
            lines.append(f'### {fname}')
            for fn in f['functions'][:15]:
                lines.append(f'- `{fn["name"]}({fn["params"]})` :{fn["line"]}')
            lines.append(f'- *[TODO: 设计意图]*')
            lines.append('')

    for h in c_data.get('public_headers', []):
        hname = Path(h['file']).name
        if h.get('public_functions'):
            lines.append(f'### {hname}')
            for fn in h['public_functions'][:15]:
                lines.append(f'- `{fn["ret"]} {fn["name"]}({fn["params"]})` :{fn["line"]}')
            lines.append(f'- *[TODO: 设计意图]*')
            lines.append('')

    if not lines:
        lines.append('[TODO: 模块详情]')

    return '\n'.join(lines)


def build_dependency_map(lua_data: dict, c_data: dict) -> str:
    """构建依赖关系"""
    lines = []

    lua_deps = lua_data.get('deps', {})
    c_deps = c_data.get('deps', {})

    external = set(lua_deps.get('external', []))
    external.update(c_deps.get('external', []))

    lines.append('```')
    for dep in sorted(external)[:20]:
        lines.append(f'← {dep}')
    lines.append('```')
    lines.append('*[TODO: 下游消费者列表]*')

    return '\n'.join(lines)


def build_config_table(cfg_data: dict) -> str:
    """构建配置项表格"""
    lines = ['| 配置项 | 默认值 | 类型 | 说明 |',
             '|--------|--------|------|------|']

    configs = cfg_data.get('configs', {})
    for ck in configs.get('config_keys', [])[:30]:
        default = str(ck.get('default', '-'))[:60]
        lines.append(f'| {ck["key"]} | {default} | {ck["type"]} | [TODO] |')

    models = cfg_data.get('models', {})
    resources = models.get('resources', {})
    for res_name, res_info in resources.items():
        for prop in res_info.get('own_properties', [])[:10]:
            default = str(prop.get('default', '-'))[:60]
            lines.append(f'| {res_name}.{prop["name"]} | {default} | {prop["baseType"]} | {prop.get("description", "[TODO]")}')

    if len(lines) == 2:
        lines.append('| [TODO] | - | - | 待提取 |')

    return '\n'.join(lines)


def infer_metadata(lua_data: dict, c_data: dict, cfg_data: dict) -> dict:
    """推断组件元数据"""
    comp = lua_data.get('component') or c_data.get('component') or cfg_data.get('component') or 'unknown'
    langs = []
    if lua_data.get('files'):
        langs.append('lua')
    if c_data.get('public_headers') or c_data.get('internal_modules'):
        langs.append('c/cpp')

    layer = 'mds_framework'
    if comp in ('infrastructure', 'mdb_interface', 'libmcpp'):
        layer = 'mds_framework'
    elif comp in ('ipmi_mgmt', 'webui', 'vnc_proxy', 'irc_client'):
        layer = 'northbound'
    elif comp in ('bcal', 'component_drivers', 'general_hardware'):
        layer = 'device_interface'

    return {
        'component': comp,
        'layer': layer,
        'category': '[TODO]',
        'deps': sorted(set(lua_data.get('deps', {}).get('external', [])).union(
                       c_data.get('deps', {}).get('external', []))),
        'consumed_by': ['[TODO]'],
        'primary_lang': langs,
        'oneliner': '[TODO: 一句话职责]'
    }


DEFAULT_TEMPLATE = """---
component: {{COMPONENT}}
layer: {{LAYER}}
category: {{CATEGORY}}
deps: [{{DEPS}}]
consumed_by: [{{CONSUMED_BY}}]
primary_lang: [{{LANGS}}]
---

# {{COMPONENT}} — {{ONELINER}}

## 1. 职责概述

[TODO]

## 2. 对外接口

{{INTERFACES_TABLE}}

## 3. 内部模块

{{MODULE_TREE}}

{{MODULE_DETAILS}}

## 4. 数据流

[TODO]

## 5. 依赖关系

{{DEPENDENCY_MAP}}

## 6. 配置项

{{CONFIG_TABLE}}

## 7. 已实现创新点

[TODO]

## 8. 设计局限与改进方向

[TODO]
"""


def merge(lua_json: dict, c_json: dict, cfg_json: dict, template_path: str = None) -> str:
    """聚合生成骨架 Markdown"""
    meta = infer_metadata(lua_json, c_json, cfg_json)

    if template_path and Path(template_path).exists():
        with open(template_path, 'r', encoding='utf-8') as f:
            template = f.read()
    else:
        template = DEFAULT_TEMPLATE

    md = template
    md = md.replace('{{COMPONENT}}', meta['component'])
    md = md.replace('{{LAYER}}', meta['layer'])
    md = md.replace('{{CATEGORY}}', meta['category'])
    md = md.replace('{{DEPS}}', ', '.join(meta['deps'][:10]))
    md = md.replace('{{CONSUMED_BY}}', ', '.join(meta['consumed_by']))
    md = md.replace('{{LANGS}}', ', '.join(meta['primary_lang']))
    md = md.replace('{{ONELINER}}', meta['oneliner'])
    md = md.replace('{{INTERFACES_TABLE}}', build_interfaces_table(cfg_json, lua_json))
    md = md.replace('{{MODULE_TREE}}', build_module_tree(lua_json, c_json))
    md = md.replace('{{MODULE_DETAILS}}', build_module_details(lua_json, c_json))
    md = md.replace('{{DEPENDENCY_MAP}}', build_dependency_map(lua_json, c_json))
    md = md.replace('{{CONFIG_TABLE}}', build_config_table(cfg_json))

    return md


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='合并骨架 JSON 生成 Markdown')
    parser.add_argument('--lua', default='', help='Lua 骨架 JSON 文件')
    parser.add_argument('--c', default='', help='C/C++ 骨架 JSON 文件')
    parser.add_argument('--cfg', default='', help='配置骨架 JSON 文件')
    parser.add_argument('--template', help='_template.md 路径')
    parser.add_argument('--output', '-o', help='输出文件路径（默认 stdout）')

    args = parser.parse_args()

    lua_data = load_json(args.lua) if args.lua else {}
    c_data = load_json(args.c) if args.c else {}
    cfg_data = load_json(args.cfg) if args.cfg else {}

    md = merge(lua_data, c_data, cfg_data, args.template)

    if args.output:
        out_path = Path(args.output)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        with open(out_path, 'w', encoding='utf-8') as f:
            f.write(md)
        print(f'Written: {out_path}')
    else:
        print(md)
