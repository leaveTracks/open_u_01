#!/usr/bin/env python3
"""检测组件代码变更，对比新旧骨架，输出受影响小节的变更报告。

用法: python diff_update.py <component_dir> [--baseline <old_skel.json>]
"""

import sys
import json
import subprocess
import argparse
from pathlib import Path

SCRIPTS_DIR = Path(__file__).parent


def run_extract(script_name: str, component_dir: str) -> dict:
    """运行 extract 脚本并返回 JSON"""
    script_path = SCRIPTS_DIR / script_name
    if not script_path.exists():
        return {}
    result = subprocess.run(
        [sys.executable, str(script_path), component_dir],
        capture_output=True, text=True, timeout=60
    )
    if result.returncode == 0:
        try:
            return json.loads(result.stdout)
        except json.JSONDecodeError:
            return {'error': result.stdout[:500]}
    return {'error': result.stderr[:500]}


def diff_files(old_data: dict, new_data: dict, data_type: str) -> list:
    """对比文件列表变化"""
    changes = []

    old_files = {f['file']: f for f in old_data.get('files', [])}
    new_files = {f['file']: f for f in new_data.get('files', [])}

    added = set(new_files) - set(old_files)
    removed = set(old_files) - set(new_files)
    common = set(new_files) & set(old_files)

    for fpath in added:
        changes.append({'type': 'file_added', 'file': fpath, 'source': data_type})
    for fpath in removed:
        changes.append({'type': 'file_removed', 'file': fpath, 'source': data_type})
    for fpath in common:
        old_funcs = {fn['name'] for fn in old_files[fpath].get('functions', [])}
        new_funcs = {fn['name'] for fn in new_files[fpath].get('functions', [])}
        if old_funcs != new_funcs:
            added_f = new_funcs - old_funcs
            removed_f = old_funcs - new_funcs
            if added_f or removed_f:
                changes.append({
                    'type': 'functions_changed',
                    'file': fpath,
                    'added': list(added_f),
                    'removed': list(removed_f),
                    'source': data_type
                })

    return changes


def affected_sections(changes: list) -> list:
    """根据变更类型推断受影响的小节"""
    sections = set()
    for c in changes:
        ctype = c['type']
        if ctype in ('file_added', 'file_removed'):
            sections.update(['3', '5'])
        elif ctype == 'functions_changed':
            sections.update(['2', '3'])
        elif ctype == 'config_changed':
            sections.add('6')
    return sorted(sections)


SECTION_NAMES = {
    '1': '职责概述', '2': '对外接口', '3': '内部模块',
    '4': '数据流', '5': '依赖关系', '6': '配置项',
    '7': '已实现创新点', '8': '设计局限与改进方向'
}


def run(component_dir: str, baseline_path: str = None):
    """主流程"""
    comp_path = Path(component_dir).resolve()

    lua_new = run_extract('extract_lua.py', str(comp_path))
    c_new = run_extract('extract_c.py', str(comp_path))
    cfg_new = run_extract('extract_json_schema.py', str(comp_path))

    changes = []
    if baseline_path:
        with open(baseline_path, 'r', encoding='utf-8') as f:
            old_skel = json.load(f)
        changes.extend(diff_files(old_skel.get('lua', {}), lua_new, 'lua'))
        changes.extend(diff_files(old_skel.get('c', {}), c_new, 'c/cpp'))
        old_cfg = old_skel.get('cfg', {})
        if old_cfg.get('configs') != cfg_new.get('configs'):
            changes.append({'type': 'config_changed', 'source': 'json'})

    sections = affected_sections(changes)

    report = {
        'component': comp_path.name,
        'has_changes': len(changes) > 0,
        'changes': changes,
        'affected_sections': [{'id': s, 'name': SECTION_NAMES.get(s, s)} for s in sections],
    }

    print(json.dumps(report, indent=2, ensure_ascii=False))
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='检测组件代码变更')
    parser.add_argument('component_dir', help='组件目录')
    parser.add_argument('--baseline', help='旧骨架 JSON 路径')
    args = parser.parse_args()
    run(args.component_dir, args.baseline)
