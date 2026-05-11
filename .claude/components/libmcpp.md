---
component: libmcpp
layer: mds_framework
category: 工具/适配
deps: [., .., algorithm, atomic, boost/asio.hpp, boost/asio/io_context.hpp, boost/asio/post.hpp, boost/asio/steady_timer.hpp, boost/asio/strand.hpp, boost/program_options.hpp, boost/property_tree/ptree.hpp, boost/property_tree/xml_parser.hpp, cctype, cerrno, chrono, climits, cmath, condition_variable, dbus-1, glib-2.0, mcbase, openssl, sys/shm.h]
consumed_by: [所有 openUBMC 业务组件（ipmi_mgmt, component_drivers, chassis, thermal_mgmt, power_mgmt, compute_mgmt, sensor_mgmt, devmon, bios, storage, bcal, account, vpd, frudata, lsw, general_hardware, network_adapter, pcie_device, bmc_upgrade_mgmt, etc.）— 所有通过 MC_REFLECT/MC_OBJECT/MC_INTERFACE 宏定义接口或使用 mc::engine 对象模型、mc::dbus 通信、mc::variant/mc::dict 数据类型的组件均依赖本库]
primary_lang: [c/cpp]
oneliner: openUBMC 现代C++核心框架库，提供反射系统、引擎对象模型、DBus 通信、共享内存 IPC、表达式引擎、服务/插件/配置管理、日志、异常等基础能力
---

# libmcpp -- openUBMC 现代C++核心框架库

## 1. 职责概述

libmcpp（MC++）是 openUBMC 全栈最底层的 C++ 核心框架库，为所有业务组件提供统一的运行时基础设施。其核心职责分为五个层次：

**（1）反射与类型系统**：通过 `MC_REFLECT` / `MC_REFLECTABLE` 宏和模板元编程，在 C++17 编译期自动生成结构体的元数据（字段名、类型签名、偏移量），支持与 `mc::variant` / `mc::dict` 双向序列化，且支持嵌套结构体、STL 容器和 optional 字段。这是 openUBMC 全栈数据模型的基础。

**（2）引擎对象模型（MDS Engine）**：定义了 `abstract_object` / `abstract_interface` / `property<T>` 三层抽象。业务组件通过 `MC_OBJECT` / `MC_INTERFACE` 宏声明对象和接口，由引擎自动管理对象注册表（带 path/class_name/object_name 多索引查找）、属性读写的变更通知（signal/slot）、方法调用的请求-响应路由、以及跨对象的属性引用和同步。

**（3）DBus 通信层**：对 libdbus-1 的完全 C++ 封装，提供连接管理（system bus / session bus / 自定义地址）、同步/异步/超时三种方法调用模式、信号匹配与订阅（match_rule）、对象路径注册与动态对象暴露。在此基础上叠加了共享内存旁路通道（shm harbor），供同进程内不同服务之间零拷贝通信。

**（4）应用程序框架**：提供 `application` 单例作为进程入口，管理配置加载（YAML-style config via `mc::dict`）、插件动态加载（dlopen）、服务生命周期（init/start/stop/cleanup，含拓扑排序的依赖启动/停止顺序）、以及 supervisor 监督重启策略（one_for_one / one_for_all / rest_for_one）。

**（5）工具与辅助模块**：自定义表达式引擎（支持算术/逻辑/字符串/条件/模板字符串运算）、日志系统（异步多后端 appender）、异常体系（带调用栈和错误码映射的异常链）、共享内存管理（基于 shmget 的跨进程内存分配器 + offset_ptr）、CRC 校验、ECDSA 签名验证、信号防抖算法、JSON 包装器、Lua C 绑定等。

该库本身不实现任何 Redfish/IPMI 协议语义，而是为上层组件提供统一的 C++ 基类和运行时约定，使得组件开发者只需关注业务逻辑。

## 2. 对外接口

