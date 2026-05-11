---
component: observability
layer: mds_framework
category: 工具/适配
deps: [array, atomic, chrono, cjson, cmath, common, cstdio, ctime, fstream, http]
consumed_by: [dashboard, all_bmc_services]
primary_lang: [lua, c/cpp]
oneliner: 基于 OpenTelemetry + fluent-bit 的 BMC 全栈可观测性组件，提供 traces/metrics/logs 的统一采集、策略管理与上报能力
---

# observability -- 基于 OpenTelemetry + fluent-bit 的 BMC 全栈可观测性组件

## 1. 职责概述

observability 是 openUBMC 的可观测性基础设施组件，封装 OpenTelemetry C++ SDK 为 Lua 可调用模块，并通过 fluent-bit 作为 OTLP 数据管道，实现 BMC 全量 telemetry 数据（traces、metrics、logs）的统一采集、策略配置与安全上报。

核心职责：

1. **Telemetry 采集桥接**：将 OpenTelemetry C++ SDK 的 Trace/Metric/Log API 封装为 Lua userdata 对象（`otel.trace`、`otel.metrics`、`otel.logs`），供所有 BMC Lua 服务以原生语义调用，无需关心底层 C++ 实现。
2. **fluent-bit 进程全生命周期管理**：独立于 systemd 控制 fluent-bit 的启动、停止、重启，通过 PID 文件探测进程存活状态，并外挂内存监控脚本防止 OOM。
3. **fluent-bit YAML 配置动态生成**：从 MDB 持久化存储中读取 Receiver 地址/端口/TLS 配置和 ServerIdentity 策略，动态拼装 fluent-bit 管道配置并热重载。
4. **TLS/mTLS 安全传输**：支持 TLS 单向认证和 mTLS 双向认证，通过命名管道（FIFO）传递私钥避免明文落盘。
5. **遥测策略可配置**：通过 MDB 资源树接口开放 traces 采样策略（采样率/策略/级别/导出间隔）、metrics 激活指标集（含内存自适应裁剪）和导出间隔、logs 启停和导出间隔的运行时配置。
6. **接收端连通性测试**：提供 TelemetryData 提交测试接口，通过 worker 协程发送 gRPC 测试报文验证接收端可达性。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| ObservabilityService | 提供 | MDB/D-Bus | 全局可观测性开关(Enabled)、TLS模式(TLSMode)、主机标识策略(ServerIdentity) |
| Receivers | 提供 | MDB/D-Bus | 接收端配置(Address/Port/Protocol/Enabled)，含地址合法性校验，支持多接收端 |
| Traces | 提供 | MDB/D-Bus | 跟踪策略：GetConfigurations/SetConfigurations + SupportedSamplingRate 只读属性 |
| Metrics | 提供 | MDB/D-Bus | 指标策略：GetConfigurations/SetConfigurations + SupportedMetrics 只读属性(含内存自适应) |
| Logs | 提供 | MDB/D-Bus | 日志策略：GetConfigurations/SetConfigurations |
| otel.trace | 导出 | Lua C Module | Tracer/Span 完整生命周期：get_tracer, start_span, set_attribute, add_event, add_link, set_status, get_context, finish |
| otel.metrics | 导出 | Lua C Module | Meter/Instrument 完整指标采集：Counter, UpDownCounter, Histogram, Gauge, ObservableCounter, ObservableUpDownCounter, ObservableGauge + set_enabled_metrics |
| otel.logs | 导出 | Lua C Module | Logger 日志记录：create_otel_logger, log(severity, body, attributes), flush, init/deinit_logger_provider |
| public.config | 导出 | Lua Module | fluent-bit YAML 配置生成、TLS 证书/私钥管理、持久化配置读取 |
| public.control | 导出 | Lua Module (singleton) | fluent-bit 进程启停控制、状态监控循环、内存监控脚本启停 |
| public.defs | 导出 | Lua Module | 全局路径/端口/UID/GID 常量定义 |
| public.error | 导出 | Lua Module | 公共错误码 E_OK/E_ERR |
| Receivers.SubmitTestTelemetryData | 提供 | MDB Method | 接收端连通性测试方法，通过 worker 协程发送 gRPC OTLP 测试报文 |

## 3. 内部模块

