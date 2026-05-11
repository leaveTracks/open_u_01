---
component: profile_schema
layer: mds_framework
category: 配置/数据模型
deps: [mc.logging, utils.core]
consumed_by: [oms, iam, bmc_network, bios, event_policy, frudata, thermal_mgmt, power_strategy, cooling, bmc_time, certificate, ddns, event, fault_diagnosis, firmware_mgmt, fructrl, general_hardware, host_agent, ipmi_core, key_mgmt, metric_analyzer, network_adapter, nsm, pcie_device, product_mgmt, redfish, remote_console, rmcpd, sensor, ssdp, storage, trust, ums, web_backend, account, bmc_upgrade, chassis, compute, lcn_mgmt, tpcm]
primary_lang: [json-schema]
---

# profile_schema -- 配置导入导出数据模型定义仓库

## 1. 职责概述

profile_schema 是 openUBMC 的**配置类组件**（version 1.90.5），承担两项核心职责：

1. **配置数据模型定义**：为每个业务组件（iam、bmc_network、bios 等 40 个）定义配置导入导出的 JSON Schema 文件，描述属性的类型、取值范围、约束规则。
2. **定制化数据承载**：通过 `CustomSettings` 扩展关键字承载各组件装备定制化属性定义（`CustomDefault`），区分通用配置与单板/客户定制项。

所有 schema 文件部署后安装至 BMC 只读目录 `/opt/bmc/profile_schema/`。配置导入时由 **oms** 组件加载对应 schema 完成校验，校验通过后下发至目标组件执行导入；导出时不做校验。

组件开发人员上库 schema 文件需遵循命名规则（优先与 V2 配置集合一致，其次采用 V3 资源树定义，最后自定义），且需经过资源树评审会议评审（与 V2 保持一致的属性除外）。

## 2. 对外接口

profile_schema 本身不暴露运行时 API 或 MDB 接口，它以**静态数据文件**形式对外提供服务：

| 接口/制品 | 方向 | 格式 | 说明 |
|-----------|------|------|------|
| `schema/<组件名>.json` | 产出 | JSON Schema | 40 个组件的配置导入导出数据模型文件 |
| `/opt/bmc/profile_schema/` | 部署路径 | 目录 | CMake 安装目标，BMC 运行时可读 |
| `dist/permissions.ini` | 产出 | INI | 定义安装目录与文件权限（目录 550、文件 440） |

## 3. 内部模块

```
E:\openUBMC2\profile_schema\
├── schema/                  # 40 个 JSON Schema 文件（核心产物）
│   ├── iam.json             # 身份与访问管理（1395 行，最复杂）
│   ├── nsm.json             # 网络安全（776 行）
│   ├── bmc_network.json     # BMC 网络配置（454 行）
│   ├── cooling.json         # 散热/液冷（389 行）
│   ├── thermal_mgmt.json    # 热管理（380 行）
│   ├── event_policy.json    # 事件策略（373 行）
│   ├── frudata.json         # FRU 电子标签（324 行）
│   ├── oms.json             # 配置管理自身（279 行）
│   ├── …（其余 31 个）       # 覆盖 bios, power_strategy, redfish 等
├── mds/
│   └── service.json         # 组件元数据（类型=configuration, 版本号）
├── CMakeLists.txt            # 构建：安装 schema/*.json 到 /opt/bmc/profile_schema/
├── conanfile.py              # Conan 打包（复制 permissions.ini 到包目录）
├── dist/
│   └── permissions.ini       # 部署权限定义
└── test/unit/
    └── test.lua              # Lua 单元测试入口（依赖 mc.logging, utils.core, luaunit）
```

核心模块说明：

