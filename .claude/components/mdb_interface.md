---
component: mdb_interface
layer: mds_framework
category: model-definition
deps: []
consumed_by: [mc_engine, mdb_codegen, mdb_config, ipmi_service, redfish_service, cli_service, all_app_components]
primary_lang: [json, python]
oneliner: openUBMC 全平台统一的资源协作接口（MDS）模型定义库，是所有组件 D-Bus 接口的唯一事实来源
---

# mdb_interface — 资源协作接口模型定义库

## 1. 职责概述

mdb_interface 是 openUBMC 系统的 **MDS（Module Description Source）模型定义中心仓库**。它以 JSON 格式统一描述所有 BMC 资源对象的 D-Bus 兼容接口，包括资源的路径（path）、接口（interface）、属性（property）、方法（method）和信号（signal）。该组件扮演"接口契约"角色——所有上层组件（IPMI、Redfish、CLI）和下层业务组件共享同一套模型定义，构建系统从这些模型源文件自动生成 ORM 层、RPC 桩代码、序列化/反序列化逻辑和 HTTP RESTful 端点，从而将组件开发简化为围绕内存对象编写业务逻辑。组件同时内建路径冲突检测、Debug 接口权限校验、OEM 厂商定制化注册前缀等质量保障机制，并通过标准消息注册表（兼容 Redfish 消息模型）统一了 HTTP/IPMI/SNMP 多协议错误码映射。

## 2. 对外接口

mdb_interface 本身不提供运行时 API。它输出以下**制品**供下游消费：

| 接口/制品 | 方向 | 协议/格式 | 说明 |
|--------|------|------|------|
| `json/intf/` 接口定义 | 输出 | JSON/MDS | 755 个接口文件定义属性/方法/信号模型，被代码生成器消费 |
| `json/path/` 路径绑定 | 输出 | JSON/MDS | 591 个路径文件将资源路径映射到接口列表，驱动资源树构建 |
| `json/types/context.json` | 输出 | JSON | 方法/属性/信号级别的远程上下文参数定义（鉴权/超时/追踪） |
| `messages/base.json` | 输出 | JSON | 标准 Redfish 消息注册表（HTTP 状态码 + IPMI 完成码 + SNMP 状态码） |
| `messages/custom.json` | 输出 | JSON | OEM 可定制的消息注册表，前缀通过 OEM config 配置 |
| `mdb_config.json` | 输出 | JSON | 构建时生成的 interface→path 反向映射表，供框架路由使用 |
| `messages_gen/init.lua` | 输出 | Lua | 运行时消息模块聚合入口，动态 require 所有消息文件 |

## 3. 内部模块

```
mdb_interface/
├── mds/service.json          # MDS 组件自描述（版本/OEM 选项）
├── CMakeLists.txt             # 安装清单：发布接口文件、消息、类型定义
├── conanfile.py               # 构建入口：路径校验 + 消息校验 + OEM 定制 + 代码生成
├── Makefile                   # 消息代码生成代理：调用 bmcgo 模板引擎生成 Lua 消息模块
├── json/
│   ├── intf/mdb/bmc/         # 接口定义目录（按厂商域组织）
│   │   ├── dev/              #   设备域接口（Board/Cpu/Controller/Bus/Drive/Psu/Gpu...）
│   │   ├── kepler/           #   管理域接口（AccountService/UpdateService/Chassis/Systems...）
│   │   ├── demo/             #   示例接口（virtual 接口/OpenUBMC 演示）
│   │   └── {OEM}/            #   OEM 扩展接口（Baidu/ByteDance/CMCC/JD/Kwai/Tencent）
│   ├── path/mdb/bmc/         # 路径绑定定义（与 intf 镜像的目录结构）
│   └── types/context.json    # 上下文类型系统（MethodContext/PropertyContext/SignalContext）
├── messages/
│   ├── base.json              # Redfish 基础消息注册表（40+ 标准错误/成功消息）
│   └── custom.json            # OEM 可定制消息注册表（构建时注入 RegistryPrefix）
├── dist/permissions.ini       # 制品文件系统权限清单
├── tools/mdb_markdown_generator/  # 接口文档 Markdown 生成器（按域遍历 JSON）
└── oem/{vendor}/config.json   # OEM 厂商配置覆盖（如 RegistryPrefix: "iBMC"）
```

