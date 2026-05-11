---
component: fructrl
layer: mds_framework
category: 工具/适配
deps: [chassis_fructrl.power_ctrl, chassis_fructrl.power_cycle, cjson, fructrl.client, fructrl.force_reset, fructrl.fructrl, fructrl.ipmi.ipmi, fructrl.nmi, fructrl.pg_signal, fructrl.pwr_button, fructrl.pwr_lock, fructrl.record_fault, fructrl.sys_reset, fructrl.therm_trip, fructrl_manufacture_app, ipmi, libsoc_adapter.sys_info, mc.class, mc.context]
consumed_by: [lcd_console, iam_lite, general_hardware, sensor, chassis, thermal_mgmt, bios, storage, power_mgmt, network_adapter, pcie_device, manufacture]
primary_lang: [lua]
---

# fructrl -- 整机及单板上下电控制总调度

## 1. 职责概述

fructrl 是 openUBMC 框架中负责服务器电源控制的核心组件。它是所有上下电操作的唯一调度入口，统一管理 host（业务系统）的电源状态生命周期。核心职责包括：

- **上下电控制**：接收北向（Redfish/IPMI/Web/CLI）发来的上电、安全下电、强制下电、强制重启、NMI 等操作请求，驱动南向硬件（CPLD 寄存器）完成实际动作。
- **双状态机驱动**：内置电源控制状态机（NoAction/On/Off/WaitingOn/WaitingOff/OningWaitingOff/OffingWaitingOn 七态）和热插拔状态机（M0-M7 八态），两者通过事件驱动协同工作，确保电源状态转换的正确性和原子性。
- **电源锁机制**：实现可超时的上电锁（PwrOnLocked）和下电锁（PowerOffLocked），支持多个 App 同时持锁，记录持锁方和原因，超时自动释放。
- **通电开机策略**：支持 AlwaysOn / AlwaysOff / LastState 三种恢复策略，配合 DefaultDelay / HalfDelay / FixedDelay / RandomDelay 四种延迟模式，避免多机同时上电造成机房电力冲击。
- **多 Host 管理**：通过 fructrl_proxy 代理层，支持单 Host 和 Multihost 两种架构。Multihost 架构下通过链式队列实现错峰上电，整机 Chassis 层面操作自动广播到所有 Host。
- **IPMI 适配**：提供 IPMI Chassis Control、Get/Set Chassis Status 等标准命令的支持，对接 IPMI 协议层。
- **辅助功能**：ThermalTrip 高温下电后自动恢复、电源按钮屏蔽/防误触、AC 下电控制、系统复位检测、BMC 启动标记维护、POH 通电时长统计、电源故障记录等。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| FruCtrl.PowerCtrl | 提供 | MDB/D-Bus | 单 Host 上下电操作入口（On/Off/ForceOff/ForceRestart/Nmi/PowerCycle/ForcePowerCycle） |
| FruCtrl.SetPowerOnStrategyExceptions | 提供 | MDB/D-Bus | 设置单 Host 通电开机策略例外项 |
| FruCtrl.SetACLost | 提供 | MDB/D-Bus | 上报 AC 闪断事件 |
| FruCtrl.FruPowerCtrl | 提供 | MDB/D-Bus | 指定 FruID 的上下电控制（支持 OS 和 GlobalDomain） |
| PowerOnLock.SetPowerOnLock | 提供 | MDB/D-Bus | 设置单 Host 上电锁（叠加/释放/超时） |
| PowerOffLock.SetPowerOffLock | 提供 | MDB/D-Bus | 设置单 Host 下电锁（叠加/释放/超时） |
| DelayedPowerOnPolicy | 提供 | MDB/D-Bus | 提供延迟上电策略（Mode 和 Seconds 属性） |
| ThermalTrip | 提供 | MDB/D-Bus | 提供 CPU 高温触发后上电策略（Action 和 TimeDelaySeconds） |
| ChassisFruCtrl.PowerCtrl | 提供 | MDB/D-Bus | 整机上下电控制入口，自动广播到所有 Host |
| ChassisFruCtrl.SetPowerOnStrategyExceptions | 提供 | MDB/D-Bus | 设置整机通电开机策略例外项 |
| ChassisPowerOnLock.SetPowerOnLock | 提供 | MDB/D-Bus | 设置整机上电锁，广播到所有 Host |
| ChassisPowerOffLock.SetPowerOffLock | 提供 | MDB/D-Bus | 设置整机下电锁，广播到所有 Host |
| Manufacture.DftPowerButton | 提供 | MDB/D-Bus | 装备测试电源按钮接口 |
| SystemLockDown | 提供 | MDB/D-Bus | 系统锁定状态管理 |
| PowerAction | 提供 | MDB/D-Bus | 电源动作超时标记维护 |
| Multihost | 提供 | MDB/D-Bus | 多 Host 类型和数量信息 |
| FruCtrlCapabilities | 提供 | MDB/D-Bus | 提供全局域支持、多 Host 支持、NMI 支持等能力信息 |
| IPMI Chassis Control | 提供 | IPMI | IPMI 标准机箱控制命令 |
| IPMI Set/Get ButtonShieldState | 提供 | IPMI | IPMI OEM 电源按钮防误触命令 |
| IPMI Set/Get AClost Status | 提供 | IPMI | IPMI OEM AC 掉电状态命令 |
| IPMI Set Power Restore Policy | 提供 | IPMI | IPMI OEM 通电开机策略设置 |
| IPMI Set/Get Power Level | 提供 | IPMI | IPMI OEM 功率等级设置 |
| IPMI Set SysLockdown State | 提供 | IPMI | IPMI OEM 系统锁定状态命令 |
| IPMI Set Fru Activation | 提供 | IPMI | IPMI OEM FRU 激活命令 |
| singleton(c_accycle) | 导出 | Lua Module | AC 下电控制器，负责写 CPLD 寄存器触发整机 AC 断电 |
| singleton(c_button_evt) | 导出 | Lua Module | 面板按钮事件管理，包含按钮屏蔽、防误触、锁联动 |
| chain_queue | 导出 | Lua Module | 链式队列数据结构，支持按条件去重和中间删除 |
| customize_cfg | 导出 | Lua Module | 导入导出定制化配置处理器 |
| singleton(c_fructrl_capabilities) | 导出 | Lua Module | FruCtrl 能力信息注册与查询 |
| fructrl_dump | 导出 | Lua Module | 自定义日志导出回调 |
| fructrl_obj | 导出 | Lua Module | 单 Host 对象生命周期管理，组装所有子模块 |
| singleton(fructrl_obj_mgnt) | 导出 | Lua Module | 全局对象管理器，负责对象分发和路由 |
| fructrl_proxy | 导出 | Lua Module | 多 Host 代理层，串行化错峰上下电 |
| config_manage | 导出 | Lua Module | 导入导出引擎适配层 |
| ipmi_func | 导出 | Lua Module | IPMI 标准命令实现（冷复位/热复位/强制重启/诊断中断/安全关机） |
| singleton(c_multihost) | 导出 | Lua Module | 多 Host 类型判断和数量查询 |
| cpower_api | 导出 | Lua Module | 单 Host 上下电 API 入口，含权限校验和状态机驱动 |
| c_pwr_action | 导出 | Lua Module | PowerAction 资源管理，维护上电超时标记 |
| c_pwr_cycle | 导出 | Lua Module | Power Cycle 操作管理（下电+等待+上电的完整流程） |
| ipmi_payload | 导出 | Lua Module | IPMI 命令注册和分发入口 |
| c_pwr_restore | 导出 | Lua Module | 通电开机策略引擎，含延迟和例外处理 |
| singleton(synctool) | 导出 | Lua Module | 多 Host 间 PanelPowerButtonEnabled 属性同步工具 |
| c_sys_lockdown | 导出 | Lua Module | 系统锁定状态读写和日志记录 |
| chassis_power_ctrl | 导出 | Lua Module | 整机上下电控制，含锁校验和策略广播 |
| chassis_power_cycle | 导出 | Lua Module | 整机 Power Cycle 操作管理 |
| c_force_reset | 导出 | Lua Module | 强制复位驱动，操作 ForceRst 寄存器 |
| c_fructrl | 导出 | Lua Module | 单 Host 核心引擎，集成上下电动作、属性监听、外设对象管理 |
| c_nmi | 导出 | Lua Module | NMI 中断触发，含重试机制 |
| c_pg_signal | 导出 | Lua Module | PG（Power Good）信号监听，驱动 PowerState 属性更新 |
| c_power_button | 导出 | Lua Module | 电源按钮短按/长按驱动（操作 CPLD ShortPushButton/LongPushButton） |
| pwr_lock | 导出 | Lua Module | 电源锁引擎，含锁记录维护、超时计数、PwrOnLocked 属性控制 |
| c_record_fault | 导出 | Lua Module | 电源故障记录和锁存寄存器操作 |
| c_sys_reset | 导出 | Lua Module | 系统复位检测，区分 BMC 主动复位和外部复位 |
| c_therm_trip | 导出 | Lua Module | ThermalTrip 检测、动作策略匹配、回调执行 |
| pwr_mutation | 导出 | Lua Module | 例测任务，检测电源状态异常突变 |
| cpower_state | 导出 | Lua Module | 电源控制状态机（7 态协程实现） |
| hs_state | 导出 | Lua Module | 热插拔状态机（M0-M7 八态，符合 IPMI FRU 模型） |
| c_bmc_start_flag | 导出 | Lua Module | BMC 启动标记维护，所有 Host 对象分发完成后更新 |
| system_power_ctrl | 导出 | Lua Module | 系统级上下电入口，从 fructrl_obj_mgnt 路由到具体 Host |
| singleton(c_system_poh) | 导出 | Lua Module | POH 通电时长统计回调管理 |
| PayloadEnums | 导出 | Lua Module | 全部枚举定义（电源控制类型、复位原因、状态机事件等） |
| M (power_ctrl_utils) | 导出 | Lua Module | 整机下电等待工具函数 |
| M (utils) | 导出 | Lua Module | 操作日志记录、uptime 读取、Host 信息串口打印、请求者权限检查 |

