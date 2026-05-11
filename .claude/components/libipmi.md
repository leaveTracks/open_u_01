---
component: libipmi
layer: mds_framework
category: 工具/适配
deps: [algorithm, any, arpa/inet.h, atomic, bt, cerrno, channel_context.h, chrono, condition_variable, cpp_wrapper.h]
consumed_by: [bmc.kepler.ipmi, bmc内容业务组件 (通过RPC分发), Lua主程序 (通过lua_wrapper)]
primary_lang: [c/cpp]
---

# libipmi -- 多传输介质IPMI协议栈基础库

## 1. 职责概述

libipmi 是 openUBMC 中 IPMI（Intelligent Platform Management Interface）协议栈的基础动态库（`libipmi.so`），为上层业务提供统一的 IPMI 消息收发能力。

核心职责包括：

1. **多传输介质抽象**：通过 Driver-Protocol-Service 三层抽象架构，屏蔽 BT（Block Transfer）、IPMB（I2C/SMBus）、IPMB over Ethernet 三种物理传输介质的差异，对上层暴露一致的 `send_request` / `route_request` 接口。
2. **消息分发与过滤**：`ServiceManager` 作为中央调度器，负责将来自物理设备的 IPMI 请求消息通过过滤器链（路由过滤/防火墙/锁定）校验后，经由 D-Bus RPC 分发到对应的业务处理组件（`bmc.kepler.CmdInfo.Process`），并将处理结果打包为 IPMI 响应写回设备。
3. **通道管理与请求匹配**：`ChannelContext` 为每条物理通道维护独立的消息队列、`pending_requests` 映射（基于 `std::promise/future` 的异步模型）和超时检测线程，通过消息 ID 低 1-bit 掩码匹配实现请求-响应对应。
4. **桥接转发**：支持跨服务/跨接口的 IPMI 消息桥接，允许从一个协议介质接收的请求转发到另一个协议介质，并回传桥接响应（通过 LUN=2 标识桥接消息）。
5. **性能监控**：`PerformanceMonitor` 提供通道级、服务级、全局三级性能统计（请求/响应计数、平均/最大/最小延迟微秒）。
6. **双语言绑定**：提供 C++ (`IpmiCppWrapper`) 和 Lua (`luaopen_ipmi_wrapper`) 两套包装接口，C++ 侧通过模板工厂 `create_generic_service` 自动创建 Driver+Service 组合，Lua 侧通过注册表和 metatable 维护 `ServiceManager` 单例。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `IpmiCppWrapper::get_instance()` | 内部C++消费者 | C++ 函数调用 | 获取单例包装器，封装 ServiceManager 全部功能 |
| `IpmiCppWrapper::route_request(data)` | 内部C++消费者 | C++ std::future | 将 IPMI 请求字节数组路由到业务处理组件，返回 `future<IPMIMessage>` |
| `IpmiCppWrapper::send_request(service, if_id, data, timeout)` | 内部C++消费者 | C++ std::future | 向指定服务的指定接口发送 IPMI 请求并等待响应 |
| `IpmiCppWrapper::bridge_request(...)` | 内部C++消费者 | C++ 同步 | 跨服务桥接转发 IPMI 请求 |
| `IpmiCppWrapper::add_filter(type, enabled)` | 内部C++消费者 | C++ 同步 | 添加 routing/firewall/lockdown 过滤器 |
| `luaopen_ipmi_wrapper(L)` | Lua 主程序 | Lua C API | 注册 ipmi wrapper 模块，返回包含 `get_instance` 函数的 module table |
| `l_servicemanager_route_request(L)` | Lua 主程序 | Lua C API | 路由 IPMI 请求到业务处理，返回响应字节串；失败返回 `nil, errmsg` |
| `l_servicemanager_send_request(L)` | Lua 主程序 | Lua C API | 向指定服务/接口发送 IPMI 请求，返回响应字节串 |
| `l_servicemanager_register_service(L)` | Lua 主程序 | Lua C API | 按服务名(bt_service/ipmb_service/ipmbeth_service)注册服务和驱动 |
| `l_servicemanager_add_channel(L)` | Lua 主程序 | Lua C API | 为已注册服务添加协议通道(BT/IPMB/IPMBEth) |
| `ServiceManager::get_instance()` | 框架内部 | C++ 单例 | 返回 `bmc.kepler.ipmi` 服务管理器的全局单例 |
| `IService::send_request(if_id, data, timeout)` | 通道调用方 | C++ 虚接口 | 抽象服务发送请求接口，各传输服务具体实现 |
| `ChannelContext::send_message(data, type, timeout)` | 服务层 | C++ 同步 | 将 IPMIData 封装为 IPMIMessage 投入发送队列 |

## 3. 内部模块

