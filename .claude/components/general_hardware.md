---
component: general_hardware
layer: device_interface
category: 硬件管理
deps: [card_manager.card_manager, card_manager.class.card, card_manager.class.nic.nic, card_manager.class.pcie.pcie, cjson, client, cpld_security_test.cpld_security_check, cpu_service.cpu_ipmi, debug.client, device_mgmt.comm_defs]
consumed_by: [framework, persistence, maca, led_mgmt, thermal_mgmt, power_mgmt, upgrade_mgmt, log_service, redfish, ipmi_service]
primary_lang: [lua]
---

# general_hardware -- BMC 通用硬件管理服务

## 1. 职责概述

`general_hardware` 是 BMC 固件中的核心设备接口层组件，负责通用硬件设备的全生命周期管理。其三大核心职责为：

1. **单板/插卡生命周期管理**：管理 CpuBoard、NpuBoard、ExpBoard、PsuBoard、FanBoard、HddBackplane、RiserCard、M2TransferCard、PeuBoard、UBInterfaceCard 等多种单板和插卡对象的创建、属性更新、健康监控与销毁。
2. **固件升级框架**：提供 CPLD/FPGA/MCU/VRD/Retimer/SRUpgrade 等逻辑器件的升级调度、热升级（无感升级）、生效管理；通过 `upgrade_subject` 观察者模式解耦升级流程与业务逻辑。
3. **设备代理与资源映射**：将南向设备树（PCIe 设备、GPU 卡、DPU 卡）同步到 Redfish 资源树，对外提供符合 D-Bus/MDB 规范的资源协作接口。

组件以 Skynet 服务形式运行，启动入口为 `src/service/main.lua`，通过 `dist/config.cfg` 挂载 framework、persistence、maca 等依赖模块。

## 2. 对外接口

`general_hardware` 对外提供 MDB/D-Bus 资源接口，涵盖单板、GPU、DPU、VRD、Retimer、安全模块、装备测试等域：

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| ProcessorMetrics | 提供 | MDB/D-Bus | GPU 功耗与性能指标资源接口 |
| Board / Unit | 提供 | MDB/D-Bus | ExpBoard、CpuBoard、NpuBoard、PsuBoard、PeuBoard、HddBackplane、FanBoard、RiserCard、M2TransferCard、BoardNICCard、BoardPCIeCard、ChassisBMC、UBInterfaceCard 等单板/插件拓扑与资产信息 |
| NpuBoards / NpuBoard / Metric | 提供 | MDB/D-Bus | NPU 模组功耗、性能指标与复位控制 |
| VrdMgmt / VrdChip / VrdPower / Metric | 提供 | MDB/D-Bus | VRD 电压调节器芯片的监控、功耗与版本管理 |
| Retimer | 提供 | MDB/D-Bus | Retimer 卡温度、状态、链路信息 |
| SecurityModule | 提供 | MDB/D-Bus | TPM/安全模块信息上报 |
| DPUCard / PCIeCard / Fault / Metrics / Processor / Manager / SOL / System / Hardware | 提供 | MDB/D-Bus | DPU 卡（BlueField/HyperCard）的综合管理接口 |
| GPU / Power / Status / Hardware / Processor | 提供 | MDB/D-Bus | GPU 卡（NVIDIA A6000/T4 等）资产、功耗、健康状态 |
| Manufacture / Extension | 提供 | MDB/D-Bus | DFT 装备测试接口：DftMemoryVolt、Dft12V0Vlot、Dft5V0Vlot、Dft3V3Vlot、DftCardPresence、DftButtonCell、DftCpld、DftHwChannel、DftFlash、DftJTAG、DftIOTest |
| MaintenanceCsr | 提供 | MDB/D-Bus | CSR 配置导入导出 |
| SmcFirmwareStatus | 提供 | MDB/D-Bus | SMC 固件升级状态查询 |
| UBPort / Status | 提供 | MDB/D-Bus | UB 接口卡端口状态 |
| Simulate | 提供 | MDB/D-Bus | Boards 模拟管理 |
| M2 | 提供 | MDB/D-Bus | M.2 转接卡管理 |
| Manufacturer | 提供 | MDB/D-Bus | DftMemoryVolt / Dft12V0Vlot / Dft5V0Vlot / Dft3V3Vlot / DftCardPresence / DftButtonCell / DftCpld / DftHwChannel / DftFlash / DftJTAG / DftIOTest 装备测试对象 |

