---
component: lsw
layer: mds_framework
category: 网络配置
deps: [alarm.alarm, cjson, domain.debug.debug, domain.debug.monitor, domain.defs, domain.device.switch.chip.external_vlan, domain.device.switch.chip.port, domain.device.switch.chip.switch_chip, domain.device.switch.chip.vlan, domain.device.switch.component, domain.device.switch.phy.phy, domain.device.switch.phy.phy_chip, domain.device.switch.switch, domain.device.switch_mgt, skynet, mc.logging, mc.class, mc.singleton, mc.context, mc.mdb, lsw_drv, lsw.client, glib-2.0]
consumed_by: [外部管理软件(D-Bus/MDB via LanSwitch/LanSwitchMock资源), IPMI工具(via GetPortLinkStatus/GetPortSpeed命令), eth管理组件(via EthConfig/EthernetInterfaces信号), MGMT管理口组件(via MgmtPort/VLANId信号), NetConfig组件(via MasterSmmLinkNetId)]
primary_lang: [lua, c/cpp]
oneliner: 管理计算节点板LAN交换芯片的初始化、双平面VLAN组网、端口状态监控与健康自愈
---

# lsw -- 计算节点板LAN交换芯片管理与双平面网络配置

## 1. 职责概述

lsw 组件负责 openUBMC 计算节点板（HPC/AI节点）上 LAN Switch 交换芯片的全生命周期管理，包括：

- **芯片初始化**：通过 MDIO 总线初始化交换芯片（RTL8367/SF2507）和 PHY 芯片（8211/8521），支持多厂商芯片自适应探测
- **双平面 VLAN 组网**：实现内部双平面 VLAN 隔离，通过内外网 VLAN 划分确保两个平面同时可用，HPC 和 AI 场景归一化
- **外网 VLAN 动态切换**：响应 MGMT 管理口外网通路切换信号和 VLAN ID 变更信号，动态重配置外网 VLAN
- **端口监控**：周期性（500ms）采集端口链路状态、速率、双工模式、自协商、STP状态、报文计数等运行时信息
- **健康自愈**：检测芯片/PHY 异常后自动触发完整重新初始化流程，包含修复计数阈值告警机制
- **告警与事件**：针对 PHY 故障、芯片故障、PHY 下电、交换板下电、网络自愈恢复等场景生成告警事件
- **IPMI 服务**：提供 GetPortLinkStatus、GetPortSpeed 两个 IPMI 命令，供外部查询端口链路状态和速率
- **调试接口**：通过 LanSwitchMock 资源提供寄存器读写、端口信息查询、STP状态设置、MAC地址管理等调试能力

## 2. 对外接口

| 接口名 | 方向 | 协议 | 说明 |
|--------|------|------|------|
| LanSwitch | 提供 | MDB/D-Bus | LanSwitch 资源接口，提供 LswReset（硬/软复位芯片/PHY/全部）和 GetConfigInfo（获取配网状态）方法 |
| LanSwitchMock | 提供 | MDB/D-Bus | LanSwitchMock 资源接口，提供 RegRead/RegWrite（寄存器读写）、GetPortInfo、SetPortEnable、SetPortStpState、GetSwitchErrorCode、SetPortMacAddr、FlushPortAddr、GetVlanInfo 等调试方法 |
| lsw_app | 导出 | Lua Module | 应用主模块，管理初始化流程编排、对象注册回调、RPC 方法注册、IPMI 命令注册和平滑重启回调 |
| Alarm | 导出 | Lua Module | 告警处理模块，定义 5 种告警类型（PHY故障/芯片故障/PHY下电/交换板下电/网络自愈），生成结构化事件 |
| defs | 导出 | Lua Module | 固件定义文件，包含芯片类型枚举、调试功能码、复位类型、设备类型、内外网VLAN映射、告警类型、配网阶段索引等常量 |
| Event | 导出 | Lua Module | 事件基础设施，封装带重试（最多10次）的事件添加调用，用于向事件服务提交告警事件 |
| rpc | 导出 | Lua Module | RPC 方法注册与调用封装，将 MDB 接口方法映射到 debug 模块的驱动操作，统一错误处理 |
| singleton(ipmi_service) | 导出 | Lua Module | IPMI 服务单例，处理 GetPortLinkStatus 和 GetPortSpeed 两个 OEM IPMI 命令 |
| singleton(debug) | 导出 | Lua Module | 驱动函数注册表单例，将 13 种调试操作码（函数码）映射到 lsw_drv C 层函数，自动注入 chipType 参数 |
| singleton(monitor) | 导出 | Lua Module | 配网状态监控单例，记录 20 个配网阶段的成功/失败状态，通过位编码方式定位故障分类 |
| mgt | 导出 | Lua Module | 交换板对象管理器，接收 MDB 对象增删回调，按类型（Switch/Phy/Port/Vlan）分发到对应 switch 实例 |
| component | 导出 | Lua Module | 健康检查基类，提供带重试机制的 healthy_check 模板方法和 is_health 抽象接口 |
| switch | 导出 | Lua Module | 交换板实例控制器，管理单颗芯片及其下属 chip/phy 组件，协调初始化序列和健康监控循环 |
| external_vlan | 导出 | Lua Module | 外网 VLAN 管理模块，监听 SMM 通路切换信号和 VLAN ID 变更信号，动态配置外网 VLAN |
| port | 导出 | Lua Module | 交换端口管理，继承 component 基类，处理端口初始化、隔离配置、风暴抑制、状态采集与健康检查 |
| chip | 导出 | Lua Module | 交换芯片管理，管理 ports/vlan 子对象集合，处理芯片硬复位/软复位/初始化序列、外网VLAN协调、告警逻辑 |
| vlan | 导出 | Lua Module | VLAN 配置管理，将 MDS 配置的 VLAN ID/Member/Untaged 写入芯片寄存器 |
| phy | 导出 | Lua Module | PHY 芯片管理，继承 component 基类，处理 PHY 硬复位、类型识别（RTK/YT）、初始化、健康检测与告警 |
| phy_chip | 导出 | Lua Module | PHY 芯片集合管理器，将多个 PHY 对象聚合并提供统一的初始化、复位、健康检查入口 |

## 3. 内部模块

E:\openUBMC2\lsw\src\luaclib\l_lsw_drv/
    └── lsw_drv.c  # [c/cpp] Lua-C 交互桥接层，导出 27 个 C 函数给 Lua 调用，封装芯片寄存器读写、MDIO 总线操作、端口/VLAN/PHY 初始化、状态采集、OEM 类型探测、MAC 地址管理等底层驱动

E:\openUBMC2\lsw\src\lualib\
    └── lsw_app.lua  # [lua] 应用核心模块，继承自动生成的 lsw.service 基类，负责编排整个 lsw 服务的初始化流程

E:\openUBMC2\lsw\src\lualib\alarm\
    └── alarm.lua  # [lua] 告警发生器，定义 5 种告警消息模板（EventKeyId 格式），根据告警类型生成 MessageArgs 并异步提交事件

E:\openUBMC2\lsw\src\lualib\domain\
    └── defs.lua  # [lua] 领域常量定义，包含芯片类型（RTL8367/SF2507）、调试功能码（13种）、复位类型、设备类型、内外网VLAN映射（ATLAS_VLAN）、告警类型枚举、配网阶段索引（20个阶段）

E:\openUBMC2\lsw\src\lualib\domain\debug\
    ├── debug.lua  # [lua] 驱动操作调度器（单例），将功能码映射为 lsw_drv C 函数调用，所有驱动调用统一经过此处注入当前识别的 chipType
    └── monitor.lua  # [lua] 配网状态监控器（单例），采用位编码方式：config_state_idx 记录当前阶段进度，config_err_code 低8位按故障分类（对象管理/MDIO/SMC/VLAN配置/PHY MDIO/自协商）编码错误来源

