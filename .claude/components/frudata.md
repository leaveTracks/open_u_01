---
component: frudata
layer: mds_framework
category: FRU数据管理
deps: [cjson, errno.h, frudata.client, frudata.errors, frudata.h, frudata.ipmi.ipmi, frudata.ipmi.ipmi_message, frudata.json_types.BlockIO, frudata.service, frudata_intf]
consumed_by: [bcal, rackmount, manufacture, ipmi_mgmt, devmon, chassis, power_mgmt, event_mgmt, bios, lcd_console, fructrl]
primary_lang: [lua]
---

# frudata -- BMC FRU电子标签数据管理与健康状态监控组件

## 1. 职责概述

frudata 组件负责 BMC 系统中 FRU (Field Replaceable Unit) 电子标签数据的全生命周期管理。核心职责包括：

- **FRU 电子标签读写**：通过 IPMI 标准命令或 D-Bus/MDB 接口读写 FRU EEPROM 中的 Chassis、Board、Product、System 四域电子标签数据，遵循 IPMI Platform Management FRU Information Storage Definition 规范。
- **多存储后端适配**：支持 8 种存储类型（TianChi、EepromV2、EepromStandard、File、MCU、CustomOffsetEeprom、ROStdEeprom、非标准），通过策略模式统一接口，根据配置动态选择对应的读写后端。
- **FRU 对象生命周期管理**：监听 `Fru`、`FruData`、`Component`、`DftEeprom` 等 MDS 对象的增删事件，自动分配/回收 FRU ID、初始化电子标签数据、发出 D-Bus 信号。
- **组件健康状态聚合**：收集同一 FRU 下所有 Component 的健康状态，采用取最差值算法聚合到 FRU 级别 Health 属性。
- **序列号替换检测**：通过数据库持久化的 PreviousSN 对比当前 SerialNumber，检测硬件替换事件并更新 ReplaceFlag。
- **出厂配置定制化**：支持 configuration 和 custom 两种模式的电子标签字段定制导入/导出/校验，覆盖序列号、资产标签、厂商名、板卡名称等 20+ 定制项。
- **数据持久化**：非标准电子标签数据通过 SQLite 数据库做断电持久化，启动时回写至 D-Bus 资源树。
- **IPMI 命令注册**：注册 25+ 个 IPMI OEM 命令，包括读写电子标签、获取设备信息、FRU 控制、位置信息查询等。
- **日志收集(dump)**：提供按 FRU ID 排序的全量 FRU 信息 dump 接口，输出至 fruinfo.txt。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| Overview | 提供 | MDB/D-Bus | FruData 资源接口，提供 Health 健康状态属性 |
| Chassis | 提供 | MDB/D-Bus | FruData 资源接口，机箱域信息（Type、PartNumber、SerialNumber） |
| Board | 提供 | MDB/D-Bus | FruData 资源接口，板卡域信息（MfgDate、Manufacturer、SerialNumber 等） |
| Product | 提供 | MDB/D-Bus | FruData 资源接口，产品域信息（Name、Version、SerialNumber 等） |
| System | 提供 | MDB/D-Bus | FruData 资源接口，系统域信息（fruid=0 独有） |
| Frudata | 提供 | MDB/D-Bus | FruData 资源接口，提供 Update、SetSysProductName、SetProductAssetTag 等 RPC 方法 |
| Component | 提供 | MDB/D-Bus | Component 资源接口，提供 UpdateHealth 方法 |
| Components | 提供 | MDB/D-Bus | Components 资源接口，提供 GetComponentTypes 方法 |
| Frus | 提供 | MDB/D-Bus | Frus 资源接口，按 System 分组管理，发送 FruAdded/FruRemoved 信号 |
| Fru | 提供 | MDB/D-Bus | Fru 资源接口，FruId、FruName、Health 等属性 |
| Manufacture | 提供 | MDB/D-Bus | DftEeprom 资源接口，出厂默认电子标签配置 |
| Extension | 提供 | MDB/D-Bus | DftEeprom 资源接口（扩展） |
| Manufacture | 提供 | MDB/D-Bus | DftEepromWp 资源接口，带写保护的出厂默认配置 |
| Extension | 提供 | MDB/D-Bus | DftEepromWp 资源接口（扩展） |
| FruDatas | 提供 | MDB/D-Bus | FruDatas 资源接口，提供 GetFruDataList 方法获取全量 FRU 数据列表 |
| common | 导出 | Lua Module | 公共常量与工具函数：FRU 域/字段映射表、组件类型表、校验函数等 |
| cfrudata | 导出 | Lua Module | frudata 应用主类，继承自 frudata.service 基类，负责初始化、对象生命周期回调、信号注册 |
| config_manage | 导出 | Lua Module | 出厂配置定制化管理：导入、导出、校验电子标签定制项 |
| frudata_service | 导出 | Lua Module | FRU 数据服务层：存储后端工厂、E2P 读写调度、健康状态更新、FRU 数据列表查询 |
| dump | 导出 | Lua Module | 日志收集：按 FRU ID 排序输出所有 FRU 电子标签信息到文件 |
| fru_ipmi | 导出 | Lua Module | IPMI 命令处理函数集：读写电子标签、获取设备信息、FRU 控制、位置查询等 |
| fru_id_mgmt | 导出 | Lua Module | FRU ID 管理：基于槽位位置的自动分配/回收、持久化、防冲突 |
| singleton(fru_persistence) | 导出 | Lua Module | 非标电子标签断电持久化：属性名/值 JSON 序列化存储至 SQLite |
| singleton(fru_singleton) | 导出 | Lua Module | FRU 全局状态单例：BMC 版本缓存、槽位号、FRU UID 映射、更新状态跟踪 |
| function_table | 导出 | Lua Module | FRU 对象查询工具集：按 FruId、名称查找 Fru/FruData/Component 对象 |
| ipmi | 导出 | Lua Module | IPMI 命令注册器：将 fru_ipmi 中的处理函数绑定到 IPMI 命令号 |
| sn_replace | 导出 | Lua Module | 序列号替换检测：监听 SerialNumber 属性变化，对比 PreviousSN 判断替换事件 |
| frudata_object | 导出 | Lua Module | 自定义偏移 EEPROM 存储后端：支持非标准 FruOffset 的 EEPROM 读写 |
| frudata_object | 导出 | Lua Module | EepromV2 存储后端：支持电子标签备份域与 FRU 域分离存储 |
| frudata_object | 导出 | Lua Module | 文件存储后端：将 FRU 数据以文件形式持久化到文件系统 |
| frudata_object | 导出 | Lua Module | MCU 透传存储后端：FRU 数据由 MCU 管理，BMC 仅做数据转发 |
| frudata_object | 导出 | Lua Module | 非标准电子标签存储后端：默认兜底策略，数据存储在独立存储区域 |
| frudata_object | 导出 | Lua Module | 只读标准 EEPROM 存储后端：仅支持读取，不支持 IPMI 写入 |
| frudata_object | 导出 | Lua Module | 天池(TianChi)规范 EEPROM 存储后端：遵循天池 EEPROM 布局规范 |
| manage | 导出 | Lua Module | 存储后端通用管理逻辑：E2P 读写、FRU/SYS 数据更新到 D-Bus、写保护控制、MfgDate 扩展域处理 |

