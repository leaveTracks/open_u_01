---
component: network_adapter
layer: mds_framework
category: driver
deps: [bma, bma.bma_mdb_mgmt, bma.handles, bma.handles.handler_base, bma.handles.handler_eth, bma.handles.handler_eth_statistics, bma.handles.handler_fc, bma.handles.handler_optical, bma.handles.handler_optical_diag, bma.handles.handler_vlan, bma.rpc.bond, bma.rpc.common, bma.rpc.port, common.common_def, common.common_func, config_mgmt.engine, config_mgmt.import_export_util, config_mgmt.dealers.preload, debug.init, debug.cmd_handler, device.device_manager, device.class.network_adapter, device.class.network_port, device.class.optical_module, device.class.optical_channel, device.class.network_bridge, device.class.network_bonding, device.class.network_bridge_port, device.class.network_bonding_port, device.class.ipv4_address, device.class.ipv6_address, device.class.vlan, device.class.network_adapter_preload, device.class.network_adapter_controller, device.class.log_collector, device.class.log_netcard_info, device.class.npu_port_link_log_collection, device.class.nic_mgmt, device.class.nic_mgmt.card_mgmt, device.class.nic_mgmt.port_mgmt, device.class.nic_mgmt.om_mgmt, dfx_collect.dfx_collect_mgnt, dirty_test.optical_module_dirty_test, event.event_mgmt, hardware_config, infrastructure.event, infrastructure.fructl, infrastructure.om_event_handler, imu, metric.metric_collect, ncsi.ncsi_service, ncsi.ncsi_comm, ncsi.ncsi_core, ncsi.ncsi_info, ncsi.ncsi_channel_mgmt, ncsi.ncsi_lldp, ncsi.ncsi_ncinfo, ncsi.ncsi_worker, ncsi.ncsi_set_worker, ncsi.ncsi_protocol, prbs_test.optical_module_prbs_test, upgrade.firmware_objs_mgmt, upgrade.network_adapter_upgrade, upgrade.upgrade_process, upgrade.upgrade_flash]
consumed_by: [bmc.kepler (Redfish 资源树), redfish 服务, IPMI 协议栈, 升级管理器 (upgrade_manager), Web UI, 调试诊断工具]
primary_lang: [lua, c]
---

# network_adapter — BMC 侧网络适配器全生命周期管理组件

## 1. 职责概述

network_adapter 是 openUBMC 中负责服务器网卡（含标准以太网卡、FC 卡、智能网卡/DPU、OCP 扣卡）全生命周期管理的核心驱动组件。它提供从硬件发现、状态监控、配置管理、固件升级到故障诊断的完整能力栈。

组件在 MDS 框架层运行，对外通过 MDB/D-Bus 暴露符合 Redfish 规范的 NetworkAdapter / NetworkPort / OpticalModule / VLAN / NCSI 等资源接口；对内集成 NCSI（Network Controller Sideband Interface）协议栈、IMU（Internal Management Unit）遥测通道、BMA（BMC Management Agent）主机代理资源树同步三条数据通道，向上层消费者屏蔽了不同网卡型号（BCM57414 / CX6 / CX7 / QLE2742 / Hi182X / HyperCard / JM800 等 20+ 种）的硬件差异。