## 3. 内部模块

```
E:\openUBMC2\fructrl\src\lualib\
    ├── ac_cycle.lua  # AC 下电控制器，通过写 CPLD 寄存器+刷盘+清缓存实现整机断电
    ├── button_evt.lua  # 面板按钮事件处理器：按钮屏蔽、防误触、上电/下电锁联动屏蔽
    ├── chain_queue.lua  # 链式队列：支持按条件去重 push 和中间元素 delete 的 FIFO 队列
    ├── customize_config.lua  # 定制化配置导入导出适配，处理 button_evt 和 fructrl 的配置迁移
    ├── fructrl_capabilities.lua  # FruCtrl 能力信息注册与查询（GlobalDomain/Multihost/NMI 支持）
    ├── fructrl_dump.lua  # 自定义日志导出回调，对接 debug 模块的 dump 框架
    ├── fructrl_obj.lua  # 单 Host 对象生命周期管理，确保必选对象分发完成后才创建子模块
    ├── fructrl_obj_mgnt.lua  # 全局对象管理器，MDB 对象分发回调入口，路由 Chassis/System/Host 三级操作
    ├── fructrl_proxy.lua  # 多 Host 代理：串行化队列调度错峰上下电，去重，协调所有 Host 操作
    ├── import_export_engine.lua  # 导入导出引擎适配，注册 MDB 配置管理回调
    ├── ipmi_functions.lua  # IPMI 标准命令实现：冷复位/热复位/强制重启/安全关机/诊断中断
    ├── multi_host.lua  # Multihost 类型判断和 Host 数量查询
    ├── payload_app.lua  # 应用入口：初始化、依赖检查、RPC 注册、IPMI 注册、平滑重启
    ├── powerapi.lua  # 单 Host 上下电 API 分发器，含上电锁/下电锁校验、状态机事件发送
    ├── pwr_action.lua  # PowerAction 资源管理，维护 PowerOnTimeoutFlag 属性
    ├── pwr_cycle.lua  # Power Cycle 管理：下电-等待-上电完整流程，含中断标记和 cycle 条件校验
    ├── pwr_powerctrl_ipmi.lua  # IPMI 命令注册入口和具体命令实现（Chassis Control/ACLost/恢复策略等）
    ├── pwr_restore.lua  # 通电开机策略引擎：延迟模式执行、例外策略处理、环境变量生效、BMC 复位类型判断
    ├── synctool.lua  # 多 Host 间 PanelPowerButtonEnabled 属性同步防止无限广播
    └── sys_lockdown.lua  # 系统锁定状态管理，含操作日志记录

E:\openUBMC2\fructrl\src\lualib\chassis_fructrl\
    ├── power_ctrl.lua  # 整机上下电 API：含锁校验（全 Host 锁满才拦截）、PowerOnStrategy 广播、PG 信号监听
    └── power_cycle.lua  # 整机 Power Cycle：排队下电-等待-排队上电，含退出 cycle 的清理逻辑

E:\openUBMC2\fructrl\src\lualib\fructrl\
    ├── force_reset.lua  # 强制复位驱动：操作 ForceRst 寄存器，多对象去重写入
    ├── fructrl.lua  # 核心引擎：上下电动作实现、属性变更监听/校验、回调分发、ThermalTrip 策略执行
    ├── nmi.lua  # NMI 中断触发：写 NmiInt 寄存器，含重试机制（最多 3 次）
    ├── pg_signal.lua  # PG 信号监听：PowerGDState 变更→PowerState 更新→PwrStateBeforeACLost 记录
    ├── pwr_button.lua  # 电源按钮驱动：短按（ShortPushButton）上电/正常下电，长按（LongPushButton）强制下电
    ├── pwr_lock.lua  # 电源锁引擎：PwrOnLockedRecord 增删改查、超时倒计时、锁记录持久化
    ├── record_fault.lua  # 电源故障记录：IssueRecoredAcc 触发记录、LatchRecoredAcc 锁存、定时清理
    ├── sys_reset.lua  # 系统复位检测：区分 BMC 主动复位/外部复位，复位原因和 SEL 日志记录
    └── therm_trip.lua  # ThermalTrip 检测：GetThermTrip 信号变化→执行策略回调（NoAction/上电延时恢复）

E:\openUBMC2\fructrl\src\lualib\routine_test\
    └── pwr_mutation.lua  # 电源状态异常突变检测例测：周期性检查状态一致性

E:\openUBMC2\fructrl\src\lualib\state_machine\
    ├── ctrl_state.lua  # 电源控制状态机：7 态协程实现，事件驱动状态迁移+动作执行
    └── hotswap_state.lua  # 热插拔状态机：M0-M7 八态，符合 IPMI FRU Hot Swap 模型，协程实现

E:\openUBMC2\fructrl\src\lualib\system_fructrl\
    ├── bmc_start_flag.lua  # BMC 启动标记：所有 Host 对象分发完成后设 Value=0 表示就绪
    ├── power_ctrl.lua  # 系统级上下电入口，从 fructrl_obj_mgnt:PowerCtrl 路由到具体 Host 的 powerapi
    └── system_poh.lua  # POH 通电时长统计：注册 POH 对象，对接硬件计数器

E:\openUBMC2\fructrl\src\lualib\types\
    ├── enums.lua  # 全部枚举定义：PowerCtrlType/RestartCause/CtrlEventTypes/HotswapEventTypes 等
    ├── power_ctrl_utils.lua  # 整机下电等待工具函数（等待 power_off_timeout 直到状态变为 OFF）
    └── utils.lua  # 通用工具：操作日志记录、uptime 读取、串口打印 Host 信息、请求者权限检查

E:\openUBMC2\fructrl\src\service\
    └── main.lua  # skynet 服务入口：启动 sd_bus、注册 fructrl 服务、创建 payload_app
```

