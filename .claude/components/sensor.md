---
component: sensor
layer: mds_framework
category: 业务组件
deps: [bit, cjson, dbus.core, entity.entity_instance, entity.entity_management, ffi, global.global_management, ipmi, ipmi.enums, ipmi.types]
consumed_by: [sensor_mgmt, devmon, scanner]
primary_lang: [lua]
---

# sensor -- BMC传感器全生命周期管理组件

## 1. 职责概述

sensor 是 openUBMC 固件栈中负责 **IPMI 传感器全生命周期管理**的核心业务组件。它承接上层 devmon/scanner 等数据采集组件上报的传感器读值，统一管理两类传感器（门限型 ThresholdSensor、离散型 DiscreteSensor）的注册、读值更新、门限比较、事件生成（IPMI SEL）、健康状态（Health）派生、以及 SDR（Sensor Data Record）存储库的维护。

组件覆盖 IPMI 规范（v2.0）中定义的以下子系统的完整实现：
- **传感器管理**：传感器对象的注册/注销、SensorNumber 动态分配、读值转换（raw/normal）、门限/迟滞读写、事件使能控制、模拟测试（Mock）
- **SDR 管理**：SDR 记录的生成（Type 01h/02h/MCDL/DEA/FRU）、存储库增删改查、更新模式（Enter/Exit）、部分添加（AddPartialSDR）、预留 ID（ReserveID）机制
- **SEL 管理**：系统事件日志的生成与持久化，涵盖断言/恢复事件、事件过滤（Filter/Description）、满/将近满检测、两种存储策略（满后滚动/满后清空）、平台事件消息发送、SEL 导入导出
- **实体管理**：IPMI Entity 对象管理、实体在位/上下电状态对传感器扫描的联动控制、实体槽位驱动的 Instance 唯一性分配
- **全局状态管理**：BMC Global Enables（BMCEnables）的读写、全局健康状态（Global Health）的聚合计算
- **PEF 管理**：平台事件过滤（Platform Event Filtering）的配置、控制、策略表、告警策略、告警字符串等 IPMI 标准功能

组件以 skynet 服务形式运行，通过 MDB（微组件数据库）资源树对外暴露 D-Bus/MDB 接口，同时完整实现 IPMI 命令集的 Sensor/SDR/SEL/PEF/Global 子集。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| ThresholdSensor | 提供 | MDB/D-Bus | 门限型传感器资源接口，承载传感器配置属性与读值 |
| ThresholdSensorDisplay | 提供 | MDB/D-Bus | 门限型传感器可读显示接口，由组件自动解析上树，含单位转换后的门限/迟滞/读值 |
| Sensors | 提供 | MDB/D-Bus | 传感器聚合资源接口，位于 `/bmc/kepler/Chassis/:ChassisId/Sensors`，提供 GetThresholdSensorList / GetDiscreteSensorList / GetSensorList / MockSensor / SetSensorStatus / ExportSel / GetSel / DumpSDR 等 RPC 方法 |
| DiscreteSensor | 提供 | MDB/D-Bus | 离散型传感器资源接口，承载离散事件监听配置 |
| DiscreteSensorDisplay | 提供 | MDB/D-Bus | 离散型传感器可读显示接口，由组件自动解析上树，含 AssertStatus 等状态 |
| Entity | 提供 | MDB/D-Bus | IPMI 实体资源接口，表征传感器依赖的物理/逻辑实体（在位、上下电状态） |
| DiscreteEvent | 提供 | MDB/D-Bus | 离散事件资源接口，挂载在离散传感器下，定义事件监听方式（独立/组合）和 SEL 数据 |
| SensorSelInfo | 提供 | MDB/D-Bus | SEL 持久化信息，含 CurRecordId、QueryMaxCount、时间戳、事件接收器地址等 |
| IPMIEvent | 提供 | MDB/D-Bus | BootError 资源接口，承载 BIOS 上报的启动错误事件数据 |
| sensor_customize | 导出 | Lua Module | 定制化配置的导入导出处理，对接装备定制化场景 |
| sensor_database | 导出 | Lua Module | 数据库抽象层，封装 SEL、PEF、持久化属性的 CRUD 操作 |
| sensor_err | 导出 | Lua Module | 统一错误码定义与 IPMI/Sensor 两级错误映射 |
| operation | 导出 | Lua Module | 集中式操作日志管理，为所有 IPMI/Method 操作提供统一的审计日志模板 |
| sensor_service | 导出 | Lua Module | 组件主服务入口，负责各子管理器的初始化编排、对象注册分发、导入导出 |
| sensor_utils | 导出 | Lua Module | 通用工具集：有符号转换（tos）、字节序转换（toc）、共享内存锁封装、安全调用、任务管理、位域定义 |
| shm_data_management | 导出 | Lua Module | 共享内存数据管理，将 SDR 静态记录和传感器动态数据同步到 /dev/shm 供其他进程读取 |
| entity_instance | 导出 | Lua Module | 实体实例对象，管理单个 IPMI Entity 的健康计数、上下电控制 |
| entity_management | 导出 | Lua Module | 实体管理器，负责 Entity 注册/注销、Instance 唯一性分配、健康状态与扫描状态联动 |
| global_management | 导出 | Lua Module | BMC 全局使能管理器，处理 SetBMCEnables/GetBMCEnables IPMI 命令及全局健康聚合 |
| pef_common | 导出 | Lua Module | PEF 公共接口（PEF 参数打包/解包） |
| pef_const | 导出 | Lua Module | PEF 常量定义 |
| pef_management | 导出 | Lua Module | PEF 管理器，实现 IPMI PEF 全部配置与控制命令 |
| sdr_common | 导出 | Lua Module | SDR 记录生成器：按类型生成完整 SDR body/header（Type 01h/02h/MCDL/DEA/FRU） |
| const | 导出 | Lua Module | SDR 常量定义（sdr_const.lua） |
| sdr_group | 导出 | Lua Module | 单 Host 的 SDR 记录组管理：SDR 记录的增删改查、索引维护、静态记录共享内存同步 |
| sdr_management | 导出 | Lua Module | SDR 全局管理器：多 Host SDR 组管理、IPMI SDR 命令处理、FRU SDR 自动注册 |
| sel_common | 导出 | Lua Module | SEL 公共工具：SEL 消息打包/解包、事件类型编码、时间戳本地化、CSV 导出 |
| sel_const | 导出 | Lua Module | SEL 常量定义 |
| sel_event | 导出 | Lua Module | SEL 事件内存管理器：SEL 消息的添加/删除/查找、事件接收器地址管理、启动后恢复 |
| sel_management | 导出 | Lua Module | SEL 生命周期管理器：SEL 持久化、满/将近满检测、满后策略切换（滚动/清空）、IPMI SEL 命令处理、导入导出、平台事件发送 |

## 3. 内部模块

E:\openUBMC2\sensor\src\lualib/
    ├── sensor_customize.lua  # [lua]
    ├── sensor_database.lua  # [lua]
    ├── sensor_error.lua  # [lua]
    ├── sensor_mdb_object.lua  # [lua]
    ├── sensor_operation.lua  # [lua]
    ├── sensor_service.lua  # [lua]
    ├── sensor_utils.lua  # [lua]
    └── shm_data_management.lua  # [lua]

E:\openUBMC2\sensor\src\lualib\entity/
    ├── entity_instance.lua  # [lua]
    └── entity_management.lua  # [lua]

E:\openUBMC2\sensor\src\lualib\global/
    └── global_management.lua  # [lua]

E:\openUBMC2\sensor\src\lualib\pef/
    ├── pef_common.lua  # [lua]
    ├── pef_const.lua  # [lua]
    └── pef_management.lua  # [lua]

