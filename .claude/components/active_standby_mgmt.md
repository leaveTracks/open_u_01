---
component: active_standby_mgmt
layer: mds_framework
category: 业务组件
deps: [active_standby_mgmt.json_types.Accessor, active_standby_mgmt.service, mc.class, mc.cnc.client, mc.cnc.server, mc.context, mc.logging, mc.mdb.micro_component.debug, mc.mdb.micro_component.reboot, mc.mdb.object_manage]
consumed_by: [外部管理面(Redfish/CLI/IPMI), 对端BMC节点(CNC远程调用)]
primary_lang: [lua]
---

# active_standby_mgmt -- BMC节点主备管理

## 1. 职责概述

`active_standby_mgmt` 是 openUBMC 中负责框式/多节点 BMC 主备切换管理的业务组件。它维护当前 BMC 节点的主备角色（Active/Standby），通过硬件信号(CPLD寄存器)驱动主备状态检测、心跳维持和主备倒换，并通过 CNC 跨节点通信协议访问远端 BMC 的健康状态和抑制状态，确保在本地节点故障或满足策略条件时安全、可靠地完成主备仲裁与切换，防止出现双主或双备的异常状态。

核心功能包括：
- 基于硬件信号的主备状态持续检测（多阶段状态机）
- 软心跳喂狗机制，维持与对端节点的存活感知
- 对外提供 `SwitchStatus` RPC 接口，支持外部管理面主动触发主备倒换
- 可配置的切换规则引擎，支持主动触发条件和禁止条件两类策略
- 跨BMC的CNC远程过程调用，查询远端节点的健康状态和倒换抑制状态
- 升主/降备时的硬件写保护序列控制，确保寄存器操作的安全性
- 首次启动时的双主/双备检测抑制，平滑重启(reboot)时的主动降备

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| Local | 提供 | MDB/D-Bus | ActiveStandbyLocal 资源接口，含属性 Id/ActiveAllowed/StandbyAllowed 和 RPC 方法 SwitchStatus |
| Status | 提供 | MDB/D-Bus | ActiveStandbyLocal 的 Status 子接口，暴露 ActiveStatus(主备状态) 和 CommunicationStatus(通信状态) |
| Remote | 提供 | MDB/D-Bus | ActiveStandbyRemote 资源接口，含标识属性 Id |
| Status | 提供 | MDB/D-Bus | ActiveStandbyRemote 的 Status 子接口，暴露对端 ActiveStatus 和 CommunicationStatus |
| SwitchRule | 提供 | MDB/D-Bus | SwitchRule 资源接口，含 RuleType/Threshold/Reading/Operator/Direction/Enabled/Description 属性 |
| mgmt | 导出 | Lua Module | 核心业务类，见 `src/lualib/active_standby_manager.lua`，封装心跳、状态检测、倒换逻辑 |
| active_standby_mgmt | 导出 | Lua Module | 服务入口类，见 `src/lualib/active_standby_mgmt_app.lua`，负责对象注册、RPC挂载、重启回调 |
| module | 导出 | Lua Module | 通用工具函数，见 `src/lualib/common.lua`，提供安全的属性读写和比较运算符 |
| const | 导出 | Lua Module | 常量定义，见 `src/lualib/constants.lua`，包含所有状态码、错误码、阈值 |
| module | 导出 | Lua Module | 本端 BMC 对象，见 `src/lualib/objects/local.lua`，管理本端通信地址和 CNC 服务端生命周期 |
| mgmt | 导出 | Lua Module | 对象管理器，见 `src/lualib/objects/manager.lua`，统一管理 Local/Remote/SwitchRule/Service 对象的注册 |
| module | 导出 | Lua Module | 远端 BMC 对象，见 `src/lualib/objects/remote.lua`，管理远端通信地址和 CNC 客户端生命周期 |
| object | 导出 | Lua Module | 切换规则对象，见 `src/lualib/objects/switch_rule.lua`，监控条件值并触发倒换信号 |