## 3. 内部模块

E:\openUBMC2\frudata\src\lualib/
    ├── common.lua  # [lua] FRU 域/字段常量定义、字节校验、类型映射表（200+ 组件类型）、Chassis 类型表。为所有模块提供统一的 FRU 数据字典和校验规则。
    ├── frudata_app.lua  # [lua] 应用主类，继承 frudata.service 基类。负责组件初始化、MDS 对象增删回调分发、RPC 方法注册、信号绑定、GC 定时任务、数据库 WAL 模式切换。
    ├── frudata_customize.lua  # [lua] 出厂配置定制引擎。支持 20+ 定制项的导入/导出/校验，包括 configuration 和 custom 两种模式，带 flag 开关控制的定制项有独立的 on/off 逻辑。
    ├── frudata_service.lua  # [lua] FRU 数据服务核心。包含存储后端工厂（7种→new_frudata）、E2P 初始化重试（最多10次，间隔10s）、FRU/Component 健康状态聚合、FRU 列表去重查询。
    ├── fru_dump.lua  # [lua] 一键收集所有 FRU 电子标签数据，按 FruId 排序后输出格式化文本文件，支持 Chassis/Board/Product/System 四域信息。
    ├── fru_ipmi.lua  # [lua] 25+ IPMI 命令处理函数。涵盖读写电子标签、FRU 控制、设备在位/健康/BoardID/位置/唯一标识查询、PICMG 属性、出厂定制等。
    ├── fru_management.lua  # [lua] FRU ID 分配器。基于槽位位置(Position)分配 1-63 的 FRU ID，首次分配优先复用历史记录，支持释放回收，PCB 版本自动计算（PcbId→字母）。
    ├── fru_persistence.lua  # [lua] 非标 FRU 数据持久化单例。属性名/值 JSON 编码存储至 PersistentInformation 表，支持断电恢复回写（sync_db2dbus），以及掉电配置存储（PersistPoweroff 表）。
    ├── fru_singleton.lua  # [lua] FRU 全局状态单例。缓存 BMC 版本号（懒加载）、槽位号（从 NodeLocation 信号获取）、FRU UID 映射、更新状态计数器、MCU 标记等。
    ├── function_get_fru_info.lua  # [lua] FRU 对象查询工具。按 FruId 查 Fru/FruData/Component 对象，按名称查 Component 列表，以及 IPMI GetComponentInfo 命令的信息获取函数表。
    ├── ipmi_register.lua  # [lua] IPMI 命令注册器。分三类注册：frudata IPMI（读写电子标签等11个）、fru IPMI（控制/查询等4个）、device info（设备信息等11个）。
    └── sn_replace.lua  # [lua] 序列号替换检测器。监听 Component.SerialNumber 属性变化，对比数据库中的 PreviousSN，不一致时置 ReplaceFlag=1 并更新 PreviousSN 记录。

E:\openUBMC2\frudata\src\lualib-src/
    └── l_frudata_intf.c  # [c/cpp] Lua-C 桥接层。封装 frudata.h 的 C 接口为 Lua 可调用函数，负责 FRU 文件解析、电子标签编解码、EEPROM 底层读写等性能敏感操作。

