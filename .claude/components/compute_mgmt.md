---
component: compute_mgmt
layer: mds_framework
category: compute_resource_management
deps: [compute_mgmt.service, ipmi, ipmi.enums, lib.cpu_comm.cmd_config_base, lib.cpu_comm.def, lib.cpu_comm.driver_base, lib.cpu_comm.intel.cmd_config_intel_whitley, mc.bitstring, mc.class, mc.logging, mc.mdb.object_manage, mc.mdb.subscribe_signal, mc.orm.object, mc.orm.object_manage, mc.orm.tasks, mc.signal, mc.singleton, mc.service_app_base, persistence.persist_client_lib, sd_bus.org_freedesktop_dbus, skynet, skynet.manager]
consumed_by: [hw_discovery, chassis_mgmt, thermal_mgmt, bios, firmware_update, diagnose]
primary_lang: [lua]
---

# compute_mgmt -- 计算资源管理服务

## 1. 职责概述

compute_mgmt 是 BMC 固件中负责计算资源管理的核心服务组件。它通过 MDB/D-Bus 框架向上层暴露符合 Redfish 模型的 CPU、Memory、PMU（Platform Management Unit）三类硬件资源，同时向下通过 IPMI/PECI 等带外协议与 CPU 通信驱动层交互，完成硬件状态采集、故障诊断和指标监控。

**核心职责：**