E:\openUBMC2\lsw\src\lualib\domain\device\
    └── switch_mgt.lua  # [lua] 对象分发管理器，监听 MDB 的 on_add_object 回调，根据 class_name（LswSwitchInfo/LswPhyInfo/LswPortInfo/LswVlanInfo）将配置对象路由到对应 switch 实例

E:\openUBMC2\lsw\src\lualib\domain\device\switch\
    ├── component.lua  # [lua] 健康检查抽象基类，提供 healthy_check() 模板（最多3次重试，间隔50ms），子类覆盖 is_health() 实现具体逻辑；包含 mock_fault 标志支持故障注入测试
    └── switch.lua  # [lua] 交换板控制器，per-Unit 实例，聚合 chip 和 phy 两个组件（按 component_order 有序），管理初始化序列（bus_init -> update_oem_type -> component_init -> start_monitor），实现 500ms 周期的健康监控循环（update_port_info + healthy_check_and_recover）

E:\openUBMC2\lsw\src\lualib\domain\device\switch\chip\
    ├── external_vlan.lua  # [lua] 外网 VLAN 动态管理器，通过 D-Bus 信号订阅（ActivePortChanged 和 MgmtPortPropertiesChanged）感知外网通路/VLAN ID 变化，维护 SmmMsg 持久化缓存（SMMLinkPath 和 ExternalVlanId），切换 VLAN 时先擦除旧 VLAN 再配置新 VLAN
    ├── port.lua  # [lua] 端口管理，继承 component，管理端口全生命周期：初始化（port_init/port_iso/port_storm）、VLAN 初始化（PVID/AccFrameType）、运行时信息采集（链路状态/速率/双工/错误计数/自协商/STP状态/收发报文计数）、健康检查（端口隔离寄存器比对 + 链路状态检查）
    ├── switch_chip.lua  # [lua] 交换芯片管理核心，维护 ports 和 vlans 两个集合，管理芯片初始化序列（hard_reset -> chip_init -> ports_init -> vlans_init -> vlan_config -> soft_reset），协调 external_vlan 的外网 VLAN 配置，实现修复计数告警（fixCnt>=6 且 HealthState=0 则触发 ChipErr 告警），处理供电状态变化事件
    └── vlan.lua  # [lua] 单条 VLAN 配置，将 MDS 配置的 VLAN 参数（VlanId/Member/Untaged）通过 lsw_drv 写入芯片硬件寄存器

E:\openUBMC2\lsw\src\lualib\domain\device\switch\phy\
    ├── phy.lua  # [lua] PHY 芯片管理，继承 component，处理 PHY 硬复位（ChipRst=0/1 电平切换）、PHY 类型自动识别（通过 MDIO 读 PHY ID 寄存器区分 RTK 8211/YT 8521）、PHY 初始化、健康检测（调用 l_rtl_8367_is_phy_abnormal）、供电状态变化检测与告警、修复计数告警（同 chip 的 6 次阈值逻辑）
    └── phy_chip.lua  # [lua] PHY 集合管理器，聚合所有 PHY 实例，提供统一初始化（支持 is_fix 修复模式）、硬复位、软复位（空实现预留）、按 PhysicalAddr 查找 PHY、健康检查（所有 PHY 均健康才返回 true）

E:\openUBMC2\lsw\src\lualib\infrastructure\
    └── event.lua  # [lua] 事件提交基础设施，将告警消息转换为 key-value 参数对，通过 lsw.client 调用 PEventsEventsAddEvent 向事件服务提交，支持最多 10 次重试（间隔 50ms）

E:\openUBMC2\lsw\src\lualib\interface\
    └── rpc.lua  # [lua] RPC 接口层，将 MDB 的 LanSwitch(Reset/GetConfigInfo) 和 LanSwitchMock(RegRead/Write/GetPortInfo/SetPortEnable/SetPortStpState/GetSwitchErrorCode/SetPortMacAddr/FlushPortAddr/GetVlanInfo) 共 11 个方法注册到 app_base，所有驱动操作统一通过 call_lsw -> debug:op_reg 路由，保证 chipType 自动注入

E:\openUBMC2\lsw\src\lualib\service\
    └── ipmi_service.lua  # [lua] IPMI 命令服务（单例），处理 GetPortLinkStatus（返回端口 LinkStatus）和 GetPortSpeed（返回 Speed 低8位/高8位、AutoNego、Duplex）两个 OEM 命令

E:\openUBMC2\lsw\src\service\
    └── main.lua  # [lua] 服务入口，基于 skynet 框架启动，注册唯一服务名 '.lsw'，实例化 lsw_app 并处理退出逻辑


### lsw_app.lua
- `lsw_app:on_reboot_prepare()` :26 - 平滑重启准备回调，记录日志
- `lsw_app:on_reboot_cancel()` :30 - 平滑重启取消回调，记录日志
- `lsw_app:on_reboot_action()` :34 - 平滑重启执行回调，记录日志
- `lsw_app:register_reboot_methods()` :38 - 向 reboot_manage 注册 prepare/action/cancel 三个平滑重启回调
- `lsw_app:register_object_callback()` :56 - 注册 MDB 对象管理回调（on_add_object/on_delete_object/on_add_object_complete），将对象增删事件分发给 mgt 管理器
- `lsw_app:register_rpc_methods()` :69 - 实例化 rpc 模块，将 MDB 接口方法注册到 app_base
- `lsw_app:init_domain()` :73 - 创建 switch_mgt 实例（传入 db），初始化领域层
- `lsw_app:register_ipmi()` :77 - 注册两个 OEM IPMI 命令：GetPortLinkStatus 和 GetPortSpeed，委托给 ipmi_service
- `lsw_app:init_service()` :87 - 创建 ipmi_service 实例，创建 LanSwitch（SystemId=1, LanSwitchId=1）和 LanSwitchMock 两个 MDB 资源对象
- `lsw_app:init()` :96 - 总初始化入口，依次调用 super.init -> init_domain -> register_rpc_methods -> register_object_callback -> init_service -> register_ipmi
- `lsw_app:get_port_link_status(req, ctx)` :105 - IPMI 命令处理：获取指定端口的链路状态
- `lsw_app:get_port_speed(req, ctx)` :115 - IPMI 命令处理：获取指定端口的速率、自协商状态和双工模式
- **设计意图**：lsw_app 是整个 lsw 服务的启动编排器，采用标准的 openUBMC 应用初始化模式：继承框架自动生成的 service 基类，在其上装配 domain、rpc、object_callback、service、ipmi 各子系统。初始化顺序保证了依赖关系（先建 domain 和 mgt，再注册回调和方法，最后创建资源对象），实现了「依赖注入式」的模块组装。

### main.lua
- `CMD.exit()` :17 - skynet 服务退出命令处理，记录退出日志
- **设计意图**：main.lua 是服务的 skynet 框架入口，执行唯一的启动路径：初始化 sd_bus -> 注册 '.lsw' 服务名 -> pcall 调用 lsw_app.new()。skynet.dispatch 分发 CMD 命令（如 exit），将进程生命周期与 skynet 框架绑定。pcall 保护确保初始化失败时记录错误而非崩溃。

### alarm.lua
- `Alarm:ctor()` :19 - 构造器，无额外初始化
- `Alarm:get_msg_args(alarm_type, arg)` :80 - 根据告警类型编码消息参数 JSON：ChipErr 类型附加 mainboard 位置标记，所有类型附加具体参数值
- `Alarm:generate_event(event, alarm_type)` :90 - 调用 Event.generate_event 提交事件，pcall 保护记录成功/失败日志
- `Alarm:event(alarm_type, arg, slot, state)` :99 - 告警事件入口，从 AlarmMsgs 模板复制消息体，填充 MessageArgs/State/ComponentName（格式 ExpBoardX），通过 skynet.fork_once 异步提交事件
- **设计意图**：Alarm 模块采用「模板+参数填充」模式生成告警事件。5 种告警类型各有预定义的消息模板（EventKeyId 符合 LSW.PHYMDIOErr 等命名规范），运行时只需填充动态参数（MessageArgs 含位置信息、State 为 0/1 表示消除/产生、ComponentName 按槽位动态生成）。fork_once 确保同一事件不重复提交。

