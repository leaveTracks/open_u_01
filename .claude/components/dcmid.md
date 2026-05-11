---
component: dcmid
layer: mds_framework
category: [service, ipmi, protocol]
deps: [dcmid.client, dcmid.errors, dcmid.ipmi.ipmi, dcmid.service, interface.ipmi.dcmid_service_ipmi, ipmi, ipmi.types, mc.class, mc.context, mc.initiator]
consumed_by: [ipmi]
primary_lang: [lua]
---

# dcmid — 提供符合 DCMI 规范的 IPMI 命令执行服务

## 1. 职责概述

dcmid 是 openUBMC 中实现 DCMI（Data Center Manageability Interface）规范的 IPMI 服务组件，作为 skynet 服务运行，通过 D-Bus 与系统内其他服务交互，对外暴露标准 DCMI IPMI 命令。

核心职责：
- **DCMI 命令实现**: 实现 DCMI 规范定义的 4 个必需命令 —— GetDcmiCapabilitiesInfo（能力查询）、GetAssetTag（资产标签读取）、SetAssetTag（资产标签写入）、GetThermalLimit（热限制查询），均遵循 netfn=0x2C。
- **外部服务编排**: 通过 D-Bus 调用 MDB、FRU 数据服务、IPMI 通道配置服务，获取并操作底层硬件信息。
- **错误码映射**: 将内部 DCMI 业务错误码统一映射为 IPMI 标准 Completion Code，确保协议合规。
- **操作审计**: 对资产标签修改操作记录审计日志，包含操作来源和用户身份信息。
- **协议版本兼容**: 兼容 DCMI 1.0/1.1 和 1.5+ 的实体 ID 定义。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| dcmid | 导出 | Lua Module | 见 E:/openUBMC2/dcmid/src/lualib/dcmid_app.lua |
| dcmi_err | 导出 | Lua Module | 见 E:/openUBMC2/dcmid/src/lualib/dcmi_error.lua |
| singleton(dcmi_manager) | 导出 | Lua Module | 见 E:/openUBMC2/dcmid/src/lualib/service/dcmi_manager.lua |
| singleton(dcmid_service_ipmi) | 导出 | Lua Module | 见 E:/openUBMC2/dcmid/src/lualib/interface/ipmi/dcmid_service_ipmi.lua |

## 3. 内部模块

E:\openUBMC2\dcmid\src\lualib\
    ├── dcmid_app.lua  # 应用入口层：继承 service，注册 DCMI IPMI 命令
    └── dcmi_error.lua  # 错误码映射层：DCMI 内部码 → IPMI Completion Code

E:\openUBMC2\dcmid\src\lualib\interface\ipmi\
    └── dcmid_service_ipmi.lua  # IPMI 协议适配层：请求解析与响应组包

E:\openUBMC2\dcmid\src\lualib\service\
    └── dcmi_manager.lua  # 业务逻辑层：DCMI 命令的实际数据操作

E:\openUBMC2\dcmid\src\service\
    └── main.lua  # 进程入口：skynet 服务注册与启动


### dcmid_app.lua
- `dcmid:ctor()` :24 —— 基础构造函数。
- `dcmid:init()` :28 —— 调用父类初始化，创建 dcmid_service_ipmi 实例并注册 DCMI IPMI 命令。
- `dcmid:register_ipmi_methods()` :34 —— 将 4 个 DCMI 命令绑定到对应处理函数，完成命令路由注册。
- *设计意图：将自动生成的 service 基类（D-Bus/ IPMI 基础设施）与手写的 IPMI 适配层连接，实现命令的端到端注册。*

### dcmi_error.lua
- `dcmi_err.ipmi_error_map(err)` :41 —— 根据内部错误码（ERR_INVALID_FIELD 等）查找对应的 IPMI 标准异常对象，通过 `error()` 抛出中断命令处理。
- *设计意图：集中管理 DCMI 业务错误码到 IPMI Completion Code 的映射，避免在 manager 层散落 IPMI 错误对象构造。*

### main.lua
- `CMD.exit()` :23 —— skynet 服务退出回调，输出退出日志。
- *设计意图：标准 skynet 服务入口，启动 sd_bus、注册 `"dcmid"` 服务名、创建 dcmid_app 实例。*

### dcmi_manager.lua
- `dcmi_manager:ctor(bus)` :23 —— 保存 D-Bus 总线引用。
- `dcmi_manager:op_log(ctx, module_name, msg)` :28 —— 从上下文提取通道类型/客户端 IP 和用户名，构造带来源标识的审计日志。
- `dcmi_manager:check_lan2_exists()` :42 —— 通过 client 查询 ChannelNumberMapping 接口，检查 LAN2 D-Bus 对象是否存在。
- `dcmi_manager:get_capabilities_data(req)` :52 —— 按 Selector 返回 DCMI 能力位图：Selector=1 返回 SEL Logging + 可选 LAN2；Selector=4 返回管理可访问性属性（含通道外部可达性）；Selector 2/3/5 返回不支持。
- `dcmi_manager:get_asset_tag_fru_details()` :92 —— 通过 MDB GetPath 方法定位 FruId=0 的 FRU 对象路径和服务名。
- `dcmi_manager:get_asset_tag_data(req)` :113 —— 校验 Offset(0-47) 和 ReadLength(1-16) 边界，从 FRU 读取 AssetTag 并按偏移截取子串返回。
- `dcmi_manager:set_asset_tag_data(req, ctx)` :155 —— 多重校验（长度一致性、无 NULL 字节、无控制字符、Offset 越界检查、连写校验），通过后拼接新数据写入 FRU。
- `dcmi_manager:get_thermal_limit_data(req)` :254 —— 校验 EntityID（仅接受 0x37 / 0x40），返回硬编码的异常动作和温度限制参数。
- *设计意图：核心业务逻辑层，通过 `dcmid.client` 与 D-Bus 外部服务交互，不处理 IPMI 协议封包/解包。SetAssetTag 采用严格输入校验防止非法数据写入 FRU。*

