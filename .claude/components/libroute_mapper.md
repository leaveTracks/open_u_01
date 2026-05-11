---
component: libroute_mapper
layer: mds_framework
category: 中间件/路由引擎
deps: [mc/engine, mc/mdb, mc/dbus, lua, boost, account, algorithm, any, array, atomic, chrono, cassert, cstddef, cctype]
consumed_by: [rackmount]
primary_lang: [c/cpp]
---

# libroute_mapper -- 配置驱动的 HTTP 请求路由与 MDB 资源映射引擎

## 1. 职责概述

libroute_mapper 是 openUBMC 的 HTTP 请求路由与后端资源映射中间件。它从 JSON 接口配置文件中加载路由定义和处理流程，将 Redfish/CLI/SNMP/WebREST 四种接口类型的 HTTP 请求路由到对应的处理器，再通过 D-Bus 与 MDB（资源协作数据库）后端交互完成数据的读写，最终构造响应返回。

核心能力：
- **配置驱动路由**：从 `interface_config/**/*.json` 加载路由表、请求体 schema、处理流程，无需硬编码 URL 映射。
- **多协议支持**：统一处理 Redfish (RESTful)、CLI (命令行)、SNMP、WebREST 四种接口，每种接口运行独立的 RouteMapper 实例。
- **ProcessingFlow 引擎**：通过声明式 JSON 配置驱动 D-Bus 方法/属性/列表调用，支持条件执行 (CallIf)、循环展开 (Foreach)、参数模板化 (`${...}` 语法)。
- **数据验证与加工**：内置 9 种 Validator（enum/ip/length/range/regex/privilege 等）和 12 种 Processor（convert/count/expand/switch/prefix 等），支持 Lua 脚本扩展。
- **Lua 插件编排**：通过 Orchestrator 加载 Lua 插件和脚本，支持 Script Processor/Validator 和 Plugin Processor 两种扩展点。
- **客户配置合并**：CustomerConfigMerger 支持客户定制化覆盖和变量替换 (`${variable}`)，实现一套代码多客户交付。
- **账户鉴权**：内置 Basic Auth / Session 鉴权和权限校验 (PrivilegeValidator)。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `route_mapper::RouteMapper(name, config_path)` | 构造 | C++ API | 创建路由器实例，name 取 "redfish"/"cli"/"snmp"/"rest" |
| `RouteMapper::load_configs(dir)` | 初始化 | C++ API | 递归加载配置目录，注册所有资源路由 |
| `RouteMapper::handle_request(RequestContext)` | 入站 | C++ API | 处理单次 HTTP 请求，返回 ResponseContext |
| `RouteMapper::probe(bus, path, method, ...)` | 入站 | C++ API | CLI 命令探测（tab 补全），返回 ProbeResult |
| `RouteMapper::match(method, uri)` | 查询 | C++ API | 检查路由是否匹配 |
| `Orchestrator::get_script_content(formula)` | 查询 | C++ API | 获取 Lua 脚本内容，供 Processor 执行 |
| `MdbAccessManager::get_all/get_path/object_exists` | 出站 | D-Bus | 与 MDB 后端服务交互 |

## 3. 内部模块

