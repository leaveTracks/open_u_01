---
component: storage
layer: mds_framework
category: hardware_management
deps: [adapter.h, array.array_collection, array.array_dump, array.array_object, atomic, battery.battery_collection, battery.battery_object, bma, bma.bma_mdb_mgmt, bma.handles, cjson, condition_variable, config_manager, controller.controller_collection, controller.controller_dump, controller.controller_object, controller.ctrl_operation_cmd, controller_firmware.controller_firmware_object, ctrl_commu_loss_monitor, diagnose.diagnose_service, diagnose.phy_biterr, drive.drive_collection, drive.drive_fault_heal, drive.drive_object, drives.drives_object, error_engine, handler.config_util, handler.export_import_engine, ipmi_service, link_volume_array_drive_service, mctp.mctp_object, mctp.mctp_service, method_misc, metric_collect, nvme.nvme_object, nvme.utils, nvme.vpd_connector, nvme.vpd_connector_collection, nvme.nvme_mi_protocol.*, nvme.replica_drive.*, nvme.sff_protocol.*, object_manager.*, os_patition.*, pd.*, rpc_services.*, sml.*, storage_setting.storage_setting, storageconfig.storageconfig_object, storage_bus, storage_db, storage_mdb_object, sync_task, tasks, task_service, upgrade.*, volume.*]
consumed_by: [bmc-web, redfish, ipmi, update_service, fructrl, led_manager, bmc.kepler.Systems.Sms, bmc.kepler.UpdateService.FirmwareInventory]
primary_lang: [lua, c/cpp]
lines_of_code: ~35000
---

# storage -- RAID 存储管理子系统

## 1. 职责概述

storage 是 openUBMC 的 RAID 存储管理核心组件，负责服务器内 RAID 控制器、物理硬盘(PD)、逻辑卷(LD/Volume)、NVMe SSD、磁盘阵列(Array)及电池备份单元(BBU)的全生命周期管理。组件通过 MDS 框架以 MDB/D-Bus 接口向北暴露资源模型，向南通过 SML(Storage Management Layer)适配层对接多厂商 RAID 硬件(LSl/Broadcom、PMC、Histore)。

核心职责:
- **控制器管理**：RAID 控制器的发现、注册、状态监控、固件升级、工作模式设置
- **物理盘管理**：物理盘在位检测、SMART/SAS 健康数据采集、故障自愈、定位/故障灯控制
- **逻辑卷管理**：逻辑卷的创建/删除、策略配置(读写/IO/缓存)、容量调整、一致性校验
- **NVMe 管理**：NVMe-MI 协议适配、VPD 芯片解析、SMART/telemetry 采集、链路诊断
- **诊断与亚健康**：PHY 误码检测与记录、SAS/SATA 日志解析、IO 性能劣化分析
- **业务适配**：IPMI 标准命令集、Redfish 存储模型映射、配置导入/导出
- **基础服务**：D-Bus 总线监控、SMBIOS 联动、OS 分区管理、日志转储

## 2. 对外接口

组件向北提供 MDB/D-Bus 资源接口，按资源类型分组:

| 资源路径 | 核心接口 | 说明 |
|----------|---------|------|
| `/bmc/kepler/Systems/{id}/Storage` | StorageConfig, Diagnose, PhyBitError, RecordDriveSpareBlock | 全局存储配置与诊断 |
| `/bmc/kepler/Systems/{id}/Storage/Controllers/{id}` | Controller, Driver, Chip, ConsistencyCheck, VolumeManage, ControllerStatus, BatteryStatus, Retirement, Hardware | RAID 控制器全功能管理 |
| `/bmc/kepler/Systems/{id}/Storage/Controllers/{id}/SASPhys/{id}` | PhyError | SAS PHY 误码统计 |
| `/bmc/kepler/Systems/{id}/Storage/DiskArrays/{id}` | DiskArray | 磁盘阵列信息 |
| `/bmc/kepler/Systems/{id}/Storage/Drives/{id}` | Drive, AddrInfo, DriveStatus, SMART, Metric, Hardware, DriveSubHealth, NVMe, Diagnose | 物理盘全属性与方法 |
| `/bmc/kepler/Systems/{id}/Storage/Drives` | Drives | 物理盘集合操作(如批量亚健康诊断) |
| `/bmc/kepler/Systems/{id}/Storage/ReplicaDrives/{id}` | ReplicaDrive | NVMe 副本盘 |
| `/bmc/kepler/Systems/{id}/Storage/Volumes/{id}` | Volume | 逻辑卷属性配置 |
| `/bmc/kepler/Systems/{id}/Storage/Batteries/{id}` | Battery | BBU 状态监控 |
| `/bmc/kepler/Systems/{id}/Storage/Ports/{id}` | SASMetrics | SAS 端口性能指标 |
| `/bmc/kepler/Systems/{id}/Storage/DiskPartitions/{id}` | DiskPartition | 磁盘分区使用率 |
| `/bmc/kepler/Systems/{id}/Storage/Settings/{id}` | StorageSetting | 存储全局设置 |