### event.lua
- `Event.generate_event(msg)` :40 - 将消息表转为 key-value 参数对列表，带 10 次重试（间隔 50ms）调用 client:PEventsEventsAddEvent 提交到事件服务
- **设计意图**：Event 模块封装了向外部事件服务提交告警的通信逻辑。10 次重试机制保证了在网络波动或事件服务临时不可用时的提交可靠性。key-value 参数对格式适配了 D-Bus/MDB 的字典参数传递方式。

### rpc.lua
- `rpc:register_methods(app_base)` :20 - 向 app_base 注册 11 个 MDB 方法实现：LanSwitchMock 的 9 个调试方法 + LanSwitch 的 LswReset 和 GetConfigInfo
- `rpc:call_lsw(name, ...)` :56 - 统一调用入口，通过 debug:op_reg 路由所有驱动操作，保证 chipType 自动注入，pcall 保护统一错误处理
- `rpc:read_debug(unit, type, port, addr)` :67 - 寄存器读取：type=0 走 PORT_REG_READ，否则走 CHIP_REG_READ
- `rpc:write_debug(unit, type, port, addr, value)` :74 - 寄存器写入：type=0 走 PORT_REG_WRITE，否则走 CHIP_REG_WRITE
- `rpc:get_port_dynamic_info()` :81 - 遍历所有 switch 实例获取端口动态信息文本
- `rpc:get_port_info(unit, port)` :88 - 汇总端口完整信息：Enable、STP State、MAC Info、L2 Addr、Dynamic Info，拼接为格式化文本
- `rpc:set_port_enable(unit, port, enable)` :106 - 设置端口使能状态
- `rpc:set_port_stp_state(unit, port, state)` :110 - 设置端口 STP 状态
- `rpc:get_switch_error_code(unit, utp_num)` :114 - 获取端口 FCS 错误计数
- `rpc:set_port_mac_addr(unit, port, mac_str)` :118 - 设置端口静态 MAC 地址
- `rpc:flush_port_addr(unit, port)` :122 - 刷新端口 L2 地址表
- `rpc:get_vlan_info(unit)` :126 - 获取指定 Unit 下所有 VLAN 配置信息
- `rpc:reset_lan_switch(ctx, device, type)` :136 - 复位交换芯片/PHY/全部，支持硬复位和软复位，记录操作日志
- `rpc:get_config_info()` :155 - 获取当前配网状态描述字符串
- `rpc:ctor(app_base, mgt)` :160 - 构造器，保存 app_base 和 mgt 引用
- **设计意图**：rpc 是 MDB 接口层的实现，将所有外部可调用方法集中注册。通过 call_lsw 统一路由，所有底层操作经 debug 单例的 op_reg 转发到 lsw_drv C 函数，确保 chipType 参数自动注入。这种设计将「接口注册」「操作路由」「驱动调用」三层分离，外部调用者无需关心当前芯片类型。

### ipmi_service.lua
- `ipmi_service:get_port_link_status(req, ctx)` :35 - 根据 PortId 查找对应端口的 LinkStatus 属性，返回 IPMI 响应
- `ipmi_service:get_port_speed(req, ctx)` :47 - 根据 PortId 查找对应端口的 Speed（拆分为低8位/高8位）、AutoNego、Duplex 属性，返回 IPMI 响应
- `ipmi_service:ctor(mgt)` :59 - 构造器，保存 mgt 引用用于 switch 查找
- **设计意图**：ipmi_service 作为 IPMI 命令的适配层，将 IPMI 协议的请求/响应格式转换为内部 domain 模型调用。查找逻辑为遍历 mgt 的 switch_collection，通过 switch:get_port(port_id) 定位端口，若未找到返回 InvalidCommand CC。Speed 字段按 IPMI 规范拆分为高/低字节。

### debug.lua
- `debug:ctor()` :17 - 构造器，设置默认 chipType 为 RTL8367
- `debug:drv_register()` :21 - 将 13 种 DEBUG_FUNC 功能码映射为 lsw_drv 的具体 C 函数
- `debug:init()` :39 - 初始化，调用 drv_register 建立映射表
- `debug:op_reg(type, ...)` :43 - 操作注册入口，转发到 func_call
- `debug:update_lsw_type(type)` :47 - 更新当前芯片类型（OEM 探测成功后由 switch_chip 调用）
- `debug:get_lsw_type()` :52 - 获取当前芯片类型
- `debug:func_call(func_type, ...)` :56 - 执行驱动调用，自动注入 chipType 作为第一参数
- **设计意图**：debug 单例是驱动操作的统一调度器。核心设计模式是「功能码映射 + 自动参数注入」：所有底层 C 函数共同需要 chipType 参数，debug 通过 func_call 在调用时自动将 chipType 前置，使上层调用者无需传递芯片类型。功能码枚举为接口提供了类型安全的调用方式。

### monitor.lua
- `monitor:ctor()` :74 - 构造器
- `monitor:init()` :77 - 初始化，调用 init_state 重置状态
- `monitor:update_state(index, res)` :82 - 更新指定配网阶段的结果，成功则推进 config_state_idx，失败则按 err_code_offset[index] 对应的 bit 位清零 config_err_code，并在串口和日志同时输出错误
- `monitor:call_config(index, func, ...)` :105 - 带状态监控的函数调用封装，调用 func 后自动 update_state
- `monitor:get_config_state()` :111 - 获取当前配网阶段描述文本
- `monitor:get_config_errcode()` :115 - 获取当前配网错误码（位编码格式）
- `monitor:init_state()` :119 - 重置状态：config_state_idx 回到 Start，config_err_code 恢复为全 1（0xFF）
- **设计意图**：monitor 单例实现了分阶段配网状态监控，通过位编码精确定位故障类型。20 个配网阶段（NetConfigIdx）映射到 7 个故障分类 bit 位（对象管理/MDIO注册/LSW MDIO读写/SMC命令字写入/外网VLAN配置/PHY MDIO读写/自协商配置）。这种设计使得最终的 ErrorCode 一个字节即可表达多种故障组合。进入 Finish 状态后锁死不再更新，避免运行时波动覆盖最终状态。失败时同时写日志和串口（print），确保网络不通时也能定位问题。

### switch_mgt.lua
- `mgt:ctor(db)` :17 - 构造器，初始化 switch_collection 空表、complete_positions 记录表和 db 引用
- `mgt:get_switch(id)` :23 - 获取或创建 switch 实例（按 Unit 索引的懒加载模式）
- `mgt:on_add_object(class_name, object, position)` :31 - MDB 对象添加回调分发：LswSwitchInfo -> add_object 并记录待初始化 Unit 列表；LswPhyInfo -> add_phy；LswPortInfo -> add_port；LswVlanInfo -> add_vlan
- `mgt:on_add_object_complete(position)` :61 - 对象添加完成回调，更新监控状态后对该 position 下所有记录到的 Unit 启动 switch:start_init()
- **设计意图**：switch_mgt 是配置对象到运行时模型的分发枢纽。采用 switch_collection 做 per-Unit 实例隔离，支持多芯片场景。complete_positions 按 position（配置来源批次）分组记录待初始化的 Unit，确保同一批配置对象全部接收完毕后统一触发初始化，避免部分配置下的不完全初始化。

### component.lua
- `component:ctor()` :14 - 构造器，初始化 mock_fault = false
- `component:healthy_check()` :19 - 健康检查模板：若 mock_fault 则直接返回 false，否则对 is_health() 最多重试 3 次（间隔 50ms）
- `component:is_health()` :32 - 抽象健康检查方法，基类默认返回 true
- **设计意图**：component 是健康检查的策略基类，实现了「模板方法」模式。healthy_check 提供了带重试的统一外壳，子类（port、phy）只需覆盖 is_health() 表达各自的健康判定逻辑。mock_fault 标志为单元测试提供了故障注入入口。

