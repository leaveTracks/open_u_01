---
component: pcie_device
layer: mds_framework
category: 硬件管理/PCIe子系统
deps: [biz_topo.biz_topo, biz_topo.biz_topo_service, biz_topo.class.base, biz_topo.class.bdf_config, biz_topo.class.business_connector, biz_topo.class.ipmi_channel_config, biz_topo.class.load_info, biz_topo.class.pcie_addr_info, biz_topo.class.serdes, biz_topo.class.ub_rule_cable_monitor_plugin, biz_topo.def, biz_topo.device_loader, biz_topo.signal_mgr, biz_topo.topo_monitor, biz_topo.topo_reader, cjson, class.types.SerDes, config_manage.config_manage, device.class.eth_device]
consumed_by: [fault_diagnosis, general_hardware, bios, hw_discovery, processor_metrics, memory_metrics, redfish, ipmi_service, box_diagnosis, web_ui]
primary_lang: [lua]
---

# pcie_device -- PCIe 设备拓扑管理、设备加载与 RAS 告警服务

## 1. 职责概述

`pcie_device` 是 BMC 南向 PCIe 子系统的核心组件，作为 Skynet 服务（服务名 `pcie_device`）运行。它从 CSR 配置分发中接收硬件拓扑对象，完成 PCIe 业务拓扑构建、设备加载/卸载、属性同步、RAS 告警管理及线缆检测的全生命周期管理。

五大子域：

| 子域 | 说明 |
|------|------|
| 业务拓扑构建 | 接收 PcieAddrInfo/BusinessConnector/SerDes/UnitConfiguration 等 CSR 对象，匹配 SerDes 与连接器，计算 BDF 映射，建立"源端(CPU SerDes) -> 对端(PCIe 槽位)"的完整拓扑链路 |
| 设备加载管理 | 根据持久化负载记录或 BIOS 上报的 BDF，加载 PCIeDevice/PCIeCard/OCPCard/EthDevice 等对象；支持 rootBDF 递归扫描自发现；管理插拔操作日志 |
| 属性同步 | 设备树与资源树双向同步：PcieAddrInfo -> PCIeDevice -> PCIeCard/OCPCard，以及 PCIeFunction 的 VID/DID/SSID 四元组 |
| RAS 告警 | 处理 CE/UE/Fatal/Parity/System Error，降带宽/降速率事件队列，JBOG 联动，Flash Recovery 故障检测，PCIe 卡初始化异常告警 |
| 线缆检测 | 通过 I2C/SMC 读取 UBC 线缆在位信息，匹配 UnitConfiguration 配置，检测未插稳/连接错误/组件不存在等异常并产生精细化告警 |

## 2. 对外接口

### 2.1 MDB/D-Bus 资源接口

| 接口名 | 方向 | 关键 RPC 方法 |
|--------|------|-------------|
| PCIeDevices | 提供 | CreatePCIeDevices, SetPcieErrorStatus, SetUCEByBIOS, SetBandwidthReduction, SetLinkSpeedReduced, SetDiagnosticFault, SetPredictiveFault, GetDeviceName, GetPCIeCardNum, SetFaultByBios |
| PCIeDevice | 提供 | RAS 子接口(CE/UE/Fatal/Parity/System Error/Bandwidth/LinkSpeed), BDF, ClassCode, DeviceName |
| PCIeFunction | 提供 | BDF, DeviceType, SlotId, RAS 记录, RelatedProcessorId |
| PCIeCard | 提供 | VendorID/DeviceID/SubVendorID/SubDeviceID, LinkWidth/Speed, SerialNumber/PartNumber, PcbVersion |
| OCPCard | 提供 | 继承 PCIeCard 属性集 |
| PCIeSlot | 提供 | ReadyToRemove, PowerOnSwitch, PowerControl 上下电 |
| PcieAddrInfo | 提供 | BDF, SlotID, ComponentType, ContainerUID, MultihostPresence, ReadyToEnumerate |
| BusinessConnector | 提供 | LinkWidth, MaxLinkRate, ConnectorType, SilkText, UpstreamResources |
| EthDevice | 提供 | BDF 同步, PortFunctionId 分配 |
| UnitConfiguration | 提供 | SlotType, SlotNumber, 线缆配置列表; 异常时产生 UnitConfigError |