Lua 内部模块导出表见第 3 节。

## 3. 内部模块

```
E:\openUBMC2\storage\src\
├── service/
│   ├── main.lua          # 服务入口: 启动 sd_bus + smld, 实例化 StorageApp
│   └── smld.lua          # SML 守护进程入口: 注册 .smld 服务, 分发 CMD
├── lualib/
│   ├── storage_app.lua   # [核心] 应用主类: 子服务组装、RPC/IPMI/重启/导入导出注册、日志转储
│   ├── storage_bus.lua   # D-Bus 句柄容器(singleton), 封装 app.bus
│   ├── storage_db.lua    # 本地数据库句柄容器(singleton), 封装 app.db
│   ├── storage_mdb_object.lua  # ORM 类注册: Controller/Drive/Volume/Nvme/DiskArray 等 MDB 对象定义
│   ├── common_def.lua    # 全局常量定义: 错误码、控制器类型枚举、SMART 阈值、CTRL_OPTION 位域格式
│   ├── error_engine.lua  # 错误码映射: SM_CODE_E(RAID 业务错误) + SML_ERR_CODE_E(硬件驱动错误)
│   ├── add_event.lua     # SEL 事件生成: BBU 低压/盘温过高/PHY 增长过快/NVMe 链路故障
│   ├── bus_monitor_service.lua  # D-Bus 总线监控: FRU/SMBIOS/Drive 对象上下线监听, dump 信息导出
│   ├── ctrl_commu_loss_monitor.lua  # 控制器通信丢失监控与样本统计
│   ├── ipmi_service.lua  # IPMI 命令处理: 获取控制器/逻辑盘/物理盘信息, 设置/配置类命令
│   ├── link_volume_array_drive_service.lua  # Volume-Array-Drive 关系链维护: 双向引用更新
│   ├── method_misc.lua   # 通用校验方法: IO/读写/启动优先级策略校验, ASCII 合法性检查
│   ├── metric_collect.lua  # 遥测指标采集: 从 Drive 对象提取 metric 项与数据
│   ├── sync_task.lua     # 任务同步原语: create/update/get/destroy task, 用于长耗时操作状态跟踪
│   ├── tasks.lua         # 异步任务调度器: c_task(单任务) + c_tasks(任务池), 支持 loop/spawn/sleep_ms
│   ├── task_service.lua  # IPMI 任务状态更新包装: create + update(task_id, state, status)
│   ├── config_manager/   # 配置管理器: NVMe 对象增删回调, SystemId 生成
│   │   └── init.lua
│   ├── bma/              # BMC 管理代理: MDB 资源变化信号 → 按 path 匹配 handler → add/update/delete
│   │   ├── init.lua
│   │   ├── bma_mdb_mgmt.lua   # BMA MDB 管理: 全量加载/增量重载 MDB 资源, 注册资源变化信号
│   │   └── handles/
│   │       ├── handler_base.lua             # 处理器基类: odata_type/class_type 匹配, 对象注册/查找
│   │       ├── handler_nvme.lua             # NVMe 资源处理: VPD 数据更新, SMART 信息刷新
│   │       └── handler_pass_through_drive.lua  # 直通盘处理: HW-defined SMART, 寿命/写放大解析
│   ├── controller/       # 控制器集合管理
│   │   ├── controller_collection.lua  # 控制器索引: 增删查改, dump, 链路管理
│   │   ├── controller_object.lua      # [核心] c_controller: 注册/注销, PD/LD 列表拉取, 周期性状态刷新, 固件升级
│   │   ├── controller_dump.lua        # 控制器信息转储: OOB/BBU/基本/PHY 信息写入 dump 文件
│   │   └── ctrl_operation_cmd.lua     # 控制器操作命令码定义
│   ├── controller_firmware/
│   │   └── controller_firmware_object.lua  # 控制器固件对象管理: 可升级 RAID 固件查找, 版本匹配
│   ├── drive/            # 物理盘管理
│   │   ├── drive_collection.lua  # [核心] 物理盘索引: 按 name/id/controller_id/physic_id 多维查询, PD 信息定时更新
│   │   ├── drive_object.lua      # [核心] c_drive: 在位/故障/重建/诊断综合处理, NVMe SMART/HW-SMART 数据融合
│   │   └── drive_fault_heal.lua  # 盘故障自愈: FW 状态 debounce 检测与自动恢复
│   ├── drives/
│   │   └── drives_object.lua     # 物理盘集合对象: 全局最高温度断言, 批量操作入口
│   ├── volume/           # 逻辑卷管理
│   │   ├── volume_collection.lua   # 逻辑卷索引: 按 controller/volume_id 查询, Drive/Array 关联更新
│   │   ├── volume_object.lua       # c_volume: 基本信息/缓存信息更新, 异常状态检测与告警
│   │   ├── volume_dump.lua         # 逻辑卷信息转储
│   │   ├── volume_obj_info.lua     # 轻量 volume 信息对象(controller_position + volume_id)
│   │   └── volume_param_check.lua  # 创建逻辑卷参数校验: RAID 级别/条带/容量/策略/盘数合法性检查
│   ├── array/            # 磁盘阵列管理
│   │   ├── array_collection.lua  # 阵列索引: 按 controller 查询阵列列表, 关联 Drive 列表更新
│   │   ├── array_object.lua      # c_array: 阵列信息获取与更新
│   │   └── array_dump.lua        # 阵列信息转储
│   ├── battery/          # BBU 管理
│   │   ├── battery_collection.lua  # BBU 索引: 按 controller_id 查询电容状态
│   │   └── battery_object.lua      # c_battery: BBU 信息周期采集, 健康状态监控与故障检测
│   ├── diagnose/         # 诊断服务
│   │   ├── diagnose_service.lua  # 诊断服务入口: mock_phy_data
│   │   └── phy_biterr.lua        # [核心] PHY 误码诊断: 初始化诊断数据, 记录 RAID 侧 PHY 误码, 日志文件读写与轮转
│   ├── nvme/             # NVMe SSD 管理
│   │   ├── nvme_object.lua              # [核心] c_nvme: VPD 解析, PCIe SSD 状态, 预故障/故障告警, 链路速度/宽度获取
│   │   ├── utils.lua                    # NVMe 工具: 字符串拆分, 字节序转换, 响应状态解析
│   │   ├── vpd_connector.lua            # VPD 连接器: VPD 芯片读取, 固件型号/序列号/厂商 解析, NVMe-MI 协议校验
│   │   ├── vpd_connector_collection.lua # VPD 连接器集合管理
│   │   ├── nvme_mi_protocol/            # NVMe-MI 协议栈
│   │   │   ├── nvme_mi_def.lua               # NVMe-MI 常量定义
│   │   │   ├── nvme_mi_command.lua           # NVMe-MI 命令封装: 健康状态/配置 DWORD 解析
│   │   │   ├── nvme_mi_admin_command.lua     # NVMe Admin 命令: Identify/SMART/Telemetry/IOLatency
│   │   │   ├── nvme_admin_command_process.lua # Admin 命令预处理: UUID 匹配, HW-defined SMART
│   │   │   ├── nvme_mi_mctp.lua             # NVMe-MI over MCTP: 端点创建, SMART/日志/PCIe 设备信息采集
│   │   │   └── nvme_mi_dump_log.lua         # NVMe 日志转储
│   │   ├── replica_drive/              # NVMe 副本盘
│   │   │   ├── replica_drive.lua
│   │   │   └── replica_drive_collection.lua
│   │   └── sff_protocol/
│   │       └── ssd_form_factor.lua     # SSD Form Factor: VPD 芯片读取, 序列号/型号/厂商/容量/链路速度解析
│   ├── mctp/             # MCTP 传输管理
│   │   ├── mctp_object.lua      # MCTP 对象: PMC RAID 识别, 注册 EID/Endpoint/Transport/RoutingEntry
│   │   └── mctp_service.lua     # MCTP 服务: 电源状态联动, PMC EID 设置, 生命周期管理
│   ├── sml/              # SML(Lua 侧) -- 存储管理抽象层适配接口
│   │   ├── init.lua              # [核心] sml_mt: register_controller/pd_operation/get_pd_info/get_ld_info 等全量硬件操作
│   │   ├── sml_callbacks.lua     # SML 回调接收器
│   │   ├── ctrl_info.lua         # 控制器信息包装: 设备接口/条带选项/RAID 类型/支持的操作
│   │   ├── pd_info.lua           # 物理盘信息包装
│   │   ├── ld_info.lua           # 逻辑盘信息包装
│   │   ├── array_info.lua        # 阵列信息包装
│   │   ├── battery_info.lua      # BBU 信息包装
│   │   ├── pd_sas_smart_info.lua # SAS SMART 信息包装
│   │   ├── pd_slow_disk_info.lua # 慢盘数据包装
│   │   ├── pd_log_info.lua       # 物理盘日志信息包装
│   │   ├── ctrl_exp_sas_phy_err_info.lua     # 扩展器 SAS PHY 误码信息
│   │   ├── ctrl_sas_phy_err_count_info.lua   # 控制器 SAS PHY 误码统计
│   │   ├── diagnose_link_phy_error_info.lua  # 链路 PHY 诊断结果
│   │   └── types.lua             # 类型定义
│   ├── lualib-src/       # SML(C++ 侧) -- C/Lua 绑定层
│   │   ├── l_sml_adapter.h/cpp   # [核心] SML 适配器: 将 Lua 调用路由到具体厂商库(LSI/PMC/Histore)
│   │   ├── l_ctrl.h/cpp          # 控制器 C++ 类注册到 Lua
│   │   ├── l_pd.h/cpp            # 物理盘 C++ 类注册到 Lua
│   │   ├── l_ld.h/cpp            # 逻辑盘 C++ 类注册到 Lua
│   │   ├── l_array.h/cpp         # 阵列 C++ 类注册到 Lua
│   │   ├── l_battery.h/cpp       # BBU C++ 类注册到 Lua
│   │   ├── l_callbacks.h/cpp     # I2C/MCTP 读写回调桥接
│   │   ├── l_mctp_infos.h/cpp    # MCTP 端点信息管理
│   │   ├── l_phyerrorcode.h/cpp  # PHY 误码信息 C++ 类注册
│   │   └── pd_log_adapter.h      # 物理盘日志适配器
│   │   └── sml/                  # SML 核心 C++ 实现
│   │       ├── sml_base/         # 基础抽象层: adapter(增删改查/缓存检查), ctrl/pd/ld/diagnose 统一接口
│   │       │   ├── adapter.h, adapter.c
│   │       │   ├── ctrl.h, sml_ctrl.c
│   │       │   ├── pd.h, sml_pd.c
│   │       │   ├── ld.h, sml_ld.c
│   │       │   └── diagnose.h, sml_diagnose.c
│   │       ├── sml_lsi/          # LSI/Broadcom(MegaRAID) 厂商实现: sl_ctrl/sl_pd/sl_ld/sl_diagnose
│   │       ├── sml_pmc/          # PMC(Adaptec) 厂商实现: sc_ctrl/sc_pd/sc_ld/sc_array
│   │       ├── sml_histore/      # Histore(华为自研) 厂商实现: hs_ctrl/hs_pd/hs_ld
│   │       └── pd_log_parse/     # 物理盘日志解析: SAS/SATA SMART、IE log、GList、自检结果
│   ├── upgrade/          # 固件升级
│   │   ├── controller_upgrade.lua  # 控制器固件升级: prepare/process/finish 三阶段, 通过 SML 下发
│   │   ├── drive_upgrade.lua       # 物理盘固件升级: prepare/process/finish/active 四阶段, 支持并行调度
│   │   ├── parallel_scheduler.lua  # 并行升级调度器: capacity 限制同时升级的盘数
│   │   ├── fructrl_handle.lua      # FRU 控制: 下电锁管理(lock/unlock, timeout, reason)
│   │   ├── parser_cfg.lua          # 固件配置文件解析
│   │   └── upgrade_defs.lua        # 升级相关常量定义
│   ├── rpc_services/     # RPC 服务层(方法实现)
│   │   ├── rpc_service_controller.lua  # 控制器 RPC: Copyback/JBOD/WorkMode/BootDevices/Retirement/CCheck 等
│   │   ├── rpc_service_drive.lua       # 物理盘 RPC: LED/电源/固件状态/热备/启动优先级/CryptoErase
│   │   ├── rpc_service_volume.lua      # 逻辑卷 RPC: 读写/IO/缓存策略, FGI 启停, 容量调整
│   │   ├── rpc_service_nvme_drive.lua  # NVMe RPC: NVMe-MI 命令/Telemetry/SMART/Identify
│   │   └── rpc_service_subhealth.lua   # 亚健康诊断 RPC: IO 劣化/慢盘信息采集, 诊断详情
│   ├── handler/          # 配置处理
│   │   ├── config_util.lua            # BMC 属性读取, 导入数据有效性判断
│   │   └── export_import_engine.lua   # 配置导入/导出引擎: register_config_dealer → import/export
│   ├── object_manager/   # 对象管理基础设施
│   │   ├── init.lua             # obj_mgr 入口: c_object_manage, 启用/禁用自动发现
│   │   ├── object.lua           # c_object 基类: class_name, task 管理, 对象 ID 自增
│   │   ├── object_collection.lua # 对象集合: 多维索引(index), add/del/find/fold 操作
│   │   ├── object_index.lua     # 单索引实现: 支持多键(key)索引, safe_fold 遍历
│   │   ├── factory.lua          # 对象工厂: 类注册 → create_object/before_add_object/del_object
│   │   └── mc_object_manager.lua # 微型组件对象管理: 对接 MDB object_manage 信号, 分发增删回调
│   ├── os_patition/     # OS 分区管理
│   │   ├── patition.lua        # 单分区信息: update/del
│   │   └── patition_mgmt.lua   # [核心] 分区监控: SMS 存储解析, 分区使用率百分比阈值告警
│   ├── pd/               # 物理盘识别
│   │   ├── pd_object.lua             # pd_object: PD 操作(定位/短 DST), auto_locate 自动定位
│   │   └── pd_identify_service.lua   # PD 识别服务: PD-Drive 双向映射, 亚健康值初始化
│   ├── storage_setting/
│   │   └── storage_setting.lua  # 存储设置: 介质剩余寿命百分比阈值, 属性变化回调注册
│   └── storageconfig/
│       └── storageconfig_object.lua  # [核心] 全局存储配置: 控制器就绪检测, SMBIOS 状态联动, 异常卷检测, 电源状态变更
```