### 子模块设计意图

**ac_cycle.lua** -- 单例模式实现的 AC 下电控制器。按序完成：关闭持久化服务 -> sync 刷盘 -> 释放页缓存/slab 缓存 -> 写 CPLD AC/ACWp 寄存器触发断电。限制最多 3 个并发线程防止重复 AC。

**button_evt.lua** -- 面板按钮事件管理单例。监听硬件 Scanner 上报的按钮事件，区分长按/短按，管理三套屏蔽机制：软件电源锁联动屏蔽（PwrOnLocked/PowerOffLocked 为 true 时自动屏蔽按钮）、电源按钮屏蔽（PanelPowerButtonEnabled 对应 PowerBtnLock 寄存器）、电源按钮防误触（PowerButtonShieldEnabled 对应 PowerBtnShield 寄存器）。

**chain_queue.lua** -- 链式队列，支持 push 时按回调判断去重（相同条件时覆盖而非追加），支持 delete 从中间删除匹配元素，用于 fructrl_proxy 中管理错峰上电/重启/Cycle 任务队列的去重和取消。

**customize_config.lua** -- 定制化配置导入导出处理。导入时根据配置内容设置电源按钮屏蔽/防误触状态；导出时收集当前 button_evt 和 fructrl 相关配置。

**fructrl_obj_mgnt.lua** -- 全局对象管理器单例。核心功能：(1) 注册 MDB object_manage 的 add/delete 回调；(2) 按 class_name 路由对象分发（Multihost/ACCycle/ButtonEvt/ChassisFruCtrl/BmcStartFlag/POH 等）；(3) 代理整机和系统级上下电锁操作，广播到所有 Host；(4) 维护 chassis 级永久锁状态（用于复位后恢复）。

