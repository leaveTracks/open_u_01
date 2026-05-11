---
component: devmon
layer: mds_framework
category: [device_management, hardware_discovery, driver_framework]
deps: [algorithm, app_schema.h, atomic, boost/asio.hpp, cbus.h, cchip.h, chip.h, chrono, cobject.h, csr_parser.h]
consumed_by: [sensor_mgmt, component_drivers, bcal]
primary_lang: [c/cpp]
---

# devmon -- 设备监控与管理框架

## 1. 职责概述

devmon 是 openUBMC 的**设备管理核心框架**，运行于 BMC 的 ARM64 Linux 系统之上，作为独立服务进程（`devmon_service`）运行。其核心职责包括三个方面：

**设备生命周期管理**：通过 `device_manager` 接收硬件发现层（hwdiscovery）下发的 CSR（Component Structure Representation，部件结构描述）配置文件，解析 Unit/Connector/Objects/ManagementTopology 等字段，根据 `Compatible` 兼容性列表通过 `dlopen`/`dlsym` 动态加载对应的驱动 `.so` 插件，执行 `ctor`/`init`/`start` 生命周期函数完成设备对象实例化、注册到设备树，并在设备移除时调用 `stop` 完成清理。

**拓扑结构构建**：CSR 中包含设备的管理拓扑（ManagementTopology），描述总线（I2C/GPIO/Hisport）与芯片（Chip）之间的层级连接关系。`device_csr` 解析拓扑并对对象名执行总线映射与位置后缀重命名（将模板对象名转换为带 position 的实际对象名），然后 `device_topo` 在 C++ 对象层面构建 Chip-Bus 的树形拓扑结构（`m_chip_map`/`m_bus_map`），支持拓扑的 dump 输出和运行时查询。

**设备发现与热插拔**：`topology_discovery` 启动时主动调用 hwdiscovery 服务的 `GetManagedObjects` 拉取已存在的所有 ObjectGroup；同时注册 D-Bus `InterfacesAdded`/`InterfacesRemoved` 信号监听（路径命名空间 `/bmc/kepler/ObjectGroup`），当新硬件插入或拔出时自动触发设备添加（`add_device`）或移除（`remove_device`），实现运行时的热插拔支持。

devmon 对外暴露 D-Bus 服务 `bmc.kepler.devmon`，通过 `root_object`（路径 `/bmc/dev`）和 `root_topo_object`（路径 `/bmc/dev/topology`）提供 `bmc.dev` 接口，包含 `AddDevice` 和 `RemoveDevice` 两个方法。同时为每个发现的设备组创建 `ObjectGroup` 对象（路径 `/bmc/dev/ObjectGroup/{position}`），提供 `bmc.dev.ObjectGroup` 接口的 `GetObjects` 和 `GetTopology` 方法。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| `bmc.dev.AddDevice(csr_file, connector)` | 对外提供 | D-Bus 方法 | 接收 CSR 文件路径和连接器信息，触发设备创建流程（CSR 解析 -> 驱动加载 -> 对象创建 -> 拓扑构建） |
| `bmc.dev.RemoveDevice(context, connector)` | 对外提供 | D-Bus 方法 | 接收连接器信息，停止驱动、注销对象、移除拓扑节点并清理 Unit 元数据 |
| `bmc.dev.ObjectGroup.GetObjects(ctx, owner)` | 对外提供 | D-Bus 方法 | 查询指定 position 下的设备对象列表，返回类名、对象名、属性 JSON 等信息 |
| `bmc.dev.ObjectGroup.GetTopology(ctx)` | 对外提供 | D-Bus 方法 | 获取指定 position 的设备拓扑结构 |
| `bmc.kepler.ObjectGroup.GetTopology(ctx)` | 对外调用 | D-Bus 方法 | 调用 hwdiscovery 获取原始拓扑 JSON 字符串 |
| `bmc.kepler.ObjectGroup.GetObjects(ctx, owner)` | 对外调用 | D-Bus 方法 | 调用 hwdiscovery 获取对象列表和 lifecycle 信息 |
| `org.freedesktop.DBus.ObjectManager.GetManagedObjects` | 对外调用 | D-Bus 方法 | 启动时拉取所有已注册的 ObjectGroup 对象 |
| DBus `InterfacesAdded` 信号监听 | 外部输入 | D-Bus 信号 | 监听 `/bmc/kepler/ObjectGroup` 路径命名空间下新 ObjectGroup 接口的添加，触发 add_device |
| DBus `InterfacesRemoved` 信号监听 | 外部输入 | D-Bus 信号 | 监听 `/bmc/kepler/ObjectGroup` 路径命名空间下 ObjectGroup 接口的移除，触发 remove_device |
| `register_device_driver(device_driver_t**, uint8_t*)` | 对外调用 | C-ABI (dlsym) | devmon 通过 `dlsym` 调用驱动 `.so` 中导出的唯一符号，获取驱动实例表和数量 |
| `on_dump(context, file_path)` | 内部导出 | 服务框架回调 | 将设备拓扑、Scanner/Accessor 快照、驱动加载信息、JBOG 管理信息 dump 到指定目录 |

## 3. 内部模块

E:\openUBMC2\devmon\include\devmon/
    └── driver_abi.h  # C-ABI驱动接口协议头文件

E:\openUBMC2\devmon\src\
    ├── devmon.h  # devmon_service 服务主类声明
    ├── utils.h  # 工具类：构建类型判断、连接器解析、产品信息读取
    ├── devmon.cpp  # 服务生命周期实现：init/start/stop/cleanup/dump 系列
    ├── main.cpp  # 进程入口：注册服务、配置线程池、启动事件循环
    └── utils.cpp  # 工具函数实现