核心能力包括：
- **设备发现与建模**：通过 D-Bus 设备对象树自动发现 PCIe 网卡，创建对应的 NetworkAdapter / NetworkPort / OpticalModule ORM 对象，填充资产信息（制造商、型号、序列号、固件版本、MAC 地址等）。
- **端口与链路管理**：监控 LinkStatus / SpeedMbps / AutoNegotiation / FullDuplex 等链路属性，支持链路日志采集（含 NPU 端口 HCCS 信息）、带宽使用率历史记录与阈值告警。
- **光模块管理**：管理 SFP/QSFP 光模块的 Presence、Temperature、Voltage、BiasCurrent、Tx/Rx Power 等遥测数据，支持 PRBS 测试和脏污检测（ContaminationDetection）。
- **VLAN 与 IP 地址**：管理物理端口上的 VLAN 子接口和 IPv4/IPv6 地址，支持 BMA 通道的 VLAN 增删改配。
- **Bonding / Bridge**：支持网卡绑定（Team）和网桥（Bridge）逻辑设备的管理，维护其 ContainedPort 关联关系。
- **NCSI 协议栈**：完整的 NCSI 1.x 协议实现，包括 Package 选择、Channel 使能/禁用、MAC 地址过滤、VLAN 过滤、广播/多播过滤、AEN 异步事件通知、OEM 扩展命令（LLDP over NCSI、日志/黑匣子导出）。
- **固件升级**：支持网卡固件的 Prepare → Flash → Finish → Active 全流程升级，含通道路由管理、Flash 烧写协议适配。
- **IPMI 命令处理**：注册 WriteMacAddress / GetMacAddress / GetNcsiSlot / GetBusinessPortInfo / SetIPMCConfiguration / GetIPMCConfiguration 等 OEM IPMI 命令。
- **诊断与 DFX**：提供 NCSI 调试命令通道、网卡日志收集（含 runlog / counter / register / blackbox 四类）、黑匣子导出、OAM 错包/断链告警、CDR 温度监控等诊断能力。
- **热插拔与下电**：支持网卡的 StartRemovingDevice 流程（监控 PG 信号与 SLOT 电源状态），BIOS 状态感知的 Attention 指示控制。
- **配置导入导出**：支持网卡预配置（Preload）的导入导出，用于批量部署场景。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| NetworkAdapters | 提供 | MDB/D-Bus | NetworkAdapters 资源集合 |
| NetworkBondings | 提供 | MDB/D-Bus | NetworkBondings 资源集合 |
| NetworkAdapter | 提供 | MDB/D-Bus | 单张网卡资源，含 Model/Manufacturer/SerialNumber/FirmwareVersion/RelatedPorts 等属性 |
| NetworkAdapterMetrics | 提供 | MDB/D-Bus | 网卡级别度量指标 |
| Status | 提供 | MDB/D-Bus | 网卡 Health/State 状态 |
| Hardware | 提供 | MDB/D-Bus | 网卡硬件信息（PCIe BDF, Slot 等） |
| NetworkPort | 提供 | MDB/D-Bus | 网口资源，含 LinkStatus/SpeedMbps/AutoNegotiation/FullDuplex/MTU 等属性 |
| Metrics | 提供 | MDB/D-Bus | 网口度量（BandwidthUsage 等） |
| DataCenterBridging | 提供 | MDB/D-Bus | DCB 数据中心桥接配置 |
| LLDPReceive | 提供 | MDB/D-Bus | LLDP 邻居发现信息接收 |
| FibreChannel | 提供 | MDB/D-Bus | FC 端口特有属性 |
| Fault | 提供 | MDB/D-Bus | 端口故障状态 |
| RelatedItems | 提供 | MDB/D-Bus | 端口关联项引用 |
| VLANs | 提供 | MDB/D-Bus | VLAN 资源集合 |
| VLAN | 提供 | MDB/D-Bus | 单个 VLAN，含 VLANId/VLANEnable 等属性 |
| IPv4Address | 提供 | MDB/D-Bus | 物理端口 IPv4 地址 |
| IPv6Address | 提供 | MDB/D-Bus | 物理端口 IPv6 地址 |
| IPv4Address | 提供 | MDB/D-Bus | VLAN 子接口 IPv4 地址 |
| IPv6Address | 提供 | MDB/D-Bus | VLAN 子接口 IPv6 地址 |
| OpticalModule | 提供 | MDB/D-Bus | 光模块资源，含 FormFactor/Identifier/Manufacturer/SerialNumber/Wavelength 等属性 |
| BiasCurrent | 提供 | MDB/D-Bus | 光模块偏置电流 |
| Power | 提供 | MDB/D-Bus | 光模块 Tx/Rx 功率 |
| Temperature | 提供 | MDB/D-Bus | 光模块温度 |
| Voltage | 提供 | MDB/D-Bus | 光模块供电电压 |
| Diagnose | 提供 | MDB/D-Bus | 光模块诊断数据 |
| RelatedItems | 提供 | MDB/D-Bus | 光模块关联项 |
| Metric | 提供 | MDB/D-Bus | 光模块度量指标 |
| Hardware | 提供 | MDB/D-Bus | 光模块硬件信息 |
| Channel | 提供 | MDB/D-Bus | 光模块通道（多通道模块按 Channel 拆分遥测） |
| Manufacture | 提供 | MDB/D-Bus | DftNCSI 厂商信息 |
| NCSI | 提供 | MDB/D-Bus | NCSI 调试命令接口 |
| NetworkBridge | 提供 | MDB/D-Bus | 网桥资源 |
| ContainedPort | 提供 | MDB/D-Bus | 网桥成员端口 |
| NetworkBonding | 提供 | MDB/D-Bus | 网卡绑定资源 |
| ContainedPort | 提供 | MDB/D-Bus | 绑定成员端口 |
| PRBSTest | 提供 | MDB/D-Bus | PRBS 伪随机码测试接口 |
| ContaminationDetection | 提供 | MDB/D-Bus | 光模块脏污检测接口 |
| PortConfig | 提供 | MDB/D-Bus | NetworkAdapterPreload 预配置导入导出 |
| NetworkAdapters | 提供 | MDB/D-Bus | NetworkAdaptersDebug 调试资源集合 |
| OpticalModules | 提供 | MDB/D-Bus | NetworkAdaptersDebug 光模块调试集合 |
| app | 导出 | Lua Module | 见 network_adapter_app.lua |
| singleton(c_network_adapter_debug) | 导出 | Lua Module | 见 network_adapter_debug.lua |
| c_bma_mdb_mgmt | 导出 | Lua Module | 见 bma/bma_mdb_mgmt.lua |
| bma | 导出 | Lua Module | 见 bma/init.lua |
| common_def | 导出 | Lua Module | 见 common/common_def.lua |
| common_func | 导出 | Lua Module | 见 common/common_func.lua |
| M | 导出 | Lua Module | 见 config_mgmt/engine.lua |
| M | 导出 | Lua Module | 见 config_mgmt/import_export_util.lua |
| cmd_handler | 导出 | Lua Module | 见 debug/cmd_handler.lua |
| singleton(debug) | 导出 | Lua Module | 见 debug/init.lua |
| singleton(c_device_manager) | 导出 | Lua Module | 见 device/device_manager.lua |
| singleton(dfx_collect_mgnt) | 导出 | Lua Module | 见 dfx_collect/dfx_collect_mgnt.lua |
| dfx_defs | 导出 | Lua Module | 见 dfx_collect/dfx_defs.lua |
| optical_module_dfx | 导出 | Lua Module | 见 dfx_collect/optical_module_dfx.lua |
| dirty_test_def | 导出 | Lua Module | 见 dirty_test/dirty_test_def.lua |
| singleton(dirty_test) | 导出 | Lua Module | 见 dirty_test/optical_module_dirty_test.lua |
| test_object | 导出 | Lua Module | 见 dirty_test/optical_module_test_object.lua |
| singleton(event_mgmt) | 导出 | Lua Module | 见 event/event_mgmt.lua |
| hardware_config (20+ 型号) | 导出 | Lua Module | 见 hardware_config/*.lua |
| MCU | 导出 | Lua Module | 见 hardware_config/Gemini.lua / HyperCard.lua / JM800.lua |
| OpticalModuleConfig | 导出 | Lua Module | 见 hardware_config/OpticalModuleConfig.lua |
| imu_cmd | 导出 | Lua Module | 见 imu/init.lua |
| Event | 导出 | Lua Module | 见 infrastructure/event.lua |
| fructl | 导出 | Lua Module | 见 infrastructure/fructl.lua |
| c_om_event_handler | 导出 | Lua Module | 见 infrastructure/om_event_handler.lua |
| property_def | 导出 | Lua Module | 见 macros/property_def.lua |
| singleton(metric_collect) | 导出 | Lua Module | 见 metric/metric_collect.lua |
| ncsi_service / ncsi_comm / ncsi_core / ncsi_info / ncsi_lldp / ncsi_ncinfo / ncsi_worker / ncsi_set_worker / ncsi_channel_mgmt | 导出 | Lua Module | 见 ncsi/*.lua |
| ncsi_protocol (20+ 模块) | 导出 | Lua Module | 见 ncsi/ncsi_protocol/*.lua |
| singleton(prbs_test) | 导出 | Lua Module | 见 prbs_test/optical_module_prbs_test.lua |
| upgrade 系列模块 | 导出 | Lua Module | 见 upgrade/*.lua |
| c_network_adapter / c_network_port / c_optical_module / c_optical_channel / c_network_bridge / c_network_bonding / c_vlan 等 ORM 类 | 导出 | Lua Module | 见 device/class/*.lua |
| nic_mgmt (card_mgmt / port_mgmt / om_mgmt) | 导出 | Lua Module | 见 device/class/nic_mgmt/*.lua |

## 3. 内部模块

E:\openUBMC2\network_adapter\src\lualib\
    ├── network_adapter_app.lua  # [lua] 应用入口，服务编排
    └── network_adapter_debug.lua  # [lua] 调试属性变更回调

E:\openUBMC2\network_adapter\src\lualib-src\l_ncsi_protocol\
    └── l_ncsi_protocol.c  # [c] NCSI 协议底层 C 实现（socket/raw 通信）

E:\openUBMC2\network_adapter\src\lualib\bma\
    ├── bma_mdb_mgmt.lua  # [lua] BMA MDB 资源同步管理（加载/重载/增删改）
    └── init.lua  # [lua] BMA 单例，处理器编排与分发

E:\openUBMC2\network_adapter\src\lualib\bma\handles\
    ├── handler_base.lua  # [lua] 处理器基类：资源匹配、对象注册、CRUD 模板方法
    ├── handler_eth.lua  # [lua] 以太网卡处理器：创建/更新 NetworkAdapter + NetworkPort
    ├── handler_eth_statistics.lua  # [lua] 以太网统计处理器：带宽使用率、OAM 错包检测
    ├── handler_fc.lua  # [lua] FC 网卡处理器
    ├── handler_optical.lua  # [lua] 光模块处理器：遥测数据更新
    ├── handler_optical_diag.lua  # [lua] 光模块诊断处理器
    ├── handler_vlan.lua  # [lua] VLAN 处理器：VLAN 子接口 + IP 地址
    └── init.lua  # [lua] 处理器注册列表

E:\openUBMC2\network_adapter\src\lualib\bma\rpc\
    ├── bond.lua  # [lua] BMA RPC：Bonding 创建/删除/监控周期配置
    ├── common.lua  # [lua] BMA RPC 公共：连接检测、任务监控、对象等待
    └── port.lua  # [lua] BMA RPC：VLAN 增删改配、端口配置

E:\openUBMC2\network_adapter\src\lualib\common\
    ├── common_def.lua  # [lua] 公共常量定义
    └── common_func.lua  # [lua] 公共函数（如 has_initiator）

E:\openUBMC2\network_adapter\src\lualib\config_mgmt\
    ├── engine.lua  # [lua] 配置管理引擎：import/export 调度
    └── import_export_util.lua  # [lua] 导入导出工具函数

E:\openUBMC2\network_adapter\src\lualib\config_mgmt\dealers\
    └── preload.lua  # [lua] 预配置处理器：网口数量预配置的导入导出

E:\openUBMC2\network_adapter\src\lualib\debug\
    ├── cmd_handler.lua  # [lua] NCSI 调试命令处理
    └── init.lua  # [lua] 调试模块入口：send_and_receive_ncsi

E:\openUBMC2\network_adapter\src\lualib\device\
    └── device_manager.lua  # [lua] 设备管理器：D-Bus 设备树扫描、对象生命周期、IPMI 命令处理

E:\openUBMC2\network_adapter\src\lualib\device\class\
    ├── ipv4_address.lua  # [lua] 物理端口 IPv4 地址 ORM
    ├── ipv6_address.lua  # [lua] 物理端口 IPv6 地址 ORM
    ├── log_collector.lua  # [lua] 网卡日志收集器（SMBus/NCSI 通道）
    ├── log_netcard_info.lua  # [lua] 网卡信息快照收集
    ├── network_adapter.lua  # [lua] NetworkAdapter ORM 类：网卡对象全生命周期
    ├── network_adapter_controller.lua  # [lua] 网卡控制器（电源/复位寄存器）
    ├── network_adapter_preload.lua  # [lua] 网卡预配置 ORM
    ├── network_bonding.lua  # [lua] NetworkBonding ORM 类
    ├── network_bonding_port.lua  # [lua] NetworkBondingPort ORM 类
    ├── network_bridge.lua  # [lua] NetworkBridge ORM 类
    ├── network_bridge_port.lua  # [lua] NetworkBridgePort ORM 类
    ├── network_port.lua  # [lua] NetworkPort ORM 类：端口属性管理与 BMA 回退
    ├── npu_port_link_log_collection.lua  # [lua] NPU 端口链路日志/HCCS 信息采集
    ├── optical_channel.lua  # [lua] OpticalModuleChannel ORM 类
    └── optical_module.lua  # [lua] OpticalModule ORM 类：光模块全生命周期

E:\openUBMC2\network_adapter\src\lualib\device\class\nic_mgmt\
    ├── card_mgmt.lua  # [lua] 网卡管理：ORM 对象创建/删除/固件版本同步
    ├── comm_defs.lua  # [lua] 公共常量（PCIe Capability ID 等）
    ├── comm_fun.lua  # [lua] 公共函数（D-Bus 路径扫描、Hi182X 型号判断）
    ├── init.lua  # [lua] nic_mgmt 入口
    ├── om_mgmt.lua  # [lua] 光模块管理：属性分发、阈值比较
    └── port_mgmt.lua  # [lua] 端口管理：链路状态/带宽/双工/速率/协商/BDF 分发

E:\openUBMC2\network_adapter\src\lualib\device\class\nic_mgmt\card\
    ├── card_asset_data.lua  # [lua] 网卡资产数据初始化（UUID 等）
    ├── card_hot_pluggable.lua  # [lua] 热插拔：BIOS Attention 控制
    ├── card_init.lua  # [lua] 网卡初始化编排
    ├── card_init_id.lua  # [lua] 网卡标识符初始化
    ├── card_listen_callback.lua  # [lua] 网卡属性变更监听注册
    ├── card_manage.lua  # [lua] 网卡管理门面
    ├── card_npu.lua  # [lua] NPU 型号网卡 IMU 进程初始化
    └── card_update_identifier.lua  # [lua] 网卡标识符更新（BDF/Quarter 信息）

E:\openUBMC2\network_adapter\src\lualib\device\class\nic_mgmt\om\
    ├── om_cpu.lua  # [lua] CPU 直连光模块：SMBus/I2C 信息采集
    ├── om_hi182x.lua  # [lua] Hi182X 光模块初始化
    ├── om_init.lua  # [lua] 光模块初始化门面
    ├── om_manage.lua  # [lua] 光模块管理门面
    ├── om_npu.lua  # [lua] NPU 光模块：IMU 遥测信息采集
    └── om_property_listen.lua  # [lua] 光模块属性变更监听

E:\openUBMC2\network_adapter\src\lualib\device\class\nic_mgmt\port\
    ├── port_comm.lua  # [lua] 端口公共函数（虚拟端口判断）
    ├── port_defs.lua  # [lua] 端口常量（型号标识、功能类型）
    ├── port_init.lua  # [lua] 端口初始化编排
    ├── port_mac.lua  # [lua] MAC 地址从数据库恢复
    ├── port_manage.lua  # [lua] 端口管理门面
    ├── port_npu.lua  # [lua] NPU 端口初始化
    └── port_property_listen.lua  # [lua] 端口属性变更监听

E:\openUBMC2\network_adapter\src\lualib\device\class\vlan\
    ├── init.lua  # [lua] VLAN ORM 类
    ├── ipv4_address.lua  # [lua] VLAN IPv4 地址 ORM
    └── ipv6_address.lua  # [lua] VLAN IPv6 地址 ORM

E:\openUBMC2\network_adapter\src\lualib\dfx_collect\
    ├── dfx_collect_mgnt.lua  # [lua] DFX 收集管理器
    ├── dfx_defs.lua  # [lua] DFX 常量定义
    └── optical_module_dfx.lua  # [lua] 光模块 DFX 数据处理

E:\openUBMC2\network_adapter\src\lualib\dirty_test\
    ├── dirty_test_def.lua  # [lua] 脏污检测常量
    ├── optical_module_dirty_test.lua  # [lua] 脏污检测主逻辑：initiate/start/get_result/shutdown
    └── optical_module_test_object.lua  # [lua] 脏污检测测试对象：状态机、IPMI 通信

E:\openUBMC2\network_adapter\src\lualib\event\
    └── event_mgmt.lua  # [lua] 事件管理器：告警生成/查询、OAM 检测

E:\openUBMC2\network_adapter\src\lualib\event\debounce_config\
    ├── hi182x_om.lua  # [lua] Hi182X 光模块去抖配置
    └── npu_om.lua  # [lua] NPU 光模块去抖配置

E:\openUBMC2\network_adapter\src\lualib\hardware_config\
    ├── BCM57414.lua  # [lua] BroadCom BCM57414 配置
    ├── BF2.lua / BF3.lua  # [lua] BlueField DPU 配置
    ├── BroadCom.lua  # [lua] BroadCom 通用网卡配置
    ├── CTCloud11JA4.lua  # [lua] CTCloud 智能网卡配置
    ├── CX4.lua / CX5.lua / CX6-DX.lua / CX6-LX.lua / CX7.lua  # [lua] Mellanox ConnectX 系列
    ├── E810.lua  # [lua] Intel E810 网卡配置
    ├── Gemini.lua  # [lua] Gemini 智能网卡（SMBus 通道适配）
    ├── Hi1822-FC.lua / Hi182X.lua  # [lua] 华为 Hi1822/Hi182X 网卡
    ├── HyperCard.lua  # [lua] HyperCard 智能网卡
    ├── JM800.lua  # [lua] 景美 JM800 网卡
    ├── ncsi_demo.lua  # [lua] NCSI 演示/调试配置
    ├── NetSwift.lua  # [lua] NetSwift 网卡配置
    ├── OpticalModuleConfig.lua  # [lua] 光模块通用配置
    ├── QLE2690.lua / QLE2692.lua / QLE2742.lua  # [lua] QLogic FC 卡
    └── XE501.lua / XE601.lua  # [lua] 网卡配置

E:\openUBMC2\network_adapter\src\lualib\imu\
    └── init.lua  # [lua] IMU (Internal Management Unit) 命令：PCIe 拓扑信息获取

E:\openUBMC2\network_adapter\src\lualib\infrastructure\
    ├── event.lua  # [lua] 基础设施事件：通用事件生成/告警列表查询
    ├── fructl.lua  # [lua] FRU 控制工具：电源状态/复位标志/上电锁
    └── om_event_handler.lua  # [lua] 光模块事件处理器：去抖、状态扫描、事件生成

E:\openUBMC2\network_adapter\src\lualib\macros\
    └── property_def.lua  # [lua] 属性定义宏

E:\openUBMC2\network_adapter\src\lualib\metric\
    └── metric_collect.lua  # [lua] 度量指标收集器：光模块度量数据获取

E:\openUBMC2\network_adapter\src\lualib\ncsi\
    ├── ncsi_channel_mgmt.lua  # [lua] NCSI 通道管理：OCP 在位检测、通道切换
    ├── ncsi_comm.lua  # [lua] NCSI 通信层：Basic Init、VLAN 设置、Active Port 切换
    ├── ncsi_core.lua  # [lua] NCSI 核心：Channel/Package/MAC/Filter 控制
    ├── ncsi_info.lua  # [lua] NCSI 信息管理：eth 接口监听、NC 信息初始化
    ├── ncsi_lldp.lua  # [lua] NCSI LLDP：LLDP over NCSI 状态管理
    ├── ncsi_ncinfo.lua  # [lua] NCSI NC 信息 ORM
    ├── ncsi_service.lua  # [lua] NCSI 服务编排：Channel 初始化、RX Channel IPMI 处理
    ├── ncsi_set_task.lua  # [lua] NCSI 配置任务
    ├── ncsi_set_worker.lua  # [lua] NCSI 配置工作线程
    └── ncsi_worker.lua  # [lua] NCSI 接收工作线程

E:\openUBMC2\network_adapter\src\lualib\ncsi\ncsi_protocol\
    ├── ncsi_aen.lua  # [lua] AEN 异步事件通知
    ├── ncsi_broadcast_filter.lua  # [lua] 广播过滤
    ├── ncsi_capabilities.lua  # [lua] 能力查询
    ├── ncsi_channel.lua  # [lua] Channel 使能/禁用/Tx 控制
    ├── ncsi_channel_init.lua  # [lua] Channel 初始化流程
    ├── ncsi_clear_state.lua  # [lua] 清除初始状态
    ├── ncsi_cmd.lua  # [lua] 命令统一入口
    ├── ncsi_def.lua  # [lua] NCSI 常量定义
    ├── ncsi_get_status.lua  # [lua] 链路状态获取
    ├── ncsi_init.lua  # [lua] 参数初始化
    ├── ncsi_mac.lua  # [lua] MAC 地址设置/过滤
    ├── ncsi_multicast_filter.lua  # [lua] 多播过滤
    ├── ncsi_oem_lldp.lua  # [lua] OEM LLDP 扩展
    ├── ncsi_oem_log.lua  # [lua] OEM 日志/黑匣子获取
    ├── ncsi_oem_response.lua  # [lua] OEM 响应解析
    ├── ncsi_package.lua  # [lua] Package 选择/取消
    ├── ncsi_packet.lua  # [lua] 数据包构造/响应解析
    ├── ncsi_parameter.lua  # [lua] 参数管理单例
    ├── ncsi_socket.lua  # [lua] 原始 socket 收发
    ├── ncsi_utils.lua  # [lua] NCSI 工具函数（CRC/Checksum/命令表构造）
    ├── ncsi_version.lua  # [lua] NCSI 版本查询
    ├── ncsi_vlan_filter.lua  # [lua] VLAN 过滤器设置
    └── ncsi_vlan_mode.lua  # [lua] VLAN Mode 使能/禁用

E:\openUBMC2\network_adapter\src\lualib\npu\
    └── hdk_cmd.lua  # [lua] NPU/HDK 命令：IMU 遥测（光模块基/告警/统计/温度/阈值/电口信息等）

E:\openUBMC2\network_adapter\src\lualib\prbs_test\
    ├── optical_module_prbs_test.lua  # [lua] PRBS 测试主逻辑
    ├── optical_module_test_object.lua  # [lua] PRBS 测试对象：状态机、IPMI 通信
    └── prbs_test_def.lua  # [lua] PRBS 测试常量

E:\openUBMC2\network_adapter\src\lualib\upgrade\
    ├── active_process.lua  # [lua] 固件激活流程
    ├── firmware_objs_mgmt.lua  # [lua] 固件对象管理器：注册/删除回调
    ├── network_adapter_upgrade.lua  # [lua] 升级服务门面：Prepare/Flash/Finish/Active
    ├── parser_cfg.lua  # [lua] 升级配置文件解析
    ├── upgrade_defs.lua  # [lua] 升级常量定义
    ├── upgrade_flash.lua  # [lua] Flash 烧写：路由设置、固件写入
    └── upgrade_process.lua  # [lua] 升级流程编排：路由初始化、升级三阶段调度

E:\openUBMC2\network_adapter\src\service\
    └── main.lua  # [lua] skynet 服务入口

### 核心模块设计意图

#### network_adapter_app.lua — 应用总入口
- `app:ctor()` — 构造所有子模块实例：ncsi_service、device_manager、debug、bma、bma_rpc_bond、bma_rpc_port、metric_collect、dfx_collector、prbs_test、dirty_test、upgrade_mgmt、upgrade_service。每个子模块在构造时注入 db 和 bus 引用。
- `app:check_dependencies()` — 解析 mds/service.json 检查组件依赖是否满足。
- `app:init()` — 生命周期入口：初始化对象管理器 -> 配置注册 -> 子模块延迟初始化（next_tick 异步分批） -> 注册平滑重启回调（reboot_manage.on_prepare/on_action/on_cancel）-> 注册日志收集回调 -> 启动 DFX -> 初始化事件数据库 -> 启动 GC 任务。
- `app:register_rpc()` — 将三组 RPC（network_adapter / network_bonding / network_port）挂载到 MDB 方法实现上。
- `app:register_ipmi()` — 注册 12 个 OEM IPMI 命令处理函数，覆盖 MAC 地址读写、NCSI Slot 查询、业务端口信息、DPU 模式/访问控制等。
- `app:gc_task()` — 定时 GC 任务：首次延迟 10 分钟启动，之后每 5 分钟执行一次 collectgarbage + malloc_trim，控制内存碎片。

#### network_adapter_debug.lua — 调试支持
- `c_network_adapter_debug:props_changed_callback()` — 监听 NetworkAdaptersDebug 资源属性变更，支持运行时开关调试功能（如 OAM 数据采集启停、NCSI 日志等级调整等）。

#### main.lua — 服务启动
- `CMD.exit()` — 通过 skynet.timeout 异步调用 skynet.exit() 退出服务，避免阻塞当前协程。
- `skynet.start()` — 注册为 skynet 唯一服务 `network_adapter`，实例化 app，可选加载 manufacture 扩展，设置 lua 消息分发。

#### bma_mdb_mgmt.lua — BMA 资源同步
- `c_bma_mdb_mgmt:start()` — 启动 BMA 状态监控 + 全量资源加载任务。核心功能是将主机侧 Agent 通过 D-Bus 上报的 Redfish 资源树同步到 BMC MDB 中，按 EthernetInterfaces / FC / InfiniBands 路径分类加载。
- `c_bma_mdb_mgmt:load_bma_resource(path, object)` — 递归遍历 BMA 资源树，对每个 ODATA 资源调用 `add`/`update`，并通过 signal 通知 handler 链处理。
- `c_bma_mdb_mgmt:add_reload_path(path)` — 支持增量重载：当某路径资源变化时加入重载队列，批量重载。

#### bma/init.lua — BMA 单例
- `c_bma:process(method, path, resource)` — 核心分发逻辑：遍历所有注册的 handler，对每个 handler 调用 `match_object` 匹配，匹配成功则调用对应的 `add`/`update`/`delete` 方法。OAM 类型资源走特殊分支（OAM statistics 发往 handler_eth_statistics，OAM 链路状态发往 handler_eth）。
- `c_bma:on_reset()` — 所有 handler 执行 reset，清理资源映射缓存。

#### common_func.lua — 公共函数
- `common_func:has_initiator(ctx)` — 判断操作上下文是否有调用者，用于区分内部自动触发和外部用户触发。

#### config_mgmt/engine.lua — 配置管理引擎
- `M.init()` — 初始化配置管理引擎，注册各 dealer。
- `M.export(ctx, export_type)` — 收集所有 dealer 的数据并导出为配置 JSON。
- `M.import(ctx, config_str, import_type)` — 解析配置 JSON，分发给对应 dealer 执行导入。

#### config_mgmt/import_export_util.lua — 导入导出工具
- `M.get_initiator(ctx)` — 从上下文获取发起者信息。
- `M.should_import(val_json, current_val)` — 比较导入值与当前值，决定是否需要更新。

#### debug/init.lua — 调试模块
- `debug:send_and_receive_ncsi(node_id, command_code, payload)` — 通过 NCSI 通道发送调试命令并接收响应，用于运维人员远程诊断网卡。

#### device_manager.lua — 设备管理器
- `c_device_manager:on_log_file_dump()` — 日志收集调度：依次调用 log_collector（SMBus/NCSI 日志）、log_netcard_info（网卡快照）、network_adapter.collect_dump_info（BMA dump）、optical_module 静态信息收集。
- `c_device_manager:method_reset_network_adapter()` — 网卡复位流程：涉及电源控制、PCIe 复位寄存器操作、BMA 状态等待。
- `c_device_manager:method_start_removing_device()` — 安全下电流程：监控 PG（Power Good）信号 -> 设置 Attention -> 等待 SLOT 电源关闭 -> 更新 ORM 状态。
- `c_device_manager:set_nic_mac_address_from_ipmi()` — IPMI WriteMacAddress 命令处理：校验参数后通过 NCSI/SMBus 通道写入 MAC 地址。

#### dfx_collect_mgnt.lua — DFX 收集管理
- `dfx_collect_mgnt:msg_productor(dfx_msg)` — 生产者模式：接收各类 DFX 消息并分发给注册的消费者（如 optical_module_dfx）。
- `dfx_collect_mgnt:init()` — 初始化 DFX 框架，注册消费者回调。

#### optical_module_dfx.lua — 光模块 DFX
- `optical_module_dfx:update_timer()` — 周期性触发光模块 DFX 数据采集。
- `optical_module_dfx:optical_module_dfx_hander(dfx_msg)` — 处理光模块 DFX 消息，更新遥测缓存。

#### dirty_test — 脏污检测
- `dirty_test:initiate(ctx, params)` — 初始化脏污检测会话，创建 test_object。
- `dirty_test:start(ctx, params)` — 启动检测，通过 IPMI 命令向 NPU 发送启动指令。
- `dirty_test:get_result(ctx, params)` — 查询检测结果（含 FFT 频谱数据）。
- `dirty_test:shutdown(ctx, params)` — 关闭检测，清理资源。
- `test_object:check_state_machine_trans(state_machine)` — 状态机校验，确保操作符合检测流程状态转换规则。

#### event_mgmt.lua — 事件管理
- `event_mgmt:add_event(params)` — 添加事件到数据库，支持去重。
- `event_mgmt:check_oam_err_pkt_cnt_alarm()` — OAM 错包数告警检查：超过阈值生成告警，低于恢复阈值消除告警。
- `event_mgmt:check_oam_lost_link_state_alarm()` — OAM 断链告警检查。
- `event_mgmt:update_alarm_msg(assert, key, value)` — 告警消息的断言/消除更新。

#### hardware_config — 硬件适配层
每种网卡型号一个配置文件，提供该型号特有的能力集（如 SMBus 命令集、OEM NCSI 命令表、I2C 地址映射）。例子：
- `Gemini.lua:std_smbus` — Gemini 智能网卡的标准 SMBus 通信适配器，实现分帧发送、MAC 地址获取、网卡标签获取。
- `HyperCard.lua:HyperCard_chip` — HyperCard 双芯片架构（BMC 侧 + CPLD 侧），提供端口速率/温度/链路状态/LLDP/光模块在位等完整信息获取。
- `JM800.lua:JM800_chip` — 景美 JM800 适配，涵盖网卡信息/MAC/链路/速率/LLDP/协商/固件版本/温度获取。

#### imu/init.lua — IMU 命令
- `imu_cmd.get_info_from_pmu(bus, pcie_info)` — 从 PMU 获取 PCIe 拓扑信息。
- `imu_cmd.get_pcie_link_info()` — 获取 PCIe Link 宽度/速率等协商信息。

#### infrastructure/event.lua — 基础设施事件
- `Event.generate_event(msg)` — 通过 D-Bus 信号广播通用事件。
- `Event.generate_om_event(com_name, is_assert, event_key_id, msg_args, subj_type, node_id)` — 生成光模块事件（含去抖处理后的最终状态）。

#### infrastructure/fructl.lua — FRU 控制
- `fructl.get_power_status()` — 获取整机电源状态。
- `fructl.set_power_on_lock(bus, system_id, state, timeout, reason, app_name)` — 设置上电锁，防止其他组件误操作。

#### infrastructure/om_event_handler.lua — 光模块事件处理
- `c_om_event_handler:init()` — 初始化去抖配置、最新告警列表、启动周期性扫描任务。
- `c_om_event_handler:parse_debounce_config()` — 解析去抖配置（不同型号不同策略），配置断言去抖次数和消除去抖次数。
- `c_om_event_handler:update_om_event()` — 周期性扫描光模块原始值，经过去抖状态机后生成最终事件。

#### metric_collect.lua — 度量收集
- `metric_collect:get_metric_items(obj)` — 获取指定对象的度量项列表。
- `metric_collect:get_metric_data(obj, metric_name)` — 获取指定度量项的当前值。

#### ncsi 层设计意图
- `ncsi_service` — NCSI 服务编排层，管理 OCP1/OCP2 在位检测与通道自动切换，最多重试 18 次 Basic Init。
- `ncsi_comm` — NCSI 通信抽象层，封装链路检测（含 SDI 下电跳过）、VLAN 设置、Active Port 切换，隐藏底层 eth 接口细节。
- `ncsi_core` — NCSI 核心协议操作，按标准流程编排各子模块调用（ClearState -> SelectPackage -> DisableChannel -> EnableChannel -> ... )。
- `ncsi_info` — 监听 eth 接口添加事件，自动初始化 NCSI NC 信息，维护 InnerNetwork 对象。
- `ncsi_protocol/*` — NCSI 协议层原子操作，每个模块负责一类标准命令的请求构造和响应解析，全部通过 Lua 实现（底层 socket 通信在 l_ncsi_protocol.c）。

#### device class ORM 层设计意图
- `c_network_adapter` — 网卡 ORM 根对象：管理 quater 信息、端口/光模块关联、组件类型更新、NPU CDR 温度采集、IMU 链路信息同步。
- `c_network_port` — 端口 ORM：负责 BMA 停止后的属性回退（从本地 DB 恢复 Speed/AutoNegotiation/FullDuplex/BDF/FirmwareVersion），BMA 链路状态有效性判断。
- `c_optical_module` — 光模块 ORM：管理 Hi182X/NPU/CPU 三种温度源、presence 状态、健康评估、资产数据同步。
- `c_network_bonding / c_network_bridge` — 绑定/网桥 ORM：管理成员端口列表、按物理端口名称更新关联。
- `nic_mgmt` 子系统 — 网卡/端口/光模块的工厂管理层：card_mgmt 管理网卡对象的创建删除和固件版本同步，port_mgmt 管理端口属性的批量分发，om_mgmt 管理光模块属性分发和阈值比较。

## 4. 数据流

组件内部存在三条主要数据通道，分别处理不同来源的数据并最终汇聚到 MDB 资源树：

### 4.1 BMA 资源同步通道
```
主机侧 BMA Agent (host_agent)
    │ D-Bus 信号 (PropertiesChanged / InterfacesAdded)
    ▼
bma_mdb_mgmt
    │ 解析 Redfish 资源树 (EthernetInterfaces / FC / InfiniBands)
    │ 递归遍历 ODATA 资源
    ▼
bma (单例)
    │ process(method, path, resource)
    │ 遍历 handler 链表匹配
    ▼
handler_eth / handler_fc / handler_optical / handler_optical_diag / handler_vlan
    │ match_object → add/update/delete
    ▼
c_network_adapter / c_network_port / c_optical_module / c_vlan (ORM 对象)
    │ ORM:save()
    ▼
MDB 资源树 (D-Bus 对象)
    │ 属性变更信号
    ▼
Redfish 服务 / Web UI / 其他消费者
```

### 4.2 NCSI 协议通道（带外管理）
```
NCSI eth 接口 (物理网卡 Sideband)
    │ raw socket (l_ncsi_protocol.c)
    ▼
ncsi_protocol (Lua 协议栈)
    │ 命令构造 / 响应解析
    ▼
ncsi_core / ncsi_comm / ncsi_service
    │ 链路状态 / MAC / VLAN / LLDP / 日志
    ▼
ncsi_info → MDB (NcsiNCInfo / NcsiNCPortInfo 表)
    │
    ▼
c_network_port (LinkStatus / SpeedMbps)
c_optical_module (光模块温度)

IPMI 通道:
IPMI Request → app:register_ipmi → ncsi_service / device_manager
    → ncsi_protocol → NCSI eth 接口 → 网卡硬件
```

### 4.3 IMU/NPU 遥测通道
```
NPU 硬件 (IMU 管理单元)
    │ IPMI 命令 (通过 HDK 通道)
    ▼
hdk_cmd.lua (imu_cmd)
    │ get_optical_info_from_imu / get_npu_cdr_temp_from_imu
    │ get_op_alarm_info / get_op_statistics_info
    ▼
c_network_adapter (CDR 温度聚合 / 链路信息)
c_optical_module (光模块遥测: 温度/电压/偏置/功率/告警)
    │ ORM:save()
    ▼
MDB 资源树
```

### 4.4 固件升级通道
```
升级管理器 (upgrade_manager)
    │ on_upgrade_prepare / on_upgrade_process / on_upgrade_finish / on_active_process
    ▼
network_adapter_upgrade.lua (门面)
    │ 解析配置文件 (parser_cfg)
    ▼
upgrade_process.lua (流程编排)
    │ 路由初始化 → Flash 烧写 → 激活
    ▼
upgrade_flash.lua (Flash 操作)
    │ SFC/NCSI 协议写入
    ▼
网卡 Flash 硬件

同时: firmware_objs_mgmt 管理固件对象生命周期 (on_add_firmware_object / on_delete_firmware_object)
```

### 4.5 DFX 与诊断数据流
```
运维操作 (NCSI 调试命令 / 日志收集 / 黑匣子导出)
    │
    ▼
debug → ncsi_protocol (NCSI OEM 扩展命令)
device_manager → log_collector (SMBus/NCSI 日志 dump)
device_manager → ncsi_core (黑匣子读取)
    │
    ▼
/var/log 文件系统 / D-Bus 调试接口
```

## 5. 依赖关系

```
← bma (BMA 资源管理单例)
← bma.bma_mdb_mgmt (BMA MDB 同步)
← bma.handles (handler 注册列表)
← bma.handles.handler_base (handler 基类)
← bma.handles.handler_eth (以太网卡处理)
← bma.handles.handler_eth_statistics (统计+OAM 处理)
← bma.handles.handler_fc (FC 卡处理)
← bma.handles.handler_optical (光模块处理)
← bma.handles.handler_optical_diag (光模块诊断)
← bma.handles.handler_vlan (VLAN 处理)
← bma.rpc.bond (Bonding RPC)
← bma.rpc.common (RPC 公共)
← bma.rpc.port (Port/VLAN RPC)
← cjson (JSON 编解码)
← common.common_def (公共常量)
← common.common_func (公共函数)
← config_mgmt.dealers.preload (预配置处理)
← config_mgmt.engine (配置管理引擎)
← config_mgmt.import_export_util (导入导出工具)
← dbus.object_path (D-Bus 路径工具)
← debug.cmd_handler (调试命令)
← debug.init (调试模块)
← device.class.ipv4_address (IPv4 地址 ORM)
← device.class.ipv6_address (IPv6 地址 ORM)
← device.class.log_collector (日志收集)
← device.class.log_netcard_info (网卡快照)
← device.class.network_adapter (网卡 ORM)
← device.class.network_adapter_controller (控制器 ORM)
← device.class.network_adapter_preload (预配置 ORM)
← device.class.network_bonding (Bonding ORM)
← device.class.network_bonding_port (BondingPort ORM)
← device.class.network_bridge (Bridge ORM)
← device.class.network_bridge_port (BridgePort ORM)
← device.class.network_port (端口 ORM)
← device.class.nic_mgmt (网卡管理入口)
← device.class.nic_mgmt.card_mgmt (网卡对象管理)
← device.class.nic_mgmt.comm_defs (公共定义)
← device.class.nic_mgmt.comm_fun (公共函数)
← device.class.nic_mgmt.om_mgmt (光模块管理)
← device.class.nic_mgmt.port_mgmt (端口管理)
← device.class.npu_port_link_log_collection (NPU 链路日志)
← device.class.optical_channel (光模块通道 ORM)
← device.class.optical_module (光模块 ORM)
← device.class.vlan (VLAN ORM)
← device.device_manager (设备管理器)
← dfx_collect.dfx_collect_mgnt (DFX 收集)
← dirty_test.optical_module_dirty_test (脏污检测)
← event.event_mgmt (事件管理)
← hardware_config.* (20+ 硬件配置)
← imu (IMU 命令)
← infrastructure.event (基础设施事件)
← infrastructure.fructl (FRU 控制)
← infrastructure.om_event_handler (光模块事件处理)
← macros.property_def (属性定义)
← mc.class (OOP 框架)
← mc.logging (日志框架)
← mc.mdb (MDB 数据库)
← mc.mdb.micro_component.reboot (平滑重启)
← mc.orm.object (ORM 基类)
← mc.orm.object_manage (对象管理)
← mc.orm.tasks (异步任务)
← mc.singleton (单例模式)
← metric.metric_collect (度量收集)
← ncsi.ncsi_channel_mgmt (通道管理)
← ncsi.ncsi_comm (NCSI 通信)
← ncsi.ncsi_core (NCSI 核心)
← ncsi.ncsi_info (NCSI 信息)
← ncsi.ncsi_lldp (LLDP over NCSI)
← ncsi.ncsi_ncinfo (NC 信息)
← ncsi.ncsi_protocol.* (20+ 协议模块)
← ncsi.ncsi_service (NCSI 服务)
← ncsi.ncsi_set_worker (Set Worker)
← ncsi.ncsi_worker (Recv Worker)
← prbs_test.optical_module_prbs_test (PRBS 测试)
← sd_bus (D-Bus 底层)
← skynet (Actor 框架)
← upgrade.firmware_objs_mgmt (固件对象管理)
← upgrade.network_adapter_upgrade (升级服务)
← upgrade.parser_cfg (升级配置解析)
← upgrade.upgrade_flash (Flash 烧写)
← upgrade.upgrade_process (升级流程)

下游消费者：
← bmc.kepler 系统管理器（通过 MDB 资源树消费所有网络资源）
← redfish 服务（通过 D-Bus 接口消费 NetworkAdapter / NetworkPort / OpticalModule 等资源）
← IPMI 协议栈（通过 app:register_ipmi 注册的 12 个 OEM 命令）
← 升级管理器 upgrade_manager（通过 firmware_objs_mgmt 和 network_adapter_upgrade 消费固件升级服务）
← Web UI（通过 Redfish API 消费网络资源状态和配置）
← 调试诊断工具（通过 NCSI 调试接口和日志 dump 接口消费诊断数据）
```

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| NetworkAdapter.CardPowerGood | None | U8 | 网卡电源良好信号状态 |
| NetworkAdapter.ReadyToRemoveValue | None | U8 | 安全拔出值: 1=通知网卡下电 |
| NetworkAdapter.Segment | 0 | U8 | PCIe Segment 号 |
| NetworkAdapter.SocketId | 0 | U8 | CPU Socket ID |
| NetworkAdapter.Bus | None | U8 | PCIe Bus 号 |
| NetworkAdapter.Device | None | U8 | PCIe Device 号 |
| NetworkAdapter.Function | None | U8 | PCIe Function 号 |
| NetworkAdapter.DevBus | None | U8 | 设备侧 PCIe Bus 号 |
| NetworkAdapter.DevDevice | None | U8 | 设备侧 PCIe Device 号 |
| NetworkAdapter.DevFunction | None | U8 | 设备侧 PCIe Function 号 |
| NetworkPort.LinkStatusValue | None | U8 | 链路状态原始值 (0=Down 1=Up) |
| NetworkPort.NpuID | None | U8 | 端口所属 NPU ID |
| NetworkPort.PowerOn | None | U8 | 端口对应芯片上电状态 |
| NetworkPort.AgentID |  | String | BMA 代理标识 |
| NetworkPort.NetworkAdapterObjectName |  | String | 关联网卡 ORM 对象名 |
| NetworkPort.CreatedByDeviceObject | False | Boolean | 是否由 D-Bus 设备对象自动创建 |
| NetworkPort.PhysicalId | 255 | U8 | 物理端口 ID (未定义默认 255) |
| NetworkPort.UdieId | 255 | U8 | Udie ID (未定义默认 255) |
| NetworkPort.PfId | 255 | U8 | PF ID (未定义默认 255) |
| NetworkPort.NpuBoardSilkNumber | 255 | U8 | NPU 板卡丝印号 |
| VLANs.NetworkPortObjectName |  | String | 关联端口 ORM 对象名 |
| VLAN.PortID | None | U8 | VLAN 所属端口 ID |
| VLAN.NetworkAdapterId | None | String | VLAN 所属网卡 ID |
| VLAN.NetworkAdapterObjectName |  | String | VLAN 所属网卡 ORM 对象名 |
| VLAN.NetworkPortObjectName |  | String | VLAN 所属端口 ORM 对象名 |
| IPv4Address.PortID | None | U8 | IPv4 地址所属端口 ID |
| IPv4Address.NetworkAdapterId | None | String | IPv4 地址所属网卡 ID |
| IPv4Address.NetworkAdapterObjectName |  | String | 关联网卡 ORM 对象名 |
| IPv4Address.NetworkPortObjectName |  | String | 关联端口 ORM 对象名 |
| IPv6Address.PortID | None | U8 | IPv6 地址所属端口 ID |
| IPv6Address.NetworkAdapterId | None | String | IPv6 地址所属网卡 ID |
| IPv6Address.NetworkAdapterObjectName |  | String | 关联网卡 ORM 对象名 |
| IPv6Address.NetworkPortObjectName |  | String | 关联端口 ORM 对象名 |
| VLANIPv4Address.PortID | None | U8 | VLAN IPv4 所属端口 ID |
| VLANIPv4Address.NetworkAdapterId | None | String | VLAN IPv4 所属网卡 ID |
| VLANIPv4Address.VLANId | None | U16 | VLAN IPv4 所属 VLAN ID |
| VLANIPv4Address.NetworkAdapterObjectName |  | String | 关联网卡 ORM 对象名 |
| VLANIPv4Address.NetworkPortObjectName |  | String | 关联端口 ORM 对象名 |
| VLANIPv6Address.PortID | None | U8 | VLAN IPv6 所属端口 ID |
| VLANIPv6Address.NetworkAdapterId | None | String | VLAN IPv6 所属网卡 ID |
| VLANIPv6Address.VLANId | None | U16 | VLAN IPv6 所属 VLAN ID |
| VLANIPv6Address.NetworkAdapterObjectName |  | String | 关联网卡 ORM 对象名 |
| VLANIPv6Address.NetworkPortObjectName |  | String | 关联端口 ORM 对象名 |
| OpticalModule.PortID | None | U8 | 光模块所属端口 ID |
| OpticalModule.NetworkAdapterId | None | String | 光模块所属网卡 ID |
| OpticalModule.PfID | 255 | U8 | PF ID (未定义默认 255) |
| OpticalModule.CreatedByDeviceObject | False | Boolean | 是否由 D-Bus 设备对象自动创建 |
| OpticalModule.LogicalId | 255 | U8 | 逻辑 ID (未定义默认 255) |
| NcsiNCInfo.Id | None | U8 | NC 信息主键 |
| NcsiNCInfo.Enable | None | Boolean | NCSI 功能使能 |
| NcsiNCInfo.SystemId | None | U8 | 系统 ID |
| NcsiNCInfo.SlotId | None | U8 | 槽位 ID |
| NcsiNCInfo.DeviceType | None | U8 | 设备类型 |
| NcsiNCInfo.Type | None | String | 端口类型 (Ocp/Ocp2/ExternalPCIe) |
| NcsiNCInfo.EthId | None | U8 | 以太网接口 ID |
| NcsiNCInfo.ActiveStatus | None | Boolean | 激活状态 |
| NcsiNCInfo.PortNum | None | U8 | 端口数量 |
| NcsiNCInfo.ActivePort | None | U8 | 当前激活端口 |
| NcsiNCPortInfo.NCId | None | U8 | 所属 NC ID |
| NcsiNCPortInfo.PortId | None | U8 | 端口 ID |
| NcsiNCPortInfo.PackageId | None | U8 | NCSI Package ID |
| NcsiNCPortInfo.ChannelId | None | U8 | NCSI Channel ID |
| NcsiNCPortInfo.PortAvailable | None | Boolean | 端口可用性 |
| NcsiNCPortInfo.LinkStatusSrc | None | U8 | 链路状态来源 (0=NCSI 1=BMA) |
| NcsiNCPortInfo.LinkStatus | None | String | 链路状态 (LinkUp/LinkDown) |
| NcsiNCPortInfo.RxEnable | None | Boolean | RX 使能 |
| NcsiNCPortInfo.Type | None | String | 端口类型 |
| NcsiNCPortInfo.Slikscreen | None | String | 丝印编号 |
| PortUsageHistory.Id | None | U8 | 历史记录计数 |
| PortUsageHistory.NetworkAdapterId | None | String | 网卡标识 |
| PortUsageHistory.PortID | None | U8 | 网口序号 |
| PortUsageHistory.Time | None | U32 | 记录时间戳 |
| PortUsageHistory.Percent | None | U8 | 带宽占用百分比 |
| NetWorkAdapterReset.PerId | None | String | 复位操作外设 ID |
| NetWorkAdapterReset.Key | None | String | 复位参数键 |
| NetWorkAdapterReset.Value | None | String | 复位参数值 |
| NetworkBridge.Ports | None | String[] | 网桥成员端口列表 |
| NetworkBridgePort.BridgeId | None | String | 所属网桥 ID |
| NetworkBridgePort.Id | None | U8 | 端口成员 ID |
| NetworkBridgePort.Name | None | String | 端口成员名称 |
| NetworkBonding.Ports | None | String[] | 绑定成员端口列表 |
| NetworkBondingPort.TeamId | None | String | 所属 Team ID |
| NetworkBondingPort.Id | None | U8 | 端口成员 ID |
| NetworkBondingPort.Name | None | String | 端口成员名称 |
| NCSIChannelMgmt.PCIePresence | None | U8 | NCSI 线缆在位: 0=不在位; 1=在位 |
| NCSIChannelMgmt.OCP1Presence | None | U8 | OCP1 在位: 0=不在位; 1=在位 |
| NCSIChannelMgmt.OCP2Presence | None | U8 | OCP2 在位: 0=不在位; 1=在位 |
| NCSIChannelMgmt.NCSIChannel | None | U8 | NCSI 通道指向: 0=禁用; 1=CPU; 2=OCP1; 3=OCP2; 4=PCIe |
| NCSIChannelMgmt.Id | None | U8 | 主键 |
| NetworkAdapterPreload.Ref2PortConnector | None | U8[] | 双端口连接器配置 |
| NetworkAdapterPreload.Ref4PortConnector | None | U8[] | 四端口连接器配置 |
| NetworkAdapterFirmware.ComponentID | 255 | U8 | 固件组件 ID (未定义默认 0xFF) |
| NetworkAdapterFirmware.ComponentIDEx | 4294967295 | U32 | 固件子组件 ID (未定义默认 0xFFFFFFFF) |
| NetworkAdapterFirmware.Route | None | U8 | 芯片通道路由值 |
| NetworkAdapterFirmware.DefaultRoute | None | U8 | 默认路由值 |
| NetworkAdapterFirmware.FirmwareRoute | None | U8 | 固件通道路由值 |
| NetworkAdapterFirmware.FlashSizeKiB | 0 | U32 | Flash 容量 (KB) |
| NetworkAdapterFirmware.Protocol | SFC | String | 升级协议 (SFC/NCSI) |
| NetworkAdapterFirmware.FirmwareVersion | None | String | 当前固件版本字符串 |
| NetworkAdapterController.NodeId | None | String | 控制器节点 ID |
| NetworkAdapterController.PowerState | None | U8 | 电源状态 |
| NetworkAdapterController.ResetReg | None | U8 | 复位寄存器地址 |
| NetworkAdapterController.PowerCtrlReg | None | U8 | 电源控制寄存器地址 |

## 7. 已实现创新点

### 7.1 多通道异构数据融合
组件通过三条独立通道（BMA 主机代理、NCSI 带外管理、IMU/NPU 遥测）采集网络数据，在 ORM 层统一融合。不同通道数据有优先级策略：BMA 链路状态优于 NCSI（通过 `is_linkstatus_from_bma` 判断），NCSI 作为备选链路检测通道，SMBus 在 NCSI 连续失败后作为日志通道备选。

### 7.2 插件式硬件配置架构
`hardware_config/` 目录下每种网卡型号一个独立配置文件（20+ 种），提供该型号的 SMBus/NCSI 命令集、I2C 地址映射、能力声明。新增网卡型号只需添加一个新配置文件，无需修改核心逻辑，符合开闭原则。

### 7.3 责任链模式的 BMA Handler 体系
BMA 资源同步采用责任链模式：`bma:process()` 遍历所有注册的 handler，每个 handler 通过 `match_type`/`match_resource` 判断是否处理该资源，匹配后执行对应的 `add`/`update`/`delete` 操作。各 handler 职责单一（eth / fc / optical / optical_diag / vlan / eth_statistics），可独立扩展。

### 7.4 NCSI 协议栈的完整 Lua 实现
NCSI 1.x 协议栈 20+ 个模块完全用 Lua 实现，仅底层 raw socket 收发用 C 实现（`l_ncsi_protocol.c`）。每个协议模块封装一类标准命令的请求构造和响应解析，通过 `ncsi_utils.create_custom_cmd_table` 和 `create_custom_rsp_table` 实现了可编程的命令表和响应表构造器，OEM 扩展命令可通过组合基表快速开发。

### 7.5 平滑重启与状态保持
组件集成 `reboot_manage` 框架，在 BMC 重启前通过 `on_prepare` / `on_action` / `on_cancel` 三阶段回调保存和恢复状态。重启前将网口类型重置为 `ExternalPCIe`，重启后自动重新探测，确保重启期间状态一致。

### 7.6 光模块去抖事件机制
`om_event_handler` 实现可配置的去抖状态机：通过 `debounce_config` 为不同光模块型号配置不同的断言/消除去抖次数，周期扫描原始值，仅在连续多次满足条件后才生成或消除告警事件，有效避免瞬时抖动引起的误报。

### 7.7 PRBS 与脏污检测状态机
PRBS 测试和脏污检测（ContaminationDetection）均实现了严格的操作状态机（`check_state_machine_trans`），确保 Initiate -> Start -> GetResult -> Shutdown 操作顺序正确，防止非法操作导致硬件异常。

### 7.8 端口带宽历史与阈值告警
`device_manager` 实现端口带宽使用率的历史记录（最多 60 条，最短间隔 60 秒，最大间隔 3600 秒）和可配置的阈值告警，支持按网卡/端口维度查询和清除历史数据。

## 8. 设计局限与改进方向

### 8.1 设计局限

1. **BMA 依赖过重**：当前 BMA 主机代理是通过 D-Bus 轮询方式同步资源树的（`load_bma_resource` 递归遍历），在大规模多网卡场景（如 8 卡 GPU 服务器）下初始加载延迟较高，且轮询机制增加了 D-Bus 总线压力。

2. **NCSI 协议耦合度高**：NCSI 协议层 20+ 个模块之间通过 `require` 直接耦合，部分模块存在循环依赖风险（如 `ncsi_core` 依赖多个协议模块，协议模块又反向引用 `ncsi_utils`）。包级别缺少统一的接口抽象。

3. **错误恢复机制不完善**：NCSI 重试仅简单计数重试（如 Basic Init 最多 18 次），缺少指数退避、错误分类（可恢复 vs 不可恢复）、故障隔离等高级容错策略。

4. **双通道数据一致性问题**：BMA 和 NCSI 两个通道可能同时更新同一属性（如 LinkStatus），虽然有优先级判断但缺少事务保护，极端情况下存在竞态条件。

5. **硬件配置文件的代码生成模式**：每种网卡型号一个配置文件，但配置文件中包含大量逻辑代码（如 SMBus 帧分片、I2C 寄存器解析），而非纯声明式配置，增大了维护和审查成本。

6. **测试覆盖不足**：PRBSTest、ContaminationDetection 等依赖真实硬件的功能缺少 mock 层，单元测试难以覆盖完整的操作状态机。

### 8.2 改进方向

1. **BMA 同步优化**：引入增量同步机制（利用 D-Bus PropertiesChanged 信号做精准更新），替代全量轮询；对大规模设备列表做分页/batch 加载。

2. **NCSI 协议解耦**：引入协议命令注册表 + 接口抽象，使 `ncsi_core` 通过接口调用协议模块，消除循环依赖。

3. **容错增强**：实现基于错误类型的自适应重试策略（指数退避 + 熔断器模式），区分 Channel 不可用 / Package 不存在 / eth 接口未就绪等不同失败原因。

4. **数据一致性**：引入 ORM 层的属性写入锁或版本号机制，确保多通道并发更新时的最终一致性。

5. **声明式硬件配置**：将硬件配置文件中的逻辑代码抽离为通用引擎，配置文件只声明差异化的命令参数表、寄存器偏移和位掩码，降低型号适配成本。

6. **Mock 与仿真**：为 NCSI 协议层和 IMU 遥测层提供 mock 实现，支持在无真实硬件环境下运行完整的单元测试和状态机验证。

7. **热插拔全流程覆盖**：当前热插拔流程仅覆盖标准 PCIe 网卡，对 DPU/SmartNIC 的 Graceful Shutdown 流程需扩展。

8. **性能优化**：GC 任务当前固定 5 分钟间隔，可改为基于内存使用率的自适应触发；大网卡日志收集（最高 60KB 黑匣子）当前为同步阻塞，可改为异步流式传输。
