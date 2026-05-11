---
component: power_mgmt
layer: mds_framework
category: power_subsystem
deps: [cjson, config_mgmt.customize_config, config_mgmt.server, customize_cfg, debug.client, device.circuit, device.power_configuration, device.power_mgmt, device.power_supplies, device.psu, device.psu_slot, external_interface.handler, ipmi, libsoc_adapter.sys_info, macros.fw_def, macros.log_def, macros.power_mgmt_enums, macros.psu_def, manufacture_app, mc.class, mc.class_mgnt, mc.initiator, mc.mdb.object_manage, mc.orm.object_manage, mc.orm.tasks, mc.singleton, mc.mdb.task_mgmt, mc.mdb.micro_component.reboot, mc.mdb.micro_component.config_manage, mc.mc_admin, mc.logging, mc.utils, power_mgmt.client, power_mgmt.ipmi, power_mgmt.service, skynet, utils.core, utils.vos, utils.file, worker.core]
consumed_by: [bmc.redfish.power_supplies, bmc.ipmi.power_mgmt, bmc.upgrade.power, bmc.chassis.power, bmc.thermal.fan_control, bmc.event_log.power_failure, bmc.performance.metrics, bmc.config_mgmt.customize, bmc.manufacture.power]
primary_lang: [lua]
oneliner: BMC 电源管理子系统，负责 PSU 全生命周期管理（监控/升级/校准/寿命预测）、双路供电电路监测、PDU 配电控制、AC 掉电事件感知与日志采集。
---

# power_mgmt — BMC 电源管理子系统

## 1. 职责概述