E:\openUBMC2\devmon\src\device\
    ├── csr.h  # 设备CSR解析核心：Unit/Connector/device_csr 结构体定义
    ├── driver.h  # 驱动动态加载：device_driver（单驱动）、device_driver_factory（驱动工厂单例）
    ├── manager.h  # 设备管理入口：add_device/remove_device 流程编排
    ├── csr.cpp  # CSR解析与设备对象创建的主体实现（含拓扑处理、占位符替换、管道表达式求值）
    ├── driver.cpp  # dlopen/dlsym 驱动加载、注册、缓存管理
    └── manager.cpp  # 设备添加/移除的编排逻辑

E:\openUBMC2\devmon\src\discovery\
    ├── app_schema.h  # 应用Schema管理：从 app 路径加载类定义、属性类型、接口信息
    ├── csr_parser.h  # CSR解析管道：parse/match/rename/append/arrange/analyze 任务链
    ├── csr_utils.h  # CSR工具函数：同步/引用语法判断、属性类型检测、对象信息查询
    ├── global_model.h  # 全局模型：根据产品ID/板卡ID加载 global.json，注册全局对象
    ├── object_group.h  # ObjectGroup 对象定义：object_group_root + object_group
    ├── object_group_interface.h  # ObjectGroup D-Bus 接口：GetObjects/GetTopology 方法
    ├── root_interface.h  # 根接口 bmc.dev：AddDevice/RemoveDevice 方法声明
    ├── root_object.h  # Devmon 根对象：注册在 /bmc/dev
    ├── app_schema.cpp  # Schema文件解析实现
    ├── csr_parser.cpp  # CSR多任务管道解析实现
    ├── csr_utils.cpp  # 同步/引用/表达式提取等工具实现
    ├── object_group.cpp  # ObjectGroup 对象初始化实现
    ├── object_group_interface.cpp  # GetObjects/GetTopology 方法实现
    ├── root_interface.cpp  # AddDevice/RemoveDevice 实现（含 CSR 文件读取、csr_parser 调用、ObjectGroup 创建）
    └── root_object.cpp  # 反射注册

E:\openUBMC2\devmon\src\drvlib\bus\gpio/
    ├── gpio.h  # GPIO总线驱动（继承 cbus）
    └── gpio.cpp  # GPIO read/write 实现

E:\openUBMC2\devmon\src\drvlib\bus\hisport/
    ├── hisport.h  # Hisport总线驱动（继承 cbus）
    └── hisport.cpp  # Hisport read/write 实现

E:\openUBMC2\devmon\src\drvlib\bus\i2c/
    ├── i2c.h  # I2C总线驱动（继承 cbus）
    └── i2c.cpp  # I2C read/write 实现

E:\openUBMC2\devmon\src\drvlib\chip\chip/
    ├── chip.h  # 通用Chip驱动（继承 cchip）
    └── chip.cpp  # Chip read/write 实现

E:\openUBMC2\devmon\src\haslib\inc/
    ├── cbus.h  # 总线抽象基类：包含 id/name/type/host_id 属性和前级器件指针（m_left_chip）
    ├── cchip.h  # 芯片抽象基类：包含前级总线（m_left_bus）、所在总线（m_host_bus）、前级器件（m_left_chip）指针
    └── cobject.h  # 硬件对象基类：name + m_position 属性

E:\openUBMC2\devmon\src\haslib\src\
    ├── cbus.cpp  # 总线基类实现
    ├── cchip.cpp  # 芯片基类实现
    └── cobject.cpp  # 硬件对象基类实现

E:\openUBMC2\devmon\src\topology\
    ├── device_topo.h  # 设备拓扑管理器：Chip/Bus节点的创建、缓存和拓扑树维护
    ├── root_topo_object.h  # 拓扑根对象：注册在 /bmc/dev/topology
    ├── topology_discovery.h  # 拓扑发现引擎：信号监听、设备拉取、设备添加请求
    ├── device_topo.cpp  # 拓扑构建核心实现（递归构建Chip/Bus树、dump输出）
    └── topology_discovery.cpp  # D-Bus信号监听、fetch_objects、do_request_topology 实现


### driver_abi.h
- `status_t register_device_driver(device_driver_t** device_driver, uint8_t* count)` :49
- **设计意图**: 定义 devmon 框架与驱动 `.so` 插件之间的 C-ABI 二进制契约。使用 `extern "C"` 避免 C++ 名称修饰（name mangling），确保不同编译器（GCC/Clang）构建的驱动均可被 devmon 加载。`device_driver_t` 结构体通过纯函数指针（ctor/init/start/stop/dump）描述设备的完整生命周期，每个驱动 `.so` 仅需导出 `register_device_driver` 一个符号即可注册多类设备。

### devmon.h
- `bool init(mc::dict args)` :43
- `bool start()` :44
- `bool stop()` :45
- `void cleanup()` :46
- `void on_dump(...)` :47
- `void dump_scanners_info(...)` :48
- `void dump_accessors_info(...)` :49
- `void dump_chips_access_info(...)` :50
- `void dump_drivers_load_info(...)` :51
- `void dump_jbog_manager_info()` :52
- **设计意图**: `devmon_service` 是 devmon 的服务主类，继承自 `mc::engine::service`，管理整个设备监控服务的生命周期。`init` 阶段加载 app schema 和 global model 并设置驱动路径；`start` 阶段创建根对象（Devmon/DevTopology/ObjectGroupRoot）、初始化拓扑管理器并启动发现流程；`stop` 阶段安全关闭拓扑发现；`on_dump` 及其子方法提供完整的诊断信息导出功能（拓扑 dump、Scanner/Accessor 扫描器快照、驱动加载信息、芯片访问统计、JBOG 管理器信息），用于故障定位和运维诊断。

