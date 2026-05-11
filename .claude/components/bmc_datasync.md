---
component: bmc_datasync
layer: mds_framework
category: 工具/适配
deps: [bmc_datasync.debug.service, bmc_datasync.service, canbus.collection, canbus.definition, canbus.dispatcher, canbus.heartbeat, canbus.instance, canbus.protocol, canbus.remote_access, cjson, file_intf, libsoc_adapter.canbus, mc.bitstring, mc.class, mc.cnc.client, mc.cnc.server, mc.logging, mc.mdb, mc.signal, mc.singleton, mc.utils, skynet, utils.core, utils.file, utils.vos]
consumed_by: [bmc_daemon, bmc_fru, bmc_health, bmc_power, bmc_thermal, bmc_update（通过D-Bus信号 Subscription 接收同步数据通知的上层业务组件）]
primary_lang: [lua, c]
oneliner: 跨BMC数据同步框架，支持CAN-FD/TCP双通道传输属性与文件数据，含心跳检测、远程调用及三级告警体系
---

# bmc_datasync -- 跨BMC数据同步框架（属性/文件/CAN-FD远程调用）

## 1. 职责概述

bmc_datasync 是 openUBMC 中负责跨 BMC 节点数据同步的框架组件，运行于 skynet 服务之上。其核心职责包括：

- **双传输通道抽象**：统一封装 CAN-FD（机箱内硬件总线）与 TCP（跨机箱网络）两种物理传输通道，上层的属性同步和文件同步业务逻辑与底层传输解耦。
- **D-Bus 属性同步**：支持实时（监听 PropertiesChanged 信号）和周期性（定时轮询 Get）两种模式，将本地 BMC 的 D-Bus 对象属性变更同步到远端 BMC 节点。接收端通过二级索引（UpdateName -> Identifier -> Interface -> Property）缓存同步数据，并发射 D-Bus 信号通知上层业务。
- **文件同步**：支持普通文件、软链接、目录三种文件类型的同步。提供实时（基于 Linux inotify C 扩展监控文件变更）和周期性两种模式，输出端支持自动覆盖和回调通知两种策略。大文件分片传输（每片 32KB）。
- **CAN-FD 协议栈**：基于 bitstring 的自定义 CAN ID 编码（帧ID/传输ID/源/目标），实现消息帧的分片/重组、超时丢弃、多通道广播发送与统计。
- **CAN-FD 心跳检测**：周期性广播心跳帧，监控远端节点在线状态，提供三级递进告警（running日志、maintenance日志、alarm告警）。
- **CAN-FD 远程调用**：通过 CAN 总线实现同步阻塞式的远端 D-Bus 属性获取（GetRemoteProperties）和方法调用（RemoteCall），带超时和忙锁机制。
- **Debug 诊断支持**：提供 CAN 通道测试广播、通道统计指标导出、远端属性/方法调试接口，以及全量 dump（属性缓存、文件同步信息、TCP 连接状态、CAN 统计）到文件。
- **重启/热迁移支持**：注册 reboot 回调，在 BMC 重启前关闭 CAN 连接，重启后（或取消后）重新初始化；TCP 模式下通过 RebootProcess 通知远端节点。
- **数据老化（TTL）**：支持按同步对象配置的属性数据 TTL，超时未更新的数据标记为 expired，通过 RPC 查询时返回失效状态。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| DataSync (bmc.kepler.Managers.DataSync) | 提供 | MDB/D-Bus | 数据同步配置对象，包含 CommunicationType（0:CAN-FD, 1:TCP）、GetProperties 方法（按 Identifier/ObjectName/Interface 查询同步属性）、PropertyUpdated 信号（属性更新广播） |
| CANMgmt | 提供 | MDB/D-Bus | CAN 设备管理对象（Identifier/Channels/Enabled），控制 CAN-FD 通道启停与标识 |
| PropertySync | 提供 | MDB/D-Bus | 属性同步配置对象（SyncMode/SyncInterval/TTL/SyncObjectName/SyncObjectItems），定义需要同步的目标对象及接口-属性映射 |
| FileSync | 提供 | MDB/D-Bus | 文件同步配置对象（SyncFileList/SyncMode/SyncInterval/SyncType），定义需要同步的文件路径及同步策略 |
| TCPMgmt | 提供 | MDB/D-Bus | TCP 同步管理对象（Enabled/Identifier/Address/Port/SyncRole），控制 TCP 通道启停与角色（Sender/Receiver） |
| SyncDestination | 提供 | MDB/D-Bus | TCP 同步目标节点配置（Address/Port/DestinationFilter），Filter 可过滤仅同步属性或仅同步文件 |
| Debug.RemoteAccess | 提供 | MDB/D-Bus | 调试接口，提供 SendTestBoardcast（CAN 测试广播）、PrintMetrics（CAN 统计）、GetRemoteProperties（远端属性获取）、RemoteCall（远端方法调用） |
| bmc_datasync.service | 导出 | Lua Module | 自动生成的服务基类，封装 D-Bus 对象创建、方法实现注册、信号发射接口 |
| datasync_service | 导出 | Lua Module | 服务生命周期管理器：对象注册时序编排、Debug/Reboot 回调注册、RPC 方法绑定 |
| singleton(data_mgmt) | 导出 | Lua Module | 同步数据管理引擎：属性/文件数据接收、缓存、TTL 检测、RPC 查询、dump 导出 |
| singleton(objects.manager) | 导出 | Lua Module | MDB 对象注册与校验：PropertySync/FileSync/DataSync/CANMgmt/TCPMgmt/SyncDestination 的合法性校验与实例化编排 |
| objects.property_sync | 导出 | Lua Module | 属性同步引擎：实时（PropertiesChanged 信号监听）与周期性（定时 Get 轮询）两种模式，含变更频率异常检测与统计 |
| objects.file_sync | 导出 | Lua Module | 文件同步引擎：实时（inotify 监控）与周期性两种模式，支持 File/Dir/File_Link 三种类型，大文件 32KB 分片传输 |
| objects.data_sync | 导出 | Lua Module | 通信类型数据持有者（单例），记录当前通信通道类型（CAN/TCP）|
| singleton(canbus_collection) | 导出 | Lua Module | CAN 通道集管理器：多通道实例生命周期、收发统计、标识符同步、dump 导出 |
| canbus.instance | 导出 | Lua Module | CAN 单通道实例：驱动加载初始化（libsoc_adapter）、帧分片（64字节对齐补齐空格）、带锁发送 |
| singleton(canbus_dispatcher) | 导出 | Lua Module | CAN 消息分发器：消息帧收集/重组（按 src_id+trans_id+frame_id）、超时丢弃监控、完整消息派发到注册的 handler |
| canbus.heartbeat | 导出 | Lua Module | 心跳模块：广播发送（全通道）、接收记录、超时监测与三级递进告警（RUNNING/MAINTENANCE/ALARM） |
| canbus.remote_access | 导出 | Lua Module | CAN 远程访问：同步阻塞式 GetProperty（3s超时）和 Call（5s超时）、忙锁防重入、请求/响应命令匹配 |
| canbus.protocol | 导出 | Lua Module | CAN 协议格式化：按命令类型匹配对应的 payload 打包与全通道广播发送 |
| canbus.definition | 导出 | Lua Module | CAN 协议常量定义：bitstring 模式（can_id/sync_property_payload）、命令字（0x11~0x44）、阈值（超时/间隔/心跳/远端访问）、帧类型/大小 |
| singleton(tcp.sender) | 导出 | Lua Module | TCP 发送端：CNC 客户端生命周期管理、断线重连（最多 10 分钟重试 60 次）、属性/文件按 Filter 分发、失败统计、RebootProcess 通知 |
| singleton(tcp.receiver) | 导出 | Lua Module | TCP 接收端：CNC 服务端创建与销毁、UpdateProperty/UpdateFile 方法回调路由到 data_mgmt |
| singleton(tcp.tcp_mgmt) | 导出 | Lua Module | TCP 管理状态机：Enabled/SyncRole/Address/Port 属性变更监听，信号通知联动 sender/receiver 创建或销毁 |
| common | 导出 | Lua Module | 通用工具：校验和（get_checksum, 模256）和字符串前缀提取（get_prefix） |
| constants | 导出 | Lua Module | 全组件常量：通信类型/同步模式/角色类型/地址用途/文件类型/分片大小定义 |
| file_intf | 导出 | C Extension | Linux inotify 封装：watch_directory（注册监控目录）、get_changes（获取变更文件列表）、stop_and_clear（停止并清理） |

## 3. 内部模块