```
E:\openUBMC2\observability\src\lualib\
    └── observability_app.lua  # [lua] 主应用入口：依赖检查→初始化子模块→方法注册→远程属性监听

E:\openUBMC2\observability\src\lualib-src\otel\logs\
    └── l_logs.cpp  # [c/cpp] OTel Logs Bridge: LoggerProvider/Logger 封装, trace_id/span_id 关联注入

E:\openUBMC2\observability\src\lualib-src\otel\metrics\
    └── l_metric.cpp  # [c/cpp] OTel Metrics Bridge: 7 种仪器类型(Counter/UpDownCounter/Histogram/Gauge + 3 种 Observable), 指标名/属性 JSON 校验, 激活指标集合过滤

E:\openUBMC2\observability\src\lualib-src\otel\trace\
    └── l_trace.cpp  # [c/cpp] OTel Trace Bridge: CustomSampler(force_sample 缓存去重 + dynamic/specified ratio), SpanContext 序列化/反序列化, StartSpanOptions 解析

E:\openUBMC2\observability\src\lualib-src\otel\utils\
    ├── parse_cfg.h   # [h] 指标定义 JSON 解析: Metric/Attribute 结构体定义
    ├── utils.h       # [h] 通用工具: 属性值类型转换, OTel 初始化, Hex 转换
    ├── parse_cfg.cpp # [c/cpp] JSON 指标配置文件解析, 逐项校验 name/description/unit/type/attributes
    └── utils.cpp     # [c/cpp] Lua table→AttributeMap 转换, OTel 全局初始化, Hex→Bytes

E:\openUBMC2\observability\src\lualib-src\otel\common\
    └── custom_log_handler.h  # [h] OTel 内部日志重定向: 将 OpenTelemetry SDK 日志通过 syslog 输出

E:\openUBMC2\observability\src\lualib\mdb_server\
    ├── policy_config.lua  # [lua] Traces/Metrics/Logs 策略配置管理: get/set 配置, 参数校验, 操作日志
    ├── receiver.lua       # [lua] Receiver MDB 资源注册: 属性变更前置校验(地址合法性/特殊字符/域名长度), 持久化, 操作日志
    └── server.lua         # [lua] ObservabilityService MDB 资源注册: Enabled/TLSMode/ServerIdentity 属性变更处理

E:\openUBMC2\observability\src\lualib\mdb_server\test\
    └── submit_test.lua  # [lua] 接收端测试: worker 协程执行 gRPC 测试报文, 限流最大 10 并发

E:\openUBMC2\observability\src\lualib\public\
    ├── config.lua   # [lua] fluent-bit YAML 配置生成: 固定管道 + TLS 配置 + ServerIdentity 标签注入
    ├── control.lua  # [lua] fluent-bit 进程控制器(singleton): fork_loop 监控状态, start/stop/restart 原子操作
    ├── defs.lua     # [lua] 全局常量: 端口/路径/UID/GID/接口名/FRU ID
    └── error.lua    # [lua] 错误码定义

E:\openUBMC2\observability\src\service\
    └── main.lua  # [lua] skynet 服务入口: 注册 'observability' 服务, 实例化 observability_app
```

### observability_app.lua

设计意图：作为 observability 组件的顶层编排器，负责启动时依赖检查、子模块顺序初始化、MDB 方法注册、以及 D-Bus 资源树远程属性变更监听（证书变更、主机标识变更），确保 fluent-bit 配置在相关依赖变化时自动重建。

关键函数：
- `check_dependencies()` (L31): 非测试环境下解析 mds/service.json 进行组件依赖检查
- `method_register()` (L41): 注册所有 MDB 方法实现 -- 测试提交、Traces/Metrics/Logs 策略 Get/Set
- `remote_monitor()` (L71): 监听 CA/SSL 证书属性变更和接口移除，触发 fluent-bit 状态标记
- `server_identity_remote_monitor()` (L127): 带重试(300次)获取主板 FRU 路径后，监听 BoardSerialNumber/AssetTag/HostName 变更
- `init()` (L173): 主初始化流程 -- 依赖检查→control实例化→server/receiver/policy_config MDB 注册→方法注册→fork 远程监听→创建运行时目录和 PID 文件

### main.lua

设计意图：skynet 服务标准入口文件（由代码生成器从模板生成），启动 `sd_bus` 唯一服务后注册 `observability` 服务名，通过 `pcall` 安全实例化 `observability_app`，防止启动失败导致 skynet 崩溃。仅暴露 `CMD.exit()` 用于优雅退出。

### policy_config.lua

设计意图：管理 Dashboard 观察面板上的 Traces/Metrics/Logs 策略配置。通过 `observability.client` 读取/写入 Dashboard 资源树对象，在 set 操作中执行参数范围校验和操作日志记录。Traces 支持采样率(0~0.1 五档)、采样策略(Fixed/Adaptive)、采样级别(System/Component/Function)、导出间隔(10~30s)；Metrics 支持激活指标集(从 14 个预定义指标中选择)和导出间隔(30~3600s)；Logs 支持启停和导出间隔(10~30s)。

关键函数：
- `modify_supported_metrics()` (L52): 系统总内存低于 1800MB 时自动移除 `bmc.rpc.client.request` 和 `bmc.broadcast.producer.send` 两个高开销指标（内存自适应裁剪）
- `get_traces_config()` (L323): 从 Dashboard Traces 对象读取采样配置并转换为字符串表示
- `set_traces_config(config)` (L339): 分项设置采样率/策略/级别/导出间隔，每项独立校验
- `get_metrics_config()` (L365): 读取导出间隔和激活指标(逗号拼接字符串)
- `set_metrics_config(config)` (L379): 逗号分割字符串验证每个指标名是否在 SUPPORTED_METRICS 中
- `get_logs_config()` (L398): 读取日志启用状态和导出间隔
- `set_logs_config(config)` (L412): 字符串 "true"/"false" 转布尔设置 Enabled
- `register_observability_policy_service(db, bus)` (L430): 创建 Traces/Metrics/Logs MDB 资源对象并发布 SupportedSamplingRate/SupportedMetrics 只读属性
- `init(db, bus)` (L443): 执行内存自适应指标裁剪后注册策略服务

