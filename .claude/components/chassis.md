---
component: chassis
layer: mds_framework
category: business
deps: [chassis.client, chassis.ipmi.ipmi, chassis.ipmi.ipmi_message, chassis.service, cjson, common_tools.common_utils, common_tools.table_tool, config_mgmt.business_config, config_mgmt.server, def.chassis_def]
consumed_by: [kepler, manufacture_chassis_app, events, sensors, session, bmcweb]
primary_lang: [lua]
---

# chassis -- openUBMC 机框管理核心组件

## 1. 职责概述

chassis 组件是 openUBMC 的机框（Chassis）管理核心，运行于 MDS 框架层，以 Lua 实现。组件统一管理以下业务域：

- **机框状态监控**：机框入侵检测（开箱/关箱事件）、UID 按钮按压监控与长按事件上报、机框类型识别（机架/刀片/交换/CMC 等）
- **LED 指示灯控制**：UID 灯识别（Identify）、健康灯策略驱动、LED 灯测试（Lamp Test）、远程登录触发 UID 闪烁、BMC 复位 UID 闪烁
- **设备数量动态统计**：通过连接器（Connector）和资源树对象双重统计 CPU/NPU/Memory/PSU/Fan/Disk 等设备的最大支持数，支持设备热插拔动态更新
- **超级节点标签（SuperPod Label）管理**：管理 SuperPod ID、ServerIndex、SuperPodSize、SuperPodEnabled 等属性，支持 CRC16 完整性校验，提供 IPMI 读写命令
- **NCSI 设备能力配置**：管理 NCSI 设备能力对象，处理 IPMI GetDeviceCapabilities / SetDeviceCapabilities 命令
- **机框外壳（Enclosure）信息同步**：刀片节点从 SMM（机框管理模块）通过 IPMI 同步机柜序列号和半框序列号到 D-Bus
- **IPMI 标准命令处理**：GetChassisCapabilities、SetChassisCapabilities、ChassisIdentify、GetPowerCmd、GetChassisHeight、SetFruLedState、GetLedColorCapabilities、GetShelfInfo、SetPanelButtonEnabled 等
- **指标采集**：提供 Chassis 分类信息、标识信息和温度指标数据供 Redfish MetricReport 使用
- **平滑重启支持**：实现 reboot prepare/action/cancel 三阶段回调
- **节点 ID 识别**：通过 ADC 电压映射计算节点 ID，用于 SuperPod 物理位置识别

组件启动入口为 `main.lua`，基于 skynet 框架注册为 `chassis` 服务，通过 `chassis_app` 初始化所有子服务并注册 IPMI 命令回调。

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| Policy | 提供 | MDB/D-Bus | LedPolicy 资源接口 |
| SystemHealth | 提供 | MDB/D-Bus | LedPolicy 资源接口 |
| Led | 提供 | MDB/D-Bus | Led 资源接口 |
| Dimension | 提供 | MDB/D-Bus | Dimension 资源接口 |
| Chassis | 提供 | MDB/D-Bus | Chassis 资源接口 |
| Metric | 提供 | MDB/D-Bus | Chassis 资源接口 |
| ChassisCapabilities | 提供 | MDB/D-Bus | Chassis 资源接口 |
| Manufacture | 提供 | MDB/D-Bus | DftChassisCover 资源接口 |
| NCSICapabilities | 提供 | MDB/D-Bus | NCSICapabilities 资源接口 |
| Manufacture | 提供 | MDB/D-Bus | DftPysicalLed 资源接口 |
| Manufacture | 提供 | MDB/D-Bus | DftUidButton 资源接口 |
| Manufacture | 提供 | MDB/D-Bus | DftLedIntelligence 资源接口 |
| Manufacture | 提供 | MDB/D-Bus | DftLedTube 资源接口 |
| Manufacture | 提供 | MDB/D-Bus | DftLedTubeIntelligence 资源接口 |
| SuperPodLabel | 提供 | MDB/D-Bus | SuperPodLabel 资源接口 |
| Manufacture | 提供 | MDB/D-Bus | DftButtonTest 资源接口 |
| Enclosure | 提供 | MDB/D-Bus | Enclosure 资源接口 |
| chassis_app | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/chassis_app.lua |
| chassis_manager | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/chassis_object.lua |
| chassis_service | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/chassis_service.lua |
| singleton(enclosure_service) | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/enclosure_service.lua |
| factory | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/factory.lua |
| c_led_i2c | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/led_i2c_object.lua |
| c_led_i2c_service | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/led_i2c_service.lua |
| led_object | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/led_object.lua |
| singleton(led_policy_service) | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/led_policy_service.lua |
| singleton(led_service) | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/led_service.lua |
| led_tube_object | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/led_tube_object.lua |
| led_tube_service | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/led_tube_service.lua |
| singleton(metric_collect) | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/metric_collect.lua |
| ncsi_capabilities_object | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/ncsi_capabilities_object.lua |
| ncsi_capabilities_service | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/ncsi_capabilities_service.lua |
| singleton(node_id_identify) | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/node_id_identify.lua |
| singleton(c_super_pod_label_collection) | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/super_pod_label_collection.lua |
| c_super_pod_label | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/super_pod_label_object.lua |
| common | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/common_tools/common_utils.lua |
| tool | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/common_tools/table_tool.lua |
| business_config | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/config_mgmt/business_config.lua |
| server | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/config_mgmt/server.lua |
| chassis_def | 导出 | Lua Module | 见 E:/openUBMC2/chassis/src/lualib/def/chassis_def.lua |

## 3. 内部模块