### 模块设计意图

| 文件 | 设计意图 |
|------|---------|
| `conanfile.py` | 构建阶段质量网关：路径冲突检测（含占位符感知的段级比较算法）、Debug 接口作用域校验、消息格式验证（驼峰命名+占位符一致性）、OEM 前缀注入、interface→path 映射表生成 |
| `json/intf/` | 接口语义定义层：每个 JSON 文件即一个 D-Bus 接口合约，包含属性约束（类型/范围/只读/变更通知）、方法签名（请求/响应结构体）、信号载荷；以全限定名 `bmc.<domain>.<Resource>` 作为全局唯一标识 |
| `json/path/` | 路径路由层：将类似文件系统的资源路径（如 `/bmc/kepler/Managers/1`）绑定到一组接口列表，支持 `:param` 和 `${Param}` 两种占位符风格，构成资源树的拓扑骨架 |
| `json/types/context.json` | 远程调用上下文协议：抽象 MethodContext/PropertyContext/SignalContext 三类上下文 key-value 结构，统一承载鉴权、超时、追踪、覆写模式、访问模式等横切关注点 |
| `messages/base.json` | 多协议错误模型：每个消息条目同时声明 HTTP 状态码、IPMI Completion Code、SNMP Status Code，实现北向多协议网关的错误翻译层 |
| `tools/mdb_markdown_generator/` | 开发者文档工具：按域（dev/kepler）遍历接口 JSON，自动生成属性表、方法签名文档和自定义类型文档的人类可读 Markdown |
| `mds/service.json` | 组件自描述：MDS 框架要求的标准元数据，包含版本号 `1.100.58`、OEM 选项（openUBMC/huawei），供依赖管理和条件构建使用 |

## 4. 数据流

```
OEM 配置 (oem/{vendor}/config.json)
        │
        ▼
┌─────────────────────────────────────────────────────┐
│  Conan 构建入口 (conanfile.py build)                   │
│                                                       │
│  1. check_mdb_path(json/path/)  ← 路径冲突检测        │
│     - 遍历所有 path JSON                              │
│     - 两两比较段序列（占位符 vs 字面量）              │
│     - 发现冲突抛出 ValueError                         │
│                                                       │
│  2. custom_registryprefix()     ← OEM 前缀注入        │
│     - 读取 oem config.json 的 RegistryPrefix          │
│     - 覆盖 messages/custom.json 的 RegistryPrefix     │
│                                                       │
│  3. parse_interface_path_mappings(json/path/)         │
│     - 建立 interface → paths 反向映射                 │
│     - 写出 mdb_config.json 供运行时路由               │
│                                                       │
│  4. check_messages(messages/)   ← 消息格式校验        │
│     - 检查 MessageId 大驼峰命名                       │
│     - 检查 %N 占位符数量与 NumberOfArgs 一致          │
│     - 禁止 init.json 保留文件名                       │
│                                                       │
│  5. bmcgo 模板引擎调用 (Makefile → lua_codegen)       │
│     - 生成 messages_gen/init.lua (Lua 消息聚合入口)   │
│     - lua-format 格式化输出                           │
│                                                       │
│  6. CMake install                                     │
│     - json/ → opt/bmc/apps/mdb_interface/             │
│     - messages/ → opt/bmc/apps/mdb_interface/messages/│
│     - messages_gen/ → opt/bmc/lualib/messages/        │
│     - json/types/ → opt/bmc/conf/                     │
│     - mdb_config.json → opt/bmc/libmc/lualib/mc/mdb/  │
└───────────────────────┬─────────────────────────────┘
                        │
          ┌─────────────┼─────────────┐
          ▼             ▼             ▼
   mc_engine     mdb_codegen    mdb_config
   (资源树内核)   (代码生成器)   (路由配置)
          │             │             │
          ▼             ▼             ▼
  ┌───────────────────────────────────────┐
  │  所有业务组件 (app components)          │
  │  - ORM 层: 基于接口定义生成对象操作    │
  │  - RPC 层: 基于方法定义生成桩代码      │
  │  - 北向网关: IPMI/Redfish/CLI 协议适配 │
  └───────────────────────────────────────┘
```