### 关键模块设计意图

**storage_app.lua** -- 应用组装器。在 `init()` 中按序创建所有子服务(collection/rpc/ipmi/metric 等),注册对象增删回调(含 before_add_object 的 StartSlot 等待逻辑),绑定 IPMI/RPC/重启/导入导出方法。通过 `Impl*` 方法将 MDB 接口方法桥接到对应 rpc_service。

**sml/init.lua** -- Lua 侧硬件操作统一入口。通过 `timeout_call` 将调用转发到 `.smld` 服务,支持 I2C(经 hwproxy 插件)和 MCTP 两种通道。所有 get/set/operation 方法最终走到 `l_sml_adapter` → 具体厂商库(LSI/PMC/Histore)。

**l_sml_adapter.h** -- C/Lua 适配器核心。将 Lua 层的控制器/PD/LD 操作翻译为 `smlib_*` 标准调用,根据 `ctrl->type_id` 路由到对应厂商实现。提供 register/unregister/operation/get_info 等 20+ 个适配函数。

**controller/controller_object.lua** -- 控制器对象。`register()` 时通过 SML 适配器注册到硬件驱动层,启动 `TASK_UPDATE`/`TASK_UPDATE_PD_LIST`/`TASK_UPDATE_LD_LIST` 三个周期性任务拉取最新状态。`property_change_listen_func` 监听属性变化并触发告警。

