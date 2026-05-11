---
component: thermal_mgmt
layer: mds_framework
category: 业务组件
deps: [basic_cooling.cooling_abnormal_device.abnormal_fan, basic_cooling.cooling_abnormal_device.abnormal_pump, basic_cooling.cooling_config.air_config, basic_cooling.cooling_config.base, basic_cooling.cooling_config.fans_config, basic_cooling.cooling_config.pumps_config, basic_cooling.cooling_device.base, basic_cooling.cooling_device.cooling_fans, basic_cooling.cooling_device.cooling_group, basic_cooling.cooling_device.cooling_pumps]
consumed_by: [redfish, web, ipmi, chassis_control, sensor_monitor]
primary_lang: [lua]
---

# thermal_mgmt — BMC 散热管理组件，负责风扇/液冷泵/关断阀的调速控制、状态监测、异常策略与信息展示

## 1. 职责概述

thermal_mgmt 是 openUBMC 散热子系统核心组件，运行于 MDS 框架之上。组件以 Lua 实现，通过 skynet 协程调度，集成 PID 控制算法，实现从温度传感器采集到散热器件（风扇、液冷泵、关断阀）转速下发的完整闭环。

**核心能力**：
- **散热器件管理**：风扇/液冷泵/关断阀的发现、识别、在位检测、槽位管理。支持双转子风扇（前/后转子独立监测）、风扇型号自动识别（基于转速与转子数量匹配 FanType）。
- **多模式调速**：Auto（PID 自动计算）、Manual（用户设定固定转速，支持超时自动恢复）、Mixed（PID 转速与手动转速取最大值，保证最低散热能力）三种模式。模式切换支持 Memory / ResetPeriod / PoweroffPeriod 三种持久化类型。
- **智能散热策略（SmartCooling）**：EnergySaving（节能）、HighPerformance（高性能）、LowNoise（低噪音）、Custom（自定义目标温度）四种模式，每种模式对应一组预定义的目标温度，切换时自动适配 CoolingRequirement 的温度值。
- **PID 调速闭环**：通过 `cooling_pid_intf` 模块与 C 层 PID 库交互，下发温度传感器读数、温度-转速策略表（CoolingPolicy）、设备配置（最大/最小 PWM），PID 返回各散热器件目标 PWM 百分比。支持 PID 控制模式选择（慢升快降/快升慢降/慢升慢降/快升快降）。
- **精细化调速策略生效判定**：CoolingPolicy 支持多条件组合生效判定——风扇类型匹配、硬盘背板型号/数量匹配、PCIe 卡型号/数量匹配、SmartCooling 模式匹配、调速控制模式（手动/自动）匹配。所有条件同时满足时策略才生效。
- **异常调速补偿**：风扇/液冷泵出现转速异常、不在位、停转等故障时，根据 AbnormalFan/AbnormalPump 配置的优先级和补偿转速，自动提升其他正常器件的 PWM，确保系统散热不降级。
- **关断阀巡检**：支持月度例行巡检，批量读取开度值、与标定值对比校验，上报健康状态和日志。
- **平滑重启支持**：BMC 重启时，制造模式（FT）风扇保持 50%，正常模式满转 100%；重启取消时恢复原调速模式。
- **资产信息导出**：支持一键收集风扇/散热信息（fan_info.txt、thermal_info.txt），含在位状态、PWM、转速、型号、部件编码等。
- **MPC 外部控制**：支持通过 RPC 接口（SetMinPWM）外部注入调速值，PID 计算值与 MPC 值取最大，实现模型预测控制协同。

