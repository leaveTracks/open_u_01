#!/usr/bin/env python3
"""提取 Lua 组件源码的骨架信息：依赖、函数签名、导出表。

用法: python extract_lua.py <component_dir>

输入: 组件根目录（如 sensor_mgmt/），脚本自动找 src/ 下的 .lua 文件
输出: JSON 骨架到 stdout
"""

import sys
import re
import json
from pathlib import Path

# 匹配 require 'xxx'（单引号，openUBMC 标准写法）
REQUIRE_RE = re.compile(r"""require\s+'([^']+)'""")
# 匹配 function MOD:name(args) 或 function MOD.name(args)
FUNC_RE = re.compile(r'function\s+(\w+(?:[:.]\w+))\s*\(([^)]*)\)')
# 匹配 pcall(require, 'optional_mod')
PCALL_REQUIRE_RE = re.compile(r"""pcall\s*\(\s*require\s*,\s*'([^']+)'""")
# 匹配 return xxx
RETURN_RE = re.compile(r'return\s+(.+)$')


def extract_lua_file(filepath: str) -> dict:
    """提取单个 .lua 文件的骨架信息"""
    with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
        content = f.read()

    requires = REQUIRE_RE.findall(content)
    requires.extend(PCALL_REQUIRE_RE.findall(content))
    # 去重并保持顺序
    seen = set()
    unique_requires = []
    for r in requires:
        if r not in seen:
            seen.add(r)
            unique_requires.append(r)

    functions = []
    for line_num, line in enumerate(content.split('\n'), 1):
        m = FUNC_RE.search(line)
        if m:
            func_name = m.group(1)
            params = m.group(2)
            stripped = line.strip()
            if stripped.startswith('--'):
                continue
            functions.append({
                'name': func_name,
                'params': params.strip(),
                'line': line_num
            })

    returns = RETURN_RE.findall(content)
    exports = []
    if returns:
        last_return = returns[-1].strip()
        exports.append(last_return)

    rel_path = filepath.replace('\\', '/')

    return {
        'file': rel_path,
        'requires': unique_requires,
        'functions': functions[:50],
        'exports': exports
    }


def extract_component(component_dir: str) -> dict:
    """提取整个组件的 Lua 骨架"""
    comp_path = Path(component_dir).resolve()
    comp_name = comp_path.name

    src_dir = comp_path / 'src'
    if not src_dir.exists():
        lua_files = list(comp_path.glob('**/*.lua'))
    else:
        lua_files = list(src_dir.glob('**/*.lua'))

    if not lua_files:
        return {
            'component': comp_name,
            'files': [],
            'deps': {'internal': [], 'external': []},
            'error': 'No .lua files found'
        }

    files_data = []
    all_external = set()
    all_internal_modules = set()

    for lua_file in lua_files:
        data = extract_lua_file(str(lua_file))
        files_data.append(data)

        for req in data['requires']:
            if req.startswith('mc.') or req.startswith('skynet') or req.startswith('device.') or req.startswith('macros.'):
                all_external.add(req)
            else:
                all_external.add(req)

        mod_name = lua_file.stem
        all_internal_modules.add(mod_name)

    all_external = all_external - all_internal_modules

    return {
        'component': comp_name,
        'files': files_data,
        'deps': {
            'internal': sorted(all_internal_modules),
            'external': sorted(all_external)
        }
    }


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(json.dumps({'error': 'Usage: extract_lua.py <component_dir>'}, indent=2))
        sys.exit(1)

    comp_dir = sys.argv[1]
    result = extract_component(comp_dir)
    result['component_dir'] = str(Path(comp_dir).resolve())
    print(json.dumps(result, indent=2, ensure_ascii=False))