E:\openUBMC2\libipmi\include/
    ├── channel_context.h  # [h] 通道上下文：每个物理通道的消息处理核心。拥有独立的收发队列、pending_requests映射(promise/future)、超时检测，以两个线程(process_msg_loop / read_dev_data_loop)驱动消息的序列化发送、反序列化接收和请求超时管理。通过 MessageMatcher 匹配请求-响应对，支持 LUN=2 的桥接消息路由回源服务。
    ├── format.h  # [h] 格式化工具：模板函数 format(fmt, args...) 使用 snprintf 将可变参数格式化为 std::string，统一错误消息构造方式。设计意图是避免散布在各模块中的裸 char buffer 和 snprintf 调用。
    ├── message.h  # [h] IPMI 消息模型：包括 IPMIHeader(标准IPMI头)、IPMIData(头部+payload)、IPMIMessage(完整的消息对象，含唯一ID/接口ID/类型/状态/时间戳/统计/上下文)、MessageStat(消息统计结构)、IPMIContext(基于 std::any 的类型安全键值上下文，支持序列化/反序列化过程中的协议特定元数据传递)、MessageMatcher(抽象消息匹配器接口)。
    ├── protocol.h  # [h] 协议抽象接口 IProtocol：定义 serialize/deserialize/validate/get_protocol_type/set_channel_id/reset 纯虚方法。每种传输介质(BT/IPMB/IPMBEth)各自实现，负责将标准 IPMIHeader+payload 转换为介质特定帧格式并校验。
    ├── service.h  # [h] 服务抽象接口 IService：定义 init_driver/start/stop/add_channel/remove_channel/send_request/bridge_request 及统计查询纯虚方法。以"服务"为单位管理同质传输通道集合(如多个BT通道归一个BtService管理)，共享同一个 Driver 和 PerformanceMonitor 实例。
    ├── service_manager.h  # [h] 中央调度器 ServiceManager：继承 mc::engine::service 框架基类，单例模式。管理 services_ 注册表、filters_ 过滤器链、route_queue_ 消息队列。processing_thread 线程从队列取消息->apply_filters->dispatch_to_app(RPC)->pack_response。支持 bridge_request/bridge_response 跨服务转发，通过 D-Bus bus_ 调用 bmc.kepler.CmdInfo.Process 进行业务分发。
    ├── driver.h  # [h] 驱动抽象接口 IDriver：定义 open/close/check_readable/read/write/is_ready/set_data_callback 纯虚方法。封装对字符设备文件的 ioctl/read/write 操作，通过 interface_id 区分多通道。
    ├── filter.h  # [h] 过滤器系统：IMessageFilter 抽象基类 + RoutingFilter(共享内存路由匹配/IPMI命令路由，含 RoutingResult 子结构)/FirewallFilter(黑白名单安全策略)/LockdownFilter(全局锁定模式)三种内置实现。设计意图是实现策略模式的消息过滤链，任一过滤器拒绝(返回true)则消息被拦截。
    └── stats.h  # [h] 性能监控 PerformanceMonitor：ChannelStats/ServiceStats/GlobalStats 三级结构，各含 req_count/resp_count/total_duration_us/avg/max/min。所有统计字段使用 std::atomic<uint64_t> 保证无锁读写的线程安全。

E:\openUBMC2\libipmi\src\
    ├── channel_context.cpp  # [c/cpp] 通道上下文实现：包含 ConcreteMessageMatcher(内联定义)、send_message(创建promise/future对、分REQUEST入pending、RESPONSE直接入队列)、process_msg_loop(主循环: 处理发送/接收/超时检测)、process_send_data(从send_queue_出队->serialize->driver->write)、process_receive_data(从recv_queue_出队->REQUEST则route到ServiceManager、RESPONSE则匹配pending_requests并set_value、桥接响应则通过ServiceManager回传)、check_request_timeout(遍历request_times_超时则set_exception)、read_dev_data_loop(驱动可读检测->read->deserialize->压入recv_queue_)、get_message_type(通过netfn最低位判断请求/响应)。
    ├── message.cpp  # [c/cpp] 消息模型实现：构造时从IPMIHeader字段(seq/cmd/netfn/interface_id)合成唯一message_id、is_msg_matched(低1-bit掩码匹配，使请求/响应netfn差1仍能匹配)、generate_match_key(生成字符串键)。
    ├── service_manager.cpp  # [c/cpp] 中央调度器实现：SERVICE_MANAGER_NAME="bmc.kepler.ipmi"、MAX_FILTERS=16。register_service/unregister_service(get_service(加锁map操作)、add_filter/remove_filter(set_filter_enabled(过滤器管理)、route_request(promise/future入队+notify_one)、send_request/bridge_request(委托给具体IService)、processing_thread(循环从route_queue_取消息->apply_filters->dispatch_to_app->pack_response)、apply_filters(遍历filters_链，任一filter()返回true即拒绝)、dispatch_to_app(从RoutingFilter获取路由结果->通过bus_.timeout_pcall调用bmc.kepler.CmdInfo.Process RPC)、pack_response(从原始请求填充IPMIHeader swap地址/序列/lun组成响应)。
    └── stats.cpp  # [c/cpp] 性能监控实现：update_channel_stats/service_stats/global_stats(按消息类型更新计数、更新duration触发max/min/avg计算)、update_request_duration(各Stats内部:原子累加total、更新max/min、重算avg)、get_*_stats(格式化输出字符串)。

