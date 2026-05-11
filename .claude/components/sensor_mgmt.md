---
component: sensor_mgmt
layer: mds_framework
category: bmc-core
deps:
  - sensor
  - libipmi
  - mc.logging
  - mc.class
  - mc.context
  - mc.mdb.object_manage
  - mc.mdb.micro_component.config_manage
  - mc.mdb.micro_component.debug
  - mc.mdb.micro_component.reboot
consumed_by:
  - thermal_mgmt
  - event_mgmt
  - ipmi_mgmt
  - chassis
  - compute_mgmt
  - bios
primary_lang:
  - c
  - cpp
  - lua
---

# sensor_mgmt -- IPMI 传感器与 SEL 事件管理应用服务

> **[子模块-源码未拉取]** 本组件源码以 git submodule 形式托管，本地 `src/` 为空。以下内容基于 README、CI 配置、社区文档、MDB 接口定义以及同组 `sensor` 组件接口推断。待 `git submodule update --init` 后需核对补充。

## 1. 职责概述

sensor_mgmt 是 openUBMC BMC 核心组 SIG（sig-bmc-core）的编译型管理应用，负责将 IPMI 传感器监控、SEL 事件记录、SDR 仓库管理、PEF 告警策略等能力封装为可独立运行的系统服务（D-Bus service）。它依赖 `sensor` 组件提供的 Lua 数据模型和 IPMI 协议处理库，向上通过 MDB/D-Bus 暴露管理接口给 `thermal_mgmt`、`event_mgmt`、`ipmi_mgmt`、`chassis` 等消费方。

核心职责：
- **传感器生命周期管理**：初始化门限传感器（ThresholdSensor）和离散传感器（DiscreteSensor），维护传感器实例的注册、扫描使能/禁用、读数更新、健康状态计算
- **SEL 事件管理**：记录、查询、导出系统事件日志（System Event Log），支持满日志滚动（sel_full）和未满追加（sel_unfull）双模式
- **SDR 仓库管理**：构建和维护传感器数据记录仓库（Sensor Data Record），支持进入/退出 SDR 更新会话、增量/完整 SDR 读写
- **PEF 策略执行**：平台事件过滤（Platform Event Filtering），含告警策略配置、事件过滤器匹配、告警动作触发（关机/重启/告警等）
- **IPMI 命令处理**：直接响应 IPMI 传感器相关命令（GetSensorReading、SetSensorThreshold、RearmSensorEvent 等），作为 IPMI 协议栈的传感器子模块后端
- **传感器数据导出/导入**：支持传感器配置数据的 JSON 导入导出，SDR dump 为二进制文件，SEL dump 为 CSV 文件
- **多 Host 支持**：通过 Entity 实体模型支持多主机场景下的传感器归属、独立健康状态计算

## 2. 对外接口