**RPC 方法详述：** `SwitchStatus(Status: U8)` -- 外部管理面调用的主备倒换接口。Status 参数：`0`=降备(Standby)，`1`=升主(Active)。方法内部执行完整的倒换条件检查，检查通过后设置倒换请求标志，由 failover 任务异步执行实际的硬件信号写入。

**CNC 远程方法（供对端 BMC 访问本端）：**
- `get_basic_status` -- 返回本端的硬件主备状态(ActiveRead)、健康状态(HealthStatus)、心跳状态(heartbeat_status)
- `get_failover_restraint` -- 返回本端是否处于升主后的15秒倒换抑制期

## 3. 内部模块

```
src/
├── service/
│   └── main.lua                      # 服务入口(Skynet)
├── lualib/
│   ├── active_standby_mgmt_app.lua   # 服务初始化 / 对象注册 / RPC挂载 / 重启回调
│   ├── active_standby_manager.lua    # 核心业务: 心跳 / 状态检测 / 倒换条件 / CNC通信
│   ├── common.lua                    # 安全属性读写 / 比较运算符(6种)
│   ├── constants.lua                 # 常量定义: 状态码 / 错误码 / 阈值 / 枚举
│   └── objects/
│       ├── manager.lua               # 对象生命周期管理 / 注册分发 / 信号协调
│       ├── local.lua                 # 本端BMC对象: 地址端口 / 属性变更监听
│       ├── remote.lua                # 远端BMC对象: 地址端口 / CNC客户端重建
│       └── switch_rule.lua           # 切换规则对象: 条件监测 / 倒换信号触发
└── gen/
    ├── active_standby_mgmt/
    │   ├── service.lua               # 自动生成的 MDB 服务基类
    │   ├── client.lua                # 自动生成的 D-Bus 客户端
    │   └── json_types/               # 接口类型定义 (Local/Remote/Status/SwitchRule/Accessor)
    └── class/
        ├── model.lua                 # 模型注册和 RPC 方法绑定
        └── types/                    # 类属性校验定义
```

### active_standby_manager.lua

组件核心，承载主备管理的全部业务逻辑。采用 `mgmt` 类单例模式，通过 `class()` 创建，由构造函数接收对象管理器(`obj_mgmt`)和信号集(`sigs`)。

**设计意图：** 将主备检测、心跳维持、倒换决策三者编排为一个协调的状态机闭环。心跳任务保证本端 BMC 的存活信号持续可见；状态检测任务以固定间隔轮询硬件信号，驱动四阶段状态机流转（等待插稳、检测主备、已为主、已为备）；failover 任务以 1 秒周期轮询倒换请求标志，在检测到请求后执行完整的本端+远端条件检查和硬件寄存器写入。三个异步任务通过 `skynet.fork_once` 在 `initialize()` 时并行启动，通过对象属性（`failover_info`）和信号（`sigs.failover`）进行协调。

CNC 通信模块采用模板方法模式：`remote_methods` 表为每个远程方法定义了默认值模板和响应解包回调，`get_all_remote_props` 遍历远端列表统一获取属性，失败时回退到模板默认值，保证鲁棒性。服务端回调使用 method 参数分发模式，在一个回调函数中根据 `method` 参数路由到不同处理逻辑，避免多次注册回调。

远端健康检查采用责任链模式（`remote_check_handlers`）：`base_state_check` 和 `restraint_state_check` 依次执行，任一检查失败立即返回错误码，全部通过返回 `FAILOVER_CHECK_SUCCESS`。每个处理器职责单一，便于扩展新的检查项。

升主操作 `set_standby_to_active` 不仅写入硬件寄存器，还在写入后以 200ms 间隔轮询读取硬件信号最多 1 秒，验证升主是否实际生效，形成闭环确认机制。

### active_standby_mgmt_app.lua

服务应用入口，继承自自动生成的 `active_standby_mgmt.service`（MDB 服务基类）。