### 2.2 IPMI 命令

| 命令 | 功能 |
|------|------|
| SetCpuBusSize | BIOS 上报 CPU PCIe 总线基地址和 Size |
| UpdateIntegratedPcieConfig | BIOS 上报集成 PCIe 控制器 BDF 更新 |
| GetDeviceLocationName | 通过 BDF 查询卡/网卡名称及位置 |
| WritePCIeVPDInfoToBmc | BIOS 上报 VPD 信息(SN/PN) |
| GetMezzSilkName/GetPcieSilkName/GetNicSilkName/GetRaidSilkName | 按设备类型查询丝印 |
| GetPCIeCardModel | 通过 BDF 查询卡型号 |
| GetPCIeDevPresentStatus | 查询设备在位 bitmap |
| SetPCIeCardBDFs/SetPCIeDiskBDFs/SetOCPCardBDFs | BIOS 上报 BDF 列表 |
| SetFDMInfoPCIeAddrInfo/SetFDMInfoMultiSystemPCIeAddrInfo | FDM 上报拓扑信息(含 MMIO) |

### 2.3 Lua 模块导出

共 35 个导出模块，按功能分组：

- **应用层**: `pcie_device_app`(class), `common`(table), `common_interface`(singleton), `software_event_mgmt`(singleton)
- **拓扑引擎**: `c_biz_topo`(class), `c_biz_topo_service`(singleton), `def`(table), `signal_mgr`(singleton), `c_topo_monitor`(class), `c_topo_reader`(class)
- **设备管理**: `c_device_service`(singleton), `c_device_loader`(class), `device_mgmt`(singleton), `pcie_device_mgmt`(singleton), `pcie_card_mgmt`(singleton)
- **设备类**: `c_pcie_device`, `c_pcie_card`, `c_ocp_card`, `c_pcie_function`, `c_pcie_slot`, `c_eth_device`, `c_pcie_card_flash_checker`
- **拓扑类**: `c_base`, `c_bdf_config`, `c_business_connector`, `c_load_info`, `c_pcie_addr_info`, `c_serdes`, `c_unit_configuration`, `c_ub_rule_cable_monitor_plugin`, `c_chassis_configuration`
- **UB 线缆**: `ub_cable_detection`(singleton), `c_node_port_addr`, `c_inter_node_cable_configuration`
- **基础设施**: `collection_helper`, `Event`, `log_helper`, `comm_fun`, `comm_defs`, `config_manage`, `service_manager`(singleton), `plug_record_mgmt`(singleton)
- **其他**: `imu_cmd`(2个), `manufacture_npucard`, `jbog_device_mgmt`
- **调试**: `pcie_mock`(singleton, pcall 可选加载)

详细路径见骨架第 2 节。

## 3. 内部模块架构