### switch.lua
- `switch:ctor(db, unit)` :26 - 构造器，定义 component_order {1=chip, 2=phy}（保证初始化顺序），创建 chip 和 phy 子组件
- `switch:add_object(obj)` :41 - 将 LswSwitchInfo 对象传递给 chip
- `switch:add_port(obj)` :45 - 将 LswPortInfo 对象传递给 chip
- `switch:add_vlan(obj)` :49 - 将 LswVlanInfo 对象传递给 chip
- `switch:add_phy(obj)` :53 - 将 LswPhyInfo 对象传递给 phy
- `switch:update_oem_type()` :59 - 识别芯片 OEM 类型，最多重试 3 次（间隔 100ms），第 2 次失败触发 hard_reset，成功则更新监控状态，失败则 raise error
- `switch:hard_reset()` :75 - 按 component_order 顺序执行 chip、phy 硬复位
- `switch:component_init()` :81 - 按 component_order 初始化 chip 和 phy，最多重试 10 次（内层 pcall 保护单次失败不中断）
- `switch:port_connect_phy()` :97 - 将 chip 下的 port 与 phy 下的 phy 实例通过 ConPhyAddr 建立关联
- `switch:set_init_res(res)` :104 - 将初始化结果持久化到 LswInfo 表（IsCfg 字段）
- `switch:is_need_init()` :117 - 检查 LswInfo 表判断是否需要重新初始化（未记录或 IsCfg=false 则需初始化）
- `switch:bus_init()` :126 - 初始化 MDIO 总线，最多重试 10 次（间隔 50ms）
- `switch:start_init()` :140 - 初始化入口：若已完成初始化则跳过芯片/PHY 初始化直接进入监控循环；否则 skynet.fork 异步执行初始化序列（port_connect_phy -> bus_init -> update_oem_type -> component_init -> start_monitor），成功后配置链路 Up 并持久化成功状态
- `switch:healthy_check_and_recover()` :169 - 健康自愈逻辑：重新探测 OEM 类型 -> 检查 chip 健康 -> 不健康则重新初始化 chip 并触发告警 -> 检查 phy 健康 -> 不健康则以修复模式重新初始化 phy -> 记录自愈事件（产生后立即消除的脉冲告警）
- `switch:cfg_link_up()` :208 - 配置 Eth2 端口链路 Up，最多重试 10 次（间隔 50ms），下电状态跳过
- **设计意图**：switch 是单个交换芯片实例的全生命周期控制器。核心设计包括：(1) component_order 保证 chip 先于 phy 初始化；(2) 双层健康自愈：分别检查 chip 和 phy，任一不健康单独修复，两者均不健康时分别修复；(3) skynet.fork 异步初始化避免阻塞 MDB 回调；(4) LswInfo 持久化跳过已完成初始化，支持热重启场景；(5) 自愈告警采用脉冲模式（产生后 10ms 消除），既记录事件又不长期占领导致告警疲劳。

### external_vlan.lua
- `external_vlan:ctor(parent, db)` :24 - 构造器，保存 parent（chip）和 db 引用
- `external_vlan:set_smm_path(res)` :29 - 持久化 SMM 外网通路编号到 SmmMsg 表
- `external_vlan:get_smm_path()` :43 - 查询缓存的 SMM 通路编号，默认返回 0
- `external_vlan:get_external_vlanid()` :52 - 查询缓存的外网 VLAN ID，默认返回 0
- `external_vlan:set_external_vlanid(value)` :61 - 持久化外网 VLAN ID 到 SmmMsg 表
- `external_vlan:start_init()` :76 - 异步初始化：注册两个 D-Bus 信号 -> 获取当前外网 VLAN ID 和 SMM 通路 -> 持久化并配置对应内网 VLAN
- `external_vlan:register_signal()` :90 - 注册两个信号监听：(1) ActivePortChanged 监听外网通路切换；(2) MgmtPortPropertiesChanged 监听外网 VLAN ID 变更
- `external_vlan:switch_smm_vlan(value)` :106 - 外网通路切换处理：检查是否与当前通路相同，不同则更新 SmmMsg 并配置新内网 VLAN
- `external_vlan:config_new_vlan(inner_vlan_id)` :117 - 按内网 VLAN ID 查找对应 VLAN 对象，调用 init_external_vlan 配置到硬件
- `external_vlan:erase_old_vlan()` :125 - 清除旧外网 VLAN 配置：用 Member=0/Untaged=0 覆盖旧的 ExternalVlanId
- `external_vlan:init_external_vlan(inner_vlan)` :139 - 使用内网 VLAN 的 Member/Untaged 参数配置外网 VLAN ID，实现内外网 VLAN 参数复用
- `external_vlan:try_get_external_vlan()` :159 - 从 MGMT 管理口对象获取 EthId=2 端口的 VLANId
- `external_vlan:try_get_smm_path()` :169 - 从 NetConfig 对象获取 MasterSmmLinkNetId（当前 SMM 外网通路）
- `external_vlan:check_vlanid_and_init_vlan(external_vlan_id)` :182 - VLAN ID 变更信号处理：与缓存比对去重 -> 擦除旧 VLAN -> 更新缓存 -> 配置新 VLAN
- **设计意图**：external_vlan 实现了外网 VLAN 的动态管理，核心是「信号驱动 + 缓存去重 + 先擦后建」策略。两个信号覆盖了外网通路切换和 VLAN ID 变更两种场景。SmmMsg 持久化表确保服务重启后可恢复上次配置。内外网 VLAN 参数复用（内网 VLAN 的 Member/Untaged 直接用于外网 VLAN）体现了归一化设计。切换时「先擦除旧 VLAN 再建立新 VLAN」防止残留配置导致网络异常。

### port.lua
- `port:ctor(obj, parent)` :20 - 构造器，初始化 run_info（运行时统计）和 ability（能力集）结构体
- `port:vlan_init()` :44 - 端口 VLAN 初始化：通过 l_lsw_port_vlan_init 设置 PVID 和 AccFrameType（PVid=0xFF 跳过）
- `port:port_init()` :60 - 端口硬件初始化：调用 l_port_init 配置端口属性
- `port:port_iso()` :71 - 端口隔离配置：若未配置 PortIso 或为 0 则跳过，否则写入隔离寄存器
- `port:port_storm()` :87 - 端口风暴抑制：仅对外部端口（ExportPort=true）配置风暴抑制
- `port:start_init()` :103 - 端口初始化序列：port_init -> port_iso -> port_storm
- `port:port_vlan_init()` :109 - 端口 VLAN 初始化入口（由 chip:vlan_config 遍历调用）
- `port:set_prop(prop, val)` :113 - 设置端口运行时属性（属性名和值均需非空）
- `port:is_health()` :120 - 健康检查：PortIso=0（未隔离）直接健康；已隔离则比对硬件隔离寄存器值，同时检查 LinkCheck 标志和 LinkStatus
- `port:update_port_status()` :137 - 采集链路状态、速率、双工模式、端口错误计数
- `port:update_port_auto_ngo()` :151 - 采集自协商状态
- `port:update_port_stp_state()` :161 - 采集 STP 生成树状态
- `port:update_port_pkt_cnt()` :171 - 采集收发报文计数和错误计数
- `port:update_port_info()` :184 - 综合状态采集入口，包含 4 个子采集步骤
- `port:get_prop(prop)` :191 - 读取端口属性
- **设计意图**：port 模块将端口的所有行为封装为一个对象。设计亮点包括：(1) run_info 和 ability 结构体分离了运行时统计和静态能力；(2) PortIso=0 的快速健康判定路径避免了不必要的硬件访问；(3) 综合状态采集（update_port_info）聚合了 4 个独立采集步骤，由监控循环统一调用；(4) set_prop/get_prop 提供了统一的属性访问接口。