**设计意图：** 作为胶水层连接 MDB 框架与业务逻辑。`init()` 中按顺序完成：(1) 调用父类初始化获取 D-Bus bus；(2) 创建信号集（`start`/`failover`/`restart_service`/`restart_client`）；(3) 实例化对象管理器和业务管理器；(4) 注册 MDB 对象添加回调(`on_add_object`)，根据对象类型分发到 `register_as_local/remote/switch_rule/service`；(5) 挂载 RPC 方法 `ImplActiveStandbyLocalLocalSwitchStatus`；(6) 注册平滑重启回调(`reboot.on_prepare` 时主动降备，`reboot.on_action` 执行重启动作，`reboot.on_cancel` 取消)；(7) 注册 `debug.on_dump` 一键诊断信息收集回调。

### common.lua

公共工具模块，提供带 `pcall` 保护的安全属性读写和比较运算。

**设计意图：** `pcall_read`/`pcall_write` 封装了 `pcall` 保护调用，防止因访问未就绪的硬件寄存器对象导致 Lua 异常传播。二者均返回安全值（读失败返回 `nil`，写失败返回 `false`），上层调用方可据此判断操作是否成功。`compare` 函数用查找表实现 6 种运算符（<, <=, >, >=, ==, ~=），将操作符 ID 映射到闭包，避免 if-elseif 链，供 `switch_rule` 对象使用。

### constants.lua

集中管理所有常量定义，不依赖任何其他模块。

**设计意图：** 将时间单位、状态枚举、错误码、切换规则类型等分散常量收敛到单一定义点。时间相关常量（`SKYNET_ONE_SECOND=100`、`TICK_ONE_SECOND=1000`）明确区分 skynet 时间单位和硬件 tick 毫秒单位。错误码采用分段设计（0 成功，2-8 硬件/网络异常，13 心跳异常，32-33 业务层异常），保证各检查器返回码不冲突。

### main.lua

Skynet 服务入口，仅约 30 行。

**设计意图：** 在 `skynet.start` 回调中依次注册为 `'active_standby'` 服务名、启动 `sd_bus`（D-Bus 系统总线适配）、通过 `pcall` 安全创建应用实例。`CMD.exit` 仅打印日志，实际退出由 Skynet 框架管理。采用最简入口模式，所有复杂度下沉到 `active_standby_mgmt_app` 中。

### objects/local.lua

本端 BMC 节点对象，维护本端通信标识和 CNC 服务端生命周期。

**设计意图：** 监听 `Address` 和 `Port` 属性变更，一旦发生变化即重新构建 `service_addr`（格式 `tcp://ipv4:<Address>:<Port>:1`）并发射 `restart_service` 信号，由 `active_standby_manager` 响应重建 CNC 服务端。`heartbeat_status` 字段由心跳任务直接维护，避免频繁通过 MDB 读写开销。

### objects/manager.lua

对象注册管理器，作为 `ActiveStandbyLocal`、`ActiveStandbyRemote`、`SwitchRule`、`ActiveStandbyService` 四类对象的统一注册入口。

**设计意图：** 维护 `as_local`（单例）、`as_remote_list`（多实例 map）、`switch_rule_list`（多实例 map）、`as_service`（单例）四份对象注册表。`check_register_status` 在 `as_local` 和 `as_service` 都已注册时发射 `start` 信号，作为所有异步任务的启动同步点。`register_switch_rule` 在注册前执行合法性校验（RuleType/Operator/Direction 的值域检查），非法对象拒绝注册并记录错误日志，防止配置错误传播到运行态。

### objects/remote.lua

远端 BMC 节点对象，维护远端通信标识和 CNC 客户端生命周期。

