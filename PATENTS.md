# openUBMC 专利提案池

> 本文档汇集 openUBMC 项目中所有标注了 PATENT 标记（格式为 `[PATENT:标识名]`）的创新点，来源于各组件文档中的第 7 节（已实现创新点）和第 8 节（设计局限与改进方向）。共计 94 项创新提案，其中 73 项已实现，21 项为改进方向。

---

## 摘要统计

| 统计维度 | 数量 |
|----------|------|
| 专利提案总数 | 94 |
| 已实现创新（第 7 节） | 73 |
| 改进方向提案（第 8 节） | 21 |
| 涉及组件数量 | 11 |

### 按技术领域分布

| 技术领域 | 已实现 | 改进方向 | 合计 |
|----------|--------|----------|------|
| 传感与信号处理 | 13 | 6 | 19 |
| 进程间通信与框架 | 15 | 5 | 20 |
| 硬件抽象与驱动 | 19 | 0 | 19 |
| 电源与散热 | 12 | 5 | 17 |
| 存储与数据管理 | 7 | 0 | 7 |
| 系统管理与基础设施 | 5 | 5 | 10 |
| 认证与安全 | 2 | 0 | 2 |

### 按来源组件分布

| 组件 | 已实现 | 改进方向 | 合计 |
|------|--------|----------|------|
| sensor | 8 | 0 | 8 |
| sensor_mgmt | 5 | 6 | 11 |
| devmon | 9 | 0 | 9 |
| vpd | 7 | 0 | 7 |
| frudata | 7 | 0 | 7 |
| fructrl | 7 | 0 | 7 |
| bus_tools | 5 | 0 | 5 |
| libipmi | 8 | 0 | 8 |
| infrastructure | 6 | 5 | 11 |
| mdb_interface | 6 | 5 | 11 |
| power_mgmt | 5 | 5 | 10 |

---

## 一、传感与信号处理

### 1.1 已实现创新

**[PATENT:dynamic-sensor-number]** | 来源：`sensor`
动态 SensorNumber 分配算法：普通传感器注册时从可配置基数（DynamicSensorNumBase）开始线性扫描空闲编号（1-765），定制化传感器通过配置指定编号后若与已分配的普通传感器冲突，则为被冲突的普通传感器重新分配编号并同步更新共享内存和 SDR。支持 3 个 LUN 的分仓寻址（lun_idx * 0xFF + number），实现编号空间的动态利用。
状态：待评估

**[PATENT:handler-registry]** | 来源：`sensor`
按掩码按需注册事件处理器：门限传感器根据配置的 AssertMask/DeassertMask 位域（12 位对应 6 种门限 x 2 方向），在 `register_event_handler()` 中动态注册所需的 assert/deassert 事件处理回调。读值变化时仅遍历已注册的处理器列表，而非轮询所有 12 种事件条件，减少无效判断。
状态：待评估

**[PATENT:hysteresis-debounce]** | 来源：`sensor`
迟滞防抖机制：deassert 事件检查时在原门限值基础上叠加迟滞量（PositiveHysteresis/NegativeHysteresis + 1），使恢复门限与触发门限之间形成滞回区间。读值在门限附近抖动时不会反复触发 assert/deassert，有效抑制事件震荡。
状态：待评估

**[PATENT:nonlinear-auto-factor]** | 来源：`sensor`
非线性传感器系数自动计算：当 Linearization 字段在 0x70-0x7F（非线性传感器）时，根据原始读值（OriginalReading）按 50% 裕量（170 为基准）动态反算传感器的 M 值和 B 值，并自动更新 M/MT/B/BA/RBExp 等 SDR 字段。M 值范围保证在 [-512, 511]（10 位有符号），B 值在 [-170, 170)，Reading 固定为 170（0xAA）。
状态：待评估

**[PATENT:sel-mode-strategy]** | 来源：`sensor`
SEL 满后策略模式：通过 `mode_mgr` 表动态切换 `sel_unfull_management` 和 `sel_full_management` 两种策略对象。未满时策略与满后清空策略相同（线性记录），满后滚动模式下需处理循环记录位（RecordId 回绕）和查询时的两段拼接。策略切换时同步更新共享内存中的 mode_type。
状态：待评估

**[PATENT:position-cache]** | 来源：`sensor`
MDB 对象位置缓存等待机制：由于 MDB 对象注册顺序不可控（Entity 可能在 DiscreteEvent 之后到达），`register()` 将对象按 clz 分类缓存到 `cached_objs` 表中（按 position 分组）。待 `on_add_object_complete` 回调触发时，按 Entity -> Sensor -> DiscreteEvent 的顺序批量处理缓存对象，每 15 个对象后 `skynet.sleep(10)` 让出 CPU，防止注册风暴。
状态：待评估

**[PATENT:sdr-update-owner]** | 来源：`sensor`
SDR 更新模式互斥控制：通过 `check_update_owner()` 校验更新请求的来源通道（chan_num）、源地址（src_addr）、源 LUN（src_lun）三元组，仅允许进入更新模式的会话执行 SDR 写操作。其他会话的写请求被拒绝（ERR_SDR_IN_UPDATE_MODE），防止并发修改导致 SDR 存储库不一致。
状态：待评估

**[PATENT:entity-scan-link]** | 来源：`sensor`
Entity 状态驱动传感器扫描：Entity 对象维护在位状态（Presence）和上下电状态（PowerState），传感器注册时通过 `get_entity_status` 查询关联 Entity 的禁用状态决定传感器初始扫描使能。Entity 属性变化时通过 `update_sensor_status` 信号联动更新所有关联传感器的 `disable_scanning_local` 位，实现物理部件状态变化到传感器扫描状态的自动级联。
状态：待评估