### switch_chip.lua
- `chip:ctor(db)` :26 - 构造器，初始化 ports/vlans 集合、extVlan 外部 VLAN 管理器、fixCnt 修复计数、record_power_state 供电状态记录
- `chip:add_object(obj)` :36 - 设置 LswSwitchInfo 配置对象
- `chip:get_type()` :40 - 获取芯片类型
- `chip:update_type(type)` :44 - 更新芯片类型并同步到 debug 单例
- `chip:add_port(obj)` :53 - 按 PhysicalId 去重添加端口对象
- `chip:add_vlan(obj)` :61 - 按 VlanId 去重添加 VLAN 对象
- `chip:hard_reset()` :68 - 芯片硬复位（ChipRst 先写 0 再写 1），最多重试 100 次（间隔 100ms）
- `chip:soft_reset()` :89 - 芯片软复位（调用 l_lsw_switch_soft_reset）
- `chip:chip_init()` :98 - 芯片初始化（调用 l_chip_init）
- `chip:update_oem_type()` :108 - 调用 l_get_oem_type_by_unit 探测 OEM 类型并更新（下电状态跳过，返回 true）
- `chip:ports_init()` :124 - 遍历所有端口调用 start_init()
- `chip:vlan_config()` :130 - 遍历所有端口调用 port_vlan_init()，然后触发外网 VLAN 初始化
- `chip:vlans_init()` :139 - 全局 VLAN 初始化 + 遍历所有 VLAN 调用 start_init()
- `chip:try_trigger_alarm()` :153 - 修复计数递增，达到阈值（6次）且 HealthState=0 时置 HealthState=1 并产生 ChipErr 告警
- `chip:try_remove_alarm()` :165 - 修复计数清零，若 HealthState=1 则恢复 HealthState=0 并消除 ChipErr 告警
- **设计意图**：switch_chip 是交换芯片层面的管理核心。关键设计：(1) 外网 VLAN（extVlan）与内网 VLAN 统一在 vlan_config 中协调；(2) 修复计数告警机制：连续修复失败 6 次才触发告警，成功则清零并消除告警，防止偶发性故障产生误报；(3) 供电状态感知：下电时跳过所有硬件操作，状态变化时触发告警事件；(4) 端口/VLAN 按 ID 去重添加防止重复配置；(5) update_errcode 将 monitor 单例的位编码错误码同步到 MDS 对象属性，支持外部查询。

### vlan.lua
- `vlan:ctor(obj, parent)` :19 - 构造器，保存 VLAN 配置对象和父 chip 引用
- `vlan:config()` :24 - 调用 l_lsw_single_vlan_init 将 VLAN 配置写入芯片寄存器
- `vlan:start_init()` :35 - 启动初始化，调用 config()
- `vlan:get_info()` :39 - 返回格式化 VLAN 信息文本（VlanId/Member/Untaged）
- **设计意图**：vlan 是最小粒度的 VLAN 配置单元，每个实例对应一条 VLAN 表项。通过 parent（chip）引用获取 chipType 以调用正确的驱动函数。

### phy.lua
- `phy:ctor(obj)` :24 - 构造器，初始化 phy_type 为未知（0xFF）、fix_cnt 为 0、record_power_state 为 1
- `phy:hard_reset()` :32 - PHY 硬复位（ChipRst 先写 0 再写 1，间隔分别 10ms/20ms），最多重试 100 次
- `phy:update_type()` :53 - 通过 MDIO 读 PHY ID 寄存器（0x2/0x3），组合识别为 RTK 8211（0x32001c）或 YT 8521，最多重试 3 次
- `phy:try_trigger_alarm()` :70 - 修复计数告警（同 chip 逻辑，阈值 6 次，告警类型 PHY_ERR）
- `phy:try_remove_alarm()` :82 - 消除修复告警
- `phy:handle_powerstate_event()` :94 - 检测供电状态变化，变化时产生/消除 PHY_POWER_OFF 告警
- `phy:is_power_off()` :106 - 判断供电状态（PowerState == 0）
- `phy:start_init(is_fix)` :110 - PHY 初始化序列：hard_reset -> update_type -> l_phy_init，is_fix 模式下额外触发修复告警计数
- `phy:is_health()` :129 - 健康检查：下电状态跳过并消除告警，正常状态调用 l_rtl_8367_is_phy_abnormal 检测
- `phy:get_prop(prop)` :148 - 读取 PHY 属性
- **设计意图**：phy 模块管理单个 PHY 芯片实例。PHY 类型识别通过 MDIO 读取标准 PHY ID 寄存器（地址 0x2/0x3），组合后比对已知 ID（RTK 8211 = 0x32001c）。硬复位采用 ChipRst 电平翻转模式。is_health 检测通过 C 层 l_rtl_8367_is_phy_abnormal 综合判断 PHY 状态（考虑连接节点槽位号和在位信号）。

### phy_chip.lua
- `phy_chip:ctor()` :15 - 构造器，初始化 phys 集合
- `phy_chip:add_object(obj)` :22 - 按 PhysicalId 去重添加 PHY 对象
- `phy_chip:start_init(is_fix)` :29 - 遍历所有 PHY 启动初始化，is_fix 标志传递给各 PHY 实例
- `phy_chip:hard_reset()` :35 - 遍历所有 PHY 执行硬复位
- `phy_chip:soft_reset()` :41 - 软复位（空实现，预留接口）
- `phy_chip:get_phy_by_id(phy_id)` :44 - 按 PhysicalAddr 查找 PHY 实例，供 port:port_connect_phy 使用
- `phy_chip:healthy_check()` :52 - 所有 PHY 均健康才返回 true
- **设计意图**：phy_chip 是 PHY 芯片的集合管理器，与 switch_chip 的设计对称。is_fix 参数区分正常初始化和修复初始化（修复触发告警计数），实现修复场景的差异化处理。

## 4. 数据流

### 4.1 服务初始化数据流

```
main.lua (skynet.start)
    │
    ├─ skynet.uniqueservice('sd_bus')
    ├─ skynet.register('.lsw')
    └─ lsw_app.new()
           │
           └─ lsw_app:init()
                  │
                  ├─ 1. super.init(self)          ── 框架基类初始化 (db, bus, app_base)
                  ├─ 2. init_domain()              ── 创建 switch_mgt 实例 (持有 db)
                  ├─ 3. register_rpc_methods()     ── 创建 rpc 实例, 向 app_base 注册 11 个 MDB 方法
                  ├─ 4. register_object_callback() ── 注册 MDB 对象增删回调到 object_manage
                  ├─ 5. init_service()             ── 创建 ipmi_service, CreateLanSwitch/CreateLanSwitchMock
                  └─ 6. register_ipmi()            ── 注册 GetPortLinkStatus/GetPortSpeed IPMI 命令
```

### 4.2 配置对象分发 -> 芯片初始化数据流