**子模块组织**：源码按功能域划分在 `src/lualib/` 下：顶层散热对象管理（fan/pump/valve object manager）、basic_cooling 散热核心（cooling_mgmt 主循环、cooling_policys 策略、cooling_requirements 温度点、cooling_pid_intf PID 接口、exception_policy 异常策略、data_keeping 数据采集）、config_mgmt 配置导入导出、ipmi_service IPMI 命令处理。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| Fan | 提供 | MDB/D-Bus | 单个风扇资源，含在位/型号/转速/状态/错误信息 |
| Metric | 提供 | MDB/D-Bus | 风扇指标采集数据接口 |
| FanType | 提供 | MDB/D-Bus | 风扇型号定义（最大转速/功率范围/单双转子） |
| Fans | 提供 | MDB/D-Bus | SystemsFans，批量风扇管理，批量设置 PWM |
| Pumps | 提供 | MDB/D-Bus | Pumps 批量液冷泵管理，批量设置 PWM |
| Pump | 提供 | MDB/D-Bus | 单个液冷泵资源，含在位/型号/状态/PWM |
| Valves | 提供 | MDB/D-Bus | Valves 关断阀集合，巡检控制 |
| Valve | 提供 | MDB/D-Bus | 单个关断阀资源，含开度/标定开度/巡检结果 |
| FanGroup | 提供 | MDB/D-Bus | 风扇组，含槽位列表和复位转速百分比 |
| PumpGroup | 提供 | MDB/D-Bus | 液冷泵组资源接口 |
| CoolingConfig | 提供 | MDB/D-Bus | 散热基础配置（最小/最大转速、控制模式） |
| DiskCoolingConfig | 提供 | MDB/D-Bus | 硬盘散热相关配置 |
| AirCoolingConfig | 提供 | MDB/D-Bus | 风冷配置（最大允许转速百分比、最小转速使能） |
| FanSnapshot | 提供 | MDB/D-Bus | 风扇调速快照（获取当前生效策略因子） |
| LiquidCoolingConfig | 提供 | MDB/D-Bus | 液冷配置（最大泵数量） |
| CoolingFan | 提供 | MDB/D-Bus | 散热风扇对象（槽位、最大支持 PWM） |
| CoolingPump | 提供 | MDB/D-Bus | 散热液冷泵对象 |
| CoolingRequirement | 提供 | MDB/D-Bus | 温度需求点定义（目标温度、生效条件、备份温度点） |
| CoolingPolicy | 提供 | MDB/D-Bus | 温度-转速调速曲线（温度数组、转速数组、生效条件） |
| CoolingArea | 提供 | MDB/D-Bus | 散热区域（关联 Policy/Requirement/Device 的聚合） |
| CoolingPolicies | 提供 | MDB/D-Bus | 调速曲线集合操作接口 |
| Pumps | 提供 | MDB/D-Bus | ThermalSubsystem 下液冷泵资源 |
| Metrics | 提供 | MDB/D-Bus | ThermalSubsystem 指标数据 |
| ThermalMgmt | 提供 | MDB/D-Bus | 散热管理主服务入口 |
| ThermalControlStrategy | 提供 | MDB/D-Bus | 散热控制策略（获取当前生效算法/策略因子） |
| basic_cooling_config | 导出 | Lua Module | 基础散热配置（风扇组转速差修正、PSU 风扇校准） |
| fans_manager | 导出 | Lua Module | 风扇批量管理器，PWM 芯片通信 |
| fan_group_object | 导出 | Lua Module | 风扇组对象管理，含槽位与复位转速 |
| fan_group_policy_object | 导出 | Lua Module | 风扇组策略（组间转速差/转速比限制） |
| fan_info | 导出 | Lua Module | 风扇持久化信息（FanId/SystemId/型号/位置） |
| fan_obj_manager | 导出 | Lua Module | 单风扇对象管理，状态跟踪与 PWM 下发 |
| singleton(fan_service) | 导出 | Lua Module | 风扇服务核心（单风扇/批量 PWM、风扇组转速修正、重启处理） |
| fan_type_obj_manager | 导出 | Lua Module | 风扇型号定义查询（最大转速/功率/识别参数） |
| singleton(metric_collect) | 导出 | Lua Module | 风扇指标数据采集与 D-Bus 暴露 |
| Singleton(power_supplies) | 导出 | Lua Module | PSU 风扇转速同步下发 |
| pumps_manager | 导出 | Lua Module | 液冷泵批量管理器 |
| pump_group_object | 导出 | Lua Module | 液冷泵组对象管理 |
| pump_obj_manager | 导出 | Lua Module | 单泵对象管理，状态跟踪与实际 PWM 记录 |
| singleton(pump_service) | 导出 | Lua Module | 液冷泵服务核心（批量 PWM 下发） |
| singleton(valve_service) | 导出 | Lua Module | 关断阀服务核心（开度读写） |
| valves_manager | 导出 | Lua Module | 关断阀集合管理（巡检调度） |
| valve_obj_manager | 导出 | Lua Module | 单阀对象管理（开度校验、巡检动作） |
| thermal_configuration_manager | 导出 | Lua Module | 散热配置管理（Standby 检测、风扇槽位重分配） |
| thermal_mgmt_app | 导出 | Lua Module | 散热管理主应用（服务编排、IPMI/RPC 注册、对象生命周期回调） |
| thermal_mgmt_utils | 导出 | Lua Module | 操作日志、机箱类型查询等工具方法 |
| singleton(cooling_init_service) | 导出 | Lua Module | 启动阶段风扇转速初始化（根据 BMC 复位类型和上下电状态） |
| singleton(cooling_mgmt) | 导出 | Lua Module | 散热调速核心主循环——策略扫描→PID 计算→PWM 下发→异常补偿 |
| cooling_pid_intf | 导出 | Lua Module | PID C 库接口封装（配置下发、传感器读数、转速回读） |
| Singleton(cooling_policys) | 导出 | Lua Module | 散热策略管理（生效条件判定、自定义策略设置、迟滞配置） |
| Singleton(cooling_requirements) | 导出 | Lua Module | 温度需求点管理（有效性判定、SmartCooling 温度切换、备份温度点） |
| cooling_service | 导出 | Lua Module | 散热子系统服务编排（对象管理+IPMI+RPC+配置导入导出初始化） |
| Singleton(cooling_utils) | 导出 | Lua Module | 散热公共工具（日志/IPMI 操作/数组校验/频率限制日志） |
| Singleton(exp_mgmt) | 导出 | Lua Module | 异常策略管理（故障器件检测→补偿转速计算→策略合并） |
| plugin_method_init | 导出 | Lua Module | 私有 RPC 方法注册 |
| server (config_mgmt) | 导出 | Lua Module | 出厂定制化配置导入/导出服务 |
| singleton(interface_config) | 导出 | Lua Module | D-Bus 接口级配置读写（风扇模式/手动转速/SmartCooling/自定义温度） |
| Singleton(abnormal_fan) | 导出 | Lua Module | 风扇异常设备策略（故障转速补偿计算） |
| Singleton(abnormal_pump) | 导出 | Lua Module | 液冷泵异常设备策略（故障转速补偿计算） |
| Singleton(air_config) | 导出 | Lua Module | 风冷专用配置（最大允许转速/最小转速/持久化模式） |
| Singleton(fans_config) | 导出 | Lua Module | 风扇配置管理（手动转速/模式持久化/混合模式支持） |
| Singleton(pumps_config) | 导出 | Lua Module | 液冷泵配置管理（手动转速/模式/MaxPumpNum） |
| Singleton(cooling_fans) | 导出 | Lua Module | 散热风扇设备集合（批量/单风扇手动转速下发） |
| Singleton(cooling_pumps) | 导出 | Lua Module | 散热液冷泵设备集合 |
| singleton(cooling_group) | 导出 | Lua Module | 散热设备组查询（按风扇组/泵组获取控制表） |
| Singleton(thermal_subsystem) | 导出 | Lua Module | 散热子系统总功耗统计与指标数据管理 |
| 各 data_keeping 模块 | 导出 | Lua Module | 外部数据采集（CPU/内存/磁盘/PCIe卡/硬盘背板/FruCTL/温度传感器/风扇板/制造模式） |