### utils.h
- `static BuildType get_build_type()` :36
- `static std::optional<unit> get_connector_unit(...)` :72
- `static std::optional<std::pair<std::string, std::string>> get_product_info()` :78
- **设计意图**: 提供编译时和运行时的工具函数。`get_build_type` 根据编译宏区分 Debug/Release/DT 三种构建模式，影响超时参数和全局配置路径选择；`get_connector_unit` 安全地从连接器字典中提取 Unit 信息，用于 remove_device 时加载兼容驱动并调用 stop；`get_product_info` 通过读取硬件寄存器（innerbus）获取产品ID和板卡ID，用于定位对应产品的 global.json 配置文件。

### csr.h
- `void validate_unit()` :30
- `device_driver& load_compatible_driver()` :31
- `void validate_connector()` :41
- `void validate_csr()` :59
- `std::pair<...> create_devices_object(...)` :60
- `void remove_devices_object(...)` :63
- `void init_functions(...)` :64
- `void init(const mc::variant& csr, mc::dict connector)` :65
- `mc::dict process_topology_object()` :80
- `mc::dict get_processed_objects()` :83
- `void create_child_device(...)` :86
- `void create_childs_device(...)` :87
- `mc::engine::abstract_object* create_component_device(...)` :88
- `void create_common_devices(...)` :89
- `mc::engine::abstract_object* find_parent_object(...)` :90
- **设计意图**: `device_csr` 是设备从 CSR 配置到运行时对象的转换核心。它将 CSR 结构（Unit/Connector/Objects/ManagementTopology）映射为 C++ 结构体（`unit`/`connector`），完成三大处理管道：(1) **占位符替换**：递归处理所有 Objects 中的 `${Position}`/`${Slot}`/`${SystemId}` 等占位符，并支持 `expr(...)` 管道表达式求值；(2) **拓扑处理**：建立模板总线名到实际总线名的映射，对非总线对象名追加 `_{position}` 后缀实现多实例区分；(3) **对象创建**：按 Unit 兼容性列表加载驱动，先创建主部件设备对象（`create_component_device`），再创建驱动中注册的子设备（`create_childs_device`），最后为剩余 Objects 创建通用设备（`create_common_devices`），并通过 `finalize_device_setup` 统一调用 `start` 启动设备业务。

### driver.h
- `device_driver(const std::string& driver_name)` :43
- `void load(const std::string& driver_path)` :46
- `void load_file(const std::string& library_file)` :47
- `void unload()` :48
- `device_driver_t& get_device(std::string& device_name)` :50
- `const device_drivers& get_devices()` :51
- `void set_device_driver(device_drivers* device_driver)` :53
- `std::string_view get_name()` :54
- `void register_driver()` :57
- `static device_driver_factory& get_instance()` :70
- `device_driver& get_device_driver(const std::string& driver_name)` :71
- `device_driver& get_device_driver(const std::string& driver_name, driver_abi_version abi_version)` :72
- `void set_driver_path(const std::string& driver_path)` :73
- `void set_device_driver(...)` :75-76
- **设计意图**: 实现驱动动态加载的两层抽象。`device_driver` 封装单个 `.so` 驱动库：通过 `dlopen` 加载、`dlsym("register_device_driver")` 获取导出符号、收集驱动注册的多个 `device_driver_t` 设备实例；记录加载耗时、成功/失败状态到全局 `s_load_info_table` 用于诊断。`device_driver_factory` 是驱动工厂单例，按驱动名缓存已加载的 `device_driver` 实例，避免重复加载，并支持多 ABI 版本（abi_v1/abi_v2）的并行缓存。ABI v1 优先查找 `libCsr1{name}.so` 回退到 `lib{name}.so`；ABI v2 直接查找 `lib{name}.so`。`set_device_driver` 方法用于 DT 测试环境注入模拟驱动。

### manager.h
- `static device_manager& get_instance()` :24
- `void add_device(mc::engine::service* service, const std::string& csr_file, mc::dict connector)` :26
- `void remove_device(const mc::dict& connector)` :27
- `void remove_device(const std::string& position)` :28
- **设计意图**: `device_manager` 是设备管理流程的编排器，作为单例协调 CSR 解析、驱动加载、对象创建和拓扑构建的完整流程。`add_device` 执行：解析 CSR JSON -> 初始化 `device_csr` -> 处理拓扑对象 -> 创建设备对象 -> 添加到 `device_topo` -> 保存 Unit 信息 -> 添加拓扑节点 -> 完成子设备创建和启动。支持两种 `remove_device` 重载：(1) 通过完整的 connector 字典，自动提取 position 和 Unit 后调用驱动 stop；(2) 仅通过 position 字符串，从之前保存的 Unit 信息构造 connector 后执行移除。同时校验 `GroupPosition` 合法性并防止重复添加同一 position 的设备。

### app_schema.h
- `void init(std::unordered_map<std::string, std::string>& app_paths)` :53
- `void load(std::vector<std::string> paths)` :55
- `class_base_info get_class_info(const std::string& class_name, mc::dict& ctx)` :57
- `std::string get_property_intf(...)` :58
- `std::string get_property_type(...)` :59
- `std::string get_property_origin_name(...)` :60
- `void parse_schema(std::string app, mc::dict& schema)` :66
- `std::string extract_type_from_ref(const std::string& ref)` :67
- `property_info parse_property(...)` :68
- **设计意图**: `app_schema` 管理应用的元数据模式（schema）信息。从指定的 `app_paths`（如 `/opt/bmc/apps/`）加载各应用的 `schema.json` 文件，解析每个类的属性列表、属性类型、接口归属和原始名称（title）。为 CSR 解析器中的属性类型检查、接口查找和引用解析提供元数据查询能力。`$ref` 格式的类型定义（如 `#/definitions/HealthStatus`）被标准 JSON Schema 机制解析为实际类型名。