**设计意图：** 与本端对象对称设计，但 `service_addr` 格式为 `tcp://peer:ipv4:<Address>:<Port>:1`（`peer` 前缀区分客户端模式），属性变更时发射 `restart_client` 信号并携带 `object_name` 参数，由 `active_standby_manager` 响应重建对应的 CNC 客户端。`mdb_obj.CommunicationStatus` 由 CNC 调用结果动态更新，反映与远端节点的通信状态。

### objects/switch_rule.lua

切换规则对象，监控外部输入的 `Reading` 属性，当条件满足时触发主备倒换。

**设计意图：** 监听 `Reading` 属性变化以及在初始化时对当前值做一次检测。`check_condition` 使用 `common.compare` 将当前 `Reading` 与 `Threshold` 按配置的 `Operator` 比较，仅在状态变化（`current_state ~= self.state`）时才触发处理。分两类规则：(1) `SWITCH_RULE_TYPE_ALLOW`（主动触发型）-- 条件满足且进入 true 状态时发射 `failover` 信号，携带 `Direction` 参数；(2) `SWITCH_RULE_TYPE_NOT_ALLOW`（禁止型）-- 仅标记 `self.state` 布尔值，在 `check_local_failover_condition` 中被遍历检查，命中时返回 `FAILOVER_FAILED_REASON_BUTT` 并附带 `description` 描述信息。

## 4. 数据流

```
                              +---------------------------+
                              |     外部管理面调用          |
                              |  (Redfish / CLI / IPMI)   |
                              +-------------+-------------+
                                            |
                                  SwitchStatus(Status)
                                            |
                                            v
+------------------------------------------------------------------------------------------+
|                          active_standby_mgmt_app.lua                                     |
|                                                                                          |
|  1. MDB对象注册回调        2. RPC挂载          3. 平滑重启回调                             |
|     on_add_object() -->    ImplSwitchStatus()   reboot.on_prepare() --> set_active_to_standby()
|     object_register()                          reboot.on_action()   --> return 0
|        |                                       reboot.on_cancel()   --> noop
|        v                                                                                 |
|  objects/manager.lua                                                                     |
|    |-- register_as_local(obj)  --> objects/local.lua --> property_changed 监听           |
|    |-- register_as_remote(obj) --> objects/remote.lua --> property_changed 监听          |
|    |-- register_switch_rule(obj) --> objects/switch_rule.lua --> Reading 监听             |
|    |-- register_as_service(obj) --> check_register_status() --> sigs.start:emit()        |
|                                                                                          |
+-------------------------------------------+----------------------------------------------+
                                            |
                                     sigs.start:emit()
                                            |
                                            v
+------------------------------------------------------------------------------------------+
|                       active_standby_manager.lua  (核心业务引擎)                          |
|                                                                                          |
|  异步任务(initialize时通过skynet.fork_once并行启动):                                       |
|                                                                                          |
|  +---------------------------+    +--------------------------+    +-------------------+   |
|  | 心跳任务                   |    | 状态检测任务              |    | 倒换任务           |   |
|  | (start_heartbeat_task)    |    | (start_as_status_check)  |    | (start_failover)   |   |
|  |                           |    |                          |    |                    |   |
|  |  定时写入心跳硬件寄存器:    |    |  状态机4阶段:             |    |  1秒周期轮询:       |   |
|  |  HeartbeatWrite=1         |    |                          |    |  if failover_info   |   |
|  |  HeartbeatWrite=0         |    |  WAIT_BOARD_IN           |    |  .failover_request  |   |
|  |                           |    |    |                     |    |  _reason != INIT    |   |
|  |  软件心跳喂狗计数:          |    |    v                     |    |       |             |   |
|  |  heartbeat_count          |    |  ACTIVE_CHECK            |    |       v             |   |
|  |  60000次(10min) --> 0     |    |    |                     |    |  check_before_      |   |
|  |  心跳中断告警             |    |    v                     |    |  status_change()    |   |
|  +---------------------------+    |  IN_ACTIVE / IN_STANDBY  |    |       |             |   |
|                                   |   持续监测硬件信号变化     |    |       v             |   |
|  信号监听:                        +--------------------------+    |  check_failover_    |   |
|  sigs.failover:on(direction)                                      |  condition(direction)|   |
|    --> check_failover_condition --> 设置failover_request          |       |             |   |
|  sigs.restart_service                                           |       v             |   |
|    --> 销毁旧CNC服务端 + 重建                                      |  set_standby_to_     |   |
|  sigs.restart_client(object_name)                               |  active() 或         |   |
|    --> 销毁旧CNC客户端 + 重建                                      |  set_active_to_      |   |
|                                                                 |  standby()           |   |
+-----------------------------------------------------------------+-----------------------+   |
                                                                             |
                                          +----------------------------------+
                                          |
                                          v
                      +--------------------------------------+
                      |     硬件信号交互(通过 Accessor)        |
                      |                                      |
                      |  读取类:                              |
                      |    ActiveRead      -- 主备状态        |
                      |    HealthStatus    -- 健康状态        |
                      |    BoardFullySeated -- 插稳状态       |
                      |                                      |
                      |  写入类:                              |
                      |    HeartbeatWrite           -- 心跳   |
                      |    StandbyToActiveWrite     -- 升主   |
                      |    ActiveToStandbyWrite     -- 降备   |
                      |    StandbyToActiveWriteProtect -- 保护 |
                      |    ActiveToStandbyWriteProtect -- 保护 |
                      +--------------------------------------+

                      +--------------------------------------+
                      |    跨节点CNC通信                      |
                      |                                      |
                      |  本端创建服务端(create_cnc_service):   |
                      |    监听 tcp://ipv4:<addr>:<port>:1  |
                      |    响应 get_basic_status /           |
                      |         get_failover_restraint       |
                      |                                      |
                      |  本端创建客户端(create_cnc_client):    |
                      |    连接 tcp://peer:ipv4:<addr>:<port>|
                      |    调用远端 get_basic_status /       |
                      |          get_failover_restraint       |
                      |                                      |
                      |  <---> 对端 BMC 的 active_standby_mgmt |
                      +--------------------------------------+
```