power_mgmt 是 openUBMC 的电源管理中枢组件，负责整机所有 PSU（电源模块）的全生命周期管理。组件以 skynet 服务进程形态运行，启动后通过 MDB 框架注册 OnePower/PsuSlot/PowerConfiguration/Circuit/PowerDistributionId 等资源接口，对外提供 Redfish/IPMI 标准的电源管控能力。核心职责包括：PSU 在位检测与健康监控、工作模式切换（Active/Standby）、深度休眠控制、输出限功率与电压设定、告警锁存、PSU 固件在线升级（支持 N+N 冗余场景下的单电源热升级）、电容/电池健康校准与寿命预测、AC 掉电事件感知与告警生成、PSU 黑匣子日志采集、双路供电电路类型和电压监测、以及整机风扇转速统一下发。组件同时管理配置的导入导出（如双路回切延时）和调试黑匣子 dump 服务。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| PowerSupplies | 提供 | MDB/D-Bus | 整机电源集合资源，含回切延时等全局属性 |
| Circuit | 提供 | MDB/D-Bus | 电路拓扑资源（Mains/Branch），含电压状态和相线类型 |
| PowerMgmt | 提供 | MDB/D-Bus | 电源管理全局状态（厂商/型号不匹配标志） |
| OnePower | 提供 | MDB/D-Bus | 单个 PSU 资源，含电气参数、状态、固件、电容、效率曲线等完整子接口 |
| OnePower.Metrics | 提供 | MDB/D-Bus | PSU 指标数据采集（健康、电压、电流、功率） |
| OnePower.OutputControl | 提供 | MDB/D-Bus | PSU 输出限功率点控制 |
| OnePower.Temperatures | 提供 | MDB/D-Bus | PSU 温度传感器读数 |
| OnePower.Status | 提供 | MDB/D-Bus | PSU 告警锁存控制与状态回读 |
| OnePower.EfficiencyCurve | 提供 | MDB/D-Bus | PSU 电源效率曲线数据 |
| OnePower.Metric | 提供 | MDB/D-Bus | PSU 能耗指标复位 |
| OnePower.Collector | 提供 | MDB/D-Bus | PSU 风扇转速/寄存器采集 |
| OnePower.Capacitor | 提供 | MDB/D-Bus | 电容校准控制、放电参数设定 |
| PowerConverter | 提供 | MDB/D-Bus | 电源转换器资源（与 OnePower 类似） |
| PowerConverter.Metrics | 提供 | MDB/D-Bus | 电源转换器指标数据 |
| PowerConverter.Temperatures | 提供 | MDB/D-Bus | 电源转换器温度 |
| PowerConverter.Status | 提供 | MDB/D-Bus | 电源转换器告警状态 |
| PowerConverter.Metric | 提供 | MDB/D-Bus | 电源转换器指标复位 |
| PowerConverter.BlackBox | 提供 | MDB/D-Bus | 电源转换器黑匣子数据 |
| Manufacture | 提供 | MDB/D-Bus | DftPowerSupply 制造资源接口 |
| Manufacture | 提供 | MDB/D-Bus | DftCanChannel 制造资源接口 |
| PowerDistribution | 提供 | MDB/D-Bus | PDU 配电设备资源 |
| TransferConfig | 提供 | MDB/D-Bus | 配电切换控制（双路供电主备切换） |
| PowerDistribution.Metrics | 提供 | MDB/D-Bus | 配电能耗指标（含复位） |
| cpower_mgmt (power_mgmt_app) | 导出 | Lua Module | 组件主控类，负责初始化编排与 RPC 方法注册 |
| add_event | 导出 | Lua Module | 电源故障事件生成（ServerPowerFailure） |
| capacitor_mgmt | 导出 | Lua Module | 电容校准与寿命预测引擎 |
| circuit_mgmt | 导出 | Lua Module | 电路信息更新管理器 |
| log_service | 导出 | Lua Module | AC 掉电感知、日志 dump、黑匣子采集 |
| metric_collect | 导出 | Lua Module | PSU 指标数据采集器 |
| parser_cfg | 导出 | Lua Module | 配置文件解析器 |
| power_distribution_mgmt | 导出 | Lua Module | PDU 配电管理器 |
| power_ipmi | 导出 | Lua Module | IPMI 电源命令注册与处理 |
| power_mgmt_bus | 导出 | Lua Module | 总线句柄单例 |
| power_mgmt_metric | 导出 | Lua Module | 整机功耗/额定功率聚合计算 |
| power_mgmt_utils | 导出 | Lua Module | 工具函数集（日志、配置、升级标志） |
| power_supplies_service | 导出 | Lua Module | 全局电源集合持久化服务 |
| power_upgrade | 导出 | Lua Module | PSU 固件升级状态机 |
| psu_service | 导出 | Lua Module | PSU 操作服务（模式/休眠/复位/锁存/风扇） |
| signal | 导出 | Lua Module | 升级信号监听与事件广播 |
| system_power | 导出 | Lua Module | 系统电源持久化配置（FRU、校准计时） |
| task_service | 导出 | Lua Module | 通用任务创建/更新/销毁 |
| lock_chip | 导出 | Lua Module | I2C 芯片加锁/解锁（多主访问互斥） |
| efficiency_curve | 导出 | Lua Module | 电源效率曲线对象构建器 |
| export_import_engine | 导出 | Lua Module | 配置导入导出引擎 |
| customize_config | 导出 | Lua Module | 定制化配置项导入导出实现 |
| server (config_mgmt) | 导出 | Lua Module | MDB 配置管理注册入口 |
| device 层模块 | 导出 | Lua Module | ORM 对象封装（circuit/power_configuration/power_mgmt/power_supplies/psu/psu_slot） |
| handler (external_interface) | 导出 | Lua Module | 对外初始化完成标志位管理 |

## 3. 内部模块

E:\openUBMC2\power_mgmt\src\service\
    └── main.lua  # skynet 服务入口，启动 BmcApp 并注册 .power_mgmt 服务