```
src/service/main.lua                 -- Skynet 服务入口
src/lualib/
├── pcie_device_app.lua              -- 主应用：RPC/IPMI 注册，对象生命周期回调分发
├── common.lua                       -- 通用工具：集合查找、事件生成、重试、Skynet 封装
├── common_interface.lua             -- 电源状态监听(FruCtrl.PowerState)、回调注册
├── software_event_mgmt.lua          -- TC 连接 CSR 失败事件、SMBIOS 就绪事件
├── plug_record_mgmt.lua             -- PCIe 卡/OCP 卡插入拔出操作日志
├── service_manager.lua              -- 子服务注册/查找容器
├── biz_topo/
│   ├── biz_topo.lua                 -- 业务拓扑组合：BDF 映射、连接器匹配、拓扑建链
│   ├── biz_topo_service.lua         -- 拓扑服务编排：信号协调、IPMI 处理、topo_monitor 管理
│   ├── def.lua                      -- 常量：设备类型、控制器类型、拓扑状态码
│   ├── device_loader.lua            -- 设备加载引擎：持久化加载、rootBDF 递归扫描、OCP 在位检测
│   ├── signal_mgr.lua               -- 轻量 pub/sub 信号(register/on/emit/cache)
│   ├── topo_monitor.lua             -- 拓扑监控：线缆检测、组件健康检查、告警产生
│   ├── topo_reader.lua              -- 线缆信息读取(I2C/SMC)：在位状态、CRC 计数
│   └── class/                       -- 9 个领域类(见骨架)
├── device/
│   ├── device_service.lua           -- 设备服务核心(~1500行)：对象管理、属性同步、RAS 告警、PCIeFunction 管理
│   ├── jbog_device_mgmt.lua         -- JBOG 告警联动(物理槽位号查询，下电清告警)
│   └── class/                       -- 7 个设备领域类(见骨架)
├── device_mgmt/                     -- 设备树 <-> 资源树双向属性同步
├── ub_cable/                        -- UB 线缆检测(NodeId/GUID 映射、peer 信息同步)
├── topo_monitor/class/              -- 线缆信息工厂、白名单配置、数据服务
├── infrastructure/                  -- 集合遍历、事件生成、一键收集辅助
├── imu/                             -- IMU(PMU) IPMI 命令封装
├── config_manage/                   -- 配置导入导出(on_import/on_export)
└── others/                          -- NPU 卡定制化显示
src/debug/lualib/pcie_mock/          -- Mock 调试服务(pcall 可选)
```

### 关键模块设计意图

**common.lua**：提供 `find(coll, val_or_match_func)` 集合查找（支持值和函数匹配）、`generate_event` 标准事件生成、`retry_func(wait, retries, cb, ...)` 带重试调用、Skynet 协程 API 安全封装（非 Skynet 环境优雅降级）。

**common_interface.lua**：监听 FruCtrl `PowerState` 变化维护电源状态缓存，提供 `register_update_power_status(cb, obj)` 回调机制。同时监听 `InterfacesAdded` 应对 BMC 重启后对象未上树的竞态。

**pcie_device_app.lua**：顶层编排——注册 7 个 FDM RPC 方法（错误状态设置+设备信息查询+Slot 电源控制）、12 个 IPMI 命令处理器、3 个对象生命周期回调（分发给 biz_topo_service/device_service/ub_cable_detection）、按序初始化 6 个子服务、条件加载 pcie_mock 调试接口。

**plug_record_mgmt.lua**：设备上树时 `plug_in_record` 记录插入日志，下树时 `plug_out_record` 记录拔出日志。持久化加载场景通过 `skip_card_record_prepare` 避免 BMC 重启重复记录。

**software_event_mgmt.lua**：管理 TC 连接 CSR 失败告警（`generate_tc_conn_csr_failure_event`）和 SMBIOS 就绪事件（`register_smbios_signal` 校验硬件配置一致性）。

**biz_topo.lua**（核心拓扑引擎）：
1. `on_add_object` 分拣 7 类 CSR 对象到对应列表
2. `biz_topo_init` 区分 `src_connectors`(BCU 下行) 和 `target_pcie_connectors`(IEU 下行)
3. `construct_biz_topo` 遍历每个 target connector，通过 `match_src_connector` 找到对端 SerDes，计算 PortID/ControllerIndex/SocketID，调用 `set_bdf` 写入 PcieAddrInfo
4. `match_unit_config_with_topo` 支持 Riser 多配置方案——按 TargetPortID 长度降序匹配，优先完整匹配，其次子集，最后兜底默认配置
5. `set_bdf` 三级覆盖：SAS 固定表 -> override_root_bdf 硬件表 -> BDFConfig CSR 配置