### dcmid_service_ipmi.lua
- `dcmid_service_ipmi:ctor(bus)` :10 —— 创建 dcmi_manager 业务委托对象。
- `dcmid_service_ipmi:get_dcmi_capabilities_info(req, ctx)` :14 —— 调用 manager 获取参数数据，填充版本号 0x0501。
- `dcmid_service_ipmi:get_asset_tag(req, ctx)` :23 —— 调用 manager 获取分片数据和总长度，构建响应。
- `dcmid_service_ipmi:set_asset_tag(req, ctx)` :32 —— 调用 manager 执行写入，返回写入后总长度。
- `dcmid_service_ipmi:get_thermal_limit(req, ctx)` :40 —— 调用 manager 获取 4 字节原始数据，按 ExceptionAction/TempLimit/ExceptionTime（小端序 U16）拆解。
- *设计意图：IPMI 协议适配层，将 manager 返回的裸业务数据按 IPMI 消息格式组装响应包，manager 层抛出的错误在此透传。*

## 4. 数据流

```
IPMI 客户端 → IPMI 框架(ipmi) → dcmid_app(回调分发) → dcmid_service_ipmi(协议适配)
  → dcmi_manager(业务逻辑) → D-Bus 调用 ──→ MDB 服务(FRU 定位)
                                        ──→ FRU 数据服务(AssetTag 读写)
                                        ──→ IPMI 通道服务(LAN2 检查)
  ← dcmid_service_ipmi(组装 IPMI Response) ← IPMI 框架 ← IPMI 客户端
```

**错误路径**: dcmi_manager 中校验失败或 D-Bus 调用失败时，通过 `dcmi_err.ipmi_error_map()` 映射为 IPMI Completion Code 并以 `error()` 抛出，由 IPMI 框架捕获并返回非零 CC 的响应。

## 5. 依赖关系

Lua 模块依赖：
```
← dcmid.client       —— 自动生成的 D-Bus 客户端（Product / ThresholdSensor / ChannelNumberMapping）
← dcmid.errors       —— 自动生成的错误码定义
← dcmid.ipmi.ipmi    —— 自动生成的 IPMI 命令元数据（netfn/cmd/privilege/编解码）
← dcmid.service      —— 自动生成的服务基类（D-Bus 注册、IPMI 命令注册/注销）
← interface.ipmi.dcmid_service_ipmi —— IPMI 协议适配层
← ipmi / ipmi.types  —— IPMI 框架与类型定义
← mc.class / mc.context / mc.initiator / mc.logging / mc.singleton —— 框架基础设施
← messages.base / messages.custom —— 消息与错误定义
← skynet / skynet.manager —— 并发框架
```

外部 D-Bus 接口依赖：
```
← bmc.kepler.Systems.FruData.Product        —— FRU 产品信息（AssetTag 属性）
← bmc.kepler.Systems.ThresholdSensor        —— 温度阈值传感器（已声明，当前未实际调用）
← bmc.kepler.IpmiService.ChannelNumberMapping —— 通道号映射
← bmc.kepler.Mdb                            —— MDB 路径查询（GetPath）
```

下游消费者：**IPMI 框架（ipmi 组件）**。dcmid 通过 `ipmi.register_ipmi_cmd` 注册处理器，外部 IPMI 客户端发来的 DCMI 命令（netfn=0x2C）由 IPMI 框架路由到 dcmid。

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| config:set_start | "dcmid/service/main" | string | skynet 启动入口文件 |
| config:include_app | "dcmid" | string | 包含的 app 配置段名 |

dcmid 无自定义业务配置项，所有参数硬编码：DCMI 规范版本 0x0501、资产标签最大 48 字节、单次读写最大 16 字节。

## 7. 已实现创新点

- **DCMI 版本兼容**: `get_thermal_limit_data` 同时接受旧版 EntityID=0x37 和新版 EntityID=0x40，保障新旧管理软件兼容。
- **资产标签分片读写**: 按 DCMI 规范的 Offset + Length 语义逐块操作，SetAssetTag 实现"连写校验"（Offset 须 <= 当前标签长度），防止产生数据空洞，上限 48 字节与 FRU Product Info Area 对齐。
- **操作审计**: `op_log` 解析 IPMI 会话信息（通道/客户端 IP/用户名），为资产标签修改生成可追溯日志。
- **通道感知能力上报**: `get_capabilities_data` 在 Selector=1/4 时动态检测 LAN2 是否存在，按实际硬件拓扑返回能力位图，而非静态配置。

## 8. 设计局限与改进方向

- **能力查询覆盖不全**: Selector=2（强制性平台属性）、Selector=3（可选平台属性）、Selector=5（增强电源统计）均返回不支持，需扩展以覆盖更多 DCMI 管理面。
- **热限制参数硬编码**: `temp_limit` 固定为 0x00、`exception_time` 固定为 0，未从实际传感器读取，应通过 ThresholdSensor 接口获取平台真实热限制。
- **资产标签校验偏严**: 禁止 NULL 字节和控制字符保证了 D-Bus 字符串安全，但可能与部分 OEM 工具的填充习惯冲突。
- **无运行时配置能力**: 标签长度上限、读写块大小、兼容实体 ID 均为硬编码，无法运行时调整。
- **集成测试为空**: `test/integration/test_dcmid.lua` 仅有框架，无实际用例。