```
MDB 配置加载
    │
    ├─ object_manage: on_add_object(class_name, object, position)
    │       │
    │       └─ mgt:on_add_object()
    │              │
    │              ├─ 'LswSwitchInfo' ── switch = get_switch(object.Unit) ── switch:add_object(object)
    │              │                                                         └─ 记录到 complete_positions[position]
    │              ├─ 'LswPhyInfo'    ── switch = get_switch(object.Unit) ── switch:add_phy(object)
    │              │                                                         └─ chip:add_phy() -> phy_chip:add_object() -> phy.new()
    │              ├─ 'LswPortInfo'   ── switch = get_switch(object.Unit) ── switch:add_port(object)
    │              │                                                         └─ chip:add_port() -> port.new(obj, chip)
    │              └─ 'LswVlanInfo'   ── switch = get_switch(object.Unit) ── switch:add_vlan(object)
    │                                                                        └─ chip:add_vlan() -> vlan.new(obj, chip)
    │
    └─ object_manage: on_add_object_complete(position)
            │
            └─ mgt:on_add_object_complete(position)
                   │
                   ├─ monitor:update_state(OnAddObject, true)
                   └─ 遍历 complete_positions[position] 中的 Unit:
                          └─ switch:start_init()  [skynet.fork 异步]
                                 │
                                 ├─ 1. is_need_init()? ── false (已初始化) ── port_connect_phy() + bus_init() + start_monitor()
                                 └─ true:
                                        ├─ 2. port_connect_phy()    ── chip.ports[] -> phy_chip:get_phy_by_id(ConPhyAddr)
                                        ├─ 3. bus_init()            ── lsw_drv.l_bus_init(LSW_BUS_MDIO) [最多重试10次]
                                        ├─ 4. update_oem_type()     ── chip:update_oem_type() [最多重试3次, 第2次失败hard_reset]
                                        ├─ 5. component_init()      ── chip:start_init() + phy:start_init(false) [按component_order]
                                        │       │
                                        │       ├─ chip:start_init():
                                        │       │     ├─ hard_reset()     ── ChipRst=0 -> sleep(10) -> ChipRst=1 [最多100次]
                                        │       │     ├─ chip_init()      ── l_chip_init(unit, oem)
                                        │       │     ├─ ports_init()     ── port:start_init() -> port_init/port_iso/port_storm
                                        │       │     ├─ vlans_init()     ── l_lsw_vlan_init + vlan:start_init() -> vlan:config()
                                        │       │     ├─ vlan_config()    ── port:port_vlan_init() + extVlan:start_init()
                                        │       │     └─ soft_reset()     ── l_lsw_switch_soft_reset()
                                        │       │
                                        │       └─ phy:start_init(false):
                                        │             ├─ hard_reset()     ── ChipRst=0 -> sleep(10) -> ChipRst=1 -> sleep(20)
                                        │             ├─ update_type()    ── mdio_read(0x2/0x3) -> 识别 RTK/YT
                                        │             └─ l_phy_init()     ── cfg_phy_8211_mode()
                                        │
                                        ├─ 6. start_monitor()       ── skynet.fork 循环 (每500ms)
                                        │       ├─ update_port_info()         ── port状态/自协商/STP/报文计数
                                        │       └─ healthy_check_and_recover()
                                        │
                                        ├─ 7. cfg_link_up()         ── client:SetSpeed(eth2) [最多重试10次]
                                        └─ 8. set_init_res(true)    ── 持久化 IsCfg=true 到 LswInfo 表
```

### 4.3 健康监控与自愈数据流

```
start_monitor() [每500ms循环]
    │
    ├─ update_port_info()
    │       └─ chip:update_port_info()
    │              └─ for each port:
    │                     ├─ update_port_status()     ── l_get_port_status() -> LinkStatus/Speed/Duplex/PortError
    │                     ├─ update_port_auto_ngo()   ── l_lsw_get_switch_port_auto_nego() -> AutoNego
    │                     ├─ update_port_stp_state()  ── l_lsw_stp_mstpState_get() -> StpState
    │                     └─ update_port_pkt_cnt()    ── l_rtl_8367_routine_port_pkt_cnt() -> rx/tx errors/pkts
    │
    └─ healthy_check_and_recover()
           │
           ├─ update_oem_type()                        ── 重新识别芯片类型
           ├─ chip:healthy_check()
           │     ├─ handle_powerstate_event()          ── 供电状态变化 -> 告警
           │     ├─ is_power_off()?  -> true: try_remove_alarm(), return true
           │     └─ for each port: port:is_health()
           │           ├─ PortIso==0 -> true
           │           ├─ l_lsw_port_isolation_get() 对比配置
           │           └─ LinkCheck && LinkStatus==0 -> false
           │
           ├─ chip 不健康:
           │     ├─ monitor:init_state()               ── 重置配网状态
           │     ├─ chip:start_init()                  ── 完整重新初始化
           │     ├─ chip:try_trigger_alarm()           ── fixCnt++ -> >=6 触发 ChipErr 告警
           │     ├─ phy:start_init(true)               ── PHY 修复模式初始化 (is_fix=true -> 触发告警计数)
           │     └─ cfg_link_up()
           │
           ├─ phy:healthy_check()
           │     └─ for each phy: phy:is_health()
           │           ├─ is_power_off()?  -> true
           │           └─ l_rtl_8367_is_phy_abnormal() -> 检测 PHY 异常
           │
           ├─ phy 不健康:
           │     ├─ monitor:init_state()
           │     └─ phy:start_init(true)               ── PHY 修复模式初始化
           │
           └─ 任一不健康:
                  ├─ monitor:update_state(Finish, true)
                  ├─ chip:update_errcode()              ── 同步错误码到 MDS
                  ├─ alarm:event(LSW_RECOVERY, ..., true)  ── 产生自愈事件
                  ├─ sleep(10)
                  └─ alarm:event(LSW_RECOVERY, ..., false) ── 消除自愈事件 (脉冲告警)
```

### 4.4 IPMI 命令数据流

```
外部 IPMI 请求
    │
    ├─ GetPortLinkStatus(req, ctx)
    │       │
    │       └─ lsw_app:get_port_link_status()
    │              └─ ipmi_service:get_port_link_status()
    │                     └─ for switch in mgt.switch_collection:
    │                            └─ switch:get_port(req.PortId)
    │                                   └─ port:get_prop('LinkStatus')
    │                                          └─ return GetPortLinkStatusRsp(Cc.Success, link_states)
    │
    └─ GetPortSpeed(req, ctx)
            └─ lsw_app:get_port_speed()
                   └─ ipmi_service:get_port_speed()
                          └─ for switch in mgt.switch_collection:
                                 └─ switch:get_port(req.PortId)
                                        └─ port:get_prop('Speed')  -> 拆分为低8位/高8位
                                        └─ port:get_prop('AutoNego')
                                        └─ port:get_prop('Duplex')
                                        └─ return GetPortSpeedRsp(Cc.Success, speed_lsb, speed_msb, auto_nego, duplex)
```

### 4.5 外网 VLAN 动态切换数据流

```
服务启动 / 信号触发
    │
    ├─ extVlan:start_init() [skynet.fork 异步]
    │       ├─ register_signal()
    │       │     ├─ 订阅 ActivePortChanged 信号 -> switch_smm_vlan()
    │       │     └─ 订阅 MgmtPortPropertiesChanged 信号 -> check_vlanid_and_init_vlan()
    │       ├─ try_get_external_vlan()  ── client:GetMgmtPortObjects() -> VLANId of EthId=2
    │       ├─ try_get_smm_path()       ── client:GetNetConfigObjects() -> MasterSmmLinkNetId
    │       └─ 持久化 + config_new_vlan(ATLAS_VLAN[smm_path])
    │
    ├─ [信号] ActivePortChanged -> switch_smm_vlan(link_lsw_port)
    │       ├─ 去重: get_smm_path() == link_lsw_port? -> 跳过
    │       ├─ set_smm_path(link_lsw_port)
    │       └─ config_new_vlan(ATLAS_VLAN[link_lsw_port])
    │              └─ 遍历 chip.component.vlans, 找到 VlanId == inner_vlan_id 的 VLAN 对象
    │                     └─ init_external_vlan(vlan_obj)
    │                            └─ l_lsw_single_vlan_init(external_vlan_id, member, untaged)
    │                                   (复用 inner VLAN 的 Member/Untaged 参数)
    │
    └─ [信号] MgmtPortPropertiesChanged -> check_vlanid_and_init_vlan(new_vlan_id)
            ├─ 去重: get_external_vlanid() == new_vlan_id? -> 跳过
            ├─ erase_old_vlan()     ── l_lsw_single_vlan_init(old_vlan_id, 0, 0) [Member=0清除]
            ├─ set_external_vlanid(new_vlan_id)
            └─ config_new_vlan(ATLAS_VLAN[get_smm_path()])
```