libmcpp 作为 C++ 共享库（libmcpp.so），通过头文件暴露所有接口。所有公开 API 使用 `MC_API` 宏（即 `__attribute__((visibility("default")))`）导出。主要包括：

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `mc::engine::abstract_object` | 提供 | C++ 虚接口 | 引擎对象基类，所有业务对象继承此类 |
| `mc::engine::abstract_interface` | 提供 | C++ 虚接口 | 引擎接口基类，定义属性/方法/信号的反射访问 |
| `mc::engine::property<T>` | 提供 | C++ 模板类 | 属性模板，封装类型安全的 get/set 与变更通知 |
| `mc::engine::service` | 提供 | C++ 类 | 引擎服务基类，管理服务内对象表与 DBus 连接 |
| `mc::dbus::connection` | 提供 | C++ 类 | DBus 连接封装，支持 send/send_with_reply/async_send_with_reply |
| `mc::dbus::sd_bus` | 提供 | C++ 类 | 高层 DBus 总线对象，统一阻塞/非阻塞/共享内存调用 |
| `mc::dbus::dynamic_object` | 提供 | C++ 类 | 动态对象，支持运行时增删属性/方法/信号 |
| `mc::dbus::match` / `match_rule` | 提供 | C++ 类 | 信号匹配与订阅规则 |
| `mc::variant` / `mc::dict` | 提供 | C++ 类型 | 动态类型系统（在 mcbase 中定义，libmcpp 扩展了引擎语义） |
| `mc::core::application` | 提供 | C++ 单例 | 应用程序入口，协调配置/插件/服务/监督器 |
| `mc::core::plugin_manager` | 提供 | C++ 类 | 插件动态加载管理（dlopen + dlsym） |
| `mc::core::service_manager` | 提供 | C++ 类 | 服务生命周期管理，拓扑排序启动/停止 |
| `mc::core::config_manager` | 提供 | C++ 类 | 配置文件加载与解析 |
| `mc::expr::engine` | 提供 | C++ 类 | 表达式引擎，编译并求值表达式字符串 |
| `mc::interprocess::shared_memory` | 提供 | C++ 类 | 共享内存段管理 |
| `mc::mdb::proxy_object` | 提供 | C++ 类 | 远程 DBus 对象的本地代理 |
| `mc::error_message_converter` | 提供 | C++ 单例 | 内部错误码到标准 Redfish 错误消息的转换 |
| `mc_variant_*` C API | 提供 | C FFI | 为 LuaJIT FFI 提供的 variant 构造/求值/释放接口 |
| Lua C 绑定（luaclib/*） | 提供 | Lua C API | DBus 阻塞/非阻塞、MDB 访问、JSON、日志等 Lua 模块 |

## 3. 内部模块

```
E:\openUBMC2\libmcpp\include\mc\
    ├── compress.h                  # GZIP 解压工具，通过 zlib 提供 gzip_decompress
    ├── error_message_converter.h   # 错误消息转换器：将 mc::error 转换为 Redfish 标准格式（MessageId/Severity/Resolution/RelatedProperties）
    ├── error_message_parser.h      # 错误注册表解析器：从 JSON 文件解析错误定义注册表（MessageRegistry），支持模板消息格式化
    ├── json_wrapper.h              # JSON 值包装器：提供 JsonValue/JsonArray/JsonObject 类型，统一 JSON 构造与序列化
    ├── mdb_service.h              # MDB 服务查询：通过 DBus 调用 mdb_service 获取对象/接口/类等元数据，带 LRU 缓存
    ├── validate.h                  # 通用数据校验：整数范围、JSON 格式、整数类型判断
    └── variant_c_api.h             # C ABI 接口：为 LuaJIT FFI 提供 variant 构造/引擎求值/GVariant 输出

E:\openUBMC2\libmcpp\include\mc\algorithm/
    └── lru_cache.h                 # LRU 缓存模板类：支持自定义 key/value 类型和淘汰回调，O(1) get/put

E:\openUBMC2\libmcpp\include\mc\core/
    ├── application.h               # 应用程序单例：组合 config/plugin/service/supervisor 管理器，提供 initialize/start/stop/exec 生命周期
    ├── config_manager.h            # 配置管理器：加载 YAML 配置（variant 格式），解析命令行参数，管理 app/logging/plugins/supervisors/services 配置节
    ├── config_schema.h             # 配置模式定义：app_config/supervisor_config/service_config/plugin_config 结构体 + config_validator 校验
    ├── plugin.h                    # 插件基类模板：CRTP 模式，要求子类提供 plugin_name/initialize/startup/shutdown
    ├── plugin_manager.h            # 插件管理器：dlopen 动态加载 .so 插件（查找 create_plugin 符号），管理插件注册/加载/卸载
    ├── priority_queue.h            # 优先级任务队列：按优先级排序任务，多线程消费（内部线程池），支持 execute_all
    ├── service.h                   # 服务基类：abstract_service 纯虚接口 + service_base 默认实现 + service_state 状态机
    ├── service_factory.h           # 服务工厂模板：根据 service_config.type 查找注册的类型，创建服务实例
    ├── service_manager.h           # 服务管理器：构建依赖图，拓扑排序（Kahn 算法）确定启动/停止顺序，循环依赖检测
    ├── supervisor.h                # 监督器基类：定义 handle_service_failure/restart_service 策略接口
    ├── supervisor_manager.h        # 监督器管理器：管理监督器树（可嵌套父子监督器），负责按配置创建监督器并启动
    └── timer.h                     # 定时器：基于 boost::asio::steady_timer，支持单次/重复、interval 可调

E:\openUBMC2\libmcpp\include\mc\crypto/
    ├── crc32.h                     # CRC32 计算：标准 CRC32 和 JAMCRC 变体
    ├── crc8.h                      # CRC8 计算：查表法实现，带初始化表方法
    └── ecdsa_verify_sha256.h       # ECDSA-SHA256 签名验证：基于 OpenSSL EC_KEY 验证曲线签名

E:\openUBMC2\libmcpp\include\mc\dbus/
    ├── bus_mode_impl.h             # 总线模式实现抽象：定义阻塞式和非阻塞式总线的统一接口（start/dispatch/add_match/remove_match/notify_signal 等）
    ├── connection.h                # DBus 连接：open_system_bus/open_session_bus/open_address 静态工厂，send/send_with_reply/async_send_with_reply 三种调用模式
    ├── dynamic_object.h            # 动态 D-Bus 对象：运行时动态增删 interface/property/method/signal，无需编译期 MC_OBJECT 宏
    ├── error.h                     # DBus 错误封装：name + message + args 三元组，支持 is_set/set_error/set_error_const
    ├── match.h                     # 信号匹配规则：match_rule 构建器（with_interface/with_member/with_path），match 对象管理 match 表
    ├── message.h                   # DBus 消息封装：RAII 管理 DBusMessage*，提供 new_method_return/new_error/new_signal 工厂
    ├── sd_bus.h                    # 高层总线对象：统一 call/pcall/timeout_call/shm_timeout_call，自动在请求中添加 Requestor 字段
    ├── signal.h                    # 信号发送工具：send_signal / emit_interfaces_added / emit_interfaces_removed
    └── validator.h                  # D-Bus 命名规范校验：接口名/成员名/总线名/错误名/路径名的合法性检查

E:\openUBMC2\libmcpp\include\mc\dbus\shm/
    ├── gvariant_convert.h          # GVariant 与 mc::variant 双向转换：支持递归的 array/dict/struct 嵌套类型转换
    ├── harbor.h                    # 共享内存通信港口：进程内服务间的 shm 消息路由中枢，管理消息队列、method_handler 注册、match 规则
    ├── local_msg.h                 # 本地消息：不经过 DBus daemon 的内部消息表示（path/interface/member/signature/args）
    ├── mock_shm.h                  # 共享内存模拟：在无 /dev/shm 环境下使用线程安全和进程内消息队列模拟 shm 行为
    ├── serialize.h                 # 消息序列化：将 variants 打包为基于 DBus wire format 的字节流，支持 write_arg/write_array/write_variant_elements
    └── shm_tree.h                  # 共享内存对象树：在共享内存中注册对象，支持 shm_timeout_call、add_match/remove_match、MDB 路径查询

E:\openUBMC2\libmcpp\include\mc\debounce/
    ├── average.h                   # 滑动平均防抖：缓冲区满后输出均值
    ├── binary_continue.h           # 二值持续防抖：高/低电平分别需连续 N/M 次才确认变化
    ├── continue.h                  # 持续防抖：新值与上次不同则重置计数器，连续 N 次相同才输出
    └── median.h                    # 中值防抖：缓冲区满后输出中位数

E:\openUBMC2\libmcpp\include\mc\engine/
    ├── base.h                      # 引擎基础类型：abstract_object（纯虚接口，79+ 方法）/ abstract_interface / property_base / object_table 索引定义
    ├── call_stack.h                # 调用栈：线程局部栈，用于追踪当前请求上下文（服务→上下文→键值），支持 contains/top_value/top_key
    ├── context.h                   # 请求上下文：service + object + call_info（DBus 消息或 variants）+ handler_status（accepted/ignored/error）三层路由
    ├── engine.h                    # 引擎单例：管理数据库和对象表注册表，提供 table 模板方法（自动注册）和 path_resolver
    ├── interface.h                  # 接口实现：interface_impl 基类 + interface<T> CRTP 模板，自动聚合继承链元数据，类级别缓存 metadata_list
    ├── macro.h                     # 引擎宏：MC_INTERFACE（接口名声明与校验）/ MC_OBJECT（对象类型、类名、路径模式、接口列表声明）/ MC_REFLECT_FLAG 常量
    ├── metadata.h                  # 元数据系统：metadata_list（聚合多个 struct_metadata）、元数据访问器（property/method/signal_info 查询），支持继承链查找
    ├── micro_component.h           # 微组件接口：health_check/export_config/import_config/recover/verify/prepare/process/action/cancel 等标准管理方法
    ├── object.h                    # 对象实现：object_impl 类模板，管理 owner/child 对象、接口注册、属性访问分发、信号槽连接
    ├── path.h                      # 对象路径：路径字符串规范化（去除多余 /）、parent()/basename()/is_valid() 校验
    ├── path_iterator.h             # 路径迭代器：逐段遍历路径字符串，支持 forward/backward 双向移动
    ├── property.h                  # 属性实现：property<T> 模板，封装 get/set（含 outsider_setter 机制）、variant 转换、变更通知、ref_object 缓存
    ├── service.h                   # 引擎服务：注册对象到服务内对象表和共享内存树，提供 timeout_call/shm_timeout_call/信号匹配
    ├── signal_info.h               # 信号信息：signal_type_info 及信号 emit/connect 的编译期和运行期分发
    ├── std_interface.h             # 标准 D-Bus 接口实现：Properties（get/set/getAll）、Introspectable、Peer（ping/GetMachineId）、ObjectManager（GetManagedObjects）
    └── utils.h                     # 引擎工具：path_starts_with（检查路径前缀匹配）

E:\openUBMC2\libmcpp\include\mc\engine\property/
    ├── detail.h                    # 属性扩展数据：管理 ref_properties（引用属性列表）和函数调用结果缓存
    ├── helper.h                    # 属性辅助：find_related_object（按对象名查找）、get_relate_property（按表达式获取关联属性值）、call_function_with_result
    ├── processor.h                 # 属性处理器工厂：注册表模式，遍历注册的 processor 以 matches/process 处理属性值字符串
    ├── processors.h                # 属性处理器注册入口：register_property_processors() 一次性注册全部四种处理器
    └── ref_object.h                # 引用对象包装：封装对象名称，延迟解析到 abstract_object*，支持 get/set property 和 invoke method

E:\openUBMC2\libmcpp\include\mc\engine\property\processors/
    ├── function_call_processor.h   # 函数调用处理器：解析 "func_name(key=value,...)" 格式的属性值，调用注册的函数并设置返回值
    ├── ref_object_processor.h      # 引用对象处理器：解析 "->object_name" 格式，将属性值设置为对另一引擎对象的引用
    ├── ref_property_processor.h    # 引用属性处理器：解析 "->object_name.property_name" 格式，建立跨对象属性挂钩（源属性变化时自动同步）
    └── sync_property_processor.h   # 同步属性处理器：解析 "=func_name(key=value)" 格式，函数返回值变化时自动同步到属性

E:\openUBMC2\libmcpp\include\mc\expr/
    ├── builtin.h                   # 内置函数注册表：管理全局符号表（函数 + 常量），通过 register_symbol 注册
    ├── context.h                   # 表达式上下文：分层变量查找（子→父链），支持 has_variable/get_variable/invoke
    ├── engine.h                    # 表达式引擎：compile（词法分析+语法分析生成 AST 树）→ evaluate（遍历 AST 求值），可输出 GVariant
    ├── function.h                  # 函数包装器：将 std::function 包装为可注册到内置表的函数对象
    ├── lexer.h                     # 词法分析器：将表达式字符串分解为 token 序列（支持 template string 模式，识别 `${}` 插值）
    ├── node.h                      # AST 节点工厂：make_literal/make_variable/make_binary_op/make_function_call/make_conditional/make_template_string 等
    └── parser.h                     # 语法分析器（递归下降）：按优先级逐层解析（conditional → logical_or → ... → unary），构建 AST 树

E:\openUBMC2\libmcpp\include\mc\expr\function/
    ├── call.h                      # 函数调用表示：func_call 结构体（func_name + args），to_variant/from_variant 序列化
    ├── collection.h                # 函数集合：按 position（路径）分组的函数管理，支持 add/get/remove/clear
    └── parser.h                     # 函数解析器：parse_function_call（解析函数调用字符串）、parse_ref_property（解析引用属性表达式）

E:\openUBMC2\libmcpp\include\mc\interprocess/
    ├── offset_ptr.h                # 偏移指针模板：存储相对于共享内存基地址的偏移量，解引用时转换为绝对地址，实现进程间可用的智能指针
    ├── shared_memory.h             # 共享内存管理：创建/打开共享内存段（shmget/shmat），管理头部元数据（魔数、版本、进程列表），提供 make_shared 工厂
    ├── shared_memory_allocator.h   # 共享内存分配器：在共享内存段内实现 first-fit 内存分配算法，管理空闲块链表（memory_block_header）
    └── shared_memory_manager.h     # 共享内存管理器：封装 shared_memory 的创建和清理，支持 REMOVE_ON_EXIT 选项

E:\openUBMC2\libmcpp\include\mc\interprocess\mutex\
    ├── ipc_mutex.h                 # IPC 互斥锁：基于共享内存的进程间互斥锁，支持 lock/try_lock/try_lock_for，含死进程检测与抢占
    ├── ipc_shared_mutex.h          # IPC 读写锁：跨进程 shared mutex（多读单写），维护读者进程列表，死进程自动清理
    ├── shared_mutex.h              # 本进程 shared mutex：封装 std::mutex 的读写锁实现
    └── detail/mutex_utils.h        # 互斥工具：提供高精度时间戳（gettimeofday）用于锁超时判断

E:\openUBMC2\libmcpp\include\mc\introspection/
    ├── introspection_cache.h       # 内省缓存：按 service+path 缓存 DBus Introspection 结果，避免重复查询
    └── introspection_parser.h      # 内省解析器：解析 DBus Introspection XML，提取 interface/method/property/signal 的签名信息

E:\openUBMC2\libmcpp\include\mc\log\appenders/
    ├── file_appender.h             # 文件日志后端：写入指定文件，支持 flush_on_write 和 debug_log 级别过滤
    ├── socket_appender.h           # Socket 日志后端：通过 Unix domain socket 发送日志，支持心跳连接
    └── socket_client.h             # Unix Socket 客户端：封装 connect/send/recv/close，支持 100ms 超时的心跳检测

E:\openUBMC2\libmcpp\include\mc\mdb/
    ├── mdb_access.h                # MDB 访问器：通过 DBus 调用 mdb_service 查询 MDB 对象/接口，带 LRU 缓存
    ├── mdb_validator.h             # MDB 类型校验器：按签名（signature）校验 variant 值类型，支持 basic/array/struct/dict 递归校验
    ├── privilege.h                 # 权限管理：权限位图字符串转换（get_privilege_str），运行时权限校验（validate）
    └── proxy_object.h              # DBus 代理对象：根据 introspection 信息封装远程对象，提供 get/set property 和 call_method 的代理调用

E:\openUBMC2\libmcpp\include\mc\validate\
    └── validator.h                  # 参数校验器：check_integer（范围校验自动取整）、json（合法性检查）、is_integer（浮点数整数判断）

E:\openUBMC2\libmcpp\include\test_utilities\
    ├── dbus_daemon_manager.h       # D-Bus 守护进程管理器（测试用）：启动独立的 dbus-daemon 实例，创建临时 socket 和配置文件
    └── resource_manager.h          # 测试资源管理器：管理临时文件的自动清理（RAII）


### compress.h
- **设计意图**：为 HTTP 响应体提供 GZIP 解压能力（zlib 封装）。上层（如 Redfish 服务）可通过此接口解压压缩的配置文件或固件包。

### error_message_converter.h
- **设计意图**：将框架内部 `mc::error`（name + message + args）按 Registry 定义转换为 Redfish 标准格式（MessageId "Base.1.0.0.MessageName"、Severity、Resolution、RelatedProperties）。通过 base.json + custom.json 两层注册表支持 OEM 错误扩展。[PATENT:error-message-registry]

### error_message_parser.h
- **设计意图**：解析 Redfish MessageRegistry 格式的 JSON 文件，构建 `error_message_registry`（含 Messages/RegistryPrefix/RegistryVersion 等字段），支持模板字符串的参数替换格式化。与 error_message_converter 配合实现错误消息的标准化。

### json_wrapper.h
- **设计意图**：提供一套脱离外部 JSON 库依赖的轻量 JSON 值类型（JsonValue/JsonArray/JsonObject），支持从 variant/vector/基础类型构造，并输出 JSON 字符串。用于配置文件和日志等场景，避免引入 nlohmann_json 等重型依赖。

### mdb_service.h
- **设计意图**：封装对 MDB 元数据服务（`bmc.mdb_service`）的 DBus 调用，提供面向业务的高层查询 API（get_object/get_parent_objects/get_object_list/get_classes 等），内置 LRU 缓存减少重复 DBus 调用。[PATENT:mdb-lru-cache]

### validate.h
- **设计意图**：通用参数校验函数，为上层（IPMI/Redfish 接入层）提供统一的整数范围校验和 JSON 格式校验，对不支持的类型抛出 InternalError。

### variant_c_api.h
- **设计意图**：为 LuaJIT FFI 提供稳定的 C ABI 接口，使 Lua 代码可以构造 `mc_variant_t`、创建 `mc_engine_t` 实例并求值表达式。这是 C++ 引擎能力对 Lua 的桥接层，避免 LuaJIT 直接操作 C++ 对象导致的 ABI 兼容性问题。[PATENT:variant-c-api-lua-bridge]

### dbus_daemon_manager.h
- **设计意图**：为单元测试提供独立的 dbus-daemon 实例管理：自动查找空闲 socket 路径、生成临时配置文件、启动/停止 daemon 进程、清理残留实例。将 D-Bus 依赖的测试环境自动化。

### resource_manager.h
- **设计意图**：测试辅助工具，管理测试中创建的临时文件和目录，支持 RAII 自动清理机制，防止测试残留文件积累。

### lru_cache.h
- **设计意图**：LRU 缓存通用模板实现，使用 `std::list` + `std::unordered_map` 实现 O(1) 的 get/put，支持淘汰回调。被 mdb_service 和 mdb_access 复用。

### application.h
- **设计意图**：整个 openUBMC 进程的入口单例（`mc::app()`）。组合五大管理器（plugin/service/config/supervisor/service_factory），将配置加载→插件初始化→服务创建→启动→运行→停止的完整生命周期串联为一个 `exec()` 调用。`reset_for_test()` 提供测试环境下的单例重置能力。

### config_manager.h
- **设计意图**：配置系统的中枢。支持从 YAML 文件加载配置（via `mc::variant` 的 dict 表示）、命令行参数解析（boost::program_options）、插件名称/目录/线程数等基础配置项的提取。内部的 `process_config` 方法按 kind 分发到 process_app_config/process_logging_config 等子处理器。

### config_schema.h
- **设计意图**：定义 Kubernetes-style 配置模型（api_version + kind + metadata + spec），每种资源（app/supervisor/service/plugin）有独立的 struct 和 validate 方法。这为 openUBMC 的声明式配置管理奠定了数据模型基础。[PATENT:declarative-config-schema]

### plugin.h
- **设计意图**：CRTP 插件基类模板。要求子类通过 `plugin_name()` 声明名称，返回 new PluginClass 的工厂指针。配合 plugin_manager 实现动态库加载和类型安全的下溯。

### plugin_manager.h
- **设计意图**：管理 .so 插件文件的动态加载（`dlopen` + `dlsym("create_plugin")`）。维护静态注册（编译期链接）和动态加载（运行时 .so）两条注册路径的插件表。init_plugins 在加载后逐一调用各插件的 initialize 方法。

### priority_queue.h
- **设计意图**：线程安全的优先级任务队列。内部维护 `std::priority_queue` + mutex + condition_variable + 工作线程，支持 `execute_all()` 阻塞清空队列。用于需要保证任务按优先级顺序执行的异步场景。

### service.h
- **设计意图**：定义所有 openUBMC 业务服务的生命周期接口（init/start/stop/cleanup/is_healthy）和标准管理方法（dump/detach_debug_console/reboot_prepare/reboot_process/reboot_action/reboot_cancel）。service_base 提供默认的空实现，业务组件只需 override 关心的方法。

### service_factory.h
- **设计意图**：类型注册表 + 工厂模式。业务组件在编译期通过静态注册将服务类型名（如 "ipmi"）映射到构造器函数，运行期配置中的 `service.type` 字段驱动工厂创建对应实例。

### service_manager.h
- **设计意图**：服务依赖管理核心。从配置的 services 列表提取依赖关系，构建依赖图（有向无环图 DAG），使用 Kahn 算法拓扑排序得到启动顺序（无依赖→有依赖）和停止顺序（反向）。循环依赖检测会抛出 `parse_error_exception`。[PATENT:service-dependency-dag]

### supervisor.h
- **设计意图**：OTP 风格的监督树机制。supervisor 可管理子服务或子 supervisor，定义三种重启策略（one_for_one/one_for_all/rest_for_one）。handle_service_failure 在服务异常时触发，restart_service 按配置执行最多 max_restarts 次重启。

### supervisor_manager.h
- **设计意图**：监督器树的根管理器。从配置创建 supervisor 树（支持嵌套父子关系），维护 root supervisor，提供统一 start/stop 接口。

### timer.h
- **设计意图**：基于 `boost::asio::steady_timer` 的定时器封装。支持单次/重复模式，可动态调整 interval，通过 `check_active()` 判断是否正在运行。继承自 `mc::core::object`，可接入信号槽系统。

### crc32.h
- **设计意图**：CRC32 和 JAMCRC 校验计算。用于固件完整性校验和数据传输校验场景。纯函数，无状态。

### crc8.h
- **设计意图**：CRC8 校验计算（查表法）。用于短数据的快速校验（如传感器通信、I2C 数据包）。

### ecdsa_verify_sha256.h
- **设计意图**：ECDSA-SHA256 签名验证，用于固件签名验证和可信启动校验。封装 OpenSSL EC_KEY_verify，对外暴露简洁的字符串接口。

### bus_mode_impl.h
- **设计意图**：定义阻塞式总线和非阻塞式总线两种使用模式的统一接口（init_connection/start/disconnect/flush/dispatch/request_name/add_match/remove_match/run_once/notify_signal/get_shm_tree 等）。阻塞式模式直接使用 libdbus 的同步调用，非阻塞式模式通过 boost::asio 集成到事件循环。两种模式共享相同的接口，上层 sd_bus 可以透明切换。

### connection.h
- **设计意图**：DBus 连接的完整 C++ RAII 封装。隐藏 `DBusConnection*` 和 dispatch/watch/timeout 等底层细节。提供三种调用模式：`send`（fire-and-forget）、`send_with_reply`（同步）、`async_send_with_reply`（返回 `future<message>`）。`register_path` 注册对象路径的消息处理器回调。

### dynamic_object.h
- **设计意图**：不需要编译期 MC_OBJECT 宏反射的动态 DBus 对象。允许运行时动态添加/删除 interface、property（含 getter/setter lambda）、method（含 handler lambda）、signal。同时维护对应的共享内存属性（update_shm_prop），使动态对象也能通过 shm 旁路访问。[PATENT:dynamic-dbus-object]

### error.h
- **设计意图**：DBus 错误的轻量封装。`set_error(name, message, args)` 对应 DBus error name + message，`set_error_const` 用于只读错误字符串（避免拷贝）。

### match.h
- **设计意图**：信号匹配规则构建器（`match_rule::new_signal(member, interface).with_path(path)` 链式风格）。match 对象通过三个 map（by bus name / by interface / by path）索引匹配规则，lock/unlock 支持线程安全的细粒度加锁。

### message.h
- **设计意图**：DBusMessage 的 RAII 封装，自动管理引用计数（dbus_message_ref/unref）。提供 new_method_return（构造方法返回值）/ new_error（构造错误响应）/ new_signal（构造信号）三个消息工厂方法。`ensure_container_max_length` 和 `ensure_message_depth` 预检容器大小和嵌套深度，防止 malformed 消息导致的服务崩溃。

### sd_bus.h
- **设计意图**：高层统一总线接口。封装了底层 `bus_mode_impl`（阻塞式/非阻塞式），对外提供 `call/pcall/timeout_call/shm_timeout_call` 四种调用方式，根据 `is_blocking` 标志自动选择 DBus 调用路径。`shm_timeout_call` 优先尝试共享内存旁路（低延迟），不可用时返回 nullopt 而非自动 fallback。自动在调用的第一个 dict 参数中注入 `Requestor` 字段标明调用者身份。`add_match/remove_match` 统一管理信号订阅。`register_object` 管理注册的 dynamic_object。

### signal.h
- **设计意图**：DBus 信号发射工具函数。`emit_interfaces_added` 和 `emit_interfaces_removed` 发射 org.freedesktop.DBus.ObjectManager 标准信号，通知客户端对象接口的增删。

### validator.h
- **设计意图**：DBus 命名规范校验器（符合 D-Bus Specification 的命名规则）。校验接口名（点分+数字）、成员名（驼峰）、总线名（反向域名）、错误名、路径（/分隔）。`is_message_too_large` 检查消息大小是否超出 DBus 协议限制。

### average.h
- **设计意图**：滑动窗口平均防抖。维护固定大小的历史值缓冲区，get_debounce_val 在缓冲区满后计算并返回平均值（对有符号传感器支持符号调整）。用于噪声环境中传感器读数的平滑。[PATENT:debounce-algorithms]

### binary_continue.h
- **设计意图**：二值状态防抖。对于 ON/OFF 型传感器，高电平需连续 h_count 次、低电平需连续 l_count 次才确认状态切换。用于 PSU 在位检测、风扇故障检测等离散信号。

### continue.h
- **设计意图**：连续一致防抖。新值与上次确认值不同时重置计数器，需连续 count 次相同才输出新值。最通用的去抖策略。

### median.h
- **设计意图**：中值滤波防抖。缓冲区满后取排序后的中位数输出。对脉冲噪声有良好抑制效果，同时保持边缘陡峭。

### base.h (engine)
- **设计意图**：引擎层的类型基础设施。`abstract_object` 纯虚接口定义了 79+ 个方法：对象标识（name/path/position/class_name/identifier）、接口管理（has/get_interface）、属性 CRUD（含 ref_info/sync_info）、方法调用（invoke/async_invoke）、信号连接（connect/emit）、属性变更通知（property_changed/property_update_shm）、所有者/子对象管理。`abstract_interface` 定义接口层访问协议。同时在此定义了数据库索引定义（by_path/by_class_name/by_object_name）和对象表类型（service_object_table 按服务隔离，object_table 全局）。

### call_stack.h
- **设计意图**：线程局部调用栈。每一层服务对象的方法调用压入栈，出栈时自动恢复前一层的上下文。`contains(key)` 检查栈中是否存在某键，防止无限递归调用；`top_value()` 获取栈顶当前值。这是实现方法路由和错误追踪的核心机制。[PATENT:call-stack-context]

### context.h
- **设计意图**：每次 DBus 方法调用的请求上下文。包含 service 引用、object 引用、call_info（dbus_call 或 variants_call）、当前方法元数据、error 信息和 handler_status。handler_status 实现三层路由：accepted（消息已被处理）、ignored（跳过当前处理者继续路由）、error（处理失败）。`MC_REPLY_ERROR`/`MC_IGNORE` 等宏通过 get_current_context() 获取当前上下文并标记状态。这是 openUBMC 消息分层路由（chain of handlers）的运行时载体。

### engine.h
- **设计意图**：引擎层的核心单例。管理 mc::db::database（存储所有对象表）和 path_resolver（解析对象路径模式到实际路径）。`get_table<Table>(name)` 方法按需创建并注册表对象（若不存在则自动创建）。各服务的 engine::service 通过此引擎注册对象。

### interface.h
- **设计意图**：接口反射系统的实现核心。`interface<T>` CRTP 模板自动聚合继承链中所有基类的元数据（通过变参模板推导 inherit_types），在类级别缓存 `metadata_list`（线程安全的 compare_exchange_strong）。`MC_INTERFACE` 宏在编译期校验接口名称格式合法性。`interface_impl` 提供属性/方法/信号的反射访问底层实现。

### macro.h
- **设计意图**：`MC_INTERFACE(name)` 和 `MC_OBJECT(type, class_name, path_pattern, interfaces...)` 两个核心宏，在编译期展开为静态常量声明（interface_name/path_pattern/class_name）、接口列表元组推导（DeclaredInterfaces）和编译期检查（check_members 校验接口列表中声明的接口已实际实现）。是 MDS 引擎的入口宏。

### metadata.h
- **设计意图**：元数据聚合与查询系统。`metadata_list` 将单个结构体的 `struct_metadata` 聚合，提供按名称查找 property/method/signal 的 `type_info`，以及遍历所有成员的 `visit` 方法。支持沿继承链向上查找（从派生类到基类的元数据 fallback）。

### micro_component.h
- **设计意图**：定义微组件的标准管理接口（`base_component` 纯虚类）。方法包括：health_check（健康检查）、prepare/process/action/cancel（三阶段平滑重启）、import_config/export_config（配置导入导出）、recover/verify（恢复与校验）、dump（调试信息收集）、set_dlog_level（动态日志级别）。所有业务组件通过继承此类实现标准化的运维管理。

### object.h
- **设计意图**：引擎对象的实现类。`object_impl<Derived>` CRTP 模板实现 `abstract_object` 纯虚接口。管理 managed_objects（子对象集合），处理接口注册（从 DeclaredInterfaces 编译期反射创建 interface 实例）、属性访问分发（按 property_name 和 interface_name 查找属性并调用 get/set）。线程安全的属性通知（mutex 保护）。

### path.h
- **设计意图**：DBus 对象路径的规范化操作。`path(std::string)` 构造时自动 trim 尾部 `/`，`parent()` 返回上一层路径，`basename()` 返回路径最后一段，`is_valid()` 校验路径元素合法性。

### path_iterator.h
- **设计意图**：路径分段迭代器。实现 `to_next()/to_prev()` 的双向遍历，`current()` 返回当前段，`parent_path()` 返回到当前段为止的路径前缀。用于消息分层路由时逐段匹配对象路径。

### property.h
- **设计意图**：引擎属性的核心实现。`property<T>` 模板封装类型安全的 get/set，自动进行 variant 转换。`outsider_setter` 机制：允许外部（非对象自身）通过 `set_value` 修改属性值（权限控制）。`ensure_ref_object_cache` 延迟解析引用对象。属性值变更自动触发 `property_changed` 信号（通知 DBus 客户端属性变更）和 `property_update_shm` 信号（更新共享内存副本）。

### service.h (engine)
- **设计意图**：引擎层服务的具体实现。继承 `mc::core::service_base`，管理引擎对象表（`service_object_table`）、DBus 连接、共享内存对象树（通过 harbor）。`register_object` 将业务对象注册到服务内对象表，并自动注册到共享内存树（跨服务可见）。提供 `timeout_call`（DBus 方法调用）和 `shm_timeout_call`（共享内存旁路调用）两种跨服务调用方式。

### signal_info.h
- **设计意图**：信号的编译期和运行期表示。`signal_type_info` 存储信号名和签名，`emit` 和 `connect` 方法将编译期类型安全的信号槽连接到运行期可反射的信号系统。`slot` 辅助函数将多个 variant 参数打包为 slot 可接收的格式。

### std_interface.h
- **设计意图**：实现 D-Bus 标准接口的全局单例（Properties、Introspectable、Peer、ObjectManager）。Properties 接口从 `abstract_interface` 的元数据反射提取属性信息；Introspectable 接口根据接口元数据生成标准 XML 内省文档；ObjectManager 接口遍历 managed_objects 返回 GetManagedObjects 结果。这些标准接口为所有 DBus 对象自动提供 DMA 规范的兼容性。

### utils.h
- **设计意图**：引擎层通用工具。`path_starts_with` 按路径段粒度的前缀匹配（而非字符串前缀，避免 `/a/bc` 误匹配 `/a/b`）。

### builtin.h
- **设计意图**：表达式引擎的全局内置符号表。注册内置函数和常量（如 `Math`/`String` 函数和 `true`/`false`/`null` 常量），表达式求值时从全局上下文查找符号。

### context.h (expr)
- **设计意图**：表达式变量上下文。支持父子层级（parent 链），`register_variable` 注册变量，`get_variable` 按名称查找（先在当前上下文查找，不存在则向父级递归）。`has_variable` 和 `has_function` 支持按 interface 过滤。

### engine.h (expr)
- **设计意图**：表达式引擎的核心入口。`compile` 方法将表达式字符串词法分析+语法分析编译为 AST 树，`evaluate` 在给定上下文中遍历 AST 求值。`evaluate_as_gvariant` 将结果输出为 GVariant（用于 DBus 类型安全的返回值）。`make_context` 工厂方法支持从 dict/对象创建上下文，自动注册对象的属性到上下文变量表中。

### function.h
- **设计意图**：表达式函数的通用包装。将任意 `std::function<variant(const variants&)>` 包装为 `function` 对象，可注册到 builtin 表中。通过 `MC_DEFINE_FUNC` 宏简化函数定义。

### lexer.h
- **设计意图**：表达式词法分析器。将源码字符串扫描为 token 流，支持普通模式（数学/逻辑表达式）和 template_string 模式（识别 `${}` 插值和 `` ` `` 包裹的模板字符串）。`is_template_string` 在解析前预检字符串是否含模板语法。

### node.h
- **设计意图**：AST 节点工厂。提供 9 种节点类型的构造器（literal/variable/unary_op/binary_op/function_call/conditional/property_access/object_method_call/template_string）。每个节点类都实现 `evaluate(context)` 和 `to_string()` 接口。

### parser.h
- **设计意图**：递归下降语法分析器。按运算符优先级逐层解析：conditional（`?:`）→ logical_or（`||`）→ logical_and（`&&`）→ bit_or → bit_xor → bit_and → shift → equality（`==/!=`）→ comparison（`< > <= >=`）→ term（`+ -`）→ factor（`* / %`）→ unary（`! - ~`）→ primary（literal/variable/function_call/括号）。构建的 AST 树由 evaluate 递归求值。[PATENT:expr-engine-recursive-descent]

### offset_ptr.h
- **设计意图**：跨进程可用的偏移指针。核心思想是存储相对于共享内存基地址的偏移量（而非绝对地址），因为不同进程可能将共享内存映射到不同的虚拟地址。解引用时通过 `get_offset` + 基地址计算实时地址。完全在共享内存中实现 std::shared_ptr 风格的引用计数管理（shared_ref_counter），析构时自动清零计数器并在计数归零时回收内存。

### shared_memory.h
- **设计意图**：POSIX 共享内存管理（shmget/shmat/shmctl）。创建共享内存段时写入头部元数据（magic 0x4D434442、version、total_size、创建者 PID、活跃进程列表）。`make_shared<T>` 模板在共享内存中分配内存→放置构造 T 对象→创建跨进程引用计数器→返回 `interprocess::shared_ptr<T>`。头部 64 进程槽用于跟踪使用者和死进程检测。

### shared_memory_allocator.h
- **设计意图**：共享内存内的 first-fit 分配器。维护空闲块链表（memory_block_header），分配时遍历链表找到第一个足够大的块，必要时分裂（split_block）；释放时将块标记为空闲并合并相邻空闲块（coalesce）。[PATENT:shm-first-fit-allocator]

### shared_memory_manager.h
- **设计意图**：共享内存生命周期管理器。封装 shared_memory 的创建、命名格式化（自动加 `/` 前缀）、清理（shmctl IPC_RMID）。REMOVE_ON_EXIT 在析构时自动清理。

### introspection_cache.h
- **设计意图**：DBus Introspection XML 缓存。按 service+path 的 key 缓存解析后的 interface/property/method/signal 元信息。fetch_from_dbus 调用 `org.freedesktop.DBus.Introspectable.Introspect` 方法获取 XML 并解析。invalidate 在对象生命周期变化时清除缓存。

### introspection_parser.h
- **设计意图**：解析 DBus Introspection XML 的 `<node>` 结构。基于 boost::property_tree 的 XML 解析器抽取 interface/method/property/signal/arg 的结构化信息，转为 C++ 的 interface_info 等结构体。

### mdb_access.h
- **设计意图**：MDB（Metadata Database）的访问入口。通过 DBus 代理（利用 proxy_object）查询 MDB 中的对象和接口定义。支持 LRU 缓存管理（set_max_cache_size/cache_size）。

### mdb_validator.h
- **设计意图**：根据 MDB 接口定义中的签名（signature）校验 variant 值的类型合法性。按深度优先递归校验 basic/array/struct/dict 类型的每个字段，包括 integer_range 边界检查、UTF-8 字符串校验。上层在 set 属性时通过此校验器确保值类型合规。[PATENT:signature-based-validation]

### privilege.h
- **设计意图**：RBAC 权限管理。将 uint32_t 位图转换为权限字符串（如 "ReadOnly|BasicSetting"），`validate` 方法检查调用者是否拥有期望的权限位。权限位图在请求的 Requestor 字段中传递。

### proxy_object.h
- **设计意图**：远程 DBus 对象的本地代理。根据 introspection 信息构造接口描述符（interface_info），代理对象的 get_property/set_property/call_method 实际通过 sd_bus 调用远程 DBus 方法。`is_volatile` 标记属性为挥发性（每次读取都发起 DBus 调用而非缓存值）。[PATENT:proxy-object-introspection]

### validator.h (validate)
- **设计意图**：通用参数校验。`check_integer` 同时做范围校验和自动取整（浮点数整数化），`json` 校验 JSON 字符串合法性，`is_integer` 判断 double 是否可无损表示为整数。

### file_appender.h
- **设计意图**：日志文件后端。将格式化后的日志消息写入文件，支持 `flush_on_write` 策略（每次写入后 fsync 或定期刷新）。可动态设 debug_log 级别过滤。

### socket_appender.h
- **设计意图**：通过 Unix domain socket 发送日志到远程日志服务（如 syslog-ng）。支持心跳（heartbeat）保活检测，自动重连，可区分数种 socket 类型。

### socket_client.h
- **设计意图**：Unix domain socket 的通用客户端封装。connect/send/recv/recv_all/close 完整生命周期。底层基于 POSIX socket API。

### ipc_mutex.h
- **设计意图**：进程间互斥锁。基于共享内存实现 pthread_mutex（设置 PTHREAD_PROCESS_SHARED 属性）。支持带超时的 try_lock_for 和死进程检测（is_process_alive 检查 /proc/PID）。`preempt_condition can_preempt()` 在检测到持有锁的进程已死时允许当前进程抢占锁（防止死锁）。[PATENT:ipc-mutex-deadlock-preemption]

### ipc_shared_mutex.h
- **设计意图**：进程间读写锁。维护读者列表（最多 64 个进程槽），写者独占时阻塞所有读者和写者。`cleanup_dead_locks` 和 `aggressive_cleanup_readers_unsafe` 在检测到死进程时自动清理其持有的锁（避免死进程永久持有锁）。

### shared_mutex.h
- **设计意图**：本进程内的 shared mutex 实现，封装 std::mutex 提供读写锁语义。

### mutex_utils.h
- **设计意图**：提供高精度时间戳（`gettimeofday`）用于锁超时判断和时间窗口计算。

### function/call.h
- **设计意图**：函数调用的变体表示。`func_call` 结构体（可反射）封装函数名和参数，`is_function_call`/`is_relate_property` 判断 variant 值是否为函数调用表达式，`call` 方法实际执行函数调用并校验返回值。

### function/collection.h
- **设计意图**：按 position（路径）组织的函数集合。每个 position 绑定一个 service 和一组命名函数。`get(position, func_name)` 查找特定函数，`remove(position)` 移除某个 position 的所有函数。用于管理服务实例注册的自定义业务函数。

### function/parser.h
- **设计意图**：函数调用表达式解析器。解析 `func_name(arg1=val1, arg2=val2)` 格式的字符串，提取 func_call。同时解析引用属性表达式（`->obj.prop`）、同步属性表达式（`=func(...)`）、引用对象表达式（`->obj`）。

### property/detail.h
- **设计意图**：属性的扩展数据管理。存储 `ref_properties` 列表（属性关联到其他对象的属性）、函数调用缓存值。`notify` 和 `notify_update_shm` 分别触发 DBus 属性通知和共享内存同步。

### property/helper.h
- **设计意图**：属性处理辅助函数集。`find_related_object` 遍历引擎对象表按名称查找关联对象（用于 `->obj` 引用解析），`get_relate_property` 根据 relate_property 表达式获取关联对象的属性值（含方法调用和函数调用求值），`disconnect_all_connections` 在属性值重置时断开旧关联信号连接。

### property/processor.h
- **设计意图**：属性处理器注册表-工厂模式。`register_processor` 注册各种 processor 实现，`process_property_value` 遍历所有注册的 processor，由 matches 方法决定由哪个处理器处理该属性值字符串。[PATENT:property-processor-chain]

### property/processors.h
- **设计意图**：属性处理器注册入口函数。`register_property_processors()` 一次性注册 function_call_processor、ref_object_processor、ref_property_processor、sync_property_processor。

### property/ref_object.h
- **设计意图**：引用对象包装器。封装对象名称，延迟解析到实际的 `abstract_object*`（通过 helper::find_related_object）。提供 proxy 风格的对象访问（get_property/set_property/invoke/async_invoke）。

### function_call_processor.h (processor)
- **设计意图**：处理 `func_name(key=value, ...)` 格式的属性值。调用 `collection::get` 找到注册的函数并执行，将函数返回值设置为属性值。用于属性值依赖业务逻辑计算的场景。

### ref_object_processor.h
- **设计意图**：处理 `->object_name` 格式的引用对象属性。创建 `ref_object` 并初始化缓存（延迟到首次访问时解析对象指针）。用于属性值是对另一引擎对象的整体引用。

### ref_property_processor.h
- **设计意图**：处理 `->object_name.property_name` 格式的引用属性。建立源对象属性的信号连接到目标属性（源属性变化时自动更新目标属性值）。实现类似 Vue computed / reactive 的跨对象响应式绑定。[PATENT:cross-object-property-binding]

### sync_property_processor.h
- **设计意图**：处理 `=func_name(key=value)` 格式的同步属性。函数计算结果变化时自动同步到属性值（通过 setup_deferred_sync_connection 建立异步更新路径）。用于属性值来源是业务逻辑计算结果的场景。

### gvariant_convert.h
- **设计意图**：GVariant 与 mc::variant 的双向递归转换。`to_gvariant` 将 variant 按 D-Bus 类型签名（`g_variant_new` 系列函数）转换为 GVariant；`to_mc_variant` 反向转换。`gvariant_auto_free` RAII 管理 GVariant 资源。`get_sig_len` 计算类型签名串长度（array/dict/struct 的递归长度）。是 D-Bus 通信与引擎变体系统的桥梁。[PATENT:gvariant-recursive-conversion]

### harbor.h
- **设计意图**：进程内共享内存通信的中枢。每个进程启动一个 harbor，通过命名消息队列与其他 harbor 通信。维护 shm_pending_msgs（待回复的异步请求）、method_handler_map（本进程暴露的方法处理函数）、unique_name_map（service name 到 bus unique_name 的映射）、match_map（信号匹配规则）。`send_shm_msg` 通过共享内存消息队列发送请求，`reply_shm_msg` 发送响应。方法调用通过注册的 method_handler 统一分发（invoke_method → 查找 handler → 调用的结果 dbus_reply 回传）。[PATENT:shm-dbus-harbor]

### local_msg.h
- **设计意图**：不经过 DBus daemon 的内部消息表示。封装 method_return/error/member/path/interface/signature/args 等字段，对应 DBus 消息的语义但不经过 libdbus 序列化/反序列化。read() 返回已反序列化的 variants 参数。

### mock_shm.h
- **设计意图**：在没有 `/dev/shm` 或共享内存不可用时的进程内模拟实现。使用 mutex + 内存表模拟共享内存的消息队列、对象树、信号匹配功能。用于桌面开发的测试环境。

### serialize.h
- **设计意图**：基于 DBus 线格式（wire format）的消息序列化。`pack` 将 variants 数组编码为 DBus 兼容的字节流（含 endianness 标记和类型签名），`unpack` 反向解码。`write_arg` 按 variant 类型分发到 write_array/write_variant_elements/write_inner 等具体序列化方法。

### shm_tree.h
- **设计意图**：共享内存中的对象树。`register_object` 将引擎对象的属性值同步到共享内存的属性树中，其他服务可通过 `shm_timeout_call` 直接读取共享内存中的对象方法和属性（跳过 DBus daemon，降低延迟和序列化开销）。同时维护 MDB 路径索引（get_mdb_object/get_mdb_path/get_mdb_interface_owners 等）。[PATENT:shm-object-tree]

### bus_mode_impl.h (src)
- **设计意图**：阻塞式/非阻塞式总线实现的内部定义。阻塞式实现直接调用 libdbus 的同步接口（dbus_connection_send_with_reply_and_block），非阻塞式实现通过 boost::asio 集成到事件循环（watch 监控 dbus fd 可读/可写，收到消息后 dispatch）。两种实现共享相同的 virtual 接口，允许上层无感知切换。

### connection_impl.h
- **设计意图**：连接的底层实现。管理 `DBusConnection*` 的创建/销毁、watch_add/watch_remove（将 DBus 的 fd 事件集成到 boost::asio::io_context）、dispatch_status 状态机。`register_path` 将路径处理器注册到 DBus 连接。

### builtin_appenders.h
- **设计意图**：日志 appender 的注册入口。`register_builtin_appenders` 注册 file_appender 和 socket_appender；`bootstrap_default_logging` 初始化默认日志配置。

### l_dbus_blocking.h / l_dbus_nonblock.h / l_sd_bus.h
- **设计意图**：Lua C 绑定库，将 C++ DBus 能力暴露给 Lua 业务代码。阻塞式绑定（l_dbus_blocking）提供同步的 call/timeout_call；非阻塞式绑定（l_dbus_nonblock）提供 async_call 和 async_shm_timeout_call；l_sd_bus 提供简化的 sd_bus_open_user 入口。

### l_dbus_common.h / l_dbus_connection.h / l_dbus_error.h / l_dbus_message.h
- **设计意图**：Lua DBus 绑定的共享基础设施。l_dbus_common 提供错误处理和 metatable 访问公共函数；l_dbus_connection 管理 DBusConnection 的 Lua userdata；l_dbus_error 提供 error 对象的 Lua metatable；l_dbus_message 提供 message 对象的 Lua metatable（含 __tostring 和 __gc）。

### l_skynet_syms.h
- **设计意图**：Skynet（lua-coroutine 调度器）的 C++ 适配。通过查找 skynet 动态库的符号（dlsym），实现 C++ 上下文中调用 `run_skynet_context_message_dispatch` 驱动 Lua 协程调度。

### variant_convert.h (dft)
- **设计意图**：Lua stack 与 mc::variant 之间的类型转换适配器。处理 Lua table 与 mc::dict 的双向映射、Lua number 与 variant 数值类型的转换。

### l_error.h
- **设计意图**：Lua 错误对象的完整实现。提供 error_new/error_new_message_error（构造）/ error_tostring（格式化）/ error_args/error_traceback（调试信息）/ error_post_process（后处理）/ error_encode（JSON 编码）/ error_raise（抛出）/ error_index/error_newindex（属性访问）等完整的 Lua metatable 方法。

### l_mdb_access.h / l_mdb_service.h / l_privilege.h
- **设计意图**：MDB 访问的 Lua 绑定。l_mdb_access 将 proxy_object 暴露为 Lua userdata（含 __index/__newindex/__call 元方法）；l_mdb_service 提供 get_object 等查询函数；l_privilege 将 RBAC 权限常量注册到 Lua 全局空间。

### variant_utils.h
- **设计意图**：Lua stack 与 mc::variant/mc::variants 之间的通用转换工具。`variant_to_lua` 单个转换（variant → push 到 Lua stack），`lua_to_variant` 反向转换。处理嵌套的 dict/array 递归转换。

### l_interface.h / l_object.h
- **设计意图**：Lua 中创建并注册 DBus 接口/对象的绑定。允许 Lua 代码动态声明 DBus 方法处理器（`dbus_register_method` 回调）和信号发射。

### binary_op_node.h ~ variable_node.h (expr nodes)
- **设计意图**：各种 AST 节点的 evaluate 实现。分别处理二元运算、三元条件（?:）、函数调用、字面量、对象方法调用、属性访问（`.name`）、模板字符串（`` `...${}...` ``）、一元运算、变量访问。每个节点都实现 `evaluate(const context_base&)` 和 `to_string()` 接口。

### pending_call.h / timeout.h / watch.h
- **设计意图**：DBus dispatch 机制的内部实现。pending_call 管理待回复的异步请求（通过 `dbus_pending_call_set_notify` 注册回调，在 DBus 线程中收到回复后调用 handle_reply）；watch 将 DBus 的 fd 读写事件注册到 boost::asio::io_context（posix::stream_descriptor），在 epoll 触发时调用 dbus_watch_handle；timeout 将 DBus 的超时回调委托给 boost::asio::steady_timer。

### connection_manager.h
- **设计意图**：管理信号槽连接的连接 ID。维护 connection_id → 连接对象的映射，支持按信号类型批量删除连接。用于引擎层信号的生命周期管理（对象销毁时断开所有关联外部连接）。

### default_supervisor.h
- **设计意图**：默认的监督器实现。维护 managed_services 和 child_supervisors 两个集合，提供依赖感知的服务/子监督器管理、健康检查（is_healthy 检查所有子节点）、批量重启（restart_all_services/restart_dependent_services）。

### dependency_sorter.h
- **设计意图**：通用的依赖图拓扑排序工具。`build_dependency_graph` 从任意类型的 items + dependency_getter 函数构建依赖图；`sort_for_startup` 和 `sort_for_shutdown` 分别输出启动和停止的顺序；`has_circular_dependency` 检测是否有循环依赖。被 service_manager 和 supervisor 共用。

## 4. 数据流

### 4.1 应用启动流程

```
main()
  └─> app().set_version("1.0.0")
  └─> app().initialize(argc, argv)
      ├─> config_manager.parse_command_line()     // 解析 --config-file, --plugin-dir 等
      ├─> config_manager.load_config_file()       // 加载 YAML 配置 → variant dict
      ├─> config_manager.process_config()          // 按 kind 分发
      │    ├─> process_app_config()               // → app_config struct
      │    ├─> process_logging_config()           // → 初始化日志系统
      │    ├─> process_plugins_config()           // → 提取插件列表
      │    ├─> process_supervisors_config()       // → supervisor_config 列表
      │    └─> process_services_config()          // → service_config 列表
      ├─> plugin_manager.load_plugins()           // dlopen + dlsym("create_plugin")
      └─> service_manager.initialize_from_configs()
          ├─> build_dependency_graph(service_configs)  // 构建 DAG
          ├─> topological_sort(dag)                    // Kahn 算法 → 启动顺序
          └─> create_service_instance() foreach         // factory→create→init
  └─> app().start()
      └─> supervisor_manager.start_supervisors()
          ├─> root_supervisor.start()             // 按策略启动子 supervisor/服务
          └─> service_manager.start_services()    // 按启动顺序逐一 service->start()
  └─> app().exec()                                // 进入事件循环（boost::asio::io_context::run）

应用停止时反向执行（stop_services 按启动顺序的逆序调用 service->stop()）
```

### 4.2 DBus 方法调用数据流

```
┌──────────────┐     call/pcall/timeout_call      ┌──────────────┐
│ 调用方服务    │ ─────────────────────────────────> │ sd_bus       │
│ (engine::svc) │                                   │              │
└──────────────┘                                   │  is_blocking?│
                                                    └──────┬───────┘
                                          ┌────────────────┼────────────────┐
                                          ▼                ▼                ▼
                                   ┌──────────────┐ ┌─────────────┐ ┌──────────────┐
                                   │ blocking bus │ │ nonblock bus│ │  shm harbor  │
                                   │ dbus_call()  │ │ dbus_call() │ │shm_timeout_  │
                                   │              │ │              │ │call()        │
                                   └──────┬───────┘ └──────┬──────┘ └──────┬───────┘
                                          │                │               │
                                   dbus_connection_  boost::asio    shared memory
                                   send_with_reply_  event loop     message queue
                                   and_block         dispatch       (shm::harbor)
                                          │                │               │
                                          └────────────────┼───────────────┘
                                                           ▼
                                                  ┌─────────────────┐
                                                  │ DBus daemon     │
                                                  │ (dbus-daemon)   │
                                                  └────────┬────────┘
                                                           │
                                                  ┌────────▼────────┐
                                                  │ 目标服务        │
                                                  │ bus_mode_impl   │
                                                  │ dispatch()      │
                                                  └────────┬────────┘
                                                           │
                                                  ┌────────▼────────┐
                                                  │ watch::readable │
                                                  │ process_message │
                                                  └────────┬────────┘
                                                           │
                                                  ┌────────▼────────┐
                                                  │ 消息分发        │
                                                  │ invoke_method   │
                                                  │ (call_stack)    │
                                                  └────────┬────────┘
                           ┌──────────────────────────────┼──────────────────────────┐
                           ▼                              ▼                          ▼
                    ┌─────────────┐              ┌──────────────┐          ┌──────────────────┐
                    │ handler #1  │    ignored   │ handler #2   │ accepted │ context.set_result│
                    │ (MC_IGNORE) │ ──────────>  │ (正常处理)    │ ────────> │ MC_REPLY          │
                    └─────────────┘              └──────────────┘          └──────────────────┘
```

### 4.3 属性变更通知数据流

```
property<T>::set_value(new_value)
  ├─> set_value_impl(concrete_value)
  │    ├─> outsider_setter 校验(权限检查)
  │    └─> 存储新值
  ├─> notify()  // 触发 signal
  │    ├─> property_changed_signal.emit(value, *this)
  │    │    └─> DBus PropertiesChanged 信号 → 所有订阅的 DBus 客户端
  │    └─> property_update_shm_signal.emit(value, *this)
  │         └─> shm_tree 更新共享内存属性树 → 同进程其他服务可见
  ├─> [若有 ref_property 关联]
  │    └─> ref_property_processor 遍历关联属性列表
  │         └─> 逐一对目标属性调用 set_value()  // 响应式传递
  └─> [若有 sync_property 关联]
       └─> sync_property_processor 触发异步方法调用
            └─> 结果返回后自动更新属性值
```

### 4.4 表达式求值流程

```
mc::expr::engine::evaluate("var.a + func(b=42)", ctx)
  ├─> lexer::scan_tokens()                     // → [VAR("var"), DOT, IDENT("a"), PLUS, IDENT("func"), LPAREN, ...]
  ├─> parser::parse()                          // 递归下降
  │    ├─> conditional() → logical_or() → ...
  │    ├─> term(): left = property_access(var, "a"), right = function_call("func", {b=42})
  │    └─> make_binary_op(PLUS, left, right)  // AST: binary_op(property_access(var, a), func_call(func, {b:42}))
  ├─> binary_op_node::evaluate(ctx)
  │    ├─> left->evaluate(ctx)
  │    │    └─> property_access_node::evaluate(ctx)
  │    │         ├─> ctx.get_variable("var")       // → variant(obj_ref)
  │    │         └─> obj_ref.get_property("a")      // → variant(42)
  │    ├─> right->evaluate(ctx)
  │    │    └─> function_call_node::evaluate(ctx)
  │    │         ├─> builtin::get_instance().invoke("func", {b:42})
  │    │         └─> 返回函数执行结果
  │    └─> apply_op(PLUS, left_result, right_result)
  └─> 返回 variant 结果
```

## 5. 依赖关系

```
基础设施层:
  ├── boost (asio, program_options, property_tree)
  ├── dbus-1 (libdbus)
  ├── glib-2.0 (GVariant)
  ├── OpenSSL (ECDSA 签名验证)
  └── mcbase (内置基础库 - 反射、Variant、Dict、日志、信号槽、Future/Promise)

← mcbase                     (基础类型系统)
← boost/asio.hpp             (事件循环、异步 I/O)
← boost/program_options.hpp  (命令行参数解析)
← boost/property_tree/*.hpp  (XML 解析，用于 DBus Introspection)
← dbus-1                     (D-Bus 底层通信)
← glib-2.0                   (GVariant 类型系统)
← OpenSSL                    (ECDSA 签名验证)

下游消费者（consumed_by）:

libmcpp 是 openUBMC 的运行时基础设施层，几乎所有业务组件都依赖它：

【应用框架层消费方】
- 所有通过 MC_OBJECT / MC_INTERFACE 宏声明接口的业务组件
- 所有使用 mc::core::service_base 的服务组件
- 所有使用 mc::core::plugin 的插件组件

【具体业务组件消费方】
- component_drivers (驱动框架)
- ipmi_mgmt (IPMI 协议栈)
- chassis, thermal_mgmt, power_mgmt, compute_mgmt (机箱/散热/电源/计算管理)
- sensor_mgmt, devmon (传感器管理/设备监控)
- bios, storage, general_hardware, network_adapter, pcie_device (硬件组件)
- bcal (板级抽象层)
- account (账户管理)
- vpd, frudata (FRU/电子标签数据)
- lsw (交换板管理)
- bmc_upgrade_mgmt (固件升级)
- 以及所有其他 bmc.* 命名空间下的组件
```

## 6. 配置项

libmcpp 本身作为框架库不直接读取配置文件，而是由使用它的应用（如 ipmi_mgmt）通过 `config_manager` 加载配置。配置由 YAML 文件定义，经过 `mc::dict` 解析后按 kind 分发。核心配置 schema 定义在 `config_schema.h` 中：

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `app.plugin_dir` | `""` | string | 插件 .so 文件的搜索目录 |
| `app.plugins` | `[]` | string[] | 需要加载的插件名称列表 |
| `app.threads` | `0` | size_t | 进程总线程数（0 表示自动） |
| `app.work_threads` | `0` | size_t | 工作线程数 |
| `supervisor[].strategy` | `one_for_one` | enum | 监督策略：one_for_one/one_for_all/rest_for_one |
| `supervisor[].max_restarts` | `0` | int | 最大重启次数（时间窗口内） |
| `supervisor[].restart_window_seconds` | `5` | int | 重启计数重置时间窗口（秒） |
| `supervisor[].services` | `[]` | string[] | 该 supervisor 管理的服务列表 |
| `service[].type` | `""` | string | 服务类型（对应 service_factory 中注册的 key） |
| `service[].dependencies` | `[]` | string[] | 服务启动依赖的其他服务名称 |
| `service[].properties` | `{}` | dict | 服务专属属性（透传给 service::init） |
| `plugin[].version` | `""` | string | 插件版本号 |
| `plugin[].properties` | `{}` | dict | 插件专属属性 |
| `DBUS_SESSION_BUS_ADDRESS` | 环境变量 | env | 测试环境中指定 DBus session 地址 |
| `MC_SHARED_MUTEX_MAX_READERS` | 编译期宏 | int (编译选项) | IPC shared mutex 最大读者数，通过 meson_options.txt 的 `shared_mutex_max_readers` 配置 |
| `ENABLE_CONAN_COMPILE` | 编译期宏 | bool | 启用 Conan 编译模式（影响 OpenSSL 依赖和 mcbase 的子项目行为） |

## 7. 已实现创新点

### [PATENT:reflect-object-interface] 编译期反射对象-接口模型
通过 `MC_OBJECT`/`MC_INTERFACE` 宏 + CRTP 模板 + 变参模板推导（inherit_types），在 C++17 编译期自动生成对象的完整元数据（字段名、类型签名、偏移量、接口列表、继承链），支持运行时按名称查找属性/方法/信号，无需手写任何注册代码。编译阶段通过 `check_members` 静态断言校验接口声明与实现的完整性。

### [PATENT:property-processor-chain] 属性处理器责任链
通过 `property_processor_factory` 注册表模式 + `matches/process` 接口，将属性值的字符串表示（如 `->obj.prop`、`=func(a=1)`）按类型分发给对应的处理器（ref_object/ref_property/sync_property/function_call），每个处理器独立解析并建立相应的响应式绑定，处理器可扩展而无需修改核心属性系统。

### [PATENT:cross-object-property-binding] 跨对象属性响应式绑定
`ref_property_processor` 和 `sync_property_processor` 通过信号槽连接实现跨对象的属性依赖传递。源对象属性变更时自动触发目标对象属性的更新（push 模式），支持 `->obj.prop`（直接引用）和 `=func()`（计算属性）两种绑定语义，避免了轮询开销和数据不一致风险。

### [PATENT:shm-dbus-harbor] 共享内存 D-Bus 旁路通信
`harbor` + `shm_tree` 体系在进程内不同服务间建立了基于共享内存的消息通道。`shm_timeout_call` 通过共享内存消息队列 + 对象树直接完成方法调用和属性读取，完全绕开 dbus-daemon 的进程切换和消息序列化开销，将服务间调用的延迟降至微秒级。`mock_shm` 提供进程内模拟版本以支持桌面开发环境。

### [PATENT:shm-first-fit-allocator] 共享内存 First-Fit 分配器
在共享内存段内实现完整的动态内存分配（`allocate`/`deallocate`），采用 first-fit 策略遍历空闲块链表，支持块分裂（split_block）和释放时相邻块合并（coalesce）。配合 `offset_ptr<T>` 实现跨进程可用的智能指针（因为不同进程的共享内存虚拟地址不同，offset_ptr 存储相对偏移量）。

### [PATENT:ipc-mutex-deadlock-preemption] IPC 互斥锁死锁抢占
`ipc_mutex` 和 `ipc_shared_mutex` 在锁超时（try_lock_for）时通过 `/proc/PID` 检测锁持有者进程是否存活，若确认已死则允许当前进程抢占锁（can_preempt），自动清理死进程占用的锁槽，避免进程异常退出导致的永久死锁。

### [PATENT:expr-engine-recursive-descent] 递归下降表达式引擎
完整实现了词法分析器（`lexer`）+ 语法分析器（`parser`）+ AST 解释器（`node::evaluate`），支持算术/关系/逻辑/位运算、三元条件、函数调用、属性访问、模板字符串插值（`` `...${}...` ``），在 C++ 端可直接嵌入表达式，在 Lua 端通过 C API 桥接使用。表达式可求值输出为 `mc::variant` 或 `GVariant`（DBus 类型安全）。

### [PATENT:variant-c-api-lua-bridge] C ABI 桥接 Lua 能力
`variant_c_api.h` 通过 `extern "C"` 定义的纯 C 函数接口（`mc_variant_from_*` / `mc_engine_new` / `mc_engine_evaluate_as_gvariant`），使 LuaJIT FFI 可以安全地调用 C++ 引擎能力，避免 LuaJIT 直接操作 C++ 对象导致的 ABI 兼容性问题。

### [PATENT:error-message-registry] 分层错误注册表与转换
`error_message_converter` 加载 base.json（标准 Redfish 消息注册表）和 custom.json（OEM 扩展），将框架内部 `mc::error` 按 Registry 映射为 Redfish 标准格式（MessageId/Severity/Resolution/RelatedProperties），支持模板消息的参数替换。两层注册表合并的优先级策略允许 OEM 覆盖或扩展标准消息。

### [PATENT:service-dependency-dag] 服务依赖拓扑排序管理
`dependency_sorter` 提供通用的依赖图构建和拓扑排序（Kahn 算法），自动计算服务启动顺序（无依赖优先）和停止顺序（被依赖优先）。`has_circular_dependency` 通过检测最终入度非零节点识别循环依赖并抛出明确错误信息。被 `service_manager` 和 `supervisor` 共同复用。

### [PATENT:signature-based-validation] 类型签名递归校验
`mdb_validator` 根据 MDB 接口定义的 type signature（如 `"array[struct{count:int32,name:string}]"`）以递归下降方式校验 variant 值的类型合法性，支持 basic/array/struct/dict 嵌套校验、integer_range 边界检查、UTF-8 编码校验。在属性写入时统一通过此校验器保证数据类型合规。

### [PATENT:proxy-object-introspection] 基于 Introspection 的动态代理对象
`proxy_object` 通过发起 DBus Introspection 调用（`org.freedesktop.DBus.Introspectable.Introspect`）获取远程对象的接口定义 XML，解析后构建本地接口描述符（`interface_info`），代理 get/set property 和 call method 到对应的 DBus 调用。`is_volatile` 标记支持每次读取都发起 DBus 调用（而非缓存值），用于实时性要求高的场景。

### [PATENT:dynamic-dbus-object] 运行时动态 DBus 对象
`dynamic_object` 允许在运行时动态添加/删除 interface（含 property 的 getter/setter lambda 和 method 的 handler lambda），无需编译期 `MC_OBJECT` 宏。同时自动同步 property 到共享内存树（`update_shm_prop`），使动态对象也享有共享内存旁路性能。

### [PATENT:call-stack-context] 调用栈上下文与三层消息路由
`context_stack`（线程局部）追踪每次 DBus 方法调用的完整上下文（service/object/call_info/method/handler_status）。`handler_status` 实现三层路由：`accepted`（已处理）→ `ignored`（跳过当前 handler → 路由到下一个）→ `error`（处理失败），支持消息链式过滤和责任链模式，允许一个方法注册多个处理器按优先级依次尝试。

### [PATENT:debounce-algorithms] 多策略信号防抖算法集
提供四种防抖算法（sliding average / binary continue / general continue / median），每种算法封装为可复用的类，`get_debounce_val(val)` 在新采样到达时自动判断是否输出稳定值。`clear_debounce_val` 重置历史缓冲区。二进制防抖算法支持高/低电平的非对称确认计数。

### [PATENT:gvariant-recursive-conversion] GVariant 递归类型转换
`gvariant_convert` 实现 `mc::variant` 与 `GVariant` 的双向递归转换，支持 array/dict/struct 类型嵌套（通过 `get_sig_len`/`get_dict_len`/`get_struct_len` 计算类型签名长度并递归处理）。这是 D-Bus 类型系统与引擎变体系统之间的类型安全桥梁。

### [PATENT:declarative-config-schema] 声明式配置模式
`config_schema.h` 采用 Kubernetes-style 的声明式配置模型（api_version + kind + metadata + spec），每种资源类型（app/supervisor/service/plugin）有独立的 C++ struct 并通过 `MC_REFLECTABLE` 实现与 `mc::dict` 的双向序列化。`config_validator` 按类型提供静态 validate 方法。此模式使得配置可以 YAML 编辑、JSON Schema 校验、程序化生成和版本管理。

### [PATENT:mdb-lru-cache] MDB 查询 LRU 缓存
`mdb_service` 和 `mdb_access` 内置 LRU 缓存（基于 `lru_cache.h` 模板），缓存 MDB 对象查询结果。每次查询先在缓存中查找（O(1)），未命中才发起 DBus 调用，命中时自动将条目移到链表头部（LRU 更新），淘汰最久未使用的条目。`set_max_cache_size` 允许按场景调整缓存容量。

## 8. 设计局限与改进方向

**局限 1：编译期元数据的内存泄漏策略**
`interface<T>::metadata()` 方法在首次调用时 `new metadata_list` 并缓存到 `reflector` 的 extension 指针中，明确注释"这块内存就泄漏掉吧，跟随进程结束释放"。虽然后续调用通过 atomic compare_exchange_strong 避免了重复分配，但已分配但 cased 失败的临时对象被 delete，仅在成功 cased 后内存泄漏。对于长时间运行的 BMC 进程（可能数年不重启），这种可控泄漏无害，但对于嵌入动态加载/卸载场景，建议迁移到 static 存储期或使用 atexit 注册清理。

**局限 2：缺少统一的错误码体系**
虽然 `error_message_converter` 可以将 `mc::error` 映射为 Redfish 标准格式，但框架内部（engine/dbus/core 各层）仍有大量地方直接使用 `std::string` + `MC_THROW` 抛出任意异常消息。缺乏全局统一的错误码枚举和错误码→消息的集中管理，上层难以实现错误码级别的监控和告警。改进方向：定义框架级 `mc::error_code` 枚举，所有框架异常强制绑定错误码。

**局限 3：共享内存分配器的碎片化风险**
`shared_memory_allocator` 使用简单的 first-fit 算法 + 释放时相邻块合并，无紧凑（compaction）机制。在长期运行和频繁分配/释放场景下，可能导致严重的外部碎片（即使总空闲空间充足但无法满足大块分配）。改进方向：考虑引入 buddy system 或 slab allocator 替换 first-fit。

**局限 4：DBus 封装层可测试性不足**
`sd_bus` / `connection` 直接依赖 `libdbus` 的 C API 和系统 dbus-daemon，单元测试需要 `dbus_daemon_manager` 启动独立的 daemon 进程。这使得单元测试环境设置繁重、运行缓慢。改进方向：定义 `ibus_connection` 纯虚接口，`dbus_connection` 和 `shm_connection` 分别实现，业务代码依赖接口而非具体实现，实现真正的单元测试隔离。

**局限 5：表达式引擎与属性系统耦合过紧**
`expr::engine` 和 `property::processor` 通过 `property_helper` / `collection` 等类型深度交互，表达式引擎的 `object_context` 直接依赖 `engine::abstract_object`。这使得表达式引擎难以独立复用（如用于配置模板渲染之外的场景）。改进方向：将表达式引擎的 context 接口泛化为不依赖 engine 层的纯虚接口。

**局限 6：插件热加载缺少沙箱隔离**
`plugin_manager` 通过 `dlopen` 直接加载 .so 到主进程地址空间，插件崩溃会导致整个 BMC 进程崩溃。同时缺少插件间的符号隔离（`RTLD_GLOBAL` 可能导致符号冲突），以及插件版本兼容性校验。改进方向：考虑插件进程外执行（进程隔离）+ IPC stub/skeleton 生成。

**局限 7：宏定义过度依赖 Boost.Preprocessor**
`MC_REPLY_ERROR` / `MC_REPLY_ERROR_AND_THROW` 等宏使用 `BOOST_PP_VARIADIC_TO_SEQ` / `BOOST_PP_SEQ_FOR_EACH` 等重度预处理器技巧，导致编译错误信息晦涩难懂（错误常显示在展开后的上百行宏中，而非用户代码行）。改进方向：C++20 的 `__VA_OPT__` 和 Concept 可大幅简化此类宏，建议在支持 C++20 的平台迁移。

**局限 8：IPC 共享内存缺乏跨发行版兼容性保证**
`shared_memory` 使用 System V 共享内存（shmget/shmat/shmctl），不同 Linux 发行版的 `shmmax`/`shmall` 内核对共享内存段大小的默认限制差异较大。此外，`/dev/shm` 在某些容器化部署中可能不可用或大小受限。改进方向：考虑增加 POSIX shm（shm_open）作为替代后端，提供自动回退机制。