E:\openUBMC2\power_mgmt\src\lualib\
    ├── power_mgmt_app.lua  # 组件主控类：对象生命周期回调、RPC 方法注册、平滑重启、初始化编排
    ├── psu_service.lua  # PSU 操作服务：工作模式/休眠/复位/告警锁存/风扇转速/功率锁存/回切延时
    ├── power_upgrade.lua  # PSU 固件升级流程：监听升级信号、状态校验、逐电源升级编排
    ├── capacitor_mgmt.lua  # 电容校准引擎：系统条件校验、逐 PSU 校准执行、寿命预测任务
    ├── log_service.lua  # AC 掉电检测与日志：GPIO 信号订阅、时间戳记录、黑匣子采集、告警生成
    ├── power_ipmi.lua  # IPMI 命令处理：GetPowerSupplyInfo、SetPowerStatus、阈值传感器、FRU 配置
    ├── metric_collect.lua  # 指标采集：PSU 健康/电压/电流/功率数据项获取
    ├── circuit_mgmt.lua  # 电路监测：定时从 PSU 读取主备路电压类型与状态，更新 Circuit 对象
    ├── power_distribution_mgmt.lua  # 配电管理：PDU 对象注册与维护
    ├── signal.lua  # 信号中枢：监听升级信号和 FruCtrl 属性变化，分发回调
    ├── add_event.lua  # 事件生成器：构造并发送 ServerPowerFailure 告警事件
    ├── task_service.lua  # 通用任务服务：封装 task_mgmt 的创建/更新/销毁操作
    ├── lock_chip.lua  # 芯片锁：I2C 从设备锁机制，支持重试加锁/解锁
    ├── power_mgmt_metric.lua  # 整机功耗聚合：计算全 PSU 输入功耗总和与额定功率总和
    ├── power_mgmt_utils.lua  # 工具集：操作日志、频率限制日志、配置读取、升级标志位管理
    ├── power_mgmt_bus.lua  # 总线句柄：封装 skynet bus 的单例包装
    ├── power_supplies_service.lua  # 全局电源持久化：管理 RetransferDelaySeconds 的读写
    ├── system_power.lua  # 系统电源持久化：管理 PsuFruConfig 和 CalibrateAccumulatedTime
    ├── life_prediction_model.lua  # 寿命预测模型：基于放电深度/频率/温度档位的加权系数表
    ├── efficiency_curve.lua  # 效率曲线：PowerOutputEfficiencyCurve 对象构建
    ├── export_import_engine.lua  # 配置导入导出引擎：JSON 解析与分发
    ├── parser_cfg.lua  # 配置文件解析器
    ├── config_mgmt/
    │   ├── customize_config.lua  # 定制化配置项实现（回切延时校验与存取）
    │   └── server.lua  # MDB config_manage 回调注册入口，分发 import/export 请求
    ├── device/
    │   ├── psu.lua  # ORM 对象：OnePower，PSU 属性读取与命令下发
    │   ├── psu_slot.lua  # ORM 对象：PsuSlot，槽位 I2C 地址与芯片引用
    │   ├── power_configuration.lua  # ORM 对象：PowerConfiguration，单 PSU 升级支持与最小健康数
    │   ├── power_supplies.lua  # ORM 对象：PowerSupplies，全局升级状态
    │   ├── power_mgmt.lua  # ORM 对象：PowerMgmt，厂商/型号不匹配标志
    │   └── circuit.lua  # ORM 对象：Circuit，电路拓扑
    ├── external_interface/
    │   └── handler.lua  # 对外接口：获取 PowerState 和 init_ok 标志
    └── macros/
        ├── power_mgmt_enums.lua  # 枚举定义：锁类型、休眠模式、机框类型、错误码
        ├── psu_def.lua  # PSU 协议常量：复位标志、PMBus 协议定义
        └── fw_def.lua  # 固件升级常量：固件类型、升级超时

E:\openUBMC2\power_mgmt\src\debug\lualib\power_mgmt_mock\
    └── init.lua  # 调试 mock：创建调试 PSU 对象、dump 黑匣子任务

### 关键模块设计意图

- **power_mgmt_app.lua** — 组件主控类，是所有子模块的装配中心，负责对象生命周期回调绑定、RPC 方法注册、平滑重启准备、以及各子模块的初始化顺序编排；通过 `on_add_object`/`on_delete_object` 将 MDB 对象变动路由到对应的服务模块。

- **psu_service.lua** — PSU 操作的核心服务层，封装了对电源工作模式、休眠模式、复位、告警锁存等命令的下发逻辑，同时包含升级冲突保护、N+N 冗余校验、60 秒复位冷却期等关键安全策略。