**biz_topo_service.lua**：通过 `signal_mgr` 协调 PSR/UbcConfig/SrcConnector 异步加载完成事件。当 PCIe 容器组件就绪时触发 `biz_topo:main()` 建链并 `device_loader:load_device_by_per_info()` 加载设备。管理多个 `topo_monitor` 实例（每个 PSR+BCU 组合一个）。处理 FDM 拓扑信息持久化并转发到 `fault_diagnosis`。

**device_loader.lua**：四种加载策略——(1) `load_device_by_per_info` 从本地 DB 持久化记录加载；(2) `on_set_pcie_bdf` BIOS IPMI 上报 BDF 列表后创建 PCIeFunctionLoadInfo 记录并加载；(3) `load_device` 基于 rootBDF 通过 PMU 递归扫描 EP/Switch/Bridge；(4) `ocp_load_from_tc` 60s 轮询 TC OCP 状态位检测热插拔。支持 `handle_robust_load_device_without_host_report_bdf` 无 Host 上报场景的鲁棒加载。

**device_service.lua**（规模最大模块，~1500 行）：
- 对象管理：`on_add_object`/`on_delete_object` 根据类名创建/移除 PCIeDevice/PCIeCard/OCPCard/EthDevice/FlashChecker/Slot 内部实例
- 属性同步链：`sync_pcie_addr_info_to_device` 双协程并行（position 匹配 120s 超时 + DeviceType 全局匹配，BMC 设备 240s）；完成后触发 PCIeCard 的 VPD/Link/Flash 循环更新任务
- RAS 告警：7 个 RPC 方法（多 Host 8-bit bitmap 拆分），降带宽/降速率事件队列（180s 超时 + 下电清空），JBOG 联动，PCIeSwitch 场景识别
- PCIeFunction 管理：`on_set_pcie_bdf` 创建 Function 实例和持久化记录，`uptree_pcie_function_of_pcie_device` 上树，`del_load_info_records` 清理无效记录
- EthDevice：`sync_eth_device_bdf_info` 同步 BDF，按 Die+StartPfId 分配 PortFunctionId

**device_mgmt 系列**：设备树 <-> 资源树双向同步。`pcie_device_mgmt` 管理 PCIeDevice，`pcie_card_mgmt` 管理 PCIeCard/OCPCard。核心机制：监听设备树属性变化 -> 同步到资源树，监听资源树属性变化 -> 同步回设备树；`synchronize_property` 建立双向监听。

**topo_monitor.lua**：常驻协程，周期执行 `ubc_monitor()`（线缆匹配+告警）、`check_component_health()`（组件在线检测）。告警分为精细化（告警在 Riser 卡）和非精细化（告警在 UnitConfiguration）。通过 `ub_rule_cable_monitor_plugin` 实现白名单过滤（下游有 UB 卡的端口不告警）。

**ub_cable_detection.lua**：独立于 topo_monitor 的 UB 线缆检测——周期读取 UBC 端口信息/GUID，维护 NodeId-GUID 映射，更新下行端口 peer 信息，支持告警过滤和去抖。

**c_pcie_device**：`sync_pcie_addr_info` 建立对 PcieAddrInfo 的属性监听+立即同步（SlotID -> DeviceName 格式化，Segment/BDF/MultihostPresence），完成后 emit `sync_pai_to_device_complete`；`query_class_code_from_pmu` 通过 IMU 读取 ClassCode；`update_pciedevice_position` 通过 Container 属性获取 Riser Position。

**c_pcie_card**：`pcie_get_capid_addr` 遍历 PCIe Capability 链表；`get_pcie_lang_info` 读 LinkWidth/LinkSpeed/LinkSpeedCapability；`set_pcb_version` 将 PcbID(1-26) 转 PCB 版本(.A-.Z)；SN/PN 优先级：电子标签 > PCI VPD；`listen_board_sn_pn` 监听 FruData SN/PN 变化。