E:\openUBMC2\libipmi\src\bt\
    ├── driver_bt.h  # [h] BT驱动声明：BtDriver 继承 IDriver，通过 ioctl(BT_CMD_READ/BT_CMD_WRITE/BT_CMD_INIT/BT_CMD_FREE/BT_CMD_SETATN) 操作 /dev/ipmi/bt 设备文件。BtBufferInfo 结构含 timeout/buffer/size/bt_id。支持 set_atn 中断通知。
    ├── protocol_bt.h  # [h] BT协议声明：BTHeader(data_len/netfn_lun/seq/cmd)，SWID=0x61。BTProtocol 继承 IProtocol，支持重试次数和超时配置。
    ├── service_bt.h  # [h] BT服务声明：BtService 实现 IService，管理多个 BtDriver 下的 BT 通道，持有 bridged_response_queue_ 用于桥接响应缓存。
    ├── driver_bt.cpp  # [c/cpp] BT驱动实现：open(O_RDONLY)，ioctl(BT_CMD_INIT/READ/WRITE/SETATN)，READ_TIMEOUT 1000ms，WRITE_TIMEOUT 50ms，MAX_BUFFER_SIZE 256。
    ├── protocol_bt.cpp  # [c/cpp] BT协议实现：serialize将IPMIHeader转为BTHeader帧(不含chksum1/chksum2的简化格式)，deserialize从BTHeader还原IPMIHeader(dest_addr=0x20固定BMC地址)。
    └── service_bt.cpp  # [c/cpp] BT服务实现：add_channel(若service已运行则立即start通道)，cache_bridged_response(入队列+触发set_atn中断)，send_request(查找channel->send_message)。

E:\openUBMC2\libipmi\src\ipmb\
    ├── driver_ipmb.h  # [h] IPMB驱动声明：IpmbDriver 继承 IDriver，支持多通道(MAX_IPMB_NUM=4)，IpmbBufferInfo/IpmbInitMsg/IpmbAddrMsg 等丰富的 ioctl 消息结构，支持 init/reset/get_addr/set_addr/get_enable/set_enable/get_status/get_scl/set_scl/get_prer/set_prer，可精细控制 I2C 总线参数。
    ├── protocol_ipmb.h  # [h] IPMB协议声明：IPMBProtocol 继承 IProtocol，含 checksum 校验和验证逻辑。
    ├── service_ipmb.h  # [h] IPMB服务声明：IpmbService 实现 IService，结构与 BtService 对称。
    ├── driver_ipmb.cpp  # [c/cpp] IPMB驱动实现：open(O_RDWR)，大量 ioctl 命令(IPMB_CMD_INIT/READ/WRITE/GET_ADDR/SET_ADDR/GET_STATUS/SET_ENABLE/GET_ENABLE/RESET/SET_SCL/GET_SCL/SET_PRER/GET_PRER共14条)，check_readable 通过 IPMB_CMD_CHECK 可批量检测多通道。
    ├── protocol_ipmb.cpp  # [c/cpp] IPMB协议实现：serialize 直接拷贝 IPMIHeader + payload(IPMB帧与原始IPMI格式一致)，deserialize 同样直接拷贝，validate 通过 calculate_checksum(二补数校验和)验证两个校验和字节。
    └── service_ipmb.cpp  # [c/cpp] IPMB服务实现：结构与 BtService 对称，无 ATN 中断机制。

E:\openUBMC2\libipmi\src\ipmb-eth\
    ├── driver_ipmb_eth.h  # [h] IPMB over Ethernet 驱动声明：IpmbEthDriver 继承 IDriver，使用 AF_PACKET raw socket + IPMI_ETH_TYPE(0x9600) 自定义以太帧类型。IpmbethIfInfo 支持双端口冗余，IpmbethFrame 定义完整以太帧结构(含 MAC/type/bus/len/data)。
    ├── protocol_ipmb_eth.h  # [h] IPMB-Eth协议声明：IPMBEthHeader 含 ipmbeth_idx/port_id/MAC/type/bus/lun 等字段，IPMBETH_HEADER_SIZE 动态计算。同时支持 checksum 校验。
    ├── service_ipmb_eth.h  # [h] IPMB-Eth服务声明：IpmbEthService 含 IpmbethInfo(含双端口 PortInfo/active_port_id/slave_addr/dest_addr 列表)，CH_ID=0x8 固定通道ID。
    ├── driver_ipmb_eth.cpp  # [c/cpp] IPMB-Eth驱动实现：create_raw_socket(socket(AF_PACKET, SOCK_RAW, htons(IPMI_ETH_TYPE)))绑定到指定网络接口，get_if_index 通过 ioctl(SIOCGIFINDEX) 获取接口索引，read 通过 recvfrom 接收帧，write 通过 sendto 发送帧，collect_socket_fd 支持 select/poll 模式。
    ├── protocol_ipmb_eth.cpp  # [c/cpp] IPMB-Eth协议实现：serialize/deserialize 封装/解析 IpmbethFrame，validate 验证帧长度>=头部大小+checksum。
    └── service_ipmb_eth.cpp  # [c/cpp] IPMB-Eth服务实现：支持双端口冗余(start 时 bind 两个 socket_fd)，结构与 BtService/IpmbService 一致。

