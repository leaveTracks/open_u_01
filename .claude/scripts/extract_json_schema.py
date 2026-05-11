#!/usr/bin/env python3
"""提取组件 JSON/YAML 配置的接口和配置项骨架。

用法: python extract_json_schema.py <component_dir>

输入: 组件根目录，自动找 mds/model.json, config.json, schema.yaml
输出: JSON 骨架到 stdout
"""

import sys
import json
from pathlib import Path


def extract_model_json(filepath: str) -> dict:
    """提取 mds/model.json 的资源定义"""
    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)

    resources = {}
    for res_name, res_def in data.items():
        if not isinstance(res_def, dict):
            continue

        info = {
            'path': res_def.get('path', ''),
            'privilege': res_def.get('privilege', []),
            'interfaces': {},
            'own_properties': []
        }

        interfaces = res_def.get('interfaces', {})
        for intf_name, intf_def in interfaces.items():
            info['interfaces'][intf_name] = {
                'properties': list(intf_def.get('properties', {}).keys()),
                'methods': list(intf_def.get('methods', {}).keys())
            }

        own_props = res_def.get('properties', {})
        for prop_name, prop_def in own_props.items():
            info['own_properties'].append({
                'name': prop_name,
                'baseType': prop_def.get('baseType', ''),
                'default': prop_def.get('default'),
                'readOnly': prop_def.get('readOnly', False),
                'description': prop_def.get('description', '')
            })

        resources[res_name] = info

    return {
        'file': filepath.replace('\\', '/'),
        'resource_count': len(resources),
        'resources': resources
    }


def extract_config_json(filepath: str) -> dict:
    """提取 config.json 的配置项"""
    with open(filepath, 'r', encoding='utf-8') as f:
        data = json.load(f)

    config_keys = []
    if isinstance(data, dict):
        for k, v in data.items():
            if isinstance(v, (str, int, float, bool)):
                config_keys.append({
                    'key': k,
                    'default': v,
                    'type': type(v).__name__
                })
            elif isinstance(v, list) and len(v) > 0 and not isinstance(v[0], dict):
                config_keys.append({
                    'key': k,
                    'default': f'[{type(v[0]).__name__}] (len={len(v)})',
                    'type': 'list'
                })
            elif isinstance(v, dict):
                for sub_k, sub_v in v.items():
                    if isinstance(sub_v, (str, int, float, bool)):
                        config_keys.append({
                            'key': f'{k}.{sub_k}',
                            'default': sub_v,
                            'type': type(sub_v).__name__
                        })

    return {
        'file': filepath.replace('\\', '/'),
        'config_keys': config_keys[:100]
    }


def extract_component(component_dir: str) -> dict:
    """提取整个组件的配置骨架"""
    comp_path = Path(component_dir).resolve()
    comp_name = comp_path.name

    result = {
        'component': comp_name,
        'models': {},
        'configs': {}
    }

    # 查找 mds/model.json
    model_path = comp_path / 'mds' / 'model.json'
    if model_path.exists():
        result['models'] = extract_model_json(str(model_path))

    # 查找 config.json
    config_path = comp_path / 'config.json'
    if not config_path.exists():
        config_path = comp_path / 'src' / 'config.json'
    if not config_path.exists():
        for cf in comp_path.glob('**/config.json'):
            config_path = cf
            break
    if config_path.exists():
        result['configs'] = extract_config_json(str(config_path))

    return result


if __name__ == '__main__':
    if len(sys.argv) < 2:
        print(json.dumps({'error': 'Usage: extract_json_schema.py <component_dir>'}, indent=2))
        sys.exit(1)

    comp_dir = sys.argv[1]
    result = extract_component(comp_dir)
    result['component_dir'] = str(Path(comp_dir).resolve())
    print(json.dumps(result, indent=2, ensure_ascii=False))