E:\openUBMC2\sensor\src\lualib\sdr/
    ├── sdr_common.lua  # [lua]
    ├── sdr_const.lua  # [lua]
    ├── sdr_group.lua  # [lua]
    └── sdr_management.lua  # [lua]

E:\openUBMC2\sensor\src\lualib\sel/
    ├── sel_common.lua  # [lua]
    ├── sel_const.lua  # [lua]
    ├── sel_event.lua  # [lua]
    └── sel_management.lua  # [lua]

E:\openUBMC2\sensor\src\lualib\sensor/
    ├── sensor_common.lua  # [lua]
    ├── sensor_const.lua  # [lua]
    ├── sensor_instance.lua  # [lua]
    └── sensor_management.lua  # [lua]

E:\openUBMC2\sensor\src\service\
    └── main.lua  # [lua]


### sensor_customize.lua
- `sensor_customize.on_import(ctx, customize_data, customize_mgr)` :115
- `sensor_customize.on_export(ctx, customize_mgr)` :137
- **设计意图**：装备定制化适配层。将组件内部差异化的定制化配置（如 SEL 最大查询数、SEL 存储模式、动态传感器编号基数、PEF 使能）抽象为统一的导入导出接口。通过 `customize_mgr` 表将配置项路由到对应的管理模块（sel_mgr / sensor_mgr / pef_mgr），解耦定制化逻辑与核心业务逻辑。

### sensor_database.lua
- `sensor_database.new(db, local_db, reset_db)` :20
- `sensor_database:query_sel_info()` :29
- `sensor_database:query_sel_count(table_name)` :38
- `sensor_database:query_sel_max_record_seq()` :47
- `sensor_database:query_sel_max_timestamp()` :52
- `sensor_database:delete_sel(start_id, end_id, table_name)` :72
- `sensor_database:query_sel(rule, start_id, count, table_name)` :92
- `sensor_database:query_sel_list(rid)` :113
- `sensor_database:insert_sel_list(sel, table_name)` :121
- `sensor_database:delete_sel_list(rid, table_name)` :138
- `sensor_database:insert_pef_config(cfg)` :146
- `sensor_database:query_pef_control()` :171
- `sensor_database:insert_pef_control(ctrl)` :179
- `sensor_database:insert_persist_property(id, prop, value)` :198
- `sensor_database:query_persist_property(id, prop)` :209
- **设计意图**：数据库抽象门面（Facade）。封装两套数据库（持久化 DB `self.db` + 本地 DB `self.local_db`）和三套表（SEL 主表/备份表、PEF 配置/控制表、持久化属性表）的所有 CRUD 操作。使用 `skynet.queue()` 保证 SEL 消息表写入的串行化。对外提供统一的查询规则（GET_SEL_RULE / REPORT_SEL_RULE）和查询模式（SEL_MSG_MODE / SENSOR_ID_MODE 等），隔离上层业务与底层 ORM 细节。

### sensor_error.lua
- `sensor_err.ipmi_error_map(err)` :51
- `sensor_err.sensor_error_map(err, ...)` :76
- **设计意图**：两级错误码映射中心。一级映射 `ipmi_error_map` 将组件内部错误码映射为标准 IPMI Completion Code；二级映射 `sensor_error_map` 将组件内部错误码映射为 MDB/Web 层面的业务错误消息（如 InvalidSensorName、SensorTestFailed 等）。将错误处理逻辑从各业务模块中抽离，统一维护错误码到外部协议的转换。

### sensor_mdb_object.lua
- `c_ipmi_sel_desc.create_mdb_object(value)` :20
- `c_ipmi_sel_filter.create_mdb_object(value)` :24
- `c_sensor_sel_info.create_mdb_object(value)` :28
- `c_ipmi_pef_config.create_mdb_object(value)` :32
- `c_ipmi_pef_control.create_mdb_object(value)` :36
- `c_boot_error.create_mdb_object(value)` :40
- **设计意图**：MDB 对象工厂。为需要动态创建 MDB 资源树对象的配置类（IpmiSelDesc、IpmiSelFilter、SensorSelInfo、IpmiPefConfig、IpmiPefControl、BootError）提供统一的 `create_mdb_object` 入口。这样配置数据从持久化加载后可以直接实例化为 MDB 对象并挂载到资源树。

### sensor_operation.lua
- `operation.log(ctx, key, ret, ...)` :189
- **设计意图**：集中式操作审计日志。将所有 IPMI/Method 操作按操作类型（101-601）索引化，预定义中英文操作描述模板。`operation.log` 根据 ctx 来源自动区分 IPMI 操作日志和 Method 操作日志，保证审计追踪的一致性和完整性。让各业务模块只需传操作码和参数即可完成日志记录，避免日志字符串散落各处。

### sensor_service.lua
- `sensor_service:exit()` :51
- `sensor_service:init_mgr()` :68
- `sensor_service:init_ipmi()` :95
- `sensor_service:init_objmgr()` :103
- `sensor_service:dump_sdr(mode)` :113
- `sensor_service:init_rpc()` :140
- `sensor_service:on_reboot_prepare()` :189
- `sensor_service:on_reboot_action()` :197
- `sensor_service:on_reboot_cancel()` :202
- `sensor_service:init_reboot()` :207
- `sensor_service:on_dump(ctx, path)` :213
- `sensor_service:init_debug()` :234
- `sensor_service:init_client_subscribe()` :238
- `sensor_service:on_import(ctx, datas, import_type)` :256
- `sensor_service:on_export(ctx, export_type)` :299
- **设计意图**：组件生命周期编排者（Orchestrator）。作为整个 sensor 服务的启动入口，负责按依赖顺序初始化所有子系统：数据库检查 -> 共享内存初始化 -> 管理器初始化（sensor/sdr/sel/pef/entity/global）-> RPC 接口注册 -> 对象管理订阅（register/unregister）-> 复位钩子注册 -> 一键日志收集注册 -> 配置导入导出注册 -> IPMI 命令注册 -> 客户端事件订阅。`register` / `unregister` 按类名（clz）将 MDB 对象请求分发到正确的子管理器，实现了依赖位置（position）的缓存等待机制 [PATENT:position-cache]，解决 MDB 对象注册时依赖对象（Entity -> DiscreteEvent -> Sensor）尚未就绪的问题。

### sensor_utils.lua
- `sensor_utils.tos(value, bits)` :69
- `sensor_utils.tos(value, bits)` :84
- `sensor_utils.toc(value, bits, dir)` :98
- `sensor_utils.toww(c1, c2, c3, c4)` :118
- `sensor_utils.utos_byte(u)` :122
- `sensor_utils.format_system_id(path)` :126
- `sensor_utils.copy(src)` :133
- `sensor_utils.is_in(name, names)` :145
- `sensor_utils.add_dump_task()` :170
- `sensor_utils.push_regist_dump(fmt, ...)` :195
- `sensor_utils:start_task(bus, name, path, timeout)` :201
- `sensor_utils:update_task(id, param)` :208
- `sensor_utils.shm_lock_exec(shm, cb, ...)` :213
- `sensor_utils.shm_lock_shared_exec(shm, cb, ...)` :222
- `sensor_utils.safe_call(func, ...)` :231
- **设计意图**：组件级通用工具库。提供：有符号数转换（兼容 Lua 5.1/5.3）、字节序转换、共享内存全局锁/共享锁的封装、安全调用（pcall 包装 + 日志）、位域 pattern 定义（reading_state、capability）。其中 `push_regist_dump` 实现注册信息延迟批量写入日志文件（5 秒聚合），避免频繁 I/O。