E:\openUBMC2\libipmi\src\wrapper\
    ├── cpp_wrapper.h  # [h] C++ 包装类声明：IpmiCppWrapper 单例，持有 ServiceManager* 指针懒加载。提供与 ServiceManager 一一对应的包装方法，额外提供方便的 add_channel 和 register_service(自动创建Driver+Service组合)。
    ├── lua_wrapper.h  # [h] Lua 包装声明：14个 l_servicemanager_* 函数 + 模块入口 luaopen_ipmi_wrapper。
    ├── cpp_wrapper.cpp  # [c/cpp] C++ 包装实现：service_creators 映射表(bt_service/ipmb_service/ipmbeth_service)->模板工厂 create_generic_service<Driver,Service>。register_service 先检查已存在服务则仅 re-init_driver，否则新建注册。各方法加 try-catch + elog 异常保护。
    └── lua_wrapper.cpp  # [c/cpp] Lua 包装实现：SERVICE_MANAGER_REGISTRY_KEY 在 Lua 注册表维护全局单例。service_creators 映射表同 C++。register_service 支持从 Lua table 读取配置字典。route_request/send_request 返回 `payload, nil` 或 `nil, errmsg` 双返回值错误模式。metatable 方法表 luaL_setfuncs 注册全部方法，模块导出 `get_instance` 函数。

### channel_context.h
- **设计意图**：ChannelContext 是整个消息处理的核心引擎。它封装了"一根物理通道"的完整生命周期和消息流转——从驱动读取原始字节、经过协议反序列化、识别消息类型（请求/响应/事件），到匹配请求-响应对并设置 promise 完成异步通知，再到将响应序列化后写回驱动。通过 `std::promise/future` 机制将异步 IO 封装为同步调用接口，通过 `message_id` 低 1-bit 掩码匹配实现请求和响应的自动关联。两个独立线程（消息处理循环 + 设备读取循环）将收/发/超时检测解耦，避免 IO 阻塞影响消息处理。

### format.h
- **设计意图**：提供一个极简的跨模块格式化函数，统一 libipmi 内部所有异常消息和日志字段的构造方式。避免各模块中散布 `char buf[N]; snprintf(buf, N, ...)` 的重复模式，同时保证输出字符串的生命周期安全（返回值而非传出参数）。

### message.h
- **设计意图**：IPMI 消息的统一建模层。IPMIData 承载标准 7 字节 IPMI 头 + 可变 payload，IPMIMessage 在其上附加消息级元数据（唯一 ID、接口 ID、类型、状态、时间戳）。IPMIContext 基于 `std::any` 的键值容器作为序列化/反序列化过程中的上下文传递通道，使各协议层可以在不修改接口签名的情况下传递协议特定参数（如 seq、channel_id）。MessageMatcher 定义消息匹配的抽象接口，为未来支持更复杂的匹配策略（如多序列号窗口匹配）留下扩展点。

### service.h
- **设计意图**：IService 将"一类传输总线服务"抽象为统一接口，是连接上层 `ServiceManager` 和下层 `ChannelContext` 的中间层。通过服务聚合通道，支持一个 Driver 驱动多个 Channel（如多个 BT 通道共享一个 /dev/ipmi/bt 设备文件），共享 PerformanceMonitor。桥接接口（bridge_request/cache_bridged_response）支持跨协议服务转发，是 IPMI 桥接规范（LUN=2）的实现基础。

### service_manager.h
- **设计意图**：ServiceManager 是 libipmi 的控制中枢，承担消息总线和中央调度角色。作为 mc::engine::service 的子类，融入 openUBMC 框架的生命周期管理。通过 `route_queue_` + `cv_` 实现生产者-消费者模式解耦消息入队和处理；通过过滤器链（策略模式）将路由、安全和锁定逻辑分离为可插拔组件；通过 D-Bus RPC（`bus_.timeout_pcall`）实现与业务组件的松耦合通信。

### stats.h
- **设计意图**：PerformanceMonitor 提供 IPMI 协议栈的可观测性基础。三级统计粒度的设计允许精确定位性能瓶颈（单通道/单服务/全局），使用 `std::atomic<uint64_t>` 保证统计更新的无锁线程安全。ChannelStats 的 min_duration_us 初始化为 UINT64_MAX 确保首次比较的正确性。

### driver_bt.h
- **设计意图**：BtDriver 封装 Linux 内核 BT IPMI 驱动的字符设备接口。通过 ioctl 而非标准 read/write 进行操作，因为内核 BT 驱动提供了带超时的原子读写语义。set_atn 用于在桥接响应就绪时向设备发送注意信号（Attention），触发设备主动读取响应。

### protocol_bt.h
- **设计意图**：BTProtocol 实现 IPMI BT 协议的帧格式转换。BT 头部包含 data_len/netfn_lun/seq/cmd 四字段，与标准 IPMI 头有所差异（缺少 chksum1/chksum2 和地址字段）。serialize 将标准 IPMI 帧转为 BT 帧时会去除校验和字节（BT 层由硬件保证完整性）。seq_counter_ 使用 `std::atomic<uint8_t>` 保证序列号的线程安全自增。

### service_bt.h
- **设计意图**：BtService 作为 BT 协议的服务聚合层，管理多个 BtDriver 下的通道实例。特有设计包括 `bridged_response_queue_` 用于暂存来自其他服务的桥接响应，以及 cache_bridged_response 中自动触发 `driver_->set_atn(1)` 通知设备拉取响应。

### driver_ipmb.h
- **设计意图**：IpmbDriver 提供了远超基本读写的一整套 I2C/SMBus 控制接口（init/reset/addr/enable/status/scl/prer），覆盖 IPMB 总线初始化、地址配置、使能控制和物理层参数调优。丰富的 ioctl 消息结构体体现了 IPMB 驱动的精细控制能力——BMC 可以动态配置总线速率（100-400kbps）、从机地址和时钟参数。check_readable 通过 IPMB_CMD_CHECK 可同时检测最多 4 条通道的数据就绪状态。