核心流程说明：mdb_interface 是一个**纯声明式模型仓库**，运行时不在进程中执行代码。它的价值体现在构建阶段：通过 Conan 构建脚本对全部 1300+ JSON 文件进行一致性校验，确保"路径不冲突、接口不越权、消息格式合规"，然后将模型数据编译为三种形态分发——Lua 消息模块供运行时加载、MDS 接口文件供代码生成器消费、interface-path 映射表供框架路由引擎使用。

## 5. 依赖关系

```
mdb_interface (模型定义层)
  │
  ├──→ mc_engine (资源树内核)
  │     消费 mdb_config.json 建立资源路径路由表
  │     消费 json/intf/ 驱动对象 ORM 和 RPC 分发
  │
  ├──→ mdb_codegen / bmcgo (代码生成器)
  │     消费 json/intf/ + json/path/ 生成:
  │     - 对象 CRUD 骨架代码
  │     - RPC 客户端/服务端桩
  │     - 序列化/反序列化逻辑
  │     - HTTP RESTful 端点
  │
  ├──→ Redfish Service / IPMI Service / CLI Service
  │     消费 messages/base.json + messages/custom.json
  │     实现多协议错误码翻译
  │
  └──→ 所有业务 APP 组件 (*_app, *_service, *_manager...)
        消费 json/intf/ 中的接口定义作为实现契约
        消费 json/path/ 中的路径定义注册资源树节点
```

**下游消费者关键说明**：
- **mc_engine**：框架运行时核心，读取 `mdb_config.json` 将资源路径 URI 路由到对应的接口处理器集合
- **bmcgo 代码生成器**：扫描 `json/intf/` 和 `json/path/`，按 MDS 模型自动生成 Lua/C++ 模板代码，大幅减少手写胶水代码
- **北向协议网关**：Redfish/IPMI/CLI 三套协议栈共享 messages 注册表，实现统一的错误信息模型
- **所有业务组件**：以接口定义为契约进行开发，组件实现者只需关注接口背后的硬件访问/业务逻辑

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `oem` | openUBMC | MDS option | OEM 厂商选择，可选值 `openUBMC`/`huawei`；决定 `messages/custom.json` 中 `RegistryPrefix` 的取值（openUBMC → "openUBMC"，huawei → "iBMC"），影响北向协议返回消息中的注册表前缀 |
| `RegistryPrefix` (base) | Base | 固定 | 基础消息注册表的固定前缀，对应 Redfish 标准 `Base` 注册表，不可变更 |
| `RegistryPrefix` (custom) | openUBMC | 动态 | OEM 消息注册表前缀，由 `oem` 选项驱动；构建时从 `oem/{vendor}/config.json` 读取并覆写 `messages/custom.json` |
| `PATH_CONFLICT_IGNORE_LIST` | 3 条规则 | 硬编码 | 路径冲突检测白名单，包含 `/bmc/kepler/IpmiService`、`/bmc/kepler/Systems/:SystemId/Thermal/Fans`、`/bmc/ByteDance/Managers/:ManagerId` 等已知可容忍的冲突路径 |
| `INVALID_DEBUG_PATH_INTF` | 6 组映射 | 硬编码 | Debug 接口放行白名单，允许特定 Debug 接口出现在非 `/bmc/*/Debug` 路径下（如 DataAcquisitionService、DiskFaultPrediction 等历史遗留场景） |
| `RegistryVersion` | 1.0.0 | 固定 | 消息注册表版本号，遵循 Redfish Registry 版本规范 |
| `version` (MDS) | 1.100.58 | MDS meta | 组件版本号，随每次接口增删改递增，记录在 `mds/service.json` |

## 7. 已实现创新点