### csr_parser.h
- `raw_data_t(...)` :33
- `parse_task(...)` :47-50
- `match_task(...)` :59-60
- `rename_task(...)` :65-74
- `append_task(...)` :77
- `analyze_task(...)` :94
- **设计意图**: `csr_parser` 实现 CSR 配置的责任链解析管道。五个解析任务按序执行：(1) **match_task**：根据 BusMap 匹配总线对象，建立模板到实际的映射；(2) **rename_task**：重命名管理拓扑和对象中的引用名（同步/引用属性的对象名替换）；(3) **append_task**：根据 E2P 属性确定连接器对象并追加到 Objects；(4) **arrange_task**：按引用计数排序对象，高引用对象优先处理；(5) **analyze_task**：最终分析解析每个对象，确定其 app/class_name/path/interface 归属，分离常规对象和 Func_ 函数对象，供 `object_group_data` 保存。静态方法 `parse()` 作为统一入口。

### csr_utils.h
- `bool is_sync(...)` :61, `bool is_ref(...)` :68, `bool is_ref_presence(...)` :77, `bool is_func_call(...)` :84
- `std::string get_class_name(...)` :91
- `bool is_prop_type_integer(...)` :100
- `std::vector<ref_sync_target> get_ref_targets(...)` :107
- `std::vector<ref_sync_target> get_sync_targets(...)` :114
- `std::string replace_sync_objects(...)` :122
- `std::string replace_ref_object(...)` :130
- `std::vector<std::string> get_prop_expr(...)` :138
- `mc::dict convert_topology(...)` :145
- `instance_info_t get_instance_info(...)` :154
- `std::tuple<...> get_property_intf(...)` :163, :172
- `std::string get_connector_position(...)` :179
- **设计意图**: 提供 CSR 属性和拓扑处理的所有静态工具函数。核心能力包括：(1) **语法识别**：通过前缀 `<=/` 识别同步属性、`#/` 识别引用属性、`expr(` 前缀或 `|>` 管道操作符识别表达式调用；(2) **目标解析**：从同步/引用字符串中提取目标对象名、接口名和属性名；(3) **名称替换**：将属性值中的对象名按映射表替换为实际名称；(4) **拓扑转换**：将管理拓扑从嵌套 dict 格式转换为平铺数组格式；(5) **位置提取**：从 connector 的 `GroupPosition` 字段提取标准化位置字符串（整数转十六进制、奇数长补零）。`object_group_data` 类则管理 position 维度的对象组数据存储（二层哈希表，position -> owner -> object_group_t），并维护设备对象映射（`m_device_objects`），为 GetObjects/GetTopology 提供数据源。

### global_model.h
- `parse_config(path)` :46
- `nlog("load product global.json to register global object")` :82
- `wlog("Failed to read global.json")` :91
- **设计意图**: `global_model` 管理全局持久化对象的元信息。启动时根据产品ID和板卡ID（通过 `utils::get_product_info()` 读取硬件寄存器获得）加载对应路径的 `global.json` 文件（如 `global_{productId}_{boardId}.json`），解析 `Global.interfaces` 中定义的全局对象路径和属性列表。为 CSR 解析器中的全局引用（`#/global/...`）提供跨位置的对象信息查询，使得不同设备组的对象可以通过全局模型建立关联。

### object_group.h
- `static void create_object(mc::engine::service* service)` :28
- `void init(std::string position, uint64_t online_timestamp, uint8_t slot)` :39
- **设计意图**: 定义 ObjectGroup 层级对象。`object_group_root` 是 ObjectGroup 路径的根节点（`/bmc/dev/ObjectGroup`）；`object_group` 则代表一个物理槽位的设备组对象（路径 `/bmc/dev/ObjectGroup/{position}`），持有 position、online_timestamp（从服务启动到设备上线的 tick 差）、slot 等属性，并绑定 `object_group_interface` 对外提供查询能力。

### object_group_interface.h
- `object_group_tuple_t GetObjects(std::map<std::string, std::string> ctx, std::string_view owner)` :40
- `std::string GetTopology(std::map<std::string, std::string> ctx)` :41
- `void init(std::string position, uint64_t online_timestamp, uint8_t slot)` :42
- **设计意图**: `object_group_interface` 是 `bmc.dev.ObjectGroup` 接口的实现，提供四个属性（Position/Owners/OnlineTimestamp/Slot）和两个方法。`GetObjects` 从 `object_group_data` 中按 position 和 owner 查询设备对象列表并序列化为字符串；`GetTopology` 返回该 position 的拓扑 JSON。为上层服务（如 Redfish 资源管理器）提供设备发现数据的标准化查询接口。

### root_interface.h
- `void add_device(const std::string& csr_str, mc::dict connector)` :27
- `void remove_device(std::map<std::string, std::string> context, const mc::dict& connector)` :28
- **设计意图**: `root_interface` 是 `bmc.dev` 接口的实现，挂载在 `root_object`（`/bmc/dev`）和 `root_topo_object`（`/bmc/dev/topology`）上。`add_device` 方法接收 CSR 文件路径，读取 JSON 内容后委托 `device_manager` 执行设备创建，并调用 `csr_parser::parse()` 执行责任链解析，最后创建对应的 ObjectGroup 对象。`remove_device` 委托 `device_manager` 移除设备并注销 ObjectGroup。它既是 hwdiscovery 通知 devmon 的入口，也是测试和运维场景下手动添加设备的接口。

### root_object.h
- `ilog("root object created")` :37
- **设计意图**: `root_object` 是 devmon 服务在引擎对象表中的根节点（对象名 "Devmon"，路径 `/bmc/dev`），携带 `root_interface` 接口。作为整个设备管理服务的命名锚点，其他设备对象均通过 `@Parent` 引用或 Unit Name 匹配的方式挂载到其下或子对象下。