### protocol_ipmb.h
- **设计意图**：IPMBProtocol 实现了与原始 IPMI 帧格式完全兼容的序列化/反序列化，这是因为 IPMB 协议本身就是 IPMI 消息在 I2C 总线上的直接承载。真正的附加价值在于 validate 中实现的二补数校验和验证——对 chksum1（前3字节）和 chksum2（payload 尾字节）分别计算 `(~sum)+1` 的二补数校验和，确保数据传输完整性。

### service_ipmb.h
- **设计意图**：IpmbService 与 BtService 设计对称，继承 IService 完整接口。主要的差异在于驱动层的功能集和桥接响应的通知机制（IPMB 无 ATN 信号，依赖 poll 方式）。

### driver_ipmb_eth.h
- **设计意图**：IpmbEthDriver 实现通过标准以太网帧传输 IPMI 消息的底层能力。使用 `AF_PACKET + SOCK_RAW` 原始套接字绕过 TCP/IP 协议栈，直接发送自定义以太类型（0x9600）的二层帧。`IpmbethIfInfo` 支持双端口冗余——每个 interface_id 可绑定两个物理网络接口作为主备。`ChannelIdentifier` 结构（ipmbeth_idx + port_id）用于在接收时区分不同逻辑通道。`IpmbethFrame` 包含完整以太帧结构（6字节目的/源MAC + 2字节类型 + bus/resv/len_h/len_l/res + data），最大 payload 248 字节。

### protocol_ipmb_eth.h
- **设计意图**：IPMBEthProtocol 负责标准 IPMI 帧与 IpmbEth 以太帧之间的双向转换。IPMBEthHeader 除了标准 IPMB 字段外附加了以太网所需的 MAC 地址、以太类型（0x9600）和 IPMBEth 特有的 uc_bus/uc_resv 控制字段。帧长度通过 uc_lun_h/uc_lun_l 高位/低位字节编码。

### service_ipmb_eth.h
- **设计意图**：IpmbEthService 管理以太网介质上的 IPMI 通信服务。特有结构 `IpmbethInfo` 维护通道的活跃端口选择（active_port_id）、从机地址和目的地址列表（支持多达 16 个目的地址），`PortInfo` 记录每个端口的 MAC 地址和故障持续时间（linking_fault_duration）用于故障切换决策。IPMB_ETH_CH_ID 固定为 0x8 作为通道标识。

### cpp_wrapper.h
- **设计意图**：IpmiCppWrapper 是对 ServiceManager 的功能增强包装层，而非简单的委托代理。其核心增值在于：1) 自动管理 ServiceManager 指针获取（懒加载单例）；2) `register_service` 方法封装了 Driver+Service 的创建模板工厂，调用者只需传入服务名、设备路径和配置即可自动完成全部初始化流程；3) `add_channel` 封装了 Protocol 的工厂创建逻辑；4) 所有方法均有异常保护，C++ 消费者无需关心底层 ServiceManager 的内部异常。`get_service_manager()` 私有方法统一处理 ServiceManager 实例获取和空指针检查。

### lua_wrapper.h
- **设计意图**：lua_wrapper 将 ServiceManager 的全部能力暴露给 Lua 脚本，使用标准 Lua C API 实现。关键设计选择：1) 通过 `LUA_REGISTRYINDEX` 中的 `SERVICE_MANAGER_REGISTRY_KEY` 存储 ServiceManager 单例指针（userdata + metatable），确保跨 require 调用的全局唯一性；2) `ServiceManagerPtr` 自定义 metatable 实现了 Lua 面向对象风格的方法调用（`sm:start()`）；3) 错误处理采用双返回值模式（成功返回数据，失败返回 `nil, errmsg`），符合 Lua 惯例；4) register_service 支持从 Lua table 解析配置字典传入 C++ 的 `mc::dict`，实现 Lua 侧配置驱动；5) `service_creators` 映射表与 C++ wrapper 共享相同的模板工厂策略，保持两端行为一致。

## 4. 数据流

### 场景一：上层请求下发到物理设备并等待响应

```
Lua/C++ 调用方
    │ send_request(service_name, if_id, data, timeout)
    ▼
ServiceManager
    │ get_service(service_name) → 查找服务
    ▼
IService (BtService/IpmbService/IpmbEthService)
    │ 查找 channels_[interface_id]
    ▼
ChannelContext
    │ send_message(data, REQUEST, timeout)
    │ 创建 IPMIMessage + std::promise/future 对
    │ pending_requests_[msg_id] = promise
    │ 推入 send_queue_
    ▼
process_send_data() 线程
    │ 从 send_queue_ 出队
    │ protocol_->serialize(data, ctx) → 介质特定帧格式
    │ driver_->write(if_id, raw_data, size) → ioctl/sendto
    ▼
物理设备 (BT/I2C/Raw Socket)
    │ ... 设备处理请求 ...
    │ 返回响应帧
    ▼
read_dev_data_loop() 线程
    │ driver_->check_readable(if_id) → 检测数据就绪
    │ driver_->read(if_id, buffer, size) → 读取原始字节
    │ protocol_->deserialize(raw_data, ctx) → IPMIData
    │ get_message_type(data) → netfn最低位判断 RESPONSE
    │ 推入 recv_queue_
    ▼
process_receive_data() 线程
    │ 从 recv_queue_ 出队
    │ 若 LUN==2: 通过 ServiceManager::bridge_response 回传源服务
    │ 否则: 遍历 pending_requests_ 匹配
    │   is_msg_matched(msg_id) → (msg_id & ~1ULL) 匹配
    │   匹配成功 → promise.set_value(response)
    ▼
调用方通过 future.get() 获取 IPMIMessage 响应
```