### shm_data_management.lua
- `shm_data_management.init()` :20
- `shm_data_management.clear_shm_data()` :37
- `shm_data_management.clear_static_records()` :47
- `shm_data_management.add_static_record(host_id, record)` :56
- `shm_data_management.del_static_record(host_id, index)` :65
- `shm_data_management.update_static_record(host_id, index, record)` :74
- `shm_data_management.add_dynamic_data(sensor_id, sensor_number, data)` :83
- `shm_data_management.del_dynamic_data(sensor_id)` :92
- `shm_data_management.update_sensor_number(sensor_id, new_number)` :101
- `shm_data_management.update_sensor_prop(sensor_number, prop, value)` :110
- `shm_data_management.update_max_query_count(max_query_count)` :119
- `shm_data_management.switch_mode_type(type)` :128
- `shm_data_management.init_sel_info(cur_record_id, max_count, max_query_count, add_timestamp, del_timestamp)` :137
- `shm_data_management.add_sel_record(record_id, sensor_id, sel_record, timestamp)` :147
- `shm_data_management.clear_sel_record(del_timestamp)` :156
- **设计意图**：共享内存数据桥。将传感器/SDR/SEL 的核心数据（SDR 静态记录、传感器动态读值/状态、SEL 记录）同步到 `/dev/shm/sensor` 共享内存区域，供其他进程（如 ipmi_provider、web 服务）零拷贝读取。分为 SDR 数据区（`shm_sdr_datas`）和 SEL 数据区（`shm_sel_datas`），所有操作均使用共享内存锁保护并发访问。

### main.lua
- `commands.exit()` :20
- `commands.power_ctrl(id, instance, host_id, state)` :29
- `commands.sel_almost_full(value)` :37
- `commands.sel_full(value)` :45
- `commands.management_health(lun, number, state)` :53
- `commands.boot_error(data)` :61
- `commands.sel_max_count(max_count)` :69
- **设计意图**：skynet 服务入口。注册 `sensor` 服务名，启动时检查本地数据库兼容性（不兼容则删除重建），然后实例化 `sensor_service`。commands 表提供测试期用调试命令（仅在 TEST_DATA_DIR 环境下生效），用于验证 Entity 上下电、SEL 超限、管理健康、Boot Error、SEL 最大记录量等场景。

### entity_instance.lua
- `entity_instance.new(mdb_obj, key, sensor_sigs, host_id)` :23
- `entity_instance:update_health_count(last_health, cur_health)` :36
- `entity_instance:update_health(last_health, cur_health)` :60
- `entity_instance:listen()` :77
- `entity_instance:update_sensor_status(status)` :94
- `entity_instance:power_ctrl(state)` :99
- `entity_instance:is_disabled()` :103
- **设计意图**：单个 IPMI Entity 的实例对象。维护 Entity 下的健康状态计数（Normal/Minor/Major/Critical 四个等级各自管理多少个传感器处于该状态），以健康等级最高者作为 Entity 的当前 Health。通过监听 Entity 对象属性的变化来自动联动更新关联传感器的扫描使能状态 [PATENT:entity-scan-link]。

### entity_management.lua
- `entity_management.new(entity_sigs, sensor_sigs)` :19
- `entity_management:initialize()` :27
- `entity_management:generate_unique_instance(obj, host_id)` :43
- `entity_management:register(obj)` :59
- `entity_management:unregister(obj)` :74
- `entity_management:update_entity(data)` :85
- `entity_management:get_entity_status(data)` :97
- `entity_management:get_entity_name(id, instance, host_id)` :111
- `entity_management:power_ctrl(id, instance, host_id, state)` :126
- **设计意图**：Entity 全局管理器。核心设计点：`generate_unique_instance` 通过 Slot 偏移和冲突探测确保同一 Host 下 Entity Instance 的唯一性。信号机制（entity_sigs）将传感器健康状态变化异步通知到 Entity 实例进行健康聚合。`get_entity_status` 为传感器注册时提供 Entity 当前禁用状态，决定传感器初始扫描使能。

### global_management.lua
- `global_management.new(sel_sigs, global_sigs)` :50
- `global_management:initialize()` :59
- `global_management:set_sensors_obj(obj)` :71
- `global_management:update_health_count(last_health, cur_health)` :76
- `global_management:update_global(data)` :100
- `global_management:register_ipmi(cb)` :121
- `global_management:ipmi_set_bmc_enables(req, ctx)` :126
- `global_management:ipmi_get_bmc_enables()` :161
- `global_management:register(obj)` :179
- **设计意图**：BMC 全局状态管理。维护全局各健康等级的传感器计数，通过 `global_sigs.update` 信号接收所有传感器的健康变化通知，聚合计算全局 Health（Critical > Major > Minor > Normal）。同时处理 IPMI SetBMCEnables/GetBMCEnables 命令，控制 SEL 日志使能标志的全局开关。

### pef_management.lua
**设计意图**：IPMI PEF（Platform Event Filtering）完整实现。管理 PEF 配置参数（PefConfig）、PEF 控制状态（PefControl）、事件过滤器表（Filter Table）、告警策略表（Alert Policy Table）、告警字符串（Alert String）等 IPMI 规范定义的全部 PEF 子功能。通过 `register_ipmi` 注册 15+ 个 IPMI PEF 命令的处理回调。

### sdr_common.lua
- `sdr_common.generate_sdr_header(id)` :36
- `sdr_common.generate_threshold_sdr(obj)` :44
- `sdr_common.generate_threshold(obj, record_id)` :79
- `sdr_common.generate_discrete_sdr(obj)` :92
- `sdr_common.generate_discrete(obj, record_id)` :110
- `sdr_common.generate_mcdl_sdr(obj)` :123
- `sdr_common.generate_mcdl(obj, record_id)` :140
- `sdr_common.generate_dea_sdr(obj)` :153
- `sdr_common.generate_dea(obj, record_id)` :185
- `sdr_common.generate_fru_sdr(id, name)` :200
- `sdr_common.generate_fru(id, name, record_id)` :219
- `sdr_common.get_sdr_oper_support()` :232
- **设计意图**：SDR 记录二进制生成器。按照 IPMI 规范 Table 43-1/43-2 精确生成五种 SDR 类型的完整记录（Header + Body）：Full Sensor Record (Type 01h)、Compact Sensor Record (Type 02h)、Management Controller Device Locator (Type 12h)、Device Entity Association (Type 08h)、FRU Device Locator (Type 11h)。按照 IPMI 字节序规范打包。是连接组件内部对象模型到 IPMI 有线协议的桥接层。

### sdr_group.lua
- `sdr_group.new(host_id)` :23
- `sdr_group:sdr_clear_all()` :32
- `sdr_group:get_sdr_record(recid)` :39
- `sdr_group:update_sdr_index(index)` :43
- `sdr_group:delete_sdr(id, index)` :51
- `sdr_group:add_sdr_to_repo(record, header)` :72
- `sdr_group:register(clz, obj)` :104
- `sdr_group:unregister(obj)` :118
- `sdr_group:update_sdr_to_repo(index, record, header)` :132
- `sdr_group:update_sdr(clz, obj)` :159
- `sdr_group:register_fru(mode, id, name, path)` :174
- `sdr_group:unregister_fru(id, name, path)` :200
- `sdr_group:add_sdr(datas)` :212
- `sdr_group:add_partial_sdr(offset, progress, datas)` :219
- **设计意图**：单 Host 的 SDR 记录组（Repository）。以 `repos[record_id]` 字典维护该 Host 下的所有 SDR 记录（含二进制 record + header），以 `sdr_index[sensor_id]` 维护传感器标识到记录索引的映射。支持传感器属性变化时的就地更新（update_sdr），删除时的移位压缩，以及 FRU SDR 的独立注册/注销。