E:\openUBMC2\chassis\src\lualib\
    ├── chassis_app.lua  # [lua] 组件启动入口与总调度器
    ├── chassis_object.lua  # [lua] Chassis MDB 对象封装
    ├── chassis_service.lua  # [lua] 机框核心业务逻辑
    ├── enclosure_service.lua  # [lua] 机框外壳信息管理
    ├── factory.lua  # [lua] 全局服务注册表
    ├── led_i2c_object.lua  # [lua] I2C LED 对象封装
    ├── led_i2c_service.lua  # [lua] I2C LED 服务管理
    ├── led_object.lua  # [lua] LED MDB 对象封装
    ├── led_policy_service.lua  # [lua] LED 策略引擎
    ├── led_service.lua  # [lua] LED 核心服务
    ├── led_tube_object.lua  # [lua] LED 数码管对象封装
    ├── led_tube_service.lua  # [lua] LED 数码管服务
    ├── metric_collect.lua  # [lua] Chassis 指标采集服务
    ├── ncsi_capabilities_object.lua  # [lua] NCSI 设备能力对象封装
    ├── ncsi_capabilities_service.lua  # [lua] NCSI 设备能力服务
    ├── node_id_identify.lua  # [lua] 节点 ID 识别服务
    ├── super_pod_label_collection.lua  # [lua] SuperPod 标签集合管理
    └── super_pod_label_object.lua  # [lua] SuperPod 标签对象封装

E:\openUBMC2\chassis\src\lualib\common_tools\
    ├── common_utils.lua  # [lua] 通用工具函数
    └── table_tool.lua  # [lua] 表工具函数

E:\openUBMC2\chassis\src\lualib\config_mgmt\
    ├── business_config.lua  # [lua] 业务配置导入导出
    └── server.lua  # [lua] 配置服务端注册

E:\openUBMC2\chassis\src\lualib\def\
    └── chassis_def.lua  # [lua] 常量定义（LED颜色、机框类型、入侵代码等）

E:\openUBMC2\chassis\src\service\
    └── main.lua  # [lua] 进程入口


### chassis_app.lua
- `chassis_app:on_add_object(class_name, object, position)` :37
- `chassis_app:on_delete_object(class_name, object, position)` :69
- `chassis_app:ctor()` :81
- `chassis_app:check_dependencies()` :97
- `chassis_app:register_capabilities_ipmi()` :103
- `chassis_app:register_ipmi()` :118
- `chassis_app:on_dump(ctx, path)` :167
- `chassis_app:init()` :171
- `chassis_app:listen_hwdiscovery()` :194
- `chassis_app:init_update_intrusion_status()` :231
- `chassis_app:register_rpc_methods()` :243
- `chassis_app:on_add_dft_object(class_name, object, position)` :277
- `chassis_app:SetUIDLedIdentify(obj, ctx, State, Interval)` :294
- `chassis_app:on_reboot_prepare()` :298
- `chassis_app:on_reboot_cancel()` :302
- **设计意图**：组件启动入口与总调度器，继承自 `chassis.service` 自动生成的基类。ctor 中初始化所有子服务（led_service、chassis_service、led_policy_service、ncsi_capabilities_service、led_tube_service、node_id_identify、metric_collect 等）并注册到 factory 全局表；init 中检查依赖、监听硬件自发现事件、注册 IPMI 命令和平滑重启回调；on_add_object 作为硬件对象分发中心，按 class_name 将发现的 MDB 对象路由到对应子服务。

### chassis_object.lua
- `chassis_manager.new_for_csr(obj, position)` :28
- `chassis_manager:get_intrusion_ac_on()` :33
- `chassis_manager:get_intrusion_ac_off()` :37
- `chassis_manager:get_intrusion_ac_on_clear()` :41
- `chassis_manager:get_intrusion_ac_off_clear()` :45
- `chassis_manager:set_intrusion_ac_on_clear(intrusion_clear_code)` :49
- `chassis_manager:set_intrusion_ac_off_clear(intrusion_clear_code)` :53
- `chassis_manager:get_cover_status()` :57
- `chassis_manager:get_intrusion_flag()` :61
- `chassis_manager:set_intrusion_flag(intrusion_flag_code)` :65
- `chassis_manager:get_last_intrusion_ac_on()` :71
- `chassis_manager:set_last_intrusion_ac_on(intrusion_ac_on_code)` :75
- `chassis_manager:set_prop(prop_name, value)` :79
- `chassis_manager:get_prop(prop_name)` :83
- `chassis_manager:get_device_max_count(device_name)` :87
- **设计意图**：Chassis MDB 对象的高层封装（Wrapper），将 MDB 原生对象包装为 `chassis_manager`。提供入侵检测状态的类型化读写方法（AC上电/下电开箱、关箱清除）、设备数量统计（Connector 连接器数量与资源树对象数量取最大值）、Location 属性变更校验与操作日志记录。`property_change()` 注册 `property_before_change` 回调以实现 Location 写入前的字节校验和 trim 处理。

### chassis_service.lua
- `chassis_service.new(bus, led_service, db)` :42
- `chassis_service:init()` :56
- `chassis_service:add_object(obj, position)` :103
- `chassis_service:on_delete_object(position)` :112
- `chassis_service:on_add_object_complete(position)` :120
- `chassis_service:update_intrusion_status()` :130
- `chassis_service:uid_button_monitor()` :178
- `chassis_service:set_uid_button()` :193
- `chassis_service:add_event(param)` :218
- `chassis_service:retry_add_event(param)` :237
- `chassis_service:long_press_uid_check_task()` :248
- `chassis_service:dft_test_uid()` :277
- `chassis_service:led_reverse()` :287
- `chassis_service:get_chassis_obj()` :310
- `chassis_service:update_device_info(device_name, device_path, device_interface)` :316
- **设计意图**：机框核心业务逻辑模块。管理 Chassis 对象集合（支持多 Chassis，当前仅使用 chassis_collection[1]），处理四大核心功能：(1) 入侵状态更新 -- 周期性（6s）扫描 IntrusionACOn/IntrusionACOff/CoverStatus 寄存器，判定开箱/关箱事件并设置 IntrusionFlag；(2) UID 按钮监控 -- 通过 signal 机制监听 UidButtonScanner 变化，触发 `led_reverse()` 翻转 UID 灯状态，含防抖处理（400ms/5s 双重周期）；(3) 设备数量动态统计 -- 通过 D-Bus match 监听 Connector 和设备对象的增删，结合连接器数量和资源树对象数量计算最大支持数，延迟 30s 启动以等待系统稳定；(4) IPMI 命令处理 -- 实现 GetChassisCapabilities、SetChassisCapabilities、GetPowerCmd、GetChassisHeight、SetPanelButtonEnabled 等标准命令。