E:\openUBMC2\bmc_datasync\src\lualib/
    ├── common.lua  # 通用工具函数：校验和计算（mod 256）、字符串前缀提取
    ├── constants.lua  # 全局常量：通信类型、同步模式、角色、TTL、分片大小等枚举与阈值
    ├── datasync_service.lua  # 服务编排核心：对象注册时序管理（缓存-延迟注册）、Debug/Reboot/RPC 回调统筹
    └── data_management.lua  # 数据引擎单例：属性（二级索引缓存）和文件（分片重组）接收处理、TTL老化检测、dump、RPC查询

E:\openUBMC2\bmc_datasync\src\lualib-src/
    └── l_file_intf.c  # C 扩展：Linux inotify 封装，独立线程轮询文件变更事件，提供 watch_directory/get_changes/stop_and_clear 三个 Lua 绑定

E:\openUBMC2\bmc_datasync\src\lualib\canbus/
    ├── collection.lua  # CAN 通道集管理器：Identifier 同步（值为 255 时映射为 0）、传输 ID 生成（0x01~0xFF 循环）、广播/指定通道发送
    ├── definition.lua  # CAN 协议定义：can_id bitstring 模式（4字节: frame_id:8/trans_id:8/last:1/dest_id:6/src_id:6）、命令字枚举、心跳/传输/远端访问阈值
    ├── dispatcher.lua  # 消息分发器：SKYNET CAN-FD 协议注册（0xFA）、帧收集（message_maps[src_id][trans_id][frame_id]）、超时监控协程（500 ticks）、完整消息 dispatch 协程
    ├── heartbeat.lua  # 心跳模块：全通道定时广播（1000ms 间隔）、远端 tick 记录、超时检测（3000ms 间隔）、三层阈值告警（3/5/10 次）
    ├── instance.lua  # CAN 通道实例：libsoc_adapter 驱动加载、CAN-FD 64字节帧分片（不足补空格）、带锁+超时的帧写入、收发计数统计
    ├── protocol.lua  # 协议适配：按命令字路由到对应 payload 打包函数，每通道独立广播发送
    ├── receiver.lua  # CAN 接收 Worker：每个通道独立 worker 线程，从驱动读 CAN-FD 消息，通过 SKYNET 发送到 dispatcher
    └── remote_access.lua  # CAN 远端访问：同步阻塞 GetProperty（key:value 编码，3s 超时）和 Call（JSON 参数编码，5s 超时），忙锁（is_busy）防并发

E:\openUBMC2\bmc_datasync\src\lualib\debug/
    ├── can_channel.lua  # 调试：测试广播发送（固定 identifier=0）、通道统计（JSON 格式化收发失败计数）
    ├── collection.lua  # 调试命令映射：CHANNEL_BOARDCAST(1)/CHANNEL_METRICS(2)/REMOTE_PROPERTIES(3)/REMOTE_METHOD(4) 到 handler 路由
    └── remote_access.lua  # 调试远端访问：Target 解析（协议:地址/通道格式）、参数校验（object/interface/signature 合法性）、service/path 查找

E:\openUBMC2\bmc_datasync\src\lualib\objects/
    ├── data_sync.lua  # 通信类型持有者单例：记录 CommunicationType（CAN 或 TCP）
    ├── file_sync.lua  # 文件同步引擎：实时（inotify watch_directory + 5s 轮询变更）与周期模式、File/Dir/File_Link 类型检测（test -L / is_file / is_dir）、50MB 大小上限、32KB 分片传输、Head+Data 两段式协议
    ├── manager.lua  # 对象管理器：6 种 MDB 对象的合法性校验（SyncMode/SyncType/路径安全检查）、实例化与注册、信号联动（tcp_enabled_sig/address_update_sig）
    └── property_sync.lua  # 属性同步引擎：实时（D-Bus PropertiesChanged 信号 namespace 匹配 + 属性白名单过滤）与周期模式、变更频率异常检测（1min 内单属性超 60 次告警）、sync_interval 与 ttl 的合法性校正

E:\openUBMC2\bmc_datasync\src\lualib\tcp/
    ├── receiver.lua  # TCP 接收端：CNC 服务端创建（最多重试 60 次/10 分钟）、on_call_remote_class_method 回调路由（UpdateProperty -> data_mgmt:tcp_propery_recv, UpdateFile -> data_mgmt:tcp_file_recv）、Enabled/Address 变更自动重建
    ├── sender.lua  # TCP 发送端：CNC 客户端按 DestinationFilter（ALL/PROPERTY/FILE）分发、断线 3 次重试后自动销毁重建客户端、发送失败统计（连续 10 次失败输出日志限频 30s）、RebootProcess 通知远端重置状态
    └── tcp_mgmt.lua  # TCP 状态管理：监听 Enabled/SyncRole/Address/Port 属性变更、格式化服务地址（tcp://ipv4:addr:port:1）、信号发射驱动 sender/receiver 生命周期

E:\openUBMC2\bmc_datasync\src\service/
    └── main.lua  # skynet 服务入口：启动 sd_bus、注册 .bmc_datasync 服务名、实例化 datasync_service、lua 消息分发（CMD.exit）


### common.lua
- `module.get_checksum(str)` :18 -- 计算字符串校验和（逐字节累加后对 256 取模），用于 CAN 协议 payload 完整性校验
- `module.get_prefix(str, char)` :30 -- 返回字符串中指定分隔符之前的前缀部分，用于解析 CAN 消息参数中的 key:value 格式
- 设计意图：提供 CAN 协议编解码所需的轻量级工具函数。get_checksum 为 CAN 消息 payload 提供简单的完整性验证，get_prefix 用于解析 remote_access 中以分号分隔的 key:value 参数（如 Service:xxx;Path:yyy）

### datasync_service.lua
- `datasync_service:init_debug_handler()` :55 -- 懒加载调试模块（pcall require），创建 Debug RemoteAccess MDB 对象并实现 4 个方法（CAN 测试广播/指标打印/远端属性/远端调用），通过 debug.collection 的 handler 映射路由
- `datasync_service:ctor()` :86 -- 构造函数，设置 canmgmt_is_register 标记为 false
- `datasync_service:exit()` :92 -- 退出时关闭所有 CAN 通道（停止 receiver worker、解锁并释放驱动）
- `datasync_service:cache_register(class_name, cb)` :106 -- 对象注册缓存回调：因为 MDB 对象的创建顺序不确定（CANMgmt 可能晚于 PropertySync），将已缓存的对象通过 cb 回调批量注册；数组类型（PropertySync/SyncDestination/FileSync）遍历列表，单例类型（CANMgmt/TCPMgmt）直接回调
- `datasync_service:clear_cache_obj()` :118 -- 清空缓存：数组类型重置为空 table，单例类型重置为 nil
- `datasync_service:register_can_mgmt(object)` :128 -- 注册 CAN 管理对象到 canbus_collection，若通道已使能则注册 process 层回调（heartbeat/remote_access）
- `datasync_service:register_datasync(object)` :136 -- DataSync 对象注册入口：根据 CommunicationType 分支（CAN 分支仅注册 CANMgmt+PropertySync；TCP 分支注册 TCPMgmt+SyncDestination+FileSync+PropertySync）、注册信号发射回调、初始化 data_mgmt
- `datasync_service:register_object_callbacks()` :171 -- 注册 MDB 对象发现回调（object_manage.on_add_object）：处理 6 种对象类型的时序依赖，PropertySync 依赖 CANMgmt（CAN 模式）或 DataSync（TCP 模式），TCP 模式下的 SyncDestination/FileSync 仅在 DataSync 已注册后才处理
- `datasync_service:register_reboot_callbacks()` :210 -- 注册重启三阶段回调：on_prepare（记录开始时间、关闭 CAN 通道）、on_action（TCP 发送端 RebootProcess 通知远端、超 45s 告警）、on_cancel（重置计时、记录日志）
- `datasync_service:init_rpc_method()` :233 -- 实现 DataSync.GetProperties RPC 方法，委托给 data_mgmt:get_sync_property
- `datasync_service:register_procedure_callbacks()` :239 -- 注册 CAN 过程层回调：heartbeat.register（心跳广播+监控协程）和 remote_access.register（远端属性/方法命令 handler）
- `datasync_service:register_debug_callbacks()` :258 -- 注册 debug dump 回调：路径安全检查（realpath + shell 特殊字符），dump CAN 统计和同步数据到文件
- `datasync_service:init()` :282 -- 服务初始化总入口：调父类 init、创建对象管理器、注册 MDB 对象发现回调、注册 debug dump、注册 reboot 回调、初始化 debug handler
- 设计意图：datasync_service 是整个组件的生命周期编排器，遵循 openUBMC 的 service 模式。其核心设计在于对象注册时序管理——因为 MDB 对象的创建顺序不确定（CANMgmt/DataSync 可能晚于 PropertySync/FileSync/SyncDestination），故引入 cache_obj 机制实现延迟注册。通信类型（CAN/TCP）的分支在 register_datasync 中完成，后续的对象注册流程完全由通信类型决定，避免了运行时的类型判断开销