### 2.1 MDB/D-Bus 资源接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `ThresholdSensor` | 提供 | MDB/D-Bus | 门限传感器资源，含上下门限（Fatal/Critical/NonCritical）、滞后值、扫描状态 |
| `ThresholdSensorDisplay` | 提供 | MDB/D-Bus | 门限传感器北向展示接口，对外暴露健康状态和格式化读数（读取方法） |
| `DiscreteSensor` | 提供 | MDB/D-Bus | 离散传感器资源，含离散事件掩码、传感器类型、读值类型 |
| `DiscreteSensorDisplay` | 提供 | MDB/D-Bus | 离散传感器北向展示接口 |
| `Sensors` | 提供 | MDB/D-Bus | 传感器聚合接口，提供全局传感器列表、健康汇总、模拟传感器（MockSensor） |
| `Entity` | 提供 | MDB/D-Bus | 物理/逻辑实体资源，管理 EntityId/EntityInstance 映射和传感器归属 |
| `DiscreteEvent` | 提供 | MDB/D-Bus | 离散事件定义接口，配置事件数据字节、触发方向、严重等级 |
| `SensorSelInfo` | 提供 | MDB/D-Bus | SEL 元信息（当前 RecordId、最大查询数、满/滚动模式） |
| `IpmiSelList` | 提供 | MDB/D-Bus | IPMI SEL 事件条目持久化接口（每条含 SensorType/SensorNumber/EventDir/EventData） |
| `IpmiSelListDump` | 提供 | MDB/D-Bus | SEL 转储数据接口 |
| `IpmiSelDesc` | 提供 | MDB/D-Bus | SEL 事件描述模板配置 |
| `IpmiSelFilter` | 提供 | MDB/D-Bus | SEL 事件过滤器配置 |
| `SelMsgList` | 提供 | MDB/D-Bus | SEL 消息列表（SensorId/SensorType/EventDir/Level 联合主键） |
| `IpmiPefConfig` | 提供 | MDB/D-Bus | PEF 全局使能配置（告警/关机/重启/电源循环/OEM 使能开关） |
| `IpmiPefControl` | 提供 | MDB/D-Bus | PEF 运行时控制状态（进度/超时/最近事件标识） |
| `IpmiPefFilter` | 提供 | MDB/D-Bus | PEF 事件过滤规则（按 SensorType/EventTrigger/OffsetMask 匹配） |
| `IpmiPefAlertFilter` | 提供 | MDB/D-Bus | PEF 告警过滤器（目标通道/告警字符串选择） |
| `IpmiPefAlertString` | 提供 | MDB/D-Bus | PEF 告警字符串库 |
| `MCDLSDR` | 提供 | MDB/D-Bus | 管理控制器设备定位 SDR（Management Controller Device Locator） |
| `DEASDR` | 提供 | MDB/D-Bus | 设备关联实体 SDR（Device Entity Association） |
| `BMCEnables` | 提供 | MDB/D-Bus | BMC 全局使能位（SEL 使能/消息缓冲区使能/OEM 位） |
| `BootError` | 提供 | MDB/D-Bus | BIOS 启动错误事件记录 |
| `PersistProperty` | 提供 | MDB/D-Bus | 传感器持久化属性键值存储 |

### 2.2 北向聚合接口（bmc.kepler.Chassis.Sensors）

| 方法名 | 方向 | 说明 |
|--------|------|------|
| `GetSensorList` | 提供 | 查询所有传感器列表（含读数、门限、单位、健康状态） |
| `GetThresholdSensorList` | 提供 | 查询仅门限类型传感器列表 |
| `GetDiscreteSensorList` | 提供 | 查询仅离散类型传感器列表 |
| `SetSensorStatus` | 提供 | 设置传感器使能/禁用状态 |
| `SetThresholds` | 提供 | 批量设置门限传感器门限值 |
| `GetSel` | 提供 | 按起始 ID + 计数查询 SEL 事件列表 |
| `GetReportedSel` | 提供 | 获取已上报事件（按序列号过滤） |
| `ExportSel` | 提供 | 导出 SEL 事件为文件（异步任务） |
| `ClearSel` | 提供 | 清空 SEL 事件记录 |
| `MockSensor` | 提供 | 模拟传感器读数（用于调试/测试） |
| `DumpSDR` | 提供 | 将 SDR 数据导出为二进制文件 |
| `AddOemSel` | 提供 | 添加 OEM 自定义 SEL 事件记录 |

### 2.3 IPMI 命令处理接口