## 3. 内部模块架构

组件按功能域分为以下几层（源码均在 `src/lualib/` 下）：

**第 1 层 — 主应用入口**：
- `thermal_mgmt_app.lua` — 散热管理应用主类。创建 fan/pump/valve 三大服务实例，初始化 metric_collect，注册 IPMI 命令（GetFanSpeed/GetTotalFanPower/GetValveOpeningDegree/SetValveOpeningDegree/GetValveStandardOpeningDegree），注册 RPC 方法（SetFanPWM/FansSetPWM/PumpsSetPWM/ValvesStartPatrol），管理 D-Bus 对象生命周期回调，注册平滑重启回调，初始化 debug 服务（PID 版本/打印模式/配置使能）。
- `main.lua` — skynet 服务入口，注册 `thermal_mgmt` 唯一服务名，启动 `thermal_mgmt_app` 实例。

**第 2 层 — 散热核心引擎 (basic_cooling/)**：
- `cooling_service.lua` — 散热子系统服务编排器。创建 cooling_utils、cooling_init_service（启动阶段转速初始化），等待基础对象就绪后启动 cooling_mgmt（调速主循环）、cooling_ipmi（IPMI 命令处理）、cooling_rpc（RPC 接口）、interface_config（D-Bus 配置）、config_server（导入导出）。串联平滑重启的 prepare/cancel/action 回调。
- `cooling_mgmt.lua` — **散热控制核心主循环**。`start_cooling_job()` 执行 1s 周期策略扫描（上层：温度点有效性更新、SmartCooling 模式切换、策略生效/失效标记；中层：PID 配置同步下发）；2s 周期散热设备控制（`cooling_device_control`），依次执行：更新控制模式→PID 计算 PWM→RPC 外部 PWM 合并→异常策略补偿→混合模式手动转速兜底→最大允许转速限制→PWM 下发。管理三种模式切换：Auto/Manual/Mixed，支持手动超时自动转自动。风扇 id 与泵 id 通过 +128 偏移区分。
- `cooling_pid_intf.lua` — PID C 库交互层。下发温度策略配置（`cooling_set_tempconfig_to_pid`）、环境策略配置（`cooling_set_envtempconfig_to_pid`）、设备配置（`cooling_set_device_config_to_pid`）、传感器读数（`cooling_send_temp_to_pid`）、传感器名称映射（`cooling_sensor_name_to_pid`）、告警转速（`cooling_tell_almspd_to_pid`）、风扇实际转速回读（`cooling_fan_speed_to_pid`）、PID 控制模式（`cooling_send_pid_control_mode`）、策略下发（`cooling_send_pid_strategy`）。
- `cooling_policys.lua` — 散热策略管理。管理所有 CoolingPolicy 对象，提供策略生效条件综合判定（`policy_valid_detect`）——风扇类型/硬盘背板型号与数量/PCIe 卡型号与数量/SmartCooling 模式/控制模式（手动模式下对应介质的策略不生效）。支持自定义策略设置与导入时转速不低于 CSR 曲线的校验。无有效策略时自动选择 PolicyIdx 最小的策略作为默认生效策略。
- `cooling_requirememts.lua` — 温度需求点管理。管理 CoolingRequirement 对象，支持按类型获取（Inlet/CPU/NPU/Memory），槽位偏移 ID 编码（baseId << 8 | Slot），有效性判定（依赖 CoolingArea 关联的 Policy/Fan/Liquid 组非空），SmartCooling 模式切换时自动更新目标温度（EnergySaving→索引 1、HighPerformance→索引 2、LowNoise→索引 3、Custom→使用 CustomTargetTemperature）。
- `exception_policy.lua` — 异常策略核心。`exception_scan()` 遍历所有 CoolingRequirement，检测其关联器件的温度传感器状态（不可达/高温），按优先级匹配 AbnormalFan/AbnormalPump 策略，计算补偿转速（取策略转速与 PID 计算转速的最大值），生成异常速度表供 `cooling_mgmt` 合并使用。
- `cooling_init_service.lua` — BMC 启动阶段风扇转速初始化。根据 BMC 复位类型（硬复位/软复位）和系统上下电状态，在 PID 接管调速前下发定制转速（InitLevelInStartup，缺省 100%），确保启动期间散热安全。
- `cooling_ipmi_init.lua` — 注册 cooling 相关 IPMI 命令（SetFanCtlMode/GetFanCtlMode/SetFanLevel/GetFanLevel/SetCoolingMode/GetCoolingMode/GetFanSpdProps/GetInletPolicy/SetInletPolicy/GetInitCoolingUnitLevel/SetInitCoolingUnitLevel）。
- `cooling_utils.lua` — 公共工具集。频率限制日志（`frequency_limit_log`）、数组升序/非降序检查、IPMI 权限校验、表信息格式化、数组平坦化、RPC U8 数组解析、文件写出。
- `plugin_method_init.lua` — 注册业务私有 RPC 方法到 base_service。