1. **CPU 资源建模与监控**：管理 Processor 和 CPUMetrics 两类 MDB 对象，提供 CPU 在位状态、温度（DTS/Tjmax）、功耗、频率、缓存、故障告警（CATERR / DiagnosticFault / PredictiveFault / ProcessorHot / ThermalTrip）等属性的采集与上报。
2. **Memory 资源建模与监控**：管理 Memory 和 MemoryMetrics 两类 MDB 对象，覆盖 DIMM 在位、温度、容量、速率、厂商信息、HBM Logic/DRAM 温度、PMIC 错误、故障告警等属性。
3. **PMU 管理与驱动调度**：管理 Pmu MDB 对象，根据 PmuType 动态加载对应平台的 CPU 通信驱动（当前支持基类 driver_base 和 Intel driver_intel），周期轮询 PMU 状态，提供 PCIe VID/DID 查询和 PMU 复位能力。
4. **Metric 采集框架集成**：CPU / Memory / CPUMetrics / MemoryMetrics 四类资源均挂载 `bmc.kepler.Metric` 接口，支持 GetData / GetItems / SynDataAcquisitionEnable / CollectSignal 等标准采集协议。
5. **持久化与故障保护**：CPU 的 DiagnosticFault / PredictiveFault、Memory 的 DiagnosticFault / PredictiveFault / DramManufacturer / ChipBitWidth、PMU 的 Status 等关键属性通过 persistence 组件做断电保护。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| bmc.kepler.Systems.Processor | 提供 | MDB/D-Bus | CPU 基础属性（Name, Presence, Architecture, Manufacturer, Model, SN, ThermalTrip, Health, Replaceable 等 18 个属性） |
| bmc.kepler.Systems.Processor.CPU | 提供 | MDB/D-Bus | CPU 运行时属性（TemperatureCelsius, PowerWatt, DiagnosticFault, PredictiveFault, CATERR, ProcessorHot, CurrentSpeedMHz, TotalCores 等 28 个属性） |
| bmc.kepler.Metric (CPU) | 提供 | MDB/D-Bus | CPU 采集接口（GetData / GetItems / SynDataAcquisitionEnable / CollectSignal） |
| bmc.kepler.Inventory.Hardware (CPU) | 提供 | MDB/D-Bus | CPU 硬件资产信息（FirmwareVersion, Manufacturer, PartNumber, Model, AssetTag, UUID 等） |
| bmc.kepler.Systems.Processor.MemorySummary.Metrics | 提供 | MDB/D-Bus | CPU 下挂内存总功耗（PowerWatts） |
| bmc.kepler.Object.Properties | 提供 | MDB/D-Bus | 对象元信息（ClassName, ObjectName, ObjectIdentifier） |
| bmc.kepler.Systems.Processor.ProcessorMetrics | 提供 | MDB/D-Bus | CPUMetrics 聚合指标（BandwidthPercent, BandwidthThresholdPercent, ConsumedPowerWatt），方法（SetBandwidthThreshold / GetBandwidthHistory / ClearBandwidthHistory） |
| bmc.kepler.Metric (CPUMetrics) | 提供 | MDB/D-Bus | CPUMetrics 采集接口 |
| bmc.kepler.Systems.Memory | 提供 | MDB/D-Bus | Memory 基础属性（Name, Presence, CpuId, NodeId, ChannelId, DimmId, Manufacturer, CapacityMiB, TemperatureCelsius, DiagnosticFault 等 42 个属性） |
| bmc.kepler.Metric (Memory) | 提供 | MDB/D-Bus | Memory 采集接口 |
| bmc.kepler.Systems.HBM | 提供 | MDB/D-Bus | HBM 温度属性（LogicTemperatureCelsius, DRAMTemperatureCelsius） |
| bmc.kepler.Inventory.Hardware (Memory) | 提供 | MDB/D-Bus | Memory 硬件资产信息 |
| bmc.kepler.Systems.Memory.Fault | 提供 | MDB/D-Bus | Memory 故障属性（PMICError） |
| bmc.kepler.Systems.Memory.MemoryMetrics | 提供 | MDB/D-Bus | MemoryMetrics 聚合指标（BandwidthPercent, ConsumedPowerWatt, TotalSystemMemoryGiB 等 6 个属性），方法（SetBandwidthThreshold / GetBandwidthHistory / ClearBandwidthHistory） |
| bmc.kepler.Metric (MemoryMetrics) | 提供 | MDB/D-Bus | MemoryMetrics 采集接口 |
| bmc.kepler.Systems.Pmu | 提供 | MDB/D-Bus | PMU 属性（SystemId, Status, PmuType, SFPMaxTemperature, PmuVersion），方法（Reset / GetPcieVidDid / GetPcieSubVidDid） |
| compute_mgmt_app | 导出 | Lua Module | 应用主类，继承 compute_mgmt.service，负责 ORM 初始化、signals 创建、PMU 服务启动。见 `src/lualib/compute_mgmt_app.lua` |
| singleton(signals) | 导出 | Lua Module | 全局信号单例，提供 cpu_comm_driver_ready_sig 用于跨模块协调。见 `src/lualib/signals.lua` |
| singleton(c_pmu_service) | 导出 | Lua Module | PMU 查询服务单例，提供 get_pmu_status(system_id) 方法。见 `src/lualib/pmu_service/pmu_service.lua` |
| c_pmu | 导出 | Lua Module | PMU ORM 类，继承 c_object('Pmu')，管理驱动加载和状态轮询。见 `src/lualib/pmu_service/class/pmu.lua` |
| cmd | 导出 | Lua Module | 标准 IPMI 命令配置表（get_device_id, get_sensor_reading, extends）。见 `src/lualib/lib/cpu_comm/cmd_config_base.lua` |
| def | 导出 | Lua Module | 返回码常量定义（SUCCESS=0, ERROR=1, UNKNOWN_CMD=2）。见 `src/lualib/lib/cpu_comm/def.lua` |
| driver_base | 导出 | Lua Module | CPU 通信驱动基类，提供 IPMI 请求和命令调度框架。见 `src/lualib/lib/cpu_comm/driver_base.lua` |
| cmd (Eagle) | 导出 | Lua Module | Eagle 平台命令配置（当前继承 Whitley，无额外命令）。见 `src/lualib/lib/cpu_comm/intel/cmd_config_intel_eagle.lua` |
| cmd (Whitley) | 导出 | Lua Module | Whitley 平台 OEM 命令（get_cpu_and_memory_temperature, get_cpu_temp_dts, get_cpu_temp_tjmax, get_pmu_status）。见 `src/lualib/lib/cpu_comm/intel/cmd_config_intel_whitley.lua` |
| driver_intel | 导出 | Lua Module | Intel 驱动，继承 driver_base，增加 PECI 协议注册（暂未实现）。见 `src/lualib/lib/cpu_comm/intel/driver_intel.lua` |