Lua 模块导出（供框架和应用层调用）：

| 模块变量 | 导出方式 | 用途概述 |
|----------|----------|----------|
| gen_hw_app (singleton) | Lua Module | 应用主类，注册所有子服务、IPMI 命令、DFT 对象分发回调 |
| general_hardware_bus (singleton) | Lua Module | 封装 D-Bus 对象，供各子模块获取 bus 句柄 |
| c_service_manager (singleton) | Lua Module | 子服务注册中心，管理 card_manager、unit_manager、gpu_service 等生命周期 |
| c_bus_monitor_service (singleton) | Lua Module | FRU/UART 在位状态信号监控 |
| smc_dump_service (singleton) | Lua Module | SMC 全量寄存器一键收集 |
| upgrade_subject (singleton) | Lua Module | 升级观察者，分发 on_upgrade_prepare/process/finish/active 事件给 cpu_ipmi、dpu_ipmi 等观察者 |
| card_manager (singleton) | Lua Module | PCIe 网卡/GPU 卡生命周期管理 |
| unit_manager (singleton) | Lua Module | 单板对象分发工厂，根据 CSR 配置创建各类 Board 实例 |
| cpld_security_test (singleton) | Lua Module | CPLD 固件安全自检 |
| cpu_ipmi (singleton) | Lua Module | CPU 模块 IPMI 命令处理（功耗查询、系统信息参数） |
| dpu_service (singleton) | Lua Module | DPU 卡管理服务：信息轮询、上下电、串口切换、固件升级 |
| dpu_ipmi (singleton) | Lua Module | DPU 卡 IPMI 命令处理（联动复位查询） |
| gpu_service (singleton) | Lua Module | GPU 卡管理服务：设备树属性同步、BMA 信息查询、总功耗聚合 |
| gpu_ipmi (singleton) | Lua Module | GPU 卡 IPMI 命令处理 |
| ind_vrd_service (singleton) | Lua Module | 独立 VRD 升级服务（PMBus/SMC 协议），管理 VRD 芯片注册和固件升级 |
| vrd_manager (singleton) | Lua Module | VRD 监控管理：周期获取温度/电压信息，触发异常告警 |
| vrd_chip_service (singleton) | Lua Module | VRD 芯片子组件服务 |
| vrd_power_service (singleton) | Lua Module | VRD 功耗信息管理 |
| retimer_service (singleton) | Lua Module | Retimer 卡对象生命周期管理 |
| retimer_upg_service (singleton) | Lua Module | Retimer 卡升级服务 |
| security_module (singleton) | Lua Module | 安全模块服务，上报可信模块信息 |
| sr_upg_service (singleton) | Lua Module | SR 升级服务（EEPROM 类固件） |
| mcu_service (singleton) | Lua Module | MCU 版本管理、DFT 模式控制、dump 收集 |
| upgrade_service_handle (singleton) | Lua Module | MCU/VRD 升级入口统一调度 |
| upgrade_service_mcu (singleton) | Lua Module | MCU 升级具体实现 |
| upgrade_service_vrd (singleton) | Lua Module | VRD 升级具体实现 |
| maintenance_service (singleton) | Lua Module | 维护服务：CSR 导入导出任务管理 |
| ubport_service (singleton) | Lua Module | UB 端口链路状态监听 |
| fpga_package (singleton) | Lua Module | FPGA HPM 包缓存管理 |
| fpga_process (singleton) | Lua Module | FPGA 升级流程控制 |
| fpga_self_test (singleton) | Lua Module | FPGA 自检 |
| m (device_mgmt, singleton) | Lua Module | 设备管理入口，初始化 GPU 设备代理 |
| common (multihost, singleton) | Lua Module | 多主机场景公共逻辑 |
| common | Lua Module | 通用工具集：集合查找、字符串拼接、skynet 封装、包信息解析 |
| common_interface (singleton) | Lua Module | 通用接口：IPv4/IPv6/MAC/SN 获取、回调注册、BMC 监听注册 |
| common_ipmi | Lua Module | 通用 IPMI 命令：系统信息参数设置/获取、设备动作、NPU 板复位 |
| customize_cfg | Lua Module | 装备定制化：硬盘槽位号定制、CPLD 生效条件定制 |
| factory | Lua Module | 组件工厂：类名到实例的注册与查找 |
| fw_manager | Lua Module | 固件管理器：按 Position 和类型查找设备名、NodeID |
| import_export | Lua Module | CSR 配置导入/导出/校验 |
| imu_cmd | Lua Module | IMU 命令：NPU 功耗封顶设置与查询 |
| ipmi_util | Lua Module | IPMI 工具：厂商 ID 校验 |
| log_collector | Lua Module | 日志收集器：PMU 状态监听、PCIe 卡日志目录管理、过期日志清除 |
| metric_collect | Lua Module | CPU 电压指标采集 |
| progress_statistics | Lua Module | 升级进度统计：支持多子任务进度聚合 |
| smc_collect | Lua Module | SMC 日志/DUMP 收集 |
| add_event | Lua Module | 事件添加：MCU 错误码事件和通用错误码事件 |
| chip_lock (singleton) | Lua Module | 芯片锁：升级期间锁定/解锁芯片避免并发访问 |
| smc_firmware_status | Lua Module | SMC 固件升级详情查询 |
| vrd_comm_method | Lua Module | VRD 通信方法：dump 回调和异常监听 |
| event (Event) | Lua Module | 基础设施：事件生成和最新告警列表获取 |
| property_def | Lua Module | 属性宏定义 |
| Actuator | Lua Module | 并发执行器：支持并发运行和等待完成 |
| UpgradeProcess | Lua Module | 升级流程进度管理 |
| utils (gpu/dpu) | Lua Module | GPU/DPU 工具集：配置解析、固件解压、重试函数 |
| fructl_handler | Lua Module | FRU 控制：电源状态查询、上下电锁、策略异常设置 |
| retimer (多态) | Lua Module | Retimer 基类及 CS81532/M88RT51632 派生类 |
| retimer (agent, 多态) | Lua Module | Retimer Agent：5902L/CS81532/M88RT51632/jbog 型号的监控任务 |
| retimer_upg (多态) | Lua Module | Retimer 升级：5902L/CS81532/M88RT51632/jbog 型号的升级流程 |