### sdr_management.lua
- `sdr_management.new(sdr_sigs)` :33
- `sdr_management:sdr_clear_all()` :50
- `sdr_management:initialize()` :64
- `sdr_management:update_sdr(clz, obj, host_id)` :74
- `sdr_management:register_ipmi(cb)` :83
- `sdr_management:ipmi_get_device_locator_record_id(req)` :127
- `sdr_management:ipmi_run_initialization_agent(req)` :150
- `sdr_management:ipmi_get_sdr_repo_alloc()` :168
- `sdr_management:check_update_owner(ctx)` :184
- `sdr_management:ipmi_exit_sdr_repo_update(_, ctx)` :201
- `sdr_management:ipmi_enter_sdr_repo_update(_, ctx)` :226
- `sdr_management:ipmi_get_sdr_repo_time()` :251
- `sdr_management:ipmi_reserve_device_sdr()` :262
- `sdr_management:ipmi_get_device_sdr(req, ctx)` :304
- `sdr_management:ipmi_get_device_sdr_info(req, ctx)` :330
- **设计意图**：SDR 全局管理器。管理多 Host 的 SDR 组（`sdr_groups[host_id]`），实现 SDR 更新模式（EnterSDRRepoUpdate/ExitSDRRepoUpdate）的互斥控制（通过 channel/src_addr/src_lun 三元组校验更新者身份） [PATENT:sdr-update-owner]。带内查询时区分 Host 通道（仅返回公共 + 本 Host 的 SDR），带外查询时返回所有 Host 的 SDR。监听 FRU 对象的添加/移除事件自动注册/注销 FRU SDR 记录。

### sel_common.lua
- `sel_common.makeup_sel_datas(record)` :25
- `sel_common.parse_sel_msg(data)` :43
- `sel_common.pack_sel_msg(msg)` :47
- `sel_common.pack_sel_event_type(event_type, event_dir)` :62
- `sel_common.unpack_sel_event_type(sel_event_type)` :69
- `sel_common.set_local_time(timestamp)` :74
- `sel_common.get_sel_status(sel_event_type)` :89
- `sel_common.get_event_type(sel_event_type)` :94
- `sel_common.transform_sel_status(level)` :106
- `sel_common.transform_sensor_type(type)` :166
- `sel_common.split_path_name(path)` :171
- `sel_common.pack_sel(list, path)` :191
- `sel_common.dump_sel_to_csv(list, path)` :237
- `sel_common.format_sel_list(base, source)` :255
- `sel_common.dump_sel_raw_data(path, events)` :269
- **设计意图**：SEL 公共工具集。提供 SEL 事件数据的打包/解包（IPMI 16 字节消息格式）、事件类型（EventType/EventDir）的编解码、时间戳本地时区转换、SEL 记录的 CSV/二进制导出等功能。

### sel_event.lua
- `sel_event.new(db)` :20
- `sel_event:initialize()` :29
- `sel_event:get_recovered_sel_msgs(sensor_id)` :48
- `sel_event:set_event_receiver(addr, lun)` :52
- `sel_event:get_event_receiver()` :57
- `sel_event:add_sel_msg(msg)` :61
- `sel_event:remove_sel_msg(mode, msg)` :72
- `sel_event:find_sel_msg(mode, msg)` :94
- **设计意图**：SEL 事件内存管理器。在内存数据库（reset_db.SelMsgList）中维护当前所有未恢复（asserted）的 SEL 消息。支持多种查询模式（SEL_MSG_MODE / SENSOR_ID_MODE / SENSOR_TYPE_MODE）。提供 `get_recovered_sel_msgs` 用于启动后从持久化恢复传感器状态。管理事件接收器地址（Event Receiver）用于平台事件发送。

### sel_management.lua
- `sel_management.new(bus, db, sel_sigs, sensor_sigs)` :48
- `sel_unfull_management:record_sel_almost_full(sel_mgr, value)` :83
- `sel_unfull_management:record_sel_full(sel_mgr, value)` :87
- `sel_unfull_management:get_sel_free(max_count, cur_record_id)` :91
- `sel_unfull_management:query_sel(db, start_id, count, cur_record_id, query_max_count)` :112
- `sel_full_management:record_sel_almost_full(...)` :129
- `sel_full_management:query_sel(db, start_id, count, cur_record_id, query_max_count)` :155
- `sel_full_management:dump_sel(db, event)` :183
- **设计意图**：SEL 生命周期管理器。核心设计点：策略模式实现 SEL 满后的两种处理策略——`sel_unfull_management`（未满/满后清空模式）和 `sel_full_management`（满后滚动模式），通过 `mode_mgr` 动态切换 [PATENT:sel-mode-strategy]。`save_sel_queue` 使用 skynet 队列串行化 SEL 写入，保证并发安全。SEL 写入时先删后插保证 RecordId 唯一性。支持缓存机制（`cached_sel_data`），在 SensorSelInfo 对象尚未注册时暂存 SEL 事件。实现完整的 IPMI SEL 命令集和带内/带外 SEL 上报。监听 Host 上下电/复位事件自动清除 BIOS Boot Error 数据。

### sensor_common.lua
- `sensor_common.op(caller, fmt, ...)` :25
- `sensor_common.parse_enable_req(data)` :39
- `sensor_common.check_updation(name)` :60
- `sensor_common.compare(unit, a, b)` :64
- `sensor_common.get_scan_enabled(status, dumped)` :75
- `sensor_common.convert_raw_to_normal(o, v)` :127
- `sensor_common.convert_normal_to_raw(o, v)` :156
- `sensor_common.dump_sensors(thresholds, discretes, path)` :186
- `sensor_common.convert_health(health)` :235
- `sensor_common.convert_sensor_status(last_status, cur_status)` :246
- `sensor_common.get_sensor_unit_str(unit, base, modifier)` :257
- **设计意图**：传感器公共逻辑库。包含：读值的 raw/normal 双向转换（支持 11 种 IPMI 线性/非线性方程：Linear、ln、log10、log2、e、exp10、exp2、1/x、sqr、cube 以及自定义线性系数）；传感器单位字符串生成（基于 IPMI Table 43-17 的完整单位码表）；有符号/无符号比较函数；扫描使能状态的多位域综合判断；健康状态/传感器状态字符串转换；门限事件位域 pattern（assert_mask / deassert_mask / assert_state / deassert_state / reading_mask / unit）。

### sensor_instance.lua
- `sensor_instance.new(number, clz, sel_sigs, entity_sigs, sdr_sigs, sensor_sigs, global_sigs)` :35
- `sensor_instance:add_dynamic_data_to_shm()` :70
- `sensor_instance:add_discrete_event(id, mdb_obj)` :131
- `sensor_instance:bmc_boot_deassert(id, mdb_obj)` :164
- `sensor_instance:remove_discrete_event(id)` :175
- `sensor_instance:discrete_event_update(id, prop, value, invalid_mode, invalid_value)` :179
- `sensor_instance:add_sensor_sel(from, id, sel, dir_value)` :229
- `sensor_instance:deassert_discrete_event(sel, dir_value)` :239
- `sensor_instance:assert_discrete_event(sel, dir_value)` :258
- `sensor_instance:remove_mutex_event()` :279
- `sensor_instance:update_assert_state(sel)` :293
- `sensor_instance:update_sel_list(sel)` :321
- `sensor_instance:update_sensor_health_count(dir, level)` :344
- `sensor_instance:update_sensor_health(dir, level)` :369
- `sensor_instance:update_entity_health()` :385
- **设计意图**：单个传感器实例对象。承载传感器的完整生命周期：注册时初始化 MDB 对象属性、恢复持久化 SEL 状态、注册属性变化监听器、注册门限事件处理器。核心机制包括：
  - **事件驱动架构**：通过监听 `property_changed` 信号，在读值变化时自动执行事件检查流程（门限比较 -> assert/deassert 状态维护 -> SEL 消息生成 -> 健康状态更新 -> Entity/Global 健康级联）
  - **门限事件处理器注册**：根据 AssertMask/DeassertMask 位域按需注册对应的事件处理器（`assert_event_handlers` / `deassert_event_handlers`），避免无效轮询 [PATENT:handler-registry]
  - **迟滞机制**：deassert 检查时在门限值基础上叠加迟滞量（PositiveHysteresis/NegativeHysteresis），防止读值抖动导致事件震荡 [PATENT:hysteresis-debounce]
  - **数字离散互斥**：DiscreteType == 1 时，同一传感器下同一时刻仅允许一个事件处于 assert 状态，新事件产生时自动恢复旧事件
  - **事件翻转支持**：通过 Conversion 属性低 4bit 控制事件方向翻转（assert <-> deassert）
  - **非线性传感器系数计算**：当 Linearization >= 0x70 时，根据原始读值动态反算 M/B 系数 [PATENT:nonlinear-auto-factor]
  - **共享内存同步**：每次读值/状态变化后实时更新共享内存中的动态数据