## 5. 依赖关系

```
← alarm.alarm                    (告警事件生成)
← cjson                          (告警消息 JSON 序列化)
← domain.debug.debug             (驱动操作调度，单例)
← domain.debug.monitor           (配网状态监控，单例)
← domain.defs                    (领域常量：芯片类型/调试功能码/告警类型/配网阶段)
← domain.device.switch.chip.external_vlan  (外网VLAN动态管理)
← domain.device.switch.chip.port           (端口管理)
← domain.device.switch.chip.switch_chip    (芯片管理)
← domain.device.switch.chip.vlan           (VLAN配置)
← domain.device.switch.component           (健康检查基类)
← domain.device.switch.phy.phy            (PHY芯片管理)
← domain.device.switch.phy.phy_chip       (PHY集合管理)
← domain.device.switch.switch             (交换板控制器)
← domain.device.switch_mgt                (对象分发管理器)
← glib-2.0/glib.h                (C层 glib 工具函数)
← infrastructure.event           (事件提交基础设施)
← interface.rpc                  (MDB RPC 接口注册)
← ipmi                           (IPMI 协议框架)
← lsw.client                     (自动生成的 MDB 客户端代理)
← lsw.service                    (自动生成的 MDB 服务基类)
← lsw_drv (pcall)                (C 驱动层，可选依赖，pcall 加载)
← mc.class                       (类继承框架)
← mc.context                     (操作上下文)
← mc.logging                     (日志框架)
← mc.mdb                         (MDB 框架：object_manage, reboot_manage, micro_component)
← mc.singleton                   (单例模式)
← mc.utils                       (table_copy 工具)
← skynet                         (Actor 框架)
```

**下游消费者列表**：
- **外部管理软件**：通过 D-Bus/MDB 协议调用 LanSwitch 资源（LswReset, GetConfigInfo）和 LanSwitchMock 调试资源
- **IPMI 工具**：通过 IPMI OEM 命令 GetPortLinkStatus、GetPortSpeed 查询交换端口状态
- **Eth2 链路管理组件**：lsw 通过 lsw.client 调用 SetSpeed 配置 Eth2 链路速率（cfg_link_up），同时订阅 EthernetInterfaces.ActivePortChanged 信号感知外网通路切换
- **MGMT 管理口组件**：lsw 通过 GetMgmtPortObjects 获取 EthId=2 的 VLANId，订阅 MgmtPortPropertiesChanged 信号感知外网 VLAN ID 变化
- **NetConfig 网络配置组件**：lsw 通过 GetNetConfigObjects 获取 MasterSmmLinkNetId（SMM 外网通路编号）
- **事件服务**：lsw 调用 PEventsEventsAddEvent 提交告警事件

## 6. 配置项

| 配置项 | 默认值 | 类型 | 说明 |
|--------|--------|------|------|
| LswSwitchInfo.Unit | None | U32 | 交换芯片物理单元编号（单板内唯一标识） |
| LswSwitchInfo.Type | None | U32 | 芯片 OEM 类型（1=RTL8367, 2=SF2507），由 update_oem_type 自动探测填充 |
| LswSwitchInfo.ChipRst | None | U8 | 芯片复位控制引脚（0=下电复位, 1=上电运行） |
| LswSwitchInfo.PowerState | None | U8 | 芯片供电状态（0=下电, 1=正常），用于跳过下电时的硬件操作 |
| LswSwitchInfo.ErrorCode | None | U8 | 配网错误码（位编码格式），由 monitor 单例计算后通过 update_errcode 同步 |
| LswSwitchInfo.HealthState | None | U8 | 芯片健康状态（0=正常, 1=故障），由修复计数告警机制控制 |
| LswSwitchInfo.SlotNumber | None | U8 | 芯片所在槽位号，用于告警事件中标识物理位置 |
| LswPortInfo.Unit | None | U32 | 端口所属交换芯片单元编号 |
| LswPortInfo.LogicId | None | U32 | 端口逻辑 ID（上层编号） |
| LswPortInfo.PhysicalId | None | U32 | 端口物理 ID（硬件寄存器编号） |
| LswPortInfo.PortType | None | U32 | 端口类型（区分 SGMII/QSGMII 等不同接口类型） |
| LswPortInfo.ExtMode | None | U32 | 端口扩展模式配置 |
| LswPortInfo.ConPhyAddr | None | U32 | 端口关联的 PHY 芯片物理地址（用于建立 port-phy 关联） |
| LswPortInfo.LinkCheck | None | Boolean | 是否启用链路状态检查（false 时不检查 LinkStatus） |
| LswPortInfo.PortIso | None | U32 | 端口隔离掩码（0=未配置隔离，非0=隔离配置值，健康检查时比对硬件寄存器） |
| LswPortInfo.PVid | None | U32 | 端口默认 VLAN ID（PVID），0xFF 表示无需配置 |
| LswPortInfo.AccFrameType | None | U32 | 端口可接收帧类型（允许/仅Tagged/仅Untagged） |
| LswPhyInfo.Unit | None | U32 | PHY 所属交换芯片单元编号 |
| LswPhyInfo.PhysicalId | None | U32 | PHY 逻辑 ID |
| LswPhyInfo.PhysicalAddr | None | U8 | PHY 芯片 MDIO 物理地址（0-31），用于 MDIO 读写和类型识别 |
| LswPhyInfo.ChipRst | None | U8 | PHY 芯片复位控制引脚 |
| LswPhyInfo.CfgType | None | U8 | PHY 配置类型 |
| LswPhyInfo.PowerState | None | U8 | PHY 供电状态（0=下电, 1=正常） |
| LswPhyInfo.HealthState | None | U8 | PHY 健康状态（0=正常, 1=故障） |
| LswPhyInfo.SlotNumber | None | U8 | PHY 所在槽位号 |
| LswVlanInfo.Unit | None | U32 | VLAN 所属交换芯片单元编号 |
| LswVlanInfo.VlanId | None | U32 | VLAN ID（1-4094），内网 VLAN 为固定值（ATLAS_VLAN 映射：通路1->4090, 通路2->4091） |
| LswVlanInfo.Member | None | U32 | VLAN 成员端口位掩码 |
| LswVlanInfo.Untaged | None | U32 | VLAN 未标记端口位掩码 |
| LswInfo.Unit | None | U32 | 交换板芯片ID（主键，持久化表 t_lsw_info） |
| LswInfo.IsCfg | False | Boolean | 是否已完成初始化（持久化标志，避免重启后重复初始化） |
| SmmMsg.Unit | None | U32 | 交换板芯片ID（主键，持久化表 t_smm_info，PoweroffPer 类型） |
| SmmMsg.SMMLinkPath | 0 | U8 | 当前外网通路编号（1=通路1对应VLAN 4090, 2=通路2对应VLAN 4091） |
| SmmMsg.ExternalVlanId | 0 | U32 | 当前外网 VLAN ID（由 MGMT 管理口下发的动态 VLAN 标识符） |

## 7. 已实现创新点

**1. 多厂商芯片自适应探测机制** [PATENT:oem-type-auto-detect]

lsw 支持 RTL8367 和 SF2507 两种不同厂商交换芯片的自动识别。通过 C 层 `l_get_oem_type_by_unit` 读取芯片 ID 寄存器（最多重试 3 次，间隔 1000ms），比对已知芯片 ID 表（RTL8367 系列特征码、SF2507 的 L2SW_CHIP_ID）确定 OEM 类型。识别结果通过 `debug:update_lsw_type()` 注入到全局单例，后续所有驱动调用自动适配芯片类型。此设计实现了同一套 Lua 业务逻辑代码驱动不同厂商芯片，新增芯片型号只需在 C 层扩展 ID 识别表。