E:\openUBMC2\frudata\src\lualib\frudata_object/
    ├── frudata_custom_offset_eeprom.lua  # [lua] 自定义偏移 EEPROM 后端。支持通过 FruOffset/SystemOffset 配置非标准 EEPROM 布局的存储设备。
    ├── frudata_eepromv2.lua  # [lua] EepromV2 后端。EEPROM 分为标准 FRU 区和电子标签备份区，支持双区同步（elabel_info 区 + extend_info 区），读取时自动校验并修复 FRU 头。
    ├── frudata_file.lua  # [lua] 文件存储后端。将 FRU 数据以二进制文件形式存储在文件系统（StorageLoc 路径），自动创建目录/文件并设置安全权限(0600/0700)，不支持 System 域。
    ├── frudata_mcu.lua  # [lua] MCU 透传后端。FRU 数据物理存储由 MCU 管理，BMC 仅负责命令转发，MCU 对部分字段（MfgDate、BoardProductName、BoardSerialNumber）有写入限制。
    ├── frudata_non_standard.lua  # [lua] 非标准电子标签后端。默认兜底策略，初始化时写入默认厂商名和 MfgDate，通过 frudata_intf C 层接口直接操作，数据不入 EEPROM 标准区。
    ├── frudata_readonly_standard_eeprom.lua  # [lua] 只读标准 EEPROM 后端。仅支持读取 FRU 数据，IPMI 写入命令返回 CompletionCode 0x80 (Parameter Not Supported)。
    ├── frudata_tianchi.lua  # [lua] 天池规范 EEPROM 后端。从 EEPROM 头解析 FruOffset 和 UID，支持 uid 字段读取与回写，遵循天池 E2P 布局规范。
    └── manage.lua  # [lua] 存储后端通用管理模块。E2P 头解析与修复、FRU/SYS 数据更新到 D-Bus、写保护开关控制、MfgDate 特殊处理（Manufactured 扩展域时间戳转换）、BMC 版本回写重试（最多20次，间隔1s）。

E:\openUBMC2\frudata\src\service/
    └── main.lua  # [lua] 服务入口。启动 skynet 服务，注册 'frudata' 服务名，实例化 frudata_app 和 frudata_manufacture_app，处理 exit 命令。


### common.lua
设计意图：作为全组件的"数据字典"模块，定义 FRU 规范的常量映射表。包括 ChassisType 枚举（34种）、组件类型映射表（196种，覆盖从 CPU 到 CLU 的完整设备树）、FRU 域/字段坐标映射（{Area, Field} -> PropertyName）、以及 EEPROM 布局常量（偏移量、数据长度）。同时提供字节校验 validate_byte（过滤特殊字符）、MfgDate 时间戳转换 string_to_char、system_id 路径解析等工具函数。设计上将所有"魔法数字"集中管理，方便跨模块引用和维护。

### frudata_app.lua
设计意图：frudata 应用的"编排器"。作为应用主类，负责整个组件的初始化流程编排：依赖检查（service.json）、数据库 WAL 模式切换（非 QEMU 环境）、对象增删回调注册（Fru/FruData/Component/DftEeprom/DftEepromWp/DftVersion 六种类型）、出厂配置备份/恢复/导入/导出/校验回调绑定、RPC 方法注册（5个方法）、IPMI 命令注册、信号绑定（4个信号：write_fru_data/write_system_data/clear_elabel_data/update_elabel）、GC 定时器（60s后首次触发，之后每30s一次）。将分散的功能模块协调成一个完整的服务。

### frudata_customize.lua
设计意图：出厂配置定制化引擎。支持两大类定制：configuration（标准 FRU 属性直接导入）和 custom（通过 flag 开关控制的复杂定制逻辑，如 Custom_SerialNUM 通过 BMCSet_CustomSerialNUM flag 控制是否覆盖系统序列号）。每个定制项独立封装 import_func/verify_func/rpc_name，通过查表分发。验证逻辑分类处理：skip_verify（不校验的 flag 项）、custom_verify（直接比对属性值）、custom_verify_extend（扩展域按分号分割后比对子集）、custom_verify_with_flag（根据 flag 项决定是否校验）。定制结束后等待所有 FRU 的 update_status 归零才返回，保证 EEPROM 写入完成。

### frudata_service.lua
设计意图：FRU 数据服务的"中枢"。new_frudata 是存储后端工厂函数，根据 StorageType 查表创建对应的后端对象（TianChi/EepromV2/File/MCU/EepromStandard/CustomOffsetEeprom/ROStdEeprom/非标准）。add_object 初始化 fruinfo_manage 元数据后，通过 skynet.fork 异步执行 EEPROM 初始化读取（最多重试 10 次，每次间隔 10s），成功后更新 Health=0 并发出 update_elabel_sig 信号触发 D-Bus 更新。update_component_health 收集 FRU 下所有 Component 的健康状态，取最差值聚合到 Fru.Health。get_frudata_list 通过 FruId 去重（同一 FRU ID 可能对应多个 FruData 对象）后返回全量列表。

### fru_dump.lua
设计意图：日志收集接口。实现 intf_debug.on_dump 回调，按 FruId 升序遍历所有 Fru 对象，格式化输出 Chassis/Board/Product/System 四域字段到文本文件，扩展域中分号分隔的内容换行缩进展示。每次输出间隔 30 个 skynet 时钟周期以优化 CPU 占用。