**[PATENT:dual_mode_sel_storage]** | 来源：`sensor_mgmt`
SEL 双模式存储（sel_unfull vs sel_full）：通过策略模式在"未满线性追加"和"已满环形覆盖"之间切换，避免传统固定容量日志库的"一次性清空"用户体验。满模式使用时间戳排序选优覆盖老记录，而非简单覆盖最早条目。
状态：待评估

**[PATENT:shm_lock_read_optimized]** | 来源：`sensor_mgmt`
SHM 读写锁优化：传感器动态数据使用共享内存（SHM）+ 读写锁分离——读端（IPMI 查询/北向展示）使用 `shm_lock_shared_exec` 获取共享锁，写端（硬件轮询更新）使用 `shm_lock_exec` 获取排他锁，实现高并发读场景下的低延迟。
状态：待评估

**[PATENT:entity_health_aggregation]** | 来源：`sensor_mgmt`
多层级健康状态聚合：Entity -> Global 两层健康汇聚——sensor_instance 将单个传感器的 OK/Minor/Major/Critical 推送到 entity_instance，entity_instance 按优先级（Critical > Major > Minor > OK）汇总到 global_management 生成系统级健康，每一层支持独立的多 Host（SystemId）隔离。
状态：待评估

**[PATENT:sdr_incremental_update]** | 来源：`sensor_mgmt`
SDR 增量更新机制：支持进入/退出 SDR 仓库更新会话（enter/exit SDR Repo Update），允许在运行时增量添加/修改 SDR 记录而无需全量重建，通过 `check_update_owner` 确保更新会话的所有权独占。
状态：待评估

**[PATENT:sel_event_dedup]** | 来源：`sensor_mgmt`
SEL 事件去重与恢复关联：记录离散事件的 assert/deassert 配对关系，通过 `find_sel_msg` 在新增事件前查找是否存在未恢复的同类型事件，自动关联恢复事件（`get_recovered_sel_msgs`）避免 SEL 日志中的冗余记录。
状态：待评估

### 1.2 改进方向

**[PATENT:event_driven_sensor]** | 来源：`sensor_mgmt`
从定时轮询改为事件驱动：利用硬件比较器 + 中断引脚，仅在传感器读数越过预设阈值时才唤醒 BMC 读取，大幅降低空闲功耗，尤其适用于静态环境下大量温度/电压传感器的场景。
状态：待评估

**[PATENT:adaptive_polling_interval]** | 来源：`sensor_mgmt`
自适应轮询频率：按传感器变化速率和业务重要性动态调整轮询间隔，对稳定的传感器延长间隔，对快速变化的传感器缩短间隔，可设计 PID 控制器或指数退避算法实现。
状态：待评估

**[PATENT:sel_compression]** | 来源：`sensor_mgmt`
SEL 事件压缩存储：对短时间内同类型、同等级的事件进行聚合压缩存储（如 5 分钟内 100 条温度告警合并为 1 条 + counter），减少存储占用和北向传输带宽。
状态：待评估

**[PATENT:sdr_lazy_build]** | 来源：`sensor_mgmt`
SDR 懒加载构建：仅在全量查询（Get SDR）或设备首次被访问时按需构建 SDR 记录，配合 SDR 版本号校验实现增量更新，缩短 BMC 启动耗时。
状态：待评估

**[PATENT:sensor_config_schema_validation]** | 来源：`sensor_mgmt`
传感器配置 Schema 校验：在配置导入阶段增加 Schema 校验（基于 MDB 接口属性定义自动生成校验规则），拒绝非法配置并给出精确的错误定位，避免脏数据进入运行时。
状态：待评估

**[PATENT:cross_host_sensor_isolation]** | 来源：`sensor_mgmt`
多 Host 传感器故障隔离：按 Host 分组独立计算健康状态，仅透出当前活跃 Host 的健康，非活跃 Host 的传感器故障不参与全局健康聚合。
状态：待评估

---

## 二、进程间通信与框架

### 2.1 已实现创新

**[PATENT:mds-model-driven-architecture]** | 来源：`mdb_interface`
统一模型驱动架构：以 MDS JSON 模型为唯一事实来源，从同一份接口定义自动生成 ORM、RPC 桩、序列化逻辑和 HTTP 端点，消除手工维护多套协议适配代码的重复劳动。
状态：待评估

**[PATENT:path-placeholder-conflict-detection]** | 来源：`mdb_interface`
占位符感知的路径冲突检测算法：支持 `:param` 和 `${param}` 两种占位符风格，通过逐段比较占位符类型等价性和字面量大小写差异实现精确的路径冲突判定——两占位符段类型等价不冲突，字面量段大小写不同才构成冲突。
状态：待评估

**[PATENT:multi-protocol-message-model]** | 来源：`mdb_interface`
多协议统一消息模型：单条消息条目同时映射 HTTP 状态码、IPMI Completion Code 和 SNMP Status Code，实现 Redfish/IPMI/SNMP 三协议的错误翻译层，北向网关无需维护独立的错误码映射表。
状态：待评估

**[PATENT:oem-registry-customization]** | 来源：`mdb_interface`
OEM 注册表前缀动态注入：构建时根据 MDS `oem` 选项从 OEM 厂商配置中读取 `RegistryPrefix`，覆写消息注册表前缀，实现同一套消息定义适配多个 OEM 品牌而不需要分支代码。
状态：待评估

**[PATENT:context-based-security-model]** | 来源：`mdb_interface`
基于上下文的细粒度安全模型：通过 `context.json` 定义 MethodContext、PropertyContext、SignalContext 三类上下文字段，在属性/方法/信号级别统一承载鉴权接口类型、用户名、客户端地址、权限和（九大权限数值相加）、覆写模式、访问模式（RealTime/Cache）等横切关注点，实现框架级的安全管控。
状态：待评估

