---
component: manufacture
layer: mds_framework
category: 业务组件
deps: [cjson, device_chip.device_chip_service, external_interface.common, external_interface.function_get_version, external_interface.handler, ipmi, ipmi_cmd.get_dft_result, ipmi_cmd.get_test_item_count, ipmi_cmd.get_test_item_info, ipmi_cmd.import_image_to_gpu, ipmi_cmd.read_version_data, ipmi_cmd.start_dft_test, manufacture.client, lcurl, mc.bitstring, mc.class, mc.context, mc.logging, mc.mdb, mc.mdb.micro_component.reboot, mc.mdb.object_manage, mc.mc_admin, mc.singleton, mc.utils, skynet, utils.core, utils.file]
consumed_by: [装备测试脚本, 工厂自动化工具, GPU DFx 诊断工具]
primary_lang: [lua]
---

# manufacture -- 装备测试管理及版本信息聚合组件

## 1. 职责概述

manufacture 组件是 openUBMC 中负责 **DFT（Design For Test）装备测试管理** 和 **部件版本信息聚合** 的业务组件。它在 BMC 固件栈中承担以下核心职责：

1. **DFT 测试项路由分发**：收集所有注册到 MDS 框架的 Manufacture 接口对象，建立类型（Type）到对象和 DFT-ID 到对象的两级路由表，供 IPMI 测试命令快速定位测试对象，支持单主机（SingleHost）和多主机（Multihost）两种部署形态。

2. **装备测试流程控制**：通过 IPMI OEM 命令支持测试项计数查询、测试项信息获取、启动/停止测试、获取测试结果等完整测试生命周期管理。通过子命令区分不同测试请求：按类型+下标定位和按 DFT-ID+Slot+DeviceNum 三元组定位。

3. **部件版本信息统一聚合**：从 Board 对象（PCB 版本、CPLD 版本、MCU 版本）、Firmware 对象（BMC/Uboot/BIOS/VRD 版本）、NetworkAdapter 对象、DPUCard 对象及本地版本文件（/etc/version.json）等多源统一获取版本信息，通过 ReadVersionData IPMI 命令提供给装备脚本调用。

4. **设备芯片信息管理**：提供 DeviceChip 对象（如 VGA 芯片）的注册、设置和查询能力，通过 SetChipInfo/GetChipInfo IPMI 命令对外暴露，支持按 DeviceType+Slot 定位。

5. **电源控制与循环测试**：封装系统上下电控制（PowerOn/ForceOff/AC Cycle）、重启（Reboot）、清除 CMOS 等底层系统能力，并提供强制上下电循环测试长任务，支持可配置的通电/断电间隔时间。