**第 3 层 — 散热接口 (basic_cooling/cooling_intf/)**：
- `cooling_objs.lua` — D-Bus 对象生命周期管理。处理 CoolingArea/AbnormalFan/CoolingRequirement/CoolingPolicy 等对象的 add/delete/preprocess 回调，管理风扇/泵/基础对象添加完成状态，触发 AirCoolingConfig 自动创建。
- `cooling_ipmi.lua` — IPMI 散热命令实现。风扇控制模式（SetFanCtlMode/GetFanCtlMode）、风扇转速级别（SetFanLevel/GetFanLevel）、散热模式（SetCoolingMode/GetCoolingMode）、风扇属性（GetFanSpdProps）、进风口策略（GetInletPolicy/SetInletPolicy）、启动转速级别（GetInitCoolingUnitLevel/SetInitCoolingUnitLevel）。
- `cooling_rpc.lua` — RPC 接口实现。SmartCooling 模式设置、介质设置、手动转速、控制模式及持久化、自定义目标温度查询、最小 PWM 设置（外部 MPC 注入）、器件热区查询、最小风扇转速使能。

**第 4 层 — 数据采集 (basic_cooling/data_keeping/)**：
- `base.lua` — 数据采集基类。D-Bus 接口监听与属性同步，支持路径校验、对象信息刷新、接口属性同步回调。
- `cpu_data_keeping.lua` — CPU 对象监听与型号采集。
- `memory_data_keeping.lua` — 内存对象监听与型号采集。
- `disks_data_keeping.lua` — 磁盘温度传感器监听（HDD/SSD/NVMe 按前后置分类），最大温度记录与配置同步。
- `cards_data_keeping.lua` — PCIe 卡监听与已加载卡列表维护。
- `hddbackplane_data_keeping.lua` — 硬盘背板监听与已加载背板列表维护。
- `threshold_sensor_data_keeping.lua` — 温度阈值传感器监听与读数更新。
- `fan_board_data_keeping.lua` — 风扇板总功耗采集。
- `fructl_data_keeping.lua` — FruCTL 数据监听，获取系统上下电状态。
- `bmc_soc_data_keeping.lua` — BMC SoC 数据监听，获取 BMC 复位类型（硬复位/软复位）。
- `external_data_keeping.lua` — 外部数据采集总入口，聚合所有 data_keeping 子模块。
- `manufacture.lua` — 制造模式检测（装备包/FT/ST）。

**第 5 层 — 设备对象管理**：
- `fan_object.lua` — 单风扇对象。管理在位状态、型号识别、PWM 读写、错误计数、前后转子状态。
- `fan_type_object.lua` — 风扇型号定义。高速/低速识别区间、最大转速、功率范围、单双转子标志。
- `fans_object.lua` — 风扇批量管理。PWM 芯片通信、批量 PWM 下发。
- `fan_group_object.lua` — 风扇组。槽位列表、复位转速百分比。
- `fan_group_policy_object.lua` — 风扇组策略。组间转速差阈值（策略类型 1）、组间转速比（策略类型 2）。
- `fan_info.lua` — 风扇持久化信息 MDB 对象。
- `pump_object.lua` — 单泵对象。在位、状态、实际/预期 PWM、停转/转速异常检测。
- `pumps_object.lua` — 泵批量管理。
- `pump_group_object.lua` — 泵组对象。
- `valve_object.lua` — 单阀对象。开度设置与校验、巡检动作执行。
- `valves_object.lua` — 阀集合管理。巡检调度（例行/手动触发）、巡检状态跟踪。
- `basic_cooling_config.lua` — 基础散热配置对象。风扇组转速差计算、PSU 风扇转速校准。
- `thermal_configuration.lua` — 散热配置管理。Standby 检测、风扇槽位重分配、风扇对象收集。
- `power_supplies.lua` — PSU 风扇 PWM 下发。
- `metric_collect.lua` — 风扇指标数据采集与格式化。