### fru_ipmi.lua
设计意图：IPMI 命令处理器的"业务逻辑层"。统一处理 IPMI CompletionCode 错误码到异常的映射（ipmi_result_deal），提供带内命令的 HostId 校验（ipmi_check_host_id），处理 MCU 存储的设备字段写入限制，以及 ChassisType 越界检查。WriteElabelData 完成后根据 Area 区分发出 write_fru_data_sig 或 write_system_data_sig 信号。ipmi_write_frudata 采用 2s 防抖定时器避免频繁 EEPROM 写入。

### fru_management.lua
设计意图：FRU ID 的"资源分配器"。通过 skynet.queue 实现线程安全的 FRU ID 分配。引入 previous_position_fru_id_mapping 机制，设备重新插入同一物理槽位时优先复用之前的 FRU ID，避免 ID 漂移。FRU ID 范围为 1-63（由 FRU_ID_MAX_AUTO_ALLOC 定义），超过范围或 ID=0 的由配置直接指定，不走自动分配。PcbId 到 PcbVersion 的转换规则支持 1-26 和 33-58 两段分别映射到字母 A-Z。

### fru_persistence.lua
设计意图：非标准电子标签的数据持久化层。非标准 FRU 的数据不存储在 EEPROM 标准区，需要额外的持久化机制防止断电丢失。采用 SQLite PersistentInformation 表存储，属性名和值以 JSON 数组格式编码以节省空间。同时提供 PersistPoweroff 表的掉电配置存储接口，用于保存 ProductExtraFormat 等跨重启配置项。

### fru_singleton.lua
设计意图：FRU 模块的"全局状态容器"。作为单例维护跨模块共享的状态数据：BMC 版本号（首次通过 ForeachFirmwareInfoObjects 遍历获取 ActiveBMC 的 Version）、节点槽位号（监听 NodeLocation 信号动态更新）、FRU UID 映射表（从 EEPROM 唯一标识区读取）、更新状态计数器（大于 0 表示 EEPROM 正在写入）、MCU FRU 标记（标识哪些 FRU 的数据由 MCU 管理）。

### function_get_fru_info.lua
设计意图：FRU 对象"查询适配层"。封装 class_mgnt 的对象查找逻辑，提供按 FruId/Name 查找 Fru/FruData/Component 对象的统一接口。同时实现 IPMI GetComponentInfo 命令的信息类型分发表（get 表），根据 InfoType（Present/ProductId/BoardId/PcbId/Name/ComponentType/BomId/SlotId/UniqueId）返回对应的 FRU 属性值。

### ipmi_register.lua
设计意图：IPMI 命令的"注册编排器"。将 25+ 个 IPMI 命令按功能域分为三组注册：frudata IPMI（11个读写/管理命令）、fru IPMI（4个控制/查询命令）、device info（11个设备信息查询命令）。通过闭包将 non_standard/read_only_standard/frudata_service 等上下文参数注入到处理函数中。

### sn_replace.lua
设计意图：硬件替换事件的"检测器"。通过监听 Component 对象的 SerialNumber 属性变更事件，与数据库中持久化的 PreviousSN 对比判断是否发生硬件替换。特殊处理了硬盘/内存等在 OS 下电时 SN 变为 'N/A' 或 '' 的场景（此时不触发替换事件，保留原始 PreviousSN）。替换发生时置 ReplaceFlag=1 并通过 skynet.sleep(0) 让出协程确保事件上报。

### main.lua
设计意图：服务入口。按 skynet 服务框架规范启动，先启动 sd_bus 服务，再注册 'frudata' 服务名，实例化 frudata_app 和 frudata_manufacture_app（出厂制造应用），通过 skynet.dispatch 处理 'lua' 类型消息（目前仅支持 exit 命令）。

### frudata_custom_offset_eeprom.lua
设计意图：支持非标准 EEPROM 物理偏移的存储后端。通过 FruOffset 配置项指定 FRU 数据在 EEPROM 中的起始地址，适用于不同硬件平台的 EEPROM 布局差异。

### frudata_eepromv2.lua
设计意图：EepromV2 规范的存储后端。该规范将 EEPROM 分为标准 FRU 区和电子标签备份区（info_block + multi_area + extend_info_block），写入 FRU 数据时需要同时更新备份区。初始化时自动检测备份区是否需要同步到标准区（ret == 2）。通过 elabel_read_from_eeprom 先读取三块备份区数据，再由 elabel_init 判断一致性。

### frudata_file.lua
设计意图：文件存储后端。适用于没有物理 EEPROM 的虚拟化或仿真场景。FRU 数据存储在文件系统中（路径由 StorageLoc 指定），自动创建目录（权限 0700）和文件（权限 0600），初始化时文件不存在则创建 2048+128 字节的零填充文件。写入时保留前 128 字节的文件头。

### frudata_mcu.lua
设计意图：MCU 透传存储后端。FRU 物理存储由 MCU（微控制器）管理，BMC 通过 IPMI/I2C 与 MCU 通信。MCU 对 MfgDate、BoardProductName、BoardSerialNumber 三个字段的 IPMI 直写有限制（通过 support_mcu 函数返回 false 拒绝），需要通过 MCU 协议写入。

### frudata_non_standard.lua
设计意图：非标准电子标签的默认兜底策略。当 StorageType 不匹配任何已知类型时使用。初始化时写入默认 ManufacturerName/BoardManufacturer（'Huawei'）和 MfgDate（'1996/01/01'）。首次初始化（fru_main_board_init）时获取并回写 BMC 版本号到 BoardFRUFileID 和 ProductFRUFileID。