### receiver.lua

设计意图：管理可观测数据接收端配置资源。为每个 Receiver 数据库记录创建对应 MDB 资源对象，提供属性前置校验（before_change）和后置处理（after_change）。属性变更时自动记录操作日志并标记 fluent-bit 状态为需要更新。

关键函数：
- `check_addr_valid(content)` (L30): 三层地址校验 -- 长度≤255、无特殊字符(白名单制)、network_core.verify_host_addr 合法性校验。使用自定义消息 `InvalidServerAddress` 返回错误。
- `register_receiver_service(db, bus)` (L127): 遍历数据库所有 Receivers 记录，逐一创建 MDB 接口对象并绑定 before_change/after_change 回调
- `check_receiver_service_property(obj, initiator, name, content)` (L162): before_change 钩子 -- 仅对 Address 属性执行地址校验，校验失败抛异常阻止变更
- `init(db, bus)` (L172): 获取 control 单例后注册所有接收端服务

属性 before_change/after_change 回调表实现：
- `Enabled`: set_config 写 DB，记录 Enable/Disable 操作日志
- `Address`: set_config 写 DB，记录设置地址操作日志
- `Port`: set_config 写 DB，记录设置端口操作日志
- `Protocol`: set_config 写 DB，记录设置协议操作日志
- 所有 after_change 均调用 `control:set_state_flag()` 触发 fluent-bit 状态重新评估

### server.lua

设计意图：管理 ObservabilityService 全局配置资源。将数据库中的 Enabled/TLSMode/ServerIdentity 属性同步到 MDB 资源对象，属性变更时持久化并记录操作日志，同步触发 fluent-bit 状态更新。

关键函数：
- `register_observability_service(db, bus)` (L80): 创建单例 MDB 接口对象 `bmc.kepler.ObservabilityService`，从 DB 读取当前属性值初始化，绑定 property_changed 回调
- `init(db, bus)` (L101): 获取 control 单例后注册服务

属性 after_change 处理：
- `Enabled`: 持久化 + Enable/Disable 操作日志
- `TLSMode`: 持久化 + "Set observability TLSMode to {TLS/mTLS}" 操作日志
- `ServerIdentity`: 持久化 + "Set observability server identity to {BoardSN/ProductAssetTag/HostName}" 操作日志

### config.lua

设计意图：fluent-bit 运行配置的完整生命周期管理。包含固定管道模板（service + pipeline inputs/outputs）、动态持久化配置拼接（Receiver 地址/端口/TLS 证书路径/ServerIdentity 标签注入）、配置文件安全写入（先写临时文件再 move）、以及 TLS mTLS 双向认证的私钥 FIFO 管道机制。

关键函数：
- `write_config_to_file(config_name, new_config_str, config_path)` (L58): 安全配置写入流程 -- realpath 校验→读取旧配置对比→有变化时先写入临时文件→remove 旧文件→move 覆盖，防止写入中途崩溃导致配置损坏
- `generate()` (L108): 拼装固定配置 + 持久化配置，写入 fluent-bit.yaml，设置 440 权限和 comm_user 属主
- `write_data_to_fifo()` (L256): fluent-bit 启动后向 SSL 私钥 FIFO 写入密钥明文，仅 mTLS 模式执行
- `get_persistence_config(receiver_id)` (L377): 从 DB 读取 receiver 地址/端口 + TLS 配置 + ServerIdentity 标签，拼装为 fluent-bit output 插件配置段
- TLS 配置处理（add_tls_config L218）：TLS 模式加载 CA 证书；mTLS 模式额外通过 `export_ssl_key()` 从 CertificateService 获取 BMC 私钥(FIFO 方式传递)，获取 BMC 客户端证书路径
- ServerIdentity 标签注入（add_identity_config L341）：按 BoardSN/ProductAssetTag/HostName 三种策略从 FRU/Assembly 资源树读取主机标识，注入到 traces spans 的 span_attributes 和 logs 的 otel_resource_attributes 中

### control.lua

设计意图：fluent-bit 进程的核心控制器（单例模式）。通过 fork_loop 实现非阻塞状态监控循环，根据 g_update_state_flag 和当前状态决定 start/stop/restart 操作。start 操作包含配置生成、fluent-bit 进程启动、PID 获取、SSL key FIFO 写入、内存监控脚本启动的完整序列。