| 方法名 | 说明 | 对应 IPMI 命令 |
|--------|------|----------------|
| `ipmi_get_sensor_reading` | 获取传感器当前读数 | Get Sensor Reading |
| `ipmi_get_sensor_status` | 获取传感器状态 | — |
| `ipmi_get_sensor_enable` | 获取传感器使能状态 | Get Sensor Event Enable |
| `ipmi_set_sensor_enable` | 设置传感器使能状态 | Set Sensor Event Enable |
| `ipmi_get_sensor_threshold` | 获取传感器门限值 | Get Sensor Threshold |
| `ipmi_set_sensor_threshold` | 设置传感器门限值 | Set Sensor Threshold |
| `ipmi_get_sensor_hysteresis` | 获取传感器滞后值 | Get Sensor Hysteresis |
| `ipmi_set_sensor_hysteresis` | 设置传感器滞后值 | Set Sensor Hysteresis |
| `ipmi_rearm_sensor_event` | 重装备传感器事件 | Re-arm Sensor Events |
| `ipmi_get_sensor_factors` | 获取传感器转换系数 | Get Sensor Reading Factors |
| `ipmi_get_temperature_readings` | DCMI 温度批量读取 | DCMI Get Temperature Readings |
| `ipmi_get_device_sdr` | 获取设备 SDR 记录 | Get Device SDR |
| `ipmi_get_device_sdr_info` | 获取设备 SDR 信息 | Get Device SDR Info |
| `ipmi_reserve_device_sdr` | 预留设备 SDR | Reserve Device SDR |
| `ipmi_enter_sdr_repo_update` | 进入 SDR 仓库更新会话 | Enter SDR Repository Update |
| `ipmi_exit_sdr_repo_update` | 退出 SDR 仓库更新会话 | Exit SDR Repository Update |
| `ipmi_get_sdr_repo_alloc` | 获取 SDR 仓库分配信息 | Get SDR Repository Allocation |
| `ipmi_get_sdr_repo_time` | 获取 SDR 仓库时间戳 | Get SDR Repository Time |
| `ipmi_run_initialization_agent` | 运行初始化代理 | Run Initialization Agent |
| `ipmi_set_bmc_enables` | 设置 BMC 全局使能位 | Set BMC Global Enables |
| `ipmi_get_bmc_enables` | 获取 BMC 全局使能位 | Get BMC Global Enables |
| `ipmi_set_pef_last_event` | 设置 PEF 最后事件 | — |
| `ipmi_set_pef_postpone` | 设置 PEF 推迟 | — |
| `ipmi_get_pef_capabilities` | 获取 PEF 能力 | Get PEF Capabilities |

## 3. 内部模块

> **[子模块-源码未拉取]** 以下模块树为基于 `sensor` 组件源码结构和本组件 CI 配置（build: true + ut: true）的推断结构。实际拉取源码后需验证。

```
sensor_mgmt/                        # 编译型管理应用
├── src/
│   ├── main.cpp                    # [推断] 系统服务入口：D-Bus 服务注册、Lua VM 初始化、sensor 库加载、信号处理
│   ├── service/
│   │   ├── sensor_service.cpp      # [推断] 传感器服务生命周期：init_mgr/init_ipmi/init_objmgr/init_rpc
│   │   ├── sel_service.cpp         # [推断] SEL 事件服务：add_sel/delete_sel/query_sel/dump_sel
│   │   ├── sdr_service.cpp         # [推断] SDR 仓库服务：sdr_clear/add_sdr/update_sdr/get_device_sdr
│   │   └── pef_service.cpp         # [推断] PEF 策略服务：filter_match/action_execute/alert_dispatch
│   ├── lualib/                     # Lua 运行时绑定
│   │   ├── lua_sensor_binding.cpp  # [推断] Lua C API：将 sensor Lua 库的函数暴露为 C 可调用接口
│   │   └── lua_vm_mgmt.cpp         # [推断] Lua VM 管理：上下文创建/销毁/脚本热加载
│   ├── dbus/
│   │   ├── sensor_dbus_adapter.cpp # [推断] MDB/D-Bus 适配器：属性读写、方法调用转发到 Lua 层
│   │   └── sensor_ipmi_handler.cpp # [推断] IPMI 命令 D-Bus 处理器：命令路由到指定 sensor_management 方法
│   ├── shm/
│   │   └── sensor_shm.cpp          # [推断] 共享内存管理：sensor 动态数据在进程间共享（shm_data_management）
│   └── db/
│       └── sensor_db.cpp           # [推断] SQLite 持久化访问：SEL 存储/查询、PEF 配置持久化
├── include/                        # 内部头文件
│   ├── sensor_service.h
│   ├── sel_service.h
│   └── sensor_shm.h
├── test/ut/                        # 单元测试（CI ut: true）
│   └── test_sensor_mgmt.cpp
├── meson.build                     # [推断] Meson 构建：依赖 sensor Lua 库、libipmi、mc 框架
└── README.md
```

### 3.1 核心模块职责