```
libroute_mapper/
├── route_mapper.[h/cpp]      # 总入口：RouteMapper 类，负责加载配置、注册路由、分发请求
├── router.[h/cpp]            # Radix Tree 路由器：Tree (路由存储) + Route (按 HTTP 方法管理)
│
├── config/
│   └── config_loader.[h/cpp] # JSON 配置加载器：递归加载 interface_config 目录，解析为 ConfigEntry
├── config_patch/
│   ├── customer_config_merger.[h/cpp]  # 客户定制合并：加载客户覆盖配置、变量替换
│   └── variable_context.[h/cpp]        # 变量上下文：${var} 变量存储与替换
├── interface_config_parser.[h/cpp]     # 配置解析：JSON -> ProcessConfig/Statement/ProcessingFlow 等结构体
│
├── method/                   # HTTP 方法处理器（策略模式）
│   ├── base_method.[h/cpp]   # BaseMethod 基类：鉴权、数据引用、ProcessingFlow 执行、响应构建
│   ├── get.[h/cpp]           # GET：支持查询参数合并 (query)、过滤控制
│   ├── patch.[h/cpp]         # PATCH：部分更新资源
│   ├── post.[h/cpp]          # POST：创建资源
│   └── delete.[h/cpp]        # DELETE：删除资源
│
├── mdb_mapper/               # MDB 映射器（将 ProcessingFlow 映射为 D-Bus 调用）
│   ├── base_mdb_mapper.[h/cpp]  # 基类：CallIf 条件、Foreach 循环、参数解析
│   ├── property_mapper.[h/cpp]  # 属性读写
│   ├── method_mapper.[h/cpp]    # D-Bus 方法调用
│   ├── list_mapper.[h/cpp]      # 列表/子路径查询
│   ├── paging_mapper.[h/cpp]    # 分页查询
│   └── task_mapper.[h/cpp]      # 异步任务
│
├── process/                  # 数据处理器 (Statement 步骤)
│   ├── processor.[h/cpp]          # Processor 基类 + ProcessorValue 通用值类型
│   ├── process_manager.[h/cpp]    # 处理器工厂/注册
│   └── {convert,count,date_format,expand,lpair,plugin,prefix_add/trim,suffix_add/trim,switch,script}_processor.[h/cpp]
│
├── validator/                # 数据验证器 (Statement 步骤)
│   ├── validator_manager.[h/cpp]  # 验证器工厂/注册
│   └── {enum,ip_format,length,nonempty,privilege,range,regex,script,system_lockdown}_validator.[h/cpp]
│
├── data_reference.[h/cpp]    # 数据引用解析器：`${Uri/id}`, `${ReqBody/Name}`, `${ProcessingFlow/0}` 等模板语法
├── data_validate.[h/cpp]     # 数据校验：JSON Schema 驱动，支持逐字段遍历校验
├── mdb_access_manager.[h/cpp]    # MDB 接口层：封装 D-Bus 调用、路径/服务发现
│
├── account/                  # 账户模块
│   ├── account_service.[h/cpp]   # 账户 CRUD、角色权限查询、鉴权校验
│   └── account_utils.[h/cpp]     # Base64、Cookie 解析、Sha256、LDAP 用户读取
│
├── lua/                      # Lua 集成层
│   ├── plugin_manager.[h/cpp]    # Lua 插件加载与管理
│   ├── state_wrapper.[h/cpp]     # lua_State 封装（load/call/push/pop）
│   ├── types.[h/cpp]             # LuaValue 类型系统（JSON 双向转换）
│   └── binding/                  # C++ -> Lua 绑定
│       ├── mdb_access_binding.[h/cpp]
│       └── route_mapper_binding.[h/cpp]
│
├── cli/                      # CLI 特化
│   ├── tree.[h/cpp]              # CLI 命令树（URI 前缀组织）
│   ├── tree_node.[h/cpp]         # 树节点（按 HTTP 方法路由）
│   └── probe.[h/cpp]             # CLI 探测（tab 补全、参数提示）
│
├── orchestrator/
│   └── orchestrator.[h/cpp]      # 插件/脚本编排器：统一管理 Plugin 和 Script 生命周期
│
├── common.[h/cpp]            # 公共类型：HttpMethod/HttpStatusCode 枚举、路径工具、SNMP OemIdentifier
├── exception.h               # 异常体系：config/dbus/type_conversion/condition/variable/task/timeout
└── json_helper.h             # JSON 辅助：数组/对象遍历、类型检查、字符串向量转换
```

## 4. 数据流