**drive/drive_object.lua** -- 物理盘对象。融合多源数据(OOB/SATA SMART/SAS SMART/NVMe SMART/CPLD 状态),通过 `PREDICTIVE_FAILURE_SOURCE_CFG`/`FAULT_SOURCE_CFG` 配置表统一处理预故障与故障状态,支持 debounce 防抖。

**phy_biterr.lua** -- PHY 误码诊断引擎。维护 PHY 误码日志文件(支持轮转),提供诊断数据的初始化、写入、查找、插入、删除全流程,支持 RAID 和非 RAID 两种 PHY 类型。

**nvme/nvme_object.lua** -- NVMe SSD 对象。通过 VPD 连接器读取 VPD 芯片获取产品信息(型号/序列号/厂商/容量/链路速度)。NVMe-MI 协议栈支持 Admin Command(Identify/SMART/Telemetry)、MCTP 绑定、PCIe 设备枚举。

**patition_mgmt.lua** -- OS 分区监控器。从 SMS 存储接口获取分区列表,解析并更新分区状态,监控使用百分比(可配置阈值),超出时触发 SEL 告警。

**export_import_engine.lua** -- 配置导入导出。通过 `register_config_dealer(class_name, service)` 注册各资源类的处理服务,统一处理 `mdb_config_manage` 的 on_import/on_export 回调。