**2. 分阶段配网状态监控与位编码故障定位** [PATENT:multi-step-monitor-bitcode]

`monitor` 单例将 20 个配网阶段（NetConfigIdx: Start 到 Finish）映射为 7 个故障分类 bit 位（err_code_offset: 对象管理/MDIO注册/LSW_MDIO读写/SMC命令字/外网VLAN配置/PHY_MDIO读写/自协商配置）。成功时推进 `config_state_idx`（阶段进度）；失败时将对应分类 bit 清零 (`config_err_code = 0xFF ~ (1 << offset) & config_err_code`)。最终一个字节的 ErrorCode 即可表达多种故障组合，支持通过 LanSwitch.GetConfigInfo 接口供外部查询当前配网进度和故障类别。Finish 状态后锁死不更新。

**3. 芯片/PHY 分级健康自愈与脉冲式告警** [PATENT:two-tier-health-recovery]

健康监控循环（每 500ms）对 chip 和 phy 执行独立的健康检查与自愈。芯片不健康时重新初始化芯片并修复 PHY（is_fix 模式），PHY 单独不健康时仅修复 PHY。修复计数（fixCnt）采用 6 次阈值：连续修复失败超过 6 次才触发告警（HealthState=0->1），修复成功后清零并消除告警（HealthState=1->0）。自愈恢复事件采用脉冲告警模式（产生后 10ms 消除），既记录自愈事件又避免长期告警占位。

**4. 供电状态感知的硬件操作保护** [PATENT:power-state-aware-protection]

chip 和 phy 均通过 `PowerState` 属性感知供电状态。下电时（PowerState=0）跳过所有硬件初始化、健康检查、端口信息采集和链路 Up 配置，仅消除已有告警并返回健康状态。供电状态变化时（`handle_powerstate_event`）自动产生/消除对应下电告警（LSW_POWER_OFF/PHY_POWER_OFF）。此设计防止对未供电芯片执行硬件操作导致的总线异常和误告警。

**5. 信号驱动外网 VLAN 动态重配置** [PATENT:signal-driven-external-vlan]

`external_vlan` 模块通过订阅 D-Bus 信号（ActivePortChanged 和 MgmtPortPropertiesChanged）感知外网拓扑变化，实现 VLAN 配置的动态切换。采用「缓存去重」（比对 SmmMsg 表中上次值，相同则跳过）和「先擦后建」（切换 VLAN 时先将旧 VLAN 配置为 Member=0 清除，再写入新 VLAN）策略，确保配置一致性。内外网 VLAN 参数复用（外网 VLAN 直接使用内网 VLAN 的 Member/Untaged 位掩码）体现了归一化设计。

**6. 双平面 VLAN 归一化映射** [PATENT:dual-plane-vlan-normalization]

通过 `ATLAS_VLAN` 映射表将外网通路（SMMLinkPath 1/2）与内网 VLAN ID（4090/4091）建立固定映射关系。HPC 和 AI 两种节点形态（双平面双 MAC vs 单平面单 MAC + VLAN 补充）在 VLAN 层面实现归一：上层只需管理通路编号，底层自动映射到对应内网 VLAN。SmmMsg 持久化表（PoweroffPer 类型）确保下电重启后仍可恢复上次外网通路配置。

**7. 驱动操作功能码映射与芯片类型自动注入** [PATENT:driver-funccode-auto-injection]

`debug` 单例将 13 种调试功能码（DEBUG_FUNC 枚举：CHIP_REG_READ 到 FLUSH_PORT_ADDR）映射为 `lsw_drv` C 函数表。所有驱动调用统一通过 `debug:op_reg(type, ...)` -> `debug:func_call(type, ...)` 路由，在调用 C 函数时自动将 `self.chipType` 作为第一参数注入。上层调用者（rpc、chip、port、vlan 等）无需感知当前芯片类型，所有底层操作自动适配 RTL8367 或 SF2507。

## 8. 设计局限与改进方向

**1. 芯片类型探测强依赖 MDIO 总线就绪**

`update_oem_type` 在芯片未就绪时读取芯片 ID 寄存器将失败。当前通过最多 3 次重试和第 2 次失败触发硬复位来处理，但若 MDIO 总线本身故障（非芯片问题），重试和复位均无效且会阻塞初始化流程。改进方向：增加 MDIO 总线健康预检步骤，在确认总线可用后再进行芯片探测；或引入独立的总线故障诊断逻辑。

**2. PHY 类型识别仅支持两种型号**

`l_get_phy_type` 通过 MDIO 读取 PHY ID 寄存器（0x2/0x3），仅识别 RTK 8211（0x32001c）和 YT 8521 两种。若接入其他型号 PHY，将被默认识别为 YT 8521。改进方向：扩展 PHY ID 识别表为数据驱动模式（如配置表或 JSON），支持更多 PHY 型号的热扩展。

**3. 健康监控周期固定不可配**

健康监控循环硬编码为 500ms（`skynet.sleep(500)`），对高频故障场景可能响应不及时，对低频场景可能造成不必要的 CPU 开销。改进方向：将监控周期配置化，支持按场景动态调整，或采用自适应间隔（健康状态下拉长周期，异常状态下缩短周期）。

**4. 修复计数阈值固定为 6 次**

`SWCHIPFIX_MAXTIMES = 6` 硬编码在 chip 和 phy 模块中，不同硬件或场景可能需要不同的阈值。改进方向：将阈值配置化（如从 MDS 配置或编译参数读取），支持按芯片型号和部署场景灵活设置。

**5. 外网 VLAN 与 SMM 通路耦合**

外网 VLAN 切换逻辑假设 SMMLinkPath 与 ATLAS_VLAN 的 1->4090/2->4091 固定映射，每次通路或 VLAN ID 变化都触发完整的外网 VLAN 重配置（擦除旧 + 建立新）。在频繁切换场景下可能产生配置抖动。改进方向：增加配置变更合并窗口（debounce），避免短时间内多次重配置；或将 ATLAS_VLAN 映射从硬编码改为可配置。

**6. 组件初始化失败无降级策略**

`component_init` 重试 10 次后若仍失败，直接标记失败并结束。无任何降级运行模式（如仅初始化已识别的健康端口）。改进方向：引入部分初始化策略，对可识别故障的端口/PHY 单独标记不可用而非整体失败。

**7. IPMI 命令仅支持两个端口的查询**

`ipmi_service` 仅实现了 GetPortLinkStatus 和 GetPortSpeed 两个命令，缺少端口统计信息、VLAN 配置查询、芯片健康状态等更丰富的 IPMI 诊断命令。改进方向：扩展 IPMI OEM 命令集，覆盖端口错误计数、芯片温度/状态、VLAN 成员关系等运维诊断场景。

**8. C 层错误处理信息丢失**

`lsw_drv.c` 中所有 C 函数在失败时返回 0（Lua nil），但具体的错误码（如 MDIO 访问超时、芯片繁忙等）被丢弃，Lua 层仅知道成功或失败。改进方向：C 函数失败时通过 lua_pushstring 返回错误描述或错误码，便于上层日志记录和故障定位。

**9. LanSwitchMock 调试接口缺少权限分级**

所有 LanSwitchMock 的调试方法（寄存器读写、MAC 地址设置、端口使能等）仅按 MDB privilege 进行 BasicSetting/ReadOnly 粗粒度控制，未区分调试操作的风险等级（如 MAC 地址修改可能影响网络连通性）。改进方向：引入操作风险分级和二次确认机制，高危操作需额外鉴权。

**10. 测试覆盖依赖 mock_fault 单一标志**

`component` 基类仅提供 `mock_fault` 布尔标志作为故障注入点，无法模拟特定故障模式（如单端口故障、PHY 类型识别失败、MDIO 读写超时等）。改进方向：扩展故障注入框架，支持场景化的故障模拟（故障类型、持续时间、触发条件等），提升测试覆盖率。