### data_management.lua
- `data_mgmt:ctor()` :39 -- 初始化属性集合（property_collections）、文件集合（file_collections）、TTL 检测列表（ttl_check_list）
- `data_mgmt:register()` :77 -- 根据通信类型注册数据接收回调：CAN 模式注册 PROPERTY_SYNC_REQ 的 dispatcher handler（can_recv）；TCP 模式注册 receiver 回调（tcp_propery_recv + tcp_file_recv），启动 TTL 定时检测协程
- `data_mgmt:process_recv_data(src_id, msgs)` :115 -- 处理接收到的属性同步数据：JSON 解码（容错原样传递）、解析 SrcName/UpdateName/Data、匹配 property_sync 对象、二级索引缓存（UpdateName -> src_id -> Interface -> Property）、更新 update_tick、发射 D-Bus 信号
- `data_mgmt:can_recv(can_id, channel, msgs)` :149 -- CAN 属性接收：过滤自身消息（src_id == 自身 identifier）、unpack payload、委托 process_recv_data
- `data_mgmt:tcp_propery_recv(msgs)` :159 -- TCP 属性接收：提取 Identifier 和消息体，委托 process_recv_data
- `data_mgmt:tcp_file_recv(msg)` :163 -- TCP 文件接收：Head+Data 两段式协议，Head 包含文件元信息（name/path/permissions/type/length），Data 分段拼接（非首次丢失保护），接收完整后 JSON 解码并调用 process_sync_data
- `data_mgmt:process_sync_data(identifier, sync_type)` :290 -- 处理同步文件数据：根据文件类型（File/Dir/File_Link）分发到对应的处理函数（process_file/process_dir/process_file_link），先检查磁盘剩余空间，File 写入 /dev/shm 临时目录后按 sync_type 决定是直接覆盖（AUTO）还是仅设置权限发信号（SEND）
- `data_mgmt:get_sync_property(identifier, object_name, interface)` :325 -- RPC 查询：按 Identifier（255 通配全部）、ObjectName、Interface 三级过滤，返回包含 PropertyValue 和 Expired 状态的属性列表
- `data_mgmt:dump_sync_datas(content)` :358 -- 格式化 dump 同步属性数据：含对象名、标识符、接口、属性名、值、过期状态的表格
- `data_mgmt:dump_tcp(content)` :468 -- 格式化 dump TCP 状态：根据 SyncRole 分别 dump 发送端（Identifier/Address/CNC客户端连接状态/文件同步信息）或接收端（Identifier/Address）
- `data_mgmt:dump(path)` :482 -- 全量 dump 入口：写文件 bmc_datasync.txt，含 TCP 状态、PropertySync 对象配置（SyncMode/接口-属性映射/同步计数）、同步数据缓存
- 设计意图：data_management 是同步数据的统一存储和查询引擎，采用单例模式。其设计关键点：(1) 属性数据按 sender 的 UpdateName 作为顶层 Key 的二级哈希索引，支持多源数据隔离；(2) 文件数据采用 Head+Data 两段式异步接收协议，Head 携带元信息，Data 的分片依靠 End 标志位体现完整性；(3) TTL 老化检测通过独立协程每秒遍历所有缓存项，超过 TTL 则标记为 expired，但数据不删除以便查询历史状态；(4) 文件写入统一在 /dev/shm 临时目录，避免直接操作目标路径的安全风险

### main.lua
- `CMD.exit()` :19 -- 优雅退出：调用 app:exit() 关闭所有 CAN 通道
- 设计意图：标准的 skynet 服务入口，遵循 openUBMC 统一的 skynet 服务启动模式。启动 sd_bus、注册服务名、实例化 datasync_service，并注册 lua 消息分发。CMD.exit 是唯一的对外命令，供 systemd 服务停止时调用

### collection.lua (canbus)
- `canbus_collection:ctor()` :26 -- 初始化 can_mgmt_obj、canbus_enabled 标记、通道实例表（collections）、传输 ID 映射表
- `canbus_collection:get_metrics(channel)` :33 -- 获取指定或全部通道的统计指标（recv_count/send_count/send_failed），channel=0xFF 表示全部
- `canbus_collection:initialize_canbus(id, channels)` :51 -- 初始化 CAN 通道：遍历 Channels 创建 canbus_instance，设置 identifier（255 映射为 0）
- `canbus_collection:listen()` :78 -- 启动 CAN 监听：初始化 dispatcher（注册 CAN-FD 协议 + 启动监控协程 + 启动派发协程），为每个通道创建 receiver worker
- `canbus_collection:register(bus, mgmt_obj)` :98 -- 注册 CAN 管理对象：校验 Enabled 状态，调 initialize_canbus + listen 完成通道使能
- `canbus_collection:close()` :113 -- 关闭所有 CAN 通道：停止 receiver worker、解锁并释放驱动
- `canbus_collection:reset(channel)` :122 -- 重置通道：解锁并 reset 驱动，channel 为空或 0xFF 时重置全部
- `canbus_collection:send(msg, channel, dest)` :154 -- 发送消息：生成唯一传输 ID（1~255 循环），在所有或指定通道发送，只要一个通道成功即返回成功
- `canbus_collection:dump_canbus(path)` :185 -- dump CAN 统计到文件：表格化输出各通道的收发失败计数
- `canbus_collection:update_identifier()` :221 -- 同步 Identifier 变更：从 can_mgmt_obj 读取当前标识值（255 -> 0），更新自身及所有通道实例
- 设计意图：canbus_collection 是 CAN 物理层的统一管理器，封装多通道管理、发送/接收统计和 dump 功能。其设计关键点：(1) identifier 映射规则：255 表示无效/未初始化，实际使用映射为 0；(2) 传输 ID 全局唯一且跨通道循环使用（1~255），确保即使通道切换也不会冲突；(3) 发送策略为尽力而为——多个通道中只要一个成功即返回成功

### dispatcher.lua (canbus)
- `canbus_dispatcher:ctor()` :19 -- 初始化消息缓存（message_maps[src_id][trans_id][frame_id]）、传输帧记录（trans_frames）、handler 注册表、已派发消息队列、通道引用
- `canbus_dispatcher:validate_message(channel, msg)` :28 -- 验证并缓存消息帧：解析 4 字节 CAN ID（frame_id/trans_id/src_id/dest_id/last 等），缓存 payload 到 message_maps；若为最后一帧（last=1）则记录到 trans_frames 供 monitor 检查完整性
- `canbus_dispatcher:dispatch_monitor()` :60 -- 传输监控协程：每 50ms 检查 trans_frames 中是否有完整接收的传输（所有帧已到齐）或超时传输（500 ticks 未完整），完整消息移入 dispatched 队列，超时消息丢弃并告警
- `canbus_dispatcher:dispatch()` :108 -- 消息派发协程：每 100ms 检查 dispatched 队列，读取首帧首字节获取 cmd，查找已注册的 handler（pcall 保护），无论成功与否都移除已处理消息
- `canbus_dispatcher:initialize()` :158 -- 初始化：注册 SKYNET 自定义协议 CAN-FD（id=0xFA），协议消息处理中仅做帧验证缓存和收发计数，启动 monitor 和 dispatch 两个独立协程
- `canbus_dispatcher:register_cmd_handler(cmd, handler)` :187 -- 注册命令处理器：校验 cmd 是否在合法命令集中，防止重复注册
- 设计意图：dispatcher 是 CAN 消息的分帧重组与路由中枢。其设计关键点：(1) 三级索引结构（src_id -> trans_id -> frame_id）确保同一源的多路并发传输不冲突；(2) 帧完整性和超时的双重检测——在 monitor 中同时检查 timeout_ticks 和 frame 完整性，先到先处理；(3) 派发与监控解耦为两个独立协程，互不阻塞；(4) 派发使用 pcall 保护，单个 handler 异常不影响后续消息

### heartbeat.lua (canbus)
- `heartbeat.register()` :25 -- 注册心跳：在 dispatcher 注册 HEARTBEAT_REQ handler，启动两个独立协程——send（1000ms 间隔广播）和 monitor（3000ms 间隔检测）
- `heartbeat.send()` :52 -- 广播心跳：在每个可用 CAN 通道上广播心跳帧（payload 含 cmd/identifier/channel）
- `heartbeat.recv(can_id, channel, msgs)` :94 -- 接收心跳：过滤自身心跳、校验单帧消息格式、记录远端 BMC 的 tick 和时间戳
- `heartbeat.monitor()` :106 -- 心跳监控：遍历所有记录的远端节点，检测距上次心跳超过 3000ms 则 times++，达到阈值则依次触发 RUNNING 日志（3次）/ MAINTENANCE 日志（5次）/ ALARM 告警（10次）
- 设计意图：CAN 通道的心跳为上层提供 BMC 节点的在线状态感知。三层递进告警设计允许运维根据严重程度分级响应：3 次超时仅记录日志，5 次超时记录维护日志，10 次超时触发告警（预留业务策略扩展点）