- **power_upgrade.lua** — PSU 固件升级状态机，通过 signal 模块监听系统升级信号（Prepare/Process/Finish），在升级流程中执行芯片加锁、健康电源数量校验、逐电源升级与状态回滚等操作。

- **capacitor_mgmt.lua** — 电容/电池健康管理引擎，通过累计运行时间触发校准任务，在校准前校验系统功耗窗口和电源在位健康状态，执行逐 PSU 放电校准；同时内嵌基于多维档位的寿命预测模型。

- **log_service.lua** — AC 掉电全链路感知模块，通过双路径（GPIO 信号订阅 + 持久化标志轮询）检测掉电事件，计算掉电时间戳并生成 ServerPowerFailure 告警，同步触发黑匣子日志采集。

- **power_ipmi.lua** — IPMI 标准命令适配层，将标准的 GetPowerSupplyInfo/SetPowerStatus/GetThresholdSensorReading 等 IPMI 命令映射到内部 PSU 属性读取和服务调用。

- **signal.lua** — 信号发布-订阅中枢，监听 UpdateService 的升级 Prepare/Process/Finish 信号和 FruCtrl 的属性变化，通过回调表实现一对多分发，支持按属性名过滤触发。

- **circuit_mgmt.lua** — 电路信息定时采集器，从 PSU 读取主备路输入电压类型和状态，判别交流/直流并自动设置 Circuit 对象的 PhaseWiringType（如 ThreePhase5Wire）和 NominalVoltage（如 DC240V）。

- **lock_chip.lua** — 多主 I2C 总线互斥锁工具，在 PSU 固件升级等关键操作前对 I2C 芯片加锁（默认 10 分钟超时），支持最多 60 次重试，防止并发访问导致数据错误。

- **life_prediction_model.lua** — 电容器寿命预测数学模型，基于放电深度 5 档、放电频率 6 档、温度 8 档共 240 个组合的加权系数表，通过公式「寿命 = 2.6 亿 - 加权系数乘积累计放电次数」计算剩余寿命。

- **config_mgmt/ (customize_config + server)** — 定制化配置的导入导出链路，server 注册为 MDB config_manage 的回调入口，customize_config 实现具体配置项（如回切延时）的校验与存取。

- **metric_collect.lua** — PSU 指标采集器，为 D-Bus Metrics 接口提供标准化的分类-标识-指标名三元组及数据采集方法。

- **main.lua** — skynet 服务入口，启动 sd_bus 和 .power_mgmt 服务，实例化 BmcApp 并可选挂载 manufacture_app 扩展。

## 4. 数据流

```
┌──────────────────────────────────────────────────────────────────────┐
│                          外部请求入口                                │
│  Redfish API  │  IPMI CMD  │  Upgrade Service  │  Config Import     │
└──────┬────────┴─────┬──────┴──────┬────────────┴──────┬─────────────┘
       │              │             │                   │
       ▼              ▼             ▼                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│              power_mgmt_app (RPC 路由 / 回调分发)                    │
│  register_rpc_methods() │ on_add/del_object() │ init()              │
└──────┬──────────────────┬──────────────────┬────────────────────────┘
       │                  │                  │
       ▼                  ▼                  ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────────┐
│ psu_service  │  │power_upgrade │  │ capacitor_mgmt   │
│ 工作模式/休眠│  │ 升级状态机   │  │ 校准/寿命预测     │
│ 复位/告警锁存│  │ 芯片锁/校验  │  │ 系统功耗校验     │
└──────┬───────┘  └──────┬───────┘  └────────┬─────────┘
       │                 │                   │
       ▼                 ▼                   ▼
┌──────────────────────────────────────────────────────────────────────┐
│                     device 层 (ORM 对象封装)                         │
│  psu.lua  │  psu_slot.lua  │  power_configuration.lua               │
│  circuit.lua  │  power_supplies.lua  │  power_mgmt.lua              │
└──────┬──────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────────┐
│                  硬件抽象层 (I2C / PMBus / GPIO)                     │
│  PSU 寄存器读写  │  GPIO 中断 (AC_LOST)  │  I2C 芯片锁              │
└──────────────────────────────────────────────────────────────────────┘
       │
       ▼
┌──────────────────────────────────────────────────────────────────────┐
│                         外部输出                                     │
│  MDB/D-Bus 属性变更  │  Event (告警)  │  Log (黑匣子/dump)  │ Metrics│
└──────────────────────────────────────────────────────────────────────┘
```