### enclosure_service.lua
- `enclosure_service:ctor(bus)` :24
- `enclosure_service:update_data_from_smm()` :29
- `enclosure_service:update_chassis_sn_from_mm()` :57
- `enclosure_service:update_chassis_ext_sn_from_mm()` :84
- `enclosure_service:update_smm_data_to_dbus()` :120
- `enclosure_service:find_shelf_info_by_type(shelf_info_type)` :127
- `enclosure_service:ipmi_get_shelf_info(req, ctx)` :143
- `enclosure_service:check_chassis()` :169
- **设计意图**：机框外壳（Enclosure）信息管理，仅刀片计算节点（ChassisType == 2）启用。通过 IPMI 向 SMM 发送 `read_elabe_req` 请求，分别读取机柜序列号（CabinetSerialNumber，area=0x02 field=0x03）和半框扩展序列号（EnclosureSerialNumber，area=0x05 遍历 field 1-10），写入 D-Bus Enclosure 对象属性。启动时通过 `update_data_from_smm()` 异步同步，最多重试 10 次（间隔 10s）。处理 IPMI GetShelfInfo 命令的分段读取。

### factory.lua
- `factory:register(key, value)` :14
- **设计意图**：全局服务注册表（Service Locator 模式），提供简单的 key-value 注册机制。chassis_app:ctor() 中将 `chassis_service` 和 `led_service` 注册到 factory，其他模块通过 `factory.chassis_service` / `factory.led_service` 直接访问服务实例，避免了构造函数传参的复杂依赖链。代价是引入了全局可变状态和隐式耦合。

### led_i2c_object.lua
- `c_led_i2c:blink_scan()` :22
- `c_led_i2c:set_state(state, on_time, off_time)` :42
- `c_led_i2c:init()` :65
- `c_led_i2c:ctor(mds_obj, position)` :72
- **设计意图**：I2C 总线 LED 对象封装，提供底层 I2C LED 的闪烁扫描（blink_scan）和状态设置（set_state）能力，直接操作 I2C 寄存器控制 LED 的亮灭与闪烁时长。

### led_i2c_service.lua
- `c_led_i2c_service:add_object(mds_obj, position)` :19
- `c_led_i2c_service:delete_object(mds_obj, position)` :24
- `c_led_i2c_service:task_i2c_led()` :28
- `c_led_i2c_service:init()` :45
- `c_led_i2c_service:ctor()` :49
- **设计意图**：I2C LED 服务管理，负责 I2C LED 对象的增删（add_object/delete_object）和周期性扫描任务（task_i2c_led）。与 led_service 互补，led_service 管理逻辑层 LED 状态，led_i2c_service 管理物理 I2C LED 的底层驱动操作。

### led_object.lua
- `led_object.new_for_csr(obj)` :20
- `led_object:get_led_state()` :25
- `led_object:get_led_ctrl_value()` :30
- `led_object:set_capability(used_color)` :35
- `led_object:update_uid_state(state, control_right)` :41
- `led_object:update_led_info(state, control_right)` :55
- `led_object:get_onoffduration_by_state(state)` :89
- **设计意图**：LED MDB 对象的高层封装。核心方法是 `update_led_info(state, control_right)`，根据 LED 控制模式（LCS/OS/LampTest/Startup）和当前控制权限（control_right）判断是否允许更新 LED 状态，计算对应的 OnDuration/OffDuration/CtrlValue 并写入硬件寄存器。`get_onoffduration_by_state(state)` 将逻辑状态（LED_ON/LED_OFF/LED_BLINK）映射为实际的闪烁时长参数。

### led_policy_service.lua
- `led_policy_service.new()` :41
- `led_policy_service:execute_with_prop_change(type, values)` :83
- `led_policy_service:start_system_health_listenning()` :105
- `led_policy_service:execute_once_strategy()` :116
- `led_policy_service:led_health_task()` :151
- `led_policy_service:check_session_type(value)` :164
- `led_policy_service:xxx_call(sender, path, props)` :173
- `led_policy_service:register_lister_session_to_flash_uid()` :176
- `led_policy_service:add_object(object)` :200
- **设计意图**：LED 亮灯策略引擎，是健康灯自动控制的核心。双重监听机制：(1) 监听 Events 和 Sensors 对象的 Health 属性变化，当 SeverityReferenceSource 指定的优先源变化时触发策略执行；(2) 监听 LedPolicy 对象本身的属性变化（如 SeverityReferenceSource 切换），重新执行策略。策略执行时取 Event 和 Sensor 健康状态的最高严重等级（Normal/Minor/Major/Critical），按 LedPolicy 配置映射为 LED 颜色和闪烁模式。额外支持远程登录触发 UID 闪烁：监听 Session D-Bus 对象的增删，检测 GUI/CLI/KVM 类型会话数量变化，自动开关 UID 灯闪烁。