- **[PATENT:mds-model-driven-architecture]** 统一模型驱动架构：以 MDS JSON 模型为唯一事实来源，从同一份接口定义自动生成 ORM、RPC 桩、序列化逻辑和 HTTP 端点，消除手工维护多套协议适配代码的重复劳动。文件：`conanfile.py:325-401`（bmcgo 模板引擎调用链）
- **[PATENT:path-placeholder-conflict-detection]** 占位符感知的路径冲突检测算法：支持 `:param` 和 `${param}` 两种占位符风格，通过逐段比较占位符类型等价性和字面量大小写差异实现精确的路径冲突判定——两占位符段类型等价不冲突，字面量段大小写不同才构成冲突。文件：`conanfile.py:207-258`
- **[PATENT:multi-protocol-message-model]** 多协议统一消息模型：单条消息条目同时映射 HTTP 状态码、IPMI Completion Code 和 SNMP Status Code，实现 Redfish/IPMI/SNMP 三协议的错误翻译层，北向网关无需维护独立的错误码映射表。文件：`messages/base.json:7-30`
- **[PATENT:oem-registry-customization]** OEM 注册表前缀动态注入：构建时根据 MDS `oem` 选项从 OEM 厂商配置中读取 `RegistryPrefix`，覆写消息注册表前缀，实现同一套消息定义适配多个 OEM 品牌而不需要分支代码。文件：`conanfile.py:366-377`
- **[PATENT:context-based-security-model]** 基于上下文的细粒度安全模型：通过 `context.json` 定义 MethodContext、PropertyContext、SignalContext 三类上下文字段，在属性/方法/信号级别统一承载鉴权接口类型、用户名、客户端地址、权限和（九大权限数值相加）、覆写模式、访问模式（RealTime/Cache）等横切关注点，实现框架级的安全管控。文件：`json/types/context.json`
- **[PATENT:debug-interface-scope-gating]** Debug 接口作用域强制校验：构建时检查所有 `bmc.*.Debug` 接口是否仅定义在 `/bmc/*/Debug` 路径下，防止调试接口泄漏到生产资源路径，同时支持白名单例外机制处理历史兼容场景。文件：`conanfile.py:260-268`

## 8. 设计局限与改进方向

### 当前局限

1. **无接口版本化机制**：整个仓库共享单一版本号 `1.100.58`，单个接口的变更无法独立版本化。当需要支持多版本 BMC 固件共存时，无法从模型层面表达接口的向后兼容性承诺。
2. **无接口继承/组合机制**：当前仅有 `"virtual": true` 标记表示抽象接口，但缺乏类似面向对象的 `extends` 或 `mixin` 机制，导致多个设备接口（如不同厂商的 PSU）之间共享的属性定义需要重复声明。
3. **路径冲突检测仅构建时执行**：开发者提交接口定义后才能通过 CI 发现路径冲突，缺乏 IDE 插件或 pre-commit 钩子级别的实时校验，反馈循环较长。
4. **消息与接口解耦**：消息注册表（messages/）和接口定义（json/intf/）之间没有形式化的绑定关系——方法的返回值结构中不引用消息 ID，多协议错误码的选用依赖开发者约定而非模型约束。
5. **OEM 扩展基于文件覆盖**：OEM 厂商接口通过独立的目录树（Baidu/ByteDance/CMCC/...）孤立定义，缺乏对基础接口的扩展/覆写语义，容易出现 OEM 接口与基础接口的属性不一致。

### 改进方向

1. **[PATENT:interface-semantic-versioning]** 接口语义版本化：为每个接口 JSON 增加 `version` 和 `deprecated` 字段，构建时自动生成兼容性矩阵，支持多版本 BMC 固件并行构建时检测接口兼容性冲突。
2. **[PATENT:mixin-based-interface-composition]** 基于 Mixin 的接口组合机制：引入 `"extends": ["bmc.dev.Board"]` 语法，构建时自动展开继承的属性/方法/信号，减少重复定义并确保基础接口变更时 OEM 接口自动感知。
3. **[PATENT:real-time-model-validation]** 实时模型校验 IDE 插件：基于 JSON Schema 和路径冲突算法开发 VS Code 插件，在编辑 JSON 时实时提示路径冲突、类型不匹配、必填字段缺失等问题。
4. **[PATENT:method-message-binding]** 方法-消息形式化绑定：在方法的 `rsp` 定义中增加 `"messages": {"Success": "Success", "Error": "PropertyValueOutOfRange"}` 字段，强制声明方法可能返回的消息 ID，构建时校验消息 ID 存在且参数签名单匹配。
5. **[PATENT:oem-interface-overlay]** OEM 接口 Overlay 机制：允许 OEM 目录中的接口 JSON 声明 `"overlay": "bmc.kepler.Chassis"`，只覆写差异属性/扩展方法，构建时执行 merge 并校验 Overlay 的约束收紧（而非放宽）原则。