**[PATENT:debug-interface-scope-gating]** | 来源：`mdb_interface`
Debug 接口作用域强制校验：构建时检查所有 `bmc.*.Debug` 接口是否仅定义在 `/bmc/*/Debug` 路径下，防止调试接口泄漏到生产资源路径，同时支持白名单例外机制处理历史兼容场景。
状态：待评估

**[PATENT:c-abi-driver-contract]** | 来源：`devmon`
C-ABI 驱动契约与动态加载：以纯 C 函数指针结构体 `device_driver_t` 作为驱动与框架间的唯一二进制接口，通过 `extern "C"` 消除 C++ 名称修饰，使得不同编译器（GCC/Clang）构建的驱动 `.so` 均可被 devmon 通过 `dlopen`/`dlsym` 加载。每个驱动库仅需导出 `register_device_driver` 一个符号即可注册多类设备，驱动加载状态自动记录到全局诊断表 `s_load_info_table`。
状态：待评估

**[PATENT:multi-abi-parallel]** | 来源：`devmon`
多版本 ABI 并行兼容：`device_driver_factory` 通过 `{driver_name}@{abi_v1|abi_v2}` 缓存键区分不同 ABI 版本的驱动实例，实现 abi_v1 和 abi_v2 在同一进程中并行共存。`device_topo` 按 position 校验 ABI 版本一致性，防止同一位置出现版本冲突。
状态：待评估

**[PATENT:pipe-expression-evaluation]** | 来源：`devmon`
管道表达式求值引擎：CSR 属性值支持 `value |> expr(func1) |> expr(func2)` 的管道表达式语法。`evaluate_pipe_expression` 以 `|>` 为分隔符拆解管道链，将每阶段的求值结果注册为 `_1`/`_2`/`_N` 上下文变量供下一阶段引用，形成声明式的数据处理流。管道变量 `$1` 在求值前自动转换为 `_1` 格式。
状态：待评估

**[PATENT:topology-auto-rename]** | 来源：`devmon`
拓扑对象自动重命名：`device_csr` 的拓扑处理引擎自动处理模板对象名到运行时对象名的转换——主总线对象按 BusMap 映射为实际总线名（不加后缀），非总线对象自动追加 `_{position}` 后缀，拓扑数据中的 Chip/Bus/Connector 引用名同步更新。同一 CSR 模板可被多个不同 position 的物理槽位复用。
状态：待评估

**[PATENT:whitelist-object-naming]** | 来源：`devmon`
白名单驱动的对象命名策略：`create_child_device` 根据 `/opt/bmc/apps/devmon/whitelist.json` 中的前缀列表判断子对象的命名策略——匹配前缀的对象名使用 `_dev_` 中缀（如 `Scanner_dev_{position}`），不匹配的保持默认 `_` 后缀。设备驱动对象与普通业务对象在命名空间上区分，方便 dump 诊断时遍历和筛选。
状态：待评估

**[PATENT:driver-protocol-service-triple]** | 来源：`libipmi`
三层抽象架构：将每种 IPMI 传输介质分解为 Driver（字符设备 ioctl/raw socket 操作）、Protocol（帧序列化/反序列化/校验和验证）、Service（通道生命周期管理和桥接队列）三个独立层次。三者通过纯虚接口解耦，新增传输介质仅需实现这三个接口而不修改核心调度逻辑。支持在同一进程中同时运行 BT、IPMB、IPMB-Eth 三种异构通道。
状态：待评估

**[PATENT:promise-future-async-ipmi]** | 来源：`libipmi`
基于 promise/future 的异步 IPMI 消息匹配：ChannelContext 使用 `std::promise` 和 `std::future` 将异步 IO 封装为同步接口，通过 `message_id` 合成算法（`(if_id << 24) | (seq << 16) | (cmd << 8) | netfn`）和 `is_msg_matched`（低 1 bit 掩码忽略 netfn 的 req/rsp 差异）实现 O(n) 遍历匹配。避免了传统回调嵌套地狱，同时利用 future 异常传播机制统一处理超时和驱动错误。
状态：待评估

**[PATENT:dual-language-binding]** | 来源：`libipmi`
双语言对等 API 绑定：通过模板工厂 `create_generic_service<Driver, Service>` 和 `service_creators` 静态映射表，C++ 和 Lua 两侧共享相同的服务创建策略。Lua 侧通过注册表（LUA_REGISTRYINDEX）维护 ServiceManager 单例、自定义 metatable 实现面向对象风格调用，且错误处理统一为 `(result, nil)` 或 `(nil, errmsg)` 双返回值模式。
状态：待评估

**[PATENT:shared-memory-routing]** | 来源：`libipmi`
基于共享内存的 IPMI 命令路由：RoutingFilter 在生产模式下通过 `shm::shared_memory` 从共享内存表查询 `(netfn, cmd, payload)` 三元组对应的目标服务名、D-Bus 路径、请求/响应索引和敏感标记，实现零拷贝的路由查找。路由表由外部配置组件维护，ServiceManager 无需重启即可获取更新后的路由信息。
状态：待评估

### 2.2 改进方向

**[PATENT:interface-semantic-versioning]** | 来源：`mdb_interface`
接口语义版本化：为每个接口 JSON 增加 `version` 和 `deprecated` 字段，构建时自动生成兼容性矩阵，支持多版本 BMC 固件并行构建时检测接口兼容性冲突。
状态：待评估