### device_topo.h
- `void init(mc::engine::service* service)` :62
- `void add_device_object(...)` :65, `void remove_device_object(...)` :66, `mc::shared_ptr<...> get_device_object(...)` :67
- `void dump_topology(const std::string& directory_path)` :68
- `void save_unit_info(...)` :71, `std::optional<mc::dict> get_unit_info(...)` :72, `void remove_unit_info(...)` :73
- `driver_abi_version get_driver_abi_version_for_position(...)` :88
- `bool validate_and_store_driver_abi_version(...)` :89
- `void clear_position_metadata(...)` :90
- `get_chip_node(...)` :98, `get_bus_node(...)` :101
- `mc::engine::abstract_object* get_parent_object(...)` :104
- `std::shared_ptr<T> find_existing_device_object(...)` :111
- **设计意图**: `device_topo` 是设备拓扑的核心管理器，维护三张核心映射表：`m_device_map`（position -> 设备主对象）、`m_chip_map`（芯片名 -> Chip 对象）、`m_bus_map`（总线名 -> Bus 对象）。拓扑构建从拓扑数据的 Anchor 节点出发，递归处理 Buses 和 Chips 的层级关系，通过 `get_chip_node`/`get_bus_node` 创建或复用 Chip/Bus 对象，建立 `m_left_bus`/`m_host_bus`/`m_left_chip` 的前后级关联。`add_topology` 是拓扑构建的入口，支持按 position 校验 ABI 版本一致性。`dump_topology` 递归遍历对象树生成文本格式的树形结构输出。额外管理 Unit 信息（`m_unit_info_by_position`），为 remove_device 提供设备信息恢复能力。

### root_topo_object.h
- `ilog("root topo object created")` :37
- **设计意图**: `root_topo_object` 是拓扑树的根节点（对象名 "DevTopology"，路径 `/bmc/dev/topology`），也携带 `root_interface` 接口。作为 `dump_chips_access_info` 遍历设备树时的起始节点，区分于业务对象的 `root_object`。

### topology_discovery.h
- `static topology_discovery& get_instance(mc::engine::service* service = nullptr)` :40
- `void normal_discovery()` :43
- `void cleanup()` :46
- `void listen_discovery_signal()` :55
- `void fetch_objects()` :57
- `void do_request_topology(const std::string& object_group_path)` :59
- `bool is_service_valid()` :62
- **设计意图**: `topology_discovery` 是设备发现的主动引擎。`normal_discovery` 启动两个并行流程：(1) 调用 `fetch_objects` 通过 D-Bus 调用 hwdiscovery 的 `GetManagedObjects` 拉取已存在的所有 ObjectGroup 对象，按 object_path 字典序排序后依次调用 `do_request_topology` 获取拓扑和对象数据，通过 `device_topo::add_topology` 构建拓扑；(2) 调用 `listen_discovery_signal` 注册 D-Bus 信号监听，通过 `mc::runtime::make_io_strand` 串行化信号处理保证线程安全，当检测到 `bmc.kepler.ObjectGroup` 接口的添加或移除时，动态触发设备 add/remove 操作。`cleanup` 方法设置 `m_is_active` 为 false 防止悬空指针访问。超时配置在 DT 环境为 1 秒，生产环境为 60 秒，通过 `TOPOLOGY_DISCOVERY_TIMEOUT_MS` 宏控制。

### cbus.h
- `virtual int read()` :35
- `virtual int write()` :36
- **设计意图**: `cbus` 是硬件总线（I2C/GPIO/Hisport）的 C++ 抽象基类，继承自 `cobject`。除 `read`/`write` 虚方法外，持有 `m_left_chip`（前级器件指针）用于建立总线到芯片的拓扑关联。定义 id/name/type/host_id 等标识属性，为不同总线协议提供统一的多态访问接口。

### cchip.h
- `virtual int read()` :38
- `virtual int write()` :39
- **设计意图**: `cchip` 是硬件芯片（如 LM75/EEPROM/PCA9555 等）的 C++ 抽象基类，继承自 `cobject`。持有三个拓扑关联指针：`m_left_bus`（前级总线/通道）、`m_host_bus`（芯片所在的总线）、`m_left_chip`（前级芯片），精确建模 I2C 等总线拓扑中 Chip -> Bus -> Chip 的层级关系。`read`/`write` 虚方法供具体芯片驱动覆盖实现。

### cobject.h
- `cobject()` :20
- **设计意图**: `cobject` 是所有硬件对象（总线、芯片）的基类。提供 `name`（对象名称）和 `m_position`（物理槽位位置）两个基础属性，是所有硬件抽象层的公共祖先。

### chip.h / gpio.h / hisport.h / i2c.h
- `int read()` :20
- `int write()` :21
- **设计意图**: 这四个类分别是 chip/Gpio/Hisport/I2c 的驱动实现 stub（存根）。它们继承自对应的基类（`cchip`/`cbus`），提供 `read`/`write` 具体实现，并通过 `extern "C"` 导出 `get_class_name()` 和 `create_*_object()` 工厂函数，供 HAS 层按类名动态创建硬件访问对象。这些 stub 位于 devmon 源码树内的 `drvlib/` 目录，在实际运行时会由 `component_drivers` 提供的完整版本所取代。

## 4. 数据流