### sensor_management.lua
- `sensor_management.new(db, sensor_sigs, sel_sigs, entity_sigs, sdr_sigs, global_sigs)` :28
- `sensor_management:initialize()` :42
- `sensor_management:add_sensor_sel(id, sel, dir_value)` :63
- `sensor_management:update_sensors_scan_status(id, ins, host_id, status)` :71
- `sensor_management:register_ipmi(cb)` :79
- `sensor_management:ipmi_get_sensor_factors(req, ctx)` :101
- `sensor_management:ipmi_rearm_sensor_event(req, ctx)` :126
- `sensor_management:ipmi_set_sensor_hysteresis(req, ctx)` :142
- `sensor_management:ipmi_get_sensor_hysteresis(req, ctx)` :161
- `sensor_management:ipmi_set_sensor_threshold(req, ctx)` :176
- `sensor_management:ipmi_get_sensor_threshold(req, ctx)` :194
- `sensor_management:ipmi_set_sensor_enable(req, ctx)` :210
- `sensor_management:ipmi_get_sensor_enable(req, ctx)` :238
- `sensor_management:ipmi_get_sensor_status(req, ctx)` :253
- `sensor_management:ipmi_get_sensor_reading(req, ctx)` :268
- **设计意图**：传感器全局管理器。核心设计点：
  - **SensorNumber 动态分配** [PATENT:dynamic-sensor-number]：普通传感器默认编号 0xFF，注册时从 `sensor_number_base` 开始顺序分配（1-765）；定制化传感器通过配置指定编号，若与已分配冲突则被冲突的普通传感器重新分配
  - **LUN 分仓寻址**：通过 `lun_index = {[0]=0, [1]=1, [3]=2}` 将 IPMI 的 LUN 概念映射为内部寻址（`lun_idx * 0xFF + number`），支持 3 个 LUN 的传感器空间隔离
  - **传感器列表查询**：实现 GetThresholdSensorList / GetDiscreteSensorList / GetSensorList，按 SystemId + SensorName 排序，离散传感器排后
  - **模拟测试**：支持单传感器和全局传感器模拟（Mock），门限传感器模拟写入 raw 值并触发事件检查，离散传感器模拟按 16bit 逐位检查 assert/deassert
  - **DCMI 温度查询**：支持 DCMI 1.0/1.1 的温度传感器查询（GetTemperatureReadings），包含旧 Entity ID 的兼容映射
  - **配置导入导出**：管理 SdrDev 配置的 DynamicSensorNumBase 导入导出

## 4. 数据流

```
                          MDB配置系统               scanner/devmon
                              |                        |
                   配置对象注册/属性更新         传感器读值/状态更新
                              |                        |
                              v                        v
                    +------------------+    +----------------------+
                    | sensor_service   |    | sensor_instance      |
                    |  (对象注册分发)   |    |  (属性变化监听)       |
                    +--------+---------+    +----------+-----------+
                             |                         |
              +--------------+-------------+           |
              |              |             |           |
              v              v             v           |
   +-------------+ +-------------+ +-----------+      |
   | sdr_mgr     | | sel_mgr     | | entity_mgr|      |
   | (SDR存储库)  | | (SEL持久化) | | (实体管理) |      |
   +------+------+ +------+------+ +-----+-----+      |
          |               |              |            |
          v               v              |            |
   共享内存(/dev/shm)  本地数据库        |            |
   (SDR静态+动态数据)  (sensor.db)       |            |
          |               |              |            |
          v               v              v            v
   +----------------------------------------------------------+
   |                      sensor_instance                      |
   |  (事件引擎：读值比较 -> 门限检查 -> assert/deassert判定)     |
   +----------------------------------------------------------+
          |                    |                    |
          v                    v                    v
   +-----------+      +--------------+     +----------------+
   | sel_sigs  |      | sensor_health|     | entity/global  |
   | (SEL生成) |      | (健康状态更新) |     | _health        |
   +-----+-----+      +--------------+     | (级联聚合)      |
         |                                 +----------------+
         v
   +-----------+
   | sel_mgr   |
   | (持久化 + |
   |  平台发送) |
   +-----------+

读值变更的详细事件流（门限传感器）：

   属性变更通知 (property_changed)
         |
         v
   [ReadingStatus 变更] ---> update_sensor_reading_status()
         |                        |
         |                  SCAN_NORMAL 时触发补偿读值
         v                        v
   [Reading 变更] -------> update_sensor_reading()
         |
         v
   exec_queue (临界区保护)
         |
         v
   遍历 event_handlers (按 AssertMask/DeassertMask 注册)
         |
    +----+----+
    |         |
   assert   deassert
   检查      检查
    |         |
    v         v
   process_threshold_event()
    |         |
    v         v
   process_event()
    |         |
    +----+----+
         |
         v
   update_all()
    |         |         |
    v         v         v
   SEL列表    Assert    传感器
   更新       State     健康更新
             更新        -> entity_health
                         -> global_health
    |
    v
   sel_sigs.post:emit()
    |
    v
   sel_mgr:post_sel_msg()
    |              |
    v              v
  平台事件发送    add_sys_sel()
                 |
                 v
              持久化到 sensor.db
              + 共享内存同步
```

## 5. 依赖关系

```
← bit
← cjson
← dbus.core
← entity.entity_instance
← entity.entity_management
← ffi
← global.global_management
← ipmi
← ipmi.enums
← ipmi.types
← mc.bitstring
← mc.class
← mc.class_mgnt
← mc.context
← mc.logging
← mc.mc_admin
← mc.mdb.micro_component.config_manage
← mc.mdb.micro_component.debug
← mc.mdb.micro_component.reboot
← mc.mdb.object_manage
```

**下游消费者**：