**[PATENT:mixin-based-interface-composition]** | 来源：`mdb_interface`
基于 Mixin 的接口组合机制：引入 `"extends": ["bmc.dev.Board"]` 语法，构建时自动展开继承的属性/方法/信号，减少重复定义并确保基础接口变更时 OEM 接口自动感知。
状态：待评估

**[PATENT:real-time-model-validation]** | 来源：`mdb_interface`
实时模型校验 IDE 插件：基于 JSON Schema 和路径冲突算法开发 VS Code 插件，在编辑 JSON 时实时提示路径冲突、类型不匹配、必填字段缺失等问题。
状态：待评估

**[PATENT:method-message-binding]** | 来源：`mdb_interface`
方法-消息形式化绑定：在方法的 `rsp` 定义中增加 `"messages": {"Success": "Success", "Error": "PropertyValueOutOfRange"}` 字段，强制声明方法可能返回的消息 ID，构建时校验消息 ID 存在且参数签名匹配。
状态：待评估

**[PATENT:oem-interface-overlay]** | 来源：`mdb_interface`
OEM 接口 Overlay 机制：允许 OEM 目录中的接口 JSON 声明 `"overlay": "bmc.kepler.Chassis"`，只覆写差异属性/扩展方法，构建时执行 merge 并校验 Overlay 的约束收紧（而非放宽）原则。
状态：待评估

---

## 三、硬件抽象与驱动

### 3.1 已实现创新

**[PATENT:csr-driven-discovery]** | 来源：`devmon`
CSR 驱动的设备自动发现：通过标准化的 CSR JSON 格式描述设备的完整组成——Unit（类型/名称/兼容性）、Connector（物理位置/总线列表）、Objects（设备属性配置）、ManagementTopology（总线-芯片层级拓扑）。devmon 解析 CSR 后自动完成 Compatible 驱动匹配、占位符替换（`${Position}`/`${Slot}` 等）、总线映射重命名（模板 -> 实际），全程无需人工编码即可将新硬件集成到系统中。
状态：待评估

**[PATENT:dbus-hotplug-discovery]** | 来源：`devmon`
D-Bus 信号驱动的热插拔：`topology_discovery` 同时采用主动拉取（`fetch_objects` + `GetManagedObjects`）和被动监听（`InterfacesAdded`/`InterfacesRemoved` 信号）双重策略。信号处理通过 `mc::runtime::io_strand` 串行化，避免并发竞态。`InterfacesRemoved` 信号解析出 position 后自动触发 `device_manager::remove_device`，无需硬件发现层主动通知。
状态：待评估

**[PATENT:hierarchical-dump]** | 来源：`devmon`
分级诊断 dump 机制：`on_dump` 提供五级诊断信息导出——(1) 设备拓扑树 dump（递归输出树形结构）；(2) Scanner 扫描器运行快照；(3) Accessor 访问器运行快照；(4) 驱动加载信息 CSV；(5) JBOG 管理器信息。芯片访问统计仅在非 Release 构建中导出，避免生产环境性能开销。
状态：待评估

**[PATENT:product-adaptive-global-model]** | 来源：`devmon`
全局模型的产品自适应：`global_model` 启动时通过 `utils::get_product_info()` 读取硬件寄存器（innerbus 寄存器 0=产品ID, 1=板卡ID），按 `global_{productId}_{boardId}.json` 路径加载产品特定的全局配置。若产品配置不存在则回退到默认 `global.json`，实现同一固件镜像适配不同硬件产品。
状态：待评估

**[PATENT:mdbctl-bus-bridge]** | 来源：`bus_tools`
MDS 框架桥接总线访问：在传统 Linux i2c-tools 仅支持 `/dev/i2c` 直接 ioctl 的基础上，新增了通过 `popen("mdbctl ...")` 调用 MDS 框架 Lua 服务进行总线读写的路径。`busctl_i2c_read/write/write_read` 系列函数将 I2C 操作转换为对 `bmc.kepler.Bus.BlockIO` 接口的调用，使工具能在 openUBMC 的 MDS 组件模型下工作，享受框架提供的权限控制和总线管理能力。
状态：待评估

**[PATENT:offsetwidth-adaptive-probe]** | 来源：`bus_tools`
多偏移量宽度自适应探测：`i2cdetect` 和 `hisportdetect` 在扫描设备时，不假设设备的寄存器偏移量固定字节数，而是顺序尝试 offset_width=0 到 4（即 0 到 4 字节偏移量），任意一种宽度能成功读取即判定设备存在。解决了不同 I2C 设备协议差异导致的检测兼容性问题。
状态：待评估

**[PATENT:bus-accessibility-gate]** | 来源：`bus_tools`
总线可访问性闸门：`hisportdetect` 在扫描前通过 mdbctl 调用 `SetAccessibility false` 禁用框架侧对目标总线的访问，扫描完成后恢复为 `true`。这种"关门-开门"模式在设备扫描这种独占性操作期间，避免了 MDS 框架内其他组件（如 sensor、thermal_mgmt）访问同一总线导致的竞态冲突。
状态：待评估

**[PATENT:statemachine-argparse]** | 来源：`bus_tools`
状态机命令行解析：`hisportdetect` 使用显式状态机（`argument_processing_state_t`，含 INITIAL/PROCESSING_FLAGS/VALIDATING_BUS/CHECKING_RANGE/EXECUTING_COMMAND/ERROR 六种状态）处理命令行参数，而非传统的 if-else 链式解析。状态机每个状态仅处理当前阶段的逻辑，使参数处理流程结构清晰、易于扩展新的命令行选项。
状态：待评估