### instance.lua (canbus)
- `canbus_instance.new(id, channel)` :23 -- 创建通道实例：随机生成 4 字节 magic 值、初始化统计计数器、状态设为 NORMAL
- `canbus_instance:init(channel)` :36 -- 初始化驱动：加载 libsoc_adapter.canbus 驱动、初始化、设置初始速率 155000
- `canbus_instance:send(msg, trans_id, dest)` :52 -- 发送消息：状态校验（仅 NORMAL 可发）、消息长度校验（不超 CANFD 最大 16KB）、按 64 字节分帧（不足补空格）、逐帧构造 CAN ID + payload、lock-write-unlock 带超时写入、统计收发失败计数
- 设计意图：单通道实例封装了硬件驱动的生命周期。CAN-FD 每帧固定 64 字节（不足空格补齐），帧的分片在发送端完成（send），重组在接收端的 dispatcher 完成。magic 字段预留用于未来安全校验。lock/unlock 机制保证帧写入的原子性

### protocol.lua (canbus)
- `module.send_msg(cmd, ...)` :47 -- 协议分发：根据 cmd 查找对应的 payload 打包函数（如 PROPERTY_SYNC_REQ -> send_property），在每个通道独立组装 bitstring payload（含 cmd/identifier/size/checksum/datas）并广播发送
- 设计意图：protocol 层是 CAN 命令字到具体消息格式的适配层，当前仅实现了属性同步的 payload 打包，但 cmd->format 映射表设计支持后续扩展其他命令类型

### remote_access.lua (canbus)
- `remote_access.register(bus)` :25 -- 注册 4 个命令 handler（GET_PROPERTY_REQ/RSP、CALL_REQ/RSP）到 dispatcher，保存 D-Bus 引用
- `remote_access.get_prop_recv(can_id, channel, msgs)` :47 -- 处理远端属性获取请求：校验 dest_id、分号分隔解析参数（Service/Path/Interface/Properties）、通过 D-Bus GetAllWithContext 获取属性、组装 key:value 逗号分隔的响应 payload、发送回源节点
- `remote_access.get_prop_return_recv(can_id, channel, msgs)` :103 -- 处理属性获取响应：解析 key:value 对写入 response_property
- `remote_access.call_recv(can_id, channel, msgs)` :149 -- 处理远端方法调用请求：解析参数、格式化 JSON 参数类型（signature 中非 's' 的位置自动转 number）、D-Bus 调用、响应结果返回
- `remote_access.call_retrun_recv(can_id, channel, msgs)` :208 -- 处理方法调用响应：提取返回字符串写入 response_method
- `remote_access.get_prop(channel, destination, service, path, interface, properties)` :218 -- 同步获取远端属性：参数校验（channel/destination 合法性）、忙锁（is_busy）、组装并发送请求、轮询等待响应（3s 超时，100ms 步进）
- `remote_access.call(channel, destination, service, path, interface, method, signature, args)` :262 -- 同步调用远端方法：参数校验、忙锁、JSON 编码参数、组装发送请求、轮询等待响应（5s 超时，100ms 步进）
- 设计意图：在异步 CAN 总线上模拟同步 RPC 调用。关键设计：(1) 忙锁 is_busy 确保同一时刻只有一个远端调用进行中，避免 request/response 错配；(2) 基于 skynet.sleep 的轮询等待而非阻塞协程，对框架友好；(3) get_prop 和 call 使用不同的超时阈值（3s vs 5s）；(4) 参数解析使用分号分隔的 key:value 文本协议，简洁可读

### can_channel.lua (debug)
- `debug_handler.send_boardcast(channel)` :28 -- 调试 CAN 测试广播：校验通道号（仅 0/1/2）、assembling DEBUG_BOARDCAST_REQ payload（identifier 固定为 0）、通过 canbus_collection 发送并输出 mdbctl 格式的结果日志
- `debug_handler.print_metrics(channel)` :60 -- 打印通道统计：获取单通道或全部通道的收发失败计数，JSON 编码返回
- 设计意图：通过 MDB 调试命令行接口提供 CAN 通道的可观测性，支持运维人员在命令行通过 mdbctl 验证 CAN 通道的连通性和性能

### collection.lua (debug)
- `handler_collection.get_handler(command)` :31 -- 调试命令路由：将 1-4 的数值命令映射到对应的 handler 函数，任何未匹配命令均返回空表
- 设计意图：将调试接口的命令分发集中管理，datasync_service 通过统一的 wrapper 函数调用，避免在 service 层硬编码命令到 handler 的映射

### remote_access.lua (debug)
- `debug_handler.get_remote_properties(bus, target, object, interface, properties)` :106 -- 调试远端属性获取：解析 Target（协议:地址/通道格式，支持 CAN 和 TCP）、参数校验（Object 非空/Interface 需含 bmc.kepler 前缀/Properties 无空值）、通过 mdb_service 查找 service+path、委托 canbus.remote_access.get_prop 执行
- `debug_handler.call_remote_method(bus, target, object, interface, method, signature, args)` :131 -- 调试远端方法调用：参数校验（Method 非空/Signature 前 5 字节需为 a{ss}）、通过 mdb_service 查找 service+path、委托 canbus.remote_access.call 执行
- 设计意图：将 MDB 调试命令的字符串参数解析和校验与底层 CAN 调用逻辑分离。Target 格式支持 CAN:地址/通道 和 TCP:地址/通道 两种协议，当前仅 CAN 协议有实际实现（TCP 通道校验要求 channel>0）

### data_sync.lua (objects)
- `module:ctor()` :16 -- 初始化 communication_type 为 nil
- `module:register(type)` :20 -- 注册通信类型（CAN 或 TCP），由 manager:register_datasync 调用
- 设计意图：极简的单例数据持有者，仅为组件内各模块提供统一的通信类型查询点。使用单例模式避免通过 MDB 对象层层传递参数

### file_sync.lua (objects)
- `module:ctor(mdb_obj, name)` :27 -- 初始化：同步文件列表、同步模式、同步类型（AUTO/SEND）、同步间隔（越界默认 5s）、head/data 分离的 sync_datas、同步计数器和 enable/running 状态标记
- `module:start_sync_task(bus)` :46 -- 启动同步任务：根据 SyncMode 分发到 sync_realtime 或 sync_period
- `module:initialize(bus, tcp_enabled_sig)` :57 -- 初始化：注册 tcp_enabled_sig 监听（联动 update_sync），仅 SENDER 角色启动同步
- `module:update_sync(bus)` :70 -- 根据 TCP 使能状态更新同步：SENDER enable 时（重新）启动同步任务，非 SENDER 或 disable 时停止
- `module:sync_realtime()` :98 -- 实时同步：对所有文件路径注册 inotify watch，每 5s 通过 file_intf.get_changes 轮询变更，读变更文件并发送
- `module:read_file(path)` :233 -- 读取单个文件：检测文件类型（File: is_file, File_Link: test -L, Dir: is_dir）、调对应的 process 函数（process_file: 读文件内容+权限, process_file_link: readlink 获取目标, process_dir: 递归遍历目录结构）、文件大小上限 50MB
- `module:sync_period()` :247 -- 周期同步：按 sync_interval 定时读取全部文件列表并发送
- `module:read_files(list)` :267 -- 批量读取文件：遍历文件列表调用 read_file，任一失败标记此次同步异常，发送后清空缓存
- `module:send_sync_item()` :287 -- 封装并发送：先发送 Head（文件元信息），再按 32KB 分片发送 Data（最后一片标记 End=true）
- 设计意图：file_sync 是文件同步的执行引擎。其设计关键：(1) 实时模式使用 Linux inotify（C 扩展）监控文件变更，每 5s 批量收集变更列表避免事件风暴；(2) 文件类型三态处理——普通文件（读内容）、软链接（readlink 获取目标路径）、目录（递归遍历子目录结构）；(3) 两段式传输协议——Head 携带所有文件的元信息（路径/权限/类型/大小），Data 分批传输体内容，接收端按 End 标志判断完整性；(4) 同步策略（AUTO/SEND）影响接收端的处理方式：AUTO 直接覆盖原文件，SEND 仅写入临时目录并等待上层通过信号回调处理