**parallel_scheduler.lua** -- 并行升级调度。基于信号量模型(`wait`/`signal`),限制同时进行的固件升级任务数,避免硬件通道拥塞。

## 4. 数据流

```
┌─────────────────────────────────────────────────────────────────┐
│  北向消费者                                                       │
│  bmc-web │ redfish │ ipmi │ update_service │ fructrl │ led_mgr  │
└──────────────────────────┬──────────────────────────────────────┘
                           │ MDB/D-Bus
┌──────────────────────────▼──────────────────────────────────────┐
│  storage MDB 接口层                                              │
│  StorageConfig │ Controller │ Drive │ Volume │ DiskArray │ ...  │
│  (mds/model.json → storage_mdb_object.lua → ORM 对象)            │
└──────────────────────────┬──────────────────────────────────────┘
                           │ object_manage 信号
┌──────────────────────────▼──────────────────────────────────────┐
│  storage_app.lua (组装调度)                                       │
│  ┌──────────┬──────────┬──────────┬──────────┬──────────┐       │
│  │controller│  drive   │  volume  │  array   │ battery  │       │
│  │collection│collection│collection│collection│collection│       │
│  └────┬─────┴────┬─────┴────┬─────┴────┬─────┴────┬─────┘       │
│       │  周期轮询 │          │          │          │              │
│  ┌────▼──────────▼──────────▼──────────▼──────────▼────┐        │
│  │  rpc_service_* (controller/drive/volume/nvme/subhealth) │     │
│  └──────────────────────────┬──────────────────────────┘        │
│                             │                                    │
│  ┌──────────────────────────▼──────────────────────────┐        │
│  │  BMA (bma/init.lua)                                  │        │
│  │  MDB 资源变化 → handler 匹配 → add/update/delete     │        │
│  │  handlers: handler_nvme │ handler_pass_through_drive │        │
│  └──────────────────────────┬──────────────────────────┘        │
└─────────────────────────────┼───────────────────────────────────┘
                              │
┌─────────────────────────────▼───────────────────────────────────┐
│  SML (Storage Management Layer)                                   │
│  ┌─────────────────────────────────────────────────────────┐    │
│  │ Lua 侧: sml/init.lua                                    │    │
│  │   timeout_call(.smld) ──────► I2C (hwproxy) 或 skynet.call │  │
│  └──────────────────────────┬──────────────────────────────┘    │
│                             │                                     │
│  ┌──────────────────────────▼──────────────────────────────┐    │
│  │ C/C++ 侧: lualib-src/                                    │    │
│  │   l_sml_adapter → smlib_* → 厂商路由                      │    │
│  └──────────────────────────┬──────────────────────────────┘    │
│                             │                                     │
│  ┌───┴───────────┬──────────┴──────────┐                        │
│  │ sml_lsi (LSI) │ sml_pmc (PMC)       │ sml_histore (Histore) │
│  │ MegaRAID SAS  │ Adaptec SmartRAID   │ 华为自研 RAID         │
│  │ I2C 通道      │ MCTP 通道           │ MCTP 通道              │
│  └───────────────┴─────────────────────┴───────────────────────┘ │
└─────────────────────────────────────────────────────────────────┘
```