**[PATENT:write-read-auto-merge]** | 来源：`bus_tools`
Write-Read 组合传输的自动合并优化：`i2ctransfer` 中的 `mdbctl_handle_msgs` 能够识别相邻的"写消息+读消息"对（msg[i].flags==0 且 msg[i+1].flags & I2C_M_RD），将其合并为单次 `busctl_i2c_write_read()` 调用，而非拆分为两次独立传输。避免了 I2C 总线上的 Stop-Start 间隙，匹配了常见设备"先发偏移量再读数据"的访问模式。
状态：待评估

**[PATENT:vpd-hierarchical-vendor-tree]** | 来源：`vpd`
多级厂商-芯片-产品配置树：以 `vendor/厂商/产业/芯片/机型` 的层级目录组织所有硬件配置数据，支持华为/Intel/AMD/Nvidia/Mellanox/Broadcom/Emulex/QLogic 等十余家厂商、数十款芯片的三方硬件 VPD 统一管理，通过 `profile.txt` 声明式文件清单实现多机型共包发布的按需组合。
状态：待评估

**[PATENT:vpd-connector-identify-mode]** | 来源：`vpd`
三级 Connector 识别模式抽象：通过 IdentifyMode 属性统一建模不同代际硬件的自发现能力——Mode 1（BoardId 可读型）通过 I2C 读取 EEPROM 获取 BoardId、Mode 2（BoardId 不可读/上报型）由多样化硬件主动上报、Mode 3（天池标准组件型）走标准 Bom/Slot/总线匹配逻辑。以单一 Connector 对象承载三种不同代际的自发现策略。
状态：待评估

**[PATENT:vpd-soft-sr-dual-channel]** | 来源：`vpd`
软/硬 SR 双通道配置体系：每个板卡同时维护硬件 SR（BMC 包携带）和软 SR（`_soft.sr` 后缀，生产烧录）两套配置，遵循相同的数据格式和版本管理规范，但通过不同的发布通道（BMC 版本 vs 生产烧录）分发，解决了 BMC 版本快速迭代与生产烧录周期较慢之间的节奏差异问题。
状态：待评估

**[PATENT:vpd-declarative-hardware-model]** | 来源：`vpd`
声明式硬件建模语言：以结构化 JSON（SR/CSR 格式）完整描述 I2C/GPIO/JTAG 总线拓扑、传感器阈值/扫描策略、DFT 测试项、FRU 数据源、Connector 在位逻辑等全部硬件管理对象，支持同步语法（`<=/Path.To.Value`）、引用语法（`#/Path.To.Object`）、替换语法（`${GroupId}`）等表达式，实现了硬件描述与业务逻辑的彻底分离。
状态：待评估

**[PATENT:vpd-schema-overlay]** | 来源：`vpd`
产品差异化 Schema 覆盖机制：通过两层 Schema 架构——公共 `profile_schema` 仓提供普适默认值、vpd 中产品 `schema/` 目录提供机型差异化覆盖（支持 `CustomDefault`、`AttributeType` 等扩展字段），构建时合并为最终配置，使同一套业务代码在不同产品上表现出不同的默认行为和可配置范围。
状态：待评估

**[PATENT:vpd-scanner-classification]** | 来源：`vpd`
Scanner 周期分类规范体系：将全部周期性扫描任务按业务影响程度划分为 19 个固定类别（PowerGood 100ms、业务关键状态 400ms、硬盘 5s、纽扣电池 10s 等），新增 Scanner 必须归类到已有类别或经 subPC 评审新增类别，避免了各模块随意定义扫描周期导致的系统资源争抢和时序混乱。
状态：待评估

**[PATENT:vpd-event-registry-generator]** | 来源：`vpd`
事件注册表自动生成器：`registry.py` 将统一事件定义 JSON（EventDefinition + EventDescription 两张关系表）按产品 `eventDefList.txt` 过滤后自动转换为 Redfish 标准 MessageRegistry JSON，并自动计算严重等级映射、解析占位符参数类型、合并 Redfish 标准事件，避免了手工维护 Redfish 事件注册表的大量重复工作。
状态：待评估

**[PATENT:ipmb-eth-raw-socket]** | 来源：`libipmi`
IPMB over Ethernet 的原始套接字方案：通过 `AF_PACKET + SOCK_RAW + ETH_P_ALL` 创建原始套接字，绑定特定网络接口并过滤自定义以太类型 0x9600，实现绕过 TCP/IP 协议栈的二层直通通信。支持双端口冗余（每个通道可绑定 2 个物理接口）和 linking_fault_duration 故障计时，为管理网络提供链路级高可用性。
状态：待评估

**[PATENT:bridged-message-routing]** | 来源：`libipmi`
跨服务桥接消息路由：实现 IPMI 桥接规范（LUN=2）的完整闭环——ChannelContext 识别 LUN=2 响应后查找 `bridge_src_infos_` 映射表获取原始请求来源，通过 ServiceManager::bridge_response 回传响应到源服务的 `bridged_response_queue_`，BtService 额外触发 `set_atn(1)` 硬件中断通知设备拉取响应。
状态：待评估

**[PATENT:chip-lock-retry-mechanism]** | 来源：`power_mgmt`
I2C 芯片锁重试机制：对 I2C 从设备芯片提供带重试的加锁/解锁机制，默认重试 60 次（间隔 100ms），加锁默认超时 10 分钟。锁状态根据 LockStatus 属性智能判断是否需要实际下发锁命令，避免无效操作。见 `lock_chip.lua:retry_lock_chip()`。
状态：待评估

---

## 四、电源与散热

### 4.1 已实现创新

**[PATENT:dual-state-machine]** | 来源：`fructrl`
双状态机协同架构：电源控制状态机（7 态）与热插拔状态机（M0-M7 八态）通过事件驱动松耦合协同工作。ctrl_state 在状态迁移动作中驱动 hotswap_state 的事件，hotswap_state 的状态变化通过 set_HotswapState 回写到 FruCtrl 属性。两套状态机均基于 Lua 协程实现，避免了回调地狱和锁竞争。
状态：待评估