**第 6 层 — 配置与 IPMI 服务**：
- `config_mgmt/server.lua` — 配置导入导出服务。business_config（业务配置导出/导入）、customize_config（出厂定制配置导出/导入）。
- `config_mgmt/interface_config.lua` — D-Bus 接口级配置。风扇控制模式/手动转速/SmartCooling 模式/自定义目标温度/自定义进风口策略的读写。
- `config_mgmt/business_config.lua` — 业务配置的 on_import/on_export 实现。
- `config_mgmt/customize_config.lua` — 出厂定制配置的 on_import/on_export 实现。
- `ipmi_service/fan_ipmi.lua` — 风扇 IPMI 命令（GetFanSpeed/GetTotalFanPower）。
- `ipmi_service/valve_ipmi.lua` — 关断阀 IPMI 命令（GetValveOpeningDegree/GetValveStandardOpeningDegree/SetValveOpeningDegree）。

## 4. 数据流

```
                          ┌──────────────────────────────────────┐
                          │          D-Bus / 温度传感器           │
                          │  (CPU Temp, Inlet Temp, Disk Temp...) │
                          └──────────────┬───────────────────────┘
                                         │
                          ┌──────────────▼───────────────────────┐
                          │        data_keeping 数据采集层        │
                          │  threshold_sensor / cpu / memory /    │
                          │  disks / cards / hddbackplane /       │
                          │  fan_board / fructl / bmc_soc         │
                          └──────────────┬───────────────────────┘
                                         │ sensor readings
                          ┌──────────────▼───────────────────────┐
                          │       cooling_requirements            │
                          │  温度需求点有效性判定 + 目标温度更新    │
                          └──────────────┬───────────────────────┘
                                         │
                          ┌──────────────▼───────────────────────┐
                          │        cooling_policys                │
                          │  调速策略生效条件判定（多条件组合）     │
                          └──────────────┬───────────────────────┘
                                         │ 策略表
                          ┌──────────────▼───────────────────────┐
                          │         cooling_pid_intf              │
                          │  PID C 库: 传感器读数→PWM 计算        │
                          └──────────────┬───────────────────────┘
                                         │ 目标 PWM 表
                          ┌──────────────▼───────────────────────┐
                          │         cooling_mgmt                  │
                          │  转速合并: PID + RPC(MPC) + 异常策略   │
                          │  + 混合模式手动兜底 + 最大转速限制      │
                          └──────────────┬───────────────────────┘
                                         │
                    ┌────────────────────┼────────────────────┐
                    │                    │                    │
          ┌────────▼───────┐  ┌─────────▼────────┐  ┌───────▼─────────┐
          │  fan_service   │  │  pump_service    │  │  valve_service  │
          │  风扇组转速修正 │  │  批量 PWM 下发   │  │  开度/巡检管理   │
          │  批量/单风扇PWM│  │                  │  │                 │
          └────────┬───────┘  └─────────┬────────┘  └───────┬─────────┘
                   │                    │                    │
          ┌────────▼───────┐  ┌─────────▼────────┐  ┌───────▼─────────┐
          │ fans_object /  │  │ pumps_object /   │  │ valves_object / │
          │ fan_object     │  │ pump_object      │  │ valve_object    │
          │ (硬件通信/状态) │  │ (硬件通信/状态)   │  │ (硬件通信/状态)  │
          └────────┬───────┘  └─────────┬────────┘  └───────┬─────────┘
                   │                    │                    │
          ┌────────▼────────────────────▼────────────────────▼─────────┐
          │                    散热硬件 (PWM Chip / I2C / GPIO)         │
          └────────────────────────────────────────────────────────────┘
```

**关键数据流说明**：
1. **传感器→PID 闭环**：`data_keeping` 模块监听 D-Bus 温度传感器属性变化，`cooling_mgmt` 在 1s 周期内通过 `cooling_pid_intf.cooling_send_temp_to_pid()` 将温度值送入 PID C 库。
2. **策略生效链**：`cooling_requirements` 判断温度点是否有效 → `cooling_policys` 判断策略是否满足多条件 → 通过 `cooling_pid_intf` 下发给 PID。策略变化时触发 `policy_updated_flag`，仅增量同步。
3. **多算法 PWM 合并**：PID 计算值、MPC（RPC 注入）值、异常策略补偿值三者取最大值，混合模式下再与手动转速取最大值，最后受最大允许转速百分比限制。
4. **风扇组转速修正**：`fan_service:fan_group_speed_adjust()` 在下发前执行 `basic_cooling_config` 的转速差修正和 `fan_group_policy` 的组间转速比修正。
5. **PWM 实际值同步**：`fan_service` 下发后更新 `fans_pwm` 表，通过 signal 机制通知 `cooling_mgmt` 将实际 PWM 同步回 PID 用于下一轮计算。

## 5. 依赖关系