- **main 入口**：负责系统服务注册（systemd/D-Bus service）、Lua VM 初始化及 `sensor` 库加载、信号处理（SIGTERM/SIGINT 优雅退出）、重启准备（on_reboot_prepare/action/cancel）
- **sensor_service**：传感器全生命周期管理，调用 `sensor_management:initialize()` 后遍历注册传感器实例，定时轮询读数更新、健康状态传播到 Entity/Global 管理者
- **sel_service**：SEL 双模式管理——未满模式（sel_unfull_management，线性追加）和满模式（sel_full_management，环形覆盖），事件去重（find_sel_msg/remove_sel_msg），持久化到 SQLite
- **sdr_service**：SDR 仓库构建与维护，管理端设备 SDR（MCDL/DEA）+ 传感器 SDR（Threshold/Discrete），FRU 设备 SDR 注册/注销
- **pef_service**：PEF 引擎，事件过滤匹配（按 SensorType/EventTrigger/OffsetMask）+ 告警动作执行（关机/重启/电源循环/告警发送），含 Startup Delay 计时器
- **shm_data_management**：共享内存数据区，存储传感器动态读数、SEL 当前 RecordId/时间戳/最大查询数、静态记录表
- **sensor_db**：SQLite 持久化层，SEL 事件增删查、PEF 配置读写、传感器持久化属性（PersistProperty）

### 3.2 与 sensor Lua 库的关系

`sensor_mgmt` 不重复实现传感器数据模型，而是通过 Lua C API 加载 `sensor` 组件提供的 Lua 模块：

```
sensor_mgmt (C/C++ 服务进程)
    │
    ├──[require 'sensor.sensor_management']    # 传感器注册/IPMI 命令路由
    ├──[require 'sensor.sel_management']        # SEL 逻辑（双模式）
    ├──[require 'sensor.sdr_management']        # SDR 仓库
    ├──[require 'sensor.pef_management']        # PEF 策略引擎
    ├──[require 'sensor.entity_management']     # 实体模型
    ├──[require 'sensor.global_management']     # 全局 BMC 状态
    ├──[require 'sensor.sensor_instance']       # 传感器实例
    ├──[require 'sensor.sensor_database']       # SQLite 持久化
    ├──[require 'sensor.sensor_utils']          # 工具函数（ToS/ToC/位运算/SHM 锁）
    └──[require 'sensor.sensor_customize']      # 传感器配置导入/导出
```

## 4. 数据流

### 4.1 传感器读值扫描链路

```
硬件驱动 (component_drivers/devmon)
    │  I2C/IPMB 轮询
    ▼
sensor_utils (共享内存 SHM 写入)
    │  shm_lock_exec() 加锁写入 sensor_number→reading
    ▼
sensor_instance:update_sensor_health()
    │  转换原始值 (convert_raw_to_normal)
    │  比较门限 (compare)
    │  计算健康状态 (OK/Minor/Major/Critical)
    │  更新 SHM 动态数据 (add_dynamic_data_to_shm)
    ▼
entity_instance:update_health()
    │  汇聚同实体下所有传感器的健康状态
    ▼
global_management:update_global()
    │  聚合所有实体健康 → 系统级健康
    ▼
D-Bus PropertiesChanged 信号
    │  bmc.kepler.Chassis.Sensors.Health
    ▼
消费方: thermal_mgmt, event_mgmt, chassis, webui
```

### 4.2 SEL 事件产生链路

```
传感器状态变更检测
    │  sensor_instance:update_sensor_health()
    │  检测新的 assert/deassert 状态
    ▼
sensor_instance:add_sensor_sel()
    │  构造 SEL 记录 (SensorType, SensorNumber, EventDir, EventData1~3)
    │  调用 sel_event:add_sel_msg()
    ▼
sel_event:find_sel_msg()
    │  去重：检查是否已有相同事件未恢复
    │  sel_event:add_sel_msg() 加入事件集
    ▼
sel_management (全/非全模式)
    │  查找空闲位置 (get_sel_free)
    │  写入 SQLite (sensor_database:insert_sel_list)
    │  更新 SHM sel_info (init_sel_info/add_sel_record)
    ▼
PEF 过滤器匹配 (pef_management:get_filter_data)
    │  匹配成功 → alarm/action 执行
    │  ipmi_set_pef_last_event() 更新最后事件标识
    ▼
D-Bus PropertiesChanged 信号
    │  bmc.kepler.Chassis.SensorSelInfo.RecordSeq++
    ▼
消费方: ipmi_mgmt (IPMI Get SEL), event_mgmt (告警事件), webui (SEL 展示)
```