```
                        ┌─────────────────────────┐
                        │    hwdiscovery 服务       │
                        │  (硬件发现层)             │
                        └───────────┬─────────────┘
                                    │ D-Bus 信号/方法调用
                    ┌───────────────┼───────────────┐
                    │               │               │
           InterfacesAdded   GetManagedObjects  InterfacesRemoved
                    │               │               │
                    ▼               ▼               ▼
            ┌───────────────────────────────────────────┐
            │      topology_discovery (发现引擎)         │
            │  - listen_discovery_signal() : 信号监听    │
            │  - fetch_objects()         : 主动拉取      │
            │  - do_request_topology()   : 请求拓扑      │
            └───────────────────┬───────────────────────┘
                                │ GetTopology/GetObjects
                                │ 调用 hwdiscovery
                                ▼
            ┌───────────────────────────────────────────┐
            │      root_interface (bmc.dev 接口)         │
            │  - AddDevice(csr_file, connector)          │
            │  - RemoveDevice(context, connector)        │
            └───────────────────┬───────────────────────┘
                                │
                                ▼
            ┌───────────────────────────────────────────┐
            │      device_manager (设备管理编排器)        │
            │  - add_device() / remove_device()          │
            └───────┬───────────────────────┬───────────┘
                    │                       │
          ┌─────────▼─────────┐   ┌────────▼──────────┐
          │   device_csr      │   │   device_topo      │
          │  (CSR解析引擎)     │   │  (拓扑管理器)       │
          │                   │   │                    │
          │ 1.占位符替换       │   │ add_topology():    │
          │ 2.拓扑对象处理      │   │  build_bus_mapping │
          │ 3.驱动加载         │──▶│  create_chip_nodes │
          │ 4.设备对象创建      │   │  create_bus_nodes  │
          │ 5.函数初始化       │   │  link_relationships│
          │ 6.子设备创建       │   └────────────────────┘
          │ 7.device.start()  │            │
          └───────────────────┘            │
                    │                      │
                    ▼                      ▼
          ┌─────────────────────────────────────────────┐
          │         mc::engine 对象表                     │
          │  /bmc/dev               (Devmon 根对象)       │
          │  /bmc/dev/topology      (DevTopology 根对象)  │
          │  /bmc/dev/ObjectGroup/  (ObjectGroup 列表)    │
          │   ... 设备子对象 (Scanner/Accessor/...)       │
          └─────────────────────────────────────────────┘
```

**详细流程说明**：

1. **启动发现阶段** (`topology_discovery::normal_discovery`)：
   - 调用 hwdiscovery 的 `GetManagedObjects` 拉取所有已注册的 ObjectGroup
   - 对每个 ObjectGroup 调用 `GetTopology` 获取拓扑（经 `mc::dbus::serialize::deserialize` 反序列化）
   - 调用 `GetObjects` 获取对象列表（`[position, objects, life_cycle]` 三元组）
   - 通过 `device_topo::add_topology` 构建 Chip/Bus 拓扑树

2. **运行时热插拔阶段** (`topology_discovery::listen_discovery_signal`)：
   - 监听 D-Bus `InterfacesAdded` 信号：当检测到 `bmc.kepler.ObjectGroup` 新接口时，调用 `do_request_topology` 触发设备添加
   - 监听 D-Bus `InterfacesRemoved` 信号：当检测到 `bmc.kepler.ObjectGroup` 接口移除时，提取 position 后调用 `device_manager::remove_device(position)`

3. **设备创建流程** (`device_manager::add_device` -> `device_csr` 管线)：
   - JSON 解码 CSR 文件内容
   - `device_csr::init()`: 反射绑定 CSR/Connector 数据 + `process_objects_placeholders()` 占位符替换（含管道表达式求值）
   - `device_csr::process_topology_object()`: 建立总线映射（模板名->实际名）、收集对象重命名映射（非总线对象加 `_{position}` 后缀）
   - `device_csr::create_devices_object()`: 按 Unit.Compatible 列表加载驱动（`load_compatible_driver`）-> 创建主设备对象（`create_component_device`）
   - `device_topo::add_device_object()`: 注册设备对象到设备映射表
   - `device_topo::add_topology()`: 处理拓扑数据，递归创建 Chip/Bus 节点
   - `device_csr::finalize_device_setup()`: 创建子设备 -> 创建通用设备 -> 调用 `device.start()` 启动业务

4. **设备移除流程** (`device_manager::remove_device`)：
   - 从 connector 提取 position 和 Unit 信息
   - 调用驱动的 `device.stop(object)` 停止设备业务
   - `device_topo::remove_device_object(position)`: 清理设备映射和关联的拓扑节点
   - `device_topo::remove_unit_info(position)`: 清理保存的 Unit 元数据

## 5. 依赖关系

```
← algorithm                    (std C++ 算法库)
← app_schema.h                 (应用 schema 管理)
← atomic                       (原子操作：m_is_active 状态标记)
← boost/asio.hpp               (Boost.Asio 异步 I/O)
← cbus.h                       (总线抽象基类)
← cchip.h                      (芯片抽象基类)
← chip.h                       (Chip 驱动 stub)
← chrono                       (时间戳：驱动加载耗时统计、online_timestamp)
← cobject.h                    (硬件对象基类)
← csr_parser.h                 (CSR 责任链解析管道)
← csr_utils.h                  (CSR 属性/拓扑工具函数)
← cstdint                      (标准整数类型)
← device/csr.h                 (设备 CSR 处理)
← device/driver.h              (驱动动态加载)
← device/manager.h             (设备管理器编排)
← devmon.h                     (服务主类)
← discovery/object_group.h     (ObjectGroup 对象)
← discovery/root_interface.h   (bmc.dev 接口)
← dlfcn.h                      (POSIX 动态链接：dlopen/dlsym/dlclose)
← drivers/innerbus.h           (可选：产品信息寄存器读取)
← fstream                      (文件流：dump 诊断信息写入)
← global_model.h               (全局模型配置)
← iomanip                      (输出格式化)
← mc/core/application.h        (mc 框架应用核心)
← mc/dbus/shm/serialize.h      (D-Bus 序列化/反序列化)
← mc/engine.h                  (mc 引擎：service/object/interface/property)
← mc/expr/engine.h             (mc 表达式求值引擎)
← mc/expr/function/*.h         (mc 函数调用/收集/paser)
← mc/filesystem.h              (文件系统操作)
← mc/json.h                    (JSON 解析)
← mc/log.h                     (日志系统)
← mc/reflect.h                 (运行时反射)
← mc/runtime.h                 (运行时配置：线程池)
← mc/string.h                  (字符串工具)
← mc/variant.h / mc/dict.h     (动态类型系统)
← malloc.h                     (内存碎片管理：malloc_trim)
← memory                       (智能指针)
← mutex                        (互斥锁：拓扑和设备映射保护)
← optional                     (std::optional：安全返回值)
← regex                        (正则表达式)
← set / map / vector           (STL 容器)
← sstream                      (字符串流)
← stdexcept                    (标准异常)
← thread                       (std::thread: malloc_trim 后台线程)
← topology/device_topo.h       (设备拓扑)
← topology/topology_discovery.h (拓扑发现引擎)
← tuple                        (std::tuple)
```