## 3. 内部模块

```
E:\openUBMC2\compute_mgmt\src\lualib\
    ├── compute_mgmt_app.lua  # 应用主类，继承自自动生成的 service，组装 ORM + signals + pmu_service
    └── signals.lua  # 全局信号单例，定义 cpu_comm_driver_ready_sig

E:\openUBMC2\compute_mgmt\src\lualib\lib\cpu_comm\
    ├── cmd_config_base.lua  # 标准 IPMI 命令定义 + extends 继承机制
    ├── def.lua  # 返回码常量
    └── driver_base.lua  # 驱动基类：IPMI 请求 + 命令调度框架

E:\openUBMC2\compute_mgmt\src\lualib\lib\cpu_comm\intel\
    ├── cmd_config_intel_eagle.lua  # Eagle 平台命令配置（继承 Whitley）
    ├── cmd_config_intel_whitley.lua  # Whitley 平台 OEM IPMI 命令
    └── driver_intel.lua  # Intel 驱动实现（IPMI + PECI 双协议）

E:\openUBMC2\compute_mgmt\src\lualib\pmu_service\
    └── pmu_service.lua  # PMU 查询服务单例

E:\openUBMC2\compute_mgmt\src\lualib\pmu_service\class\
    └── pmu.lua  # PMU ORM 类：驱动动态加载 + 周期状态轮询

E:\openUBMC2\compute_mgmt\src\service\
    └── main.lua  # skynet 服务入口

E:\openUBMC2\compute_mgmt\gen\compute_mgmt\
    ├── service.lua  # [自动生成] MDB 对象注册、CreateXXX 工厂方法、Metric 采集信号、持久化
    ├── client.lua  # [自动生成] D-Bus 客户端骨架
    ├── db.lua  # [自动生成] 数据库表结构定义（t_cpu_info / t_memory_info / t_pmu_info）
    ├── orm_classes.lua  # [自动生成] ORM 类注册
    └── json_types/  # [自动生成] 各接口的类型定义与校验器

E:\openUBMC2\compute_mgmt\gen\class\
    ├── model.lua  # [自动生成] MDB 属性/方法/信号配置、对象工厂、权限控制
    └── types/  # [自动生成] 自定义属性类型定义
```


### compute_mgmt_app.lua
- `compute_mgmt:ctor()` :26
- `compute_mgmt:init()` :39
- **设计意图**：作为应用层入口组装三大子系统 -- (1) `signals` 提供跨模块信号通道（PMU 驱动就绪通知）；(2) `orm_object_manage` 管理 ORM 对象生命周期并与持久化对接；(3) `c_pmu_service` 为外部提供 PMU 状态查询能力。`init()` 中注册 MDB 对象增删回调，便于跟踪资源树变化。

### signals.lua
- `signals:ctor()` :7
- `signals:init()` :11
- **设计意图**：全局唯一的信号总线，解决 PMU 驱动初始化与依赖任务之间的时序协调问题。`cpu_comm_driver_ready_sig` 在驱动动态加载完成后发射，等待该信号的任务（如 BIOS 通信、诊断采集）方可安全启动。

### main.lua
- `CMD.exit()` :23
- **设计意图**：skynet 服务入口。通过 `skynet.uniqueservice('sd_bus')` 确保 D-Bus 服务单例存在，`skynet.register('compute_mgmt')` 注册服务名，`pcall(compute_mgmt_app.new)` 创建应用实例。`skynet.dispatch` 分发 CMD 命令（当前仅支持 exit）。