**c_pcie_function**：`uptree` 通过 MDB `create_mdb_object` 在设备树创建 Function 对象，`downtree` 下树，支持 RAS 记录的设置/更新/删除。

## 4. 数据流

### 4.1 拓扑建立

```
CSR 对象分发 -> biz_topo:on_add_object() 分拣
    PcieAddrInfo / BusinessConnector / SerDes / UnitConfiguration / BusinessTopoNode / BDFConfig
    -> 信号: pcie_container_complete
    -> biz_topo:main()
        ├── biz_topo_init()      区分 src/target connectors, 匹配上游 SerDes
        ├── construct_biz_topo() 匹配 UnitConfiguration, 计算 PortID/ControllerIndex/SocketID/BDF
        └── print_biz_topo()     输出拓扑日志
```

### 4.2 设备加载

```
BIOS IPMI BDF 上报 ──> device_service:on_set_pcie_bdf() ──> 创建 PCIeFunctionLoadInfo + c_pcie_function
持久化记录(PCIeLoadInfo) ──> device_loader:load_device_by_per_info() ──> 匹配 PcieAddrInfo BDF/SlotID
    └── task_load_unload_device() ──> object_manage 创建 MDS 对象
        └── on_add_object 回调 -> device_service/biz_topo_service 创建内部实例
```

### 4.3 属性同步链

```
PcieAddrInfo (BDF/SlotID 已计算)
    -> sync_pcie_addr_info_to_device() 双协程并行匹配
    -> PCIeDevice.sync_pcie_addr_info()  同步 Segment/BDF/SlotID/MultihostPresence
    -> emit sync_pai_to_device_complete
    -> PCIeCard: 循环任务(VPD更新 -> VID/DID同步 -> Link信息 -> Flash检测)
    -> EthDevice: sync_eth_device_bdf_info() -> PfId分配
```

### 4.4 RAS 告警

```
FDM/SDK RPC -> device_service
    ├── 按 SSBDF 查 PCIeDevice -> 更新对应 bit (多Host: 8-bit bitmap)
    ├── 降带宽/降速率 -> 入队(reduction_event_list) -> reduction_event_consumer 异步消费
    │    (检查电源状态，下电清队列; 查 PCIeDevice 持久化; 180s 超时移除)
    ├── JBOG 场景 -> get_physical_slot_number_info() -> set_jbog_fault()
    └── PCIeSwitch 场景 -> 返回 RET_ERR 让 SDK 走 DeviceBDF 路径
```

### 4.5 线缆检测

```
topo_monitor:ubc_monitor() 周期运行
    -> topo_reader 读 UBC 在位状态
    -> 遍历 UnitConfiguration.Configurations 匹配 TargetPortID+UID
    -> 状态: MATCHED / INCOMPLETE_CONNECTION / INCORRECT_CONNECTION / UNIT_NOT_SUPPORT / UNIT_NOT_EXIT
    -> ub_rule_cable_monitor_plugin 白名单过滤（下游有UB卡不告警）
    -> 产生/消除精细化(Riser卡)或非精细化(UnitConfiguration)告警
```

## 5. 依赖关系

### 5.1 上游依赖

```
pcie_device
├── 拓扑引擎: biz_topo.* (biz_topo, biz_topo_service, def, device_loader, signal_mgr, topo_monitor, topo_reader)
├── 拓扑类: biz_topo.class.* (base, bdf_config, business_connector, ipmi_channel_config, load_info, pcie_addr_info, serdes, ub_rule_cable_monitor_plugin, unit_configuration)
├── 设备: device.* (device_service, jbog_device_mgmt, class/* 7个类)
├── 同步: device_mgmt.* (device_mgmt, pcie_device_mgmt, pcie_card_mgmt, comm_defs, comm_fun)
├── 线缆: ub_cable.* (ub_cable_detection, imu_cmd, class/*3, infrastructure/*2)
├── 基础设施: imu, infrastructure/*, config_manage, topo_monitor/class/*3
├── 框架: mc.class, mc.singleton, mc.logging, mc.mdb*, mc.signal, mc.bitstring, mc.context, mc.utils, mc.orm
├── 协议: ipmi*, sd_bus, skynet, cjson
├── 客户端: pcie_device.client, pcie_device.service, pcie_device.ipmi.*
└── 其他: other.manufacture_npucard, utils.*
```