### led_service.lua
- `led_service.new(bus)` :49
- `led_service:add_object(obj)` :62
- `led_service:get_led_obj()` :75
- `led_service:record_led_info(fp)` :79
- `led_service:led_dump(ctx, path)` :117
- `led_service:ipmi_get_led_color_capabilities(req, ctx)` :138
- `led_service:update_uidled_by_remote_login(state)` :154
- `led_service:set_uid_led_identify(obj, ctx, state, interval)` :169
- `led_service:set_led(state)` :218
- `led_service:get_hard_reset(db)` :226
- `led_service:wait_hw_finish()` :243
- `led_service:led_start_up_test(db)` :252
- `led_service:recover_led_state(led_ctrl_value)` :287
- `led_service:flash_by_times(times)` :299
- `led_service:bmc_reset_uid_flash(db)` :310
- **设计意图**：LED 核心服务，管理 UID 灯（Id=4）和健康灯（Id=2）两个逻辑 LED 对象。核心功能：(1) UID 识别 -- set_uid_led_identify 处理点亮/关闭/闪烁三种模式和倒计时自动关闭（start_countdown）；(2) LED 灯测试 -- led_start_up_test 在 BMC 硬复位时对 UID 灯执行 10 次亮灭循环；(3) BMC 复位 UID 闪烁 -- bmc_reset_uid_flash 通过 ChassisTable.BmcHardResetFlag/ProcessRestartFlag 区分复位类型，硬复位时 UID 闪烁 3 次；(4) IPMI 命令 -- ipmi_chassis_identify 处理 ChassisIdentify 命令（支持无参默认15s闪烁/1字节时长/2字节强制点亮），ipmi_set_fru_led_state 处理 SetFruLedState 命令（支持单灯和全灯 LCS/Override/LampTest 模式）；(5) 健康灯策略驱动 -- set_led_by_sys_health/get_led_policy 根据 LedPolicy 配置驱动健康灯状态。

### led_tube_object.lua
- `led_tube_object:ctor(led_disp_ctrl)` :35
- `led_tube_object:is_support_led_tube()` :40
- `led_tube_object:set_single_tube_value(led_num, show_data)` :45
- `led_tube_object:set_all_tube_value(led_data)` :62
- `led_tube_object:get_display_info()` :89
- **设计意图**：LED 数码管对象封装，支持左/中/右三组数码管的单个或全部显示数据设置。通过硬件寄存器控制数码管的段码显示，提供 `get_display_info()` 读取当前显示的字符信息。

### led_tube_service.lua
- `led_tube_service:ctor(bus)` :21
- `led_tube_service:led_tube_dft_self_test()` :53
- `led_tube_service:get_latest_alarm_list()` :126
- `led_tube_service:refresh_display_list()` :148
- `led_tube_service:led_tube_scan_task()` :176
- `led_tube_service:add_object_complete(position)` :207
- `led_tube_service:add_object(obj, position)` :216
- **设计意图**：LED 数码管服务。管理数码管对象的增删和完成回调。核心功能：(1) led_tube_scan_task 周期性扫描显示列表并刷新数码管；(2) get_latest_alarm_list 获取最新告警列表用于数码管显示；(3) led_tube_dft_self_test 出厂自检测试，遍历所有数码管段码。

### metric_collect.lua
- `metric_collect:ctor(bus)` :28
- `metric_collect:get_chassis_data_collection_items(obj)` :47
- `metric_collect:get_chassis_data_collection_data(obj, metric_name)` :135
- **设计意图**：Chassis 指标采集服务。`get_chassis_data_collection_items` 返回 Chassis 的分类信息（SystemName/ChassisId）、标识信息（Location/SerialNumber/MfgDate）和支持的指标名称列表（inlet_temp/outlet_temp）。`get_chassis_data_collection_data` 按指标名称从 ThresholdSensor 对象读取温度读数，供 Redfish MetricReport 使用。

### ncsi_capabilities_object.lua
- `ncsi_capabilities_object.new_for_csr(obj)` :18
- `ncsi_capabilities_object:get_prop_by_id(id)` :22
- **设计意图**：NCSI 设备能力对象封装，包装 MDB NCSICapabilities 对象，提供按设备 ID（DEVICEID_MAP 映射）查询对应属性值的能力。

### ncsi_capabilities_service.lua
- `ncsi_capabilities_service.new()` :23
- `ncsi_capabilities_service:add_object(obj)` :27
- `ncsi_capabilities_service:get_prop_by_id(device_id)` :32
- `ncsi_capabilities_service:construct_devices_rsp(devices)` :63
- `ncsi_capabilities_service:construct_all_device_info()` :81
- `ncsi_capabilities_service:GetDeviceCapabilities(req, ctx)` :96
- `ncsi_capabilities_service:SetDeviceCapabilities(req, ctx)` :133
- **设计意图**：NCSI 设备能力管理服务。管理 NCSICapabilities 对象集合，构造所有 NCSI 设备的完整能力信息（construct_all_device_info），处理 IPMI GetDeviceCapabilities（按 DeviceSelector 查询单设备或全部设备能力）和 SetDeviceCapabilities（按 DeviceSelector 设置设备能力参数）命令。