### 场景二：物理设备请求路由到业务组件处理并返回响应

```
物理设备
    │ 发送 IPMI 请求帧
    ▼
read_dev_data_loop() 线程 (同上读取流程)
    │ deserialize → IPMIData
    │ get_message_type → REQUEST
    │ 推入 recv_queue_
    ▼
process_receive_data() 线程
    │ 识别为 REQUEST 类型
    │ ServiceManager::route_request(message)
    ▼
ServiceManager::processing_thread()
    │ 从 route_queue_ 取消息
    │ apply_filters(message)
    │   遍历所有 IMessageFilter
    │     RoutingFilter: 从共享内存查询路由 → RoutingResult(service, path, req_idx, rsp_idx)
    │     FirewallFilter: 检查黑白名单(精确通道/模糊通道)
    │     LockdownFilter: 检查锁定状态
    │   任一 filter()==true → 消息被拦截
    │ dispatch_to_app(message)
    │   从 RoutingFilter 取 routing_result
    │   bus_.timeout_pcall(5s, {service, path, "bmc.kepler.CmdInfo", "Process",
    │                        "a{ss}ayay", dict{}, payload, ctx})
    │   → D-Bus RPC 调用业务组件
    │   接收响应 "ay" 字节数组
    │ pack_response(request, app_response)
    │   从请求头部 swap 地址/序列号/LUN 构造响应 IPMIData
    │   计算处理时长并更新统计
    │   promise.set_value(response_msg)
    ▼
ChannelContext 收到响应 → serialize → driver->write → 物理设备
```

### 桥接消息流

```
[源服务 A 的通道收到 LUN=2 的请求]
    │
    ▼
ChannelContext::process_receive_data()
    │ bridge_request → ServiceManager
    │
    ▼
ServiceManager::bridge_request(dest_service, dest_if_id, data)
    │ get_service(dest_service) → 转发到目标服务
    │
    ▼
[目标服务 B 的通道发送请求 → 设备处理 → 收到响应]
    │ 响应中 dest_lun=2
    │ bridge_src_infos_ 查找源(source_service, source_if_id)
    │ ServiceManager::bridge_response(src_service, src_if_id, response)
    │
    ▼
[源服务 A::cache_bridged_response(if_id, response)]
    │ 暂存入 bridged_response_queue_
    │ BtService: 触发 driver_->set_atn(1) 通知设备
    │
    ▼
[设备轮询/中断获取桥接响应]
```

## 5. 依赖关系