### 5.2 下游消费者

| 消费者 | 消费内容 | 用途 |
|--------|---------|------|
| fault_diagnosis | PCIeDevices RPC + SystemsPCIeTopoInfo | PCIe 故障诊断与拓扑数据 |
| general_hardware | PCIeCard/OCPCard 资源对象 | DPUCard 等通用硬件管理 |
| bios | SetCpuBusSize/UpdateIntegratedPcieConfig/WritePCIeVPDInfo | BIOS 上报配置 |
| hw_discovery | PCIe 设备插入/拔出事件 | 硬件发现与资产管理 |
| processor_metrics | PCIeFunction RAS 属性 | CPU 关联 PCIe 功能指标 |
| memory_metrics | PCIeFunction RAS 属性 | 内存关联 PCIe 功能指标 |
| redfish | PCIeDevice/Card/Slot/Function 属性 | Redfish 资源模型 |
| ipmi_service | GetDeviceLocationName/GetPCIeCardModel 等响应 | 带外管理命令 |
| box_diagnosis | PCIeDevice 告警属性 | BOX 故障诊断 |
| web_ui | 所有 PCIe 资源属性 | Web 界面展示 |

## 6. 配置项（代表性）

| 配置项 | 类型 | 说明 |
|--------|------|------|
| PCIeDevice.DeviceType | U8 | 2=NVMe, 8=PCIeCard, 83=OCPCard, 71=SAS |
| PCIeDevice.MultihostPresence | U32 | Host 在位 bitmap（bit0=Host1, ...） |
| PCIeDevice.FunctionClass | String | Default / NPU / Raid |
| PcieAddrInfo.ContainerUID | String | 所属组件唯一标识 |
| PcieAddrInfo.ReadyToEnumerate | Boolean | 拓扑计算完成标志 |
| PCIeCard.PcbID | U8 | PCB 版本 ID（1-26 -> .A-.Z） |
| PCIeCard.LinkWidth | String | 当前链路宽度(如 X8) |
| PCIeCard.LinkSpeed | String | 链路速率(如 16.0GT/s) |
| PCIeCard.SerialNumber/PartNumber | String | SN 来源优先级：电子标签 > PCI VPD |
| PCIeSlot.PowerOnSwitch | U8 | 上电控制 |
| BusinessConnector.LinkWidth | String | 链路宽度(如 "1X8") |
| BusinessConnector.MaxLinkRate | String | 最大速率(如 "PCIe 5.0") |
| SerDes.WorkMode | U8 | 工作模式（1=PCIe, 2=HCCS, 4=SAS, 6=GBE_ETH） |
| UnitConfiguration.Configurations | Array | 线缆配置（UID+TargetPortID+SrcPortName+Default+BCUIndex） |
| BDFConfig.BDFConfigs | Array | BDF 映射(PortId+ControllerIndex+Segment+Bus+Device+Function+Type) |
| PCIeLoadInfo | Record | 持久化负载(SlotID+ID+AuxID+Segment+SocketID+BDF+MultihostPresence) |
| PCIeFunctionLoadInfo | Record | Function 负载(DeviceType+SlotId+Segment+Bus+Device+Function+SystemId+LogicProcessorId) |
| SystemsPCIeTopoInfo | Record | FDM 上报拓扑(含 MMIO 范围、VendorID/DeviceID) |

完整配置项列表（含 PCIeVPDInfo, PCIeLoadInfoBackup, CpuBusInfo, InterNodeCableConfiguration, NodePortAddr 等）见骨架第 6 节。

## 7. 已实现创新点

