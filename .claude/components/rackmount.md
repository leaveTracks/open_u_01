---
component: rackmount
layer: mds_framework
category: configuration
deps: [cjson, cli.utils, ipmi.enums, mc.bitstring, mc.context, mc.logging, mc.mdb.mdb_service, mc.message, mc.singleton, mc.utils]
consumed_by: [redfish, web_backend, cli, snmp, board_info_collector, product_mgmt]
primary_lang: [lua, json]
---

# rackmount -- 机架形态北向接口映射配置

## 1. 职责概述

rackmount 是 openUBMC 的**配置型组件**，存放机架服务器形态的北向接口映射配置数据。北向框架（redfish、web_backend、cli、snmp）通过路由映射器（route_mapper）解析本组件的 JSON 映射配置，将 HTTP/SNMP/CLI 请求转换为对 MDB 资源协作接口的调用，并拼装响应数据。

核心价值：将接口协议与业务代码分离，新增或调整接口只需修改映射配置，无需改动 C/Lua 框架代码。

组件类型为 `configuration`，不包含运行时进程，其产出物（`interface_config/` 下的全部目录）在构建时安装到 `/opt/bmc/apps/<接口名>/interface_config/`。

## 2. 对外接口

本组件导出的核心接口目录如下：

| 接口目录 | 方向 | 说明 |
|----------|------|------|
| interface_config/redfish/ | 导出 | Redfish 接口映射配置，涵盖 AccountService、Chassis、Systems、Managers、EventService、UpdateService 等资源 |
| interface_config/web_backend/ | 导出 | Web 后端接口映射配置（内部管理面），包括 login、Systems、access_mgnt 等 |
| interface_config/cli/ | 导出 | CLI（ipmcget/ipmcset）映射配置与回显模板，含 echoes 自定义模板 |
| interface_config/snmp/ | 导出 | SNMP 接口映射配置，含 MIB 文件与转换脚本 |
| interface_config/board_info_collector/ | 导出 | 正向采集映射器配置，支撑装备测试和故障诊断场景 |
| oem/huawei/ | 导出 | 华为 OEM 定制映射配置（覆盖默认 openUBMC 配置） |
| tools/ | 内部 | 映射校验、schema 检查、schema 升级等开发工具 |

每个接口目录下的结构统一为：
- `mapping_config/` -- JSON 映射规则文件（定义 URI、Method、ProcessingFlow、ReqBody/RspBody 等）
- `script/` -- Lua 脚本（数据处理、校验、格式转换）
- `plugins/orchestrator/` -- Lua 编排插件（封装 MDB 调用、多步骤拼装逻辑）
- `config.json` -- 全局变量替换配置（如 OemIdentifier、SoftwareName 等品牌占位符）

## 3. 内部模块

```
interface_config/
├── board_info_collector/       # 正向采集映射器（BoardInfo、SPDeviceInfo）
│   ├── config/BoardInfo.json
│   ├── config/SPDeviceInfo.json
│   └── plugins/BoardInfo.lua
├── cli/                        # 命令行接口映射
│   ├── config.json & ipmcget/ipmcset/config.json
│   ├── echoes/                 # 回显模板（~120个模板文件）
│   ├── script/                 # 参数校验与数据转换脚本
│   └── plugins/orchestrator/   # 编排插件（account/bmc_network/storage/syslog 等 ~30 个）
├── redfish/                    # Redfish RESTful 接口映射
│   ├── config.json
│   ├── mapping_config/         # 映射规则（AccountService/Chassis/Systems/Managers 等 ~20 个资源大类）
│   ├── script/                 # 脚本（校验/格式化/拼装，~150 个）
│   └── plugins/orchestrator/   # 编排插件（~60 个，每个 Redfish 资源对应一个）
├── snmp/                       # SNMP 接口映射
│   ├── config.json & mib/
│   ├── mapping_config/脚本/编排插件
│   └── plugins/orchestrator/   # 编排插件（account/alarm/thermal/storage 等 ~20 个）
├── web_backend/                # Web 后端接口映射
│   ├── config.json
│   ├── mapping_config/脚本/编排插件
│   └── plugins/orchestrator/   # 编排插件（account/systems/thermal 等 ~40 个）
└── oem/huawei/                 # 华为 OEM 定制覆盖
    ├── redfish/mapping_config/ # AccountService.PrivilegeMap、FDMService、FPCService、LicenseService 等
    ├── snmp/mapping_config/    # PowerManagement、powerStatistic 等
    └── web_backend/mapping_config/ # LicenseService
```