```
libipmi 依赖（编译期 + 运行期）：
  ├── libmcpp (mc/engine.h, mc/log.h, mc/dict.h, mc/dbus/sd_bus.h)
  │   └── openUBMC 框架核心：ServiceManager 继承 mc::engine::service，通过 mc::dbus::sd_bus 进行 D-Bus 通信，使用 mc::dict 传递配置，elog/ilog/wlog/dlog 日志
  ├── LuaJIT / Lua (lua.h, lauxlib.h, lualib.h)
  │   └── Lua 绑定层依赖，提供 luaopen_ipmi_wrapper 注册入口
  ├── D-Bus / GLib (dbus-1, glib-2.0)
  │   └── dispatch_to_app 通过 D-Bus 调用业务组件 RPC
  ├── libsomp (可选，enable_conan_compile 时)
  │   └── shm_tree/shared_memory.h：共享内存路由表和防火墙策略
  ├── Linux Kernel Headers
  │   ├── <fcntl.h>, <unistd.h> — 文件操作
  │   ├── <sys/ioctl.h> — BT 和 IPMB 驱动控制
  │   ├── <linux/i2c-dev.h> — I2C 设备操作
  │   ├── <sys/socket.h>, <net/if.h>, <linux/if_packet.h>, <net/ethernet.h> — IPMB-Eth raw socket
  │   └── <net/if.h>, <ifaddrs.h> — 网络接口信息
  └── C++ 标准库
      ├── <atomic> — 统计字段、序列号计数器、运行标志
      ├── <condition_variable>, <mutex>, <thread> — 线程同步
      ├── <future>, <chrono> — 异步请求/响应 + 超时
      ├── <any>, <optional> — IPMIContext 类型安全上下文
      ├── <queue>, <map>, <vector>, <memory> — 数据结构
      └── <functional> — DataAvailableCallback, MessageCallback

下游消费者（consumed_by）：
  ├── Lua 主程序 — 通过 luaopen_ipmi_wrapper 使用全部 ServiceManager 功能
  ├── bmc.kepler.CmdInfo 及同类业务组件 — 通过 D-Bus RPC 被 ServiceManager 调用处理 IPMI 命令
  ├── IPMI 命令实现模块 (sensor_reader, fru_manager, sel_manager 等) — 由 RoutingFilter 确定路由目标，间接被调用
  └── openUBMC 框架引擎 — ServiceManager 作为 mc::engine::service，生命周期受框架管理
```

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| meson_build | true | boolean | 是否为 Meson 构建环境，影响 install_dir 路径计算 |
| enable_conan_compile | false | boolean | 是否启用 Conan 编译模式。启用后会引入 libsomp 依赖，激活共享内存路由和防火墙（shm_tree/shared_memory）；否则 RunningFilter/FirewallFilter 使用桩实现放行 |
| tests | true | boolean | 是否构建 GTest 测试用例（单元测试 + BT/IPMB/IPMB-ETH 集成测试） |
| enable_coverage | false | boolean | 是否启用 gcov 代码覆盖率统计（会添加 --coverage 编译链接参数） |
| install_inc_dir | "include" | string | 头文件安装目标目录 |
| BUILD_TYPE | BUILD_TYPE_DT (桌面) / BUILD_TYPE_DEBUG (嵌入式debug) / BUILD_TYPE_RELEASE (嵌入式release) | 宏 | 编译类型宏，交叉编译时根据 buildtype 设为 DEBUG 或 RELEASE |
| LOGGING_PATH | "/usr/lib64/liblogging.so" (嵌入式) / "" (桌面) | 宏 | 日志库路径，桌面构建为空字符串 |
| SERVICE_MANAGER_NAME | "bmc.kepler.ipmi" | 常量 | ServiceManager 注册到 mc::engine 和 D-Bus 的服务名 |
| MAX_FILTERS | 16 | 常量 | 最大过滤器数量限制 |
| BT DEFAULT_READ_TIMEOUT_MS | 1000 | 常量 | BT 驱动读超时（毫秒） |
| BT DEFAULT_WRITE_TIMEOUT_MS | 50 | 常量 | BT 驱动写超时（毫秒） |
| BT MAX_BUFFER_SIZE | 256 | 常量 | BT 驱动最大缓冲区（字节） |
| IPMB DEFAULT_TIMEOUT_MS | 100 | 常量 | IPMB 驱动读写超时（毫秒） |
| IPMB MAX_BUFFER_SIZE | 255 | 常量 | IPMB 驱动最大缓冲区（字节） |
| IPMB MAX_IPMB_NUM | 4 | 常量 | IPMB 最大通道数 |
| IPMBETH ETH_TYPE | 0x9600 | 常量 | IPMB over Ethernet 自定义以太帧类型 |
| IPMBETH MAX_COUNT | 16 | 常量 | IPMB-Eth 最大接口数 |
| IPMBETH MAX_PORT_COUNT | 2 | 常量 | 每通道最大冗余端口数 |
| IPMBETH PAYLOAD_MAX_SIZE | 248 | 常量 | IPMB-Eth 帧最大 payload（字节） |
| IPMB_ETH_CH_ID | 0x8 | 常量 | IPMB-Eth 服务固定通道 ID |
| D-Bus RPC timeout | 5 秒 | 常量 | dispatch_to_app 中 D-Bus RPC 调用超时 |

## 7. 已实现创新点

1. **[PATENT:driver-protocol-service-triple]** 三层抽象架构——将每种 IPMI 传输介质分解为 Driver（字符设备 ioctl/raw socket 操作）、Protocol（帧序列化/反序列化/校验和验证）、Service（通道生命周期管理和桥接队列）三个独立层次。三者通过纯虚接口解耦，新增传输介质仅需实现这三个接口而不修改核心调度逻辑。相比传统的单体 IPMI 驱动，该架构支持在同一进程中同时运行 BT、IPMB、IPMB-Eth 三种异构通道，且共享统一的 ServiceManager 调度和过滤器链。

2. **[PATENT:promise-future-async-ipmi]** 基于 promise/future 的异步 IPMI 消息匹配——ChannelContext 使用 `std::promise<std::IPMIMessage>` 和 `std::future` 将异步 IO 封装为同步接口，通过 `message_id` 合成算法（`(if_id << 24) | (seq << 16) | (cmd << 8) | netfn`）和 `is_msg_matched`（低 1 bit 掩码忽略 netfn 的 req/rsp 差异）实现 O(n) 遍历匹配。该方案避免了传统回调嵌套地狱，同时利用 C++ 标准库的 future 异常传播机制统一处理超时和驱动错误。

3. **[PATENT:filter-chain-pipeline]** 链式过滤器管道——ServiceManager 采用职责链模式管理消息过滤器，按注册顺序依次执行 RoutingFilter（路由校验）、FirewallFilter（安全黑白名单）、LockdownFilter（全局锁定），任一返回 true 即拦截。过滤器支持运行时动态启用/禁用和增删，共享内存模式（enable_conan_compile）下的 FirewallFilter 实现了精确通道 + 模糊通道双 payload 构建策略，支持命令级别的细粒度访问控制。

4. **[PATENT:shared-memory-routing]** 基于共享内存的 IPMI 命令路由——RoutingFilter 在生产模式下通过 `shm::shared_memory` 从共享内存表查询 `(netfn, cmd, payload)` 三元组对应的目标服务名、D-Bus 路径、请求/响应索引和敏感标记，实现零拷贝的路由查找。路由表由外部配置组件维护，ServiceManager 无需重启即可获取更新后的路由信息，实现了命令路由与控制逻辑的完全解耦。