### 拓扑与设备加载
- **Riser 交叉插法** (v1.80.2)：支持多线缆配置方案，按 TargetPortID 长度降序匹配，结合实时线缆信息选择最优配置
- **rootBDF 递归自发现** (v1.100.2)：无 Host 上报时通过 PMU 递归扫描 EP/Switch/Bridge，自动发现和加载设备
- **BMC BDF 自发现** (v1.80.10)：BMC 自身作为 PCIe 设备时走 CSR 配置途径获取 BDF
- **不加载 Switch 下设备** (v1.80.4)：检测 SubBus > SecBus，Switch 下行设备由 SDK 端管理

### 热插拔与日志
- **OCP 热插拔检测** (v1.80.3)：TC OCP 在位状态位 60s 轮询
- **插拔操作日志** (v1.90.4)：标准 SEL 格式插入/拔出日志，持久化加载时防重复
- **通知式热插拔** (v1.70.87)：扩展板 OCP 通过属性变化信号触发

### RAS 与告警
- **BOX PCIe 故障诊断** (v1.80.7)：多 Host 8-bit bitmap，PCIeSwitch 告警路径优化
- **精细化线缆告警** (v1.70.54)：精确到 Riser 卡，支持 UID 匹配和白名单过滤
- **Flash Recovery 故障告警** (v1.70.53)：VID/DID 匹配故障卡列表
- **JBOG 告警联动**：PCIe 设备告警匹配 JBOG 物理槽位走专用通道
- **电源感知告警抑制** (v1.70.110)：下电自动清空告警队列防误告警
- **NPU PCIe 信息获取** (v1.90.6)：IMU 命令获取 NPU VID/DID/SubID/Link 信息

### 设备管理
- **多 PCIeFunction 支持** (v1.70.89)：单设备多 Function 上树，RAS 记录管理
- **ClassCode 自发现** (v1.70.43)：通过 PMU 读 PCI 配置空间获取 BaseClass/SubClass/ProgrammingInterface
- **SN/PN 多源优先级** (v1.80.1)：电子标签 > PCI VPD
- **EthDevice 动态建链** (v1.70.31)：BDF 自动同步 + Die 维度 PfId 分配

### 调试与维护
- **Mock 调试接口** (v1.80.11)：PCIeMock D-Bus 接口模拟加载/卸载/连接器查询
- **整机白名单配置** (v1.80.5)：ChassisConfiguration UID 白名单过滤
- **一键收集增强** (v1.70.55)：dump PCIe 卡/拓扑/线缆信息到文件
- **Coredump 恢复** (v1.90.22)：devmon coredump 后自动重新同步属性

## 8. 设计局限与改进方向

### 已知局限
1. **内存占用**：对象以数组常驻内存，大规格机型(100+ 设备)开销高，已有多次优化但仍需关注
2. **属性同步竞态**：双协程并行匹配(position + DeviceType 全局)可能同时设置属性，通过 `device_name_ready`/`SlotID~=0` 做互斥但不完全
3. **事件队列无界**：降带宽/降速率事件队列无容量上限，仅靠 180s 超时控制
4. **轮询效率**：topo_monitor 和 ub_cable_detection 独立轮询 I2C/SMC，存在重复读取
5. **Switch 场景覆盖不全**：仅检查 SubBus>SecBus 判断 Switch，未处理多级级联和虚拟 Function
6. **多 Host 告警上限**：8-bit bitmap 限制最大 8 Host

### 改进方向
1. **对象池化**：PCIeFunction 等高频对象引入对象池减少 GC
2. **事件驱动代替轮询**：OCP 在位检测改为中断/GPIO 事件
3. **增量拓扑更新**：当前全量重建，可改为仅处理增量连接器变化
4. **告警去抖推广**：ub_cable 已有 `init_debounce_value`，推广到其他告警场景
5. **配置校验增强**：增加拓扑一致性校验(端口号范围、数量匹配)
6. **测试覆盖扩展**：Mock 服务从基本加载扩展为完整硬件模拟环境