数据流关键路径:
1. **对象发现**: BMA 监听 MDB 对象变更 → handler 匹配 → collection 创建业务对象 → 注册到 SML 硬件层
2. **周期轮询**: controller/drive/volume/array/battery collection 的定时任务 → sml init.lua → `.smld` 服务 → 厂商库 → 硬件 → 回写对象属性 → MDB 通知北向
3. **用户命令**: IPMI/RPC → rpc_service → SML 操作 → 硬件执行 → 任务跟踪(sync_task/task_service) → 结果返回
4. **事件驱动**: SMBIOS 状态变更 → bus_monitor_service → 联动 drive_collection 处理; PHY 误码事件 → phy_biterr 记录 + SEL 告警
5. **固件升级**: upgrade_service → drive_upgrade/controller_upgrade → 三/四阶段流程 → SML 下发固件 → parallel_scheduler 限流
6. **配置持久化**: StorageConfig.on_import → export_import_engine → 各 rpc_service 还原配置

## 5. 依赖关系

```
storage 消费的外部模块:
← adapter.h (SML 基础适配器接口)
← atomic (原子操作)
← cjson (JSON 解析)
← condition_variable (条件变量)
← mc.* (框架: class/singleton/logging/mdb/orm/signal/debounce)
← skynet (协程调度)
← utils.* (vos/file/core 工具)
← storage.client (Redfish 客户端)
← hwproxy.plugins.sml.cmds (I2C 插件命令)
← worker.core (异步工作线程)

厂商库依赖(动态加载):
← libmgmt_protocol (管理协议库)
← libmc4lua (BMC 框架 Lua 绑定)
← mctpd (MCTP 守护进程接口)

MDB 接口依赖(required):
← bmc.kepler.Chip.BlockIO
← bmc.kepler.Accessor
← bmc.kepler.Systems.PCIeDevices.PCIeDevice
← bmc.kepler.Systems.Mctp.* (MCTP 端点/传输/路由)
← bmc.kepler.Systems.FruCtrl
← bmc.kepler.Systems.SmBios
← bmc.kepler.Systems.Bios
← bmc.kepler.Connector
← bmc.kepler.Systems.Board / Board.Unit
← bmc.kepler.UpdateService.FirmwareInventory / FirmwareInfo
```