### pmu_service.lua
- `c_pmu_service:ctor(db, bus)` :9
- `c_pmu_service:init()` :15
- `c_pmu_service:get_pmu_status(system_id)` :19
- **设计意图**：PMU 查询服务的薄封装层。通过 `c_pmu.collection:fold` 遍历所有 PMU ORM 对象，按 SystemId 匹配返回当前状态值。以 singleton 导出，供其他组件（如 hw_discovery、diagnose）调用。

### pmu.lua
- `c_pmu:ctor()` :10
- `c_pmu:init()` :17
- `c_pmu:start()` :25
- `c_pmu:cpu_comm_driver_init()` :44
- `c_pmu:update_pmu_status()` :65
- **设计意图**：PMU ORM 类的核心逻辑。`init()` 阶段注册 MDB 对象并绑定 `on_add_object_complete` 信号以触发 `start()`。`start()` 中通过 `cpu_comm_driver_init()` 按 PmuType 动态 require 驱动实现（当前映射：0→driver_base, 1→driver_intel），成功后发射 `cpu_comm_driver_ready_sig` 信号，并启动 2000ms 周期的 `update_pmu_status` 轮询任务，通过驱动命令链获取 ME 状态（NORMAL/RECOVER）。

### driver_base.lua
- `driver_base:ctor(bus)` :12
- `driver_base:init()` :16
- `driver_base:cmd_config_init()` :26
- `driver_base.ipmi_request(self, cmd_desc, msg)` :53
- `driver_base:call(cmd_name, params, pre_cmd)` :67
- `driver_base:cmd_call(cmd_name, params, pre_cmd)` :79
- **设计意图**：CPU 通信驱动的抽象基类，定义了一套声明式命令调度框架。核心执行链为：`call → cmd_call → request_process → (dependency chain 递归) → protocol_callback → response_process → result`。命令通过 cmd_config 表声明式配置（protocol / struct_req / struct_resp / dependency / request_process / response_process），框架自动完成 IPMI 请求组装、字节流解析、依赖命令递归调用和错误处理。`protocol_callbacks` 表支持多协议注册（IPMI/PECI/...），扩展新协议只需增加回调即可。

### driver_intel.lua
- `driver_intel:init()` :10
- `driver_intel:cmd_config_init()` :19
- `driver_intel:peci_request()` :23
- **设计意图**：Intel 平台的驱动实现，继承 driver_base。`init()` 中覆盖 `protocol_callbacks` 保留父类 IPMI 回调并注册 PECI 回调（当前为 stub）。`cmd_config_init()` 加载 Whitley 平台 OEM 命令配置。通过继承体系实现 "Intel 通用逻辑 + 平台专属命令" 的分层复用。

### cmd_config_base.lua
- **设计意图**：定义 IPMI 标准命令配置表及 `extends()` 继承机制。包含 `get_device_id`（IPMI v2.0 Ch20.1）和 `get_sensor_reading`（IPMI v2.0 Ch35.14）两条基础命令的完整声明式配置。`extends()` 函数支持 OEM 命令配置表以表合并方式继承标准命令，同名命令键 OEM 覆盖标准。`get_sensor_reading` 的 response_process 中实现了传感器状态判定逻辑（INVALID_READING=0x8000, NA_READING=0x4000, 正常值直接透传）。

### cmd_config_intel_whitley.lua
- **设计意图**：Intel Whitley 平台（基于 Intel IPNM v3.0 规范）的 OEM IPMI 命令扩展。通过 `extends(cmd_config_base, {...})` 继承标准命令并新增 4 条 OEM 命令：
  - `get_cpu_and_memory_temperature`：通过 ME IPMI 接口（NetFn 0x2E, Cmd 0x4B）获取 CPU 和内存温度原始数据
  - `get_cpu_temp_dts`：依赖 `get_cpu_and_memory_temperature`，从返回的 temperature_data 中解析 4 字节 DTS 温度值（requested_cpu=0x0F 对应 CPU 0-3）
  - `get_cpu_temp_tjmax`：依赖 `get_sensor_reading`，通过 ME 提供的 T_JAX Sensor（48-51 号）获取 Tjmax 温度值
  - `get_pmu_status`：依赖 `get_device_id`，根据 device_id 响应的 image_flags 字段判定 ME 状态（0→RECOVER, 非0→NORMAL）