**关键数据流路径：**

1. **心跳路径：** 定时器触发 -> 读 `heartbeat_count` -> 写 `HeartbeatWrite=1` 再写 `0` 产生脉冲 -> 计数递减 -> 归零时记录告警并停止写心跳 -> 等待硬件喂狗恢复

2. **状态检测路径：** 定时器触发 -> `check_board_in`（连续10次读取 `BoardFullySeated`，3次连续为1即判定插稳） -> 插稳后进入 `check_as_status` -> 心跳计数维持1秒后调用 `check_as_active_state` -> 读 `ActiveRead` -> 状态变更时同步更新 `mdb_obj.ActiveStatus` 和 `update_remote_props`

3. **RPC 倒换路径：** 外部调用 `SwitchStatus` -> `switch_status` 校验参数 -> `check_failover_condition`（检查状态重复、任务冲突、15s抑制期、信号已变更、本端条件、远端条件） -> 设置 `failover_request` -> failover 任务异步消费 -> `check_before_status_change`（首次启动双主/双备检测、本端健康比对、双主/双备抑制） -> `check_failover_condition` 再次确认 -> 执行硬件写入序列 -> 轮询验证

4. **切换规则触发路径：** `Reading` 属性变更 -> `switch_rule:check_condition` -> `compare(operator, reading, threshold)` -> 状态变化且 `rule_type == ALLOW` -> `sigs.failover:emit(direction)` -> `check_failover_condition` -> 设置 `failover_request` -> failover 任务异步执行

## 5. 依赖关系