关键函数：
- `monitor()` (L44): 无限循环(200ms sleep)，读取 g_update_state_flag 触发状态更新，执行当前状态对应的操作
- `set_state_flag()` (L61): 设置全局更新标记，被所有属性变更回调调用
- `is_service_alive(service_name, pid_path)` (L80): 通过 PID 文件→/proc/{pid}/cmdline 路径双重校验进程存活
- `start_fluent_bit_service(service_name)` (L118): 执行 fluent-bit 命令行启动→ps+grep+awk 获取 PID 写入文件→写入 SSL key FIFO
- `stop_fluent_bit_service(service_name)` (L151): ps+grep+awk 获取 PID 后 kill -9 强制终止
- `fluent_bit_service_start()` (L192): 完整启动流程 -- 检查已存活则跳过→生成配置→启动服务→启动内存监控
- `fluent_bit_service_stop()` (L213): 完整停止流程 -- 检查未存活则跳过→停止服务→停止内存监控
- `fluent_bit_service_restart()` (L228): 先 stop 再 start，完成后状态恢复为 START
- `update_fluent_bit_state()` (L259): 根据 ObservabilityService.Enabled 和 Receiver.Enabled 决定状态 -- 任一禁用则 STOP，启用则从 STOP→START 或 START→RESTART，并同步 Dashboard Enabled 属性

状态机模型（L24-L26 定义，L45-L58 循环执行）：
```
STOP  --(启用且当前STOP)--> START --(启用且当前START)--> RESTART --(执行后)--> START
  ^                                                                              |
  └──────────────── (任一禁用) ──────────────────────────────────────────────────┘
```

### submit_test.lua

设计意图：提供接收端连通性测试能力。通过 worker 协程在独立 Lua VM 中执行 OTLP gRPC 测试报文（trace + log），限制最大 10 个并发请求，超时 8 秒。测试前校验 observability 和 receiver 均启用且地址非空。

关键函数：
- `ctor(db, module_name)` (L47): curl 全局初始化 + 存储 DB 引用和模块名
- `test_submit_data(object, ctx)` (L95): 从 object.path 提取 receiver_id→校验启用状态→easy_perform_worker 执行→记录操作日志
- `easy_perform_worker()` 内部 (L57): 并发控制（超 10 则 coroutine yield 等待）→worker 创建/启动→轮询等待完成(800*10ms=8s 超时)→获取 g_result→唤醒等待协程

### parse_cfg.h / parse_cfg.cpp

设计意图：解析 `/opt/bmc/conf/observability.json` 中定义的指标元数据配置，构建指标名→Metric 结构体的映射表。每个 Metric 包含 name/description/unit/type 和 attributes 数组（每个属性含 name/description/type/level(Required/Optional)）。运行时所有指标创建和属性赋值均需通过此映射表校验。

### utils.h / utils.cpp

设计意图：提供 OpenTelemetry Lua Bridge 的通用工具层。包括 Lua table 到 C++ AttributeMap 的类型安全转换（支持 int64/double/string_view/bool 四种类型）、OTel SDK 全局初始化（自定义 LogHandler + service.name 环境变量注入）、以及 trace_id/span_id 的 Hex 字符串与字节数组互转。

### custom_log_handler.h

设计意图：将 OpenTelemetry C++ SDK 内部的 GlobalLogHandler 重定向到 syslog（LOG_LOCAL5 设施），格式化为带微秒精度时间戳的标准化日志，防止 OTel SDK 日志丢失或与 BMC 日志体系割裂。

## 4. 数据流

### 4.1 遥测数据采集与上报主流程