数据流说明：
1. **Redfish/IPMI 请求路径**：外部请求经 MDB RPC 框架路由到 `power_mgmt_app` 注册的 Impl 方法，方法内部从 `c_psu_object.collection` 查找目标 PSU ORM 对象，调用 `psu_service` 的对应操作函数（如 set_power_work_mode），psu_service 执行安全策略校验后通过 `psu_obj:set_work_mode()` 下发硬件命令。
2. **PSU 升级路径**：升级信号由 `signal` 模块接收 → 回调 `power_upgrade` 的 prepare/process/finish 阶段 → process 阶段通过 `lock_chip` 对 I2C 芯片加锁 → 校验健康电源数量 → 逐槽位通过 `psu_obj` 下发升级命令 → finish 阶段清理状态。
3. **电容校准路径**：`capacitor_mgmt` 定时累计运行时间 → 达到检测周期后校验系统平均功耗在额定 30%-80% 窗口 → 校验所有 PSU 健康/非休眠/非升级中 → 逐 PSU 下发校准命令 → 成功数 > 80% 记为整体成功。
4. **AC 掉电路径**：`log_service` 通过 GPIO 信号订阅和持久化文件轮询双路径检测 → 计算掉电时刻 → 生成 ServerPowerFailure 事件 → 触发 PSU 黑匣子采集 → 写入维护日志。
5. **配置导入导出路径**：外部导入请求 → `config_mgmt/server.on_import()` → 按 data_type 分发到 `customize_config.on_import()` → 校验并写入具体配置项（如回切延时） → 持久化到 ORM 数据库。

## 5. 依赖关系

### 上游依赖（本组件依赖的模块）

```
← cjson                          # JSON 编解码（配置导入导出、事件消息）
← config_mgmt.customize_config   # 定制化配置存取接口
← config_mgmt.server            # MDB 配置管理回调注册
← customize_cfg                  # 平台定制化配置引擎
← debug.client                   # 调试客户端接口（性能采集）
← device.circuit                 # Circuit ORM 对象
← device.power_configuration     # PowerConfiguration ORM 对象
← device.power_mgmt             # PowerMgmt ORM 对象
← device.power_supplies         # PowerSupplies ORM 对象
← device.psu                    # OnePower ORM 对象（PSU 属性/命令）
← device.psu_slot               # PsuSlot ORM 对象（槽位 I2C 地址）
← external_interface.handler    # 对外初始化完成标志
← ipmi                          # IPMI 协议栈（命令注册/cc 码）
← libsoc_adapter.sys_info       # 系统信息（BMC 复位原因）
← macros.fw_def                 # 固件升级常量
← macros.log_def                # 日志常量（黑匣子行长度）
← macros.power_mgmt_enums       # 枚举定义（锁/休眠/机框/错误码）
← macros.psu_def                # PSU 协议常量
← manufacture_app               # 制造应用扩展（可选挂载）
← mc.class / mc.singleton       # 框架基础（类/单例）
← mc.class_mgnt                 # 类管理（对象移除）
← mc.initiator                  # 操作审计上下文
← mc.mdb.object_manage          # MDB 对象生命周期事件（add/del）
← mc.orm.object_manage          # ORM 对象管理
← mc.orm.tasks                  # ORM 任务对象
← mc.mdb.task_mgmt              # MDB 任务管理
← mc.mdb.micro_component.reboot # 平滑重启回调
← mc.mdb.micro_component.config_manage # 配置管理回调
← mc.mc_admin                   # 依赖校验
← mc.logging                    # 日志框架
← mc.utils                      # 通用工具函数
← skynet                        # 协程调度/sleep/fork/timeout
← utils.core / utils.vos / utils.file  # 系统工具层
← worker.core                   # 后台工作线程
← power_mgmt.client             # 自动生成的 MDB 客户端（RPC/Signal）
← power_mgmt.ipmi               # IPMI 请求/响应消息结构定义
← power_mgmt.service            # 自动生成的 MDB 服务端基类
```