**fructrl_proxy.lua** -- 多 Host 代理层，解决 Multihost 架构下的操作协调问题。核心设计：(1) 三套独立链式队列分别管理上电、重启、Cycle 任务；(2) 上电队列中若 Host 存在上电锁则推迟该 Host 并继续处理队列后续；(3) 下电操作先删除该 Host 在所有队列中的等待项；(4) 错峰间隔由 ChassisFruCtrl.StaggeredPowerOnInterval 控制。

**fructrl.lua** -- 单 Host 核心引擎。内聚上下电动作实现（poweron/poweroff/poweroff_force）、属性变更监听分发（props_changed_callback）、属性校验（props_before_change_callback）、ThermalTrip 策略执行、外设对象创建回调分发（create_obj_callback）。

**powerapi.lua** -- 单 Host 上下电 API 分发器。按 PowerCtrlType 枚举路由到不同执行函数，包含上电锁/下电锁校验（含升级模式白名单检查）、Cycle 条件校验、FruID 范围校验，驱动状态机发送事件。

**pwr_restore.lua** -- 通电开机策略引擎。执行流程：(1) 判断 BMC 复位类型（hard_reset 才执行策略）；(2) 检查环境变量是否需要特殊生效（共 5 种 ActiveMode）；(3) 检查是否有额外策略例外（PowerOnStrategyExceptions）；(4) 检查是否已有 PowerCycle 任务进行中；(5) 执行延迟策略后发送 CtrlPowerOn 事件。

**ctrl_state.lua** -- 电源控制状态机，7 态协程实现。状态：NoAction/Oning/Offing/WaitingOn/WaitingOff/OningWaitingOff/OffingWaitingOn。事件：CtrlPowerOn/CtrlPowerOff/CtrlFinished。动作中实现上电重试 3 次和历史沿用的硬件故障容错策略。

**hotswap_state.lua** -- 热插拔状态机，M0-M7 八态，符合 IPMI FRU Hot Swap 标准模型。每个状态迁移都更新 HotswapState 属性并通过串口打印状态变化。关键路径：M0(初始)->M1(插入)->M2(上电条件满足)->M3(已激活)->M4(激活完成)。异常分支：任意状态可能因 FruPowerFailure/FruDeactivated 等事件跳转到 M6(去激活中)，最终回到 M1 等待下次上电。

**pwr_lock.lua** -- 电源锁引擎。核心设计：(1) 维护 PwrOnLockedRecord/PowerOffLockedRecord 字典，key="appname--reason"；(2) 每个锁创建一个独立超时协程，每秒递减 timeout；(3) 特殊值 0xFFFF 代表永久锁（仅能通过显式解锁释放）；(4) 所有锁释放后自动设置 PwrOnLocked/PowerOffLocked=false。

**pg_signal.lua** -- PG 信号监听器。监听硬件 Scanner 上报的 PowerGDState 变化：(1) 0->OFF：区分 BMC 主动下电（设 PwrStateBeforeACLost=false）和外部掉电；(2) 1->ON：更新 LastResetTime、PwrStateBeforeACLost，驱动 PowerState 更新并通知完成上电。

**sys_reset.lua** -- 系统复位检测。监听 GetSysRstDetected 信号，区分 BMC 主动复位（sys_reset_flag=true，记录指定复位原因）和外部复位（记录 Unknown），延迟 30s 清理 CPLD 复位标志并周期检查清理。

**therm_trip.lua** -- ThermalTrip 检测回调。监听 GetThermTrip/GetThermTrip2（分别对应 CPU1/CPU2）信号，触发时执行已注册的回调函数（延时指定秒数后按 Actions 配置执行 PowerOn 或 NoAction）。

**pwr_cycle.lua** -- Power Cycle 操作管理。完整流程：记录 PwrCycleType -> 执行 stage1（等待 unlock -> 下电 -> 等待关机）-> 等待 PwrCycleDelaySeconds -> 执行 stage2（等待 unlock -> 上电 -> 等待开机）-> 恢复 PwrCycleType=0。支持中断标记（cycle_interrupt_flag）用于上电/下电操作打断当前 cycle。