```
thermal_mgmt
├── 依赖的 MDS 框架组件
│   ├── mc.class (类系统)
│   ├── mc.singleton (单例模式)
│   ├── mc.logging (日志)
│   ├── mc.mdb (D-Bus 总线)
│   ├── mc.mdb.object_manage (对象生命周期)
│   ├── mc.orm.object_manage (ORM 对象管理)
│   ├── mc.orm.tasks (协程任务)
│   ├── mc.privilege (权限)
│   ├── mc.context (上下文)
│   ├── mc.signal (信号)
│   ├── mc.mc_admin (依赖检查)
│   └── mc.mdb.micro_component.{reboot, debug} (重启/调试)
├── 依赖的外部库
│   ├── skynet (协程框架)
│   ├── libpid (PID C 库)
│   ├── lsqlite3 (SQLite 持久化)
│   └── cjson (JSON 序列化)
├── 依赖的同组件子模块 (basic_cooling.*)
│   ├── cooling_abnormal_device.abnormal_fan
│   ├── cooling_abnormal_device.abnormal_pump
│   ├── cooling_config.{air_config, base, fans_config, pumps_config}
│   ├── cooling_device.{base, cooling_fans, cooling_group, cooling_pumps, thermal_subsystem}
│   ├── cooling_intf.{cooling_ipmi, cooling_objs, cooling_rpc}
│   ├── data_keeping.{base, bmc_soc, cards, cpu, disks, external, fan_board, fructl, hddbackplane, manufacture, memory, threshold_sensor}
│   ├── define.{cooling_enums, cooling_properties}
│   ├── cooling_init_service
│   ├── cooling_ipmi_init
│   ├── cooling_mgmt
│   ├── cooling_pid_intf
│   ├── cooling_policys
│   ├── cooling_requirememts
│   ├── cooling_service
│   ├── cooling_utils
│   ├── exception_policy
│   └── plugin_method_init
├── 依赖的其他 MDS 组件
│   ├── thermal_mgmt.service (MDS 服务基类)
│   ├── thermal_mgmt.client (D-Bus 客户端)
│   ├── thermal_mgmt.ipmi.ipmi (IPMI 路由)
│   └── thermal_mgmt.debug.service (调试服务, 可选)
├── 依赖的通用工具
│   ├── utils.core / utils.vos / utils.file
│   └── messages.custom (错误码消息)
└── 下游消费者
    ├── redfish — 通过 /redfish/v1/Thermal 等接口读取风扇/泵/温度资源
    ├── web — Web 风扇&散热界面读取资产信息与状态
    ├── ipmi — IPMI OEM 命令 (SetFanCtlMode/GetFanLevel/SetCoolingMode 等)
    ├── chassis_control — 机箱管理模块可能读取散热状态
    └── sensor_monitor — 传感器监控模块消费温度传感器数据
```

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| Fan.FanObjectName | None | String | 风扇对象名称 |
| Fan.PowerGood | None | U8 | 风扇电源状态 |
| Fan.DualConnector | None | U8[] | 双转子连接器配置 |
| Fan.SingleConnector | None | U8[] | 单转子连接器配置 |
| Fan.IdentifyStatus | 0 | U8 | 风扇识别状态 |
| FanType.FanTypeObjectName | None | String | 风扇型号对象名称 |
| FanInfo.FanId | 0 | U16 | 风扇持久化 ID |
| FanInfo.SystemId | 0 | U8 | 系统 ID |
| FanInfo.FanPosition | "" | String | 风扇物理位置 |
| FanInfo.Type | 0 | U8 | 风扇类型编号 |
| FanInfo.Model | "" | String | 风扇型号 |
| FanInfo.BOM | NA | String | BOM 编码 |
| FanInfo.PartNumber | NA | String | 部件编码 |
| FanInfo.FrontMaxSpeed | 10000 | U32 | 前转子最大转速(RPM) |
| FanInfo.RearMaxSpeed | 10000 | U32 | 后转子最大转速(RPM) |
| FanInfo.IsTwins | True | Boolean | 是否双转子风扇 |
| ThermalConfiguration.StandbyFan | 0 | U8 | Standby 下风扇是否可运转 |
| ThermalConfiguration.FanStartSlot | None | U8[] | 风扇起始槽位(下标=风扇板槽位, 值=起始槽位) |
| ThermalConfiguration.Id | 1 | U8 | 散热配置 ID |
| PWMChannel.PWMChannelObjectName | None | String | PWM 通道对象名称 |
| PWMChannel.ManageFans | None | U8[] | 本通道管理的风扇 ID 列表 |
| SystemsFans.SystemId | 1 | U8 | 风扇系统 ID |
| Fans.FansObjectName | None | String | 风扇集合对象名称 |
| Fans.PWMChip | None | U8[] | PWM 芯片配置 |
| Fans.SetPWMCmd | None | U32 | 设置 PWM 命令码 |
| Fans.WorkInStandby | 0 | U8 | Standby 下是否工作 |
| Pumps.PumpsObjectName | None | String | 泵集合对象名称 |
| Pumps.PWMChip | None | U8[] | 泵 PWM 芯片配置 |
| Pumps.SetPWMCmd | None | U32 | 泵设置 PWM 命令码 |
| Pump.PowerGood | None | U8 | 泵电源状态 |
| Valves.Id | 0 | String | 关断阀 ID |
| Valves.PatrolType | 0 | U8 | 巡检类型: 0=不巡检, 1=月度巡检 |
| Valves.InvalidLocationId | 0 | U8 | 无效槽位号 |
| BasicCoolingConfig.FanGroupSpeedDiffThresholdPercent | 32767 | S16 | 风扇组转速差阈值百分比(默认值不计算) |
| BasicCoolingConfig.PsuFanSpeedCalibration | 32767 | S16 | PSU 风扇转速校准值(默认值不下发) |
| BasicCoolingConfig.Id | 1 | U8 | 基础散热配置 ID |
| FanGroup.ResetSpeedPercent | 100 | U8 | BMC 重启转速百分比 |
| FanGroupPolicy.Id | None | U8 | 风扇组策略 ID |
| FanGroupPolicy.PolicyType | 0 | U8 | 策略类型: 1=组间转速差, 2=组间转速比 |
| FanGroupPolicy.FanGroupIds | None | U8[] | 风扇组 ID 列表 |
| FanGroupPolicy.RelativeGroupIds | None | U8[] | 相关风扇组 ID 列表 |
| FanGroupPolicy.SpeedPercentDifference | 32767 | S16 | 转速差/转速比百分比 |
| CoolingConfig.Id | None | U8 | 散热配置 ID |
| CoolingConfig.MinimalLevel | 0 | U8 | 最小转速百分比 |
| CoolingConfig.MaxLimitLevel | 100 | U8 | 最大转速百分比 |
| CoolingConfig.FanLevel | 20 | U8 | 风扇级别 |
| CoolingConfig.FanCtrlEnable | Enabled | String | 风扇控制使能 |
| CoolingConfig.CoolingWay | Proactive | String | 散热方式 |
| CoolingConfig.FanBoardNum | 1 | U8 | 风扇板数量 |
| CoolingConfig.OriginalSmartCoolingMode | "" | String | 原 SmartCooling 模式(升级保护) |
| CoolingConfig.InitLevelInStartup | 100 | U8 | 启动阶段初始转速百分比 |
| CoolingConfig.PIDControlMode | 1 | U8 | PID 控制模式: 1=慢升快降, 2=快升慢降, 3=慢升慢降, 4=快升快降 |
| AirCoolingConfig.Id | None | U8 | 风冷配置 ID |
| AirCoolingConfig.MaxAllowedSpeedPercent | 100 | U8 | 风扇最大允许转速百分比 |
| LiquidCoolingConfig.MaxPumpNum | 0 | U8 | 最大液冷泵数量 |
| CoolingFan.Slot | None | U8 | 散热风扇槽位号 |
| CoolingFan.MaxSupportedPWM | None | U32 | 风扇最大支持 PWM |
| CoolingRequirement.BaseId | None | U8 | 温度点基础 ID(同类器件共享) |
| CoolingRequirement.Slot | None | U8 | 槽位号(编码在 ID 后 8 位) |
| CoolingRequirement.Enabled | True | Boolean | 用户自定义温度点生效条件 |
| CoolingRequirement.IsValid | 1 | U8 | 当前温度点是否有效 |
| CoolingRequirement.BackupRequirementIdx | None | U64 | 备份温度点索引 |
| CoolingRequirement.IsBackupRequirement | False | Boolean | 是否作为备份温度点 |
| CoolingRequirement.ObtainTempFaildToValid | None | Boolean | 温度获取失败时强制有效 |
| CoolingRequirement.CoolingMedium | Air | String | 散热介质 (Air/Liquid) |
| CoolingRequirement.LiquidFailedValue | None | U64 | 液冷失败默认值 |
| CoolingRequirement.OriginTargetTemperatureCelsius | None | U8 | 原始目标温度(导入对比用) |
| CoolingPolicy.TemperatureArray | None | String | 温度数组(ByteString) |
| CoolingPolicy.FanSpeedArray | None | String | 风扇转速数组(ByteString) |
| CoolingPolicy.FanType | None | String[] | 生效前提: 匹配风扇型号列表 |
| CoolingPolicy.DiskTempUnavailableToValid | None | Boolean | 生效前提: 硬盘温度不可获取 |
| CoolingPolicy.HDDBackPlaneName | None | String[] | 生效前提: 匹配前置硬盘背板 |
| CoolingPolicy.HDDRearBackPlaneName | None | String[] | 生效前提: 匹配后置硬盘背板 |
| CoolingPolicy.HDDBackPlaneType | None | String | 硬盘背板类型 |
| CoolingPolicy.PCIeCardName | None | String[] | 生效前提: 匹配 PCIe 卡 |
| CoolingPolicy.CoolingMedium | Air | String | 散热介质 |
| CoolingPolicy.OriginTemperatureRangeLow | None | S16[] | 原始温度范围低值(导入对比用) |
| CoolingArea.LiquidCoolingDeviceGroup | [] | U8[] | 液冷设备组 |
| CoolingArea.Priority | 1 | U8 | 散热区域优先级 |
| AbnormalFan.Id | None | U32 | 风扇异常策略 ID |
| AbnormalFan.FanIdx | None | U32 | 故障风扇索引 |
| AbnormalFan.Status | None | String | 异常类型: Abnormalrotation/NotInPosition/StopRotation |
| AbnormalFan.FanGroup | None | U32[] | 受影响风扇组 |
| AbnormalFan.SpeedPercentage | 80 | U8 | 补偿转速百分比 |
| AbnormalFan.Priority | 1 | U8 | 优先级(数值越小越高) |
| AbnormalPump.Id | None | U32 | 泵异常策略 ID |
| AbnormalPump.DeviceId | None | U32 | 故障泵设备 ID |
| AbnormalPump.Models | None | String | 泵型号匹配 |
| AbnormalPump.LiquidCoolingIds | None | U32[] | 液冷设备补偿 ID 列表 |
| AbnormalPump.AirCoolingIds | None | U32[] | 风冷设备补偿 ID 列表 |
| AbnormalPump.LiquidCoolingPWMs | None | U8[] | 液冷补偿 PWM 列表 |
| AbnormalPump.AirCoolingPWMs | None | U8[] | 风冷补偿 PWM 列表 |
| ThermalSubsystem.Id | None | U8 | 散热子系统 ID |