```
┌──────────────────────────────────────────────────────────────────────┐
│                        BMC Lua Services                               │
│  (monitor, thermal, network, storage, ...)                           │
│                                                                       │
│  ┌─────────────────────────────────────────────────────────────┐     │
│  │ require 'otel.trace' → get_tracer → start_span → ... → finish│     │
│  │ require 'otel.metrics' → create_counter → add(value, attr)  │     │
│  │ require 'otel.logs' → create_otel_logger → log(sev, body)   │     │
│  └──────────────────────┬──────────────────────────────────────┘     │
└─────────────────────────┼────────────────────────────────────────────┘
                          │ Lua C API
                          ▼
┌──────────────────────────────────────────────────────────────────────┐
│              C++ OpenTelemetry SDK (otel.so)                          │
│                                                                       │
│  ┌──────────────┐  ┌──────────────────┐  ┌─────────────────────┐     │
│  │ l_trace.cpp   │  │ l_metric.cpp      │  │ l_logs.cpp           │     │
│  │ CustomSampler  │  │ MetricDef Validate│  │ trace_id/span_id     │     │
│  │ SpanProcessor  │  │ Enabled Filter    │  │ 关联注入             │     │
│  │ BatchExport    │  │ PeriodicReader    │  │ BatchProcessor       │     │
│  └──────┬────────┘  └────────┬─────────┘  └──────────┬──────────┘     │
│         │                    │                       │                │
│         └────────────────────┼───────────────────────┘                │
│                              │ OTLP gRPC (localhost:44318)            │
└──────────────────────────────┼────────────────────────────────────────┘
                               │
                               ▼
┌──────────────────────────────────────────────────────────────────────┐
│                         fluent-bit                                     │
│                                                                       │
│  ┌─────────────────────────────────────────────────────────────┐     │
│  │ INPUT: opentelemetry plugin (listen 127.0.0.1:44318)         │     │
│  │   buffer_max_size: 1MB, buffer_chunk_size: 256KB              │     │
│  │   mem_buf_limit: 2MB                                          │     │
│  └──────────────────────────┬──────────────────────────────────┘     │
│                             │                                         │
│  ┌──────────────────────────▼──────────────────────────────────┐     │
│  │ PROCESSORS (由 config.lua 注入)                               │     │
│  │   - content_modifier: traces span_attributes ← ServerIdentity │     │
│  │   - content_modifier: logs otel_resource_attributes ← ServerId│     │
│  └──────────────────────────┬──────────────────────────────────┘     │
│                             │                                         │
│  ┌──────────────────────────▼──────────────────────────────────┐     │
│  │ OUTPUT: opentelemetry plugin                                  │     │
│  │   → /v1/traces, /v1/metrics, /v1/logs                        │     │
│  │   → TLS/mTLS (tls.ca_file, tls.crt_file, tls.key_file)       │     │
│  └──────────────────────────┬──────────────────────────────────┘     │
└─────────────────────────────┼────────────────────────────────────────┘
                              │ OTLP gRPC over TLS/mTLS
                              ▼
┌──────────────────────────────────────────────────────────────────────┐
│                    Remote Observability Backend                        │
│              (e.g., otelcol, Grafana, Prometheus, ...)                │
└──────────────────────────────────────────────────────────────────────┘
```

### 4.2 配置变更触发 fluent-bit 热重载流程

```
Dashboard/Redfish Client
  │ SET ObservabilityService.Enabled = true
  ▼
MDB property_changed callback (server.lua:94)
  ├─→ after_change_enabled → 写 DB → 操作日志
  └─→ control:set_state_flag() → g_update_state_flag = true
       │
       ▼
  control:monitor() 循环 (200ms)
       │
       ▼
  update_fluent_bit_state()
       │ Obs.Enabled=true && Receiver.Enabled=true && 当前=STOP
       ▼ state = START
  fluent_bit_service_start()
       ├─→ config:generate() → 拼装 YAML → 安全写入 /data/trust/etc/fluent-bit.yaml
       ├─→ start_fluent_bit_service() → /bin/fluent-bit -c ... &
       ├─→ ps+grep+awk → PID → /dev/shm/observability/fluent-bit.pid
       ├─→ config:write_data_to_fifo() → SSL key 写入 FIFO
       └─→ start_memory_monitor() → fluent_memory_monitor.sh &
```

### 4.3 证书变更触发重载流程

```
CertificateService 证书更新/删除
  │ D-Bus PropertiesChanged / InterfacesRemoved
  ▼
remote_monitor() 回调 (observability_app.lua:73-104)
  │ 路径正则匹配 /bmc/kepler/Managers/.../Certificates/...
  ▼
control:set_state_flag() → g_update_state_flag = true
  │
  ▼
monitor() 循环 → update_fluent_bit_state() → RESTART
  │
  ▼
fluent_bit_service_restart()
  ├─→ stop → kill fluent-bit + 内存监控
  └─→ start → 重新生成配置(含新证书路径) → 启动 fluent-bit
```

## 5. 依赖关系

```
← array            (policy_config 数组查找)
← atomic           (l_metric.cpp 原子初始化标记 isInit)
← chrono           (l_logs.cpp/l_trace.cpp 定时/延迟配置)
← cjson            (submit_test.lua JSON 编码/解析)
← cmath            (l_trace.cpp trace_id_ratio 采样精度)
← common           (utils.h KeyValueIterable 等)
← cstdio           (l_metric.cpp perror, stdio)
← ctime            (custom_log_handler.h 日志时间戳)
← fstream          (l_logs/l_metric/l_trace 调试模式文件输出)
← http             (submit_test.lua HTTP 库)
← iomanip          (custom_log_handler.h 日志格式化)
← iostream         (parse_cfg.cpp 流输出)
← json_api.h       (parse_cfg.cpp JSON 解析)
← lcurl.core       (submit_test.lua curl 全局初始化)
← logging.h        (全局日志宏 custom_log_handler/parse_cfg/utils)
← lua.hpp          (所有 C++ Bridge 模块)
← map              (l_metric.cpp 静态仪器注册表, parse_cfg.h MetricMap)
← mc.class         (所有 Lua 类定义)
← mc.context       (操作日志 initiator 获取)
← mc.initiator     (MDB server/receiver 默认 initiator)
← mc.logging       (Lua 层日志)
← mc.singleton     (control.lua 单例)
← mc.utils         (array_contains, split, table_compare, safe_close_file)
← network.core     (receiver.lua verify_host_addr 地址校验)
← skynet           (服务注册, fork_once, fork_loop, sleep, wait/wakeup)
← utils.core       (vos.system_s, chown_s, chmod_s, mkdir, is_file, stat, getcwd)
← utils.file       (check_realpath_before_open_s, open_s, move_file_s)
← utils.vos        (vos_check_incorrect_char, popen_s)
← messages.base    (PropertyValueFormatError, PropertyValueNotInList, InternalError, ServiceDisabled)
← messages.custom  (receiver.lua InvalidServerAddress)
← worker.core      (submit_test.lua 独立 Lua VM 执行 gRPC 测试)
← opentelemetry.*  (C++ SDK: trace/metrics/logs providers/exporters/samplers/processors)
← fluent-bit       (外部二进制: OTLP 数据管道)
```