**[PATENT:chain-queue-scheduler]** | 来源：`fructrl`
链式队列调度器：chain_queue 自定义队列数据结构支持 push 时的条件去重（通过回调 cb(j, v) 判断是否相同元素，相同则覆盖而非追加）和 delete 时的中间元素删除。在 fructrl_proxy 中应用于错峰上电/重启/Cycle 三套任务队列——下电操作先删除对应 Host 在所有等待队列中的项，上电队列中上电锁未解锁的 Host 重新 push 到队尾而非丢弃，实现自动重试。
状态：待评估

**[PATENT:staggered-power-on]** | 来源：`fructrl`
错峰上电机制：Multihost 架构下通过 ChassisFruCtrl.StaggeredPowerOnInterval 控制每个 Host 上电之间的间隔，避免多 Host 同时上电造成的电源浪涌。整机层面通过 fructrl_proxy 的队列调度串行化各 Host 操作；单 Host 层面在 pwr_restore 中按 system_id 递增延迟，实现多机 AC 恢复时的自然错峰。
状态：待评估

**[PATENT:staged-poweron-delay]** | 来源：`fructrl`
分级延迟上电策略：支持四种延迟模式——(1) DefaultDelay：机架服务器 2s 内随机延时或刀片按槽位延时；(2) HalfDelay：随机一半的服务器执行指定延时；(3) FixedDelay：所有服务器执行指定固定延时；(4) RandomDelay：在 0 到指定上限之间随机延时。延迟精度为 0.1s，基于 math.randomseed(os.clock()) 保证不同服务器获取不同随机值。
状态：待评估

**[PATENT:power-lock-timeout]** | 来源：`fructrl`
超时分时电源锁：电源锁支持两种模式——(1) 0xFFFF 特殊超时值代表永久锁（例如 IAM 鉴权未通过时），只能显式解锁；(2) 正常超时范围 10-3600s，每个锁项独立创建协程每秒递减计数，超时自动释放。锁记录持久化，BMC 复位后通过 restart_task 恢复超时任务。
状态：待评估

**[PATENT:thermal-trip-auto-recovery]** | 来源：`fructrl`
ThermalTrip 延时自动恢复：CPU 高温触发 ThermalTrip 信号后，fructrl 支持配置延时自动上电恢复——通过 Actions 属性配置响应策略（0=NoAction, 1=PowerOn），通过 TimeDelaySeconds 配置延时秒数（默认 300s），上电前自动清除 ThermalTrip 标记和电源告警锁存。
状态：待评估

**[PATENT:reset-aware-restore]** | 来源：`fructrl`
BMC 复位类型感知的通电策略：区分 hard_reset（AC/整机复位）和 soft_reset（BMC 软复位），仅在 hard_reset 时执行通电开机策略。通过 `mc_sys_info.get_reset_type()` 获取复位类型，避免了 BMC 热重启时错误的上下电操作。
状态：待评估

**[PATENT:aclost-dual-path-detection]** | 来源：`power_mgmt`
AC 掉电双路径感知机制：同时使用 GPIO 硬件中断信号订阅和持久化文件定时轮询两条路径检测 AC 掉电事件，GPIO 路径保证实时性，轮询路径提供兜底容错。掉电时间戳推算采用启发式算法（区分 GPIO 触发与轮询发现、超 10 分钟的历史记录使用历史时间+5 分钟推定、小于 10 分钟使用当前时间-3 分钟推定）。
状态：待评估

**[PATENT:capacitor-lifespan-model]** | 来源：`power_mgmt`
电容器多维寿命预测模型：基于放电深度（5 档）、放电频率（6 档）、工作温度（8 档）三个维度共 240 个组合的加权系数矩阵，通过逐档位读取 PSU 内部的放电次数累加器，以公式「剩余寿命 = 2.6 亿次 - SUM(各档位放电次数 x 档位系数)」预测电容器剩余寿命。
状态：待评估

**[PATENT:psu-hot-upgrade-redundancy]** | 来源：`power_mgmt`
PSU 固件热升级 N+N 冗余保护策略：升级过程通过 PowerConfiguration 配置的最小健康 PSU 数量进行校验，若在位健康 PSU 少于要求则拒绝升级；升级前对 I2C 芯片加锁防并发冲突；升级期间暂停 PSM 监控和风扇转速下发，避免升级过程中的通信冲突；60 秒内禁止连续复位。
状态：待评估

**[PATENT:capacitor-calibrate-window]** | 来源：`power_mgmt`
电容校准系统功耗窗口校验：校准前使用 60 个采样点的滑动窗口计算系统平均功耗，要求平均功耗落在额定总功率的 30%-80% 区间，确保校准期间整机负载适中不会因放电导致掉电；校准执行时二次校验瞬时功耗条件；逐 PSU 间隔 15 秒顺序执行避免同时放电；成功数超过总数 80% 判定为整体校准通过。
状态：待评估

**[PATENT:chip-lock-retry-mechanism]** | 来源：`power_mgmt`
I2C 芯片锁重试机制（在硬件抽象章节也有引用）：对 I2C 从设备芯片提供带重试的加锁/解锁机制，默认重试 60 次（间隔 100ms），加锁默认超时 10 分钟。锁状态根据 LockStatus 属性智能判断是否需要实际下发锁命令，避免无效操作。
状态：待评估

### 4.2 改进方向