| 消费者 | 消费方式 | 说明 |
|--------|----------|------|
| sensor_mgmt | MDB/D-Bus 接口 + 共享内存 | 通过 Sensors 接口查询传感器列表，通过共享内存读取传感器实时数据，下发传感器状态/门限配置 |
| devmon | MDB 对象属性写入 | 向 ThresholdSensor.Reading / DiscreteSensor.EventDir 等属性写入采集值，触发传感器事件引擎运转 |
| scanner | MDB 对象属性写入 | 同 devmon，通过属性写入方式更新传感器 Reading/ReadingStatus 值 |
| ipmi_provider | 共享内存 + IPMI 命令回调 | 通过共享内存获取 SDR/SEL 数据响应 IPMI 命令，部分 IPMI 命令直接注册在 sensor 组件内处理 |
| web / redfish | MDB/D-Bus 接口 | 通过 Sensors 接口查询传感器列表和 SEL 事件，显示传感器健康状态 |
| fru | MDB 事件订阅 | sensor 订阅 FRU 添加/移除事件，自动注册/注销 FRU SDR 记录 |
| event_mgmt | MDB 事件接口 | sensor 上报 SEL 事件到事件管理系统（精细化告警） |
| config_manage | 导入导出回调 | 通过 on_import/on_export/on_backup 接口参与配置的导入导出和恢复出厂设置 |

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| ThresholdSensor.OwnerId | 32 | U8 | 传感器归属标识，默认32（归属于BMC），来自于IPMI规范，具体可以参考规范 43.1 |
| ThresholdSensor.Initialization | 0 | U8 | 传感器初始化选项，来自于IPMI规范，具体可以参考规范 43.1 |
| ThresholdSensor.ReadingType | 0 | U8 | 传感器读值类型，来自于IPMI规范，具体可以参考规范 42.1 |
| ThresholdSensor.AssertMask | 0 | U16 | 传感器事件发生掩码，来自于IPMI规范，具体可以参考规范 43.1 |
| ThresholdSensor.DeassertMask | 0 | U16 | 传感器事件恢复掩码，来自于IPMI规范，具体可以参考规范 43.1 |
| ThresholdSensor.Unit | 0 | U8 | 传感器的表征单位，可以表征比率，修饰，百分比，具体参考 IPMI 规范 43.1 |
| ThresholdSensor.BaseUnit | 0 | U8 | 传感器基准单位，来自于IPMI规范，具体可以参考规范 43.17 |
| ThresholdSensor.ModifierUnit | 0 | U8 | 传感器单位描述符，默认0，来自于IPMI规范，具体可以参考规范 43.1 |
| ThresholdSensor.Linearization | 0 | U8 | 传感器线性计算方程，来自于IPMI规范，具体可以参考规范 43.1 |
| ThresholdSensor.M | 0 | U8 | 传感器M计算表达式低8bit，来自于IPMI规范，具体可以参考规范 36.3 |
| DiscreteSensor.Initialization | 0 | U8 | 传感器初始化选项，来自于IPMI规范，具体可以参考规范 43.1 |
| DiscreteSensor.SensorType | 0 | U8 | 传感器类型，来自于IPMI规范，具体可以参考规范 42.2 |
| DiscreteSensor.ReadingType | 0 | U8 | 传感器读值类型，来自于IPMI规范，具体可以参考规范 42.1 |
| DiscreteSensor.AssertMask | 0 | U16 | 传感器事件发生掩码，来自于IPMI规范，具体可以参考规范 43.1 |
| DiscreteSensor.DeassertMask | 0 | U16 | 传感器事件恢复掩码，来自于IPMI规范，具体可以参考规范 43.1 |
| DiscreteSensor.DiscreteMask | 0 | U16 | 传感器可以返回的离散值，具体参考 IPMI 规范 43.2 |
| DiscreteSensor.DiscreteType | 0 | U8 | 传感器离散类型，0：普通离散，1：数字离散，默认值为0，具体参考 IPMI 规范 42.1 |
| DiscreteSensor.Unit | 0 | U8 | 传感器的表征单位，可以表征比率，修饰，百分比，具体参考 IPMI 规范 43.2 |
| DiscreteSensor.BaseUnit | 0 | U8 | 传感器基准单位，来自于IPMI规范，具体可以参考规范 43.17 |
| DiscreteSensor.ModifierUnit | 0 | U8 | 传感器单位描述符，默认0，来自于IPMI规范，具体可以参考规范 43.1 |
| Entity.BelongsToSystem | False | Boolean | 多Host场景表征当前对象是否归属单一系统，默认为公共对象（false），SystemId取0 |
| DiscreteEvent.ListenType | None | U8 | 离散事件监听类型：1 - 独立侦听，IPMI SEL的数据和方向来自于本对象属性； 0 - 组合侦听，IPMI SEL的数据和方向均来自于Property属性 |
| DiscreteEvent.EventData1 | None | U8 | 离散事件产生的数据1，当监听类型是独立侦听时使用，同时用来表征同一类型的离散传感器不同的离散状态方向，具体可以参考IPMI 规范 42.2 |
| DiscreteEvent.EventData2 | None | U8 | 离散事件产生的数据2，当监听类型是独立侦听时使用 |
| DiscreteEvent.EventData3 | None | U8 | 离散事件产生的数据3，当监听类型是独立侦听时使用 |
| DiscreteEvent.Conversion | None | U8 | 离散事件翻转标识，高4bit用来组合侦听时EventData1的掩码，低4bit用来表征是否翻转：1 - 翻转；其他 - 不翻转 |
| DiscreteEvent.InvalidReadingIgnore | None | U8 | 离散事件是否忽略无效值(1:是，0:否) |
| DiscreteEvent.InvalidReading | None | U8 | 离散事件的无效值 |
| DiscreteEvent.Severity | 255 | U8 | 离散事件的事件等级 |
| IpmiSelDesc.SensorType | None | U8 | IPMI SEL事件关联的传感器类型 |
| IpmiSelDesc.ReadingType | None | U8 | IPMI SEL事件关联的传感器读值类型 |
| IpmiSelDesc.AlarmLevel | None | U8 | IPMI SEL 对应事件的等级 |
| IpmiSelDesc.SelDesc | None | String | IPMI SEL事件描述 |
| IpmiSelDesc.SelData1 | 255 | U8 | IPMI SEL事件描述第一个参数 |
| IpmiSelDesc.SelData2 | 255 | U8 | IPMI SEL事件描述第二个参数 |
| IpmiSelDesc.SelData3 | 255 | U8 | IPMI SEL事件描述第三个参数 |
| IpmiSelDesc.ShieldFlag | 0 | U8 | IPMI SEL事件是否屏蔽标识 |
| IpmiSelFilter.SensorType | None | U8 | IPMI SEL事件关联的传感器类型 |
| IpmiSelFilter.ReadingType | None | U8 | IPMI SEL事件关联的传感器读值类型 |
| IpmiSelFilter.FilterMask1 | 65535 | U16 | IPMI SEL事件过滤掩码1，和IPMI SEL Data1相与为非零，则匹配成功 |
| IpmiSelFilter.FilterMask2 | 65535 | U16 | IPMI SEL事件过滤掩码2，和IPMI SEL Data2相与为非零，则匹配成功 |
| IpmiSelFilter.FilterMask3 | 65535 | U16 | IPMI SEL事件过滤掩码3，和IPMI SEL Data3相与为非零，则匹配成功 |
| IpmiSelList.RecordId | None | U16 | IPMI SEL事件记录标识，主键 |
| IpmiSelList.SelType | None | U8 | IPMI SEL事件类型 |
| IpmiSelList.Timestamp | None | U32 | IPMI SEL事件产生时间 |
| IpmiSelList.GenerateId | None | U16 | IPMI SEL事件生成标识 |
| IpmiSelList.SelMsgVersion | None | U8 | IPMI SEL事件消息对应的版本号 |
| IpmiSelList.SensorType | None | U8 | IPMI SEL事件对应消息的传感器类型 |
| IpmiSelList.SensorNumber | None | U8 | IPMI SEL事件对应消息的传感器编号 |
| IpmiSelList.SelEventType | None | U8 | IPMI SEL事件对应的事件类型 |
| IpmiSelList.SelData1 | None | U8 | IPMI SEL事件数据1 |
| IpmiSelList.SelData2 | None | U8 | IPMI SEL事件数据2 |
| IpmiSelListDump.RecordId | None | U16 | IPMI SEL事件记录标识，主键 |
| IpmiSelListDump.SelType | None | U8 | IPMI SEL事件类型 |
| IpmiSelListDump.Timestamp | None | U32 | IPMI SEL事件产生时间 |
| IpmiSelListDump.GenerateId | None | U16 | IPMI SEL事件生成标识 |
| IpmiSelListDump.SelMsgVersion | None | U8 | IPMI SEL事件消息对应的版本号 |
| IpmiSelListDump.SensorType | None | U8 | IPMI SEL事件对应消息的传感器类型 |
| IpmiSelListDump.SensorNumber | None | U8 | IPMI SEL事件对应消息的传感器编号 |
| IpmiSelListDump.SelEventType | None | U8 | IPMI SEL事件对应的事件类型 |
| IpmiSelListDump.SelData1 | None | U8 | IPMI SEL事件数据1 |
| IpmiSelListDump.SelData2 | None | U8 | IPMI SEL事件数据2 |
| SensorSelInfo.CurRecordId | 0 | U16 | 持久化复位之前记录的RecordId |
| SensorSelInfo.QueryMaxCount | 2000 | U16 | SEL 支持 IPMI 查询的最大记录数，默认 2000 |
| SensorSelInfo.AddTimestamp | 4294967295 | U32 | SEL 添加的时间戳，默认 0xFFFFFFFF |
| SensorSelInfo.DelTimestamp | 4294967295 | U32 | SEL 删除的时间戳，默认 0xFFFFFFFF |
| SensorSelInfo.ReceiverAddr | 255 | U8 | 接收sensor事件上报的地址，默认 0xFF |
| SensorSelInfo.Id | 1 | U8 | 持久化数据主键，无实际意义，由于配置数据只有1条，因此采用默认值配置 |
| IpmiPefConfig.Enabled | 1 | U8 | PEF 配置使能 |
| IpmiPefConfig.ActionEnabled | 0 | U8 | PEF Action 使能 |
| IpmiPefConfig.StartupDelayDisabled | 0 | U8 | PEF Startup Delay 禁止 |
| IpmiPefConfig.AlertStartupDelayDisabled | 0 | U8 | SPEF Alert Startup Delay 禁止 |
| IpmiPefConfig.AlertEnabled | 1 | U8 | PEF Alert 使能 |
| IpmiPefConfig.PowerOffEnabled | 1 | U8 | PEF PowerOff 使能 |
| IpmiPefConfig.ResetEnabled | 1 | U8 | PEF Reset 使能 |
| IpmiPefConfig.PowerCycleEnabled | 1 | U8 | PEF PowerCycle 使能 |
| IpmiPefConfig.OEMEnabled | 0 | U8 | PEF OEM 使能 |
| IpmiPefConfig.DiagInterruptEnabled | 0 | U8 | PEF Diagnostic Interrupt 使能 |
| IpmiPefControl.InProgress | 0 | U8 | PEF 配置设置进度 |
| IpmiPefControl.PostponeTimeout | 0 | U8 | PEF 推迟超时时间 |
| IpmiPefControl.StartupDelayTID | 0 | U16 | PEF Startup Delay 时间戳 |
| IpmiPefControl.Action | 0 | U32 | PEF Action |
| IpmiPefControl.UnqueuedEvent | 0 | U16 | PEF 最后一个已经处理的事件标识 |
| IpmiPefControl.LastEventBMC | 0 | U16 | PEF 处理的上一个BMC事件标识 |
| IpmiPefControl.LastEventSMS | 0 | U16 | PEF 处理的上一个SMS事件标识 |
| IpmiPefControl.NextEvent | 0 | U16 | PEF 需要处理的下一个事件标识 |
| IpmiPefControl.Id | 1 | U8 | 持久化数据主键，无实际意义，由于配置数据只有1条，因此采用默认值配置 |
| IpmiPefFilter.Configuration | None | U8 | |
| IpmiPefFilter.Action | None | U8 | |
| IpmiPefFilter.PolicyNumber | None | U8 | |
| IpmiPefFilter.Severity | None | U8 | |
| IpmiPefFilter.GeneratorId1 | None | U8 | |
| IpmiPefFilter.GeneratorId2 | None | U8 | |
| IpmiPefFilter.SensorType | None | U8 | |
| IpmiPefFilter.SensorNumber | None | U8 | |
| IpmiPefFilter.EventTrigger | None | U8 | |
| IpmiPefFilter.OffsetMask | None | U16 | |
| IpmiPefAlertFilter.PolicyNum | None | U8 | |
| IpmiPefAlertFilter.Destination | None | U8 | |
| IpmiPefAlertFilter.AlertString | None | U8 | |
| IpmiPefAlertString.Id | None | U8 | |
| IpmiPefAlertString.FilterNumber | None | U8 | |
| IpmiPefAlertString.StringSet | None | U8 | |
| IpmiPefAlertString.AlertString | None | String | |
| SelMsgList.SensorId | None | String | 事件对应的传感器标识，联合主键 |
| SelMsgList.EventMsgVersion | None | U8 | 事件的版本号 |
| SelMsgList.SensorType | None | U8 | 事件对应的传感器类型 |
| SelMsgList.SensorNumber | None | U8 | 事件对应的传感器编号 |
| SelMsgList.EventType | None | U8 | 事件对应的事件类型 |
| SelMsgList.EventDir | None | U8 | 事件产生的方向 |
| SelMsgList.EventData1 | None | U8 | 事件数据1，联合主键 |
| SelMsgList.EventData2 | None | U8 | 事件数据2，联合主键 |
| SelMsgList.EventData3 | None | U8 | 事件数据3，联合主键 |
| SelMsgList.Level | None | U8 | 事件严重等级 |
| PersistProperty.PerId | None | String | |
| PersistProperty.Key | None | String | |
| PersistProperty.Value | None | String | |
| MCDLSDR.SlaveAddr | 32 | U8 | 管理设备的从地址，默认 0x20 |
| MCDLSDR.Channel | 0 | U8 | 管理设备的通道，低 4bit 有效，默认 0x00 |
| MCDLSDR.PowerStateInitialization | 128 | U8 | 管理设备的上电状态（高 3bit）和全局初始化选项（ 低4bit ），默认 0x80 |
| MCDLSDR.Capabilities | 45 | U8 | 管理设备的属性，默认 0x2D |
| MCDLSDR.EntityId | None | U8 | 管理设备关联的设备实体标识 |
| MCDLSDR.EntityInstance | None | U8 | 管理设备关联的设备实体实例标识 |
| MCDLSDR.DeviceName | None | String | 管理设备的具体名称，最长 16 |
| DEASDR.EntityId | None | U8 | 管理设备的实体标识 |
| DEASDR.EntityInstance | None | U8 | 管理设备的实体实例 |
| DEASDR.Address | 0 | U8 | 管理设备的从地址，如果是相对地址，则直接填写0，默认为0 |
| DEASDR.Channel | 0 | U8 | 管理设备的通道，如果是相对通道，则直接填写0，默认为0 |
| DEASDR.Flags | None | U8 | 管理设备关联的设备标记，bit7的取值：0 - 使用列表的方式关联实体；1 - 使用范围的方式关联实体 |
| DEASDR.Address1 | 0 | U8 | 管理设备关联的第 1 个设备实体标识，如果是相对地址，则直接填写0，默认为0 |
| DEASDR.Channel1 | 0 | U8 | 管理设备关联的第 1 个设备实体通道，如果是相对通道，则直接填写0，默认为0 |
| DEASDR.Entity1Id | None | U8 | 管理设备关联的第 1 个设备实体标识 |
| DEASDR.Entity1Instance | None | U8 | 管理设备关联的第 1 个设备实体实例 |
| DEASDR.Address2 | 0 | U8 | 管理设备关联的第 2 个设备实体标识，如果是相对地址，则直接填写0，默认为0 |
| DEASDR.Channel2 | 0 | U8 | 管理设备关联的第 2 个设备实体通道，如果是相对通道，则直接填写0，默认为0 |
| DEASDR.Entity2Id | None | U8 | 管理设备关联的第 2 个设备实体标识 |
| DEASDR.Entity2Instance | None | U8 | 管理设备关联的第 2 个设备实体实例 |
| BMCEnables.RecvMsgIntrptEnabled | 1 | U8 | BMC 到 Host 侧消息中断使能 |
| BMCEnables.EvtMsgBufFullIntrptEnabled | 1 | U8 | BMC 消息缓冲区充满中断使能 |
| BMCEnables.EvtMsgBufEnabled | 1 | U8 | BMC 消息缓冲区使能 |
| BMCEnables.SELEnabled | 1 | U8 | BMC 记录SEL使能 |
| BMCEnables.OEM0Enabled | 0 | U8 | BMC 自定义厂商0使能 |
| BMCEnables.OEM1Enabled | 0 | U8 | BMC 自定义厂商1使能 |
| BMCEnables.OEM2Enabled | 0 | U8 | BMC 自定义厂商2使能 |
| BootError.Id | 1 | U8 | BIOS 上报事件的持久化主键，无实际意义 |