### 下游消费者

- **dashboard**: 通过 MDB/D-Bus 接口读取和设置 ObservabilityService/Receivers/Traces/Metrics/Logs 配置
- **所有 BMC 业务组件** (monitor, thermal, network, storage, persistence, rpc 等): 通过 `require 'otel.trace'` / `require 'otel.metrics'` / `require 'otel.logs'` 上报 telemetry 数据
- **CertificateService**: 作为上游依赖，observability 订阅其证书变更通知和私钥导出

### 外部二进制依赖

- **fluent-bit** (`/bin/fluent-bit`): OTLP 数据收集和转发代理，由 control.lua 管理生命周期
- **fluent_memory_monitor.sh** (`/opt/bmc/script/fluent_memory_monitor.sh`): fluent-bit 内存监控脚本，由 control.lua 启停

## 6. 配置项

### ObservabilityService 配置

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| ObservabilityService.Enabled | false | boolean | 全局可观测性主开关，关闭时 fluent-bit 停止运行 |
| ObservabilityService.TLSMode | "TLS" | string | TLS 模式："TLS" 单向认证 / "mTLS" 双向认证 |
| ObservabilityService.ServerIdentity | "BoardSN" | string | 主机标识策略："BoardSN" 主板序列号 / "ProductAssetTag" 资产标签 / "HostName" 主机名 |

### Receiver 配置

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| Receivers.ReceiverId | (auto) | U8 | 接收端 ID，主键 |
| Receivers.Enabled | false | boolean | 接收端使能开关，与 ObservabilityService.Enabled 逻辑与决定 fluent-bit 状态 |
| Receivers.Address | "" | string | 接收端地址(IP 或域名)，长度≤255，不允许特殊字符 |
| Receivers.Port | 0 | U16 | 接收端端口号 |
| Receivers.Protocol | "OtlpHttp" | string | 接收端协议 |

### Traces 策略配置

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| Traces.SupportedSamplingRate | [0.1, 0.05, 0.01, 0.005, 0.001, 0] | array | 支持的采样率列表(只读) |
| Traces.SamplingRate | — | float64 | 采样率，取值范围见 SupportedSamplingRate |
| Traces.SamplingPolicy | — | string | 采样策略："Fixed" 固定 / "Adaptive" 自适应 |
| Traces.SamplingLevel | — | string | 采样级别："System" 系统级 / "Component" 组件级 / "Function" 函数级 |
| Traces.ExportIntervalSeconds | — | U32 | 导出间隔，范围 10~30 秒 |

### Metrics 策略配置

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| Metrics.SupportedMetrics | (14项) | array | 支持的指标名列表(只读)，总内存<1800MB 时自动移除两项 |
| Metrics.ActivatedMetrics | — | array(string) | 已激活的指标列表(CSV 逗号分隔) |
| Metrics.ExportIntervalSeconds | — | U32 | 导出间隔，范围 30~3600 秒 |

预定义指标集（14 项）：
`bmc.hw.chip.io`, `bmc.hw.chip.accessor`, `bmc.hw.chip.scanner`, `bmc.mc.flash.io`, `bmc.rpc.client.request`, `bmc.persistence.server.request`, `bmc.persistence.flash.io`, `bmc.broadcast.producer.send`, `bmc.system.uptime`, `bmc.system.cpu.usage`, `bmc.system.memory.usage`, `bmc.process.cpu.usage`, `bmc.process.memory.usage`, `bmc.system.flash.io`, `bmc.system.flash.lifeleft`

### Logs 策略配置

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| Logs.Enabled | — | boolean | 日志采集使能开关，值 "true"/"false" |
| Logs.ExportIntervalSeconds | — | U32 | 导出间隔，范围 10~30 秒 |

### fluent-bit 内部配置 (固定)