**[PATENT:model-self-calibration]** | 来源：`power_mgmt`
寿命预测模型在线自校准：将预测寿命与实际 PSU 更换记录进行对比，使用在线学习算法自适应调整模型系数矩阵，提供模型置信度评估。当预测偏差超过阈值时自动触发模型参数重标定请求，逐步提高预测精度。
状态：待评估

**[PATENT:event-driven-psu-state]** | 来源：`power_mgmt`
PSU 状态事件驱动架构改造：将当前的轮询循环（功率锁存、延时同步、AC 检测）改为基于 MDB Signal 订阅和硬件中断的事件驱动模式，仅在状态实际变化时触发处理逻辑，降低 I2C 总线负载和 CPU 空转开销。
状态：待评估

**[PATENT:unified-power-policy]** | 来源：`power_mgmt`
统一电源策略管理引擎：设计一个集中的电源状态机（PowerPolicy），维护每个 PSU 的状态锁（空闲/休眠中/升级中/校准中/复位中），所有操作必须先获取对应状态锁，引擎负责冲突检测和排队调度，消除模块间的策略竞争。
状态：待评估

**[PATENT:power-capping-hierarchical]** | 来源：`power_mgmt`
分层功率封顶机制：在现有 PSU 级输出限功率基础之上，扩展支持整机级功耗封顶（Chassis PowerCap），通过监测系统功耗与封顶阈值的差值，动态调整各 PSU 的输出限制或调整 CPU/GPU 功耗预算，实现数据中心级的能效管理。
状态：待评估

**[PATENT:psu-digital-twin]** | 来源：`power_mgmt`
PSU 数字孪生模型：基于历史运行数据（电压/电流/温度/风扇转速时序）构建 PSU 的数字孪生模型，支持退化趋势预测、异常检测（偏离模型基准超过阈值告警）、以及基于相似度匹配的同类故障预测，实现从被动告警到主动预防的转变。
状态：待评估

---

## 五、存储与数据管理

### 5.1 已实现创新

**[PATENT:fruid-auto-allocation]** | 来源：`frudata`
基于槽位位置的 FRU ID 自动分配与历史复用机制：FRU 设备在不同槽位之间迁移时，自动识别历史 FRU ID 并复用，同时为新发现设备分配空闲 ID。以槽位位置为锚点建立 FRU ID 与物理位置的双向映射表，支持热插拔场景下的 FRU 信息连续性。
状态：待评估

**[PATENT:storage-strategy-pattern]** | 来源：`frudata`
多存储后端策略模式，8 种存储类型统一接口：通过策略模式抽象 FRU 数据的 8 种存储来源（EEPROM、CPLD 寄存器、文件系统、DBus 属性、I2C 设备、PIC 固件、外置文件、动态计算），每种存储后端实现统一的 read/write 接口，新增存储类型无需修改 FRU 业务逻辑。
状态：待评估

**[PATENT:health-aggregation]** | 来源：`frudata`
同名组件健康状态聚合算法：对同一物理 FRU 下多个同名子组件（如多块硬盘、多个风扇）的健康状态按优先级聚合——最高等级覆盖原则，任一子组件故障即整体故障，避免健康状态碎片化。
状态：待评估

**[PATENT:sn-replace-detection]** | 来源：`frudata`
基于数据库持久化的序列号替换检测与事件上报：通过对比当前读取的 FRU 序列号与数据库中的历史记录，自动检测现场可更换单元（FRU）的物理替换事件，生成对应的 SEL 事件和 Redfish 事件。
状态：待评估

**[PATENT:eeprom-wp-safety]** | 来源：`frudata`
EEPROM 写保护自动开关安全机制：写 FRU 数据前自动解除 EEPROM 写保护引脚，写入完成后立即恢复保护状态。写操作期间持有互斥锁防止并发写入，写保护开关失败（如硬件故障）时记录诊断日志并拒绝写入，防止 EEPROM 数据意外损坏。
状态：待评估

**[PATENT:customize-flag-pattern]** | 来源：`frudata`
基于 flag 开关的 FRU 出厂配置双模式定制引擎：通过定制化 flag 标记区分"出厂模式"（从配置文件读取默认值并自动写入硬件）和"现场模式"（从硬件读取真实数据），支持同一代码路径处理新硬件初始化和已部署硬件的正常运行。
状态：待评估

**[PATENT:mfgdate-extended-field]** | 来源：`frudata`
基于 Board 扩展域 Manufactured 字段的 MfgDate 自动推导：当 FRU 标准字段中缺少制造日期时，自动从 Board 扩展域（Board Mfg Date）提取制造日期并回填到标准 FRU 字段，兼容不同供应商的 FRU 数据填写规范差异。
状态：待评估

---

## 六、系统管理与基础设施

### 6.1 已实现创新

**[PATENT:comment-driven-workflow]** | 来源：`infrastructure`
Issue 状态机通过 PR/Issue 评论中的 slash 命令（如 `/todo2accepted`、`/developing2testing`）驱动变迁，结合 YAML 声明的角色权限矩阵实现细粒度访问控制。参见 `data/issue_workflow.yaml`。
状态：待评估

**[PATENT:ci-result-html-snapshot]** | 来源：`infrastructure`
构建/测试日志从流水线引擎拉取后渲染为带 JS（jQuery）的完整 HTML 页面，上传 OBS 静态托管，PR 评论引用 OBS 链接而非内嵌日志，实现日志与 PR 生命周期解耦、可独立访问和历史归档。
状态：待评估

**[PATENT:kanban-to-markdown-sync]** | 来源：`infrastructure`
从 GitCode 看板 API 提取需求状态，自动转换为 Markdown 表格，通过 Git 操作写回指定文档并创建 PR，实现看板数据到文档仓库的双向同步闭环。参见 `scripts/auto_release_plan/auto_pr.py`。
状态：待评估