```
← active_standby_mgmt.json_types.Accessor  (Accessor MDB接口类型)
← active_standby_mgmt.service              (MDB服务基类，自动生成)
← mc.class                                 (Lua类系统)
← mc.cnc.client                            (跨节点通信客户端，可选依赖)
← mc.cnc.server                            (跨节点通信服务端，可选依赖)
← mc.context                               (操作上下文)
← mc.logging                               (结构化日志)
← mc.mdb.micro_component.debug             (一键诊断转储)
← mc.mdb.micro_component.reboot            (平滑重启回调)
← mc.mdb.object_manage                     (MDB对象管理)
← mc.signal                                (信号/事件系统)
← messages.custom                          (自定义异常消息)
← objects.local                            (本端BMC对象)
← objects.manager                          (对象管理器)
← objects.remote                           (远端BMC对象)
← objects.switch_rule                      (切换规则对象)
← skynet                                   (Skynet协程框架)
← skynet.manager                           (Skynet服务管理)
← utils.file                               (文件操作，用于dump)
← utils.vos                                (VOS系统接口，获取tick)
```

**下游消费者：**

- **外部管理面**（Redfish/CLI/IPMI）：通过 D-Bus 调用 `bmc.kepler.Managers.ActiveStandby.Local.SwitchStatus` 方法，查询 `ActiveStatus`/`CommunicationStatus` 属性
- **对端BMC节点**：通过 CNC 远程调用本端的 `get_basic_status`（获取主备状态、健康状态、心跳状态）和 `get_failover_restraint`（获取抑制状态），用于对端的倒换条件判断
- **平滑重启流程**：`mc.mdb.micro_component.reboot` 框架在重启准备阶段回调 `set_active_to_standby()`，确保本端在重启前主动降备
- **一键诊断**：`mc.mdb.micro_component.debug` 框架通过 `on_dump` 回调收集主备状态、心跳状态、远端信息、切换规则等诊断数据写入文件
- **无其他 openUBMC 内部组件直接依赖**（本组件是主备管理的唯一实现，消费方均为外部系统或对端节点）

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| ActiveStandbyLocal.Address | (空) | String | 本端BMC节点通信的IPv4地址，用于创建CNC服务端供远端访问 |
| ActiveStandbyLocal.Port | 51000 | U16 | 本端BMC节点CNC通信端口 |
| ActiveStandbyLocal.Presence | 1 | U8 | 本端BMC所在硬件板卡的在位状态，1=在位 0=不在位 |
| ActiveStandbyLocal.Id | -- | U8 | 本端BMC唯一标识，通常使用槽位号 |
| ActiveStandbyRemote.Address | (空) | String | 远端BMC节点通信的IPv4地址 |
| ActiveStandbyRemote.Port | 51000 | U16 | 远端BMC节点CNC通信端口 |
| ActiveStandbyRemote.Presence | 1 | U8 | 远端BMC所在硬件板卡的在位状态，1=在位 0=不在位 |
| ActiveStandbyRemote.Id | -- | U8 | 远端BMC唯一标识 |
| ActiveStandbyService.DefaultActiveId | 1 | U8 | 默认主BMC的标识，与此Id匹配的节点优先参与主备仲裁 |
| ActiveStandbyService.StandbyToActiveWrite | None | U8 | 升主写入硬件信号对象(CPLD寄存器Accessor) |
| ActiveStandbyService.ActiveToStandbyWrite | None | U8 | 降备写入硬件信号对象 |
| ActiveStandbyService.StandbyToActiveWriteProtect | None | U8 | 升主写保护硬件信号对象，写入1=允许写入，0=保护 |
| ActiveStandbyService.ActiveToStandbyWriteProtect | None | U8 | 降备写保护硬件信号对象，写入1=允许写入，0=保护 |
| ActiveStandbyService.HeartbeatWrite | None | U8 | 主备心跳写入硬件信号对象，定时写1/0产生脉冲 |
| ActiveStandbyService.HealthStatus | None | U8 | BMC健康状态读取信号对象，0=不健康 1=健康 2=健康信号丢失 |
| ActiveStandbyService.ActiveRead | None | U8 | BMC主备状态读取硬件信号对象，0=Standby 1=Active |
| ActiveStandbyService.BoardFullySeated | None | U8 | 单板插稳状态读取信号对象，0=未插稳 1=已插稳；未配置时保持在位信号一致 |
| ActiveStandbyService.HeartbeatIntervalMS | 300 | U32 | 主备心跳检测周期，单位ms，最小值10ms |
| ActiveStandbyService.HeartbeatTimeoutMS | 3000 | U32 | 主备心跳间隔超时阈值，单位ms，最小值500ms |
| ActiveStandbyService.ActiveMonitorIntervalMS | 200 | U32 | 主备状态检测间隔，单位ms，最小值50ms |