| 配置项 | 值 | 说明 |
|--------|------|------|
| FLUENT_BIT_LISTEN_ADDRESS | 127.0.0.1 | OTLP 输入监听地址 |
| FLUENT_BIT_LISTEN_PORT | 44318 | OTLP 输入监听端口 |
| FLUENT_BIT_CFG_PATH | /data/trust/etc/fluent-bit.yaml | fluent-bit 配置文件路径 |
| FLUENT_BIT_PID_FILE_PATH | /dev/shm/observability/fluent-bit.pid | PID 文件路径 |
| TLS_CA_FILE_PATH | /dev/shm/ca-bundle.crt | CA 证书路径 |
| SSL_KEY_FILE_PATH | /data/trust/observability/client.key | 客户端私钥 FIFO 路径 |
| MEMORY_MONITOR_SCRIPT | /opt/bmc/script/fluent_memory_monitor.sh | 内存监控脚本路径 |
| COMM_USER_UID / COMM_USER_GID | 101 | fluent-bit 运行用户 |

### 指标定义文件

`/opt/bmc/conf/observability.json`: 定义所有可用的 metrics 仪器名称、类型(Counter/UpDownCounter/Histogram/Gauge/ObservableCounter/ObservableUpDownCounter/ObservableGauge)、unit、description 以及 attributes(含 Required/Optional 级别)。运行时由 `parseMetrics()` 解析，所有仪器创建和属性赋值必须通过此文件校验。

## 7. 已实现创新点

### [PATENT:custom-sampler-force-cache]
**CustomSampler 强制采样缓存去重机制**

实现了自定义 OpenTelemetry Sampler，支持三种采样控制维度：
1. `force_sample` (otel.dynamic.ratio=1.0): 当 span 标记 force_sample=true 时执行强制采样，内建 5 分钟缓存窗口去重（按 span_name 分片），避免同一类异常 span 高频强制采样导致数据风暴
2. `dynamic_ratio` (otel.dynamic.ratio): 调用方指定的动态采样比例，用于运行时自适应调整
3. `specified_ratio` (otel.specified.ratio): 全局配置的采样比例

采样决策链路：父 Span 采样结果优先（ParentBased + AlwaysOff），DROP 时检查 force_sample 强制开启，对 Server/Consumer 类型 Span 使用 ratio sampler 兜底。Ratio sampler 采用 LRU 缓存（MAX_CACHE_SIZE=15）避免重复创建 sampler 实例。见 `l_trace.cpp:78-168`。

### [PATENT:metric-def-json-validation]
**JSON 驱动的指标元数据定义与运行时校验**

摒弃硬编码指标定义，将所有可观测指标的名称、类型、单位、描述、属性通过 `/opt/bmc/conf/observability.json` 外部化定义。运行时创建仪器时，`validate_name()` 强制执行完整校验链：
- 名称必须以字母开头，长度 1-255，仅允许字母数字和 `-`/`_`/`.`/`/`
- 必须存在于 JSON 定义中且类型匹配
- 属性赋值时检查必选(Required)属性是否缺失、是否有未定义属性
- unit 长度≤63，仅允许 ASCII 字符

见 `l_metric.cpp:496-537` 及 `parse_cfg.cpp:117-137`。

### [PATENT:enabled-metrics-early-filter]
**激活指标集合的早期过滤优化**

通过 `set_enabled_metrics()` 接收 Dashboard 配置的激活指标白名单，存储于线程安全的 `enabledMetrics` 集合中。在 `l_counter_add`/`l_updowncounter_add`/`l_histogram_record`/`l_gauge_record` 等数据写入路径的**最开头**进行 O(1) 集合查找（`enabledMetrics.count()`），未激活的指标直接跳过后续的 attribute 校验、类型转换和 SDK 调用，避免无效计算和内存分配。见 `l_metric.cpp:464-493, 730-735`。

### [PATENT:memory-adaptive-metric-pruning]
**系统内存自适应的指标集动态裁剪**

在 policy_config 初始化时通过 `/proc/meminfo` 探测系统总内存。当总内存低于 1800MB 门限时，自动从 SUPPORTED_METRICS 列表中移除 `bmc.rpc.client.request` 和 `bmc.broadcast.producer.send` 两个高频指标，防止低内存环境下 metrics 采集加剧内存压力。见 `policy_config.lua:52-69`。

### [PATENT:tls-key-fifo-non-persistent]
**基于命名管道的 TLS 私钥无盘传递**

mTLS 双向认证场景下，BMC 私钥从 CertificateService 通过 FIFO 管道导出，observability 读取后写入独立的 FIFO 管道供 fluent-bit 使用。整个流程中私钥明文**不落盘**（FIFO 为内核管道，无磁盘后备存储），fluent-bit 读取后管道自动清空。密钥导出包含 5 次重试（每次 500ms）和 10 次 FIFO 就绪轮询（每次 100ms）的超时保护。见 `config.lua:139-216, 256-277`。

### [PATENT:fluent-bit-self-managed-lifecycle]
**fluent-bit 自管理生命周期与内存守护**