下游消费者: bmc-web(Web UI 展示), redfish(Redfish 存储模型), ipmi(IPMI 存储命令), update_service(固件升级触发), fructrl(下电锁联动), led_manager(定位/故障灯控制), bmc.kepler.Systems.Sms(OS 分区信息), bmc.kepler.UpdateService.FirmwareInventory(固件清单)。

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| StorageConfig.RAIDParallelUpgradeCount | 2 | U8 | RAID 卡并行升级数量上限 |
| StorageConfig.DriveFaultHealEnabled | False | Boolean | 物理盘故障自愈开关 |
| Controller.RefChip | None | U8[] | 控制器关联的 I2C/VPD 芯片索引 |
| Controller.SystemId / SocketId / Segment / DevBus / DevDevice / DevFunction | None | U8 | 控制器 PCIe 拓扑定位 |
| Controller.Eid / Phyaddr | None | U8/U16 | MCTP 端点标识与物理地址 |
| Controller.CtrlOption1/2/3 | None | U32 | 控制器能力位域(RAID 级别/策略支持等) |
| DiskArray.RefPDSlots / RefPDEnclosures | None | U8[]/U16[] | 阵列成员盘 Slot/Enclosure 引用 |
| Drive.LocateLed / FaultLed | None | U8 | 定位灯/故障灯寄存器地址 |
| Drive.PassThrough / HddBackplaneStartSlot / RelativeSlot | 255/255/None | U8 | 直通盘配置/背板起始槽位/相对槽位 |
| Drive.PhysicalLocation | None | String | 物理位置标签 |
| DriveBackup.* (Id/Protocol/Revision/CapacityMiB/Model/SerialNumber/MediaType/Manufacturer) | -- | -- | 出厂恢复时的物理盘信息备份 |
| Volume.NumDrivePerSpan | None | U8 | 逻辑卷每 Span 的盘数 |
| Battery.RefController / RefControllerDeviceName / RefControllerSlotId / RefControllerTypeId | None | -- | BBU 关联的控制器信息 |
| Nvme.Slot / MediaType / Protocol | None | U8 | NVMe 槽位/介质类型/协议 |
| Nvme.VPDChip / SSDChip / RefComponent | None | U8[] | NVMe 关联的 VPD 芯片/SSD Form Factor 芯片/组件 |
| Nvme.TemperatureCelsius / Failure / PredictedMediaLifeLeftPercent | None | U8/U16/U8 | NVMe 健康状态指标 |
| GlobalStorageConfigTable.DiskPartitionUsagePercentageThreshold | 100 | U8 | OS 分区使用率告警阈值 |
| NVMeConfig.MultiHostMappings | None | Array | NVMe 多主机映射配置 |
| ControllerFirmware.ComponentID / ComponentIDEx | 255/0xFFFFFFFF | U8/U32 | 固件组件标识(255/0xFFFFFFFF 为未定义) |
| Diagnose.PhyErrorEnabled/Interval/MaxRecord/Threshold | true/1800/20/100 | -- | PHY 误码诊断参数 |