**切换规则配置 (SwitchRule)：**

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| SwitchRule.RuleType | -- | U8 | 规则类型：0=主动触发条件(满足时发起倒换)，1=禁止条件(满足时阻止倒换) |
| SwitchRule.Threshold | -- | U32 | 条件门限值 |
| SwitchRule.Reading | -- | U32 | 条件输入值，通常绑定到外部数据源(如告警信号) |
| SwitchRule.Enabled | -- | Boolean | 是否使能此规则 |
| SwitchRule.Operator | -- | U8 | 比较运算符：1=大于, 2=大于等于, 3=小于, 4=小于等于, 5=等于, 6=不等于 |
| SwitchRule.Direction | -- | U8 | 条件命中时的倒换方向：0=降备 1=升主 |
| SwitchRule.Description | -- | String | 规则命中时的原因描述信息 |

## 7. 已实现创新点

1. **[PATENT:multi-stage-boot-detection]** 多阶段启动检测状态机：将 BMC 启动到主备判定之间的过程建模为四阶段状态机（WAIT_BOARD_IN -> ACTIVE_CHECK -> IN_ACTIVE/IN_STANDBY）。在 WAIT_BOARD_IN 阶段采用"连续读10次需3次连续成功"的防抖策略判定插稳状态，避免因瞬态信号导致误判。非默认主节点延迟5秒启动检测，减少启动瞬间的主备竞争。

2. **[PATENT:software-heartbeat-watchdog]** 软件心跳喂狗与中断恢复机制：抽象出 60000 次（10 分钟）的软件心跳计数器，不仅写入硬件心跳脉冲（1/0翻转），还通过计数器监控心跳连续性。计数器归零时自动停止硬件心跳写入并记录告警，当检测到心跳被重新喂狗后可自动恢复。实际心跳间隔通过 vos_tick 计算并与超时阈值比较，能感知调度延迟。

3. **[PATENT:responsibility-chain-health-check]** 责任链模式的远端健康检查：将远端节点的倒换前置检查抽象为处理器链（`remote_check_handlers`），包含 `base_state_check`（基本状态+健康检查）和 `restraint_state_check`（抑制状态检查）。每个处理器独立完成一项检查，返回统一错误码，新增加检查项只需在 `check_order` 数组中追加处理器名。单一职责、开闭原则，错误码从 Handler 层直传到调用方。

4. **[PATENT:dual-role-conflict-detection]** 首次启动双主/双备冲突检测：在 `check_before_status_change` 中，通过 `is_first_startup` 标志在首次启动时获取所有远端节点的硬件主备状态并与本端比对。若检测到本端与远端硬件状态相同（双主或双备），直接阻止状态变更并返回抑制错误，避免系统进入脑裂模式。同时检查本端不健康而远端健康时阻止升主，优先由健康节点承担主角色。

5. **[PATENT:post-promotion-failover-restraint]** 升主后倒换抑制窗口：升主操作完成后立即设置 15 秒的倒换抑制期（`allow_failover=false` + `last_failover_time`），防止升主瞬间因信号抖动频繁触发回切。抑制状态在后续 failover 检查以及远程查询 `get_failover_restraint` 时均生效，采用重试等待机制（最多 100 次 * 50ms = 5 秒）应对抑制窗口边界的竞态。