### 4.3 IPMI 命令处理链路

```
ipmi_mgmt (D-Bus 消息路由)
    │  解析 IPMI NetFn/Lun/Cmd → 定位目标 sensor_mgmt 方法
    ▼
sensor_management:register_ipmi(cb)
    │  注册 IPMI 命令回调到 mc_admin
    ▼
sensor_management:ipmi_get_sensor_reading(req, ctx)
    │  根据 sensor_number 查找 sensor_instance
    │  sensor_instance:get_sensor_reading() 从 SHM 读取
    │  按 IPMI 规范填充 rsp 结构体
    ▼
mc_admin → IPMI 响应帧封装 → 返回 Host/BMC 请求方
```

### 4.4 启动初始化链路

```
systemd 启动 sensor_mgmt service
    │
    ▼
main() → sensor_service:init_mgr()
    │  └─ Lua VM 初始化
    │  └─ require 'sensor.*' 加载所有 Lua 模块
    │  └─ sensor_database.new() 打开 SQLite DB
    │  └─ sensor_service:init_objmgr() 注册 D-Bus 对象管理器
    ▼
sensor_service:init_ipmi()
    │  └─ sensor_management:register_ipmi() 注册 IPMI 命令回调
    ▼
sensor_management:initialize()
    │  └─ 遍历所有已配置传感器实例 → sensor_instance:add_dynamic_data_to_shm()
    │  └─ entity_management:initialize()
    │  └─ global_management:initialize()
    │  └─ sel_event:initialize()
    │  └─ pef_management:initialize()
    ▼
sensor_service:init_rpc()
    │  └─ D-Bus service name 注册
    │  └─ 监听 D-Bus 方法调用
    ▼
sensor_service:init_reboot()
    │  └─ 注册重启回调 (on_reboot_prepare/action/cancel)
    │  └─ 掉电前持久化传感器状态 (PersistProperty)
    ▼
服务就绪：轮询传感器扫描 + 等待 IPMI/D-Bus 请求
```

## 5. 依赖关系

```
                    ┌──────────────┐
                    │   webui      │  (SEL 展示、传感器状态页)
                    └──────┬───────┘
                           │
        ┌──────────────────┼──────────────────┐
        │                  │                  │
        ▼                  ▼                  ▼
┌──────────────┐  ┌──────────────┐  ┌──────────────┐
│ thermal_mgmt │  │ event_mgmt   │  │  ipmi_mgmt   │
│ (散热策略)    │  │ (事件告警)    │  │ (IPMI 命令)   │
└──────┬───────┘  └──────┬───────┘  └──────┬───────┘
       │                 │                  │
       └─────────────────┼──────────────────┘
                         │ MDB/D-Bus
                         ▼
                ┌────────────────┐
                │  sensor_mgmt   │  ← 本组件
                │  (管理服务)     │
                └───────┬────────┘
                        │ Lua C API / require()
                        ▼
                ┌────────────────┐
                │    sensor      │  ← Lua 库组件
                │  (数据模型)     │
                └───────┬────────┘
                        │
          ┌─────────────┼─────────────┐
          │             │             │
          ▼             ▼             ▼
  ┌──────────┐  ┌──────────┐  ┌──────────┐
  │  libipmi │  │ mc.*     │  │ SQLite   │
  │ (协议栈)  │  │ (框架)    │  │ (持久化)  │
  └──────────┘  └──────────┘  └──────────┘
```

**编译依赖**（基于 CI 配置和 sensor 组件 require 链分析）：