**下游消费者**：
- `component_drivers`：devmon 是 component_drivers 的主要消费者，通过 `dlopen` 加载其产出的驱动 `.so` 文件，调用标准 C-ABI 生命周期接口。同时 devmon 的 `include/devmon/driver_abi.h` 被 component_drivers 引入作为构建时的 ABI 依赖。
- `sensor_mgmt`：传感器管理服务通过 devmon 管理的设备树对象获取硬件传感器数据（温度/电压/风扇转速等），间接消费 devmon 的设备发现和驱动管理能力。
- `bcal`：底层总线/芯片访问库，devmon 通过其 I2C/GPIO/PWM 等总线接口间接访问硬件。

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| `devmon.driver_path` | `./drivers` | string | 驱动 `.so` 文件的搜索目录，运行时通过 `main.cpp` 传入 `/opt/bmc/drivers/` 覆盖默认值 |
| `devmon.app_paths.general_path` | `/opt/bmc/apps/` | string | 通用应用 Schema 文件的搜索路径（启动时加载 `schema.json`） |
| `devmon.app_paths.customer_path` | `/opt/bmc/extend/apps/` | string | 客户定制应用 Schema 文件的搜索路径 |
| `io_threads` | 2 | integer | mc 运行时 I/O 线程数，在 `main.cpp` 的 `runMallocTrim()` 之后配置 |
| `work_threads` | 8 | integer | mc 运行时工作线程数，避免 I/O 阻塞影响设备业务 |
| `M_ARENA_MAX` | 1 | integer | malloc 内存池最大数量，限制为 1 以减少长时间运行的内存碎片 |
| `M_TRIM_THRESHOLD` | 4KB | integer | malloc 自动回收堆顶空闲内存给内核的阈值 |
| `BUILD_TYPE` | (编译时确定) | macro | 构建类型：`BUILD_TYPE_DEBUG`/`BUILD_TYPE_RELEASE`/`BUILD_TYPE_DT`，影响全局配置路径选择、超时时间和 dump 行为 |
| `TOPOLOGY_DISCOVERY_TIMEOUT_MS` | 60000 (生产) / 1000 (DT) | integer | D-Bus 拓扑发现调用的超时时间（毫秒），DT 环境缩短以加速测试 |
| `GLOBAL_JSON_PATH` | (仅DT环境) | env | DT 测试环境通过环境变量指定 global.json 路径，覆盖默认的 `/opt/bmc/conf/global/` |
| `/opt/bmc/apps/devmon/whitelist.json` | - | JSON | 对象名前缀白名单，匹配前缀的对象名在 `create_child_device` 中会使用 `_dev_` 而非 `_` 后缀（区分设备对象和业务对象） |
| `/opt/bmc/conf/global/global.json` | 默认路径 | JSON | 全局持久化对象模型配置，定义跨设备组的全局对象路径和属性列表。DT 和生产环境可能按 `global_{productId}_{boardId}.json` 加载产品特定配置 |

## 7. 已实现创新点

- **C-ABI 驱动契约与动态加载** `[PATENT:c-abi-driver-contract]`：以纯 C 函数指针结构体 `device_driver_t` 作为驱动与框架间的唯一二进制接口，通过 `extern "C"` 消除 C++ 名称修饰，使得不同编译器（GCC/Clang）构建的驱动 `.so` 均可被 devmon 通过 `dlopen`/`dlsym` 加载。每个驱动库仅需导出 `register_device_driver` 一个符号即可注册多类设备，驱动加载耗时、成功/失败状态自动记录到全局诊断表 `s_load_info_table`。

- **多版本 ABI 并行兼容** `[PATENT:multi-abi-parallel]`: `device_driver_factory` 通过 `{driver_name}@{abi_v1|abi_v2}` 缓存键区分不同 ABI 版本的驱动实例，实现 abi_v1（优先查找 `libCsr1{name}.so` 回退到 `lib{name}.so`）和 abi_v2（直接查找 `lib{name}.so`）在同一进程中并行共存。`device_topo` 按 position 校验 ABI 版本一致性，防止同一位置出现版本冲突。

- **CSR 驱动的设备自动发现** `[PATENT:csr-driven-discovery]`：通过标准化的 CSR JSON 格式描述设备的完整组成——Unit（类型/名称/兼容性）、Connector（物理位置/总线列表）、Objects（设备属性配置）、ManagementTopology（总线-芯片层级拓扑）。devmon 解析 CSR 后自动完成 Compatible 驱动匹配、占位符替换（`${Position}`/`${Slot}` 等）、总线映射重命名（模板 -> 实际），全程无需人工编码即可将新硬件集成到系统中。

- **管道表达式求值引擎** `[PATENT:pipe-expression-evaluation]`：CSR 属性值支持 `value |> expr(func1) |> expr(func2)` 的管道表达式语法。`evaluate_pipe_expression` 以 `|>` 为分隔符拆解管道链，将每阶段的求值结果注册为 `_1`/`_2`/`_N` 上下文变量供下一阶段引用，形成声明式的数据处理流。纯 `expr(...)` 格式也直接支持 mc 表达式引擎求值。管道变量 `$1` 在求值前自动转换为 `_1` 格式。

- **D-Bus 信号驱动的热插拔** `[PATENT:dbus-hotplug-discovery]`：`topology_discovery` 同时采用主动拉取（`fetch_objects` + `GetManagedObjects`）和被动监听（`InterfacesAdded`/`InterfacesRemoved` 信号）双重策略。信号处理通过 `mc::runtime::io_strand` 串行化，避免并发竞态。`InterfacesRemoved` 信号解析出 position 后自动触发 `device_manager::remove_device`，无需硬件发现层主动通知。