**[PATENT:repo-as-code]** | 来源：`infrastructure`
新仓库的创建、配置、权限全部通过 community 仓库中的 YAML 文件（`sigs/*/repo-info.yaml`）声明，PR merge 后脚本自动执行建仓和平台注册，实现基础设施即代码的仓库管理。
状态：待评估

**[PATENT:multi-platform-source-archive]** | 来源：`infrastructure`
源码归档流程从 manifest 依赖树自动推导所有组件的精确版本分支，克隆全部关联仓库后打包上传 OBS 并生成 SHA256 校验文件，保证发布源码包的完整性和可追溯性。
状态：待评估

**[PATENT:domain-whitelist-ci]** | 来源：`infrastructure`
CI 环境网络出口由 `data/openubmc_ci_domains.json` 白名单严格控制，所有外部域名（包括镜像站、包管理器、API 网关）需显式声明后才能访问，结合基础设施 SDL 规范中的纵深防御原则减少攻击面。
状态：待评估

**[PATENT:three-level-performance-monitor]** | 来源：`libipmi`
三级粒度性能监控：PerformanceMonitor 同时维护 ChannelStats（每通道）、ServiceStats（每协议服务）、GlobalStats（全局）三组原子计数器，所有统计更新使用 `std::atomic<uint64_t>` 实现无锁并发写入。min_duration_us 初始化为 `UINT64_MAX` 确保首次比较的正确性，avg_duration_us 通过 `total / count` 实时计算而非累加移动平均。
状态：待评估

### 6.2 改进方向

**[PATENT:git-platform-abstraction-layer]** | 来源：`infrastructure`
抽象 Git 平台接口（`interface GitPlatform { create_repo, get_pr, create_comment, ... }`），提供 GitCode/GitLab/GitHub 插件实现，通过配置切换。
状态：待评估

**[PATENT:secrets-manager-integration]** | 来源：`infrastructure`
对接外部密钥管理服务，脚本仅持有临时凭证句柄，敏感信息全程不落盘不进入环境变量。
状态：待评估

**[PATENT:webhook-driven-pipeline-callback]** | 来源：`infrastructure`
将轮询模式升级为回调模式：流水线引擎在 Job 完成时主动回调 infrastructure 端点，消除无效轮询开销。
状态：待评估

**[PATENT:pipeline-telemetry-dashboard]** | 来源：`infrastructure`
流水线指标采集与展示面板，记录每次执行的时间线、资源消耗、失败分类，支持 SLA 监控和回归检测。
状态：待评估

**[PATENT:checkpoint-resume-pipeline]** | 来源：`infrastructure`
在流水线关键节点（clone、build、test、upload）写入检查点文件，失败重跑时从上次断点恢复，避免重复执行已成功的阶段。
状态：待评估

---

## 七、认证与安全

### 7.1 已实现创新

**[PATENT:filter-chain-pipeline]** | 来源：`libipmi`
链式过滤器管道：ServiceManager 采用职责链模式管理消息过滤器，按注册顺序依次执行 RoutingFilter（路由校验）、FirewallFilter（安全黑白名单）、LockdownFilter（全局锁定），任一返回 true 即拦截。过滤器支持运行时动态启用/禁用和增删，共享内存模式下的 FirewallFilter 实现了精确通道 + 模糊通道双 payload 构建策略，支持命令级别的细粒度访问控制。
状态：待评估

**[PATENT:context-based-security-model]** | 来源：`mdb_interface`
基于上下文的细粒度安全模型（在 IPC 章节也有引用）：通过 `context.json` 定义 MethodContext、PropertyContext、SignalContext 三类上下文字段，在属性/方法/信号级别统一承载鉴权接口类型、用户名、客户端地址、权限和（九大权限数值相加）、覆写模式、访问模式（RealTime/Cache）等横切关注点，实现框架级的安全管控。
状态：待评估

---

## 使用指引

### 如何利用本文档进行专利挖掘

1. **识别高价值专利组合**
   - 查看各技术领域的专利密度分布，优先关注已实现创新集中的领域（硬件抽象与驱动 19 项、传感与信号处理 19 项、进程间通信与框架 20 项）
   - 对同一组件内关联密切的多项创新（如 `devmon` 的 9 项、`sensor` 的 8 项），可考虑组合为专利族进行申请

2. **区分已实现与改进方向**
   - 已实现创新（73 项）：代码已落地，撰写专利时可引用具体实现文件作为实施例支撑
   - 改进方向（21 项）：概念已明确但尚未实施，申请时适合以方法/系统类专利保护理念，再辅以伪代码/流程图说明

3. **查阅源文档获取技术细节**
   - 每项专利标注了来源组件，可在 `E:\openUBMC2\.claude\components\<组件名>.md` 中找到完整设计描述
   - 组件文档中的"设计意图"和"核心算法"段落提供了可直接用于专利申请的技术问题-解决方案-技术效果三要素

4. **评估专利可行性**
   - 状态栏标记为"待评估"，建议由专利工程师结合现有技术检索（prior art search）后更新为：可申请 / 已申请 / 不适合
   - 跨组件引用项（如 `chip-lock-retry-mechanism` 在 `power_mgmt` 和硬件抽象两章出现）应合并评估，避免重复申请

5. **维护与更新**
   - 组件文档新增 PATENT 标记后，对应在本文件中追加条目
   - 已实现创新的状态从"已实现"变更为"已申请"时应同步更新
   - 改进方向一旦完成实现，应从"改进方向"迁移至对应领域的"已实现创新"小节

---

*文档生成时间：2026-05-12*
*专利提案总数：94 项（73 项已实现 + 21 项改进方向）*