### 下游消费者

```
→ bmc.redfish.power_supplies    # Redfish PowerSupplies 资源（PSU 状态/属性查询）
→ bmc.redfish.circuit           # Redfish Circuit 资源（电路拓扑/电压状态）
→ bmc.redfish.power_distribution # Redfish PowerDistribution 资源（PDU 配电信息）
→ bmc.ipmi.power_mgmt           # IPMI 电源命令（GetPowerSupplyInfo/SetPowerStatus）
→ bmc.upgrade.power             # PSU 固件升级服务（升级信号来源也是消费者）
→ bmc.chassis.power             # Chassis 电源状态聚合（PowerState 查询）
→ bmc.thermal.fan_control       # 风扇控制（PSU 风扇转速统一下发）
→ bmc.event_log.power_failure   # 电源故障事件（ServerPowerFailure 告警订阅）
→ bmc.performance.metrics       # 性能指标采集（PSU 电气参数 metrics）
→ bmc.config_mgmt.customize     # 定制化配置管理（回切延时导入导出）
→ bmc.manufacture.power         # 制造场景（DftPowerSupply/DftCanChannel 接口）
→ bmc.mem_collect               # 内存分配信息采集（可选，通过 starter 组件）
```

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| PowerSupplies.Id | None | U8 | 电源集合实例 ID（固定为 1） |
| PowerSupplies.RetransferDelaySeconds | 1800 | U32 | 双路供电故障恢复后的回切延时秒数（范围 10-16200） |
| OnePower.PhysicalInterface | None | String | PSU 物理接口类型标识 |
| OnePower.RefFrudata | None | U8[] | 关联的 FRU 数据引用 |
| OnePower.UnsupportedProperties | None | String[] | 本 PSU 不支持的可选属性列表 |
| OnePower.AlarmStatus | None | U32 | PSU 报警状态位图 |
| OnePower.PreAlarmStatus | None | U32 | PSU 预报警状态位图 |
| OnePower.RefSMCChip | None | U8[] | PSU 关联的 SMC 芯片引用 |
| OnePower.UpgradeSupported | True | Boolean | 该 PSU 是否支持固件升级 |
| OnePower.InputState | None | U8 | PSU 输入端状态 |
| PowerConverter.PhysicalInterface | None | String | 电源转换器物理接口 |
| PowerConverter.RefFrudata | None | U8[] | 电源转换器 FRU 数据引用 |
| PowerConverter.UnsupportedProperties | None | String[] | 电源转换器不支持属性列表 |
| PowerConverter.AlarmStatus | None | U32 | 电源转换器报警状态 |
| PowerConverter.PreAlarmStatus | None | U32 | 电源转换器预报警状态 |
| PowerConverter.RefSMCChip | None | U8[] | 电源转换器关联芯片引用 |
| PsuSlot.SlotNumber | None | U8 | PSU 槽位号（1-based） |
| PsuSlot.SlotI2cAddr | None | U8 | 槽位 PMBus 通信 I2C 地址 |
| PsuSlot.FruI2cAddr | None | U8 | 槽位 FRU EEPROM I2C 地址 |
| PsuSlot.Presence | 255 | U8 | PSU 在位状态（1=在位, 0=不在位, 255=未知） |
| PsuSlot.I2cChip | None | U8[] | I2C 总线芯片引用列表 |
| PsuSlot.PsuChip | None | U8[] | PSU 主通信芯片引用 |
| PsuSlot.PsuBackupChip | None | U8[] | PSU 备份通信芯片引用 |
| PsuSlot.FruChip | None | U8[] | FRU 芯片引用 |
| PsuSlot.OutputState | None | U8 | PSU 输出状态（0=Off, 1=On） |
| PsuSlot.FruSource | None | U8 | FRU 信息来源（0=Hardware EEPROM, 1=Software 静态配置） |
| AclostRecordTable.Id | None | String | AC 掉电记录标识 |
| AclostRecordTable.CurTime | None | U32 | 上次记录的系统时间（Unix 时间戳） |
| AclostRecordTable.CurTimeSource | None | String | 时间来源（"gpio" 或空字符串） |
| AclostRecordTable.Flag | None | U32 | AC 掉电标记（非零表示发生掉电） |
| AclostRecordTable.ResetFlag | 0 | U8 | BMC 复位类型标记（0=AC 上电, 非0=热复位） |
| AclostRecordTable.ShieldAclostEventRecord | 255 | U8 | CPLD 升级导致的 AC 重启屏蔽标志（1=屏蔽, 0=正常记录） |
| PowerConfiguration.SinglePsuSupport | 0 | U8 | 是否支持单电源升级（1=支持, 0=不支持） |
| PowerConfiguration.Id | 1 | U8 | 电源配置实例 ID |
| PowerConfiguration.MinAvailablePSUCountForUpgrade | 255 | U8 | 升级所需的最小在位健康 PSU 数（255=N+N 冗余模式, 其余为指定数量） |
| SystemPower.Id | SystemPower | String | 系统电源配置标识 |
| SystemPower.PsuFruConfig | 0 | U32 | PSU FRU 版本信息来源配置（0=Hardware EEPROM, 1=Software 静态配置） |
| SystemPower.CalibrateAccumulatedTime | 0 | U32 | 电容/电池校准功能累计等待时间（秒） |
| PowerOutputEfficiencyCurve.Position | None | String | 效率曲线归属的 PSU 槽位标识 |
| PowerOutputEfficiencyCurve.PartNumber | None | String | PSU 物料编码 |
| PowerOutputEfficiencyCurve.InputVoltage | None | U16 | 额定输入电压 |
| PowerOutputEfficiencyCurve.LoadPercentRange | None | U8[] | 负载百分比区段定义 |
| PowerOutputEfficiencyCurve.EfficiencyCurve | None | Double[] | 效率曲线数值序列 |
| PowerOutputEfficiencyCurve.PowerLevel | N/A | String | 功率等级标识 |