### node_id_identify.lua
- `node_id_identify:configuration_new(node_id, low, high)` :40
- `node_id_identify:parse_and_init_thresholdconfig(threshold_config)` :48
- `node_id_identify:get_M2transfercard_slot()` :54
- `node_id_identify:prepare_get_voltage(obj)` :66
- `node_id_identify:high_low_byte_conversion(voltage)` :84
- `node_id_identify:get_nodeid_by_adc_voltage(threshold_config, adc_voltage)` :91
- `node_id_identify:transfer_nodeid_by_mapping(obj)` :104
- `node_id_identify:update_superpod_label_index()` :117
- `node_id_identify:generate_event(state, card_slot, adc_slot, abnormalmode)` :126
- `node_id_identify:generate_not_equal_event_msg(nodeids)` :152
- `node_id_identify:clear_all_adc_event()` :165
- `node_id_identify:clear_other_adc_event(adc_point, adc_point_not_equal, abnormalmode)` :175
- `node_id_identify:deal_with_short_or_invalid_abnormal(node_ids, adc_point_not_equal)` :196
- `node_id_identify:deal_with_normal_node(final_id)` :221
- `node_id_identify:deal_with_disconnct_or_unequal_abnormal(node_ids, final_id, slot_not_present, adc_point_not_equal)` :227
- **设计意图**：节点 ID 识别服务，用于 SuperPod 物理节点位置识别。核心流程：通过 ADC 器件读取电压值 → 根据 ThresholdConfig 阈值表映射为节点 ID → 结合 M2 转接卡槽位映射转换为实际节点 ID → 更新 SuperPod 标签索引。额外处理 ADC 异常场景（短路/无效值/未连接/不匹配），生成对应事件并清除关联 ADC 事件。

### super_pod_label_collection.lua
- `c_super_pod_label_collection:ctor()` :29
- `c_super_pod_label_collection:SetSuperPodId(ctx, SuperPodId)` :32
- `c_super_pod_label_collection:SetServerIndex(ctx, ServerIndex)` :47
- `c_super_pod_label_collection:SetSuperPodSize(ctx, SuperPodSize)` :62
- `c_super_pod_label_collection:SetSuperPodEnabled(ctx, SuperPodEnabled)` :78
- `c_super_pod_label_collection:RestoreDefaults(ctx)` :94
- `c_super_pod_label_collection:SetSuperPodLabel(ctx, policy, superpod_labels)` :109
- `c_super_pod_label_collection:ipmi_get_superpod_label_info(req, ctx)` :119
- `c_super_pod_label_collection:ipmi_set_superpod_label_info(req, ctx)` :138
- `c_super_pod_label_collection:ipmi_set_super_pod_id(req, ctx)` :170
- `c_super_pod_label_collection:ipmi_set_server_index(req, ctx)` :191
- `c_super_pod_label_collection:ipmi_set_super_pod_size(req, ctx)` :212
- `c_super_pod_label_collection:ipmi_set_super_pod_enabled(req, ctx)` :233
- `c_super_pod_label_collection:ipmi_get_super_pod_enabled(req, ctx)` :275
- `c_super_pod_label_collection:set_log(ctx, rsp, errorcode)` :309
- **设计意图**：SuperPod 标签集合管理服务（单例）。处理 SuperPod 标签的所有 IPMI 设置/查询命令，包括 SetSuperPodId（写入硬件 SuperPodIdAcc 寄存器）、SetServerIndex（写入 ServerIndexAcc 寄存器）、SetSuperPodSize（写入 SuperPodSizeAcc 寄存器）、SetSuperPodEnabled、RestoreDefaults（恢复默认值 4294967295/65535/384）。SetSuperPodLabel 支持按策略写入完整的标签数据。所有写操作包含操作日志记录（set_log）。

### super_pod_label_object.lua
- `c_super_pod_label:ctor()` :34
- `c_super_pod_label:init_super_pod_label()` :55
- `c_super_pod_label:init()` :71
- `c_super_pod_label:cal_crc16(superpod_labels)` :88
- `c_super_pod_label:update_super_pod_id(super_pod_id)` :110
- `c_super_pod_label:update_server_index(server_index)` :136
- `c_super_pod_label:update_super_pod_size(super_pod_size)` :162
- `c_super_pod_label:update_super_pod_enabled(super_pod_enabled)` :188
- `c_super_pod_label:restore_defaults()` :201
- `c_super_pod_label:set_superPod_label(policy, superpod_labels)` :259
- **设计意图**：SuperPod 标签对象封装。管理 SuperPod ID、ServerIndex、SuperPodSize、SuperPodEnabled 等属性的读写，并在写入后自动计算 CRC16 校验值（cal_crc16，对 CrcCalcParams 配置的属性列表计算）。init_super_pod_label 在启动时从持久化存储恢复标签数据。restore_defaults 将所有标签属性恢复到默认值。

### main.lua
- `CMD.exit()` :40
- **设计意图**：chassis 组件的进程入口。基于 skynet 框架注册为 `chassis` 服务，初始化 chassis_app 并通过 pcall 可选加载 `manufacture_chassis_app` 扩展（制造场景下的额外功能）。通过 skynet.dispatch 分发 lua 类型消息到 CMD 表处理（当前仅实现 exit 命令）。

### common_utils.lua
- `common.validate_byte(field, str)` :16
- `common.trim(str)` :28
- **设计意图**：通用工具函数模块。提供字节校验（validate_byte，用于 chassis Location 属性写入前的合法性检查）和字符串 trim 处理（去除首尾空格，用于 Location 值的规范化）。

### table_tool.lua
- `tool.get_nums(ta)` :15
- **设计意图**：表工具函数模块。提供表元素数量统计（get_nums），用于遍历 LED_COLOR_STR 等枚举表时获取有效元素个数。

### business_config.lua
- `business_config:on_import(ctx, business_data)` :120
- `business_config:on_export(ctx)` :148
- **设计意图**：业务配置导入导出模块。on_import 从 business_data 解析并恢复 chassis 相关的业务配置；on_export 收集当前 chassis 业务配置并序列化输出，用于配置备份和恢复场景。

### server.lua
- `server:init()` :18
- `server:ctor(db, bus, data)` :22
- `server:on_import(ctx, data_str, data_type)` :29
- `server:on_export(ctx, type)` :42
- `server:register()` :47
- **设计意图**：配置管理服务端。对接 config_mgmt 框架，注册 chassis 组件的配置导入导出回调。在 chassis_app:init() 中通过 `config_server.new(self.db, self.bus, self.datas)` 实例化，实现配置的持久化管理。