### frudata_readonly_standard_eeprom.lua
设计意图：只读标准 EEPROM 后端。适用于需要在 EEPROM 中存储标准 FRU 数据但禁止通过 IPMI 修改的场景。IPMI WriteElabelData/ClearElabelData 命令返回 CompletionCode 0x80 拒绝写入。首次初始化时与 MCU 后端类似，回写 BMC 版本号。

### frudata_tianchi.lua
设计意图：天池(TianChi)规范 EEPROM 后端。天池规范在 EEPROM 头部定义了 FruOffset（FRU 域偏移）和 UID（唯一标识），初始化时通过 tc_fru_get_offset_and_uid 从头部字节解析这些参数。UID 读取后更新到 Fru 对象的 UniqueId 属性。

### manage.lua
设计意图：所有存储后端的"通用逻辑层"。提供统一的 E2P 读写流程（frudev_read_from_eeprom 根据 StorageType 分支解析头部和偏移量）、FRU/SYS 数据更新到 D-Bus（update_fru_data_to_dbus/update_sys_data_to_dbus）、写保护开关控制（关保护->写入->开保护）、以及 MfgDate 的特殊处理逻辑（从 BoardCustomInfo 的 Manufactured 扩展字段解析时间戳并转换为 FRU 标准分钟数格式）。写入操作通过 skynet.queue 做并发控制（MAX_QUEUE_SIZE=100）。

## 4. 数据流

### 4.1 EEPROM 数据读取流程

```
服务启动/设备热插拔
     │
     ▼
on_add_object("FruData")
     │
     ├─ fru_mgmt.allot_fruid(object, position)       ─── 分配/复用 FRU ID
     │
     ├─ frudata_service:add_object()                  ─── 初始化 fruinfo_manage 元数据
     │        │
     │        ├─ new_frudata(StorageType)             ─── 工厂模式创建存储后端
     │        │        │
     │        │        ├─ TianChi     → frudata_tianchi
     │        │        ├─ EepromV2    → frudata_eepromv2
     │        │        ├─ File        → frudata_file
     │        │        ├─ MCU         → frudata_mcu
     │        │        ├─ EepromStandard → frudata_tianchi
     │        │        ├─ CustomOffsetEeprom → frudata_custom_offset_eeprom
     │        │        ├─ ROStdEeprom → frudata_readonly_standard_eeprom
     │        │        └─ (default)   → frudata_non_standard
     │        │
     │        └─ read_eeprom_data()                  ─── 异步读取 EEPROM（最多重试10次）
     │                 │
     │                 ├─ frudata:init()               ─── 底层 C 函数 frudata_init
     │                 │        ├─ 读取 EEPROM 头（17字节）
     │                 │        ├─ 解析 FruOffset / SystemOffset
     │                 │        ├─ 读取 FRU 数据区（2048字节）和 System 区（153字节）
     │                 │        └─ EepromV2 额外读取电子标签备份区
     │                 │
     │                 ├─ update_fru_data_to_dbus()    ─── FRU 数据 → D-Bus 属性
     │                 ├─ update_sys_data_to_dbus()    ─── System 数据 → D-Bus 属性
     │                 └─ Health = 0                    ─── 读取成功标记
     │
     └─ add_fru_object()  →  FruAdded 信号 + Health 初始化
```

### 4.2 IPMI 写入电子标签流程

```
IPMI WriteElabelData 命令
     │
     ├─ ipmi_check_host_id()                          ─── 带内命令 HostId 校验
     ├─ 校验 Data 长度、MCU 限制、ChassisType 范围
     ├─ common.validate_byte()                        ─── 特殊字符过滤
     │
     ├─ frudata_intf.ipmi_write_elabel()              ─── C 层写入 EEPROM
     │
     └─ 写入成功 → 发出信号
              │
              ├─ Area = 1/2/3/5 → write_fru_data_sig:emit(fru_id)
              │                           │
              │                           ├─ frudata_service:set_fru_info_by_id()
              │                           │        ├─ update_fru_data_to_dbus()   ─── 刷新 D-Bus
              │                           │        └─ write_fru_area()            ─── 回写 EEPROM
              │                           │             ├─ EepromV2: write_elable_to_eep() 同步备份区
              │                           │             └─ manage:write_fru_area_to_eep()   写保护控制
              │                           │
              └─ Area = 6      → write_system_data_sig:emit(fru_id)
                                       │
                                       ├─ frudata_service:set_system_info_by_id()
                                       │        ├─ update_sys_data_to_dbus()   ─── 刷新 D-Bus
                                       │        └─ write_system_area_to_eep()  ─── 仅 fru_id=0
                                       │
                                       └─ Area != 6: MCU 额外数据透传
```

### 4.3 Component 健康状态聚合流程

```
Component.UpdateHealth(value)
     │
     ├─ cfrudata:ImplComponentComponentUpdateHealth()
     │        │
     │        ├─ health_table 校验（Normal/Minor/Major/Critical）
     │        └─ skynet.fork → sync_component_health()
     │                              │
     │                              ├─ real_health_cache[path] = value
     │                              ├─ get_component_objs_by_name(name) 获取同名组件列表
     │                              │
     │                              ├─ 遍历同名组件，取 max(real_health)
     │                              │     └─ 同名组件统一设置为最差值
     │                              │
     │                              └─ frudata_service:update_component_health(fru_id, path, value)
     │                                       │
     │                                       ├─ component_health[fru_id][path] = value
     │                                       └─ update_fru_health(fru_id)
     │                                            └─ 取 component_health[fru_id] 中最差值 → Fru.Health
```