### cmd_config_intel_eagle.lua
- **设计意图**：Intel Eagle Stream 平台的命令配置占位。当前通过 `extends(cmd_config_intel_whitley, {})` 继承 Whitley 全部命令，未添加 Eagle 专属命令，为后续平台差异化扩展预留入口。


## 4. 数据流

### 4.1 服务启动流

```
skynet.start (main.lua)
  ├─ skynet.uniqueservice('sd_bus')          // 确保 D-Bus 服务就绪
  ├─ skynet.register('compute_mgmt')          // 注册服务名
  └─ compute_mgmt_app.new()
       ├─ signals.new()                       // 创建信号单例
       │    └─ signals:init()
       │         └─ cpu_comm_driver_ready_sig = signal.new()
       ├─ orm_object_manage.new(db, bus)      // 初始化 ORM 管理
       │    └─ orm_object_manage:start()
       ├─ c_pmu_service.new(db, bus)          // 初始化 PMU 查询服务
       └─ compute_mgmt:init()
            ├─ service.super.init()            // 父类初始化（持久化、MDB 订阅）
            ├─ mdb_obj_manage.on_add_object()  // 注册对象添加回调
            └─ mdb_obj_manage.on_add_object_complete()  // 注册对象添加完成回调
```

### 4.2 PMU 对象创建与驱动加载流

```
MDB 对象添加完成信号
  └─ c_pmu:init()
       ├─ c_pmu.super.init()                     // ORM 基类初始化
       ├─ register_mdb_objects()                 // 向 MDB 注册 Pmu D-Bus 对象
       └─ connect_signal(on_add_object_complete → c_pmu:start())

c_pmu:start()  [skynet.fork 异步执行]
  ├─ cpu_comm_driver_init()
  │    ├─ 查表 pmu_type2lib[self.PmuType]       // 0→driver_base, 1→driver_intel
  │    └─ pcall(require, 'lib.cpu_comm.<lib>')  // 动态加载驱动模块
  ├─ signals.cpu_comm_driver_ready_sig:emit()   // 通知依赖任务
  └─ tasks:new_task('update_pmu_status'):loop()  // 启动 2000ms 周期轮询
```

### 4.3 命令调度流（以 get_cpu_temp_dts 为例）

```
driver:call('get_cpu_temp_dts')
  └─ driver:cmd_call('get_cpu_temp_dts')
       ├─ [0] 匹配命令: cmd_config['get_cpu_temp_dts']
       ├─ [1] request_process: 组装 params = {requested_cpu=0x0F, dynamic_data_frame=''}
       ├─ [2] 检测到 cmd.dependency = 'get_cpu_and_memory_temperature'
       │    └─ 递归 self:call('get_cpu_and_memory_temperature', msg, 'get_cpu_temp_dts')
       │         ├─ [1] request_process: 组装 IPMI 消息（NetFn 0x2E, Cmd 0x4B）
       │         ├─ [2] 无依赖，走 protocol_callbacks['ipmi']
       │         │    └─ ipmi_request() → ipmi.request(bus, channel, msg)
       │         │         ├─ 发送 IPMI 请求并接收响应
       │         │         └─ 返回 cc + resp_data 字节流
       │         ├─ [3] struct_resp:unpack(resp_data) 解析响应
       │         └─ [3] response_process: 原样返回 result
       └─ [3] response_process: 从 result.resp.temperature_data 解析 4 字节 → temp_set
```

### 4.4 指标采集流

```
外部采集器调用 Metric.GetData / GetItems / SynDataAcquisitionEnable
  └─ service.lua 中 ImplXXX 方法（注册回调）
       └─ gen/class/model.lua 中注入的接口实现
            ├─ 参数校验（json_types validator）
            ├─ 回调执行（由业务组件注册的实现函数）
            └─ 响应校验并序列化返回
```

