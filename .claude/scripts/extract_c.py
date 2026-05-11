#!/usr/bin/env python3
"""提取 C/C++ 组件源码的骨架信息：include 依赖、公开函数声明。

用法: python extract_c.py <component_dir>

输入: 组件根目录（如 bcal/），脚本自动找 include/ 和 src/ 下的 .h/.hpp/.c/.cpp 文件
输出: JSON 骨架到 stdout
"""

import sys
import re
import json
from pathlib import Path

# 匹配 #include "xxx.h"（双引号，项目内）
INCLUDE_QUOTE_RE = re.compile(r'#include\s+"([^"]+)"')
# 匹配 #include <xxx.h>（尖括号，系统/框架）
INCLUDE_ANGLE_RE = re.compile(r'#include\s+<([^>]+)>')
# 匹配函数声明：返回类型 + 函数名 + (参数) + ; 跳过 static/typedef/struct/class/}
CFUNC_RE = re.compile(
    r'^\s*(?!static\b|typedef\b|#define\b|//|/\*|\*|struct\b|class\b|enum\b|\})'
    r'([\w:<>,\s*&]+?)\s+'
    r'(\w+)\s*'
    r'\(([^)]*)\)\s*'
    r'(?:const\s*)?'
    r'(?:override\s*)?'
    r';',
    re.MULTILINE
)


def extract_header(filepath: str) -> dict:
    """提取单个头文件的公开声明"""
    with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
        content = f.read()

    local_includes = INCLUDE_QUOTE_RE.findall(content)
    system_includes = INCLUDE_ANGLE_RE.findall(content)

    public_functions = []
    for line_num, line in enumerate(content.split('\n'), 1):
        m = CFUNC_RE.match(line)
        if m:
            ret_type = m.group(1).strip()
            func_name = m.group(2)
            params = m.group(3).strip()
            if func_name.startswith('~'):
                continue
            public_functions.append({
                'name': func_name,
                'ret': ret_type,
                'params': params,
                'line': line_num
            })

    return {
        'file': filepath.replace('\\', '/'),
        'local_includes': local_includes,
        'system_includes': system_includes,
        'public_functions': public_functions[:100]
    }


def extract_source(filepath: str) -> dict:
    """提取 .c/.cpp 文件的 include"""
    with open(filepath, 'r', encoding='utf-8', errors='replace') as f:
        content = f.read()

    local_includes = INCLUDE_QUOTE_RE.findall(content)
    system_includes = INCLUDE_ANGLE_RE.findall(content)

    return {
        'file': filepath.replace('\\', '/'),
        'local_includes': local_includes,
        'system_includes': system_includes
    }


def extract_component(component_dir: str) -> dict:
    """提取整个组件的 C/C++ 骨架"""
    comp_path = Path(component_dir).resolve()
    comp_name = comp_path.name

    headers = []
    sources = []

    inc_dir = comp_path / 'include'
    if inc_dir.exists():
        for h in inc_dir.glob('**/*.h'):
            headers.append(extract_header(str(h)))
        for h in inc_dir.glob('**/*.hpp'):
            headers.append(extract_header(str(h)))

    src_dir = comp_path / 'src'
    if src_dir.exists():
        for h in src_dir.glob('**/*.h'):
            headers.append(extract_header(str(h)))
        for h in src_dir.glob('**/*.hpp'):
            headers.append(extract_header(str(h)))
        for c in src_dir.glob('**/*.c'):
            sources.append(extract_source(str(c)))
        for cpp in src_dir.glob('**/*.cpp'):
            sources.append(extract_source(str(cpp)))

    # 汇总依赖
    all_local = set()
    all_system = set()
    for h in headers:
        all_local.update(h['local_includes'])
        all_system.update(h['system_includes'])
    for s in sources:
        all_local.update(s['local_includes'])
        all_system.update(s['system_includes'])

    external_deps = set()
    for inc in all_system:
        external_deps.add(inc)
    for inc in all_local:
        if '/' in inc:
            external_deps.add(inc.split('/')[0])
        else:
            external_deps.add(inc)

    internal_modules = set()
    for h in headers:
        name = Path(h['file']).stem
        internal_modules.add(name)

    return {
        'component': comp_name,
        'public_headers': [h for h in headers if h['public_functions']],
        'sources': sources,
        'internal_modules': sorted(internal_modules),
        'deps': {
            'external': sorted(external_deps)
        },
        'file_count': {
            'headers': len(headers),
            'sources': len(sources)
        }
    }


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(json.dumps({'error': 'Usage: extract_c.py <component_dir>'}, indent=2))
        sys.exit(1)

    comp_dir = sys.argv[1]
    result = extract_component(comp_dir)
    result['component_dir'] = str(Path(comp_dir).resolve())
    print(json.dumps(result, indent=2, ensure_ascii=False))