## 4. 数据流

### 4.1 硬件自发现 -> 对象分发

```
硬件扫描 (HwDiscovery)
  └─> object_manage.on_add_object 回调
       └─> chassis_app:on_add_object(class_name, object, position)
            ├─> class_name == 'LedPolicy'    → led_policy_service:add_object(object)
            ├─> class_name == 'Led'          → led_service:add_object(object)
            ├─> class_name == 'Chassis'      → chassis_service:add_object(object, position)
            ├─> class_name == 'NCSICapabilities' → ncsi_capabilities_service:add_object(object)
            ├─> class_name == 'LedDispControl'   → led_tube_service:add_object(object, position)
            ├─> class_name == 'I2cLed'       → led_i2c_service:add_object(object, position)
            └─> class_name == 'AdcVoltageConfig' → node_id_identify:add_object(object, position)
```

所有对象添加完成后，触发 `on_add_object_complete` 回调：chassis_service 完成设备数量统计初始化、UID 按钮监控启动、入侵检测启动；led_service 执行 BMC 复位 UID 闪烁和 LED 状态恢复。

### 4.2 系统健康 -> LED 策略 -> LED 状态

```
Events/Sensors 属性变化 (Health, MinorCount, MajorCount, CriticalCount)
  └─> led_policy_service:execute_with_prop_change(type, values)
       └─> led_policy_service:execute_once_strategy()
            ├─> get_healteh_status() ─ 取 Event/Sensor 健康等级最大值
            ├─> led_service:get_led_policy() ─ 获取 LedPolicy 颜色/闪烁配置
            ├─> 比对当前 LED 状态与预期状态（状态/颜色/闪烁时长/CtrlValue）
            └─> led_service:set_led_by_sys_health(health_status) ─ 设置健康灯
```

### 4.3 UID 按钮 -> LED 翻转

```
硬件扫描 UidButtonScanner == 1
  └─> chassis_service:set_uid_button()
       ├─> uid_btn_sig:emit(true)
       │    └─> uid_btn_sig 回调:
       │         ├─> chassis_obj:set_prop('UidButtonPressed', 1)
       │         ├─> chassis_service:dft_test_uid() ─ 清除出厂测试状态
       │         └─> chassis_service:led_reverse() ─ 翻转 UID 灯状态
       └─> uid_btn_task 防抖任务:
            ├─> 前50次: 每400ms 清除 UidButtonAccessor/UidButtonPressed
            ├─> 50次后: 每5s 清除
            └─> UidButtonScanner == 0 时停止任务
```

### 4.4 IPMI 命令 -> 业务响应

```
IPMI 请求到达
  └─> chassis_app:register_ipmi_cmd 注册的回调
       ├─> GetChassisCapabilities  → chassis_service:ipmi_get_chassis_capabilities()
       ├─> SetChassisCapabilities  → chassis_service:ipmi_set_chassis_capabilities()
       ├─> ChassisIdentify         → led_service:ipmi_chassis_identify()
       ├─> GetPowerCmd             → chassis_service:ipmi_get_power_status()
       ├─> GetChassisHeight        → chassis_service:ipmi_get_chassis_height()
       ├─> SetFruLedState          → led_service:ipmi_set_fru_led_state()
       ├─> GetLedColorCapabilities → led_service:ipmi_get_led_color_capabilities()
       ├─> GetShelfInfo            → enclosure_service:ipmi_get_shelf_info()
       ├─> SetPanelButtonEnabled   → chassis_service:ipmi_set_panel_button_enabled()
       ├─> GetDeviceCapabilities   → ncsi_capabilities_service:GetDeviceCapabilities()
       ├─> SetDeviceCapabilities   → ncsi_capabilities_service:SetDeviceCapabilities()
       └─> SuperPod 系列命令       → super_pod_label_collection 对应方法
```

### 4.5 RPC 调用流

```
外部 RPC 调用
  └─> chassis_app:register_rpc_methods() 注册的回调
       ├─> ImplLedLedSetState          → led_service:set_uid_led_identify()
       ├─> ImplChassisMetricGetItems   → metric_collect:get_chassis_data_collection_items()
       ├─> ImplChassisMetricGetData    → metric_collect:get_chassis_data_collection_data()
       └─> ImplSuperPodLabel* 系列      → super_pod_label_collection 对应方法
```

### 4.6 设备数量动态统计

```
对象添加完成 / Connector 变化 (D-Bus InterfacesAdded/Removed)
  └─> chassis_service:update_device_max_count(chassis_obj)
       ├─> set_all_device_max_count() ─ 设置默认设备最大数（如 SecurityModule=1）
       ├─> update_connector_info() ─ 统计 Connector 数量
       │    ├─> 遍历 /bmc/kepler/Connector 下所有对象
       │    ├─> 统计各类型连接器数量（connector_map）
       │    ├─> 收集 Slot 信息（slot_map）
       │    └─> 累加子组件连接器（如 PowerConverter→Psu, PsuBoard→Psu）
       ├─> 监听 Connector D-Bus 增删事件 → 重新统计
       ├─> register_device_info() ─ 监听 CPU/NPU/Memory/PSU/Fan/Disk D-Bus 增删
       └─> 取 connector_num 和 device_num 最大值 → set_device_max_count_and_slot()
```

### 4.7 SMM 数据同步（仅刀片节点）