5. **[PATENT:dual-language-binding]** 双语言对等 API 绑定——通过模板工厂 `create_generic_service<Driver, Service>` 和 `service_creators` 静态映射表，C++ 和 Lua 两侧共享相同的服务创建策略。Lua 侧通过注册表（LUA_REGISTRYINDEX）维护 ServiceManager 单例、自定义 metatable 实现面向对象风格调用，且错误处理统一为 `(result, nil)` 或 `(nil, errmsg)` 双返回值模式，降低 Lua 调用方的错误处理复杂度。

6. **[PATENT:ipmb-eth-raw-socket]** IPMB over Ethernet 的原始套接字方案——通过 `AF_PACKET + SOCK_RAW + ETH_P_ALL` 创建原始套接字，绑定特定网络接口并过滤自定义以太类型 0x9600，实现绕过 TCP/IP 协议栈的二层直通通信。支持双端口冗余（每个通道可绑定 2 个物理接口）和 linking_fault_duration 故障计时，为管理网络提供链路级高可用性。

7. **[PATENT:three-level-performance-monitor]** 三级粒度性能监控——PerformanceMonitor 同时维护 ChannelStats（每通道）、ServiceStats（每协议服务）、GlobalStats（全局）三组原子计数器，所有统计更新使用 `std::atomic<uint64_t>` 实现无锁并发写入。min_duration_us 初始化为 `UINT64_MAX` 确保首次比较的正确性，avg_duration_us 通过 `total / count` 实时计算而非累加移动平均。

8. **[PATENT:bridged-message-routing]** 跨服务桥接消息路由——实现 IPMI 桥接规范（LUN=2）的完整闭环：ChannelContext 识别 LUN=2 响应后查找 `bridge_src_infos_` 映射表获取原始请求来源（source_service + source_interface_id），通过 ServiceManager::bridge_response 回传响应到源服务的 `bridged_response_queue_`，BtService 额外触发 `set_atn(1)` 硬件中断通知设备拉取响应。

## 8. 设计局限与改进方向

1. **MessageMatcher 接口未实际使用**：`channel_context.cpp` 中的 `ConcreteMessageMatcher` 硬编码返回 `true`，实际匹配逻辑直接内联在 `process_receive_data` 的 `is_msg_matched` 调用中。建议将匹配策略注入 ChannelContext，支持更复杂的匹配算法（如带滑动窗口的多序列号匹配），或将 ConcreteMessageMatcher 实现真正的匹配逻辑并移除内联判断。

2. **统计模块存在桩实现**：`ChannelContext::get_channel_stats()`、`get_recent_message_stats()` 和 `BtService::get_recent_messages()` 等方法当前返回 `nullptr` 或空容器，`get_performance_stats()` 中的 `ServicePerformanceStats::ChannelStat` 各字段硬编码为 0。这表明统计和性能监控的可视化查询链路尚未完整贯通，应实现 PerformanceMonitor 与 Service/ChannelContext 之间的统计数据回传。

3. **BT 驱动只读打开**：`BtDriver::open()` 使用 `O_RDONLY` 打开设备文件，但模块同时实现了 `write` 方法。这表明当前 write 能力可能依赖 ioctl 而非标准 write() 系统调用（BT 内核驱动通过 `BT_CMD_WRITE` 进行写操作），但如果某些内核 BT 驱动需要 `O_RDWR` 才能执行 ioctl write，则此处存在兼容性风险。

4. **缺少通道热插拔支持**：虽然 `add_channel` 和 `remove_channel` 接口已定义，但通道的创建完全依赖外部调用方在初始化阶段通过 Lua/C++ wrapper 显式添加。未实现设备热插拔事件的自动监听和通道自动创建/销毁（如 USB BT 设备的插拔、I2C 总线动态扫描）。

5. **IPMI 2.0 高级特性未覆盖**：当前协议实现聚焦于基础 IPMI 1.5 消息传输，未实现 IPMI 2.0 的加密会话（RMCP+）、SOL（Serial Over LAN）、固件升级（Firmware Firewall）等高级功能。`IPMIContext` 使用 `std::any` 虽预留了扩展空间，但尚未定义这些场景的标准上下文 key。

6. **过滤器链为线性遍历无短路优化**：所有过滤器依次执行而无优先级或短路评估，在过滤器数量较多且早期过滤器即可决定拦截结果时存在不必要的计算开销。可考虑引入快速路径（如路由失败则直接拒绝，无需检查防火墙）或过滤器分级策略。

7. **Bridge 请求未实现**：`BtService::bridge_request` 方法直接返回 `false`（桩），IPMB 和 IPMB-Eth 的 `bridge_request` 同样可能未完整实现，意味着桥接的"发送端"逻辑缺失——目前仅实现了桥接响应的"接收端"缓存和回传。

8. **IPMB-Eth 驱动 socket 管理依赖外部 select/poll**：`collect_socket_fd` 收集 socket fd 提供给外部事件循环，但 ChannelContext 的 `read_dev_data_loop` 独立使用轮询方式检测数据，与 socket 所需的 select/poll/epoll 机制存在集成鸿沟，当前实现可能在高负载 IPMB-Eth 场景下存在延迟或 CPU 占用问题。