## 7. 已实现创新点

- **[PATENT:dynamic-sensor-number]** 动态 SensorNumber 分配算法：普通传感器注册时从可配置基数（DynamicSensorNumBase）开始线性扫描空闲编号（1-765），定制化传感器通过配置指定编号后若与已分配的普通传感器冲突，则为被冲突的普通传感器重新分配编号并同步更新共享内存和 SDR。支持 3 个 LUN 的分仓寻址（lun_idx * 0xFF + number），实现编号空间的动态利用。

- **[PATENT:handler-registry]** 按掩码按需注册事件处理器：门限传感器根据配置的 AssertMask/DeassertMask 位域（12 位对应 6 种门限 x 2 方向），在 `register_event_handler()` 中动态注册所需的 assert/deassert 事件处理回调。读值变化时仅遍历已注册的处理器列表，而非轮询所有 12 种事件条件，减少无效判断。

- **[PATENT:hysteresis-debounce]** 迟滞防抖机制：deassert 事件检查时在原门限值基础上叠加迟滞量（PositiveHysteresis/NegativeHysteresis + 1），使恢复门限与触发门限之间形成滞回区间。读值在门限附近抖动时不会反复触发 assert/deassert，有效抑制事件震荡。

- **[PATENT:nonlinear-auto-factor]** 非线性传感器系数自动计算：当 Linearization 字段在 0x70-0x7F（非线性传感器）时，根据原始读值（OriginalReading）按 50% 裕量（170 为基准）动态反算传感器的 M 值和 B 值，并自动更新 M/MT/B/BA/RBExp 等 SDR 字段。M 值范围保证在 [-512, 511]（10 位有符号），B 值在 [-170, 170)，Reading 固定为 170（0xAA）。