摒弃 systemd 对 fluent-bit 的控制（v1.90.35 起），改为由 control.lua 通过 fork_loop 实现完全自主的状态监控循环。核心特性：
- PID 文件 + `/proc/{pid}/cmdline` 双重进程存活校验
- 状态机驱动的 start/stop/restart 原子操作
- 配置变更、证书变更、主机标识变更通过 `set_state_flag()` 异步触发状态重评估
- 独立内存监控脚本 `fluent_memory_monitor.sh` 守护 fluent-bit 进程内存，超阈值自动重启
- 重启流程为先 stop（含监控脚本）后 start（含重新生成配置），保证配置一致性

见 `control.lua:44-58, 80-114, 192-243`。

### [PATENT:config-safe-atomic-write]
**fluent-bit 配置的原子安全写入**

配置文件更新采用"写临时文件→删除旧文件→move"的原子操作模式，避免直接覆写导致写入中途崩溃时 fluent-bit 读到残缺配置。写入前通过 `check_realpath_before_open_s` 进行路径安全校验，写入后设置 440 权限和 comm_user 属主。见 `config.lua:58-105`。

### [PATENT:log-trace-correlation]
**日志与 Trace 的自动关联注入**

在 `l_logs.cpp` 的 `LuaOtelLogger::Log()` 方法中，自动识别 attributes 中的特殊 key（`trace_id`、`span_id`、`trace_flags`），将其从普通 attribute 中剥离并通过 `SetTraceId`/`SetSpanId`/`SetTraceFlags` 注入到 LogRecord 的标准字段，实现日志与分布式追踪的自动关联，无需调用方额外处理。见 `l_logs.cpp:135-159`。

## 8. 设计局限与改进方向

### 当前局限

1. **fluent-bit 单点瓶颈**：所有 telemetry 数据通过单一 fluent-bit 实例（localhost:44318）转发，fluent-bit 自身成为吞吐量瓶颈和单点故障点。当 BMC 组件密集上报时，buffer_max_size(1MB) 和 mem_buf_limit(2MB) 可能导致数据丢弃。

2. **TracerProvider 初始化时机非确定性**：`l_trace.cpp:442-446` 中 `get_tracer` 在 provider 未初始化时会隐式调用 `init_tracer_provider()`，使用缓存默认配置。如果调用方预期特定配置，此行为可能产生意外的导出间隔和批次大小。

3. **强制采样缓存仅基于 span_name**：`force_sample_map_cache` 的 5 分钟去重仅按 span_name 分片（见 `l_trace.cpp:531-533`），同一 span_name 的不同 trace 可能被错误去重。应结合更多维度（如 caller、error code）进行去重判断。

4. **fluent-bit 重启期间数据丢失**：fluent-bit stop→start 期间（包括 kill -9 的信号窗口和进程重启动时间），OTel SDK 的 BatchSpanProcessor/BatchLogRecordProcessor 队列中的数据可能丢失，SDK 层面缺少重试或落盘缓冲机制。

5. **Receiver 仅支持接收端 ID=0**：`get_persistence_config(0)` 在 `config.lua:109` 硬编码 receiver_id=0 生成配置，`update_fluent_bit_state` 同样仅检查 ReceiverId=0 的启用状态。多接收端冗余上报尚未完整支持。

6. **指标属性校验的高开销**：`validate_attribute()` 在每次指标数据写入时遍历 Required 属性集合做 O(n*m) 校验（见 `l_metric.cpp:696-723`），高频调用路径上存在优化空间。

7. **otel SDK 日志受编译宏控制**：`custom_log_handler.h` 仅在非 DT(开发者测试) 构建时生效，导致调试环境下 OTel SDK 日志行为与生产环境不一致（DT 模式使用 OStream exporter 输出到文件而非 gRPC）。

### 改进方向

1. **引入 fluent-bit 多实例或 HA 模式**：支持多 Receiver 配置对应多 fluent-bit 输出管道，或引入 fluent-bit 的 HA/load-balance 部署拓扑，提高吞吐和容错能力。

2. **增加 OTel SDK 层面的本地缓冲降级**：在 BMC 侧增加 file exporter 作为 fallback，当 fluent-bit 不可达时自动切换为本地文件缓冲，fluent-bit 恢复后回放。

3. **改进 CustomSampler 缓存键粒度**：将 force_sample_map_cache 的 key 从 span_name 扩展为复合键（span_name + error_code + caller_service），提高去重精度。

4. **Receiver 多路冗余上报**：完善多 Receiver ID 的并发上报支持，允许同一份 telemetry 数据向多个后端同时发送。

5. **指标校验结果缓存**：为 `validate_attribute()` 的结果增加 per-instrument 缓存，避免重复遍历 Required 属性表。

6. **启动阶段 provider 初始化保证**：将 provider 初始化从懒加载改为 observability init 阶段的显式同步初始化，配置变更时通过 deinit/reinit 循环确保一致性。

7. **统一 DT/生产环境的 OTel 日志行为**：移除编译宏条件分支，统一采用 custom_log_handler 输出到 syslog，避免环境差异导致的调试困难。