| 依赖组件 | 用途 | 接口 |
|----------|------|------|
| `sensor` | Lua 传感器数据模型库（核心依赖） | 全部 Lua 模块（sensor_management/sel_management/sdr_management 等） |
| `libipmi` | IPMI 协议栈消息编解码 | IPMI 命令结构体定义、NetFn/Lun 路由 |
| `mc.logging` | 日志框架 | error/warn/info/debug/notice |
| `mc.class` | Lua OOP 类系统 | class 继承机制 |
| `mc.context` | 组件上下文管理 | 获取 D-Bus bus、配置路径 |
| `mc.mdb.object_manage` | MDB 对象管理器 | 资源注册/注销/属性变更通知 |
| `mc.mdb.micro_component.config_manage` | 配置管理微组件 | 传感器配置文件读写 |
| `mc.mdb.micro_component.debug` | Debug 微组件 | 传感器 dump/调试功能 |
| `mc.mdb.micro_component.reboot` | 重启管理微组件 | on_reboot_prepare/action/cancel 回调 |
| `skynet` | 协程/定时器框架 | sleep 协程调度 |

**下游消费者**（通过 `bmc.kepler.Chassis.Sensors` 接口消费）：

| 消费者 | 典型消费场景 |
|--------|-------------|
| `thermal_mgmt` | 读取温度传感器读数 → 计算风扇转速策略 |
| `event_mgmt` | 订阅传感器健康状态变化 → 生成告警事件 |
| `ipmi_mgmt` | 路由 IPMI 传感器命令（GetSensorReading 等）→ 本组件处理 |
| `chassis` | 读取整机健康状态 → 前面板 LED 控制 |
| `compute_mgmt` | 获取 DCMI 温度读数 → 功耗管理 |
| `bios` | 记录 BIOS 启动错误 → BootError 接口 |
| `webui` | 传感器列表展示、SEL 事件查看、门限设置 |

## 6. 配置项

> 以下配置项来自 `sensor` 组件的 MDB 接口属性定义。sensor_mgmt 作为管理服务，通过 MDB 配置管理微组件（config_manage）加载这些配置并实例化传感器对象。

### 6.1 门限传感器配置（ThresholdSensor）

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| OwnerId | 32 | U8 | 传感器归属标识，默认 32（BMC），参考 IPMI 规范 43.1 |
| Initialization | 0 | U8 | 传感器初始化选项（扫描/事件），参考 IPMI 规范 43.1 |
| ReadingType | 0 | U8 | 传感器读值类型（温度/电压/风扇等），参考 IPMI 规范 42.1 |
| AssertMask | 0 | U16 | 传感器事件发生掩码（上/下限告警使能），参考 IPMI 规范 43.1 |
| DeassertMask | 0 | U16 | 传感器事件恢复掩码，参考 IPMI 规范 43.1 |
| Unit | 0 | U8 | 传感器表征单位（比率/修饰/百分比），参考 IPMI 规范 43.1 |
| BaseUnit | 0 | U8 | 传感器基准单位，参考 IPMI 规范 43.17 |
| ModifierUnit | 0 | U8 | 传感器单位修饰符，参考 IPMI 规范 43.1 |
| Linearization | 0 | U8 | 传感器线性化公式选择，参考 IPMI 规范 43.1 |
| M | 0 | U8 | M 系数低 8 位（传感器读数转换），参考 IPMI 规范 36.3 |

### 6.2 离散传感器配置（DiscreteSensor）

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| Initialization | 0 | U8 | 初始化选项，参考 IPMI 规范 43.1 |
| SensorType | 0 | U8 | 传感器类型（处理器/内存/电源等），参考 IPMI 规范 42.2 |
| ReadingType | 0 | U8 | 读值类型，参考 IPMI 规范 42.1 |
| AssertMask | 0 | U16 | 事件发生掩码，参考 IPMI 规范 43.1 |
| DeassertMask | 0 | U16 | 事件恢复掩码，参考 IPMI 规范 43.1 |
| DiscreteMask | 0 | U16 | 传感器可返回的离散值位图，参考 IPMI 规范 43.2 |
| DiscreteType | 0 | U8 | 离散类型：0=普通离散，1=数字离散，参考 IPMI 规范 42.1 |
| Unit | 0 | U8 | 传感器单位，参考 IPMI 规范 43.2 |
| BaseUnit | 0 | U8 | 基准单位，参考 IPMI 规范 43.17 |
| ModifierUnit | 0 | U8 | 单位修饰符，参考 IPMI 规范 43.1 |