6. **装备包下载与执行**：监听 DftCfgMgmt 对象配置，触发 TFTP 下载装备脚本、自动配置网络（DHCP/静态 IP）、执行装备脚本的完整 FT/ST 模式入网流程。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| singleton(manufacture_db) | 导出 | Lua Module | 数据库访问单例，封装 app.db 访问 |
| factory | 导出 | Lua Module | 全局对象注册/查询工厂 |
| manufacture_app | 导出 | Lua Module | 主应用入口，注册 6 个核心 IPMI 命令和对象回调 |
| singleton(manufacture_service) | 导出 | Lua Module | 测试路由表构建、测试项查询、电源控制操作 |
| singleton(devcie_chip_service) | 导出 | Lua Module | DeviceChip 对象管理，按 Type+Slot 读写芯片信息 |
| common | 导出 | Lua Module | 版本类型常量定义（PCB/BMC/CPLD/BIOS 等 16 种版本类型枚举及语义键名） |
| function_get_version | 导出 | Lua Module | 版本信息获取策略函数表，从 Board/Firmware/NetworkAdapter/DPUCard/本地文件多源聚合 |
| singleton(handler) | 导出 | Lua Module | 版本查询的外观封装，委托给 function_get_version |
| ipmi_handler (get_dft_result) | 导出 | Lua Module | IPMI GetDftResult 命令实现（SubCmd 0x43），返回测试项的执行状态和描述 |
| ipmi_handler (get_test_item_count) | 导出 | Lua Module | IPMI GetTestItemCount 命令实现（SubCmd 0x40），返回指定类型的测试项数量 |
| ipmi_handler (get_test_item_info) | 导出 | Lua Module | IPMI GetTestItemInfo 命令实现（SubCmd 0x41），返回测试项的 ID/Slot/DeviceNum/Name/Prompt |
| ipmi_handler (import_image_to_gpu) | 导出 | Lua Module | IPMI ImportImageToGpu 命令实现（SubCmd 0x72），路径校验后调用 GPU 工具导入图像 |
| ipmi_handler (read_version_data) | 导出 | Lua Module | IPMI ReadVersionData 命令实现（SubCmd 0x08），支持分页读取版本数据，启动时预缓存全量版本 |
| ipmi_handler (start_dft_test) | 导出 | Lua Module | IPMI StartDftTest 命令实现（SubCmd 0x42），支持启动/停止测试及参数传递 |
| manufacture_dft | 内部 | Lua Module | 装备包下载执行引擎（TFTP 下载、iptables 清理、网络配置、tmp 扩容） |
| manufacture_manufacture_app | 内部 | Lua Module | 装备包裁剪功能入口（通过 pcall 动态加载），注册额外 10 个 IPMI 命令 |
| 各 ipmi_dft_cmd/*.lua | 内部 | Lua Module | 装备包侧 IPMI 命令实现：SetChipInfo/GetChipInfo/SetTestCount/GetTestCount/ClearCmos/SetTestType/GetTestType/GetProcessTime/SetDdrTestConfiguration/GetDdrTestResult |

## 3. 内部模块

E:\openUBMC2\manufacture\src\lualib\
    ├── db_singleton.lua  # 数据库访问单例
    ├── factory.lua  # 全局对象注册查询工厂
    ├── manufacture_app.lua  # 主应用入口
    └── manufacture_service.lua  # 测试路由与系统操作服务

E:\openUBMC2\manufacture\src\lualib\device_chip\
    └── device_chip_service.lua  # 设备芯片信息管理

E:\openUBMC2\manufacture\src\lualib\external_interface\
    ├── common.lua  # 版本类型常量定义
    ├── function_get_version.lua  # 版本聚合获取策略
    └── handler.lua  # 版本查询外观

E:\openUBMC2\manufacture\src\lualib\ipmi_cmd\
    ├── get_dft_result.lua  # 获取测试结果
    ├── get_test_item_count.lua  # 获取测试项计数
    ├── get_test_item_info.lua  # 获取测试项信息
    ├── import_image_to_gpu.lua  # GPU 图像导入
    ├── read_version_data.lua  # 版本数据读取
    └── start_dft_test.lua  # 启动/停止测试

E:\openUBMC2\manufacture\src\service\
    └── main.lua  # Skynet 服务入口

E:\openUBMC2\manufacture\manufacture\
    ├── manufacture_dft.lua  # 装备包下载执行引擎
    ├── manufacture_manufacture_app.lua  # 装备包裁剪应用入口
    └── ipmi_dft_cmd/  # 装备包侧 IPMI 命令实现

### db_singleton.lua
- `manufacture_db.new(app)` :16
- `manufacture_db:get_db()` :22
- **设计意图**：Singleton 包装的数据库访问模块，从 app 对象提取 db 引用并提供统一访问入口。TestType 配置表通过此单例读写（SetTestType/GetTestType 命令使用），与 `db_singleton` require 路径配合实现全组件共享同一数据库连接。

### factory.lua
- `factory.register_to_factory(class_name, cls)` :12
- `factory.get_obj(class_name)` :16
- `factory.get_obj_cb(class_name, method)` :20
- **设计意图**：轻量级全局对象注册表，解决跨模块互相引用时的循环依赖问题。在 `manufacture_app:ctor()` 中完成 manufacture_service、device_chip_service、external_interface_handler 三个核心服务的注册，后续 IPMI 命令处理函数通过 `factory.get_obj()` 获取服务实例。这是典型的服务定位器（Service Locator）模式，相比构造函数注入更适合 Lua 模块化场景。

### manufacture_app.lua
- `manufacture_app:ctor()` :35
- `manufacture_app:check_dependencies()` :45
- `manufacture_app:init()` :51
- `manufacture_app:register_ipmi_commands()` :59
- `manufacture_app:register_object_callback()` :68
- `manufacture_app:on_reboot_prepare()` :74
- `manufacture_app:on_reboot_cancel()` :78
- `manufacture_app:on_reboot_action()` :82
- `manufacture_app:register_reboot_methods()` :86
- `manufacture_app:main()` :104
- **设计意图**：组件主应用入口，继承自 `app_service` 基类。ctor 中完成三个核心服务的实例化和工厂注册。init 流程依次为：框架初始化 -> 依赖检查 -> 注册 6 个核心 IPMI 命令 -> 注册对象新增回调（分发 DeviceChip 给 device_chip_service）-> 执行 main()。main() 分两个关键任务：(1) 启动后延时 4s 预加载全量版本数据缓存，避免后续 IPMI 读版本超时；(2) 配置内存优化参数（M_ARENA_MAX=1 控制内存池数量，M_TRIM_THRESHOLD=4KB 低阈值回收）并每 10 分钟周期性 trim。依赖检查通过 `mc_admin` 解析 `mds/service.json` 并校验总线运行时是否存在所需接口对象。

### manufacture_service.lua
- `manufacture_service:ctor()` :21
- `manufacture_service:get_type_to_path_list()` :34
- `manufacture_service:get_dftid_to_path_list()` :48
- `manufacture_service:insert_dft_test_path()` :62
- `manufacture_service:get_public_dft(type, HostId)` :97
- `manufacture_service:get_type_total(type, HostId)` :129
- `manufacture_service:check_type_exist(type, HostId)` :156
- `manufacture_service:get_obj_form_type_list_by_count(type, n, HostId)` :174
- `manufacture_service:get_obj_by_dftid(dftid, slot, device_num, HostId)` :197
- `manufacture_service:ac()` :225
- `manufacture_service:power_on()` :237
- `manufacture_service:force_power_off()` :249
- `manufacture_service:get_power_status()` :259
- `manufacture_service:reboot()` :269
- `manufacture_service:clear_cmos()` :280
- `manufacture_service:get_dft_mode()` :290
- `manufacture_service:get_dft_enable()` :300
- **设计意图**：组件核心业务服务，继承自 `manufacture.client`（MDB 自动生成客户端），可直接调用 `client_base:GetManufactureObjects()` 等方法获取 MDS 注册的对象。核心设计在于测试路由表的构建策略：(1) 单主机模式：过滤 obj_list 按 Type 分组建立 type_list，按 DFT-ID 分组建立 dftid_list；(2) 多主机模式（Multihost）：通过 `client_base:GetExtensionObjects()` 获取各 Host 的 SystemId，构建 `type_list[HostId][Type]` 和 `dftid_list[HostId][Id]` 两级索引，同时将未绑定 SystemId 的对象作为公共测试项通过 `get_public_dft()` 共享给所有 Host。路由查询提供两种定位方式：按类型+序号（get_obj_form_type_list_by_count）适用于遍历类操作，按 DFT-ID+Slot+DeviceNum 三元组（get_obj_by_dftid）适用于精确匹配。电源操作部分封装了对 FruCtrl、SystemControl、Bios 三个底层接口的 RPC 调用，包括 AC 掉电、上电、强制下电、重启、清除 CMOS 五种操作。

### main.lua
- `CMD.exit()` :18
- **设计意图**：Skynet 服务入口，流程为：注册 sd_bus 唯一服务 -> 注册自身为 'manufacture' 服务 -> 实例化 manufacture_app -> pcall 动态加载 manufacture_manufacture_app（装备包裁剪模块，加载失败不影响主流程）-> 初始化 -> 进入消息分发循环（只响应 'lua' 类型消息）。CMD.exit 用于优雅退出。`pcall(require, 'manufacture_manufacture_app')` 是实现可选功能动态加载的关键模式 [PATENT:dual-app-dynamic-load]。

### device_chip_service.lua
- `devcie_chip_service.new()` :15
- `devcie_chip_service:on_add_object(class_name, object, position)` :19
- `devcie_chip_service:set_device_chip_by_type_slot(type, slot, data)` :25
- `devcie_chip_service:get_device_chip_by_type_slot(type, slot)` :38
- **设计意图**：管理 DeviceChip MDS 对象的生命周期和读写操作。通过 `on_add_object` 回调监听 MDS 框架新增的 DeviceChip 对象，将其加入内部 `device_chips` 列表。提供按 Type+Slot 的读写访问，其中 DeviceType 0x42/Slot 0 被映射为 VGA 设备（兼容性处理）。写操作修改对象的 Chip 属性，该属性引用了 `bmc.kepler.Accessor` 接口用于硬件访问。

### function_get_version.lua
- `function_get_version.get_version_by_type(fruid, ver_type, ctx)` :447
- `function_get_version.get_all_version(fruid, ctx)` :455
- **设计意图**：版本聚合的策略引擎。定义 16 种版本类型的获取函数表 `get_version`，每种类型对应一个专门函数，负责从正确的数据源获取版本：(1) PCB 版本从 Board.PcbVersion 或 NetworkAdapter.PCBVersion 获取；(2) BMC 主/备版本从 /etc/version.json 读取通用版本号，回退到 Firmware 对象；(3) CPLD 版本从 Board.LogicVersion+LogicUnit 组合格式化，支持多 CPLD（MultiLogicVersion）聚合和多 FPGA 聚合；(4) BIOS 版本按 HostId 匹配 Firmware 对象的 BIOS 固件版本；(5) BMC 可用版本通过 RPC 调用 ManagerVersion 获取发布版本号；(6) VRD 版本通过 Board.DeviceName 匹配 Firmware 对象；(7) 对 DPU（SDI）卡，通过 Component 对象获取 SerialNumber 再匹配 DPUCard 对象获取版本。`get_all_version` 遍历所有版本类型拼接为 `"Key: Value\r\n"` 格式的统一版本字符串。[PATENT:version-aggregator]

### handler.lua
- `handler.new(bus)` :17
- `handler:get_all_version(...)` :21
- `handler:get_version_by_type(...)` :25
- **设计意图**：版本查询的门面模式（Facade）封装。持有 bus 引用，将 `get_all_version` 和 `get_version_by_type` 委托给 `function_get_version` 模块。作为 singleton 注册到工厂，供 IPMI 命令和外部接口调用。

### get_dft_result.lua
- `ipmi_handler.get_test_item_info_by_dftid(req, HostId)` :72
- `ipmi_handler.get_obj_by_req(req, HostId)` :85
- `ipmi_handler.get_test_result(req, ctx)` :98
- **设计意图**：IPMI GetDftResult（SubCmd 0x43）命令实现。核心流程：(1) 通过 `get_obj_by_req` 定位测试对象，优先使用 Tail 中的 slot_id+dev_num 精确匹配，否则按 Type+Command 索引匹配；(2) 对定位到的对象调用 `pcall:GetResult_PACKED` 获取测试结果；(3) 打包为 bitstring 格式（result+dft_id+slot_id+dev_num+item_name+description）返回；(4) 支持分页读取（ReadOffset/ReadLength）和 EndOfList 标记。`END_MASK = 0x80` 位标记标识是否为最后一批数据。

### get_test_item_count.lua
- `ipmi_handler.get_test_item_count(req, ctx)` :20
- **设计意图**：IPMI GetTestItemCount（SubCmd 0x40）命令实现。从工厂获取 manufacture_service，调用 `get_type_total` 返回指定 Type 的测试项数量。请求仅需 Type 参数，响应仅包含 Count，是最简单的 IPMI 命令实现。

### get_test_item_info.lua
- `ipmi_handler.get_test_item_info_by_dftid(req, HostId)` :64
- `ipmi_handler.get_obj_by_req(req, HostId)` :77
- `ipmi_handler.get_test_item_info(req, ctx)` :90
- **设计意图**：IPMI GetTestItemInfo（SubCmd 0x41）命令实现。对象定位逻辑与 get_dft_result 相同。返回数据按是否有 PrompteReady 动态选择格式：(1) 短格式（4 字段）：dft_id+slot_id+dev_num+item_name；(2) 长格式（5 字段）：增加 prompt 字段。打包后的二进制字符串支持分页读取。

### import_image_to_gpu.lua
- `ipmi_handler.import_image_to_gpu(req, ctx)` :23
- **设计意图**：IPMI ImportImageToGpu（SubCmd 0x72）命令实现。安全性关键：先通过 `utils_file.check_real_path_s(path, '/tmp')` 校验路径必须在 /tmp 目录下，防止路径穿越攻击。然后调用 `client:PBmcDfxGPUToolImport` RPC 将指定尺寸和位深的图像导入 GPU 用于 DFx 诊断显示。

### read_version_data.lua
- `ipmi_handler.read_version_data(req, ctx)` :29
- **设计意图**：IPMI ReadVersionData（SubCmd 0x08）命令实现。关键设计：(1) 全量版本读取（VerType=ALL_VERSION 且 FruId=0）时直接返回缓存的 `ipmi_handler.all_version`，同时后台异步刷新缓存；(2) 指定类型版本读取时同步调用 `get_version_by_type`；(3) 支持分页读取，通过 Offset+Length 切片返回，EndOfList 标记指示是否为最后数据。启动时在 `manufacture_app:main()` 中预热全量版本缓存，防止首次 IPMI 调用超时。[PATENT:version-precache]

### start_dft_test.lua
- `ipmi_handler.get_test_item_info_by_long(req, HostId)` :34
- `ipmi_handler.get_obj_by_req(req, HostId)` :59
- `ipmi_handler.start_dft_test(req, ctx)` :71
- `ipmi_handler.start_test_by_dftid(req)` :92
- **设计意图**：IPMI StartDftTest（SubCmd 0x42）命令实现。最复杂的测试命令，Command 字节编码了操作语义：(1) Command>>4 的范围区分定位方式：0x2/0xA 表示按 Index 在 Type 下的第 N 个对象，0xE 表示按 DFT-ID+Slot+DeviceNum 精确匹配；(2) Command 的 bit0 区分启动/停止：1 调用 Start_PACKED，0 调用 Stop_PACKED；(3) 带参数版本（COMMAND_INDEX_WITH_PARAM2/COMMAND_DFTID_WITH_PARAM2）从 Tail 中解析 param 附加到对象上。响应返回 PrompteFinish 提示信息。

### manufacture_dft.lua
- `manufacture_dft:enter_fs_st(package_name)` :219
- **设计意图**：装备包 FT/ST 模式入网引擎。当 DftCfgMgmt 对象配置了 DftPackageFilename 后触发。执行流程：(1) 扩容 /tmp 为 480M tmpfs；(2) 清理 iptables 规则；(3) 获取网络接口信息和 DHCP IP（若非 DHCP 则启动 udhcpc）；(4) 通过 curl 从 TFTP 服务器（192.168.9.10）下载装备脚本(.bin→.sh)；(5) 校验文件 > 0 字节后 chmod 并 bash 执行；(6) 失败时恢复网络设置。使用 `skynet.fork` 异步执行避免阻塞主进程。[PATENT:dft-bootstrap-engine]

### manufacture_manufacture_app.lua
- `manufacture_app.new(app)` :28
- `manufacture_app:register_ipmi()` :32
- `manufacture_app:on_add_object(class_name, object, position)` :45
- `manufacture_app:init()` :52
- **设计意图**：装备包裁剪功能的应用入口，通过 `pcall(require)` 动态加载。注册 10 个额外的 IPMI 命令（GetProcessTime/SetChipInfo/GetChipInfo/SetTestCount/GetTestCount/ClearCmos/SetTestType/GetTestType/SetDdrTestConfiguration/GetDdrTestResult）。监听 DftCfgMgmt 对象新增事件触发装备包下载。如果 manufacture_manufacture_app.lua 文件不存在或加载失败不影响主流程。[PATENT:dual-app-dynamic-load]

## 4. 数据流

### 4.1 测试命令处理流程

```
装备工具
  │
  ▼
IPMI (OEM NetFn 0x30, Cmd 0x90)
  │
  ▼
manufacture_app:register_ipmi_commands()
  │ 根据 SubCmd 路由
  ├──[SubCmd 0x40]──► get_test_item_count.get_test_item_count()
  ├──[SubCmd 0x41]──► get_test_item_info.get_test_item_info()
  ├──[SubCmd 0x42]──► start_dft_test.start_dft_test()
  ├──[SubCmd 0x43]──► get_dft_result.get_test_result()
  ├──[SubCmd 0x08]──► read_version_data.read_version_data()
  └──[SubCmd 0x72]──► import_image_to_gpu.import_image_to_gpu()
  │
  ▼
factory.get_obj("manufacture_service")
  │
  ▼
manufacture_service 路由表查询
  │  ┌─ type_list[Type] → path → obj  (按类型)
  │  └─ dftid_list[Id] → list → obj (按 DFT-ID+Slot+DeviceNum)
  │
  ▼
obj.pcall:Start_PACKED / Stop_PACKED / GetResult_PACKED(context.new())
  │
  ▼
MDS 框架 → 实际硬件/驱动
```

### 4.2 版本数据聚合与缓存流程

```
manufacture_app:main()
  │ 启动后延时 4s
  ▼
ipmi_read_version_data.read_version_data({FruId=0, VerType=0xFF, ...})
  │
  ▼
factory.get_obj("external_interface_handler")
  │
  ▼
function_get_version.get_all_version(fruid, ctx)
  │
  │  遍历 get_version 函数表 (16 种版本类型)
  │
  ├──► get_pcb_version      → Board.PcbVersion / NetworkAdapter.PCBVersion
  ├──► get_bmc_main_version → /etc/version.json (JSON) / Firmware.ActiveBMC
  ├──► get_cpld_version     → Board.LogicVersion + LogicUnit + MultiLogicVersion
  │                            (格式: "(U{Unit}){Version};...")
  ├──► get_fpga_version     → Board.MultiLogicVersion → FPGA
  ├──► get_bios_version     → Firmware.Bios{hostid} / CpuBoard.BIOSVersion
  ├──► get_uboot_version    → Firmware.ActiveUboot (格式: "Ver(ReleaseDate)")
  ├──► get_vrd_version      → Firmware.VRD_BCU / Firmware.NPUVrd (按 Board.DeviceName 匹配)
  ├──► get_bmc_available_version → ManagerVersion RPC 调用
  ├──► get_sr_version       → Firmware.SR_PSR / Board.SRVersion / DPUCard
  ├──► get_mcu_version      → Board.MCUVersion / DPUCard
  ├──► get_copro_version    → Firmware.CoprocessorFirmware
  │   ...
  │
  ▼
ipmi_handler.all_version = "PcbVersion: xxx\r\nMainPMEVer: yyy\r\n..."
  │
  ▼
后续 IPMI ReadVersionData (ALL_VERSION) 直接返回缓存
  │
  ▼
skynet.fork 异步刷新缓存（后台更新）
```

### 4.3 装备包下载执行流程

```
MDS DftCfgMgmt 对象上电
  │
  ▼
manufacture_manufacture_app:on_add_object()
  │ DftPackageFilename 非空
  ▼
manufacture_dft:enter_fs_st(package_name)
  │ skynet.fork 异步
  ▼
dft_change_tmp_capbility()
  │ mount -t tmpfs -o size=480M /tmp
  ▼
dft_delete_iptables()
  │ iptables -F -t filter
  ▼
get_network_obj()
  │ 等待 EthName 和 IpMode 就绪（轮询 200ms）
  ▼
start_dhcp_client()
  │ 静态 IP 时启动 udhcpc
  ▼
process_file(package_name)
  │
  ├──► TFTP 下载: curl tftp://192.168.9.10/{package} → /tmp/{name}.sh
  │    重试 3 次，失败时重新清理 iptables
  │
  ├──► 校验文件长度 > 0
  │
  └──► chmod 0500 + bash 执行
       │
       ▼
失败 → reset_network() 恢复静态 IP
成功 → 装备脚本接管系统
```

### 4.4 对象注册与分发

```
MDS 框架 (sd_bus)
  │ on_add_object 事件
  ▼
manufacture_app:register_object_callback()
  │
  ▼
device_chip_service:on_add_object(class_name, object, position)
  │ 仅处理 class_name == 'DeviceChip'
  ▼
self.device_chips[] ← object

同时:
  │
  ▼
manufacture_manufacture_app:on_add_object(class_name, object, position)
  │ 仅处理 class_name == 'DftCfgMgmt'
  ▼
manufacture_dft:enter_fs_st(object.DftPackageFilename)
```

## 5. 依赖关系

```
manufacture 组件依赖:
  ← cjson                      (JSON 解析，读取 /etc/version.json)
  ← manufacture.client         (MDS 自动生成客户端，提供 GetManufactureObjects 等方法)
  ← manufacture.ipmi.ipmi      (IPMI 消息定义)
  ← manufacture.ipmi.cmds.*    (各 IPMI 命令的请求/响应结构体生成代码)
  ← mc.logging, mc.class, mc.singleton, mc.context, mc.mdb, mc.bitstring
  ← mc.mdb.object_manage       (MDS 对象生命周期事件注册)
  ← mc.mdb.micro_component.reboot (平滑重启回调注册)
  ← mc.mc_admin                (依赖检查解析 mds/service.json)
  ← skynet                     (Actor 并发框架)
  ← utils.core, utils.file     (系统工具函数)
  ← lcurl                      (TFTP/HTTP 下载客户端)
  ← ipmi                       (IPMI 框架核心)

manufacture 被以下组件消费:
  → 装备测试脚本 (通过 IPMI OEM 命令读取版本、管理测试项、控制电源)
  → 工厂自动化产测工具 (通过 IPMI OEM 命令执行全流程 DFT 测试)
  → GPU DFx 诊断工具 (通过 ImportImageToGpu 导入图像数据)
  → 其他 BMC 组件 (通过 factory 获取 manufacture_service 进行电源控制)
```

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| DeviceChip.Chip | None | U8 | 设备芯片类型值，引用 bmc.kepler.Accessor 接口用于硬件访问，支持 SetChipInfo/GetChipInfo 读写 |
| DeviceChip.DeviceType | None | U8 | 设备类型标识，与 Slot 组成定位键。Type=0x42/Slot=0 特指 VGA 设备 |
| DeviceChip.Slot | None | U8 | 设备槽位号，与 DeviceType 组合唯一标识一个设备芯片 |
| TestType.Id | None | String | 测试类型主键，取值 "bios_mem_aging_test" 或 "manufacture_test"，存储在 t_test_type 持久化表中 |
| TestType.TestFlag | None | U8 | 测试启用标志，0=关闭/1=开启，通过 SetTestType/GetTestType 读写 |
| TestType.TestType | None | U8 | 测试类型参数，与 TestFlag 配合控制测试行为 |
| DftCfgMgmt.DftPackageFilename | "" | String | 装备包文件名，非空时触发 TFTP 下载和装备脚本执行。文件名命名规则：{name}.bin，下载后转换为 {name}.sh |
| t_test_type (持久化表) | - | ResetPer | TestType 对象的持久化存储表，ResetPer 策略表示每次复位重置 |
| /etc/version.json | - | JSON 文件 | BMC 通用版本号 JSON 文件，Version 字段提供 BMC 主/备版本号 |
| TFTP 服务器地址 | "192.168.9.10" | 硬编码常量 | TFTP_DL_SERVER_IP，装备脚本下载服务器 |
| /tmp 扩容大小 | "480M" | 硬编码常量 | 装备执行期间 /tmp 分区 tmpfs 扩容大小 |
| M_ARENA_MAX | 1 | 运行时配置 | 进程堆内存池最大数量，限制为 1 减少内存碎片 |
| M_TRIM_THRESHOLD | 4096 | 运行时配置 | 自动回收堆顶空闲内存给内核的阈值（字节），低阈值加速内存归还 |
| 内存 Trim 周期 | 10 分钟 | 运行时配置 | 周期性 malloc_trim(0) 的执行间隔 |

## 7. 已实现创新点

1. **[PATENT:dft-route-table] DFT 测试路由表两级索引**：manufacture_service 在获取 Manufacture 对象后，自动构建 Type→path 列表和 DFT-ID→path 列表两级哈希索引。单主机模式使用扁平索引，多主机模式扩展为 `list[HostId][Type/Id]` 两级键，并将未绑定 Host 的公共测试项自动复制到所有 Host。支持 O(1) 按类型定位和 O(n) 按 DFT-ID+Slot+DeviceNum 三元组精确定位两种查询策略，避免每次 IPMI 请求都全量遍历 MDS 对象。

2. **[PATENT:dual-app-dynamic-load] 双应用动态加载架构**：将组件拆分为核心应用（manufacture_app）和装备包裁剪应用（manufacture_manufacture_app）两层。核心层始终加载，装备包层通过 `pcall(require, 'manufacture_manufacture_app')` 动态加载，加载失败不影响核心功能。结合 `on_add_object` 回调监听 DftCfgMgmt 对象实现装备功能的声明式配置驱动。这种架构支持按部署场景裁剪组件：不带装备包的文件系统只需移除 manufacture_manufacture_app.lua 及相关 IPMI 命令实现文件，无需修改代码。

3. **[PATENT:version-aggregator] 多源版本聚合引擎**：function_get_version 定义了 16 种版本类型的策略函数表（get_version），每种类型独立实现数据源选择逻辑。版本获取路径覆盖 Board 属性（PCB/CPLD/MCU/SR/PSIP）、Firmware 对象（BMC/Uboot/BIOS/VRD/Coprocessor）、NetworkAdapter（PCB/CPLD fallback）、DPUCard（SDI 卡 CPLD/SR/MCU）、RPC 远程调用（BMC 可用版本）、本地文件（BMC 通用版本 JSON）共 6 种数据源。多 CPLD 和多 FPGA 场景使用 MultiLogicVersion+MultiLogicUnit 表聚合格式化为 `"(U{Unit}){Version};..."` 的统一表示。

4. **[PATENT:version-precache] 版本预缓存与异步刷新**：ReadVersionData 的全量版本读取采用缓存优先策略。启动时在 manufacture_app:main() 中延时 4 秒调用读全量版本预热 `ipmi_handler.all_version`，后续 IPMI 全量版本请求直接返回缓存避免超时。同时通过 `skynet.fork` 异步刷新缓存，确保版本数据不会因长时间不请求而过时。分页读取时使用 bitmask（`END_MASK=0x80`）标记是否为最后数据块。

5. **[PATENT:factory-global-registry] 工厂模式全局服务注册表**：利用 Lua 的 table 动态特性实现零依赖的服务定位器，避免模块间循环 require。各 IPMI 命令处理器通过 `factory.get_obj("manufacture_service")` 获取服务实例而非直接 require，使得 manufacture_service 可以依赖任何模块而不会形成循环引用。注册表支持直接获取对象（get_obj）和获取方法引用（get_obj_cb）两种模式。

6. **[PATENT:force-power-cycle] 异步强制上下电循环测试**：test_count.lua 实现了带状态机的长耗时强制上下电循环测试。通过 `skynet.fork` 启动异步任务，内部维护 `force_power_cycle_status` 状态机（0x00=完成/0x80=测试中），防止重复发起。支持可配置的 PowerOnInterval 和 PowerOffInterval（分钟级），轮询等待电源状态变化（每 10 秒检查一次），超时自动退出并记录失败日志。测试进度实时更新 `force_power_cycle_cnt` 供 GetTestCount 查询。

7. **[PATENT:dft-bootstrap-engine] 装备包自举下载引擎**：manufacture_dft 实现了完整的 FT/ST 模式自动化入网流程。从 tmpfs 挂载扩容开始，经过 iptables 清理、DHCP 网络配置、curl TFTP 下载（带 3 次重试和 iptables 重清理）、文件校验、chmod 权限设置、bash 执行，共 7 步异步流水线。失败时自动恢复静态 IP 网络配置。这使 BMC 可以在无外部管控的情况下自主进入装备测试状态。

8. **[PATENT:memory-optimization] 内存碎片主动管理**：在 manufacture_app:main() 中配置了针对装备测试场景的内存优化策略：(1) M_ARENA_MAX=1 限制 glibc 内存池为单 arena，避免多线程场景下内存碎片化；(2) M_TRIM_THRESHOLD=4KB 设置极低阈值，使 glibc 积极归还堆顶空闲内存给内核；(3) 每 10 分钟周期性调用 malloc_trim(0) 强制回收。这套策略特别适合装备测试场景中 BMC 内存有限且测试任务内存波动大的特点。

## 8. 设计局限与改进方向

1. **路由表线性查找开销**：`get_obj_by_dftid` 在多 Host 场景下对 `dftid_list[HostId][dftid]` 列表做线性遍历匹配 Slot+DeviceNum，当同一 DFT-ID 下对象数量较多时查询效率降低。改进方向：将 list 改为以 `slot:device_num` 为键的二级哈希表（如 `dftid_list[HostId][dftid]["slot:devnum"]`），实现 O(1) 精确匹配。

2. **硬编码常量分散**：TFTP 服务器 IP（192.168.9.10）、/tmp 扩容大小（480M）、DHCP 超时重试次数（3 次）、版本文件路径（/etc/version.json）等配置均硬编码在源码中。改进方向：统一抽取到 MDS 配置模型或独立配置文件，实现部署时可调参数。

3. **双应用层架构认知负担**：核心 IPMI 命令在 `src/lualib/ipmi_cmd/`，装备包侧 IPMI 命令在 `manufacture/ipmi_dft_cmd/`，两套代码路径和不同的 app 入口增加了维护复杂度。改进方向：统一到单一应用入口，通过功能开关（feature flag）按部署配置决定注册哪些 IPMI 命令。

4. **不安全系统调用**：manufacture_dft.lua 中大量使用 `os.execute()` 执行 mount/iptables/bash 等系统命令，存在命令注入风险和错误处理不完善的问题。改进方向：对 mount/iptables 等操作封装为安全的 C 库函数调用；对装备脚本执行使用 `posix_spawn` 等更安全的进程创建方式。

5. **版本获取策略耦合度高**：function_get_version.lua 中每种版本获取函数都硬编码了对象类型（Board/NetworkAdapter/Firmware）和属性名，新增硬件版本类型需要修改此文件并定义新的获取函数。改进方向：将版本类型→数据源映射配置化（如通过 MDS 模型或 JSON 配置文件声明），使新增版本类型不需要修改 Lua 代码。

6. **缺少测试覆盖**：组件目录下虽有 `test/` 目录但无实际测试用例代码，IPMI 命令处理函数的错误路径和边界条件（如空列表、无效 Type、HostId 越界等）缺少自动化验证。改进方向：为 manufacture_service 的路由表构建和 IPMI 命令处理器增加单元测试，使用 mock MDB 客户端模拟对象注册。

7. **DeviceChip 硬编码兼容映射**：`component_type == 0x42 and component_slot == 0` 的 VGA 设备特殊处理分散在 set_chip_info.lua 和 get_chip_info.lua 两处，且映射逻辑硬编码。改进方向：将兼容映射表配置化，或由 DeviceChip 对象自身携带映射属性。

8. **装备脚本下载缺乏安全校验**：装备脚本通过 TFTP（明文传输）下载后直接以 root 权限执行，仅校验文件长度 > 0，未做签名验证或哈希校验。改进方向：增加装备脚本的签名验证机制（如 GPG 签名或 HMAC），确保脚本来源可信。