## 7. 已实现创新点

1. **多厂商 RAID 控制器统一抽象**：通过 SML 分层架构(Lua → C adapter → 厂商实现)同时支持 LSI/Broadcom(I2C)、PMC(MCTP)和 Histore(MCTP)三种 RAID 方案,北向接口统一。
2. **NVMe-MI over MCTP 带外管理**：在 BMC 侧实现 NVMe-MI 协议栈(Admin Command/SMART/Telemetry),通过 MCTP 绑定实现 VPD 解析、SMART 监控,无需依赖主机侧驱动。
3. **物理盘亚健康预测与故障自愈**：融合 SAS SMART / SATA SMART / NVMe SMART 多源数据,通过 debounce 机制过滤误报,对固件状态故障支持自动恢复。
4. **PHY 误码全链路诊断**：从控制器 SAS PHY、扩展器 PHY 到端设备链路,完整采集误码计数并持久化记录,支持配置阈值告警与日志轮转。
5. **并行固件升级调度**：通过 parallel_scheduler 基于信号量控制并行升级数,避免多盘同时升级时 MCTP/I2C 通道拥塞,提升大规模部署效率。
6. **配置导入导出引擎**：统一的 config_dealer 注册机制,支持按资源类型(控制器/物理盘/逻辑卷)导出当前配置并在恢复出厂/备件更换后准确还原。

## 8. 设计局限与改进方向

1. **SML 厂商库强耦合**：当前 SML 适配层与 LSI/PMC/Histore 厂商库编译时绑定,新增厂商需要修改 C++ 侧代码并重编译。建议考虑插件化加载机制。
2. **Lua-C++ 边界开销**：每次硬件操作经过 `timeout_call` → skynet 跨服务调用 → C++ 适配器,频繁的 PD 信息轮询(数百块盘时)压力较大。可考虑批量查询接口或缓存合并。
3. **初始化耗时**：`storage_app:init()` 中串行初始化 20+ 子服务,代码注释也提到"组件 init 超 10s 问题"。已通过分离依赖较少的服务(rpc_service_subhealth/nvme_drive)缓解,但仍有优化空间。
4. **单元测试不足**：`test/` 目录主要覆盖 SML C++ 侧,Lua 侧业务逻辑(如 drive_collection/volume_param_check)缺少自动化测试,依赖集成环境验证。
5. **物理盘识别依赖 MDB 对象路径匹配**：`pd_identify_service` 通过 MDB 路径匹配 PD-Drive 关系,当路径规则变化时可能导致识别失败。
6. **目前仅支持 x86 服务器常见的 SAS/SATA/NVMe 盘**：U.2/E1.S/E3.S 等新形态的 NVMe 盘支持通过 ssd_form_factor 处理,但扩展性有限。