### manager.lua (objects)
- `mgmt:ctor(bus)` :26 -- 初始化：D-Bus 引用、property_sync_list/file_sync_list 注册表、tcp_enbaled_sig/address_update_sig 信号对象
- `mgmt:register_property_sync(mdb_obj, communication_type)` :67 -- 注册属性同步：校验 SyncMode/SyncObjectName/SyncObjectItems 合法性，创建 property_sync 实例并调 initialize
- `mgmt:register_file_sync(mdb_obj)` :100 -- 注册文件同步：校验 SyncMode/SyncType/SyncFileList（路径 shell 特殊字符 + --checkpoint 注入防护），创建 file_sync 实例并调 initialize
- `mgmt:register_datasync(mdb_obj)` :112 -- 注册数据同步配置：校验 CommunicationType，调用 data_sync:register 记录通信类型
- `mgmt:register_tcp_mgmt(mdb_obj)` :125 -- 注册 TCP 管理：校验 SyncRole，初始化 tcp_mgmt 状态机，初始化 TCP receiver（服务端创建+回调注册）
- `mgmt:register_sync_destination(mdb_obj)` :137 -- 注册 TCP 目标节点：委托 sender_instance 注册（创建 CNC 客户端+地址变更监听）
- 设计意图：manager 是 MDB 配置对象到内部引擎的适配层，负责配置合法性校验和对象实例化。其设计关键点：(1) 信号驱动架构——tcp_enbaled_sig 和 address_update_sig 联动 sender/receiver 的生命周期，避免轮询；(2) 安全校验——文件路径检查 shell 特殊字符（如 ; | & $ \`）和 --checkpoint 注入，SyncMode/SyncType/SyncRole 仅接受合法枚举值；(3) manager 作为单例持有所有同步对象列表（property_sync_list/file_sync_list），供 data_mgmt 在接收数据时查找匹配的配置对象

### property_sync.lua (objects)
- `module:ctor(mdb_obj, name)` :26 -- 初始化：同步模式、目标对象信息（service/path 从 JSON 格式的 SyncObjectName 解析）、同步间隔、TTL、信号监听槽位、接口-属性映射表、同步计数器和 enable/running 状态标记
- `module:start_sync_task(bus)` :79 -- 启动同步任务：设置 CAN 速率（1000/2000）、设置 enable+running 标记、根据 SyncMode 分支
- `module:set_can_speed(speed, data_speed)` :111 -- 设置所有 CAN 通道的收发速率，等待 200 ticks 确保配置生效
- `module:register_lister_identifier_change(bus, canmgmt_obj)` :119 -- 监听 CAN Identifier 变更：当 Identifier 变为 255（未初始化或断链）时降速并停用同步，恢复正常时更新 identifier 并启动同步
- `module:update_sync_task_when_init(bus, data_sync_object)` :135 -- 初始化时启动同步：CAN 模式先注册 Identifier 变更监听再按当前值决定是否启动，TCP 模式直接启动
- `module:initialize(bus, communication_type, tcp_enabled_sig, data_sync_object)` :153 -- 初始化入口：校正 interval 和 TTL（TTL 不应小于同步间隔，否则自动设为 3 倍）、CAN 模式注册 send_msg_func 为 protocol.send_msg、TCP 模式注册为 sender.send_msg 并监听 tcp_enabled_sig、延迟获取目标对象名（因对象可能尚未上树）、解析 SyncObjectItems 建立接口-属性映射
- `module:update_sync(bus)` :178 -- 根据 TCP 使能状态更新同步：SENDER enable 时（重新）启动，非 SENDER 或 disable 时停止（释放实时监听的信号槽位）
- `module:start_sync_count()` :212 -- 启动同步频率统计：每分钟检查各属性的变更次数，超过 60 次/分钟则输出异常告警（prop 变更频率异常）
- `module:sync_realtime(bus)` :234 -- 实时同步：订阅 D-Bus namespace 匹配的 PropertiesChanged 信号、白名单过滤（接口+属性两层）、记录变更次数（用于频率告警）、增量发送 sync_item
- `module:sync_period(bus)` :264 -- 周期同步：按间隔定时遍历所有接口-属性对调 Get 获取当前值、记录失败次数、全量发送整个 sync_datas
- `module:send_sync_item(interface, prop, value)` :291 -- 封装并发送：实时模式发送单个属性变更增量，周期模式发送当前全部 sync_datas 全量
- 设计意图：property_sync 是属性同步的执行引擎。其设计关键点：(1) 实时与周期模式的差异化策略——实时模式利用 D-Bus 信号实现低延迟的增量同步（仅发送变更属性），周期模式通过定时全量同步做数据校准；(2) namespace 匹配而非精确 path 匹配，支持以目标对象为根的子树属性同步；(3) 频率异常检测用于发现配置错误（如将高频变化属性误配置为同步）；(4) interval/TTL 的自动校正确保即使配置错误也不会导致功能异常；(5) send_msg_func 在 initialize 阶段根据通信类型绑定为不同的底层函数，后续发送逻辑无需关心传输通道

### receiver.lua (tcp)
- `module:ctor()` :20 -- 初始化空回调函数（避免未注册时调用报错）
- `module:update_cnc_service(name, value)` :30 -- 根据 TCP Enabled 状态创建或销毁 CNC 服务端
- `module:update_service_address()` :44 -- 地址变更时销毁旧服务端并重建
- `module:register(tcp_sig, address_sig)` :53 -- 注册信号：tcp_sig（Enabled/SyncRole 变更）和 address_sig（Address/Port 变更）驱动服务端生命周期，初始若已启用则立即创建
- `module:register_callback(property_cb, file_cb)` :67 -- 注册数据回调：sync_propery_callback 和 sync_file_callback，由 data_mgmt 在 register 时设置
- `module:create_cnc_service()` :72 -- 创建 CNC 服务端：最多重试 60 次（10 分钟）、注册 on_call_remote_class_method 回调（按 method 名路由到 property 或 file 回调）
- 设计意图：TCP 接收端的生命周期完全由信号驱动——tcp_enabled_sig 和 address_sig 的任何变更都会触发服务端的销毁与重建，确保服务端始终绑定正确的地址和端口。method 名路由（UpdateProperty/UpdateFile）而非对象名路由，简化了远端发送端的调用

### sender.lua (tcp)
- `module:ctor()` :24 -- 初始化 MDB 对象列表、CNC 客户端表、目标地址表、identifier、同步过滤器表
- `module:destroy_cnc_client(object_name)` :57 -- 销毁指定目标节点的 CNC 客户端
- `module:update_cnc_client()` :65 -- 根据使能状态批量创建或销毁客户端：SENDER 角色且无客户端时创建所有；非 SENDER 角色时销毁所有
- `module:init_sig(tcp_enabled_sig, identifier)` :87 -- 注册 tcp_enabled_sig 回调并保存 identifier
- `module:start_listen_task(mdb_object, tcp_mgmt_object, object_name)` :96 -- 监听目标地址变更：Address/Port 变更时更新地址并重建客户端
- `module:register(mdb_object, tcp_enabled_sig)` :111 -- 注册目标节点：保存 MDB 对象和 DestinationFilter、启动地址监听、SENDER 角色时异步创建 CNC 客户端
- `module:create_cnc_client(object_name)` :131 -- 创建 CNC 客户端：最多重试 60 次（10 分钟间隔）、等待对端服务就绪
- `module:send_with_try(client, method, datas, name)` :157 -- 带重试的发送：最多 3 次重试、全部失败后销毁客户端并重建、重建成功后再次尝试发送
- `module:send_msg(datas, send_type)` :189 -- 消息发送入口：校验 identifier 和客户端可用性、按 send_type 分发到 send_sync_property 或 send_sync_file
- `module:send_sync_property(datas)` :222 -- 属性发送：遍历所有客户端，按 DestinationFilter 过滤（跳过 FILE 专用节点）、附加 Identifier、调远端 UpdateProperty 方法
- `module:send_sync_file(datas)` :237 -- 文件发送：遍历所有客户端，按 DestinationFilter 过滤（跳过 PROPERTY 专用节点）、附加 Identifier、调远端 UpdateFile 方法
- `module:reboot_process()` :254 -- 重启通知：向所有远端节点发送 RebootProcess、统计超时（单节点>10s）和失败节点数
- 设计意图：TCP 发送端的设计核心是鲁棒性——CNC 客户端创建时最多重试 10 分钟以等待对端服务就绪，发送时 3 次重试后自动销毁并重建客户端应对对端重启等场景。DestinationFilter 机制支持灵活的拓扑控制（单向属性/单向文件/双向全部）。发送失败统计采用连续 10 次失败才告警的窗口策略，避免偶发网络波动产生日志风暴

### tcp_mgmt.lua (tcp)
- `module:ctor()` :27 -- 初始化 TCP 状态（enabled/sync_role/identifier/address/port/service_address）
- `module:register(mdb_object, tcp_signal, address_sig, role)` :36 -- 注册 TCP 管理对象：监听 4 个属性变更（Enabled -> tcp_signal; SyncRole -> tcp_signal; Address/Port -> address_sig），格式化服务地址（tcp://ipv4:addr:port:1），初始化后主动 emit Enabled 信号解决时序问题
- `module:get_sync_role()` :69 -- 获取当前同步角色：TCP 禁用返回 -1(DISABLED)，否则返回当前 sync_role
- 设计意图：tcp_mgmt 是 TCP 通信的状态机，作为 sender 和 receiver 之间的协调中枢。它通过信号模式将属性变更通知给 sender 和 receiver，二者各自根据 Enabled+SyncRole 的组合状态决定是否创建/销毁连接。初始化后主动 emit('Enabled') 的设计解决了 MDB 属性值的初始化时序问题——后续注册的监听者不会错过初始状态

## 4. 数据流

### 4.1 CAN-FD 属性同步数据流

```
┌──────────────────────────────────────────────┐
│  源 BMC (Sender)                              │
│                                               │
│  D-Bus Property Change                        │
│       │                                        │
│       ▼                                        │
│  property_sync:sync_realtime()                 │
│  (PropertiesChanged 信号监听)                  │
│       │                                        │
│       ▼                                        │
│  property_sync:send_sync_item()                │
│  封装: {SrcName, UpdateName, Data}             │
│       │                                        │
│       ▼                                        │
│  protocol:send_msg(PROPERTY_SYNC_REQ, json)    │
│  bitstring 打包: cmd+identifier+size+checksum   │
│       │                                        │
│       ▼                                        │
│  canbus_collection:send(payload, ch, BOARDCAST) │
│  ┌─ trans_id 生成 (1~255 循环)                 │
│  └─ 全通道广播发送                              │
│       │                                        │
│       ▼                                        │
│  canbus_instance:send(msg, trans_id, dest)     │
│  ┌─ 64字节分帧 (不足补空格)                    │
│  └─ CAN ID: frame_id+trans_id+last+src+dest    │
│       │                                        │
│       ▼                                        │
│  libsoc_adapter driver: lock-write-unlock      │
│  ================ CAN BUS =================    │
└──────────────────────────────────────────────┘