## 7. 已实现创新点

1. **多算法协同调速架构**：PID + MPC（RPC 外部注入）+ 异常策略补偿三路 PWM 取最大值，实现不同算法来源的转速安全合并，任一算法要求更高转速时自动覆盖。
2. **混合模式 (Mixed Mode)**：PID 自动计算值与手动设定值取最大，既保证用户可设定最低转速，又不影响高温时 PID 主动提速，解决传统 Auto/Manual 二选一的局限。
3. **精细化调速策略生效条件**：CoolingPolicy 支持风扇类型、硬盘背板型号及数量、PCIe 卡型号及数量、SmartCooling 模式、调速控制模式的多维 AND 条件组合，实现不同硬件配置自动匹配最优散热曲线。
4. **SmartCooling 多模式切换与温度联动**：切换 EnergySaving/HighPerformance/LowNoise/Custom 模式时，自动索引 CoolingRequirement 中预配置的多组目标温度值并更新至 PID，避免手动逐一修改。
5. **异常设备分级补偿**：风扇/泵故障时按 AbnormalFan/AbnormalPump 优先级生成补偿转速，高优先级策略优先执行，确保关键散热区域不因单点故障降级。
6. **BMC 复位类型感知的启动转速策略**：区分硬复位（Cold Reset）和软复位（Warm Reset），结合系统上下电状态，在 PID 接管前精确控制启动阶段风扇转速，避免启动期间热冲击。
7. **风扇型号自动识别与双转子独立监测**：基于转速区间与转子数量自动匹配 FanType，前后转子独立监测在位/转速/故障，支持单转子故障时仍可调速。
8. **控制模式持久化分级**：支持 Memory（掉电丢失）、ResetPeriod（仅当次 BMC 会话）、PoweroffPeriod（跨 AC 掉电保持）三级持久化，满足不同运维场景需求。
9. **关断阀月度自动巡检**：例行巡检批量读取阀开度，与标定值对比校验误差，自动上报状态与日志，实现液冷系统阀门健康定期监控。