6. **[PATENT:configurable-failover-rule-engine]** 可配置的主备切换规则引擎：通过 SwitchRule 对象实现双类型规则体系（主动触发型 ALLOW / 禁止型 NOT_ALLOW）。主动型在 Reading 满足比较条件时自动发射 failover 信号触发倒换；禁止型作为 failover 条件检查中的一个过滤环节，命中时返回 `FAILOVER_FAILED_REASON_BUTT`（32）并附带可配置的 `description` 描述信息。支持 6 种比较运算符，规则状态变化使用时触发，避免重复信号。

7. **[PATENT:hardware-write-protect-sequence]** 硬件写保护序列控制：升主/降备硬件寄存器写入采用"打开写保护 -> 写入目标值 -> 闭合写保护"的三步序列。即使中间步骤失败，也会尽力恢复写保护状态（`pcall_write` 调用 `ActiveToStandbyWriteProtect, 1`），防止硬件寄存器处于不受保护的危险状态。写入后通过轮询读取硬件信号（升主每 200ms，降备每 10ms）验证结果，最多等待 1 秒，形成闭环确认。

8. **[PATENT:cnc-method-multiplexing]** CNC 单连接 method 复用：在单个 CNC 连接上通过 method 参数字符串区分不同的远程查询功能（`get_basic_status` / `get_failover_restraint`）。服务端使用 `method_handlers` 查找表根据 method 参数路由到对应处理函数，避免为每种查询创建独立连接。`remote_methods` 模板表为每种方法定义默认返回值模板和解包回调，调用失败时自动回退到模板默认值，保证 `get_all_remote_props` 在部分远端不可达时仍能返回部分有效数据。

## 8. 设计局限与改进方向

1. **心跳计数为硬编码常量：** `DEFAULT_SOFT_HEARTBEAT_COUNTDOWN = 60000`（10分钟）在 `constants.lua` 中写死。不同产品对心跳维持时长可能有不同要求，建议将此值暴露为 `ActiveStandbyService` 的可配置属性，允许按场景调整。

2. **升主后抑制窗口固定 15 秒：** 抑制时间硬编码在 `check_failover_condition` 和 `get_local_failover_restraint` 两处（需同时修改）。建议提取为可配置参数，并统一引用单一常量或配置项，消除重复定义。

3. **CNC 通信仅支持 TCP/IP：** `service_addr` 硬编码为 `tcp://ipv4:...` 格式，不支持其他传输层协议。如果未来需要支持 RDMA、共享内存等低延迟通信方式，需要重构地址构建逻辑为策略模式。

4. **远端查询为同步阻塞模式：** `get_all_remote_props` 遍历远端列表依次调用 CNC `call_remote_class_method`，在远端数量较多或网络延迟大时可能导致状态检测任务被阻塞。建议改为并发查询（利用 skynet 协程），并增加总体超时控制。

5. **单板插稳检测仅依赖 `BoardFullySeated` 单一信号源：** 若硬件未提供此信号，文档建议配置为常值 1，但此时插稳检测形同虚设。可考虑增加在位信号（Presence）作为插稳的辅助或回退判断条件，提供多层冗余。

6. **切换规则的 RuleType/Operator/Direction 校验较为基础：** 当前只做值域检查，未校验 RuleType 与 Direction 的语义一致性（如禁止条件 + 升主方向的组合合理性）。可增加更丰富的语义校验规则和告警。

7. **缺少主备倒换的审计日志持久化：** 当前倒换操作仅通过 `log:operation` 记录运行时日志，无持久化存储。建议在倒换成功/失败时将关键信息（时间、原因、发起方、结果）写入持久化存储（如 EEPROM），支持离线故障分析。

8. **CNC 重试策略较简单：** `create_cnc_service` 固定重试 60 次（每次 10 秒 = 10 分钟），`create_cnc_client` 无重试。服务端和客户端失败后的重试策略不统一，且重试次数和间隔均为硬编码。建议统一为可配置的指数退避重试策略。