### 6.3 实体与事件配置

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| Entity.BelongsToSystem | False | Boolean | 多 Host 场景：false=公共对象(SystemId=0)，true=归属特定系统 |
| DiscreteEvent.ListenType | None | U8 | 监听类型：1=独立侦听(数据来自本对象)，0=组合侦听(数据来自 Property) |
| DiscreteEvent.EventData1 | None | U8 | 离散事件数据字节1（独立侦听模式下表征状态方向） |
| DiscreteEvent.EventData2 | None | U8 | 离散事件数据字节2 |
| DiscreteEvent.EventData3 | None | U8 | 离散事件数据字节3 |
| DiscreteEvent.Conversion | None | U8 | 翻转标识：高4bit=EventData1掩码，低4bit=翻转(1)/不翻转 |
| DiscreteEvent.InvalidReadingIgnore | None | U8 | 是否忽略无效读值（1=忽略，0=不忽略） |
| DiscreteEvent.InvalidReading | None | U8 | 无效读值的判定值 |
| DiscreteEvent.Severity | 255 | U8 | 事件严重等级 |

### 6.4 SEL 与 PEF 配置

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| SensorSelInfo.CurRecordId | 0 | U16 | 持久化复位前记录的 RecordId |
| SensorSelInfo.QueryMaxCount | 2000 | U16 | SEL IPMI 最大查询记录数 |
| SensorSelInfo.AddTimestamp | 0xFFFFFFFF | U32 | SEL 最后一次添加的时间戳 |
| SensorSelInfo.DelTimestamp | 0xFFFFFFFF | U32 | SEL 最后一次删除的时间戳 |
| SensorSelInfo.ReceiverAddr | 255 | U8 | 事件上报接收地址（0xFF=默认） |
| IpmiPefConfig.Enabled | 1 | U8 | PEF 总使能 |
| IpmiPefConfig.ActionEnabled | 0 | U8 | PEF Action 使能 |
| IpmiPefConfig.AlertEnabled | 1 | U8 | PEF Alert 使能 |
| IpmiPefConfig.PowerOffEnabled | 1 | U8 | PEF 关机 Action 使能 |
| IpmiPefConfig.ResetEnabled | 1 | U8 | PEF 重启 Action 使能 |
| IpmiPefConfig.PowerCycleEnabled | 1 | U8 | PEF 电源循环 Action 使能 |
| BMCEnables.SELEnabled | 1 | U8 | BMC 全局 SEL 记录使能 |
| BMCEnables.EvtMsgBufEnabled | 1 | U8 | BMC 事件消息缓冲区使能 |

## 7. 已实现创新点

> 基于组件架构和接口设计推断，待源码拉取后验证具体实现位置。

- **[PATENT:dual_mode_sel_storage]** SEL 双模式存储（sel_unfull vs sel_full）：
  通过策略模式在"未满线性追加"和"已满环形覆盖"之间切换，避免传统固定容量日志库的"一次性清空"用户体验。满模式使用时间戳排序选优覆盖老记录，而非简单覆盖最早条目。见 `sensor/src/lualib/sel/sel_management.lua` 中 `sel_unfull_management` / `sel_full_management` 两个策略表。

- **[PATENT:shm_lock_read_optimized]** SHM 读写锁优化：
  传感器动态数据使用共享内存（SHM）+ 读写锁分离：读端（IPMI 查询/北向展示）使用 `shm_lock_shared_exec` 获取共享锁，写端（硬件轮询更新）使用 `shm_lock_exec` 获取排他锁，实现高并发读场景下的低延迟。见 `sensor_utils.lua` 中 `shm_lock_exec` / `shm_lock_shared_exec`。