## 7. 已实现创新点

- [PATENT:aclost-dual-path-detection] AC 掉电双路径感知机制 — 同时使用 GPIO 硬件中断信号订阅和持久化文件定时轮询两条路径检测 AC 掉电事件，GPIO 路径保证实时性，轮询路径提供兜底容错。掉电时间戳推算采用启发式算法（区分 GPIO 触发与轮询发现、超 10 分钟的历史记录使用历史时间+5 分钟推定、小于 10 分钟使用当前时间-3 分钟推定）。见 `log_service.lua:subscribe_aclost_signal()`, `log_service.lua:aclost_check_task()`, `log_service.lua:cal_ac_timestamps()`。

- [PATENT:capacitor-lifespan-model] 电容器多维寿命预测模型 — 基于放电深度（5 档）、放电频率（6 档）、工作温度（8 档）三个维度共 240 个组合的加权系数矩阵，通过逐档位读取 PSU 内部的放电次数累加器，以公式「剩余寿命 = 2.6 亿次 - SUM(各档位放电次数 x 档位系数)」预测电容器剩余寿命。见 `life_prediction_model.lua`, `capacitor_mgmt.lua:predicted_lifespan()`。

- [PATENT:psu-hot-upgrade-redundancy] PSU 固件热升级 N+N 冗余保护策略 — 升级过程通过 PowerConfiguration 配置的最小健康 PSU 数量进行校验，若在位健康 PSU 少于要求则拒绝升级；升级前对 I2C 芯片加锁防并发冲突；升级期间暂停 PSM 监控和风扇转速下发，避免升级过程中的通信冲突；60 秒内禁止连续复位；支持单电源升级标记检查。见 `power_upgrade.lua`, `psu_service.lua:check_ps_num_exclude_ps()`。