┌──────────────────────────────────────────────┐
│  目标 BMC (Receiver)                          │
│                                               │
│  libsoc_adapter driver: read                  │
│       │                                        │
│       ▼                                        │
│  receiver worker: skynet.send(CAN-FD, recv)    │
│       │                                        │
│       ▼                                        │
│  dispatcher:validate_message(channel, msg)     │
│  ┌─ 解析 CAN ID (frame_id/trans_id/src_id...)  │
│  └─ 缓存 message_maps[src_id][trans_id][frame] │
│       │                                        │
│       ▼                                        │
│  dispatcher:dispatch_monitor() [协程]          │
│  ┌─ 检查帧完整性 (0~last_frame 全部到齐)       │
│  ├─ 完整 → 移入 message_dispatched 队列        │
│  └─ 超时 → 丢弃并告警                           │
│       │                                        │
│       ▼                                        │
│  dispatcher:dispatch() [协程]                   │
│  ┌─ 读首帧首字节获取 cmd                       │
│  └─ 查找 message_handlers[cmd] 并调用          │
│       │                                        │
│       ▼                                        │
│  data_mgmt:can_recv(can_id, channel, msgs)     │
│  ┌─ 过滤自身消息 (src_id == identifier)         │
│  ├─ unpack sync_property_payload               │
│  └─ process_recv_data(src_id, datas)           │
│       │                                        │
│       ▼                                        │
│  data_mgmt:process_recv_data()                 │
│  ┌─ JSON 解码 {SrcName, UpdateName, Data}      │
│  ├─ 匹配 property_sync 对象                    │
│  ├─ 二级索引缓存:                              │
│  │   property_collections[UpdateName][src_id]   │
│  │   [Interface][Property] = {value, tick}     │
│  └─ 发射 signal: DataSyncPropertyUpdated       │
│       │                                        │
│       ▼                                        │
│  D-Bus Signal: bmc.kepler.Managers.DataSync    │
│  .PropertyUpdated(Identifier, ObjectName,      │
│                   Interface)                   │
│  → 上层业务消费 (bmc_thermal/bmc_power 等)     │
└──────────────────────────────────────────────┘
```

### 4.2 TCP 属性/文件同步数据流

```
┌──────────────────────────────────────────┐
│  源 BMC (Sender Role)                     │
│                                           │
│  property_sync / file_sync                │
│       │                                    │
│       ▼                                    │
│  send_msg_func(datas)                     │
│  (根据通信类型在 initialize 时绑定)       │
│       │                                    │
│       ▼                                    │
│  sender:send_msg(datas, 'property'/'file')│
│  ┌─ 校验 identifier + 客户端可用性        │
│  └─ 按 send_type 分发                     │
│       │                                    │
│       ├── property ──────────────────┐    │
│       │                               ▼    │
│       │  sender:send_sync_property()       │
│       │  ┌─ DestinationFilter 过滤        │
│       │  ├─ 附加 Identifier               │
│       │  ├─ 对每个目标节点:                │
│       │  │   cnc_client:call_remote_       │
│       │  │   class_method('UpdateProperty')│
│       │  └─ 失败统计 + 日志限频 (30s)      │
│       │                                    │
│       └── file ──────────────────────┐    │
│                                       ▼    │
│  file_sync:send_sync_item()               │
│  ┌─ 先发 Head (文件元信息)                │
│  └─ 再按 32KB 分片发 Data (End 标记)      │
│       │                                    │
│       ▼                                    │
│  sender:send_sync_file()                   │
│  ┌─ DestinationFilter 过滤                │
│  └─ 对每个目标节点:                        │
│       cnc_client:call_remote_              │
│       class_method('UpdateFile')           │
│  ============ TCP Network ============     │
└──────────────────────────────────────────┘