```
HTTP 请求 (uri/method/body/headers)
  │
  ▼
RouteMapper::handle_request()
  ├── [1] router::Route::process() → Radix Tree 路由匹配 → 找到 method::BaseMethod 子类实例
  ├── [2] BaseMethod::call()
  │       ├── 鉴权 (account_service)
  │       ├── create_data_reference() → 绑定 URI 参数、ReqBody、Headers 到 data_context
  │       ├── validate_uri_resource() → 校验 URL 路径参数
  │       ├── validate_request_body() → JSON Schema 校验请求体
  │       └── call_impl() → invoke()
  │             ├── ProcessingFlow 执行
  │             │     for each flow → MdbMapper::execute()
  │             │       ├── resolve_params() → 解析 ${...} 模板引用
  │             │       ├── should_execute() → 检查 CallIf 条件
  │             │       ├── call_method() → D-Bus 调用 MDB 后端
  │             │       └── save_result() → 结果存回 processing_flow_results
  │             └── Statements 执行
  │                   for each statement → Processor/Validator 链
  │                     ├── ExpandProcessor → 数组展开
  │                     ├── ScriptProcessor → Lua 脚本
  │                     ├── ConvertProcessor → 类型转换
  │                     ├── *Validator → 数据校验
  │                     └── 结果存回 statement_results
  └── [3] convert_response() → HTTP 状态码 + JSON 响应体
```

## 5. 依赖关系

- **内部依赖**：mc/engine (dbus, mdb, json_wrapper, error), lua 5.4, boost (base64)
- **下游消费者**：`rackmount` (通过 Conan 依赖 `libroute_mapper/[>=0.0.378]`)，由 bingo 代码生成器在 `controller.lua` 中实例化 RouteMapper 并调用 `handle_request()`
- **间接消费方**：所有基于 rackmount 构建的 openUBMC 产品固件

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| GlobalVariable.OemIdentifier | openUBMC | str | SNMP OEM 标识前缀，影响 SNMP OID 路径；客户可通过 customer_config 覆盖 |
| config_root (构造参数) | (必填) | path | interface_config 目录路径，如 `/temp/rackmount/interface_config` |
| interface_type (构造参数) | (必填) | str | 接口类型：redfish / cli / snmp / rest |

## 7. 已实现创新点

- **配置驱动路由表**：路由定义、请求体 Schema、ProcessingFlow、Statement 全部由 JSON 配置文件描述，新增接口无需修改 C++ 代码，只需新增/修改 JSON 配置。
- **统一多协议架构**：Redfish、CLI、SNMP、WebREST 复用同一套 RouteMapper 引擎和 ProcessingFlow 映射逻辑，差异仅体现在配置文件和少量协议特化代码 (CLI 探测、SNMP SequenceField)。
- **声明式 D-Bus 映射**：ProcessingFlow JSON 声明式描述"从哪里读、写到哪里、什么条件下执行"，映射器自动处理 D-Bus 连接、参数解析、返回值映射。
- **变量模板系统**：`${Uri/id}`、`${ReqBody/Name}`、`${ProcessingFlow/0/Members}` 等模板语法将配置各阶段的数据贯通，减少硬编码。
- **客户定制框架**：CustomerConfigMerger + VariableContext 支持客户通过独立配置文件覆盖路由、注入插件/脚本、替换全局变量，无需修改基础配置。
- **Lua 可扩展处理管线**：Statement 步骤中的 ScriptProcessor/Validator 和 PluginProcessor 均可通过 Lua 脚本扩展，Orchestrator 管理 Lua 模块生命周期。

## 8. 设计局限与改进方向

- **配置无 Schema 校验**：interface_config JSON 文件没有强类型 Schema，错误配置在运行时才暴露，建议增加 JSON Schema 校验层。
- **D-Bus 强耦合**：MDB 映射器直接依赖 D-Bus/MDB，无法适配非 D-Bus 后端。若需对接 gRPC/REST 后端，需抽象 Mapper 层的传输接口。
- **Radix Tree 路由无优先级**：当多条路由存在前缀重叠时，匹配结果取决于插入顺序，缺少显式优先级机制。
- **错误信息国际化不足**：Validate/Processor 返回的错误消息为硬编码字符串，不支持多语言。
- **ProcessingFlow 调试困难**：声明式配置执行链较长（鉴权 -> 校验 -> Flow -> Statements），缺少请求级 trace/debug 日志。