```
chassis_app:init()
  └─> enclosure_service:update_data_from_smm()
       └─> check_chassis() ─ 确认 ChassisType == 2 (刀片)
            └─> update_smm_data_to_dbus() (最多重试10次，间隔10s)
                 ├─> update_chassis_sn_from_mm() ─ IPMI 读取机柜序列号
                 └─> update_chassis_ext_sn_from_mm() ─ IPMI 遍历读取半框序列号
```


## 5. 依赖关系

```
← chassis.client
← chassis.ipmi.ipmi
← chassis.ipmi.ipmi_message
← chassis.service
← cjson
← common_tools.common_utils
← common_tools.table_tool
← config_mgmt.business_config
← config_mgmt.server
← def.chassis_def
← ipmi
← manufacture_chassis_app
← mc.bitstring
← mc.class
← mc.context
← mc.crc16
← mc.initiator
← mc.ipmi
← mc.ipmi.enums
← mc.logging
```

**下游消费者（consumed_by）**：

| 消费者 | 方式 | 说明 |
|--------|------|------|
| kepler | D-Bus 接口 | 通过 bmc.kepler.Chassis、bmc.kepler.Chassis.Led、bmc.kepler.Chassis.Metric 等 D-Bus 接口消费 chassis 提供的资源数据 |
| manufacture_chassis_app | Lua Module (pcall) | 可选扩展模块，通过 pcall require 加载，接收 chassis_app 实例进行制造场景初始化 |
| events | chassis.client RPC | chassis_service 通过 client:GetEventsEventsObject() 获取 Events 对象并调用 AddEvent 上报机框开箱/关箱等事件 |
| sensors | chassis.client RPC | led_policy_service 通过 client:GetSensorsObjects() 读取 Sensors 健康状态作为 LED 策略输入 |
| session | chassis.client RPC | led_policy_service 监听 Session 对象增删，检测 GUI/CLI/KVM 登录以触发 UID 灯闪烁 |
| bmcweb / Redfish | D-Bus 接口 | 通过 Chassis、Led、Metric 等 D-Bus 接口提供 Redfish Chassis/Chassis/Metrics 资源 |

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| LedPolicy.Id | 1 | U8 | LED策略对象ID |
| LedPolicy.UpdateUidStateByRemoteLogin | False | Boolean | 是否启用远程登录时UID闪烁 |
| Led.CtrlValue | None | U8 | LED控制寄存器值 |
| Led.LCSColor | None | U8 | 本地控制模式(LCS)颜色 |
| Led.LCSState | None | U8 | 本地控制模式(LCS)状态 |
| Led.OSColor | None | U8 | 超驰模式(OS)颜色 |
| Led.OSState | None | U8 | 超驰模式(OS)状态 |
| Led.LampTestColor | None | U8 | 灯测模式(LampTest)颜色 |
| Led.LampTestDuration | None | U8 | 灯测模式持续时间 |
| Chassis.IntrusionACOn | None | U8 | AC上电时机框开箱状态(硬件寄存器) |
| Chassis.IntrusionACOff | None | U8 | AC下电时机框开箱状态(硬件寄存器) |
| Chassis.IntrusionACOnClear | None | U8 | AC上电开箱事件清除命令字 |
| Chassis.IntrusionACOffClear | None | U8 | AC下电开箱事件清除命令字 |
| Chassis.CoverStatus | None | U8 | 机箱盖当前状态(硬件寄存器) |
| Chassis.LastIntrusionACOn | 0 | U8 | 上一次AC上电时的开箱状态(用于变更检测) |
| Chassis.UidButtonAccessor | None | U8 | UID按钮访问器(软件写入清除) |
| Chassis.UidButtonScanner | None | U8 | UID按钮扫描器(硬件写入) |
| Chassis.UidButtonLongAccessor | None | U8 | UID长按访问器(软件写入清除) |
| Chassis.UidButtonLongScanner | None | U8 | UID长按扫描器(硬件写入) |
| LedDispControl.LedTubeSupport | False | Boolean | 是否支持LED数码管 |
| LedDispControl.LeftLedTube | 0 | U8 | 左数码管显示值 |
| LedDispControl.MidLedTube | 0 | U8 | 中数码管显示值 |
| LedDispControl.RightLedTube | 0 | U8 | 右数码管显示值 |
| I2cLed.CtrlValue | None | U8 | I2C LED控制值 |
| I2cLed.LedOnValue | None | U8 | I2C LED点亮值 |
| DftPysicalLed.DftEnable | None | U8 | 物理LED出厂测试使能 |
| DftLedIntelligence.DftEnable | None | U8 | 智能LED出厂测试使能 |
| ChassisTable.Id | None | String | Chassis持久化表ID |
| ChassisTable.BmcHardResetFlag | 0 | U8 | BMC硬复位标志(0=硬复位,非0=软复位/进程重启) |
| ChassisTable.ProcessRestartFlag | 0 | U8 | 进程重启标志(0=首次启动,非0=进程重启) |
| SuperPodLabel.Id | 1 | U8 | SuperPod标签对象ID |
| SuperPodLabel.SuperPodIdAcc | None | U32 | 关联硬件SuperPodId寄存器,进行写值 |
| SuperPodLabel.ServerIndexAcc | None | U16 | 关联硬件ServerIndex寄存器,进行写值 |
| SuperPodLabel.SuperPodSizeAcc | None | U16 | 关联硬件SuperPodSize寄存器,进行写值 |
| SuperPodLabel.DefaultSuperPodId | 4294967295 | U32 | SuperPodId默认值 |
| SuperPodLabel.DefaultServerIndex | 65535 | U16 | ServerIndex默认值 |
| SuperPodLabel.DefaultSuperPodSize | 384 | U16 | SuperPodSize默认值 |
| SuperPodLabel.Crc16 | 0 | U16 | 计算ServerIndex、SuperPodSize、SuperPodId crc16值 |
| SuperPodLabel.CrcCalcParams | ['ServerIndex', 'SuperPodSize', 'SuperPodId'] | String[] | 参与计算CRC的属性名称列表 |
| SuperPodLabel.ConfigurationCompletedFlag | None | U16 | 配置完成标志 |
| DftButtonTest.PressEvent | None | U8 | 按钮测试按压事件 |
| DftButtonTest.ExpectedValue | None | U8 | 按钮测试期望值 |
| DftButtonTest.ClearPressEvent | None | U8 | 按钮测试清除事件 |
| AdcVoltageConfig.Voltage | 0 | U32 | 关联Scanner用于接收从ADC器件获取的电压 |
| AdcVoltageConfig.Model | 0 | U16 | 关联ADC器件配置寄存器,用于判断是否进入外部参考源模式 |
| AdcVoltageConfig.ModelConfig | 0 | U16 | 用于表明写入Model的值 |
| AdcVoltageConfig.ChannelReg | 0 | U16 | 关联ADC器件配置寄存器,用于区分读取的是哪一路ADC电压 |
| AdcVoltageConfig.ChannelRegMap | None | U16[] | 用于表明写入ChannelReg的值 |
| AdcVoltageConfig.ThresholdConfig | None | Array | ADC电压转换成节点id的配置 |