### 4.5 持久化流

```
service:pre_init()
  └─ persist_client.new(bus, db, self, {
       ['t_cpu_info'] = true,     // CPU 表启用持久化
       ['t_memory_info'] = true,  // Memory 表启用持久化
       ['t_pmu_info'] = true      // PMU 表启用持久化
     })
  └─ object_manage.set_persist_client(self.persist)

属性变更时：
  └─ persist_client 按 usage 配置决定持久化策略
       ├─ 'ResetPer'  → persistence_key('protect_reset') → 掉电保护
       └─ 'CSR'       → 普通持久化
```

## 5. 依赖关系

```
← compute_mgmt.service    (自动生成的服务基类)
← ipmi                    (IPMI 通信协议栈)
← ipmi.enums              (IPMI 枚举定义，ChannelType 等)
← lib.cpu_comm.cmd_config_base  (标准 IPMI 命令定义)
← lib.cpu_comm.def              (返回码常量)
← lib.cpu_comm.driver_base      (驱动基类)
← lib.cpu_comm.intel.cmd_config_intel_whitley  (Intel Whitley OEM 命令)
← mc.bitstring             (字节流打包/解包)
← mc.class                 (类系统)
← mc.logging               (日志框架)
← mc.mdb                   (MDB 对象总线)
← mc.mdb.object_manage     (MDB 对象生命周期管理)
← mc.orm.object            (ORM 对象基类 c_object)
← mc.orm.object_manage     (ORM 对象管理器)
← mc.orm.tasks             (定时任务框架)
← mc.signal                (信号机制)
← mc.singleton             (单例模式)
← mc.service_app_base      (应用服务基类)
← mc.context               (上下文传递)
← mc.class_mgnt            (类型管理)
← pmu_service.class.pmu    (PMU ORM 类)
← pmu_service.pmu_service  (PMU 查询服务)
← persistence.persist_client_lib  (持久化客户端)
← skynet                   (Actor 框架)
← skynet.manager           (服务管理器)
```

**下游消费者（consumed_by）：**

| 消费者组件 | 消费的接口 | 用途 |
|-----------|-----------|------|
| hw_discovery | Processor / Memory / Pmu | 硬件发现与资产信息采集 |
| chassis_mgmt | Processor / Memory | 机箱级别的资源聚合与展示 |
| thermal_mgmt | CPU.TemperatureCelsius / Memory.TemperatureCelsius / HBM.* / ProcessorHot | 温度监控与散热策略 |
| bios | Pmu.Status / Pmu.Reset | BIOS 与 ME 交互的状态同步 |
| firmware_update | Processor / Pmu | 固件升级前的前置条件检查 |
| diagnose | CPU.DiagnosticFault / CPU.PredictiveFault / CPU.CATERR / Memory.DiagnosticFault / Memory.PredictiveFault | 故障诊断与告警 |
| redfish | 全部接口 | Redfish API 的 Processor / Memory / ComputerSystem 资源 |
| data_collection | Metric 全部接口 | 指标采集、历史数据获取 |

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| CPU.ClearThermalTrip | None | U8 | 清除 CPU 过热保护状态标志 |
| CPU.Soc | None | String | CPU SoC 标识（平台差异化信息） |
| CPU.ProcessorsStatus | None | U64 | 处理器整体状态位图 |
| Pmu.ResetPmu | None | U8 | PMU 复位控制标志 |
| Pmu.Slot | None | U8 | PMU 所在物理槽位号 |

配置文件路径：`E:\openUBMC2\compute_mgmt\config.cfg`，通过 skynet 启动脚本加载，核心配置：
- `config:set_root("/")`：根路径
- `config:set_start("compute_mgmt/service/main")`：服务入口脚本
- `config:include_app("compute_mgmt")`：加载应用依赖

## 7. 已实现创新点