┌──────────────────────────────────────────┐
│  目标 BMC (Receiver)                      │
│                                           │
│  receiver: CNC Server                     │
│  on_call_remote_class_method()            │
│       │                                    │
│       ├── 'UpdateProperty' ──────────┐    │
│       │                               ▼    │
│       │  sync_propery_callback(datas)      │
│       │  → data_mgmt:tcp_propery_recv()    │
│       │                                    │
│       └── 'UpdateFile' ──────────────┐    │
│                                       ▼    │
│  sync_file_callback(datas)                 │
│  → data_mgmt:tcp_file_recv()               │
│       │                                    │
│       ▼                                    │
│  data_mgmt:tcp_file_recv()                 │
│  ┌─ Head: 缓存文件元信息                   │
│  └─ Data: 拼接分片 (End=true 时处理)       │
│       │                                    │
│       ▼                                    │
│  data_mgmt:process_sync_data()             │
│  ┌─ 检查 /dev/shm 剩余空间                 │
│  ├─ 按文件类型处理:                        │
│  │   File → 写入 /dev/shm 临时文件         │
│  │   Dir  → 创建临时目录结构               │
│  │   Link → 处理软链接                     │
│  └─ 按 sync_type:                          │
│      AUTO → copy_file + chmod 覆盖目标     │
│      SEND → 仅 chmod 临时文件，发信号通知  │
│                                           │
│  ===================================       │
│  属性同步同 CAN-FD 的 process_recv_data 流程 │
└──────────────────────────────────────────┘
```

### 4.3 CAN-FD 心跳检测数据流

```
┌─────────────────────────────────────────┐
│  每个 BMC 节点 (全双工)                  │
│                                          │
│  heartbeat.send() [协程: 1000ms 间隔]    │
│  ┌─ 遍历所有可用 CAN 通道                │
│  ├─ 组装 heartbeat payload:              │
│  │   cmd=HEARTBEAT_REQ + identifier      │
│  └─ canbus_collection:send(payload, ch,  │
│     BOARDCAST)                           │
│       │                                   │
│       ▼                                   │
│  CAN BUS → 其他 BMC 节点                  │
│                                          │
│  heartbeat.recv(can_id, channel, msgs)   │
│  ┌─ 过滤自身 heartbeat (src_id == self)  │
│  ├─ 校验单帧消息                         │
│  └─ 记录: collections[src_id] =          │
│           {tick, times=0}                │
│                                          │
│  heartbeat.monitor() [协程: 3000ms 间隔] │
│  ┌─ 遍历 collections                     │
│  ├─ 检查: cur_tick - tick > 3000ms?      │
│  ├─ 超时 → times++                       │
│  └─ 递进告警:                             │
│      times >= 3  → RLOG (运行日志)        │
│      times >= 5  → 维护日志 (预留策略)    │
│      times >= 10 → ALARM 告警 (预留策略)  │
└─────────────────────────────────────────┘
```

### 4.4 CAN-FD 远程调用数据流

```
┌──────────────────────────────────────────────────┐
│  调试工具 (mdbctl)                                │
│       │                                           │
│       ▼                                           │
│  debug/remote_access:get_remote_properties()      │
│  (或 call_remote_method)                           │
│  ┌─ 解析 Target: "CAN:5/0"                        │
│  │   → protocol=CAN, address=5, channel=0         │
│  ├─ 参数校验                                       │
│  └─ 通过 mdb_service 查找 object 的 service/path   │
│       │                                           │
│       ▼                                           │
│  canbus/remote_access:get_prop(ch, dest, svc, ...)│
│  ┌─ 忙锁: if is_busy → return IS_BUSY             │
│  ├─ 组装请求 payload (分号分隔 key:value)          │
│  ├─ canbus_collection:send(req, ch, dest)          │
│  └─ 轮询等待响应 (100ms 步进, 3s 超时)            │
│       │                                           │
│  ================= CAN BUS ================       │
│       │                                           │
│       ▼ (远端 BMC)                                 │
│  remote_access:get_prop_recv()                     │
│  ┌─ 校验 dest_id == self.identifier               │
│  ├─ 解析参数: Service/Path/Interface/Properties    │
│  ├─ D-Bus: GetAllWithContext(interface)            │
│  ├─ 组装响应: prop1:value1,prop2:value2            │
│  └─ canbus_collection:send(rsp, channel, src_id)   │
│       │                                           │
│  ================= CAN BUS ================       │
│       │                                           │
│       ▼ (本地)                                     │
│  remote_access:get_prop_return_recv()              │
│  ┌─ 校验 dest_id == self.identifier               │
│  ├─ 解析 key:value 对                             │
│  └─ 写入 response_property                         │
│       │                                           │
│       ▼                                           │
│  轮询循环检测到 response_property 非空             │
│  → 返回结果, 释放忙锁                              │
└──────────────────────────────────────────────────┘
```

## 5. 依赖关系

```
← bmc_datasync.debug.service       (MDB 调试服务基类，可选依赖 pcall require)
← bmc_datasync.service             (MDB 服务基类，自动生成)
← canbus.collection                (CAN 通道集管理)
← canbus.definition                (CAN 协议常量定义)
← canbus.dispatcher                (CAN 消息帧重组与分发)
← canbus.heartbeat                 (CAN 心跳检测)
← canbus.instance                  (CAN 单通道驱动封装)
← canbus.protocol                  (CAN 协议适配层)
← canbus.remote_access             (CAN 同步远程调用)
← cjson                            (JSON 编解码)
← debug.can_channel                (调试-CAN通道操作)
← debug.collection                 (调试-命令路由)
← debug.remote_access              (调试-远端访问)
← errno.h                          (C 扩展错误码)
← file_intf                        (C 扩展 inotify 文件监控)
← glib-2.0/glib.h                 (C 扩展 glib 工具)
← lauxlib.h                        (Lua C API 辅助)
← libsoc_adapter.canbus            (SOC CAN 硬件驱动适配)
← lua.h / lualib.h                 (Lua C API)
← mc.bitstring                     (二进制打包/解包)
← mc.class                         (OOP 类框架)
← mc.cnc.client                    (TCP 客户端，可选依赖 pcall require)
← mc.cnc.server                    (TCP 服务端，可选依赖 pcall require)
← mc.context                       (D-Bus 上下文)
← mc.logging                       (日志框架)
← mc.mdb                           (MDB 对象模型)
← mc.mdb.micro_component.debug     (debug dump 注册)
← mc.mdb.micro_component.reboot    (reboot 回调注册)
← mc.mdb.object_manage             (MDB 对象生命周期管理)
← mc.service_app_base              (服务应用基类)
← mc.signal                        (信号/槽机制)
← mc.singleton                     (单例模式)
← mc.utils                         (通用工具函数)
← messages.base / messages.custom  (错误消息)
← skynet                           (skynet 协程框架)
← sd_bus                           (D-Bus 总线)
← utils.core                       (文件/系统工具)
← utils.file                       (文件操作与安全检查)
← utils.vos                        (VOS 系统接口: tick/time)
```

### 下游消费者

- **bmc_health**：通过 D-Bus PropertyUpdated 信号接收远端 BMC 健康状态属性变更
- **bmc_thermal**：通过 D-Bus PropertyUpdated 信号接收远端 BMC 温度/风扇属性变更
- **bmc_power**：通过 D-Bus PropertyUpdated 信号接收远端 BMC 电源属性变更
- **bmc_fru**：通过 D-Bus PropertyUpdated 信号或文件同步接收远端 FRU 数据
- **bmc_daemon**：通过心跳告警感知远端 BMC 在线状态
- **bmc_update**：通过文件同步接收固件更新文件
- **任何通过 mdbctl 使用 debug 接口的运维工具**：通过 RemoteAccess 接口获取远端属性或调用远端方法

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| CANMgmt.Identifier | 255 | U8 | CAN 设备标识，用于在 CAN 协议传输时标识消息的来源和目的节点，在 CAN 设备管理域内唯一。值为 255 时表示无效/未初始化，内部映射为 0 |
| CANMgmt.Channels | 无 | U8[] | CAN 设备管理的可用总线集合，数组中每个元素表征一个可用的 CAN 设备总线通道，如 [0, 1] 表示 CAN0 和 CAN1 通道可用 |
| CANMgmt.Enabled | false | Boolean | CAN 设备管理的使能标识，true：使能 CAN 通道（初始化驱动+启动监听），false：禁用（跳过所有 CAN 相关初始化） |
| DataSync.CommunicationType | 0 | U8 | 数据同步的通信类型，0：CAN-FD（机箱内总线），1：TCP（跨机箱网络）。此值决定后续所有同步通道的初始化流程 |
| PropertySync.SyncMode | 0 | U8 | 属性同步模式，0：实时同步（监听 D-Bus PropertiesChanged 信号，增量推送），1：周期性同步（定时轮询 Get，全量推送） |
| PropertySync.SyncInterval | 5 | U8 | 属性同步间隔（仅周期性同步时使用），单位：秒，取值范围 5~60，越界值自动校正为边界值 |
| PropertySync.TTL | 0 | U32 | 同步数据的生存时间，超过后属性被标记为 expired（数据不删除），单位：秒。0：表示不限制。当 TTL 小于 SyncInterval 时，自动校正为 3 倍 SyncInterval |
| PropertySync.SyncObjectName | "" | String | 待同步的目标 D-Bus 对象，JSON 格式 {"Service":"xxx","Path":"xxx"}。实时模式下用于 namespace 匹配 PropertiesChanged 信号，周期模式下用于 Get 属性值 |
| PropertySync.SyncObjectItems | 无 | Array | 待同步接口与属性列表，每项为 {"Interface":"xxx","Properties":["prop1","prop2"]}。空接口/空属性列表/非 string 类型视为无效配置 |
| TCPMgmt.Enabled | false | Boolean | TCP 同步使能状态，true：使能 TCP 同步功能（根据 SyncRole 决定创建 sender 或 receiver），false：禁用（销毁已有连接） |
| TCPMgmt.Identifier | 255 | U8 | BMC 节点标识，在 TCP 协议传输中标识消息来源和目的节点，需在同步域内保持唯一 |
| TCPMgmt.Address | "" | String | 当前 BMC 节点的 IPv4 通信地址，用于创建 TCP 服务端绑定地址 |
| TCPMgmt.Port | 51000 | U16 | 当前 BMC 节点的 TCP 通信端口，与 Address 拼接为 tcp://ipv4:addr:port:1 格式的服务地址 |
| TCPMgmt.SyncRole | 0 | U8 | TCP 同步角色，0：接收者（仅创建 CNC 服务端接收数据），1：发送者（创建 CNC 客户端发送数据，同时也会创建服务端接收其他节点的数据） |
| SyncDestination.Address | "" | String | 目标 BMC 节点的 IPv4 通信地址，配置后 sender 会为该地址创建 CNC 客户端 |
| SyncDestination.Port | 51000 | U16 | 目标 BMC 节点的 TCP 通信端口，与 Address 拼接为目标连接地址 |
| SyncDestination.DestinationFilter | 0 | U8 | 目标地址的数据过滤策略，0：同步属性与文件（无过滤），1：仅同步属性（跳过文件同步），2：仅同步文件（跳过属性同步） |
| FileSync.SyncFileList | "" | String[] | 需要同步的文件路径列表，路径会做安全检查（shell 特殊字符检测、--checkpoint 注入检测） |
| FileSync.SyncMode | 0 | U8 | 文件同步模式，0：实时同步（基于 inotify 的文件变更监控，每 5s 收集变更批量发送），1：周期性同步（定时全量扫描发送） |
| FileSync.SyncInterval | 5 | U8 | 文件同步间隔（仅周期性同步时使用），单位：秒，取值范围 5~60，越界默认取 5 |
| FileSync.SyncType | 1 | U8 | 文件同步落盘策略，0：自动覆盖（接收后直接 copy_file+chmod 覆盖目标文件），1：回调通知（接收后写入临时目录并仅 chmod，通过文件同步完成的回调信号通知上层业务自行处理） |

## 7. 已实现创新点

**1. 双传输通道统一抽象，业务逻辑与传输解耦** [PATENT:dual-transport-abstraction]

属性同步引擎（property_sync）和文件同步引擎（file_sync）不直接依赖 CAN 或 TCP 底层细节，而是通过 `send_msg_func` 函数指针在初始化阶段根据 `CommunicationType` 动态绑定。CAN 模式下绑定 `protocol.send_msg`（bitstring 打包 + CAN 广播），TCP 模式下绑定 `sender.send_msg`（CNC RPC 调用）。接收端同理，`data_mgmt:register()` 中根据通信类型注册不同的数据回调。这种设计使得上层同步逻辑完全复用，新增传输通道只需实现 `send_msg_func` 接口即可集成。

**2. CAN-FD 帧分片/重组与超时丢弃机制** [PATENT:canfd-frame-reassembly]

在 CAN-FD 64 字节单帧约束下，`canbus_instance` 在发送端将消息按 64 字节分片（不足补空格），`canbus_dispatcher` 在接收端通过三级哈希表 `message_maps[src_id][trans_id][frame_id]` 缓存分片帧。`dispatch_monitor` 协程每 50ms 检查一次帧完整性（从 frame_id=1 到 last_frame 逐帧检查）和超时状态（超过 500 ticks 未完整则丢弃），实现了在不可靠 CAN 总线上的可靠多帧消息传输。

**3. CAN-FD 同步阻塞式远程调用（RPC over CAN）** [PATENT:sync-rpc-over-can]

在异步 CAN 总线上实现了同步阻塞式的 D-Bus 远程属性获取（GetRemoteProperties）和方法调用（RemoteCall）。通过忙锁（is_busy 互斥标记）+ skynet.sleep 轮询（100ms 步进）等待响应，配合请求/响应命令字匹配和超时控制（属性 3s，方法 5s），实现了类 RPC 的调用体验。参数采用分号分隔 key:value 文本协议编码，JSON 参数类型自动转换（signature 中非 's' 位置自动转 number）。

**4. 三级递进心跳告警与去抖动机制** [PATENT:tiered-heartbeat-alarm]

心跳监控采用三级阈值递进告警：3 次超时触发 RLOG 运行日志（日常监测），5 次超时触发维护日志（预留业务策略扩展点），10 次超时触发 ALARM 告警（预留告警上报）。通过 `vos_tick_get` 时间戳比对而非简单的计数器，避免了对瞬时网络波动的误报。每级告警通过 `is_running/is_maintenance/alarmed` 布尔标记确保同级别告警仅触发一次。

**5. Inotify 实时文件同步与多态文件类型处理** [PATENT:inotify-realtime-file-sync]

通过 C 扩展（`l_file_intf.c`）封装 Linux inotify，在独立线程中监控文件变更事件（IN_MODIFY | IN_DELETE_SELF），每 5s 批量收集变更列表避免事件风暴。文件类型采用三态多态处理：普通文件（rb 读取内容 + 权限）、软链接（readlink 获取目标路径，同步链接关系）、目录（递归遍历子目录结构信息）。文件大小限制 50MB，传输采用 Head（元信息）+ Data（32KB 分片，End 标志）两段式协议。

**6. TTL 数据老化与过期标记而非删除策略** [PATENT:ttl-soft-expiry]

同步属性数据缓存采用软过期策略——超时的属性仅标记 `expired = true` 而不删除，通过 RPC 查询时返回 `Expired` 状态字段，上层业务可据此判断数据新鲜度。TTL 值智能校正：当配置的 TTL 小于 SyncInterval 时自动设为 3 倍 SyncInterval，防止因配置错误导致所有同步数据全部过期。

**7. MDB 对象时序自适应注册机制** [PATENT:adaptive-object-registration]

由于 MDB 各配置对象的创建顺序不确定（CANMgmt/TCPMgmt 可能晚于 PropertySync/SyncDestination），`datasync_service` 采用缓存-延迟注册模式：通过 `cache_obj` 表缓存先到达的对象，待依赖对象就绪后通过 `cache_register` 批量回调注册。`communication_type` 决定后续分支（CAN 仅处理 CANMgmt+PropertySync，TCP 处理 TCPMgmt+SyncDestination+FileSync+PropertySync），避免运行时重复判断通信类型。

## 8. 设计局限与改进方向

### 当前局限

1. **CAN-FD 远程调用仅支持同步阻塞模式**：`get_prop` 和 `call` 均通过忙锁 + 轮询等待实现，同一时刻仅允许一个远端调用进行中。在高并发调试场景下，后续调用会因 `IS_BUSY` 直接失败，需调用方自行重试。缺少异步回调或请求队列机制。

2. **属性同步的实时模式依赖 D-Bus 信号可靠性**：`sync_realtime` 基于 PropertiesChanged 信号，若 D-Bus 信号丢失（如总线拥塞），该属性变更将永久丢失，周期同步可能延迟发现。建议增加信号序列号校验或定期对账机制。

3. **TCP 文件传输无断点续传**：文件分片传输若在中途断开（节点重启、网络闪断），接收端通过 `file_collections[identifier]` 的 nil 检测直接丢弃不完整数据，不会请求对端从断点重传。大文件场景下可能导致传输效率低下。

4. **心跳告警预留策略未实现**：MAINTENANCE 日志和 ALARM 告警层的实际业务策略（如切换到备用链路、触发告警上报）代码中标记为 `NOTE: to be fixed by specified business strategy`，当前仅为预留扩展点。

5. **CNC 重连策略粗暴**：TCP sender/receiver 创建时采用 10 分钟内重试 60 次的固定策略，重连期间所有同步数据丢失。缺少指数退避、连接池预热、本地缓存暂存等更精细的容错机制。

6. **CAN Identifier 255 的特殊语义硬编码**：多处代码将 255 硬编码为"无效/未初始化"标识，且与 0 存在映射关系。若未来标识范围扩展，修改将涉及多处散落的魔数。

7. **属性同步频率异常检测阈值固定**：每分钟 60 次的阈值是经验值，未根据实际场景（如风扇转速在调速期间确实会高频变化）进行可配置化，可能导致正常高频属性变更产生误告警。

8. **TCP destination 地址变更重建无防抖**：Address/Port 属性变更时会立即销毁并重建客户端/服务端，频繁变更场景下可能造成连接震荡。缺少 debounce 或延迟重建机制。

### 改进方向

1. **CAN 远程调用异步化**：引入请求 ID 映射和回调注册机制，支持并发多个远端调用，通过请求 ID 匹配响应而非全局忙锁。参考 TCP sender 的 cnc_client_list 模式，每个目标地址维护独立的请求队列。

2. **增加属性同步序列号与对账**：在 property_sync 的 payload 中增加单调递增的序列号，接收端可检测序列号跳跃判断丢包。周期同步时可触发缺失数据的补拉。

3. **文件传输断点续传**：传输中断后，接收端保留已接收的分片数据，发送端支持从指定偏移量重传。可结合 Head 中的 length 信息计算传输进度。

4. **心跳告警策略插件化**：将心跳超时后的处理逻辑（运行日志/维护日志/告警）从硬编码回调改为可注册的策略插件，允许不同业务按需定制（如切换到备用 CAN 通道）。

5. **TCP 连接管理优化**：增加指数退避重连、本地缓存队列（断连期间暂存待同步数据）、健康检查探活、多通道负载均衡等企业级特性。

6. **配置魔数集中管理**：将 Identifier 255 映射为 0 的规则、心跳三级阈值、文件大小上限等魔数提取到 constants 或 definition 模块的统一配置区，便于全局调整。

7. **属性变更频率阈值可配置**：将每分钟 60 次的阈值作为 PropertySync 的可选配置项（如 MDB 增加 AbnormalFrequencyThreshold 属性），支持不同同步对象独立设置。