- **[PATENT:entity_health_aggregation]** 多层级健康状态聚合：
  Entity→Global 两层健康汇聚：sensor_instance 将单个传感器的 OK/Minor/Major/Critical 推送到 entity_instance，entity_instance 按优先级（Critical > Major > Minor > OK）汇总到 global_management 生成系统级健康，每一层支持独立的多 Host （SystemId）隔离。见 `entity_instance:update_health_count()` 和 `global_management:update_global()`。

- **[PATENT:sdr_incremental_update]** SDR 增量更新机制：
  支持进入/退出 SDR 仓库更新会话（enter/exit SDR Repo Update），允许在运行时增量添加/修改 SDR 记录而无需全量重建，通过 `check_update_owner` 确保更新会话的所有权独占。见 `sdr_management.lua` 中 `ipmi_enter_sdr_repo_update` / `ipmi_exit_sdr_repo_update`。

- **[PATENT:sel_event_dedup]** SEL 事件去重与恢复关联：
  记录离散事件的 assert/deassert 配对关系，通过 `find_sel_msg` 在新增事件前查找是否存在未恢复的同类型事件，自动关联恢复事件（`get_recovered_sel_msgs`）避免 SEL 日志中的冗余记录。见 `sel_event.lua` 中 `find_sel_msg` / `remove_sel_msg` / `get_recovered_sel_msgs`。

## 8. 设计局限与改进方向

- **[子模块-源码未拉取]** 当前分析基于间接信息推断，以下改进方向待源码验证后细化：

- **[PATENT:event_driven_sensor]** 从定时轮询改为事件驱动：当前架构中 sensor 读数更新依赖定时轮询（skynet 定时器），空闲状态下 BMC 仍需周期唤醒 I2C 总线读取大量传感器。改进方向：利用硬件比较器 + 中断引脚，仅在传感器读数越过预设阈值时才唤醒 BMC 读取，大幅降低空闲功耗，尤其适用于静态环境下大量温度/电压传感器的场景。

- **[PATENT:adaptive_polling_interval]** 自适应轮询频率：不同传感器类型对轮询频率的需求差异巨大（温度秒级 vs 风扇转速百毫秒级 vs 电压分钟级）。当前所有传感器共用固定轮询周期。改进方向：按传感器变化速率和业务重要性动态调整轮询间隔，对稳定的传感器延长间隔，对快速变化的传感器缩短间隔，可设计 PID 控制器或指数退避算法实现。

- **[PATENT:sel_compression]** SEL 事件压缩存储：SEL 采用逐条 SQLite 行存储，当大量同类型传感器同时触发事件时（如机房温升导致全部温度传感器告警），会产生大量相似事件记录。改进方向：对短时间内同类型、同等级的事件进行聚合压缩存储（如 5 分钟内 100 条温度告警合并为 1 条 + counter），减少存储占用和北向传输带宽。

- **[PATENT:sdr_lazy_build]** SDR 懒加载构建：SDR 仓库在 BMC 启动时全量构建所有传感器和 FRU 设备的 SDR 记录，包含大量非活跃设备。改进方向：仅在全量查询（Get SDR）或设备首次被访问时按需构建 SDR 记录，配合 SDR 版本号校验实现增量更新，缩短 BMC 启动耗时。

- **[PATENT:sensor_config_schema_validation]** 传感器配置 Schema 校验：传感器配置（customize 数据）依赖 JSON 导入/导出，缺少严格的 Schema 校验层，错误配置可能在运行时才暴露（如门限值越界、传感器类型不匹配）。改进方向：在配置导入阶段增加 Schema 校验（基于 MDB 接口属性定义自动生成校验规则），拒绝非法配置并给出精确的错误定位，避免脏数据进入运行时。

- **[PATENT:cross_host_sensor_isolation]** 多 Host 传感器故障隔离：当前多 Host 场景下传感器健康通过 Entity.BelongsToSystem 属性区分归属，但缺少跨 Host 的故障隔离——一个 Host 下的传感器故障聚合到 global_management 后可能影响全局健康状态展示。改进方向：按 Host 分组独立计算健康状态，仅透出当前活跃 Host 的健康，非活跃 Host 的传感器故障不参与全局健康聚合。