- **[PATENT:sel-mode-strategy]** SEL 满后策略模式：通过 `mode_mgr` 表动态切换 `sel_unfull_management` 和 `sel_full_management` 两种策略对象。未满时策略与满后清空策略相同（线性记录），满后滚动模式下需处理循环记录位（RecordId 回绕）和查询时的两段拼接。策略切换时同步更新共享内存中的 mode_type。

- **[PATENT:position-cache]** MDB 对象位置缓存等待机制：由于 MDB 对象注册顺序不可控（Entity 可能在 DiscreteEvent 之后到达，DiscreteEvent 必须在关联的 DiscreteSensor 之后处理），`register()` 将对象按 clz 分类缓存到 `cached_objs` 表中（按 position 分组）。待 `on_add_object_complete` 回调触发时，按 Entity -> Sensor -> DiscreteEvent 的顺序批量处理缓存对象，每 15 个对象后 `skynet.sleep(10)` 让出 CPU，防止注册风暴。

- **[PATENT:sdr-update-owner]** SDR 更新模式互斥控制：通过 `check_update_owner()` 校验更新请求的来源通道（chan_num）、源地址（src_addr）、源 LUN（src_lun）三元组，仅允许进入更新模式的会话执行 SDR 写操作。其他会话的写请求被拒绝（ERR_SDR_IN_UPDATE_MODE），防止并发修改导致 SDR 存储库不一致。

- **[PATENT:entity-scan-link]** Entity 状态驱动传感器扫描：Entity 对象维护在位状态（Presence）和上下电状态（PowerState），传感器注册时通过 `get_entity_status` 查询关联 Entity 的禁用状态决定传感器初始扫描使能。Entity 属性变化时通过 `update_sensor_status` 信号联动更新所有关联传感器的 `disable_scanning_local` 位，实现物理部件状态变化到传感器扫描状态的自动级联。

## 8. 设计局限与改进方向

**当前设计局限**：

1. **SensorNumber 分配算法为线性扫描**：从 `sensor_number_base` 开始逐一遍历查找空闲编号，在传感器数量较多（接近 765 上限）时，每次注册需要扫描大量已分配项。可采用空闲编号链表或位图（bitmap）加速分配。

2. **门限设置范围校验仅做局部一致性检查**：`set_sensor_threshold` 中六个门限的合法性校验是自上而下依次进行的，每个门限仅参照相邻门限和迟滞量计算 min/max。如果中间的 UC 门限被跳过（UCRFlag=0），UNC 的 min 会直接跳到 LNR + 迟滞，逻辑复杂且容易遗漏边界情况。可设计为统一的门限一致性校验矩阵。

3. **非线性传感器系数计算的 Sampling 方式简单**：当前仅使用一次 `OriginalReading` 的值反算 M/B 系数，未对多次采样值做平滑处理（如移动平均）。如果首次采样值处于极值点，会导致系数偏差。可引入多次采样平均或中位数滤波。

4. **共享内存与持久化数据库同步无事务保证**：SEL 记录的持久化写入（sensor.db）和共享内存同步（shm_data_mgmt）是两个独立操作，中途崩溃可能导致两者不一致。可考虑基于 WAL 日志的原子提交机制。

5. **SEL 事件描述查找为两次表扫描**：`get_sel_level_and_desc` 先做精确查找再做模糊查找，每次都遍历 IpmiSelDesc 表，在 SEL 描述条目较多时性能较低。可加 Hash 索引（SensorType+EventType+Offset 为 key）。

6. **组件内大量使用信号（signal）机制进行模块间通信**：sensor_sigs、sel_sigs、entity_sigs、sdr_sigs、global_sigs 共 5 组信号在多个管理器之间形成网状依赖，调试时难以追踪信号发射/接收链。可考虑引入统一的事件总线（EventBus）模式，提高可观测性。

7. **传感器模拟测试仅支持单值设定**：Mock 模式下门限传感器只能写入一个固定读值，离散传感器只能写入一个 16bit 位图。无法模拟读值随时间变化的动态场景（如温度攀升曲线），限制了测试覆盖度。

**建议改进方向**：

1. 引入空闲编号位图（bitmap）加速 SensorNumber 分配，O(1) 查找 + O(1) 释放。
2. 重构门限校验为统一的合法性矩阵计算，覆盖所有 Flag 组合的边界条件。
3. 为非线性传感器系数计算增加滑动窗口平滑，提高系数稳定性。
4. 统一传感器对象注册流程中的 Entity/Sensor/DiscreteEvent 依赖解析，减少位置缓存机制的复杂度。
5. 增强 Mock 能力：支持时间序列读值模拟、场景回放（playback）。
6. 将 SEL 事件描述查找改为预建索引，避免每次事件产生时做全表扫描。