**pwr_mutation.lua** -- 电源状态异常突变检测例测。周期性检查 PGSignal 的硬件状态与 PowerState 属性是否一致，不一致时记录故障。

**system_poh.lua** -- POH 通电时长统计。注册 POH 对象回调，通过计数器按 MinutesPerCount 间隔累加通电分钟数。

**power_ctrl_utils.lua** -- 整机下电等待工具函数。循环等待 power_cycle_ins 的下电状态变为 OFF，超时后返回。

**utils.lua** -- 通用工具函数集。record_prop_change_operation_log：多 Host 场景打印 system_id 前缀；uptime：从 /proc/uptime 读取运行时间；print_host_info：构建带 Host 前缀的串口打印字符串；is_permit_requestor：判断请求者是否为白名单（CLI/WEB）。

## 4. 数据流

### 4.1 上电完整流程

```
北向(Redfish/IPMI/CLI/Web)
    |
    v
[payload_app:register_rpc_methods]  RPC 分发
    |
    v
[fructrl_obj_mgnt:PowerCtrl]  路由到 System 级别
    |
    v
[system_fructrl.power_ctrl] --> [powerapi:system_reset]  API 层
    |                              |
    |                         上电锁校验 / 权限检查
    |                              |
    v                              v
[ctrl_state:send_powerctrl_event(CtrlPowerOn)]  发送事件到协程
    |
    v
[ctrl_state:state_no_action] -> [pwr_action_noaction_oning]
    |                              |
    |                         1. before_poweron() 广播信号 + 等待解锁
    |                         2. hotswap:send_hotswap_event(FruInsertionCriteriaMet)
    |                         3. fructrl:poweron() 重试3次
    |                              |
    v                              v
[fructrl:poweron]  "ONING"状态 -> power_button:push_button_short()
    |                              |
    |                         写 CPLD ShortPushButton 寄存器
    v
[pg_signal:dealwith_power_gd_status(1)]  PG信号变ON
    |                              |
    |                         更新 PowerState=ON, PwrStateBeforeACLost=true
    v
[ctrl_state:send_powerctrl_event(CtrlFinished)]
    |
    v
[ctrl_state:state_oning] -> [pwr_action_oning_noaction]
    |
    v
[hotswap:send_hotswap_event(FruActivatedCompleted)]  热插拔完成
    |
    v
[hs_state M3->M4]  上报 HotswapState=M4
```

### 4.2 通电开机策略执行流程

```
BMC 启动 / payload_app:init
    |
    v
[fructrl_obj:add_fruobj_complete_callback]  对象分发完成
    |
    v
[pwr_restore:init] -> [pp_do_pwr_restore]
    |
    ├── 获取 BMC 复位类型 (hard_reset / soft_reset)
    │     └── soft_reset -> 跳过策略，直接返回
    |
    ├── check_active_env_var()  检查内存环境变量
    │     └── 按 ActiveMode 执行: None / ResetBMC / AC Cycle 等
    |
    ├── 检查 PowerCycleType != 0 -> 已有 cycle 进行中，跳过
    |
    ├── power_strategy_exceptions()  检查策略例外
    │     └── Once+Yes -> 直接执行策略并返回
    │     └── Once+No  -> 跳过策略并返回
    |
    └── pp_do_pwr_restore_process()
          ├── 获取 PowerOnStrategy (AlwaysOff/AlwaysOn/LastState)
          ├── hs_do_pwr_on_delay()  执行延迟策略
          ├── delay_for_off_peak()  Multihost 错峰 1min
          ├── wait_pwronlocked_unlock()  等待上电锁释放
          ├── 等待至 uptime>=90s (保证服务启动完成)
          └── ctrlstate:send_powerctrl_event(CtrlPowerOn)
```

### 4.3 多 Host 整机上电流程

```
北向调用 ChassisFruCtrl.PowerCtrl(On)
    |
    v
[chassis_power_ctrl:power_ctrl]
    |
    ├── 锁检查: has_poweronlock(全部Host都有上电锁才算锁定)
    ├── 退出 cycle: power_cycle_ins:exit_power_cycle()
    |
    v
[fructrl_proxy:all_host_power_on]
    |
    ├── 所有 Host 推入 power_on_cq 链式队列
    |
    v
[fructrl_proxy:create_power_on_task]  单次防重入
    |
    ├── 循环从队列 pop
    │     ├── Host 存在上电锁 -> 重新 push 回队列 (推迟)
    │     └── Host 无上电锁   -> powerapi:system_reset(On)
    │
    └── sleep(StaggeredPowerOnInterval * 100)  # 错峰间隔
```

### 4.4 电源锁生命周期

```
外部调用 SetPowerOnLock(locked=true, timeout, appname, reason)
    |
    v
[pwr_lock:power_lock_entrance]
    |
    ├── 查找已有记录
    │     ├── 存在 -> update_power_lock() 刷新 locked/timeout
    │     └── 不存在 -> add_power_lock() 新增记录
    │           ├── 刷新 PwrOnLocked=true, Reasons 属性
    │           └── fork 超时监控协程 power_overtime_task
    │
    v
[power_overtime_task]  每秒递减 timeout
    |
    ├── locked 变为 false -> del_power_lock()
    ├── timeout <= 0      -> del_power_lock()  # 超时自动释放
    │
    └── 锁表为空 -> PwrOnLocked=false
```