### 4.4 出厂配置定制化流程

```
mdb_config_manage.on_import(config_manage.import)
     │
     ├─ JSON 解析 ConfigData
     ├─ 获取 system_fru_obj（FruId=0）
     ├─ get_all_fruids_except_system()                 ─── 收集非系统 FRU ID 列表
     │
     ├─ import_type = 'configuration'
     │        └─ configuration_import() → 遍历 FRU 属性
     │              ├─ 扩展域：去重后追加写入
     │              ├─ ChassisType：字符串→枚举值转换
     │              └─ 其他属性：直接 IPMI 写入
     │
     ├─ import_type = 'custom'
     │        └─ custom_import() → 遍历 CustomSettings
     │              ├─ 有 flag 的定制项：先查 flag 值再决定写入
     │              └─ 无 flag 的定制项：直接写入
     │
     └─ update_fru_data(import_type)
           ├─ emit write_system_data_sig(0)
           ├─ emit write_fru_data_sig(0)
           └─ custom 模式额外 emit 所有 other_fruids
                │
                └─ 轮询等待所有 update_status[fru_id] == 0
```

### 4.5 序列号替换检测流程

```
Component.SerialNumber 属性变更
     │
     ├─ sn_replace:check_replace_event(new_value)
     │        │
     │        ├─ new_value == 'N/A' or ''  → 保留原 PreviousSN，不触发替换
     │        │
     │        ├─ db 中无 ComponentMapping 记录 → 首次插入
     │        │        └─ PreviousSN = value, 持久化到 ComponentMapping 表
     │        │
     │        └─ db 中有记录，PreviousSN != value → 发生替换
     │                 ├─ 保存旧 PreviousSN 到 Component.PreviousSN
     │                 ├─ 更新数据库 PreviousSN = new_value
     │                 ├─ ReplaceFlag = 0 → sleep(0) → ReplaceFlag = 1
     │                 └─ 上层事件模块监听 ReplaceFlag 变化上报替换事件
```

## 5. 依赖关系

```
[uplink - frudata 依赖]
← cjson                          (JSON 编解码，定制化导入导出)
← errno.h                        (C 层错误码)
← frudata.client                 (D-Bus 客户端，监听 NodeLocation 信号)
← frudata.errors                 (IPMI 错误类型定义)
← frudata.h                      (C 层 FRU 数据结构头文件)
← frudata.ipmi.ipmi              (IPMI 命令/响应代码生成)
← frudata.ipmi.ipmi_message      (IPMI 消息编解码生成代码)
← frudata.json_types.BlockIO     (BlockIO 类型定义)
← frudata.service                (MDS 服务基类)
← frudata_intf                   (Lua-C 桥接接口，EEPROM 读写底层)
← frudata_manufacture_app        (出厂制造应用模块)
← frudata_object.*               (8种存储后端)
← ipmi                           (IPMI 框架 CompletionCode 常量)
← mc.*                           (框架基础设施: class/logging/singleton/signal/reboot等)
← skynet                         (Actor 框架)
← utils.*                        (文件/系统工具)

[downlink - 下游消费者]
→ bcal                           (BMCA逻辑层，通过 D-Bus 接口获取 FRU 数据)
→ rackmount                      (机架管理，通过 CLI/SNMP 插件获取 FRU 数据列表)
→ manufacture                    (出厂制造流程，写入 DftEeprom 数据)
→ ipmi_mgmt                      (IPMI 命令路由，调用 frudata 注册的 IPMI 命令)
→ devmon                         (设备监控，依赖 Component 健康状态)
→ chassis                        (机箱管理，通过 Overview/Chassis 接口获取机箱信息)
→ power_mgmt                     (电源管理，依赖 FRU 设备信息)
→ event_mgmt                     (事件管理，接收 FruAdded/FruRemoved/ReplaceFlag 信号)
→ bios                           (BIOS 交互，通过 IPMI 命令查询 FRU 数据)
→ lcd_console                    (LCD 面板，显示 FRU 信息)
→ fructrl                        (FRU 控制，依赖 FRU 状态)
```

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| FruData.FruDev | None | U8[] | FRU 设备路径，指向 EEPROM 或 MCU 设备节点 |
| FruData.EepromWp | None | U8 | EEPROM 写保护 GPIO 编号（0=无保护，>=1=GPIO编号） |
| FruData.StorageType | None | String | 存储类型标识：TianChi/EepromV2/File/MCU/EepromStandard/CustomOffsetEeprom/ROStdEeprom |
| FruData.StorageLoc | None | String | 存储位置路径（File 类型为文件路径，EEPROM 类型为 I2C 总线地址） |
| FruData.FruAreaSizeBytes | 2048 | U16 | FRU 电子标签存储空间大小（字节），用于 GetFruInventory 命令返回 |
| FruData.HeaderOffset | 0 | U16 | EEPROM 起始地址偏移（字节），用于非标准布局 |
| Fru.BomId | 255 | U8 | FRU BOM ID（物料清单标识），0xFF 表示无效 |
| Fru.SlotId | 255 | U8 | FRU 物理槽位号，0xFF 表示无效/未分配 |
| PersistentInformation.FruId | None | U8 | 持久化数据的 FRU ID，关联 t_persistence_info 表 |
| PersistentInformation.PersistentName | None | String | 持久化的属性名（JSON 数组），如 ["BoardSerialNumber","ProductName"] |
| PersistentInformation.PersistentValue | None | String | 持久化的属性值（JSON 数组），与 PersistentName 一一对应 |
| ComponentMapping.PreviousSN | None | String | 组件上次记录的序列号，用于替换检测对比 |
| ComponentMapping.ComponentName | None | String | 组件名称，作为 ComponentMapping 表的主键 |
| PositionFruIdMapping.Position | None | String | 物理槽位位置标识，用于 FRU ID 分配与复用 |
| PositionFruIdMapping.Id | None | U8 | 分配给该 Position 的 FRU ID |
| DftEeprom.FruData | None | String | 出厂默认电子标签配置，用于 manufacture 应用场景 |
| DftVersion.FruId | None | U8 | 出厂版本信息的 FRU ID 关联 |
| DftVersion.VersionType | None | U8 | 版本类型（如固件版本、硬件版本） |
| DftVersion.Version | None | String | 版本字符串 |
| DftVersion.UnitNum | None | U32 | 版本单元号 |
| DftVersion.NeedUintNum | None | U8 | 是否需要单元号标记 |
| DftEepromWp.FruData | None | String | 带写保护的出厂默认电子标签配置 |
| PersistPoweroff.PerId | None | String | 掉电持久化配置标识（如 "Customize"） |
| PersistPoweroff.Key | None | String | 掉电持久化配置键名（如 "BMCSet_FRUProductExtraFormat"） |
| PersistPoweroff.Value | None | String | 掉电持久化配置值 |