- [PATENT:capacitor-calibrate-window] 电容校准系统功耗窗口校验 — 校准前使用 60 个采样点的滑动窗口计算系统平均功耗，要求平均功耗落在额定总功率的 30%-80% 区间，确保校准期间整机负载适中不会因放电导致掉电；校准执行时二次校验瞬时功耗条件；逐 PSU 间隔 15 秒顺序执行避免同时放电；成功数超过总数 80% 判定为整体校准通过。见 `capacitor_mgmt.lua:check_system_averagepower_condition()`, `capacitor_mgmt.lua:capaticors_calibrate_execute()`。

- [PATENT:chip-lock-retry-mechanism] I2C 芯片锁重试机制 — 对 I2C 从设备芯片提供带重试的加锁/解锁机制，默认重试 60 次（间隔 100ms），加锁默认超时 10 分钟。锁状态根据 LockStatus 属性智能判断是否需要实际下发锁命令，避免无效操作。见 `lock_chip.lua:retry_lock_chip()`, `lock_chip.lua:retry_unlock_chip()`。

## 8. 设计局限与改进方向

### 当前方案局限

1. **寿命预测模型系数多为零值** — `life_prediction_model.lua` 中的加权系数矩阵绝大多数表项为 0，仅一个区域有非零实验值，说明模型处于早期验证阶段，预测精度有限，目前主要依赖电容厂商提供的理论值而未结合大量实测老化数据标定。

2. **电容校准仅支持机框场景** — 电容校准和寿命预测功能在 `capacitor_mgmt:init()` 中通过 `software_type == CABINET` 硬编码限制，仅对机框类型设备启用，通用机架式服务器场景无法受益于该功能，降低了代码复用性。

3. **轮询式数据同步开销较大** — 功率锁存（1 秒一次）、回切延时同步（60 秒一次）、电路信息更新（60 秒一次）、AC 掉电检测（2 秒一次）均采用 skynet.sleep 轮询方式，当 PSU 数量较多时会产生持续的 CPU 和 I2C 总线开销，不如事件驱动高效。

4. **缺少统一的电源策略决策层** — 各模块（休眠、升级、校准、配电切换）各自维护安全策略逻辑，缺乏一个集中的电源策略管理器来统一编排所有电源状态变更操作，存在策略冲突风险（如校准时可能并发处理升级请求）。

5. **错误处理粒度不一致** — 部分函数返回 `E_OK/E_FAILED` 约定，部分直接使用 error() 抛异常，部分返回错误枚举字符串，调用方需要适配多种错误模式，增加了维护复杂度。

### 改进方向

1. **[PATENT:model-self-calibration]** 寿命预测模型在线自校准 — 将预测寿命与实际 PSU 更换记录进行对比，使用在线学习算法自适应调整模型系数矩阵，提供模型置信度评估。当预测偏差超过阈值时自动触发模型参数重标定请求，逐步提高预测精度。

2. **[PATENT:event-driven-psu-state]** PSU 状态事件驱动架构改造 — 将当前的轮询循环（功率锁存、延时同步、AC 检测）改为基于 MDB Signal 订阅和硬件中断的事件驱动模式，仅在状态实际变化时触发处理逻辑，降低 I2C 总线负载和 CPU 空转开销。

3. **[PATENT:unified-power-policy]** 统一电源策略管理引擎 — 设计一个集中的电源状态机（PowerPolicy），维护每个 PSU 的状态锁（空闲/休眠中/升级中/校准中/复位中），所有操作必须先获取对应状态锁，引擎负责冲突检测和排队调度，消除模块间的策略竞争。

4. **[PATENT:power-capping-hierarchical]** 分层功率封顶机制 — 在现有 PSU 级输出限功率基础之上，扩展支持整机级功耗封顶（Chassis PowerCap），通过监测系统功耗与封顶阈值的差值，动态调整各 PSU 的输出限制或调整 CPU/GPU 功耗预算，实现数据中心级的能效管理。

5. **[PATENT:psu-digital-twin]** PSU 数字孪生模型 — 基于历史运行数据（电压/电流/温度/风扇转速时序）构建 PSU 的数字孪生模型，支持退化趋势预测、异常检测（偏离模型基准超过阈值告警）、以及基于相似度匹配的同类故障预测，实现从被动告警到主动预防的转变。