## 8. 设计局限与改进方向

1. **PID 双通道耦合**：当前 PID C 库读取接口（`CustomReadInfo`）将风扇和泵的 PWM 结果合并在同一缓冲区中通过 id 偏移量（+128）区分，两者调速周期（2s）绑定，无法独立调整风扇和泵的控制频率。
2. **异常策略仅支持转速提升**：AbnormalFan/AbnormalPump 异常策略仅支持对正常设备提升转速（取 max），不支持降速或关闭特定设备，在某些故障场景（如泵完全失效需关闭对应液冷回路）下灵活性不足。
3. **策略生效条件硬编码**：CoolingPolicy 的有效性判定条件（风扇类型、硬盘背板、PCIe 卡）硬编码在 `policy_valid_detect` 函数中，新增判定维度需要修改核心逻辑，缺乏插件化机制。
4. **无冗余散热路径概念**：当前 CoolingArea 的 FanIdxGroup/LiquidCoolingDeviceGroup/PolicyIdxGroup 三组独立配置，未显式建模"一组风扇+一组泵共同服务同一散热区域"的冗余关系，异常补偿时无法区分主/备散热路径。
5. **温度传感器直接依赖 D-Bus**：`data_keeping` 模块通过 D-Bus 属性监听获取温度值，传感器读取频率受 D-Bus 消息速率限制，高频温度波动场景下可能丢失瞬时峰值。
6. **大规模风扇配置复杂度**：风扇组策略（FanGroupPolicy）采用遍历所有组合的方式计算转速修正，多风扇组 + 多策略场景下计算量 O(N*M)，超大规模机箱（如 20+ 风扇）可能影响调速实时性。
7. **配置导入导出无版本兼容校验**：`business_config.on_import` / `customize_config.on_import` 直接解析 JSON 写入对象属性，未校验配置数据版本与当前固件的兼容性，跨版本导入可能导致属性值异常。
8. **关断阀仅支持月度巡检**：Valves 巡检类型仅 0（不巡检）和 1（月度巡检），无法支持按需即时巡检或更高频次（周/日）巡检，对于关键液冷系统的快速故障发现能力有限。