## 7. 已实现创新点

### [PATENT:fruid-auto-allocation]
**基于槽位位置的 FRU ID 自动分配与历史复用机制**

FRU ID 作为 FRU 设备的唯一标识符，其分配需要兼顾稳定性和资源利用。本组件实现了基于物理槽位位置(Position)的自动分配策略：(1)首次分配时从 1~63 范围内选取最小可用 ID；(2)设备重新插入同一槽位时，通过 previous_position_fru_id_mapping 优先复用历史 ID，避免 ID 漂移导致上层业务混乱；(3)设备移除时回收 ID 并清理数据库记录；(4)通过 skynet.queue 实现并发安全的分配操作。分配结果持久化到 PositionFruIdMapping 表，支持重启恢复。ID=0 保留给系统主板，ID>63 的由配置文件直接指定，走静态分配路径。

### [PATENT:storage-strategy-pattern]
**多存储后端策略模式，8 种存储类型统一接口**

不同硬件平台和产品形态对 FRU 数据存储有不同需求（EEPROM 标准/非标准布局、MCU 管理、文件存储等）。本组件通过策略模式抽象出统一的存储后端接口（new/init/write_fru_area/write_system_area_to_eep/update_fru_data_to_dbus/update_sys_data_to_dbus），在 frudata_service:new_frudata 中根据 StorageType 配置动态选择后端。每种后端封装了特定存储介质的读写细节（EepromV2 处理备份区同步、File 后端自动创建目录和文件、TianChi 解析 EEPROM 头获取偏移等），上层业务代码无需关心底层存储差异。

### [PATENT:health-aggregation]
**同名组件健康状态聚合算法**

在刀片/高密度服务器中，同一 FRU 下可能存在多个同类型 Component（如多块 PCIe 卡、多个风扇），每个 Component 有独立的 Health 属性。本组件实现了两级健康聚合：(1)同名组件级：通过 real_health_cache 缓存每个组件的真实健康值，遍历同名组件取最差值作为该名称组件的统一健康状态；(2)FRU 级：通过 component_health[fru_id] 表收集该 FRU 下所有组件路径的健康值，取最差值聚合为 Fru.Health。聚合后的健康状态同时更新到 D-Bus 属性，确保上层监控看到的始终是最严重的状态。FruId=255（无效 ID）的组件不参与聚合。

### [PATENT:sn-replace-detection]
**基于数据库持久化的序列号替换检测与事件上报**

硬件替换事件是运维管理的关键信息。本组件通过监听 Component.SerialNumber 属性变化，结合 ComponentMapping 数据库表实现替换检测：(1)首次插入：SerialNumber 变化但数据库无记录，创建新记录并设置 PreviousSN；(2)正常在位：SerialNumber 与 PreviousSN 一致，认为是同一设备；(3)发生替换：SerialNumber 与 PreviousSN 不一致，保留旧 SN 到 PreviousSN 属性（用于事件上报），更新数据库记录，通过两次赋值（先置 0 再置 1）确保 ReplaceFlag 变化能被事件监听模块检测到。特殊处理了热插拔设备在下电时 SN 变为 'N/A' 的伪变化场景，避免误报替换事件。

### [PATENT:eeprom-wp-safety]
**EEPROM 写保护自动开关安全机制**

EEPROM 写保护是防止意外写入导致数据损坏的关键安全措施。本组件在所有 EEPROM 写操作（FRU 区域、System 区域、电子标签备份区）中统一采用"关保护-写入-开保护"的三段式安全流程：写入前设置 EepromWp=CLOSE 关闭写保护，完成写入后立即设置 EepromWp=OPEN 开启保护。写入操作通过 skynet.queue 排队（最大队列深度 100），防止并发写入导致的数据竞争。EepromV2 后端的 EEPROM 头损坏时，自动关闭写保护修复头部。非虚拟设备树平台（通过 EEPROM_WRITE_PROTECT 配置）通过 GPIO 控制写保护引脚。