- **拓扑对象自动重命名** `[PATENT:topology-auto-rename]`：`device_csr` 的拓扑处理引擎自动处理模板对象名到运行时对象名的转换：(1) 主总线对象按 BusMap 映射为实际总线名（不加后缀）；(2) 非总线对象（Chips/Connectors/子节点）自动追加 `_{position}` 后缀；(3) 拓扑数据中的 Chip/Bus/Connector 引用名同步更新。这使得同一 CSR 模板可被多个不同 position 的物理槽位复用，避免对象名冲突。

- **白名单驱动的对象命名策略** `[PATENT:whitelist-object-naming]`：`create_child_device` 根据 `/opt/bmc/apps/devmon/whitelist.json` 中的前缀列表判断子对象的命名策略：匹配前缀的对象名使用 `_dev_` 中缀（如 `Scanner_dev_{position}`），不匹配的保持默认 `_` 后缀。这使得设备驱动对象（Scanner/Accessor 等扫描器）与普通业务对象可以在命名空间上区分，方便 dump 诊断时遍历和筛选。

- **分级诊断 dump 机制** `[PATENT:hierarchical-dump]`：`on_dump` 提供五级诊断信息导出：(1) 设备拓扑树 dump（递归输出树形结构）；(2) Scanner 扫描器运行快照（周期/状态/成功次数/失败次数/最近值）；(3) Accessor 访问器运行快照（追加到同一 snapshot.csv）；(4) 驱动加载信息 CSV（驱动名/加载状态/耗时/设备数/错误信息）；(5) JBOG 管理器信息（IPv4/IPv6/MAC/序列号 和 CPLD 寄存器 dump）。芯片访问统计（读写成功/失败计数）仅在非 Release 构建中导出，避免生产环境性能开销。

- **全局模型的产品自适应** `[PATENT:product-adaptive-global-model]`：`global_model` 启动时通过 `utils::get_product_info()` 读取硬件寄存器（innerbus 寄存器 0=产品ID, 1=板卡ID），按 `global_{productId}_{boardId}.json` 路径加载产品特定的全局配置。若产品配置不存在则回退到默认 `global.json`，DT 环境支持通过 `GLOBAL_JSON_PATH` 环境变量覆盖。实现了同一固件镜像适配不同硬件产品的全局对象配置。

## 8. 设计局限与改进方向

1. **驱动 ABI 版本号未嵌入结构体**：虽然代码已实现 `driver_abi_version` 枚举和按 position 校验版本一致性的机制，但 `device_driver_t` 结构体本身不包含版本字段，ABI 版本信息仅在 devmon 侧通过拓扑来源推断。若需要引入不兼容的 ABI 变更（如新增生命周期函数），旧驱动加载时会在 `register_driver` 阶段因函数指针布局不匹配而崩溃，且难以提供友好的诊断信息。改进方向：在 `device_driver_t` 中增加 `uint32_t abi_version` 字段，驱动注册时填写，devmon 加载时优先校验。

2. **驱动搜索路径相对固定**：驱动文件的搜索仅基于 `driver_path + "/lib" + driver_name + ".so"` 的简单拼接，缺少版本化路径或多层搜索目录的支持。改进方向：引入驱动搜索路径列表配置（如 LD_LIBRARY_PATH 风格），支持按优先级在多个目录中搜索驱动。

3. **拓扑变更的增量更新缺失**：当单个设备组内拓扑发生变化时（如 I2C 总线上的芯片增减），当前实现需要完整重建整个设备组的所有 Chip/Bus 对象（因为 `add_topology` 中没有增量 diff 逻辑）。改进方向：实现拓扑的增量更新，对比新旧拓扑数据后仅创建/删除差异节点。

4. **内存碎片管理的被动性**：`main.cpp` 中的 `run_malloc_trim()` 通过每 5 分钟调用 `malloc_trim(0)` 和设置 `M_ARENA_MAX=1` 来缓解长时间运行的内存碎片问题，但这是被动式的全局清理，无法针对 devmon 频繁的对象创建/销毁（设备热插拔）做更精细的池化复用。改进方向：对 Chip/Bus 等频繁创建的小对象引入对象池（object pool）或 `std::pmr` 内存资源。

5. **ObjectGroup 数据存储未持久化**：`object_group_data` 使用内存中的二层哈希表存储对象数据，进程重启后丢失，需要完全依赖 hwdiscovery 的重新发现。改进方向：将 ObjectGroup 数据持久化到文件或数据库中，在服务重启后优先从本地缓存恢复，减少对 hwdiscovery 的全量查询压力。

6. **CSR 占位符替换的顺序依赖**：`process_objects_placeholders` 对所有 Objects 做递归的占位符替换和表达式求值，但处理顺序不可控——如果对象 A 的表达式引用了对象 B 的值，而 B 尚未被处理，可能导致求值失败或使用到未替换的占位符值。改进方向：引入对象间的拓扑排序，确保被引用的对象先于引用者处理。

7. **驱动 load 阶段的异常安全性不足**：`device_driver::load_file()` 中 `dlopen` 成功后若 `register_driver()` 抛出异常，驱动句柄（`m_driver_handle`）已被赋值但设备列表可能不完整。虽然 `s_load_info_table` 会记录失败状态，但并未自动 `dlclose` 清理已加载的库。改进方向：使用 RAII 包装 `dlopen` 句柄（`std::unique_ptr` + 自定义 deleter），确保异常时自动释放。

8. **缺少运行时驱动重载机制**：`device_driver_factory` 按驱动名缓存实例，一旦加载便不再更新。若需升级驱动，必须重启整个 devmon 服务。改进方向：引入驱动热重载（hot-reload）机制，支持在不停止服务的情况下卸载旧驱动、加载新版本、重建受影响的设备对象。