## 7. 已实现创新点

1. **基于系统健康等级的 LED 自动策略引擎**：支持 Event 和 Sensor 双源健康状态监听，按 Normal/Minor/Major/Critical 四级严重度自动驱动健康灯颜色（绿/红）和闪烁模式（常亮/慢闪/快闪）。策略配置通过 LedPolicy D-Bus 对象动态可调，支持 SeverityReferenceSource 切换优先参考源。

2. **设备数量动态统计算法**：结合 Connector 连接器实时数量和资源树对象数量，取最大值作为设备最大支持数（DeviceSpecication）。通过 D-Bus match 机制监听设备热插拔，自动触发重新统计，避免了静态配置的维护成本和与实际硬件的偏差。

3. **远程登录触发的 UID 灯自动闪烁**：监听 Session D-Bus 对象的 InterfacesAdded/InterfacesRemoved 信号，检测 GUI/CLI/KVM 类型会话数量的变化，自动触发 UID 灯闪烁以辅助物理定位，无需手动执行 IPMI ChassisIdentify 命令。

4. **BMC 复位类型感知的 UID 灯行为**：通过 ChassisTable 持久化标志位（BmcHardResetFlag / ProcessRestartFlag）区分三种复位场景：AC 上电硬复位（UID 闪烁 3 次通知 BMC 已就绪）、BMC 系统复位（跳过闪烁）、进程重启（跳过闪烁），避免不必要的 LED 操作。

5. **SuperPod 标签 CRC16 完整性校验**：对 ServerIndex、SuperPodSize、SuperPodId 组合计算 CRC16 校验值，每次标签属性写入后自动更新 CRC，支持通过 CrcCalcParams 配置参与计算的属性列表，为配置完整性验证提供硬件级保障。

6. **UID 按钮防抖与长按检测**：实现雙周期防抖策略（前 50 次每 400ms 清除，之后每 5s 清除），当 UidButtonScanner 持续为 0 时自动停止检测任务。额外支持长按事件（UidButtonLongScanner）检测和事件上报。

## 8. 设计局限与改进方向

1. **全局 factory 耦合**：factory.lua 作为全局服务注册表，多个 service 间通过 `factory.chassis_service` / `factory.led_service` 直接访问对方实例（如 chassis_service:ipmi_get_power_status 通过 factory.led_service 获取 UID LED 状态），破坏了模块封装性。建议改为依赖注入或消息总线模式，使各子服务仅依赖接口而非具体实现。

2. **LED 策略硬编码**：led_policy_service 仅支持 Normal/Minor/Major/Critical 四级固定映射，且 get_led_policy 中默认策略（GREEN 常亮 → RED 快闪）硬编码在代码中。建议扩展为策略表驱动模式，支持用户通过 LedPolicy D-Bus 对象自定义任意级数的颜色和闪烁模式配置。

3. **设备数量统计延迟依赖**：chassis_service:update_device_max_count 中存在多处硬编码的 sleep 等待（UPDATE_DEVICE_MAX_CNT_DELAY=30s、200ms、50ms），依赖时间差保证硬件扫描和 D-Bus 对象注册完成。在慢速硬件上可能不足，在快速硬件上则无谓延迟。建议改为事件驱动模式，通过对象完成回调链式触发后续统计。

4. **chassis_service 职责过重**：单文件超 750 行，同时处理入侵检测、UID 按钮、设备数量统计、Connector 监控、IPMI 命令响应等多种职责。建议按功能域拆分为 `intrusion_service`、`device_stat_service`、`connector_monitor_service` 等独立子模块。

5. **机框类型判断分散**：`is_servertype_blade()`、`check_chassis()` 等机框类型判断逻辑散落在 chassis_service 和 enclosure_service 中，缺乏统一的 chassis type 策略模式。在新增机框类型（如 RM=6 机柜管理）时需修改多处代码，建议抽取为 ChassisTypeStrategy。

6. **LED 灯测试与正常业务耦合**：led_start_up_test 在硬复位时执行 10 次 UID 灯亮灭循环，与 wait_hw_finish（5 次 LED_OFF）组合共占用约 35 秒启动时间。建议将 LED 启动测试与正常 LED 业务状态机解耦，允许测试期间正常 LED 操作可中断测试流程。

7. **ADC 节点 ID 识别缺乏重试机制**：node_id_identify 中 ADC 电压读取为一次性操作，若 ADC 器件未就绪则可能获取到无效值。建议增加 ADC 读取的重试机制和超时处理，避免因器件启动时序问题导致节点 ID 识别错误。