## 5. 依赖关系

```
fructrl 依赖:
  ├── mc.class          (class 基类)
  ├── mc.context        (上下文传递)
  ├── mc.singleton      (单例模式)
  ├── mc.logging        (日志系统)
  ├── mc.mdb            (MDB D-Bus 对象)
  ├── mc.mdb.object_manage  (对象分发管理)
  ├── mc.mdb.micro_component.reboot  (平滑重启)
  ├── mc.orm.object_manage  (持久化 ORM)
  ├── skynet            (Actor 框架)
  ├── ipmi              (IPMI 协议层)
  ├── cjson             (JSON 解析)
  ├── libsoc_adapter.sys_info  (SOC 信息读取)
  ├── fructrl.client    (RPC 客户端)
  ├── fructrl_manufacture_app (装备测试，可选依赖)
  │
  ├── 内部依赖:
  │   ├── chassis_fructrl.power_ctrl
  │   ├── chassis_fructrl.power_cycle
  │   ├── fructrl.fructrl
  │   ├── fructrl.force_reset
  │   ├── fructrl.nmi
  │   ├── fructrl.pg_signal
  │   ├── fructrl.pwr_button
  │   ├── fructrl.pwr_lock
  │   ├── fructrl.record_fault
  │   ├── fructrl.sys_reset
  │   ├── fructrl.therm_trip
  │   └── fructrl.ipmi.ipmi

← 下游消费者:
  ├── lcd_console       (LCD面板显示，需读取FruCtrl电源状态)
  ├── iam_lite          (IAM轻量认证，需监听电源状态进行权限控制)
  ├── general_hardware  (通用硬件管理，需监听FruCtrl的复位原因和上电状态)
  ├── sensor            (传感器组件，需读取电源状态生成SEL事件)
  ├── chassis           (机箱管理，需调用上下电/锁接口)
  ├── thermal_mgmt      (热管理，需监听ThermalTrip和FruCtrl)
  ├── bios              (BIOS管理，需通过FruCtrl获取系统状态)
  ├── storage           (存储管理，需监听电源状态)
  ├── power_mgmt        (电源管理，核心消费者，依赖FruCtrl全部接口)
  ├── network_adapter   (网卡适配，需监听电源状态)
  ├── pcie_device       (PCIE设备，需监听电源状态)
  └── manufacture       (装备测试，需使用DftPowerButton测试接口)
```

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| ChassisFruCtrl.Id | None | U8 | 整机FruCtrl主键 |
| ChassisFruCtrl.PowerGDState | None | U8 | 关联整机PG寄存器，表征整机上下电状态 |
| ChassisFruCtrl.StaggeredPowerOnInterval | 60 | U8 | 错峰上电时间间隔，单位s |
| ChassisFruCtrl.StaggeredPowerOffInterval | 0 | U8 | 错峰下电时间间隔，单位s |
| ChassisFruCtrl.PowerCycleInterval | 10 | U8 | 下电再上电时间间隔，单位s |
| ChassisFruCtrl.PowerCycleType | 0 | U8 | 0: 没有进行中的PowerCycle操作; 1: PowerCycle; 2: ForcePowerCycle |
| ChassisFruCtrl.PowerCycleState | 0 | U8 | 0: 没有进行中的PowerCycle操作; 1: 下电中; 2: 上电中 |
| FruCtrl.Id | None | U8 | 单Host FruCtrl主键 |
| FruCtrl.FruID | 0 | U8 | FRU设备号 |
| FruCtrl.PwrCycleDelaySeconds | 10 | U32 | PowerCycle下电后等待上电的间隔秒数 |
| FruCtrl.PwrStateBeforeACLost | None | Boolean | 记录AC掉电前该Host的电源状态（true=ON） |
| FruCtrl.BmcResetFlag | 0 | U8 | BMC复位标记（用于区分复位类型） |
| FruCtrl.PwrRestoreRecord | None | String[] | 通电开机策略例外记录 [Reason, Execute, EffectivePeriod, Priority] |
| FruCtrl.PwrOnLockedRecord | None | Dictionary | 上电锁记录表 appname_reason -> {appname, reason, locked, timeout} |
| FruCtrl.PowerOffLockedRecord | None | Dictionary | 下电锁记录表 appname_reason -> {appname, reason, locked, timeout} |
| FruCtrl.PowerOnTimeoutSeconds | 10 | U32 | 上电等待PG信号超时时间（秒），超时后触发长按强制上电 |
| FruCtrl.IsValid | True | Boolean | 该FruCtrl对象是否有效（无效对象不进行分发） |
| FruCtrl.ACPISystemPowerState | "" | String | ACPI系统电源状态 |
| FruCtrl.ACPIDevicePowerState | "" | String | ACPI设备电源状态 |
| RecordFault.FruID | 0 | U8 | 电源故障记录的FRU ID |
| RecordFault.IssueRecoredAcc | None | U8 | 电源故障触发记录寄存器（关联Accessor） |
| RecordFault.LatchRecoredAcc | None | U8 | 电源故障锁存记录寄存器（关联Accessor） |
| RecordFault.IsValid | True | Boolean | 该RecordFault对象是否有效 |
| PGSignal.FruID | 0 | U8 | PG信号对应的FRU ID |
| PGSignal.PowerGDState | None | U8 | PG信号硬件寄存器值（关联Scanner） |
| PGSignal.IsValid | True | Boolean | 该PGSignal对象是否有效 |
| PowerButton.FruID | 0 | U8 | 电源按钮对应的FRU ID |
| PowerButton.ShortPushButton | None | U8 | 短按按钮硬件寄存器（关联Accessor） |
| PowerButton.LongPushButton | None | U8 | 长按按钮硬件寄存器（关联Accessor） |
| PowerButton.IsValid | True | Boolean | 该PowerButton对象是否有效 |
| ACCycle.AC | None | U8 | AC断电控制寄存器（关联Accessor） |
| ACCycle.ACValue | 1 | U8 | 写入AC寄存器的有效值 |
| ACCycle.ACWp | None | U8 | AC写保护控制寄存器（关联Accessor） |
| ACCycle.ACWpValue | None | U8 | 写入ACWp寄存器的有效值 |
| Nmi.FruID | 0 | U8 | NMI对应的FRU ID |
| Nmi.NmiInt | None | U8 | NMI中断触发寄存器（关联Accessor） |
| Nmi.IsValid | True | Boolean | 该Nmi对象是否有效 |
| ForceReset.FruID | 0 | U8 | 强制复位对应的FRU ID |
| ForceReset.ForceRst | None | U8 | 强制复位触发寄存器（关联Accessor） |
| ForceReset.IsValid | True | Boolean | 该ForceReset对象是否有效 |
| ButtonEvt.Id | None | U8 | ButtonEvt主键 |
| ButtonEvt.PowerBtnLock | None | U8 | 电源按钮屏蔽寄存器（关联Accessor），1=屏蔽 |
| ButtonEvt.GetPowerBtnEvt | None | U8 | 电源按钮事件读取寄存器（关联Scanner） |
| ButtonEvt.SetPowerBtnEvt | None | U8 | 电源按钮事件清除寄存器（关联Accessor） |
| ButtonEvt.PowerBtnShield | None | U8 | 电源按钮防误触寄存器（关联Accessor），1=防误触开启 |
| ButtonEvt.PowerButtonShieldEnabled | False | Boolean | 防误触功能开关持久化属性 |
| SysReset.FruID | 0 | U8 | 系统复位对应的FRU ID |
| SysReset.GetSysRstDetected | None | U8 | 系统复位检测读取（关联Scanner），CPLD写1 |
| SysReset.SetSysRstDetected | None | U8 | 系统复位标志清除（关联Accessor），BMC写0 |
| SysReset.IsValid | True | Boolean | 该SysReset对象是否有效 |
| ThermTrip.FruID | 0 | U8 | ThermalTrip对应的FRU ID |
| ThermTrip.GetThermTrip | None | U8 | CPU1 ThermalTrip检测读取（关联Scanner） |
| ThermTrip.SetThermTrip | None | U8 | CPU1 ThermalTrip标志清除（关联Accessor） |
| ThermTrip.GetThermTrip2 | None | U8 | CPU2 ThermalTrip检测读取（关联Scanner） |
| ThermTrip.SetThermTrip2 | None | U8 | CPU2 ThermalTrip标志清除（关联Accessor） |
| ThermTrip.Actions | 1 | U8 | ThermalTrip后动作：0=NoAction, 1=PowerOn |
| ThermTrip.TimeDelaySeconds | 300 | U32 | ThermalTrip后延迟执行动作的秒数 |
| ThermTrip.IsValid | True | Boolean | 该ThermTrip对象是否有效 |
| SystemLockDown.SystemLockDownSupport | True | Boolean | 系统锁定功能是否支持 |
| SystemLockDown.SystemLockDownStatus | True | Boolean | 系统锁定当前状态 |
| PowerAction.FruID | 0 | U8 | PowerAction对应的FRU ID |
| PowerAction.PowerOnTimeoutFlag | None | U8 | 上电超时标记 |
| Multihost.HostType | None | String | 主机类型（"Multihost"表示多Host） |
| Multihost.HostCount | None | U8 | Host数量 |
| FruCtrlCapabilities.GlobalDomainSupported | None | Boolean | 是否支持全局域操作 |
| FruCtrlCapabilities.MultihostSupported | None | Boolean | 是否支持多Host |
| FruCtrlCapabilities.NMISupported | None | Boolean | 是否支持NMI |
| BmcStartFlag.Value | 255 | U8 | BMC启动标记，255=启动中, 0=就绪 |
| POH.POHEnable | None | Boolean | 使能记录通电时长 |
| POH.MinutesPerCount | None | U8 | 记录间隔分钟数 |
| POH.Counter | None | U32 | 通电时长计数器 |