## 3. 内部模块架构

组件按功能域划分 30+ 个子模块，核心分层如下：

### 3.1 应用启动层

- **main.lua** (`src/service/`)：Skynet 服务入口，加载 config.cfg，启动 gen_hw_app 主类。
- **general_hardware_app.lua**：应用主类 `gen_hw_app`（继承自 c_service）。ctor 中初始化 gen_hw_bus、注册各类 IPMI 命令（common_ipmi、cpu_ipmi、gpu_ipmi、dpu_ipmi）、初始化 DFT 对象分发回调（`on_add_dft_object`/`on_delete_dft_object`）、注册子服务（card_manager、unit_manager、gpu_service、dpu_service、mcu_service、vrd_manager、retimer_service、security_module、maintenance_service、ind_vrd_service 等）、注册重启方法。
- **general_hardware_bus.lua**：封装 D-Bus 总线对象，为单例模式，各子模块通过构造函数注入。
- **service_manager.lua**：子服务注册中心 `c_service_manager`，维护 `name -> service` 映射表。
- **signal_monitor.lua**：FRU 在位信号监控服务 `c_bus_monitor_service`。

### 3.2 单板管理层 (`unit_manager/`)

核心工厂模式，根据 CSR 配置创建各类 Board 对象：

| 子目录 | 管理域 | 关键类 |
|--------|--------|--------|
| `class/unit/bcu/` | 计算域 | `c_cpu_board`（CPU 板：版本轮询、BMC 启动标志管理） |
| `class/unit/acu/` | 加速域 | `c_npu_board`（NPU 板：健康监控、I3C 日志收集、告警生成） |
| `class/unit/exu/` | 扩展域 | `c_exp_board`（扩展板：CPLD/FPGA 版本更新、时间同步） |
| `class/unit/clu/` | 散热域 | `c_fan_board`（风扇板：功耗采集、状态轮询） |
| `class/unit/psu/` | 电源域 | `c_psu_board`（电源板：状态轮询） |
| `class/unit/peu/` | PCIe 交换域 | `c_peu_board`（PCIe 交换板） |
| `class/unit/seu/` | 存储域 | `c_hdd_backplane`（硬盘背板：槽位号管理），`c_m2_transform_card`（M.2 转接卡） |
| `class/unit/ieu/` | IO 扩展域 | `c_riser_card`（Riser 卡：MCU 状态轮询） |
| `class/unit/ubinterface/` | UB 接口域 | `c_ubinterface_card`（UB 接口卡），`ubport_service`（端口链路监控） |
| `class/unit/self_test/` | 自检域 | `c_logic_self_test`（逻辑器件硬件自检） |