- **schema/*.json**：每个文件遵循统一的顶层结构——`Description`（const 常量，描述组件归属）、`ConfigData`（具体配置属性树）。每项属性使用扩展关键字标注行为：
  - `AttributeType`: `ExportOnly`（仅导出）| `ImportAndExport`（可导入导出）
  - `Import`: `false` 时导入该属性被"注释"不生效（类似 XML 注释语义）
  - `HideValue`: `true` 时导出值显示为 `******`
  - `CustomSettings`: 定制化属性集合，含 `CustomDefault` 定义装备默认值
- **mds/service.json**：声明组件名为 `profile_schema`，类型 `configuration`，测试依赖 `libmc4lua`。
- **CMakeLists.txt**：将 `schema/` 目录下所有 `.json` 文件安装到 `/opt/bmc/profile_schema/`。

## 4. 数据流

```
组件开发 → 编写 <组件名>.json → 提交 profile_schema 仓库
    → CMake 构建 → 安装到 /opt/bmc/profile_schema/
    → 用户发起配置导入
    → oms 加载对应 schema → 校验用户数据（类型/enum/min/max/pattern 等）
    → 校验通过 → oms 下发数据到目标组件 → 组件执行导入
    → 用户发起配置导出
    → 目标组件返回当前配置 → oms 按 schema 中 AttributeType/HideValue 规则输出
```

已支持的标准 JSON Schema 校验规则：`type`（7 种类型）、`enum`、`const`、`minLength`/`maxLength`、`pattern`、`minimum`/`maximum`、`exclusiveMinimum`/`exclusiveMaximum`、`minItems`/`maxItems`、`minProperties`/`maxProperties`、`required`、`additionalProperties`、`propertyNames`、`uniqueItems`。

## 5. 依赖关系

```
                        ┌─────────────────┐
                        │     oms         │  ← 运行时加载 schema 做校验和分发
                        └────────┬────────┘
                                 │ 读取
                        ┌────────▼────────┐
                        │ profile_schema  │  ← 本组件（静态数据文件）
                        └────────┬────────┘
                                 │ 被引用
          ┌──────────────────────┼──────────────────────┐
          │                      │                      │
   ┌──────▼──────┐       ┌──────▼──────┐       ┌──────▼──────┐
   │    iam      │       │ bmc_network │       │   bios ...  │  ← 40 个业务组件
   └─────────────┘       └─────────────┘       └─────────────┘
```

上游依赖（测试时）：
- `mc.logging` — 日志输出
- `utils.core` — 工具函数（chdir 等）
- `luaunit` — 单元测试框架
- `libmc4lua` — Conan 测试依赖

下游消费者：
- **oms**：直接消费者，运行时读取所有 schema 文件进行校验和分发
- **全部 40 个业务组件**：间接消费者，各自配置导入导出能力依赖对应的 schema 文件定义

## 6. 配置项

profile_schema 自身无可调参数。其产出物（schema 文件）中涉及的扩展配置语义：

| 扩展关键字 | 可选值 | 说明 |
|-----------|--------|------|
| `AttributeType` | `ExportOnly`, `ImportAndExport` | 控制属性是否参与导入/导出 |
| `Import` | `true`（默认）, `false` | false 时导入跳过该属性（类似注释） |
| `HideValue` | `true`, 不设置（默认 false） | true 时导出值遮蔽为 `******` |
| `CustomDefault` | 任意合法值 | 定制化属性的装备默认值 |
| `CustomSettings` | object | 定制化属性集合容器 |

## 7. 已实现创新点

- **统一校验机制解耦**：将配置数据模型从业务组件代码中剥离为独立 schema 仓库，oms 统一加载校验，避免各组件重复实现校验逻辑。
- **导入/导出差异化控制**：通过 `AttributeType` 和 `Import` 实现属性在导入/导出方向的差异化行为（如 IP 地址可导出但导入时跳过以避免覆盖运行态地址）。
- **定制化分层**：通过 `CustomSettings` + `CustomDefault` 将装备定制项与通用配置项统一管理，支持单板/客户级别的默认值覆盖，同时保持 schema 结构一致。
- **值隐藏机制**：`HideValue` 支持敏感属性（如密码）导出时显示为遮蔽文本，兼顾可审计性与安全性。
- **版本化管理**：每个组件的 schema 独立演进，通过 profile_schema 仓库统一版本号和 CHANGELOG 追溯变更历史（从 1.70.18 开源至今已迭代至 1.90.5）。

## 8. 设计局限与改进方向

- **静态文件分发**：schema 以文件形式部署，更新需走 BMC 固件升级流程，无法动态热加载。
- **校验规则子集**：当前仅支持 JSON Schema 标准子集，部分高级关键字（如 `allOf`/`oneOf`/`$ref` 引用）尚未支持，复杂约束需通过业务代码补充。
- **无运行时 API**：组件自身不提供查询/管理 schema 的接口，外部无法动态获知当前支持的配置项列表。
- **命名一致性依赖人工评审**：属性命名需人工确保与 V2/V3 资源树一致，缺乏自动化校验工具。
- **缺少 schema 兼容性检查**：schema 文件变更时未自动检测是否破坏已有导入/导出兼容性（如属性类型变更、enum 值删减）。