## 7. 已实现创新点

**双状态机协同架构** `[PATENT:dual-state-machine]`
电源控制状态机（7 态）与热插拔状态机（M0-M7 八态）通过事件驱动松耦合协同工作。ctrl_state 在状态迁移动作中驱动 hotswap_state 的事件（FruInsertionCriteriaMet/FruActivated/FruDeactivated 等），hotswap_state 的状态变化通过 set_HotswapState 回写到 FruCtrl 属性。两套状态机均基于 Lua 协程实现，避免了回调地狱和锁竞争。这种设计将"正在做什么"（电源控制状态）和"外部的生命周期阶段"（热插拔状态）解耦，各自独立演化但通过事件协议保证最终一致性。

**链式队列调度器** `[PATENT:chain-queue-scheduler]`
chain_queue 自定义队列数据结构支持 push 时的条件去重（通过回调 cb(j, v) 判断是否相同元素，相同则覆盖而非追加）和 delete 时的中间元素删除。在 fructrl_proxy 中应用于错峰上电/重启/Cycle 三套任务队列：(1) 下电操作先删除对应 Host 在所有等待队列中的项，避免无意义的上电/重启；(2) 上电队列中上电锁未解锁的 Host 重新 push 到队尾而非丢弃，实现自动重试。

**错峰上电机制** `[PATENT:staggered-power-on]`
Multihost 架构下通过 ChassisFruCtrl.StaggeredPowerOnInterval 控制每个 Host 上电之间的间隔，避免多 Host 同时上电造成的电源浪涌。整机层面通过 fructrl_proxy 的队列调度串行化各 Host 操作；单 Host 层面在 pwr_restore 中通过 delay_for_off_peak 按 system_id 递增延迟（system_id-1 分钟），实现多机 AC 恢复时的自然错峰。