所有 Board 类继承自基类 `c_unit`，提供版本号拼装、CPLD 自检、运行状态轮询、属性读写等通用能力。

### 3.3 固件升级框架

固件升级采用 **观察者模式**，核心流程为 `upgrade_subject` 分发事件 -> 各观察者响应：

- **upgrade_subject.lua**：升级主题（单例），管理 `upgrade_observers` 和 `active_observers` 映射表。根据固件类型（Mcu/Vrd/Cpld/FPGA/Retimer/SR/DPU）动态路由到对应处理器。
- **signal.lua**（`unit_manager/class/logic_fw/`）：CPLD 升级信号处理器，监听 `upgrade_subject` 的 prepare/process/finish/active 事件。
- **fw_upgrade.lua**：CPLD 升级主流程（prepare/process/finish 三阶段）。
- **iic_process.lua**：I2C 协议 CPLD 升级实现（支持 Anlu/Lattice/Pango 厂商）。
- **process.lua**：FPGA Flash 升级和 CPLD 组件升级调度。
- **comm_process.lua**：CPLD 升级通用流程：加载固件、SMC 可访问性控制、版本更新。
- **drivers_api.lua**：CPLD 设备信息获取和 JTAG 链路切换。
- **fw_cfgs.lua**：固件配置解析（HPM 格式）。
- **fw_init.lua**：CPLD 固件信息初始化与资源树注册（FirmwareInventory），包含生效条件判断、版本号获取、PLL 热切换监听。
- **valid.lua**：CPLD 生效管理：生效文件持久化、生效状态查询。
- **hot_upgrade.lua / hot_upgrade_logging.lua / hot_upgrade_operation.lua**：CPLD 无感升级（热升级）：寄存器保存/恢复、GPIO 信号控制。
- **fpga_signal.lua / fpga_process.lua / fpga_package.lua / fpga_self_test.lua / fpga_upgrade.lua**：FPGA 升级信号处理、流程控制、HPM 包管理、自检。
- **sr_upg_service.lua**：SR（EEPROM）升级服务，支持写保护芯片管理。
- **retimer_upg_service.lua** + `retimer_upg_*.lua`：Retimer 卡升级服务，多厂商多协议适配（5902L/CS81532/M88RT51632/jbog）。
- **mcu/upgrade/**：MCU 升级通用框架：`smbus_interface`（SMBus 协议）、`smc_interface`（SMC 协议）、`upgrade_object`（升级对象封装）、`upgrade_strategies`（升级策略）、`sub_component`（子组件版本管理）。
- **upgrade_service_handle / upgrade_service_mcu / upgrade_service_vrd / upgrade_service_object / upgrade_service_comm**：MCU/VRD 升级的统一调度层。
- **independent_vrd/**：独立 VRD 升级（PMBus 和 SMC 协议），支持 MP2882/SD500x 芯片。

### 3.4 设备代理与资源映射

- **device_mgmt/device_mgmt.lua**：设备管理入口，初始化 GPU 设备代理。
- **device_mgmt/gpu_mgmt.lua**：GPU 设备代理核心。监听南向设备树 `bmc.dev.Processor`/`bmc.dev.PCIeDevice` 的对象增删事件，将设备属性映射到资源树 `bmc.kepler.Systems.Processor.GPU` 接口上，支持双向同步。
- **device_mgmt/comm_fun.lua / comm_defs.lua**：通用设备树操作工具和常量定义。

### 3.5 GPU/DPU 卡服务

- **gpu_service/**：GPU 卡管理（NVIDIA Tesla T4 / RTX A6000 / VastAI），包括 FRU 信息获取、NVLink 拓扑监控、SMBus PostBox 通信、BMA 信息查询、总功耗聚合。
- **dpu_service/**：DPU 卡管理（BlueField / HyperCard），包括属性定时轮询、系统时间同步、SDI 槽位更新、上下电控制、串口连接监控、固件升级判断、告警管理。

### 3.6 MCU/VRD 管理

- **mcu/**：MCU 对象管理。`mcu_object` 为基类，`smbus_mcu_object` 和 `smc_mcu_object` 分别为 SMBus/SMC 协议的派生类，提供版本管理、固件信息注册。
- **vrd/**：VRD 管理。`vrd_mgmt_obj`（管理域聚合）、`vrd_object`（单 VRD 芯片）、`vrd_manager`（监控调度）组成三层架构，通过 IMU/MCU 接口获取电压/温度信息。

### 3.7 基础设施层

- **protocol/**：底层通信协议封装：`smc.lua`（SMC 协议）、`smbus.lua`（标准 SMBus）、`std_smbus.lua`（标准 SMBus 高级封装）、`i3c.lua`（I3C 协议）、`smbus_CS81532.lua`/`smbus_M88RT51632.lua`/`smbus_5902.lua`/`smbus_hypercard.lua`（厂商定制 SMBus）。
- **infrastructure/event.lua**：事件生成和最新告警列表查询。
- **release_command/**：发布命令：`smc_firmware_status`（固件状态查询）、`vrd_comm_method`（VRD dump 和异常监听）。

## 4. 数据流

### 4.1 单板对象创建流程

```
CSR配置（CSV）→ ORM 对象管理 → gen_hw_app:on_add_object(class_name, object, position)
  → unit_manager:add_xxxboard_obj_cb(object, position)
    → c_xxx_board.new(bus, object, position) 创建单板实例
    → 启动版本轮询任务（task_update_logic_version）
    → 启动 CPLD 自检任务（cpld_self_test）
    → 注册固件信息到 FirmwareInventory
```

### 4.2 固件升级流程

```
升级请求（IPMI/Redfish）→ upgrade_mgmt 组件
  → upgrade_subject:on_upgrade_prepare(ctx, system_id, firmware_type, cfg_path, ...)
    → 路由到对应处理器（signal / fpga_signal / upgrade_service_handle / sr_upg_service / retimer_upg_service）
      → prepare: 固件校验、芯片锁定、HPM 解析
      → process: 固件传输（I2C/SMC/Flash）、进度上报
      → finish: 芯片解锁、版本更新、生效任务注册
  → upgrade_subject:on_active_process(ctx, system_id, firmware_type)
    → 生效任务执行（复位/下电触发）
```

### 4.3 GPU/DPU 设备树到资源树同步流程

```
南向驱动上报 PCIe 设备 → (D-Bus 信号 ObjectAdded)
  → gpu_mgmt:on_add_device_obj(device_path)
    → 匹配 PCIeDevice -> GPU 映射表
    → 创建资源树对象（bmc.kepler.Systems.Processor.GPU）
    → 监听设备树属性变化（signal）
    → 属性变化时双向同步：dev_prop → resource_prop / resource_prop → dev_prop
```

### 4.4 VRD 监控数据流

```
周期轮询任务（vrd_manager:vrd_monitor_task）
  → vrd_mgmt:update_vrd_info(bus)
    → vrd_object:get_vrd_info_from_imu(bus, cpu_id)  -- 从 IMU 获取
    → vrd_object:update_vrd_temp() / update_vrd_voltage()
    → 异常时触发 vrd_comm_method:listen_vrd_abnormal()
      → 触发 dump 收集和告警上报
```

## 5. 依赖关系

```
← card_manager.card_manager       (PCIe卡管理)
← card_manager.class.card         (卡基类)
← card_manager.class.nic.nic      (网卡)
← card_manager.class.pcie.pcie    (PCIe设备)
← cjson                           (JSON解析)
← client                          (D-Bus客户端)
← cpld_security_test.cpld_security_check (CPLD安全自检)
← cpu_service.cpu_ipmi            (CPU IPMI命令)
← debug.client                    (调试客户端)
← device_mgmt.comm_defs           (设备管理常量)
← device_mgmt.comm_fun            (设备管理工具)
← device_mgmt.device_mgmt         (设备管理入口)
← device_mgmt.gpu_mgmt            (GPU设备代理)
← dpu_service.dpu_enums           (DPU枚举)
← dpu_service.dpu_ipmi            (DPU IPMI命令)
← dpu_service.dpu_object          (DPU对象)
← dpu_service.dpu_service         (DPU服务)
← dpu_service.dpu_upgrade_object  (DPU升级对象)
← dpu_service.utils               (DPU工具)
← general_hardware.client         (内部D-Bus客户端)
```

**下游消费者**（依赖 general_hardware 的组件）：

- `framework` -- 框架层，通过 systemd 启动 general_hardware 服务
- `persistence` -- 持久化服务，config.cfg 中依赖
- `maca` -- MACA 策略引擎，config.cfg 中依赖
- `upgrade_mgmt` -- 升级管理，调用 upgrade_subject 触发固件升级
- `redfish` / `ipmi_service` -- 北向接口，通过 D-Bus 查询资源树对象
- `thermal_mgmt` -- 散热管理，读取 VRD 温度数据
- `power_mgmt` -- 电源管理，查询单板/GPU/DPU 功耗
- `log_service` -- 日志服务，接收事件和告警
- `led_mgmt` -- LED 管理，响应故障码事件驱动数码管显示
- `device_tree` -- 南向驱动框架，GPU/DPU 设备对象由 gpu_service/dpu_service 消费
- `hwproxy` -- 硬件代理，通过 `/opt/bmc/lualib/hwproxy/plugins/general_hardware` 与底层硬件交互

## 6. 配置项

配置项通过 CSR（Customer Specific Requirement）方式注入，核心对象及属性如下：

**单板类**：`ExpBoard` / `CpuBoard` / `NpuBoard` / `PsuBoard` / `PeuBoard` / `HddBackplane` / `FanBoard` / `RiserCard` / `M2TransferCard` -- 通用属性：`PcbID` (U8)、`LogicVersionID` (U8)、`RefMCUChip` (U8[])、`RefSMCChip` (U8[])、`Container` (String)、`CpldTestReg` (U32)、`Count` (U8, 默认 0)、`CpldTestNum` (U8, 默认 1)。

**固件类**：
- `LogicFirmware`：`UId`、`Name`、`SoftwareId`、`Manufacturer`、`Version`、`Location`、`SmcChip`、`I2CUpgradeChip`、`I2CUpgradeLockChip` -- 定义一片 CPLD 的升级参数。
- `MCUFirmware`：`UID`、`SoftwareId`、`RefChip`、`LockChip`、`Address`、`Protocol`（SMC/SMBus） -- 定义一片 MCU 的升级参数。
- `VRDFirmware`：`UID`、`BoardType`、`ChipType`（MP2882/SD500x）、`SoftwareId`、`RefChip`、`Address`、`Protocol` -- 定义一片 VRD 的升级参数。
- `Retimer`：`RetimerId`、`LoadSequence`、`RefChip`、`LockChip`、`ChipVersion`、`UpgradeGroup` -- 定义 Retimer 卡的升级参数。
- `SRUpgrade`：`UID`、`SoftwareId`、`Type`、`StorageChip`、`WriteProtect` -- 定义 EEPROM 类固件参数。

**升级扩展配置**：
- `CpldSpaceTest`：`TestFirmwares`、`RefreshFirmware`、`CpldResultRegister`、`WaitTime` -- CPLD 空间检测配置。
- `CpldValidating`：`SystemId`、`ValidatingCpldFlag` -- CPLD 生效状态标记。
- `CpldRestoreReg`：`RestoreReg`、`RestoreValue`、`RestoreDefaultValue`、`RestoreType` -- CPLD 无感升级后寄存器恢复配置。
- `CpldReadSignalReg`：`Reg`、`RefLogicFirmware` -- CPLD 无感升级信号寄存器。
- `CpldReset`：`Bcu` -- CPLD 复位配置。

**设备映射类**：
- `GPU`：`RefChip`、`DevBus`、`DevDevice`、`DevFunction` -- GPU 芯片引用与 PCIe 地址。
- `DPUCard`：`RefChip`、`LockChip`、`RefIdChip`、`RefWPChip`、`RefFrudata`、`RefBMCChip` -- DPU 卡芯片引用。
- `DPUCardMapping`：`SlotID`、`VendorID`、`DeviceID`、`SubVendorID`、`SubDeviceID` -- DPU 卡 PCIe ID 匹配表。
- `DPUCardHotplug`：`HotplugNotify` -- DPU 热插拔通知。

**其他**：
- `BoardSlotConfig`：`UID`、`SlotConfigs` -- 槽位配置。
- `DriveStartSlotConfig`：`Configurations` -- 硬盘起始槽位编码。
- `CustomizeSign`：`StartSlot`（Boolean）、`StartSlotItems`、`ActiveCondition`（默认 PowerOff）-- 定制化标志。
- `SystemInfoList`：`Id`、`SystemInfo` -- 系统信息列表。
- `FwUpdateCfgTable`：`Id`、`ComponentId`、`ComponentIdex`、`Uid` -- 固件升级配置表。
- `SmcCmdList`：`Chip`、`Type`、`Slot`、`Config` -- SMC dump 命令列表。
- `LogicSelfTest`：`RefChip`、`WriteReg`、`ReadReg`、`WriteVal`、`ReadVal`、`DebounceCount` (默认 3)、`PeriodMs` (默认 6000) -- 逻辑器件自检配置。
- `SmartNICDetection`：`UartPresence` (默认 0) -- 智能网卡 UART 在位检测。
- `VrdIPMIChannelConfig`：`Maps` -- VRD IPMI 通道映射配置。
- `SecurityModule`：`Id` -- 安全模块 ID。

## 7. 已实现创新点

1. **CPLD 无感升级（Hot Upgrade）**：升级前保存关键寄存器值，CPLD 复位后自动恢复，减少业务中断感知。通过 `CpldRestoreReg` / `CpldReadSignalReg` 配置驱动，`hot_upgrade_operation` 实现寄存器级持久化。
2. **观察者模式固件升级框架**：`upgrade_subject` 将固件升级事件与业务逻辑解耦，新增固件类型只需注册 parser 和 observer，无需改动核心流程。
3. **多厂商多协议适配**：CPLD（Anlu/Lattice/Pango，I2C/SMC 协议）、VRD（MP2882/SD500x，PMBus/SMC 协议）、Retimer（5902L/CS81532/M88RT51632/jbog，SMBus 协议）均通过策略模式统一到升级框架。
4. **设备树到资源树双向同步**：`gpu_mgmt` 实现南向 PCIe 设备属性（VendorId/DeviceId/BDF 等）到 Redfish 资源树属性的自动映射与双向同步，减少手动配置。
5. **独立 VRD 升级**：不依赖 MCU 协同，直接通过 PMBus/SMC 实现对 VRD 芯片的固件读写和生效，支持 MP2882 和 SD500x 两种主流 VRD 芯片。
6. **固件升级版本号检测**：升级前校验固件版本是否匹配，避免降级或无效升级。
7. **固件生效条件注册**：支持固件注册时携带生效条件（PowerOff/ResetBMC/None），生效任务执行时自动匹配条件。
8. **DPU 卡联动上下电**：支持 DPU 卡优雅下电，提供 Web 接口支持联动上下电控制。
9. **NPU 模组区域复位**：支持按区域（Region）复位 NPU 模组，通过 IPMI 命令指定区域类型。
10. **硬盘背板起始槽位号自动匹配**：根据 CSR 配置（腾讯定制/默认），自动计算并设置硬盘背板的起始槽位号。

## 8. 设计局限与改进方向

1. **单板对象工厂缺乏抽象基类注册机制**：`unit_manager` 中各类单板的 `add_xxxboard_obj_cb` / `delete_xxxboard_obj_cb` 模式高度重复，可抽取泛型注册方法减少模板代码。
2. **升级流程中的紧耦合问题**：`upgrade_subject` 依赖所有具体升级观察者（signal、fpga_signal、upgrade_service_handle 等），扩展新类型需要修改 `general_hardware_app.lua` 的初始化代码。
3. **MCU 升级超时控制粗糙**：`upgrade_object:wait_mcu_to_available` 使用固定超时，缺乏自适应重试策略，在网络抖动或芯片响应慢的场景下易失败。
4. **日志收集时机固化**：`log_collector` 仅在 PMU 状态变化和 OS 复位时触发，缺乏按需触发（如 Redfish 一键收集）的灵活调度机制，且 3 小时延迟启动配置写死在代码中。
5. **VRD 版本获取依赖单一路径**：VRD 信息从 IMU 获取，在 IMU 通信异常时无法降级到 MCU 直连读取，缺乏多路径容灾。
6. **CPU 占用优化空间**：当前多个 Board 对象各自启动独立轮询协程（`fork`），在大型整机（多 NPU/多 DPU）场景下协程数量膨胀，可考虑统一调度器合并轮询周期。
7. **错误码映射分散**：MCU/CPLD/VRD 的错误码与事件 ID 的映射散落在 `add_event.lua`、`gpu_object.lua`、`npu_board.lua` 等多处，缺乏统一的故障码注册中心。
8. **装备测试（DFT）对象与业务对象耦合**：DFT 对象（DftCpld、DftJTAG 等）通过 `gen_hw_app` 的 on_add_dft_object 分发，与业务对象的生命周期管理混合在同一入口，可独立为 DFT 子服务。