### [PATENT:customize-flag-pattern]
**基于 flag 开关的 FRU 出厂配置双模式定制引擎**

服务器出厂时需要根据不同客户需求定制电子标签信息（序列号、资产标签、厂商名等），但某些定制项需要能动态开关。本组件设计了 flag 控制的双模式定制引擎：(1)configuration 模式：直接导入 FRU 属性值，适用于无条件定制场景；(2)custom 模式：每个定制项配套一个 flag 控制项（如 Custom_SerialNUM 由 BMCSet_CustomSerialNUM flag 控制），flag=on 时应用定制值，flag=off 时恢复默认值或保持原值。定制完成后轮询所有受影响 FRU 的 update_status 计数器，确保 EEPROM 写入完全结束才返回，防止断电导致部分写入。支持 20+ 定制项，涵盖系统序列号、资产标签、ChassisType、各域厂商名/产品名/序列号、扩展信息等。

### [PATENT:mfgdate-extended-field]
**基于 Board 扩展域 Manufactured 字段的 MfgDate 自动推导**

FRU 标准中的 MfgDate 字段以 1996-01-01 为基准，用 3 字节存储分钟偏移量。实际生产环境中，PCB 制造日期常常记录在 BoardCustomInfo 扩展域中（格式 "Manufactured=YYYY-MM-DD"）。本组件在 update_fru_data_to_dbus 过程中自动检测 BoardCustomInfo 是否包含 Manufactured 字段，若存在且日期合法（月份 1-12、日期在当月范围内、支持闰年判断），则计算其与 1996-01-01 的分钟差值，转换为 3 字节标准格式写入 EEPROM 的 MfgDate 字段，同时更新 D-Bus 属性为用户可读格式（如 "2024/03/15 Fri 00:00:00"）。若 Manufactured 时间超出可表示范围（>0xFFFFFF 分钟），则回退为默认值 1996/01/01。

## 8. 设计局限与改进方向

### 当前局限

1. **FRU ID 分配范围受限**：自动分配的 FRU ID 范围硬编码为 1~63（FRU_ID_MAX_AUTO_ALLOC）。对于大型机柜或多节点系统，63 个 ID 可能不足，超出的 ID 需要通过配置文件静态指定，增加了配置复杂度。建议改为可配置项。

2. **EEPROM 读取重试策略固定**：初始化 EEPROM 读取失败时固定重试 10 次、每次间隔 10s。对于部分需要更长上电稳定时间的存储设备，10 次重试可能不够；对于快速恢复的场景，总耗时 100s 又过长。建议支持可配置的重试次数和间隔。

3. **IPMI 命令与 D-Bus 紧耦合**：fru_ipmi.lua 中部分命令处理函数直接依赖 class_mgnt 查询 MDS 对象（如 get_fruid_info、get_component_info 等），导致 IPMI 层与 MDS 数据模型强绑定。若未来更换资源管理框架，需要大量修改 IPMI 处理逻辑。

4. **非标准存储类型的写入限制**：frudata_non_standard 不支持 ClearElabelData 操作，UpdateElabelData 命令也返回 0x80 错误。对于非标准存储的设备，部分标准 IPMI 管理工具可能无法正常工作。

5. **写队列无降级策略**：manage.lua 中的写入队列满（queue_size >= 100）时直接丢弃写入请求，仅打日志通知。在高并发写入场景下可能导致数据丢失，缺乏反压或降级机制。

6. **FRU 数据列表查询可能存在重复**：get_frudata_list 使用内存中的 fruid_seen 表去重，但仅在单次查询内有效。由于同一 FRU ID 可能有多个 FruData 对象，需要关注多对象场景下的数据一致性。

7. **定制化校验逻辑分散**：定制项校验函数（verify）分布在 frudata_customize.lua 中，每种定制项的验证逻辑独立实现（如 custom_verify_extend、csutom_verify_board_part_num 等），缺乏统一的校验框架。新增定制项时需要编写新的校验函数，代码复用度低。

### 改进方向

1. **引入 FRU ID 动态扩容机制**：将 FRU_ID_MAX_AUTO_ALLOC 改为可配置参数，支持运行时根据系统 FRU 数量自动调整分配池大小。
2. **优化 EEPROM 读取重试策略**：支持指数退避重试（如 1s/2s/4s/8s...），通过配置文件设置最大重试次数和退避策略。
3. **解耦 IPMI 与 MDS 数据模型**：引入 FRU 数据抽象层（Repository 模式），所有 FRU 对象查询通过统一接口完成，IPMI 层不直接依赖 class_mgnt。
4. **完善非标准存储的 IPMI 兼容性**：为非标准存储实现 ClearElabelData 和 UpdateElabelData 的合理语义（如清除数据库记录或标记为已清空）。
5. **写队列增加反压机制**：当队列满时阻塞调用方而非丢弃请求，或实现优先级队列确保关键写入不被饿死。
6. **引入 FRU 数据校验和恢复机制**：在 EEPROM 写入后增加校验和读取验证步骤，确保写入完整性；对于损坏的 EEPROM 数据，支持从备份区自动恢复。
