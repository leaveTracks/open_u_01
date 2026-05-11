---
component: software-center-config
layer: configuration
category: 发布配置
deps: []
consumed_by: [bingo, bmc_studio, conan 客户端, openUBMC 社区用户]
primary_lang: [YAML]
---

# software-center-config -- openUBMC 软件中心发布配置仓库

## 1. 职责概述

本仓库是 openUBMC 社区的统一软件发布配置中心。以 YAML 文件形式为每个组件在每
个季度发布版本中定义元信息（名称、维护者、描述、license、下载方式、使用说明等）。
下游工具（BMC Studio、bingo CLI）和开发者通过读取这些配置文件获取组件的下载路径、
版本号和 Conan 包引用，实现标准化的组件发现与分发。

核心目标：**一处配置，全局生效** -- 各组件的版本、下载方式和中英文使用文档在
此集中维护，避免分散在各组件仓中导致不一致。

## 2. 目录结构

```
configs/
├── application/                  # 34 个应用组件
│   ├── <component>/
│   │   ├── 25.03/software.yml    # 季度发布版本配置
│   │   ├── 25.06/software.yml
│   │   ├── 25.09/software.yml
│   │   ├── 25.12/software.yml
│   │   └── 26.03/software.yml
│   └── ...
└── tooling/                      # 3 个工具组件
    ├── bingo/
    ├── bmc_studio/
    └── qemu/
```

### 版本命名规则

版本号格式为 `YY.0M`，代表年度季度发布（如 25.03 表示 2025 年第 1 季度）。
目前覆盖版本：`25.03` / `25.06` / `25.09` / `25.12` / `26.03`。

## 3. software.yml 字段规范

每个 `software.yml` 包含以下字段：

| 字段 | 必须 | 类型 | 说明 |
|------|------|------|------|
| `name` | 是 | string | 组件的显示名称 |
| `maintainer` | 是 | object | 维护者信息：`sig`（所属 SIG）、`email`、`gitcode`（仓库 URL） |
| `description` | 是 | string | 中文功能描述 |
| `description_en` | 否 | string | 英文功能描述（25.09 起新增） |
| `usage` | 是 | string[] | 中文使用步骤（配置 Conan 源、下载、构建等） |
| `usage_en` | 否 | string[] | 英文使用步骤（25.09 起新增） |
| `license` | 是 | string | 许可证名称，应用组件多为 "Mulan PSL v2" |
| `download` | 是 | object | 下载方式：Conan 组件用 `cmd`，工具类用 `url` |
| `type` | 是 | enum | 组件类型：`application` 或 `tooling` |
| `version` | 是 | string | 所属发布版本号，与父目录一致 |
| `app_version` | 是 | string | 组件自身版本号（如 `1.110.65`） |

## 4. 外部接口

本仓库本身为纯数据，无运行时接口。消费方通过以下方式读取配置：

| 消费方 | 读取方式 | 用途 |
|--------|----------|------|
| BMC Studio | 直接读取仓库中的 YAML 文件 | 可视化界面展示可安装组件列表与文档 |
| bingo CLI | 通过 Conan 远程仓库或 YAML 配置 | 构建时解析依赖、下载指定版本组件 |
| openUBMC Conan 仓 | `software.yml` 中 `download.cmd` 指向的 Conan 引用 | 统一分发组件制品 |
| 社区用户 | 浏览 GitCode 仓库或文档中心 | 查阅各组件各版本的使用说明 |

## 5. 应用组件清单（34 个）

**长期维护组件（25.03-26.03, 22 个）：**
account(security), bios(hardware), bmcsdk, chassis, fructrl, frudata, general_hardware,
hica, lsw, manufacture, mdb_interface, network_adapter, pcie_device, power_mgmt,
profile_schema, rackmount, rootfs_user, sensor, storage, thermal_mgmt, vpd, rack_mgmt(至25.12)

**中期新增组件（25.09 起, 8 个）：**
ansible_plugin, cmdlets_plugin, component_drivers, devmon, libmcpp, nagios_plugin,
observability, zabbix_plugin

**26.03 新增组件（4 个）：**
dcmid, spdm(security), vnc_proxy, webui

## 6. 工具组件清单（3 个）

| 组件 | SIG | 覆盖版本 | 下载方式 | 说明 |
|------|-----|----------|----------|------|
| bingo | CICD | 25.03-25.12 | `pip3 install openubmc-bingo` | CLI 构建命令行工具 |
| bmc_studio | CICD | 25.03-26.03 | deb 包 URL 下载 | 可视化 BMC 开发 IDE |
| qemu | CICD | 25.03-25.12 | zip + cpio URL 下载 | openUBMC 仿真调试环境 |

## 7. 版本间变更要点

- **25.03 / 25.06**: 使用 Conan 1.x（`conan==1.60.1`），引用格式为 `component/ver@openUBMC.release/stable`
- **25.09+**: 升级到 Conan 2.x（`conan==2.13.0`），引用格式改为 `component/ver@openubmc/stable#latest`，新增 `description_en` 和 `usage_en` 国际化字段
- **26.03**: 新增 `dcmid`、`spdm`、`vnc_proxy`、`webui` 四个组件；首次支持完整的中英文双语描述

## 8. 依赖关系

```
   BMC Studio / bingo CLI / 社区用户
          │
          ▼
   software-center-config（纯配置数据，无构建依赖）
          │
   ┌──────┼──────────┐
   ▼      ▼          ▼
Conan 仓  GitCode 仓  文档中心
```

本仓库本身无构建依赖，仅作为配置数据的权威来源被下游消费。

## 9. 设计局限与改进方向

1. **YAML 冗余度高**: `usage` 和 `download.cmd` 内容在各版本间大量重复，仅版本号不同。
   可引入模板变量（如 `{{app_version}}`）减少维护负担。
2. **国际化不完整**: 仅 25.09 及以后版本包含 `_en` 字段，早期版本缺失英文描述。
   建议补齐或通过构建脚本自动翻译合并。
3. **无 schema 校验**: 缺乏 JSON Schema 或 YAML Schema 定义，字段拼写错误只能在消费时暴露。
   建议增加 `schema.json` 并集成到 CI 校验环节。
4. **版本目录模式固定**: 每个组件需要为每个版本创建独立文件，新增版本时批量创建
   成本高。可考虑以组件为主文件的扁平结构 + 版本差值叠加。