## 4. 数据流

```
北向请求（HTTP/SNMP/CLI）
  → 对应接口 app（redfish/web_backend/cli/snmp）
    → route_mapper 加载 interface_config/<接口>/mapping_config/*.json
      → 匹配 URI → 解析 ProcessingFlow → 调用 plugins/orchestrator/*.lua 编排插件
        → 编排插件通过 MDB 接口访问数据树
          → 数据经 script/*.lua 转换/拼装
            → 按 RspBody 模板返回 JSON 响应
```

构建时，conanfile.py 通过 OEM 选项（openUBMC/huawei）选择基线配置，再将 oem 目录（若有）覆盖合并，最终安装到目标路径。

## 5. 依赖关系

```
← cjson
← cli.utils
← ipmi.enums
← mc.bitstring
← mc.context
← mc.logging
← mc.mdb.mdb_service
← mc.message
← mc.singleton
← mc.utils
← messages
← messages.custom
← network.core
← os
← redfish.protocol.task_mgnt
← route_mapper.mdb_access
← route_mapper.route_mapper
← utils.core
← utils.file
← utils.vos
```

下游消费者：
- **redfish** -- 加载 redfish 接口映射配置，处理 Redfish RESTful 请求
- **web_backend** -- 加载 web_backend 接口映射配置，处理内部管理面请求
- **cli** -- 加载 cli 映射配置，处理 ipmcget/ipmcset 命令
- **snmp** -- 加载 snmp 映射配置，处理 SNMP Get/Set/Trap 请求
- **board_info_collector** -- 加载正向采集映射器配置，支撑装备测试数据采集
- **product_mgmt** -- 通过 board_info_collector 的 URI 映射获取硬件信息

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| GlobalVariable.OemIdentifier | openUBMC | str | OEM 标识符，控制 config.json 中品牌相关占位符的替换值（huawei OEM 下为 Huawei） |
| GlobalVariable.SoftwareName | openUBMC | str | BMC 软件名称，出现在 Redfish 响应、CLI 回显等各处（huawei OEM 下为 iBMC） |
| GlobalVariable.SmsName | BMA | str | 系统管理软件名称（System Management Software），用于监控代理相关资源（huawei OEM 下为 iBMA） |

构建选项（mds/service.json）：
- `oem`: openUBMC / huawei，选择 OEM 基线
- `bmc_name`: 自定义 BMC 名称，影响 CLI 版本回显
- `schema_check`: true/false，是否启用 schema 校验

## 7. 已实现创新点

- **数据映射机制**：通过 JSON 配置 + Lua 脚本/插件的三层分离架构（映射规则 / 数据处理 / 编排调用），实现接口与代码的完全解耦，新增 Redfish 资源无需修改 C/Lua 框架代码
- **OEM 可扩展**：通过 `oem/` 目录覆盖机制和 `config.json` 占位符替换，支持多品牌（openUBMC / Huawei）定制，OEM 可独立添加/覆盖接口映射配置
- **多协议统一映射**：Redfish、Web Backend、CLI、SNMP 四种北向协议共享同一套 ProcessingFlow 映射语法和 MDB 数据通路，减少重复开发
- **正向采集映射**：board_info_collector 提供独立的 URI 映射器，支撑装备测试和故障诊断场景的批量数据正向采集
- **接口回显定制**：CLI 通过 echoes 模板文件实现命令输出格式的灵活定制，支持不同 OEM 和语言环境的回显差异化
- **Schema 校验工具链**：内置 schema_check 工具，支持在构建阶段校验映射配置与 MDB 接口定义的 schema 一致性

## 8. 设计局限与改进方向

- **全量配置加载**：目前构建时所有 JSON 配置全部安装，无法按需裁剪；未来可按 SKU/板卡类型实现配置的子集打包
- **脚本分散度高**：script 目录下 Lua 脚本粒度较细（~200+ 个文件），部分逻辑可合并为通用工具函数库，降低维护成本
- **OEM 覆盖粒度**：oem 目录仅支持按文件整体覆盖，不支持字段级 patch，未来可引入 JSON merge patch 机制实现更细粒度的 OEM 定制
- **配置与代码耦合**：config.json 中的 GlobalVariable 占位符替换逻辑硬编码在 conanfile.py 中，新增变量需同步修改构建脚本
- **schema 校验可选**：schema_check 默认为 false，手动启用的流程不够方便，建议在 CI 中强制开启