**分级延迟上电策略** `[PATENT:staged-poweron-delay]`
支持四种延迟模式：(1) DefaultDelay -- 机架服务器 2s 内随机延时或刀片按槽位延时；(2) HalfDelay -- 随机一半的服务器执行指定延时，其余立即上电；(3) FixedDelay -- 所有服务器执行指定固定延时；(4) RandomDelay -- 在 0 到指定上限之间随机延时。延迟精度为 0.1s。所有延迟模式均基于 math.randomseed(os.clock()) 种子保证不同服务器获取不同随机值。

**超时分时电源锁** `[PATENT:power-lock-timeout]`
电源锁支持两种模式：(1) 0xFFFF 特殊超时值代表永久锁（例如 IAM 鉴权未通过时），只能显式解锁；(2) 正常超时范围 10-3600s，每个锁项独立创建协程每秒递减计数，超时自动释放。锁记录持久化到 PwrOnLockedRecord/PowerOffLockedRecord 字典，BMC 复位后通过 restart_task 恢复超时任务。所有锁释放后自动清除 PwrOnLocked 标记，并通过 button_evt 联动更新面板按钮屏蔽状态。

**ThermalTrip 延时自动恢复** `[PATENT:thermal-trip-auto-recovery]`
CPU 高温触发 ThermalTrip 信号后，fructrl 支持配置延时自动上电恢复：(1) 通过 Actions 属性配置响应策略（0=NoAction, 1=PowerOn）；(2) 通过 TimeDelaySeconds 配置延时秒数（默认 300s）；(3) 上电前自动清除 ThermalTrip 标记和电源告警锁存。策略可通过 MDB 属性持久化修改，也可以通过 CSR 硬件寄存器覆盖兼容。

**BMC 复位类型感知的通电策略** `[PATENT:reset-aware-restore]`
区分 hard_reset（AC/整机复位）和 soft_reset（BMC 软复位），仅在 hard_reset 时执行通电开机策略。通过 mc_sys_info.get_reset_type() 获取复位类型，避免了 BMC 热重启时错误的上下电操作。同时检查是否有 PowerCycle 任务进行中且有策略例外（PowerOnStrategyExceptions），避免覆盖用户主动触发的操作。

## 8. 设计局限与改进方向

- **状态机缺乏超时保护**：ctrl_state 状态迁移（如 OningWaitingOff -> WaitingOff）通过 200ms 延迟后检查当前状态来实现，存在竞态条件风险。如果事件在延迟期间恰好到达，状态可能不一致。建议引入确定性的状态迁移协议（如阶段确认-应答模式）。
- **上电重试 3 次的策略硬编码**：poweron 失败后重试 3 次的数值直接写在 ctrl_state 动作代码中，无法按硬件平台差异化配置。建议将此策略参数化到模型配置中，允许不同平台设置不同的重试次数和间隔。
- **PowerCycle 状态恢复依赖持久化**：PowerCycle 进行中如果 BMC 复位，通过 Persistence 持久化的 PwrCycleType 恢复状态，但下电/上电阶段的状态（stage1 进行到哪一步）无法精确恢复，可能导致 cycle 中断后 Host 处于半上电状态。
- **Multihost 错峰仅按 system_id 顺序**：delay_for_off_peak 按 system_id - 1 分钟静态延迟，如果 Host 数量较多（如 8 个），最后一个 Host 需等待 7 分钟。缺少基于电力负载反馈的动态错峰策略，如检测到电力恢复稳定后提前结束延迟。
- **ACCycle 线程限制较粗暴**：通过全局变量 acdown_retry_times 限制最多 3 个并发 AC 操作，如果 3 次均失败则拒绝后续请求。缺少失败后的重试退避机制和失败原因的诊断信息出口。
- **panel 按钮事件轮询清除**：button_evt 通过 500ms 轮询 + 标志位 is_clear_button_pressed_event 来清除长按按钮事件，效率较低。建议改为事件驱动 + 看门狗定时器模式，在收到按钮释放信号时立即清除。
- **缺少电源操作的统一审计日志格式**：各处使用 log:operation 时格式不统一（有的用 'Set chassis to'，有的用 'Set FRU'），建议统一为结构化操作审计日志。
- **环境变量 ActiveMode 仅限特定芯片**：check_active_env_var 中通过 get_chip_name 判断芯片型号（仅'1712'和 hard_reset 时处理），如果新增芯片型号需要修改代码，建议将芯片列表配置化。