1. **声明式 IPMI 命令配置框架**：cmd_config 表中的每条命令通过 struct_req/struct_resp（bitstring 格式）声明报文结构，通过 request_process/response_process 声明编解码逻辑，通过 dependency 声明命令依赖链。框架自动完成字节流打包/解包、依赖递归调用和错误处理，OEM 命令只需声明差异部分。

2. **命令表继承与平台扩展机制**：`extends()` 函数支持命令配置表以表合并方式继承，实现三层继承链：`cmd_config_base → cmd_config_intel_whitley → cmd_config_intel_eagle`。新平台只需 extends 基表并追加 OEM 命令，无需修改基础框架。

3. **可插拔 CPU 通信驱动架构**：通过 PmuType 驱动名映射表（pmu_type2lib）实现驱动的动态加载与替换。基类 driver_base 定义了协议回调注册机制（protocol_callbacks），子类 driver_intel 只需覆盖 cmd_config_init 加载平台命令并注册新协议回调（PECI），dns 所有命令调度逻辑完全复用。

4. **信号驱动的跨模块协调**：signals 单例的 `cpu_comm_driver_ready_sig` 解决了驱动异步初始化与依赖任务之间的时序竞争问题。依赖 PMU 驱动就绪的任务监听该信号，避免在驱动未就绪时发起通信导致失败。

5. **分离 ORM 对象管理与平台逻辑**：自动生成的 service.lua 和 model.lua 处理 MDB 对象注册、D-Bus 接口暴露、持久化映射；手写的 pmu.lua 和 driver 系列专注于驱动加载与硬件交互。生成代码与手写代码通过 `ctor/init/start` 生命周期钩子无缝衔接。

6. **轻量级返回码体系**：def.lua 定义 SUCCESS / ERROR / UNKNOWN_CMD 三级返回码，结合 result 表的 resp 和 oem_info 字段，在保持简洁的同时支持精细化错误传递。

## 8. 设计局限与改进方向

1. **PECI 协议未实现**：driver_intel.peci_request() 当前为 stub 函数。PECI 是 Intel CPU 的重要带外管理协议（温控、功耗管理、错误上报），完成该实现将大幅提升 Intel 平台的硬件管理能力。

2. **Eagle 平台命令配置为占位**：cmd_config_intel_eagle 当前仅空继承 Whitley，未添加 Eagle Stream 平台特有的 OEM 命令。需要根据 Intel Eagle Stream IPNM 规范补充命令定义。

3. **PMU 状态轮询为固定间隔**：`update_pmu_status` 以 2000ms 固定周期轮询，无法根据系统负载或事件动态调整。可引入自适应轮询策略（正常态低频、异常态高频）或基于中断/事件驱动的状态上报。

4. **驱动加载失败无重试机制**：`cpu_comm_driver_init()` 失败时仅记录错误日志并返回 false，不会自动重试或降级。建议增加指数退避重试或切换到 fallback 驱动。

5. **命令配置缺少超时控制**：当前 cmd_config 框架未定义命令级别的超时时间，IPMI 请求可能长时间阻塞。建议在命令配置中增加 timeout_ms 字段，并在 driver_base 的 call 流程中实现超时保护。

6. **多 CPU/多 PMU 实例管理**：当前代码通过 ORM collection 遍历处理多个 PMU 实例，但缺少对多路服务器的 NUMA 亲和性、CPU 间拓扑关系等高级建模。Memory 的 CpuId/NodeId 属性已预留拓扑信息字段，但尚未在逻辑中充分利用。

7. **Metric 接口实现回调注册**：service.lua 中预留了大量 ImplXXX(cb) 方法，但这些回调需要在启动时由业务代码显式注册。当前 compute_mgmt_app.lua 中未注册任何 Metric 回调，Metric 接口处于可用但未激活状态。

8. **错误恢复路径不完整**：IPMI 通信失败时 driver_base 返回 false + error result，但上层调用者（如 pmu:update_pmu_status）仅做日志记录，缺少告警上报或状态机降级等恢复动作。
